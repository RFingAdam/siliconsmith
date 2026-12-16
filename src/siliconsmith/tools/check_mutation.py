# SPDX-FileCopyrightText: 2026 Adam Engelbrecht
# SPDX-License-Identifier: AGPL-3.0-or-later

"""`check_mutation`: inject Yosys `mutate` faults and report how many the cocotb tests catch.

One container call (the worker's `mutate` verb, `worker/mutate.py`): the same emit and lint as
`emit_verilog`, then the original tests, then Yosys lists faults in the core module and the same
tests run on each mutant. What comes back is untrusted: it is validated with pydantic, and `ok`
is decided from the counts alone. Only `strong` is ok: the original tests passed, at least
`MIN_SCORED` mutants were scored (killed or survived), and the tests killed at least `THRESHOLD`
of those.

The ledger records every call (stage is the verdict, or the emit stage that failed) with the
kill rate and the survivor list. Status shows Weak-test check as stale when the design or the
tests change.
"""

from __future__ import annotations

import asyncio
from typing import Annotated, Any, Literal

from mcp.server import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from mcp.types import ToolAnnotations
from pydantic import BaseModel, ConfigDict, Field, ValidationError, model_validator

from siliconsmith.context import ServerContext
from siliconsmith.frontends import Frontend, get_frontend
from siliconsmith.ledger import record_run, snapshot_digests
from siliconsmith.paths import project_lock
from siliconsmith.project import Project
from siliconsmith.result import ToolResult
from siliconsmith.runners.base import WorkerOutcome
from siliconsmith.runners.docker import ToolchainError, remove_run_dirs
from siliconsmith.tools._common import get_project
from siliconsmith.tools.emit_verilog import (
    EmitResult,
    _unreadable,
    handle_outcome,
    precheck,
    read_author,
)
from siliconsmith.worker import limits as lim
from siliconsmith.worker.mutate import DEADLINE_S
from siliconsmith.worker.mutate_parse import (
    DEFAULT_COUNT,
    DEFAULT_SEED,
    MAX_COUNT,
    MIN_COUNT,
    MIN_SCORED,
    THRESHOLD,
    kill_rate,
    verdict_for,
)

# The worker's own limit, plus a margin for emit and for reading the result.
MUTATE_DEADLINE_S = DEADLINE_S
RUN_MARGIN_S = 60.0
MUTATE_TIMEOUT_S = MUTATE_DEADLINE_S + RUN_MARGIN_S
SUMMARY_SURVIVORS = 6

Simulator = Literal["icarus", "verilator"]
Verdict = Literal[
    "strong",
    "weak",
    "too_few",
    "no_mutants",
    "baseline_failed",
    "timeout",
    "error",
]


class _Strict(BaseModel):
    model_config = ConfigDict(strict=True, extra="ignore")


class _Survivor(_Strict):
    mode: str = Field(max_length=lim.MUTATE_MODE_MAX)
    module: str = Field(default="", max_length=lim.MUTATE_CELL_MAX)
    src: str | None = Field(default=None, max_length=lim.MUTATE_SRC_MAX)
    description: str = Field(max_length=lim.MUTATE_SRC_MAX + lim.MUTATE_MODE_MAX + 20)
    cell: str | None = Field(default=None, max_length=lim.MUTATE_CELL_MAX)
    port: str | None = Field(default=None, max_length=lim.MUTATE_PORT_MAX)
    wire: str | None = Field(default=None, max_length=lim.MUTATE_WIRE_MAX)
    portbit: int | None = None
    wirebit: int | None = None
    ctrlbit: int | None = None


class _Baseline(_Strict):
    state: str | None = Field(default=None, max_length=40)
    tests_total: int = Field(default=0, ge=0)
    ran: int = Field(default=0, ge=0)
    failed: list[Annotated[str, Field(max_length=80)]] = Field(default_factory=list, max_length=8)
    message: str | None = Field(default=None, max_length=lim.MESSAGE_MAX)


