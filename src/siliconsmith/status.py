# SPDX-FileCopyrightText: 2026 Adam Engelbrecht
# SPDX-License-Identifier: AGPL-3.0-or-later
#
# Under section 7 of the GNU AGPL version 3, you are granted the additional
# permission in OUTPUT-EXCEPTION.md: files this module writes into a user's
# project, and the text it copies into them, may be used under Apache-2.0.

"""Derived validation status and the generated `docs/verification.md` (PLAN.md section 5.7).

`compute_status` works out the state of every step from the current project files and the
ledger's facts. It reads files but never runs anything, so it needs no Docker. Each step has its
own inputs (see `ledger.py` for the digests), so editing a file makes stale only the steps that
depend on it. The `status` tool and the `siliconsmith status` command both call `refresh_status`,
so they print the same table and write the same file.

The steps are data per track (`DIGITAL_STEPS`); the analog and acoustic tracks add their own
lists later.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, replace
from typing import Any, Literal

from mcp.server.mcpserver.exceptions import ToolError

from siliconsmith._version import __version__
from siliconsmith.covers import coverage
from siliconsmith.ledger import (
    Digests,
    Ledger,
    LedgerLoad,
    RunRecord,
    compute_digests,
    load_ledger,
)
from siliconsmith.paths import atomic_write, project_lock
from siliconsmith.project import Project
from siliconsmith.spec import Spec, read_spec
from siliconsmith.tt_sync import files_match_spec

DOC_REL = "docs/verification.md"
SIMULATORS = ("icarus", "verilator")
SIM_NAMES = {"icarus": "Icarus", "verilator": "Verilator"}
# Stages of the emit pipeline. A run that got to `build` or beyond had clean lint.
# `synthesize` records use "too_big" (stopped before abc), "synth_failed" (Yosys or a netlist check
# failed) and "synth" (ran to the end) after a clean lint, so they count as lint clean as well.
# `check_mutation` records that reached the check already passed emit/lint (`timeout` is the
# host killing the container, so it is not lint-clean; `mutate_timeout` is the worker stopping).
MUTATE_CLEAN_STAGES = frozenset(
    {
        "strong",
        "weak",
        "too_few",
        "no_mutants",
        "baseline_failed",
        "error",
        "mutate_timeout",
    }
)
LINT_CLEAN_STAGES = frozenset(
    {"done", "build", "sim", "synth", "too_big", "synth_failed", *MUTATE_CLEAN_STAGES}
)
CHECK_STAGES = frozenset({"elaborate", "ports", "lint", *LINT_CLEAN_STAGES})
MAX_EVIDENCE = 90

State = Literal["pass", "fail", "stale", "not_run", "not_available"]


@dataclass(frozen=True)
class Step:
    key: str
    title: str
    proves: str  # plain English, short enough for one table row
    milestone: str | None = None  # set for steps that are not built yet


DIGITAL_STEPS: tuple[Step, ...] = (
    Step("spec_valid", "Spec valid", "spec.yaml has every required field and is well formed"),
    Step("spec_approved", "Spec approved", "The owner agrees the spec says what they want"),
    Step("check", "Verilog check", "The design turns into Verilog that lints clean"),
    Step("sim_icarus", "Simulation: Icarus", "The tests pass on the Icarus simulator"),
    Step("sim_verilator", "Simulation: Verilator", "The tests pass on the Verilator simulator"),
    Step(
        "coverage",
        "Requirement coverage",
        "Every requirement is named by a passing test's Covers: tag on both",
    ),
    Step(
        "synthesis",
        "Synthesis",
        "The design turns into sky130 gates with no accidental latch or wiring problem",
    ),
    Step(
        "gate_sim",
        "Gate-level simulation",
        "The tests still pass on those gates, so reset and start-up behave",
    ),
    Step(
        "equivalence",
        "Equivalence",
        "The gates are proven to do the same thing as the Verilog design",
    ),
    Step(
        "mutation",
        "Weak-test check",
        "The tests catch most injected faults",
    ),
    Step("layout", "Layout signoff", "The layout fits the tile and passes the rules", "M2"),
    Step("tt_precheck", "Tiny Tapeout checks", "Tiny Tapeout's own checks accept it", "M3"),
    Step("bring_up", "Silicon bring-up", "The made chip works on the demo board"),
)


@dataclass(frozen=True)
class StepStatus:
    number: int
    key: str
    title: str
    proves: str
    state: State
    evidence: str
    date: str | None = None

    def as_dict(self) -> dict[str, Any]:
        return {
            "number": self.number,
            "key": self.key,
            "title": self.title,
            "proves": self.proves,
            "state": self.state,
            "evidence": self.evidence,
            "date": self.date,
        }


@dataclass(frozen=True)
class StatusReport:
    project: str
    steps: list[StepStatus]
    ledger_problem: str | None = None
    doc_problem: str | None = None

    def table(self) -> str:
        return "\n".join(table_lines(self.steps))

    def summary_lines(self) -> list[str]:
        lines = table_lines(self.steps)
        if self.ledger_problem:
            lines.append(f"Note: {self.ledger_problem}; treating it as empty.")
        if self.doc_problem:
            lines.append(f"Note: docs/verification.md was not updated ({self.doc_problem}).")
        return lines


# -- helpers -------------------------------------------------------------------------------


_MARKUP = str.maketrans({"|": "/", "<": "(", "[": "(", ">": ")", "]": ")", "`": "'"})


def _clip(text: str, limit: int = MAX_EVIDENCE) -> str:
    # Evidence can hold agent-chosen names, and the document is Markdown (which allows HTML).
    text = "".join(ch if ch.isprintable() else " " for ch in text)
    text = " ".join(text.translate(_MARKUP).split())
    return text if len(text) <= limit else text[: limit - 1] + "…"


def _when(at: str | None) -> str | None:
    """`2026-11-12T14:03:05Z` -> `2026-11-12 14:03 UTC`."""
    if not at:
        return None
    return at[:16].replace("T", " ") + " UTC"


def _ranges(ids: list[str]) -> str:
    return ", ".join(ids) if len(ids) <= 4 else f"{ids[0]}..{ids[-1]}"


@dataclass(frozen=True)
class _Facts:
    project: Project
    image: str
    ledger: Ledger
    digests: Digests
    spec: Spec | None
    spec_errors: str | None  # why spec.yaml is not usable, or None


def _latest(runs: list[RunRecord], keep: Callable[[RunRecord], bool]) -> RunRecord | None:
    for run in reversed(runs):
        if keep(run):
            return run
    return None


def _ran(run: RunRecord) -> list[Any]:
    return [t for t in run.tests if t.outcome != "skip"]


def _latest_full(runs: list[RunRecord], sim: str) -> RunRecord | None:
    """The latest unfiltered RTL run_tests run on `sim` in which at least one test ran.

    Gate-level runs are skipped: they never change the RTL simulation rows or coverage.
    """
    return _latest(
        runs,
        lambda r: (
            r.tool == "run_tests" and r.sim == sim and not r.gl and not r.filtered and bool(_ran(r))
        ),
    )


# A gate-level run that stopped before or at the simulator still says something about the gates:
# the stage it stopped at is a failure of this step. A run that failed the emit step says nothing.
GL_FAILURE_STAGES = frozenset({"synth_failed", "too_big", "timeout", "build"})


def _latest_full_gl(runs: list[RunRecord]) -> RunRecord | None:
    """The latest unfiltered gate-level run_tests run that got as far as synthesis."""
    return _latest(
        runs,
        lambda r: (
            r.tool == "run_tests"
            and r.gl
            and r.sim == "icarus"
            and not r.filtered
            and (bool(_ran(r)) or r.stage in GL_FAILURE_STAGES)
        ),
    )


# -- the steps -----------------------------------------------------------------------------


def _spec_valid(f: _Facts) -> tuple[State, str, str | None]:
    if f.spec is not None:
        ids = f.spec.requirement_ids()
        return "pass", f"{len(ids)} requirement(s): {_ranges(ids)}", None
    missing = f.spec_errors is not None and "not found" in f.spec_errors
    return ("not_run" if missing else "fail"), _clip(f.spec_errors or "spec.yaml is invalid"), None


def _spec_approved(f: _Facts) -> tuple[State, str, str | None]:
    approval = f.ledger.approval
    if approval is None:
        return "not_run", "Not approved yet: the owner runs `siliconsmith approve <dir>`", None
    who, when = approval.approved_by, _when(approval.at)
    if approval.spec_sha256 == f.digests.spec:
        return "pass", _clip(f"Approved by {who}"), when
    return "stale", _clip(f"spec.yaml changed since {who} approved it"), when


def _check(f: _Facts) -> tuple[State, str, str | None]:
    # check_equivalence records are about the netlist only and never move this row.
    run = _latest(
        f.ledger.runs, lambda r: r.stage in CHECK_STAGES and r.tool != "check_equivalence"
    )
    if run is None:
        return "not_run", "Call emit_verilog to generate and lint the Verilog", None
    when = _when(run.at)
    name = f"{run.tool} gl" if run.gl else f"{run.tool} {run.sim}" if run.sim else run.tool
    if run.digests.check != f.digests.check:
        return "stale", _clip(f"Design files changed since {name} last ran"), when
    if run.stage in LINT_CLEAN_STAGES:
        return "pass", f"{name}: Verilog generated and lint clean", when
    return "fail", f"{name} failed at the {run.stage} stage", when


def _sim_step(sim: str) -> Callable[[_Facts], tuple[State, str, str | None]]:
    def step(f: _Facts) -> tuple[State, str, str | None]:
        run = _latest_full(f.ledger.runs, sim)
        if run is None:
            return "not_run", f"Call run_tests on {sim} without a test_filter", None
        when = _when(run.at)
        if run.digests.sim != f.digests.sim:
            return "stale", _clip(f"Design or test files changed since run_tests {sim}"), when
        ran = _ran(run)
        passed = [t for t in ran if t.outcome == "pass"]
        if run.ok:
            return "pass", f"run_tests {sim}: {len(passed)}/{len(ran)} passed", when
        failed = [t.name for t in ran if t.outcome != "pass"]
        return (
            "fail",
            _clip(
                f"run_tests {sim}: {len(passed)}/{len(ran)} passed; failed: " + ", ".join(failed)
            ),
            when,
        )

    return step


def _coverage(f: _Facts) -> tuple[State, str, str | None]:
    if f.spec is None:
        return "not_run", "Needs a valid spec.yaml", None
    runs: dict[str, RunRecord] = {}
    for sim in SIMULATORS:
        run = _latest_full(f.ledger.runs, sim)
        if run is not None:
            runs[sim] = run
    missing = [SIM_NAMES[s] for s in SIMULATORS if s not in runs]
    if missing:
        return "not_run", "Needs a full run_tests on " + " and ".join(missing), None
    when = _when(max(r.at for r in runs.values()))
    if any(
        r.digests.sim != f.digests.sim or r.digests.spec != f.digests.spec for r in runs.values()
    ):
        return "stale", "Spec, design or test files changed since the last full runs", when
    broken = [SIM_NAMES[s] for s, r in runs.items() if not r.ok]
    if broken:
        return "fail", "The latest full run failed on " + " and ".join(broken), when
    ids = f.spec.requirement_ids()
    covered_on = [
        set(coverage(ids, [t.model_dump() for t in r.tests]).covered) for r in runs.values()
    ]
    both = covered_on[0] & covered_on[1]
    uncovered = [i for i in ids if i not in both]
    if uncovered:
        return "fail", _clip(f"{_ranges(uncovered)} not covered by a test passing on both"), when
    return "pass", f"All {len(ids)} requirement(s) covered on both simulators", when


def _synthesis(f: _Facts) -> tuple[State, str, str | None]:
    run = _latest(f.ledger.runs, lambda r: r.tool == "synthesize")
    if run is None:
        return "not_run", "Call synthesize to turn the design into sky130 gates", None
    when = _when(run.at)
    if run.digests.synth is None or run.digests.synth != f.digests.synth:
        return "stale", "Design, src/config.json or info.yaml changed since synthesize", when
    if f.spec is not None and not files_match_spec(f.project, f.spec):
        return "stale", "spec.yaml clock or tiles changed; call synthesize", when
    if not run.ok:
        what = {
            "timeout": "ran out of time",
            "too_big": "stopped: the design is too big for its tile",
            "synth_failed": "found a problem in the gates",
        }.get(run.stage, f"failed at the {run.stage} stage")
        return "fail", _clip(f"synthesize {what}"), when
    facts = run.synth
    if facts is None or facts.cells is None or facts.area_um2 is None:
        return "pass", "synthesize: the design turned into sky130 gates", when
    text = f"synthesize: {facts.cells} cells, {facts.area_um2:.0f} um2"
    if facts.utilization is not None and facts.tiles:
        text += (
            f", about {facts.utilization * 100:.0f}% of the {facts.tiles} cell budget (estimate)"
        )
    return "pass", _clip(text), when


def _gate_sim(f: _Facts) -> tuple[State, str, str | None]:
    run = _latest_full_gl(f.ledger.runs)
    if run is None:
        return "not_run", "Call run_tests with simulator icarus and gl=True, no test_filter", None
    when = _when(run.at)
    if run.digests.sim != f.digests.sim or run.digests.synth != f.digests.synth:
        return "stale", "Design, test, config or info files changed since the gate-level run", when
    if f.spec is not None and not files_match_spec(f.project, f.spec):
        return "stale", "spec.yaml clock or tiles changed; run the gate-level test again", when
    ran = _ran(run)
    passed = [t for t in ran if t.outcome == "pass"]
    if run.ok:
        return "pass", f"run_tests gl: {len(passed)}/{len(ran)} passed on the sky130 netlist", when
    if not ran:
        what = {
            "timeout": "ran out of time",
            "too_big": "stopped: the design is too big for its tile",
            "synth_failed": "stopped: synthesis found a problem in the gates",
            "build": "could not build the netlist",
        }.get(run.stage, f"stopped at the {run.stage} stage")
        return "fail", _clip(f"run_tests gl {what}"), when
    failed = [t.name for t in ran if t.outcome != "pass"]
    return (
        "fail",
        _clip(f"run_tests gl: {len(passed)}/{len(ran)} passed; failed: " + ", ".join(failed)),
        when,
    )


# A check_equivalence run that stopped at the emit or lint step says nothing about the netlist.
EQUIV_STAGES = frozenset(
    {
        "equivalent",
        "not_equivalent",
        "not_proven",
        "equiv_error",
        "synth_failed",
        "too_big",
        "timeout",
    }
)
EQUIV_REASONS = {
    "rtl_initial_value": "the RTL relies on initial values",
    "initial_values": "the RTL keeps initial values that reset does not set",
    "unreadable_counterexample": "a difference was found but could not be read",
    "xz_constant": "the netlist has an unknown (x or z) constant",
    "power_up_dependent": "a value depends on registers that reset does not set",
    "base_case": "a value depends on registers that reset does not set",
    "unproven_points": "some points could not be proven",
    "unpaired_outputs": "some outputs could not be matched by name",
    "time_limit": "it ran out of time",
    "guard_clocking": "a latch or a clock the proof cannot model",
    "guard_tristate": "tri-state logic is not supported",
    "guard_async_set_reset": "a flip-flop with async set and reset is not supported",
    "guard_sim_synth_differ": "the RTL uses a construct a simulator and synthesis read differently",
    "state_check_unusable": "a register could not be checked for initial values",
    "guard_include": "the RTL uses `include, which the check cannot read",
}


def _equivalence(f: _Facts) -> tuple[State, str, str | None]:
    run = _latest(
        f.ledger.runs, lambda r: r.tool == "check_equivalence" and r.stage in EQUIV_STAGES
    )
    if run is None:
        return "not_run", "Call check_equivalence to compare the gates with the RTL", None
    when = _when(run.at)
    if run.digests.synth is None or run.digests.synth != f.digests.synth:
        return "stale", "Design, src/config.json or info.yaml changed since check_equivalence", when
    if f.spec is not None and not files_match_spec(f.project, f.spec):
        return "stale", "spec.yaml clock or tiles changed; call check_equivalence", when
    facts = run.equiv
    verdict = facts.verdict if facts is not None else None
    # Pass needs all three: the run's ok, the verdict and the stage. A not proven or error
    # result is a fail here, and never reads as pass.
    if run.ok and verdict == "equivalent" and run.stage == "equivalent":
        assert facts is not None
        how = f" ({facts.method})" if facts.method else ""
        return "pass", _clip(f"check_equivalence: the gates match the RTL{how}"), when
    reason = EQUIV_REASONS.get(facts.reason or "", "") if facts is not None else ""
    if run.stage == "not_equivalent":
        text = "check_equivalence: the gates do NOT match the RTL" + (
            f" ({reason})" if reason else ""
        )
    elif run.stage == "not_proven":
        text = "check_equivalence: not proven, which is NOT a pass" + (
            f" ({reason})" if reason else ""
        )
    elif run.stage == "equiv_error":
        text = "check_equivalence: the check itself failed"
    else:
        what = {
            "timeout": "ran out of time",
            "too_big": "stopped: the design is too big for its tile",
            "synth_failed": "stopped: synthesis found a problem in the gates",
        }.get(run.stage, f"stopped at the {run.stage} stage")
        text = f"check_equivalence {what}"
    return "fail", _clip(text), when


# A check_mutation run that stopped at the emit or lint step says nothing about the tests.
MUTATE_STAGES = frozenset({*MUTATE_CLEAN_STAGES, "timeout"})


def _mutation(f: _Facts) -> tuple[State, str, str | None]:
    run = _latest(f.ledger.runs, lambda r: r.tool == "check_mutation" and r.stage in MUTATE_STAGES)
    if run is None:
        return "not_run", "Call check_mutation to score the tests", None
    when = _when(run.at)
    if run.digests.sim is None or run.digests.sim != f.digests.sim:
        return "stale", "Design or test files changed since check_mutation", when
    facts = run.mutation
    verdict = facts.verdict if facts is not None else None
    if run.ok and verdict == "strong" and run.stage == "strong":
        assert facts is not None
        killed, scored = facts.killed, facts.scored
        if killed is not None and scored is not None:
            pct = f"{facts.kill_rate:.0%}" if facts.kill_rate is not None else ""
            how = f" ({pct} killed)" if pct else ""
            return (
                "pass",
                _clip(f"check_mutation: tests caught {killed}/{scored} faults{how}"),
                when,
            )
        return "pass", "check_mutation: the tests caught most injected faults", when
    if run.stage == "weak":
        killed = facts.killed if facts is not None else None
        scored = facts.scored if facts is not None else None
        if killed is not None and scored is not None:
            text = f"check_mutation: tests look weak ({killed}/{scored} faults caught)"
        else:
            text = "check_mutation: the tests look weak"
        return "fail", _clip(text), when
    if run.stage == "baseline_failed":
        return "fail", "check_mutation: the original tests did not pass", when
    if run.stage == "no_mutants":
        return "fail", "check_mutation: Yosys listed no usable faults", when
    if run.stage == "too_few":
        return "fail", "check_mutation: not enough scored faults to judge the tests", when
    if run.stage in ("timeout", "mutate_timeout"):
        return "fail", "check_mutation: ran out of time", when
    if run.stage == "error":
        return "fail", "check_mutation: the check itself failed", when
    return "fail", _clip(f"check_mutation stopped at the {run.stage} stage"), when


Evaluator = Callable[[_Facts], tuple[State, str, str | None]]


def _bring_up(_f: _Facts) -> tuple[State, str, str | None]:
    # Owner step: generated microcotb tests stay unverified until run on hardware.
    # No MCP tool and no ledger record can mark this pass (do not fake silicon results).
    return (
        "not_run",
        "Owner step: run microcotb tests on the demo board; unverified until hardware",
        None,
    )


EVALUATORS: dict[str, Evaluator] = {
    "spec_valid": _spec_valid,
    "spec_approved": _spec_approved,
    "check": _check,
    "sim_icarus": _sim_step("icarus"),
    "sim_verilator": _sim_step("verilator"),
    "coverage": _coverage,
    "synthesis": _synthesis,
    "gate_sim": _gate_sim,
    "equivalence": _equivalence,
    "mutation": _mutation,
    "bring_up": _bring_up,
}


def compute_status(
    project: Project, image: str, steps: tuple[Step, ...] = DIGITAL_STEPS
) -> StatusReport:
    """Work out every step's state. The caller holds the project lock (or accepts a race)."""
    loaded: LedgerLoad = load_ledger(project.dir)
    spec, spec_errors = read_spec(project.dir)
    facts = _Facts(
        project, image, loaded.ledger, compute_digests(project, image), spec, spec_errors
    )
    out: list[StepStatus] = []
    for number, step in enumerate(steps, start=1):
        if step.milestone is not None:
            state: State = "not_available"
            evidence, date = f"Comes with milestone {step.milestone}", None
        else:
            state, evidence, date = EVALUATORS[step.key](facts)
        out.append(StepStatus(number, step.key, step.title, step.proves, state, evidence, date))
    return StatusReport(project.name, out, loaded.problem)


