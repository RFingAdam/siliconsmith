# SPDX-FileCopyrightText: 2026 Adam Engelbrecht
# SPDX-License-Identifier: AGPL-3.0-or-later

"""Real detached containers: start, status, wait with progress, cancel, restart."""

from __future__ import annotations

import subprocess
import time
from pathlib import Path

import pytest
from mcp import Client

from siliconsmith.jobs import cancel_job, container_name, refresh_job, start_job, wait_job
from siliconsmith.runners.docker import DockerRunner
from siliconsmith.scaffold import create_project
from siliconsmith.server import build_server

pytestmark = [pytest.mark.integration, pytest.mark.anyio]


def _listing(name: str) -> str:
    return subprocess.run(
        ["docker", "ps", "-a", "--filter", f"name={name}", "--format", "{{.Names}}"],
        capture_output=True,
        text=True,
        check=True,
    ).stdout.strip()


def _project(tmp_path: Path) -> Path:
    project, _ = create_project(tmp_path, "chip", "verilog", "Ada", "A chip.")
    return project.dir


async def test_start_returns_before_the_worker_finishes(
    runner: DockerRunner, tmp_path: Path
) -> None:
    dest = _project(tmp_path)
    started = time.monotonic()
    record = start_job(runner, dest, "selftest", {"sleep_s": 8}, timeout_s=60)
    assert time.monotonic() - started < 5
    assert record.status == "running"
    name = container_name(record.job_id)
    try:
        live = refresh_job(runner, dest, record.job_id)
        assert live.status == "running"
        assert _listing(name) == name
        done = await wait_job(runner, dest, record.job_id, timeout_s=30, interval_s=0.3)
        assert done.status == "succeeded"
        assert done.result_ok is True
        assert _listing(name) == ""
    finally:
        cancel_job(runner, dest, record.job_id)


async def test_cancel_kills_a_live_container(runner: DockerRunner, tmp_path: Path) -> None:
    dest = _project(tmp_path)
    record = start_job(runner, dest, "selftest", {"sleep_s": 60}, timeout_s=120)
    name = container_name(record.job_id)
    try:
        assert refresh_job(runner, dest, record.job_id).status == "running"
        cancelled = cancel_job(runner, dest, record.job_id)
        assert cancelled.status == "cancelled"
        deadline = time.monotonic() + 15
        while _listing(name) and time.monotonic() < deadline:
            time.sleep(0.2)
        assert _listing(name) == ""
    finally:
        cancel_job(runner, dest, record.job_id)


async def test_status_after_a_new_runner_instance(runner: DockerRunner, tmp_path: Path) -> None:
    dest = _project(tmp_path)
    record = start_job(runner, dest, "selftest", {"sleep_s": 4}, timeout_s=60)
    other = DockerRunner(runner.image)
    try:
        live = refresh_job(other, dest, record.job_id)
        assert live.status == "running"
        done = await wait_job(other, dest, record.job_id, timeout_s=30, interval_s=0.3)
        assert done.status == "succeeded"
    finally:
        cancel_job(other, dest, record.job_id)


async def test_mcp_wait_sends_progress(runner: DockerRunner, tmp_path: Path) -> None:
    dest = _project(tmp_path)
    record = start_job(runner, dest, "selftest", {"sleep_s": 2}, timeout_s=60)
    seen: list[float] = []

    async def show(progress: float, total: float | None, message: str | None) -> None:
        seen.append(progress)

    server = build_server(tmp_path, "verilog", runner=runner, image=runner.image)
    try:
        async with Client(server) as client:
            result = await client.call_tool(
                "job_wait",
                {"project": "chip", "job_id": record.job_id, "timeout_s": 20},
                progress_callback=show,
            )
        assert not result.is_error
        out = result.structured_content
        assert out is not None
        assert out["details"]["status"] == "succeeded"
        assert seen
        assert seen == sorted(seen)
    finally:
        cancel_job(runner, dest, record.job_id)
