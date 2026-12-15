# SPDX-FileCopyrightText: 2026 Adam Engelbrecht
# SPDX-License-Identifier: AGPL-3.0-or-later

"""Job handles: start a detached container, persist state under build/, poll, wait, cancel."""

from __future__ import annotations

import json
from collections.abc import Mapping
from pathlib import Path
from typing import Any

import pytest
from mcp.server.mcpserver.exceptions import ToolError
from pydantic import ValidationError

from siliconsmith.jobs import (
    JOB_ID_RE,
    PROGRESS_INTERVAL_S,
    WAIT_DEFAULT_S,
    WAIT_MAX_S,
    ContainerState,
    JobRecord,
    cancel_job,
    container_name,
    refresh_job,
    start_job,
    wait_job,
)
from siliconsmith.paths import atomic_write
from siliconsmith.scaffold import create_project


class FakeJobRunner:
    """In-memory backend: no Docker. Tests drive container state directly."""

    def __init__(self) -> None:
        self.started: list[tuple[str, Mapping[str, Any], Path, str, float]] = []
        self.containers: dict[str, ContainerState] = {}
        self.killed: list[str] = []
        self.removed: list[str] = []
        self.start_error: str | None = None

    def run(
        self,
        verb: str,
        request: Mapping[str, Any],
        *,
        project_dir: Path,
        timeout_s: float,
    ) -> Any:
        raise AssertionError("job tests must not call the blocking runner")

    def start_detached(
        self,
        verb: str,
        request: Mapping[str, Any],
        *,
        project_dir: Path,
        job_id: str,
        timeout_s: float,
    ) -> None:
        if self.start_error is not None:
            raise ToolError(self.start_error)
        self.started.append((verb, request, project_dir, job_id, timeout_s))
        self.containers[container_name(job_id)] = ContainerState(
            exists=True, running=True, exit_code=None, status="running"
        )

    def inspect_container(self, name: str) -> ContainerState:
        return self.containers.get(
            name, ContainerState(exists=False, running=False, exit_code=None, status="missing")
        )

    def kill_container(self, name: str) -> None:
        self.killed.append(name)
        current = self.containers.get(name)
        if current is not None and current.exists:
            self.containers[name] = ContainerState(
                exists=True, running=False, exit_code=137, status="exited"
            )

    def remove_container(self, name: str) -> None:
        self.removed.append(name)
        self.containers.pop(name, None)


def project_dir(tmp_path: Path) -> Path:
    project, _ = create_project(tmp_path, "chip", "verilog", "Ada", "A chip.")
    return project.dir


def test_progress_and_wait_limits_match_the_client_constraints() -> None:
    # Claude Code aborts after 30 minutes without progress; Codex tool_timeout_sec is 1800 s.
    assert 0 < PROGRESS_INTERVAL_S <= 30
    assert 0 < WAIT_DEFAULT_S <= 120
    assert WAIT_DEFAULT_S < WAIT_MAX_S < 1800


def test_container_name_is_derived_from_the_job_id() -> None:
    job_id = "a" * 32
    assert JOB_ID_RE.match(job_id)
    assert container_name(job_id) == f"ss-job-{job_id}"
    with pytest.raises(ToolError, match="job id"):
        container_name("../etc")
    with pytest.raises(ToolError, match="job id"):
        container_name("ss-job-abc")
    with pytest.raises(ToolError, match="job id"):
        container_name("A" * 32)


def test_start_returns_immediately_and_writes_job_state(tmp_path: Path) -> None:
    runner = FakeJobRunner()
    dest = project_dir(tmp_path)
    record = start_job(runner, dest, "selftest", {"sleep_s": 30}, timeout_s=120)
    assert JOB_ID_RE.match(record.job_id)
    assert record.status == "running"
    assert record.verb == "selftest"
    assert record.timeout_s == 120
    assert runner.started[0][0] == "selftest"
    assert runner.started[0][3] == record.job_id
    stored = json.loads((dest / "build" / ".ss" / "jobs" / record.job_id / "job.json").read_text())
    assert stored["job_id"] == record.job_id
    assert stored["status"] == "running"


