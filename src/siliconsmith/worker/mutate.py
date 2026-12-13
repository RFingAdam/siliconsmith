# SPDX-FileCopyrightText: 2026 Adam Engelbrecht
# SPDX-License-Identifier: AGPL-3.0-or-later

"""The `mutate` verb: inject Yosys `mutate` faults and rerun the cocotb tests (PLAN.md M4-6).

One container call. Emit (same as `emit_verilog`; lint stops it), then the original tests on
Icarus or Verilator. If those pass, Yosys lists faults in the core module, each fault is applied
to a copy of the RTL, and the same tests run on that copy. A mutant is *killed* when a test
fails, *survived* when every test still passes, *invalid* when Yosys or the simulator cannot
build it, and *timeout* when that run hits its wall-clock limit.

`ok` is true only when the original tests pass and the tests kill at least `THRESHOLD` of the
scored mutants (killed + survived), with at least `MIN_SCORED` of them. Survivors can be
equivalent faults or untested behaviour; the summary names them so the agent can strengthen
the tests. Stdlib only at module level; cocotb is imported inside `sim.simulate`.
"""

from __future__ import annotations

import contextlib
import os
import signal
import subprocess
import time
from pathlib import Path
from typing import Any

from siliconsmith.worker import emit, sim
from siliconsmith.worker.limits import (
    LOG_LINE_MAX,
    MAX_LOG_LINES,
    MAX_MUTANTS,
    MESSAGE_MAX,
    clip,
)
from siliconsmith.worker.mutate_parse import (
    DEFAULT_COUNT,
    DEFAULT_SEED,
    MAX_COUNT,
    MIN_COUNT,
    MIN_SCORED,
    THRESHOLD,
    MutateParseError,
    kill_rate,
    parse_list,
    parse_mutate_line,
    survivors_for_result,
    verdict_for,
)

SIMULATORS = ("icarus", "verilator")
LIST_TIMEOUT_S = 60.0
PER_MUTANT_S = 45.0
DEADLINE_S = 900.0
YOSYS_TIMEOUT_S = 60.0
NETLIST_MAX_BYTES = 4 * 1024 * 1024
LIST_MAX_BYTES = 256 * 1024


class _Timeout(Exception):
    """Yosys did not finish in time."""


def _number(request: dict[str, Any], key: str, default: int, lo: int, hi: int) -> int:
    value = request.get(key, default)
    if type(value) is not int or isinstance(value, bool) or not lo <= value <= hi:
        raise ValueError(f"{key} must be an integer from {lo} to {hi}")
    return value


def _check(request: dict[str, Any]) -> tuple[str, int, int]:
    simulator = request.get("simulator", "icarus")
    if simulator not in SIMULATORS:
        raise ValueError(f"bad simulator {simulator!r}")
    count = _number(request, "count", DEFAULT_COUNT, MIN_COUNT, MAX_COUNT)
    seed = _number(request, "seed", DEFAULT_SEED, 0, 2**31 - 1)
    return str(simulator), count, seed


def _yosys(
    script: Path, log: Path, cwd: Path, timeout_s: float
) -> subprocess.CompletedProcess[str]:
    if timeout_s <= 0:
        raise _Timeout
    proc = subprocess.Popen(
        ["yosys", "-q", "-l", str(log), "-s", str(script)],
        cwd=cwd,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        errors="replace",
        start_new_session=True,
    )
    try:
        stdout, stderr = proc.communicate(timeout=timeout_s)
    except subprocess.TimeoutExpired:
        with contextlib.suppress(ProcessLookupError, PermissionError):
            os.killpg(proc.pid, signal.SIGKILL)
        with contextlib.suppress(Exception):
            proc.wait()
        raise _Timeout from None
    return subprocess.CompletedProcess(
        ["yosys", "-q", "-l", str(log), "-s", str(script)], proc.returncode, stdout, stderr
    )


def _read(path: Path, limit: int) -> str:
    try:
        with open(path, "rb") as handle:
            data = handle.read(limit + 1)
    except OSError:
        return ""
    return data[:limit].decode("utf-8", errors="replace")


def _log_tail(log: Path) -> list[str]:
    lines = [ln.rstrip() for ln in _read(log, 64 * 1024).splitlines() if ln.strip()]
    errors = [ln for ln in lines if "ERROR" in ln or "error" in ln]
    chosen = errors[:MAX_LOG_LINES] or lines[-MAX_LOG_LINES:]
    return [clip(ln, LOG_LINE_MAX) for ln in chosen]


def _tests_passed(sim_result: dict[str, Any]) -> bool:
    if sim_result.get("state") != "ran":
        return False
    tests = sim_result.get("tests") or []
    ran = [t for t in tests if t.get("outcome") != "skip"]
    if not ran:
        return False
    return all(t.get("outcome") == "pass" for t in ran)


def _tests_failed(sim_result: dict[str, Any]) -> bool:
    if sim_result.get("state") != "ran":
        return False
    tests = sim_result.get("tests") or []
    return any(t.get("outcome") in ("fail", "error") for t in tests)


def _write_script(path: Path, body: str) -> None:
    path.write_text(body, encoding="utf-8")


