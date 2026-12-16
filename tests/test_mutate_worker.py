# SPDX-FileCopyrightText: 2026 Adam Engelbrecht
# SPDX-License-Identifier: AGPL-3.0-or-later

"""The pure parts of the worker's `mutate` verb (no Yosys or simulator needed)."""

from __future__ import annotations

import time
from pathlib import Path
from typing import Any

import pytest

from siliconsmith.worker import emit, mutate, sim

LINE = "mutate -mode invert -module chip -cell $and$chip.v:12$1 -port Y -portbit 0 -src chip.v:12"


def request(**fields: Any) -> dict[str, Any]:
    base: dict[str, Any] = {
        "name": "chip",
        "frontend": "verilog",
        "author": "Ada",
        "run_dir": "/work/build/.ss/abc",
        "simulator": "icarus",
        "count": 8,
        "seed": 1,
    }
    base.update(fields)
    return base


def passing_sim() -> dict[str, Any]:
    return {
        "state": "ran",
        "tests": [
            {"name": "test_a", "outcome": "pass"},
            {"name": "test_b", "outcome": "pass"},
        ],
        "message": None,
        "log": [],
    }


def failing_sim() -> dict[str, Any]:
    return {
        "state": "ran",
        "tests": [
            {"name": "test_a", "outcome": "fail"},
            {"name": "test_b", "outcome": "pass"},
        ],
        "message": None,
        "log": [],
    }


@pytest.mark.parametrize(
    "bad",
    [
        {"simulator": "modelsim"},
        {"simulator": None},
        {"count": 2},
        {"count": 64},
        {"count": True},
        {"count": 8.0},
        {"seed": -1},
        {"seed": True},
        {"mutate_deadline_s": "long"},
    ],
)
def test_bad_requests(bad: dict[str, Any]) -> None:
    with pytest.raises(ValueError):
        mutate.run(request(**bad))


def test_emit_failure_skips_the_check(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(emit, "emit", lambda req: {"ok": False, "stage": "lint"})
    monkeypatch.setattr(mutate, "check", lambda *a: pytest.fail("must not mutate"))
    assert mutate.run(request()) == {"ok": False, "stage": "lint", "mutation": None}


def test_emit_success_runs_the_check(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(emit, "emit", lambda req: {"ok": True, "stage": "done"})
    seen: list[tuple[Any, ...]] = []

    def fake(
        name: str, simulator: str, run_dir: Path, count: int, seed: int, deadline: float
    ) -> dict[str, Any]:
        seen.append((name, simulator, run_dir, count, seed))
        return {"verdict": "strong", "ok": True}

    monkeypatch.setattr(mutate, "check", fake)
    result = mutate.run(request(simulator="verilator", count=8, seed=7))
    assert result["mutation"] == {"verdict": "strong", "ok": True}
    assert seen == [("chip", "verilator", Path("/work/build/.ss/abc"), 8, 7)]


def test_check_scores_killed_and_survived(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    mutants = [
        {
            "command": LINE,
            "mode": "invert",
            "module": "chip",
            "src": "chip.v:12",
            "port": "Y",
            "portbit": 0,
        }
        for _ in range(8)
    ]
    monkeypatch.setattr(mutate, "_list_mutations", lambda *a: (mutants, []))
    calls: list[bool] = []

    def fake_apply(*args: Any) -> tuple[Path, list[str]]:
        return tmp_path / "mutated.v", []

    def fake_simulate(*args: Any, **kwargs: Any) -> dict[str, Any]:
        # First call is the baseline; then 8 mutants. Kill the first 6, survive the last 2.
        if not kwargs.get("hdl_sources"):
            return passing_sim()
        calls.append(True)
        return failing_sim() if len(calls) <= 6 else passing_sim()

    monkeypatch.setattr(mutate, "_apply", fake_apply)
    monkeypatch.setattr(sim, "simulate", fake_simulate)
    (tmp_path / "mutated.v").write_text("module x;\nendmodule\n")
    deadline = time.monotonic() + 60.0
    got = mutate.check("chip", "icarus", tmp_path, 8, 1, deadline)
    assert got["verdict"] == "strong" and got["ok"] is True
    assert (got["killed"], got["survived"], got["scored"]) == (6, 2, 8)
    assert got["kill_rate"] == pytest.approx(0.75)
    assert len(got["survivors"]) == 2


def test_weak_tests_are_not_ok(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    mutants = [
        {"command": LINE, "mode": "invert", "module": "chip", "src": "chip.v:12"} for _ in range(8)
    ]
    monkeypatch.setattr(mutate, "_list_mutations", lambda *a: (mutants, []))
    monkeypatch.setattr(mutate, "_apply", lambda *a: (tmp_path / "mutated.v", []))
    monkeypatch.setattr(sim, "simulate", lambda *a, **k: passing_sim())
    (tmp_path / "mutated.v").write_text("module x;\nendmodule\n")
    deadline = time.monotonic() + 60.0
    got = mutate.check("chip", "icarus", tmp_path, 8, 1, deadline)
    assert got["verdict"] == "weak" and got["ok"] is False
    assert got["killed"] == 0 and got["survived"] == 8


def test_baseline_failure_skips_mutants(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setattr(mutate, "_list_mutations", lambda *a: pytest.fail("must not list"))
    monkeypatch.setattr(sim, "simulate", lambda *a, **k: failing_sim())
    deadline = time.monotonic() + 60.0
    got = mutate.check("chip", "icarus", tmp_path, 8, 1, deadline)
    assert got["verdict"] == "baseline_failed" and got["ok"] is False
    assert got["listed"] == 0


def test_no_mutants(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setattr(sim, "simulate", lambda *a, **k: passing_sim())
    monkeypatch.setattr(mutate, "_list_mutations", lambda *a: ([], ["nothing listed"]))
    deadline = time.monotonic() + 60.0
    got = mutate.check("chip", "icarus", tmp_path, 8, 1, deadline)
    assert got["verdict"] == "no_mutants" and got["ok"] is False
    assert got["log"] == ["nothing listed"]


def test_a_mutate_command_with_a_semicolon_is_not_applied(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    run_dir = tmp_path / "run"
    run_dir.mkdir()
    mutated, log = mutate._apply(
        "chip", run_dir, "mutate -mode invert -module x; rm -rf /", tmp_path / "m", 5.0
    )
    assert mutated is None
    assert log and "refusing" in log[0]


def test_list_script_selects_objects_in_the_core() -> None:
    script = mutate._list_script("counter", 8, 1, Path("mutations.txt"))
    assert "mutate -list 8 -seed 1 -o mutations.txt counter/*" in script
    assert not script.rstrip().endswith(" counter")


def test_empty_or_unparsed_list_file_is_logged(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    run_dir = tmp_path / "run"
    run_dir.mkdir()
    (run_dir / "mutations.txt").write_text("not a mutate command\n")

    class Fake:
        returncode = 0
        stderr = ""

    monkeypatch.setattr(mutate, "_yosys", lambda *a: Fake())
    found, log = mutate._list_mutations("chip", run_dir, 8, 1, 5.0)
    assert found == []
    assert any("unparsed:" in ln for ln in log)