def test_start_rejects_a_bad_verb_and_timeout(tmp_path: Path) -> None:
    runner = FakeJobRunner()
    dest = project_dir(tmp_path)
    with pytest.raises(ToolError, match="verb"):
        start_job(runner, dest, "not a verb", {}, timeout_s=10)
    with pytest.raises(ToolError, match="verb"):
        start_job(runner, dest, "../bin", {}, timeout_s=10)
    with pytest.raises(ToolError, match="timeout"):
        start_job(runner, dest, "selftest", {}, timeout_s=0)
    with pytest.raises(ToolError, match="timeout"):
        start_job(runner, dest, "selftest", {}, timeout_s=-1)
    assert runner.started == []


def test_start_records_failure_when_the_container_does_not_start(tmp_path: Path) -> None:
    runner = FakeJobRunner()
    runner.start_error = "the toolchain image is missing"
    dest = project_dir(tmp_path)
    with pytest.raises(ToolError, match="missing"):
        start_job(runner, dest, "selftest", {}, timeout_s=10)
    jobs = dest / "build" / ".ss" / "jobs"
    written = list(jobs.glob("*/job.json")) if jobs.is_dir() else []
    assert len(written) == 1
    stored = json.loads(written[0].read_text())
    assert stored["status"] == "failed"
    assert "missing" in (stored.get("error") or "")


def test_status_is_running_then_succeeded_after_the_container_exits(tmp_path: Path) -> None:
    runner = FakeJobRunner()
    dest = project_dir(tmp_path)
    record = start_job(runner, dest, "selftest", {}, timeout_s=60)
    live = refresh_job(runner, dest, record.job_id)
    assert live.status == "running"
    name = container_name(record.job_id)
    runner.containers[name] = ContainerState(
        exists=True, running=False, exit_code=0, status="exited"
    )
    atomic_write(
        dest,
        f"build/.ss/{record.job_id}/result.json",
        json.dumps({"ok": True, "verb": "selftest"}).encode(),
        allow_hidden=True,
    )
    done = refresh_job(runner, dest, record.job_id)
    assert done.status == "succeeded"
    assert done.exit_code == 0
    assert name in runner.removed
    # A second refresh reads the file; no container needed.
    again = refresh_job(runner, dest, record.job_id)
    assert again.status == "succeeded"


def test_status_survives_a_server_restart(tmp_path: Path) -> None:
    runner = FakeJobRunner()
    dest = project_dir(tmp_path)
    record = start_job(runner, dest, "info", {}, timeout_s=60)
    other = FakeJobRunner()
    other.containers[container_name(record.job_id)] = ContainerState(
        exists=True, running=True, exit_code=None, status="running"
    )
    live = refresh_job(other, dest, record.job_id)
    assert live.status == "running"
    assert live.job_id == record.job_id


def test_status_when_the_container_vanished_without_a_result(tmp_path: Path) -> None:
    runner = FakeJobRunner()
    dest = project_dir(tmp_path)
    record = start_job(runner, dest, "selftest", {}, timeout_s=60)
    runner.containers.clear()
    gone = refresh_job(runner, dest, record.job_id)
    assert gone.status == "failed"
    assert gone.error is not None and "gone" in gone.error


def test_failed_worker_result_is_a_failed_job(tmp_path: Path) -> None:
    runner = FakeJobRunner()
    dest = project_dir(tmp_path)
    record = start_job(runner, dest, "selftest", {}, timeout_s=60)
    runner.containers[container_name(record.job_id)] = ContainerState(
        exists=True, running=False, exit_code=0, status="exited"
    )
    atomic_write(
        dest,
        f"build/.ss/{record.job_id}/result.json",
        json.dumps({"ok": False, "error": {"kind": "boom", "message": "nope"}}).encode(),
        allow_hidden=True,
    )
    done = refresh_job(runner, dest, record.job_id)
    assert done.status == "failed"


def test_cancel_kills_the_named_container(tmp_path: Path) -> None:
    runner = FakeJobRunner()
    dest = project_dir(tmp_path)
    record = start_job(runner, dest, "selftest", {"sleep_s": 30}, timeout_s=120)
    cancelled = cancel_job(runner, dest, record.job_id)
    assert cancelled.status == "cancelled"
    assert runner.killed == [container_name(record.job_id)]
    assert container_name(record.job_id) in runner.removed
    again = cancel_job(runner, dest, record.job_id)
    assert again.status == "cancelled"
    assert runner.killed == [container_name(record.job_id)]