def _list_script(name: str, count: int, seed: int, list_path: Path) -> str:
    # `{name}/*` is every object in the core. A bare `{name}` selects only the module object,
    # so mutate -list would write an empty file. The wrapper is left out of the sample.
    return (
        f"read_verilog -sv out/project.v out/{name}.v\n"
        f"hierarchy -check -top tt_um_{name}\n"
        "proc\n"
        "opt\n"
        f"mutate -list {count} -seed {seed} -o {list_path.name} {name}/*\n"
    )


def _apply_script(name: str, command: str, out_file: Path) -> str:
    # The mutated netlist is written into the scratch folder so each mutant is simulated from
    # its own copy, not from a file in the run folder that the next mutant would overwrite.
    return (
        f"read_verilog -sv out/project.v out/{name}.v\n"
        f"hierarchy -check -top tt_um_{name}\n"
        "proc\n"
        "opt\n"
        f"{command}\n"
        f"write_verilog -noattr {out_file}\n"
    )


def _part(
    *,
    verdict: str,
    ok: bool,
    killed: int = 0,
    survived: int = 0,
    invalid: int = 0,
    timeouts: int = 0,
    listed: int = 0,
    count: int = 0,
    seed: int = 0,
    simulator: str = "icarus",
    message: str = "",
    seconds: dict[str, float] | None = None,
    survivors: list[dict[str, Any]] | None = None,
    baseline: dict[str, Any] | None = None,
    log: list[str] | None = None,
) -> dict[str, Any]:
    scored = killed + survived
    return {
        "verdict": verdict,
        "ok": ok,
        "kill_rate": kill_rate(killed, survived),
        "killed": killed,
        "survived": survived,
        "invalid": invalid,
        "timeouts": timeouts,
        "scored": scored,
        "listed": listed,
        "count": count,
        "seed": seed,
        "simulator": simulator,
        "threshold": THRESHOLD,
        "min_scored": MIN_SCORED,
        "message": clip(message, MESSAGE_MAX),
        "seconds": seconds or {},
        "survivors": survivors or [],
        "baseline": baseline,
        "log": log or [],
    }


def _baseline_summary(sim_result: dict[str, Any]) -> dict[str, Any]:
    tests = sim_result.get("tests") or []
    ran = [t for t in tests if t.get("outcome") != "skip"]
    failed = [t.get("name") for t in ran if t.get("outcome") != "pass"]
    return {
        "state": sim_result.get("state"),
        "tests_total": len(tests),
        "ran": len(ran),
        "failed": [clip(str(n), 80) for n in failed[:8] if n],
        "message": clip(str(sim_result.get("message") or ""), MESSAGE_MAX) or None,
    }


def _list_mutations(
    name: str, run_dir: Path, count: int, seed: int, timeout_s: float
) -> tuple[list[dict[str, Any]], list[str]]:
    list_path = run_dir / "mutations.txt"
    script = run_dir / "list.ys"
    log = run_dir / "list.log"
    _write_script(script, _list_script(name, count, seed, list_path))
    try:
        proc = _yosys(script, log, run_dir, timeout_s)
    except _Timeout:
        return [], [f"Yosys mutate -list did not finish in {timeout_s:.0f} s"]
    if proc.returncode != 0:
        return [], _log_tail(log) or [clip(proc.stderr.strip() or "yosys failed", LOG_LINE_MAX)]
    text = _read(list_path, LIST_MAX_BYTES)
    found = parse_list(text)[:MAX_MUTANTS]
    if found:
        return found, []
    raw = [ln.strip() for ln in text.splitlines() if ln.strip() and not ln.strip().startswith("#")]
    extra = [clip(f"unparsed: {ln}", LOG_LINE_MAX) for ln in raw[:4]]
    why = extra or ["the list file was empty"]
    return [], _log_tail(log) + why


def _apply(
    name: str, run_dir: Path, command: str, scratch: Path, timeout_s: float
) -> tuple[Path | None, list[str]]:
    try:
        parse_mutate_line(command)
    except MutateParseError as exc:
        return None, [clip(f"refusing a mutate command: {exc}", LOG_LINE_MAX)]
    scratch.mkdir(parents=True, exist_ok=True)
    script = scratch / "apply.ys"
    log = scratch / "apply.log"
    mutated = scratch / "mutated.v"
    _write_script(script, _apply_script(name, command, mutated))
    try:
        proc = _yosys(script, log, run_dir, timeout_s)
    except _Timeout:
        return None, [f"Yosys mutate apply did not finish in {timeout_s:.0f} s"]
    if proc.returncode != 0 or not mutated.is_file():
        return None, _log_tail(log) or ["Yosys did not write a mutated netlist"]
    try:
        size = mutated.stat().st_size
    except OSError:
        return None, ["the mutated netlist cannot be read"]
    if size <= 0 or size > NETLIST_MAX_BYTES:
        return None, ["the mutated netlist is empty or too large"]
    return mutated, []


def _classify(sim_result: dict[str, Any]) -> str:
    if _tests_failed(sim_result):
        return "killed"
    if _tests_passed(sim_result):
        return "survived"
    return "invalid"