class _Mutation(_Strict):
    """The `mutate` verb's verdict, as the host accepts it (see `worker/mutate.py`)."""

    verdict: Verdict
    ok: bool
    kill_rate: float | None = Field(default=None, ge=0, le=1)
    killed: int = Field(default=0, ge=0, le=lim.MAX_MUTANTS)
    survived: int = Field(default=0, ge=0, le=lim.MAX_MUTANTS)
    invalid: int = Field(default=0, ge=0, le=lim.MAX_MUTANTS)
    timeouts: int = Field(default=0, ge=0, le=lim.MAX_MUTANTS)
    scored: int = Field(default=0, ge=0, le=lim.MAX_MUTANTS)
    listed: int = Field(default=0, ge=0, le=lim.MAX_MUTANTS)
    count: int = Field(default=0, ge=0, le=lim.MAX_MUTANTS)
    seed: int = Field(default=0, ge=0)
    simulator: Simulator = "icarus"
    threshold: float = Field(default=THRESHOLD, ge=0, le=1)
    min_scored: int = Field(default=MIN_SCORED, ge=1)
    message: str = Field(default="", max_length=lim.MESSAGE_MAX)
    seconds: dict[Annotated[str, Field(max_length=20)], float] = Field(
        default_factory=dict, max_length=8
    )
    survivors: list[_Survivor] = Field(default_factory=list, max_length=lim.MAX_SURVIVORS)
    baseline: _Baseline | None = None
    log: list[Annotated[str, Field(max_length=lim.LOG_LINE_MAX)]] = Field(
        default_factory=list, max_length=lim.MAX_LOG_LINES
    )

    @model_validator(mode="after")
    def _consistent(self) -> _Mutation:
        # Only `strong` is ok, and a strong verdict must be backed by the counts. A result that
        # contradicts itself is never believed.
        if self.ok != (self.verdict == "strong"):
            raise ValueError("ok does not match the verdict")
        if self.killed + self.survived != self.scored:
            raise ValueError("scored does not match killed and survived")
        expected = verdict_for(self.killed, self.survived)
        if self.verdict == "strong" and expected != "strong":
            raise ValueError("a strong verdict is not supported by the counts")
        if self.verdict == "weak" and expected != "weak":
            raise ValueError("a weak verdict is not supported by the counts")
        if self.verdict == "too_few" and expected != "too_few":
            raise ValueError("a too_few verdict is not supported by the counts")
        if self.verdict == "strong":
            rate = kill_rate(self.killed, self.survived)
            if rate is None or rate < THRESHOLD or self.scored < MIN_SCORED:
                raise ValueError("a strong verdict is not supported by the counts")
        return self


class _MutateResult(EmitResult):
    """The `mutate` verb's result: the emit result plus the mutation verdict."""

    mutation: _Mutation | None = None


def _failure(
    frontend: Frontend,
    project: Project,
    lines: list[str],
    *,
    stage: str,
    hints: list[str],
    simulator: str = "icarus",
    **details: Any,
) -> ToolResult:
    return ToolResult.from_lines(
        False,
        lines,
        details={
            "stage": stage,
            "sim": simulator,
            "filtered": False,
            "frontend": frontend.key,
            "top": f"tt_um_{project.name}",
            "mutation": None,
            **details,
        },
        next_hints=hints,
    )


def _from_emit_failure(emit_result: ToolResult, simulator: str) -> ToolResult:
    """Re-word a failed emit step for `check_mutation` (the checks are `emit_verilog`'s)."""
    lines = emit_result.summary.splitlines()
    head = (
        "check_mutation stopped before injecting faults: the design did not pass the emit and "
        "lint step (the same checks as emit_verilog)."
    )
    rest = lines[1:] if lines and lines[0].startswith("emit_verilog failed") else lines
    hints = [h.replace("emit_verilog", "check_mutation") for h in emit_result.next_hints]
    return ToolResult.from_lines(
        False,
        [head, *rest],
        details={
            "sim": simulator,
            "filtered": False,
            "mutation": None,
            **emit_result.details,
        },
        artifacts=emit_result.artifacts,
        next_hints=hints,
    )


def _facts(mutation: _Mutation) -> dict[str, Any]:
    return {
        "verdict": mutation.verdict,
        "kill_rate": mutation.kill_rate,
        "killed": mutation.killed,
        "survived": mutation.survived,
        "invalid": mutation.invalid,
        "timeouts": mutation.timeouts,
        "scored": mutation.scored,
        "listed": mutation.listed,
        "count": mutation.count,
        "seed": mutation.seed,
        "threshold": mutation.threshold,
        "min_scored": mutation.min_scored,
    }


def _survivor_lines(mutation: _Mutation) -> list[str]:
    if not mutation.survivors:
        return []
    shown = mutation.survivors[:SUMMARY_SURVIVORS]
    lines = [
        "Faults the tests did not catch (a test that still passes may not check that behaviour):"
    ]
    lines += [f"  {item.description}" for item in shown]
    extra = len(mutation.survivors) - len(shown)
    if extra > 0:
        lines.append(f"  … {extra} more in details.survivors")
    return lines