def test_deadline_kills_an_overdue_job(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    runner = FakeJobRunner()
    dest = project_dir(tmp_path)
    record = start_job(runner, dest, "selftest", {}, timeout_s=10)
    monkeypatch.setattr("siliconsmith.jobs.time.time", lambda: record.started_at + 11)
    timed = refresh_job(runner, dest, record.job_id)
    assert timed.status == "timeout"
    assert runner.killed == [container_name(record.job_id)]


def test_unknown_or_unsafe_job_id_is_a_tool_error(tmp_path: Path) -> None:
    runner = FakeJobRunner()
    dest = project_dir(tmp_path)
    with pytest.raises(ToolError, match="unknown job"):
        refresh_job(runner, dest, "b" * 32)
    with pytest.raises(ToolError, match="job id"):
        refresh_job(runner, dest, "../secrets")
    with pytest.raises(ToolError, match="job id"):
        refresh_job(runner, dest, "build/.ss/jobs/x")
    with pytest.raises(ToolError, match="job id"):
        cancel_job(runner, dest, "")


def test_symlinked_job_file_is_refused(tmp_path: Path) -> None:
    runner = FakeJobRunner()
    dest = project_dir(tmp_path)
    record = start_job(runner, dest, "info", {}, timeout_s=30)
    job_path = dest / "build" / ".ss" / "jobs" / record.job_id / "job.json"
    outside = tmp_path / "outside.json"
    outside.write_text(job_path.read_text())
    job_path.unlink()
    job_path.symlink_to(outside)
    with pytest.raises(ToolError, match="symlink"):
        refresh_job(runner, dest, record.job_id)


def test_container_name_in_the_file_is_ignored(tmp_path: Path) -> None:
    runner = FakeJobRunner()
    dest = project_dir(tmp_path)
    record = start_job(runner, dest, "info", {}, timeout_s=30)
    path = dest / "build" / ".ss" / "jobs" / record.job_id / "job.json"
    data = json.loads(path.read_text())
    data["container_name"] = "innocent-looking"
    path.write_text(json.dumps(data))
    cancel_job(runner, dest, record.job_id)
    assert runner.killed == [container_name(record.job_id)]
    assert "innocent-looking" not in runner.killed


def test_corrupt_job_file_is_a_tool_error(tmp_path: Path) -> None:
    runner = FakeJobRunner()
    dest = project_dir(tmp_path)
    record = start_job(runner, dest, "info", {}, timeout_s=30)
    path = dest / "build" / ".ss" / "jobs" / record.job_id / "job.json"
    path.write_text("{not json")
    with pytest.raises(ToolError, match="job state"):
        refresh_job(runner, dest, record.job_id)


@pytest.mark.anyio
async def test_wait_reports_increasing_progress_then_returns_running(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    runner = FakeJobRunner()
    dest = project_dir(tmp_path)
    record = start_job(runner, dest, "selftest", {}, timeout_s=120)
    monkeypatch.setattr("siliconsmith.jobs.PROGRESS_INTERVAL_S", 0.02)
    seen: list[tuple[float, str | None]] = []

    async def on_progress(progress: float, message: str | None) -> None:
        seen.append((progress, message))

    waited = await wait_job(runner, dest, record.job_id, timeout_s=0.12, on_progress=on_progress)
    assert waited.status == "running"
    assert len(seen) >= 2
    values = [item[0] for item in seen]
    assert values == sorted(values)
    assert len(set(values)) == len(values)
    assert any(item[1] and "running" in item[1] for item in seen)


@pytest.mark.anyio
async def test_wait_returns_when_the_job_finishes(tmp_path: Path) -> None:
    runner = FakeJobRunner()
    dest = project_dir(tmp_path)
    record = start_job(runner, dest, "info", {}, timeout_s=60)

    async def finish_soon(progress: float, message: str | None) -> None:
        if progress >= 1:
            runner.containers[container_name(record.job_id)] = ContainerState(
                exists=True, running=False, exit_code=0, status="exited"
            )
            atomic_write(
                dest,
                f"build/.ss/{record.job_id}/result.json",
                json.dumps({"ok": True, "verb": "info"}).encode(),
                allow_hidden=True,
            )

    waited = await wait_job(
        runner, dest, record.job_id, timeout_s=2, on_progress=finish_soon, interval_s=0.02
    )
    assert waited.status == "succeeded"


def test_job_record_rejects_extra_types() -> None:
    with pytest.raises(ValidationError):
        JobRecord.model_validate({"job_id": "x", "verb": "info", "started_at": 1, "timeout_s": 1})