# -- rendering -----------------------------------------------------------------------------


def _state_text(state: State) -> str:
    return state.replace("_", " ")


def table_lines(steps: list[StepStatus]) -> list[str]:
    lines = [
        "| Step | What it proves | Status | Evidence | Date |",
        "|---|---|---|---|---|",
    ]
    for s in steps:
        lines.append(
            f"| {s.number}. {s.title} | {s.proves} | {_state_text(s.state)} | "
            f"{_clip(s.evidence)} | {s.date or '-'} |"
        )
    return lines


def render_document(report: StatusReport) -> str:
    """The text of `docs/verification.md`. It has no clock reading, so it is reproducible."""
    parts = [
        "<!-- Generated by Siliconsmith. Do not edit: changes are overwritten. -->",
        "",
        f"# Verification status: {report.project}",
        "",
        f"This file is generated (Siliconsmith {__version__}). Refresh it with the `status` tool "
        "or `siliconsmith status <project folder>`. It shows which checks have passed for the "
        "files as they are now.",
        "",
        *table_lines(report.steps),
        "",
        "How to read the Status column:",
        "",
        "- **pass**: this check passed on the current files.",
        "- **fail**: this check ran on the current files and failed.",
        "- **stale**: it passed or failed before, but a file it depends on has changed since. "
        "Run it again.",
        "- **not run**: nothing has been recorded for this step yet.",
        "- **not available**: the step belongs to a later milestone of Siliconsmith.",
        "",
        "Approval is the owner's step. No Siliconsmith tool can approve the spec; the owner reads "
        "spec.yaml and runs `siliconsmith approve <project folder>` in a terminal. This is an "
        "honest-use convention, not a security boundary: an agent with its own shell could still "
        "run it.",
        "",
        "Silicon bring-up is also the owner's step. `export_tt` writes microcotb tests for the "
        "Tiny Tapeout demo board, marked unverified until run on hardware. No Siliconsmith tool "
        "records a pass for that row. Submitting to a shuttle, and paying, is always done by "
        "hand; see docs/shuttle-guide.md.",
        "",
        "The tests, and the `Covers:` tags that link them to requirements, are written by the AI "
        "agent, so a green table shows the agent's own tests pass, not that they are good ones. "
        "The Weak-test check injects faults and reports how many the tests catch. For the demo "
        "designs a held-out reference test is used as well.",
    ]
    if report.ledger_problem:
        parts += ["", f"Note: {report.ledger_problem}; it was treated as empty."]
    return "\n".join(parts) + "\n"


def refresh_status(project: Project, image: str) -> StatusReport:
    """Compute the status and write `docs/verification.md`, under the project lock."""
    with project_lock(project.dir):
        report = compute_status(project, image)
        try:
            atomic_write(project.dir, DOC_REL, render_document(report).encode("utf-8"))
        except ToolError as exc:  # the table is still worth showing
            report = replace(report, doc_problem=str(exc))
    return report


__all__ = [
    "DIGITAL_STEPS",
    "DOC_REL",
    "StatusReport",
    "StepStatus",
    "compute_status",
    "refresh_status",
    "render_document",
]
