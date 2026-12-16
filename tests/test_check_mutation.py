# SPDX-FileCopyrightText: 2026 Adam Engelbrecht
# SPDX-License-Identifier: AGPL-3.0-or-later

"""The `check_mutation` tool with a fake runner that returns canned worker results."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest
from mcp.server.mcpserver.exceptions import ToolError
from test_emit_verilog import EmitRunner, finding, make, outcome, worker_result

from siliconsmith.context import ServerContext
from siliconsmith.ledger import load_ledger
from siliconsmith.project import load_project
from siliconsmith.status import compute_status
from siliconsmith.tools import TOOL_MODULES
from siliconsmith.tools import check_mutation as tool
from siliconsmith.worker.mutate_parse import MIN_SCORED, THRESHOLD


def mutation_part(verdict: str = "strong", **fields: Any) -> dict[str, Any]:
    defaults = {
        "strong": (7, 3),
        "weak": (2, 8),
        "too_few": (2, 0),
        "no_mutants": (0, 0),
        "baseline_failed": (0, 0),
        "timeout": (0, 0),
        "error": (0, 0),
    }
    killed, survived = defaults.get(verdict, (0, 0))
    killed = fields.pop("killed", killed)
    survived = fields.pop("survived", survived)
    scored = killed + survived
    rate = (killed / scored) if scored else None
    base: dict[str, Any] = {
        "verdict": verdict,
        "ok": verdict == "strong",
        "kill_rate": rate,
        "killed": killed,
        "survived": survived,
        "invalid": 0,
        "timeouts": 0,
        "scored": scored,
        "listed": scored or 16,
        "count": 16,
        "seed": 1,
        "simulator": "icarus",
        "threshold": THRESHOLD,
        "min_scored": MIN_SCORED,
        "message": "scored",
        "seconds": {"baseline": 1.0, "list": 0.4, "mutants": 8.0, "total": 10.0},
        "survivors": [],
        "baseline": {"state": "ran", "tests_total": 4, "ran": 4, "failed": [], "message": None},
        "log": [],
    }
    base.update(fields)
    return base


def survivor(description: str = "invert Y[0] at chip.v:12") -> dict[str, Any]:
    return {
        "mode": "invert",
        "module": "chip",
        "src": "chip.v:12",
        "description": description,
        "cell": "$and$chip.v:12$1",
        "port": "Y",
        "portbit": 0,
    }


def result_for(mutation: dict[str, Any] | None, **fields: Any) -> dict[str, Any]:
    return worker_result(verb="mutate", mutation=mutation, **fields)


def run_tool(
    tmp_path: Path, mutation: dict[str, Any] | None, **fields: Any
) -> tuple[Any, Path, EmitRunner]:
    runner = EmitRunner(outcome(result_for(mutation, **fields)))
    ctx, project = make(tmp_path, "amaranth", runner)
    return tool.check_mutation(ctx, "chip"), project, runner


# -- the verdicts --------------------------------------------------------------------------


def test_strong_is_the_only_ok(tmp_path: Path) -> None:
    result, project, runner = run_tool(tmp_path, mutation_part())
    assert result.ok, result.summary
    assert result.summary.splitlines()[0].startswith("The tests look strong:")
    assert "70%" in result.summary
    details = result.details
    assert details["stage"] == "strong" and details["killed"] == 7
    assert details["mutation"]["verdict"] == "strong"
    ((verb, request, run_project, timeout),) = runner.calls
    assert (verb, run_project) == ("mutate", project)
    assert timeout == tool.MUTATE_TIMEOUT_S
    assert request["simulator"] == "icarus"
    assert request["count"] == 16 and request["seed"] == 1
    assert request["mutate_deadline_s"] == tool.MUTATE_DEADLINE_S
    assert not list((project / "build" / ".ss").glob("*"))


def test_weak_names_survivors_and_is_never_ok(tmp_path: Path) -> None:
    mutation = mutation_part(
        "weak",
        survivors=[survivor(), survivor("const uio_out[0] at chip.v:4")],
    )
    result, _, _ = run_tool(tmp_path, mutation)
    assert not result.ok
    lines = result.summary.splitlines()
    assert lines[0].startswith("The tests look weak:")
    assert any("invert Y[0]" in ln for ln in lines)
    assert result.details["stage"] == "weak"
    hint = " ".join(result.next_hints)
    assert "uio_out" in hint and "check_mutation" in hint


def test_baseline_failed_tells_you_to_fix_the_tests(tmp_path: Path) -> None:
    mutation = mutation_part(
        "baseline_failed",
        listed=0,
        baseline={
            "state": "ran",
            "tests_total": 2,
            "ran": 2,
            "failed": ["test_reset"],
            "message": "a test failed",
        },
    )
    result, _, _ = run_tool(tmp_path, mutation)
    assert not result.ok
    assert "original tests must pass" in result.summary
    assert any("run_tests" in h for h in result.next_hints)


def test_too_few_is_not_a_pass(tmp_path: Path) -> None:
    result, _, _ = run_tool(tmp_path, mutation_part("too_few", invalid=6))
    assert not result.ok
    assert "Not enough scored faults" in result.summary
    assert result.details["stage"] == "too_few"


def test_no_mutants(tmp_path: Path) -> None:
    result, _, _ = run_tool(tmp_path, mutation_part("no_mutants", listed=0))
    assert not result.ok
    assert "no usable faults" in result.summary


def test_worker_timeout_uses_mutate_timeout_stage(tmp_path: Path) -> None:
    result, _, _ = run_tool(tmp_path, mutation_part("timeout"))
    assert not result.ok
    assert result.details["stage"] == "mutate_timeout"
    assert "ran out of time" in result.summary


def test_host_timeout_is_not_a_pass(tmp_path: Path) -> None:
    runner = EmitRunner(outcome(None, timed_out=True))
    ctx, _ = make(tmp_path, "amaranth", runner)
    result = tool.check_mutation(ctx, "chip")
    assert not result.ok
    assert result.details["stage"] == "timeout" and result.details["timed_out"] is True
    assert "NOT a pass" in result.summary


def test_a_strong_verdict_with_weak_counts_is_unreadable(tmp_path: Path) -> None:
    mutation = mutation_part("strong", killed=1, survived=9, ok=True, scored=10, kill_rate=0.1)
    runner = EmitRunner(outcome(result_for(mutation)))
    ctx, _ = make(tmp_path, "amaranth", runner)
    result = tool.check_mutation(ctx, "chip")
    assert not result.ok
    assert "unreadable" in result.summary


def test_worker_ok_true_with_weak_verdict_is_unreadable(tmp_path: Path) -> None:
    mutation = mutation_part("weak", ok=True)
    runner = EmitRunner(outcome(result_for(mutation)))
    ctx, _ = make(tmp_path, "amaranth", runner)
    result = tool.check_mutation(ctx, "chip")
    assert not result.ok
    assert "unreadable" in result.summary


def test_missing_mutation_part_is_unreadable(tmp_path: Path) -> None:
    result, _, _ = run_tool(tmp_path, None)
    assert not result.ok
    assert "unreadable" in result.summary


def test_emit_failure_is_rewritten(tmp_path: Path) -> None:
    lint = [finding(1)]
    bad = worker_result(
        ok=False, verb="mutate", stage="lint", lint=lint, lint_total=1, mutation=None
    )
    runner = EmitRunner(outcome(bad))
    ctx, _ = make(tmp_path, "amaranth", runner)
    got = tool.check_mutation(ctx, "chip")
    assert not got.ok
    assert got.summary.startswith("check_mutation stopped before injecting faults")
    assert "WIDTHTRUNC" in got.summary
    assert all("emit_verilog" not in h or "check_mutation" in h for h in got.next_hints)


def test_count_and_seed_are_checked() -> None:
    ctx = ServerContext(root=Path("/unused"), default_frontend=None)
    with pytest.raises(ToolError, match="count"):
        tool.check_mutation(ctx, "chip", count=3)
    with pytest.raises(ToolError, match="seed"):
        tool.check_mutation(ctx, "chip", seed=-1)


def test_tool_sits_between_equivalence_and_status() -> None:
    assert TOOL_MODULES.index("check_equivalence") < TOOL_MODULES.index("check_mutation")
    assert TOOL_MODULES.index("check_mutation") < TOOL_MODULES.index("status")


def test_the_ledger_stores_the_verdict_and_the_sim_digest(tmp_path: Path) -> None:
    result, project, _ = run_tool(tmp_path, mutation_part())
    (record,) = load_ledger(project).ledger.runs
    assert record.tool == "check_mutation" and record.ok and record.stage == "strong"
    assert record.mutation is not None
    assert record.mutation.verdict == "strong"
    assert record.mutation.killed == 7 and record.sim == "icarus"
    assert record.digests.sim is not None
    assert result.ok
    proj = load_project(tmp_path, "chip")
    states = {s.key: s.state for s in compute_status(proj, record.image).steps}
    assert states["mutation"] == "pass"
    assert states["check"] == "pass"  # lint-clean mutation updates the Verilog check row


def test_a_weak_result_records_a_failed_run(tmp_path: Path) -> None:
    result, project, _ = run_tool(tmp_path, mutation_part("weak"))
    (record,) = load_ledger(project).ledger.runs
    assert not result.ok and not record.ok
    assert record.stage == "weak" and record.mutation is not None
    assert record.mutation.verdict == "weak"
    proj = load_project(tmp_path, "chip")
    states = {s.key: s.state for s in compute_status(proj, record.image).steps}
    assert states["mutation"] == "fail"
    assert states["check"] == "pass"