def _verdict_result(
    project: Project,
    frontend: Frontend,
    mutation: _Mutation,
    emit_result: ToolResult,
) -> ToolResult:
    top = f"tt_um_{project.name}"
    facts = _facts(mutation)
    details: dict[str, Any] = {
        "stage": mutation.verdict,
        "sim": mutation.simulator,
        "filtered": False,
        "frontend": frontend.key,
        "top": top,
        "verdict": mutation.verdict,
        "kill_rate": mutation.kill_rate,
        "killed": mutation.killed,
        "survived": mutation.survived,
        "invalid": mutation.invalid,
        "timeouts": mutation.timeouts,
        "scored": mutation.scored,
        "listed": mutation.listed,
        "count": mutation.count,
        "seed": mutation.seed,
        "threshold": mutation.threshold,
        "min_scored": mutation.min_scored,
        "message": mutation.message,
        "seconds": mutation.seconds,
        "survivors": [item.model_dump() for item in mutation.survivors],
        "baseline": mutation.baseline.model_dump() if mutation.baseline else None,
        "log": list(mutation.log),
        "mutation": facts,
        "lint": emit_result.details.get("lint", []),
    }
    pct = f"{mutation.kill_rate:.0%}" if mutation.kill_rate is not None else "n/a"
    scored = mutation.scored
    if mutation.verdict == "timeout":
        details["stage"] = "mutate_timeout"
    if mutation.verdict == "strong":
        lines = [
            f"The tests look strong: they caught {mutation.killed}/{scored} faults "
            f"({pct} killed, threshold {THRESHOLD:.0%}).",
            mutation.message,
            *(_survivor_lines(mutation) or ["No surviving faults in the sample."]),
        ]
        hints = ["Call status to see the checks that are still open."]
        return ToolResult.from_lines(
            True,
            lines,
            details=details,
            artifacts=list(emit_result.artifacts),
            next_hints=hints,
        )
    if mutation.verdict == "weak":
        lines = [
            f"The tests look weak: they caught {mutation.killed}/{scored} faults "
            f"({pct} killed, need {THRESHOLD:.0%}).",
            "A test that still passes after a fault may not be checking that behaviour.",
            *_survivor_lines(mutation),
        ]
        return ToolResult.from_lines(
            False,
            lines,
            details=details,
            next_hints=[
                "Write a test that would fail if the surviving signal were wrong (check the "
                "outputs the design actually drives, including uio_out and uio_oe if they stay "
                "at 0), then call check_mutation again."
            ],
        )
    if mutation.verdict == "baseline_failed":
        failed = ", ".join((mutation.baseline.failed if mutation.baseline else [])[:4]) or "a test"
        lines = [
            "The original tests must pass before faults are injected.",
            mutation.message or f"The tests did not pass ({failed}).",
        ]
        return ToolResult.from_lines(
            False,
            lines,
            details=details,
            next_hints=[
                "Call run_tests and fix the failing tests, then call check_mutation again."
            ],
        )
    if mutation.verdict == "no_mutants":
        return ToolResult.from_lines(
            False,
            [
                "Yosys mutate listed no usable faults in the core module.",
                mutation.message or "There is nothing to score.",
                *mutation.log[:3],
            ],
            details=details,
            next_hints=[
                "The core may be too small or too simple for this sample. Try a larger count, "
                "or add logic the tests actually check, then call check_mutation again."
            ],
        )
    if mutation.verdict == "too_few":
        lines = [
            f"Not enough scored faults to judge the tests ({scored} killed or survived, "
            f"need {MIN_SCORED}).",
            mutation.message,
        ]
        if mutation.invalid or mutation.timeouts:
            lines.append(
                f"{mutation.invalid} mutant(s) did not simulate and {mutation.timeouts} ran "
                "out of time; those are not scored."
            )
        return ToolResult.from_lines(
            False,
            lines,
            details=details,
            next_hints=[
                "Call check_mutation again with a larger count, or make the tests faster so "
                "more mutants finish."
            ],
        )
    if mutation.verdict == "timeout":
        return ToolResult.from_lines(
            False,
            [
                "The mutation check ran out of time, so the tests were not judged.",
                mutation.message or "This is NOT a pass.",
            ],
            details=details,
            next_hints=["Make the tests faster, or call check_mutation with a smaller count."],
        )
    return ToolResult.from_lines(
        False,
        [
            "The mutation check failed: " + (mutation.message or "the worker reported an error."),
            *mutation.log[:3],
        ],
        details=details,
        next_hints=[
            "Call run_tests to see whether the original tests still pass, then call "
            "toolchain_info and check that the toolchain image matches this version."
        ],
    )


