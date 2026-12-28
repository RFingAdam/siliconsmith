# SPDX-FileCopyrightText: 2026 Adam Engelbrecht
# SPDX-License-Identifier: AGPL-3.0-or-later

"""MCP tool `read_report` on saved LibreLane run fixtures."""

from __future__ import annotations

import shutil
from pathlib import Path
from typing import Any

import pytest
from conftest import REPO_ROOT
from mcp import Client

from siliconsmith.parsers import KINDS
from siliconsmith.result import MAX_SUMMARY_CHARS, MAX_SUMMARY_LINES
from siliconsmith.scaffold import create_project
from siliconsmith.server import build_server
from siliconsmith.tools import TOOL_MODULES
from siliconsmith.tools.read_report import DESCRIPTION, MAX_TOP_N, run_out_rel

pytestmark = pytest.mark.anyio

FIXTURES = REPO_ROOT / "tests" / "fixtures" / "layout"
COUNTER_RUN = "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa"
VIOLATIONS_RUN = "bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb"
OVERSIZE_RUN = "cccccccccccccccccccccccccccccccc"


def plant(project_dir: Path, run_id: str, fixture: str) -> None:
    dest = project_dir / "build" / ".ss" / run_id / "out"
    shutil.copytree(FIXTURES / fixture, dest)


async def call(client: Client, **args: Any) -> dict[str, Any]:
    result = await client.call_tool("read_report", args)
    assert not result.is_error, result.content
    assert result.structured_content is not None
    data: dict[str, Any] = result.structured_content
    assert set(data) == {"ok", "summary", "details", "artifacts", "next_hints"}
    assert len(data["summary"].splitlines()) <= MAX_SUMMARY_LINES
    assert len(data["summary"]) <= MAX_SUMMARY_CHARS
    return data


async def fail(client: Client, **args: Any) -> str:
    result = await client.call_tool("read_report", args)
    assert result.is_error
    return str(result.content[0].text)  # type: ignore[union-attr]


@pytest.fixture
def setup(tmp_path: Path) -> tuple[Any, Path]:
    project, _ = create_project(tmp_path, "chip", "verilog", "Ada", "A chip.")
    plant(project.dir, COUNTER_RUN, "counter")
    plant(project.dir, VIOLATIONS_RUN, "violations")
    plant(project.dir, OVERSIZE_RUN, "oversize")
    return build_server(tmp_path, "verilog"), project.dir


async def test_read_report_is_registered_with_project_first(setup: tuple[Any, Path]) -> None:
    server, _ = setup
    async with Client(server) as client:
        tools = {t.name: t for t in (await client.list_tools()).tools}
    assert "read_report" in tools
    assert "read_report" in TOOL_MODULES
    assert next(iter(tools["read_report"].input_schema["properties"])) == "project"
    assert tools["read_report"].input_schema["properties"]["kind"]["default"] == "timing"
    assert tools["read_report"].input_schema["properties"]["top_n"]["default"] == 5
    assert TOOL_MODULES.index("job_cancel") < TOOL_MODULES.index("read_report")
    assert TOOL_MODULES.index("read_report") < TOOL_MODULES.index("status")


def test_description_names_the_worst_paths() -> None:
    assert "startpoint" in DESCRIPTION
    assert "endpoint" in DESCRIPTION
    assert "slack" in DESCRIPTION
    assert "corner" in DESCRIPTION
    assert "GPL-0302" in DESCRIPTION
    for kind in KINDS:
        assert kind in DESCRIPTION


async def test_timing_top_n_5_returns_worst_paths(setup: tuple[Any, Path]) -> None:
    server, _ = setup
    async with Client(server) as client:
        data = await call(client, project="chip", run_id=VIOLATIONS_RUN, kind="timing", top_n=5)
    assert data["ok"] is False
    paths = data["details"]["paths"]
    assert len(paths) == 5
    assert [p["slack"] for p in paths] == [-1.20, -0.90, -0.55, -0.40, -0.22]
    for path in paths:
        assert path["startpoint"]
        assert path["endpoint"]
        assert path["corner"] == "max_ss_100C_1v60"
        assert path["violated"] is True
    assert "core.a_reg[0]/Q" in data["summary"]
    assert data["details"]["run_id"] == VIOLATIONS_RUN


async def test_oversize_area_returns_utilization_failure_and_hints(
    setup: tuple[Any, Path],
) -> None:
    server, dest = setup
    async with Client(server) as client:
        data = await call(client, project="chip", run_id=OVERSIZE_RUN, kind="area")
    assert data["ok"] is False
    assert data["details"]["gpl_0302"] is True
    assert data["details"]["utilization"] == 1.42
    text = (data["summary"] + " " + " ".join(data["next_hints"])).lower()
    assert "gpl-0302" in text or "utilization" in text
    joined = " ".join(data["next_hints"]).lower()
    assert "tile" in joined
    assert "logic" in joined
    assert any(a["path"].startswith(run_out_rel(OVERSIZE_RUN)) for a in data["artifacts"])
    src = (dest / "build" / ".ss" / OVERSIZE_RUN / "out" / "oversize.v").read_text()
    assert "reg [63:0] a" in src and "a * b" in src


async def test_counter_reports_pass(setup: tuple[Any, Path]) -> None:
    server, _ = setup
    async with Client(server) as client:
        for kind in ("timing", "drc", "lvs", "antenna", "area", "power"):
            data = await call(client, project="chip", run_id=COUNTER_RUN, kind=kind)
            assert data["ok"] is True, kind
            assert data["details"]["kind"] == kind


async def test_usage_errors(setup: tuple[Any, Path]) -> None:
    server, _ = setup
    async with Client(server) as client:
        message = await fail(client, project="chip", run_id=COUNTER_RUN, kind="synth")
        assert "kind" in message and "timing" in message
        message = await fail(client, project="chip", run_id="not-a-job-id", kind="timing")
        assert "32" in message or "hex" in message
        missing = "d" * 32
        message = await fail(client, project="chip", run_id=missing, kind="timing")
        assert "no layout run" in message
        message = await fail(client, project="chip", run_id=COUNTER_RUN, kind="timing", top_n=0)
        assert "top_n" in message
        message = await fail(
            client, project="chip", run_id=COUNTER_RUN, kind="timing", top_n=MAX_TOP_N + 1
        )
        assert "top_n" in message
