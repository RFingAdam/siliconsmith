# SPDX-FileCopyrightText: 2026 Adam Engelbrecht
# SPDX-License-Identifier: AGPL-3.0-or-later

"""MCP tools job_status, job_wait and job_cancel."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest
from mcp import Client
from test_jobs import FakeJobRunner

from siliconsmith.jobs import WAIT_DEFAULT_S, container_name, start_job
from siliconsmith.scaffold import create_project
from siliconsmith.server import build_server
from siliconsmith.tools import TOOL_MODULES
from siliconsmith.tools.job_cancel import DESCRIPTION as CANCEL_DESC
from siliconsmith.tools.job_status import DESCRIPTION as STATUS_DESC
from siliconsmith.tools.job_wait import DESCRIPTION as WAIT_DESC

pytestmark = pytest.mark.anyio


def setup(tmp_path: Path) -> tuple[Any, FakeJobRunner, Path]:
    project, _ = create_project(tmp_path, "chip", "verilog", "Ada", "A chip.")
    runner = FakeJobRunner()
    server = build_server(tmp_path, "verilog", runner=runner)
    return server, runner, project.dir


async def test_job_tools_are_registered_with_project_first(tmp_path: Path) -> None:
    server, _, _ = setup(tmp_path)
    async with Client(server) as client:
        tools = {t.name: t for t in (await client.list_tools()).tools}
    for name in ("job_status", "job_wait", "job_cancel"):
        assert name in tools
        assert name in TOOL_MODULES
        assert next(iter(tools[name].input_schema["properties"])) == "project"
        assert "mcp_ctx" not in tools[name].input_schema.get("properties", {})
    wait = tools["job_wait"]
    assert wait.input_schema["properties"]["timeout_s"]["default"] == WAIT_DEFAULT_S


async def test_descriptions_name_the_client_limits() -> None:
    for text in (STATUS_DESC, WAIT_DESC, CANCEL_DESC):
        assert "job_id" in text
    assert "15" in WAIT_DESC
    assert "tool_timeout_sec" in WAIT_DESC
    assert "30 minutes" in WAIT_DESC
    assert "2 minutes" in WAIT_DESC
    assert "docker" in CANCEL_DESC.lower() or "kill" in CANCEL_DESC.lower()


async def test_status_wait_and_cancel_round_trip(tmp_path: Path) -> None:
    server, runner, dest = setup(tmp_path)
    record = start_job(runner, dest, "selftest", {"sleep_s": 30}, timeout_s=120)
    async with Client(server) as client:
        status = await client.call_tool("job_status", {"project": "chip", "job_id": record.job_id})
        assert not status.is_error
        out = status.structured_content
        assert out is not None
        assert out["ok"] is True
        assert out["details"]["status"] == "running"
        assert out["details"]["job_id"] == record.job_id

        seen: list[tuple[float, str | None]] = []

        async def show(progress: float, total: float | None, message: str | None) -> None:
            seen.append((progress, message))

        waited = await client.call_tool(
            "job_wait",
            {"project": "chip", "job_id": record.job_id, "timeout_s": 0.15},
            progress_callback=show,
        )
        assert not waited.is_error
        wait_out = waited.structured_content
        assert wait_out is not None
        assert wait_out["details"]["status"] == "running"
        assert wait_out["details"]["done"] is False
        assert len(seen) >= 1
        assert seen[0][0] == 1
        assert any(m and "running" in m for _, m in seen)

        cancelled = await client.call_tool(
            "job_cancel", {"project": "chip", "job_id": record.job_id}
        )
        assert not cancelled.is_error
        cancel_out = cancelled.structured_content
        assert cancel_out is not None
        assert cancel_out["ok"] is False
        assert cancel_out["details"]["status"] == "cancelled"
    assert runner.killed == [container_name(record.job_id)]


async def test_unknown_job_and_bad_id_are_tool_errors(tmp_path: Path) -> None:
    server, _, _ = setup(tmp_path)
    async with Client(server) as client:
        missing = await client.call_tool("job_status", {"project": "chip", "job_id": "b" * 32})
        assert missing.is_error
        bad = await client.call_tool("job_wait", {"project": "chip", "job_id": "../x"})
        assert bad.is_error
        nosuch = await client.call_tool("job_cancel", {"project": "nosuch", "job_id": "a" * 32})
        assert nosuch.is_error


async def test_wait_rejects_an_oversize_timeout(tmp_path: Path) -> None:
    server, runner, dest = setup(tmp_path)
    record = start_job(runner, dest, "info", {}, timeout_s=30)
    async with Client(server) as client:
        bad = await client.call_tool(
            "job_wait",
            {"project": "chip", "job_id": record.job_id, "timeout_s": 2000},
        )
        assert bad.is_error
        assert "1500" in str(bad.content)