def _handle(
    ctx: ServerContext,
    project: Project,
    frontend: Frontend,
    author: str,
    simulator: str,
    outcome: WorkerOutcome,
) -> ToolResult:
    if outcome.timed_out:
        return _failure(
            frontend,
            project,
            [
                f"The mutation check ran out of time: the container call did not finish in "
                f"{MUTATE_TIMEOUT_S:.0f} s and was stopped.",
                "This is NOT a pass.",
            ],
            stage="timeout",
            hints=["Make the tests faster, or call check_mutation with a smaller count."],
            simulator=simulator,
            timed_out=True,
        )
    emit_report = handle_outcome(ctx, project, frontend, author, outcome)
    if not emit_report.ok:
        return _from_emit_failure(emit_report, simulator)
    assert outcome.result is not None
    try:
        result = _MutateResult.model_validate(outcome.result)
    except ValidationError:
        return _unreadable(frontend, project, outcome, "the mutation result has the wrong shape")
    mutation = result.mutation
    if mutation is None:
        return _unreadable(frontend, project, outcome, "the result has no mutation verdict")
    if mutation.simulator != simulator:
        return _unreadable(frontend, project, outcome, "the result names a different simulator")
    return _verdict_result(project, frontend, mutation, emit_report)


def check_mutation(
    ctx: ServerContext,
    project_name: str,
    simulator: Simulator = "icarus",
    count: int = DEFAULT_COUNT,
    seed: int = DEFAULT_SEED,
) -> ToolResult:
    if not MIN_COUNT <= count <= MAX_COUNT:
        raise ToolError(f"count must be an integer from {MIN_COUNT} to {MAX_COUNT}")
    if type(count) is not int or isinstance(count, bool):
        raise ToolError(f"count must be an integer from {MIN_COUNT} to {MAX_COUNT}")
    if type(seed) is not int or isinstance(seed, bool) or seed < 0 or seed > 2**31 - 1:
        raise ToolError("seed must be an integer from 0 to 2147483647")
    project = get_project(ctx, project_name)
    frontend = get_frontend(project.frontend)
    with project_lock(project.dir):
        before = snapshot_digests(project, ctx.image)
        result = _locked(ctx, project, frontend, simulator, count, seed)
        return record_run(project, ctx.image, "check_mutation", result, before)


def _locked(
    ctx: ServerContext,
    project: Project,
    frontend: Frontend,
    simulator: Simulator,
    count: int,
    seed: int,
) -> ToolResult:
    author = read_author(project)
    early = precheck(project, frontend)
    if early is not None:
        return _from_emit_failure(early, simulator)
    request: dict[str, Any] = {
        **frontend.worker_request(project.name, author),
        "simulator": simulator,
        "count": count,
        "seed": seed,
        "mutate_deadline_s": MUTATE_DEADLINE_S,
    }
    try:
        try:
            outcome = ctx.get_runner().run(
                "mutate", request, project_dir=project.dir, timeout_s=MUTATE_TIMEOUT_S
            )
        except ToolchainError as exc:
            raise ToolError(str(exc)) from exc
        return _handle(ctx, project, frontend, author, simulator, outcome)
    finally:
        remove_run_dirs(project.dir / "build")


DESCRIPTION = """\
Check whether the project's cocotb tests actually exercise the design, by injecting faults \
(Yosys mutate) into the core module and rerunning the same tests. The tool first does what \
emit_verilog does; only if that is ok does it run the original tests, list a sample of faults \
(default 16, between 4 and 32, seed 1) and simulate each mutant. ok is true only when the \
original tests pass and the tests kill at least 70% of the scored mutants (killed = a test \
failed; survived = every test still passed), with at least 4 scored. Invalid and timed-out \
mutants are not scored. The first line of the summary is one of: "The tests look strong: ..." \
(ok is true), "The tests look weak: ..." (ok is false; it names surviving faults so you can \
write a test that would catch them), "The original tests must pass before faults are injected.", \
"Not enough scored faults ...", or "Yosys mutate listed no usable faults ...". Survivors can be \
equivalent faults or untested behaviour (for example uio_out tied to 0 that no test reads). \
It does not prove the design is right, only that the tests notice these faults. Typical time: \
a minute or two for a small design (a counter) on Icarus; each mutant is a fresh simulate. \
Status shows Weak-test check as stale when the design or the tests change.
"""


def register(server: MCPServer, ctx: ServerContext) -> None:
    @server.tool(
        name="check_mutation",
        description=DESCRIPTION,
        annotations=ToolAnnotations(read_only_hint=False, destructive_hint=True),
    )
    async def check_mutation_tool(
        project: str,
        simulator: Simulator = "icarus",
        count: int = DEFAULT_COUNT,
        seed: int = DEFAULT_SEED,
    ) -> ToolResult:
        return await asyncio.to_thread(check_mutation, ctx, project, simulator, count, seed)