def check(
    name: str,
    simulator: str,
    run_dir: Path,
    count: int,
    seed: int,
    deadline: float,
) -> dict[str, Any]:
    """List mutants, simulate each, and return the `mutation` part of the verb's result."""
    started = time.monotonic()
    tb = sim.WORK / "test" / "tb.v"
    seconds: dict[str, float] = {}

    def remaining() -> float:
        return deadline - time.monotonic()

    baseline_started = time.monotonic()
    try:
        with sim._time_limit(min(max(remaining() - 10.0, 1.0), 180.0)):
            baseline = sim.simulate(name, simulator, run_dir, None, False)
    except sim._OutOfTime:
        emit._reap_processes()
        return _part(
            verdict="timeout",
            ok=False,
            count=count,
            seed=seed,
            simulator=simulator,
            message="The original tests ran out of time, so the mutants were not tried.",
            seconds={"baseline": time.monotonic() - baseline_started},
        )
    baseline["simulator"] = simulator
    seconds["baseline"] = time.monotonic() - baseline_started
    base_facts = _baseline_summary(baseline)
    if not _tests_passed(baseline):
        why = baseline.get("message") or baseline.get("state") or "the tests did not pass"
        return _part(
            verdict="baseline_failed",
            ok=False,
            count=count,
            seed=seed,
            simulator=simulator,
            message="The original tests must pass before faults are injected: " + str(why) + ".",
            seconds=seconds,
            baseline=base_facts,
            log=list(baseline.get("log") or [])[:MAX_LOG_LINES],
        )

    list_started = time.monotonic()
    mutants, list_log = _list_mutations(
        name, run_dir, count, seed, min(max(remaining() - 5.0, 1.0), LIST_TIMEOUT_S)
    )
    seconds["list"] = time.monotonic() - list_started
    if not mutants:
        return _part(
            verdict="no_mutants",
            ok=False,
            count=count,
            seed=seed,
            simulator=simulator,
            message="Yosys mutate listed no usable faults in the core module.",
            seconds=seconds,
            baseline=base_facts,
            log=list_log,
        )

    killed = survived = invalid = timeouts = 0
    survived_items: list[dict[str, Any]] = []
    mutant_started = time.monotonic()
    left = len(mutants)
    for index, item in enumerate(mutants, start=1):
        if remaining() < 2.0:
            timeouts += left
            break
        left -= 1
        budget = min(max(remaining() / max(left + 1, 1), 5.0), PER_MUTANT_S)
        scratch = run_dir / "mutants" / f"{index:03d}"
        mutated, _apply_log = _apply(
            name, run_dir, item["command"], scratch, min(budget, YOSYS_TIMEOUT_S)
        )
        if mutated is None:
            invalid += 1
            continue
        try:
            with sim._time_limit(budget):
                result = sim.simulate(
                    name,
                    simulator,
                    run_dir,
                    None,
                    False,
                    scratch=scratch,
                    hdl_sources=[tb, mutated],
                    always=True,
                )
        except sim._OutOfTime:
            emit._reap_processes()
            timeouts += 1
            continue
        kind = _classify(result)
        if kind == "killed":
            killed += 1
        elif kind == "survived":
            survived += 1
            survived_items.append(item)
        else:
            invalid += 1
    seconds["mutants"] = time.monotonic() - mutant_started
    seconds["total"] = time.monotonic() - started
    verdict = verdict_for(killed, survived)
    rate = kill_rate(killed, survived)
    scored = killed + survived
    if verdict == "strong":
        message = (
            f"The tests caught {killed}/{scored} faults "
            f"({rate:.0%} killed, threshold {THRESHOLD:.0%})."
        )
    elif verdict == "weak":
        message = (
            f"The tests look weak: they caught {killed}/{scored} faults "
            f"({rate:.0%} killed, need {THRESHOLD:.0%})."
        )
    else:
        message = (
            f"Not enough scored faults to judge the tests "
            f"({scored} killed or survived, need {MIN_SCORED})."
        )
    return _part(
        verdict=verdict,
        ok=verdict == "strong",
        killed=killed,
        survived=survived,
        invalid=invalid,
        timeouts=timeouts,
        listed=len(mutants),
        count=count,
        seed=seed,
        simulator=simulator,
        message=message,
        seconds=seconds,
        survivors=survivors_for_result(survived_items),
        baseline=base_facts,
    )


def run(request: dict[str, Any]) -> dict[str, Any]:
    """The `mutate` verb. Returns the emit result plus a `mutation` entry (None unless emit ok)."""
    simulator, count, seed = _check(request)
    name, _frontend, _author, run_dir = emit._check_request(request)
    deadline_s = request.get("mutate_deadline_s", DEADLINE_S)
    if type(deadline_s) is not float and type(deadline_s) is not int:
        raise ValueError("mutate_deadline_s must be a number")
    deadline = time.monotonic() + max(float(deadline_s), 1.0)
    result = emit.emit(request)
    result["mutation"] = None
    if not result.get("ok"):
        return result
    result["mutation"] = check(name, simulator, run_dir, count, seed, deadline)
    return result
