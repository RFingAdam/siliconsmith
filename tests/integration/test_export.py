# SPDX-FileCopyrightText: 2026 Adam Engelbrecht
# SPDX-License-Identifier: AGPL-3.0-or-later

"""export_tt of the Verilog counter through the MCP tools, after emit_verilog."""

from __future__ import annotations

from pathlib import Path

import pytest
import yaml
from mcp import Client

from integration.test_emit import call, make_project
from integration.test_sim import counter_project
from siliconsmith.runners.docker import DockerRunner
from siliconsmith.server import build_server
from siliconsmith.tt_export import EXPORT_REL

pytestmark = [pytest.mark.integration, pytest.mark.anyio]


@pytest.fixture
def server(tmp_path: Path, runner: DockerRunner, image: str) -> Client:
    return Client(build_server(tmp_path, None, runner=runner, image=image))


async def test_export_tt_counter_after_emit(server: Client, tmp_path: Path) -> None:
    async with server as client:
        project = await counter_project(client, tmp_path, "verilog")
        emitted = await call(client, "emit_verilog", project="counter")
        assert emitted["ok"] is True, emitted["summary"]
        out = await call(client, "export_tt", project="counter")
        assert out["ok"] is True
        assert out["details"]["root"] == EXPORT_REL
        assert "never" in out["summary"].lower()
    root = project / EXPORT_REL
    info = yaml.safe_load((root / "info.yaml").read_text())
    assert info["project"]["top_module"] == "tt_um_counter"
    assert info["project"]["source_files"] == ["project.v", "counter.v"]
    assert info["pinout"]["ui[0]"] == "count enable"
    docs = (root / "docs" / "info.md").read_text()
    assert "| ui_in[0] | input | count enable |" in docs
    assert (root / "src" / "counter.v").is_file()
    assert (root / "src" / "project.v").is_file()
    assert (root / ".github" / "workflows" / "gds.yaml").is_file()
    assert (root / "bringup" / "README.md").is_file()
    assert "demo board" in docs.lower()
    assert "bringup/" in docs


async def test_export_tt_amaranth_needs_emit(server: Client, tmp_path: Path) -> None:
    async with server as client:
        await make_project(client, tmp_path, "amaranth")
        result = await client.call_tool("export_tt", {"project": "counter"})
        assert result.is_error
        message = str(result.content[0].text)  # type: ignore[union-attr]
        assert "emit_verilog" in message


@pytest.mark.parametrize("frontend", ["amaranth", "myhdl"])
async def test_export_tt_python_frontend_after_emit(
    server: Client, tmp_path: Path, frontend: str
) -> None:
    async with server as client:
        project = await counter_project(client, tmp_path, frontend)
        emitted = await call(client, "emit_verilog", project="counter")
        assert emitted["ok"] is True, emitted["summary"]
        out = await call(client, "export_tt", project="counter")
        assert out["ok"] is True
    root = project / EXPORT_REL
    info = yaml.safe_load((root / "info.yaml").read_text())
    language = {"amaranth": "Amaranth", "myhdl": "MyHDL"}[frontend]
    assert info["project"]["language"] == language
    assert info["project"]["source_files"] == ["project.v", "counter.v"]
    assert (root / "src" / "counter.v").is_file()
    assert (root / "hdl" / "counter.py").is_file()
    docs = (root / "docs" / "info.md").read_text()
    assert "hdl/" in docs
    assert "Python" in docs
    assert "Verilog" in docs
    assert (root / "bringup" / "README.md").is_file()
