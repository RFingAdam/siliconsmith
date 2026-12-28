# SPDX-FileCopyrightText: 2026 Adam Engelbrecht
# SPDX-License-Identifier: AGPL-3.0-or-later

"""export_tt writes a Tiny Tapeout repo to export/tt/ from spec.yaml."""

from __future__ import annotations

from pathlib import Path

import pytest
import yaml
from mcp import Client
from mcp.server.mcpserver.exceptions import ToolError

from siliconsmith.project import Project
from siliconsmith.scaffold import create_project
from siliconsmith.server import build_server
from siliconsmith.spec import parse_spec
from siliconsmith.tt_docs import render_info_md
from siliconsmith.tt_export import COUNTER_PORTS, EXPORT_REL, export_counter_fixture, export_project
from siliconsmith.tt_lock import load_tt_lock
from siliconsmith.wrapper import generate_wrapper

pytestmark = pytest.mark.anyio

FIXTURES = Path(__file__).parent / "fixtures" / "counter"


def spec_text() -> str:
    return FIXTURES.joinpath("spec.yaml").read_text()


def make_verilog_counter(tmp_path: Path) -> Project:
    return _fill_counter(tmp_path, "verilog")


def make_python_frontend_counter(tmp_path: Path, frontend: str) -> Project:
    return _fill_counter(tmp_path, frontend)


def _fill_counter(tmp_path: Path, frontend: str) -> Project:
    project, _ = create_project(tmp_path, "counter", frontend, "Ada Lovelace", "An 8-bit counter.")
    (project.dir / "spec.yaml").write_text(spec_text())
    verilog = FIXTURES.joinpath("verilog.v").read_text().replace("AGPL-3.0-or-later", "Apache-2.0")
    (project.dir / "src" / "counter.v").write_text(verilog)
    (project.dir / "src" / "project.v").write_text(
        generate_wrapper("counter", COUNTER_PORTS, "Ada Lovelace")
    )
    (project.dir / "test" / "test.py").write_text(
        FIXTURES.joinpath("test.py").read_text().replace("AGPL-3.0-or-later", "Apache-2.0")
    )
    return project


def test_exported_info_yaml_comes_from_the_spec(tmp_path: Path) -> None:
    project = make_verilog_counter(tmp_path)
    result = export_project(project)
    assert result.ok
    assert result.root == EXPORT_REL
    info = yaml.safe_load((project.dir / EXPORT_REL / "info.yaml").read_text())
    spec = parse_spec(spec_text())
    assert not isinstance(spec, list)
    assert info["project"]["clock_hz"] == spec.clock_hz == 10_000_000
    assert info["project"]["tiles"] == "1x1"
    assert info["project"]["top_module"] == "tt_um_counter"
    assert info["project"]["source_files"] == ["project.v", "counter.v"]
    assert info["project"]["title"] == spec.title
    assert info["project"]["description"] == spec.summary
    assert info["project"]["language"] == "Verilog"
    assert info["pinout"]["ui[0]"] == "count enable"
    assert info["pinout"]["uo[0]"] == "count bit 0"
    assert info["pinout"]["uo[7]"] == "count bit 7"
    assert info["pinout"]["ui[1]"] == ""
    assert info["yaml_version"] == 6


def test_exported_docs_match_the_spec_generator(tmp_path: Path) -> None:
    project = make_verilog_counter(tmp_path)
    export_project(project)
    spec = parse_spec(spec_text())
    assert not isinstance(spec, list)
    docs = (project.dir / EXPORT_REL / "docs" / "info.md").read_text()
    assert docs == render_info_md(spec, language="Verilog")
    assert "| ui_in[0] | input | count enable |" in docs
    assert "**R1.**" in docs
    assert "demo board" in docs.lower()
    assert "bringup/" in docs
    assert "hdl/" not in docs


def test_export_writes_only_to_export_tt(tmp_path: Path) -> None:
    project = make_verilog_counter(tmp_path)
    export_project(project)
    assert (project.dir / EXPORT_REL / "info.yaml").is_file()
    assert (project.dir / EXPORT_REL / "src" / "project.v").is_file()
    assert (project.dir / EXPORT_REL / "src" / "counter.v").is_file()
    assert (project.dir / EXPORT_REL / "src" / "config.json").is_file()
    assert (project.dir / EXPORT_REL / "test" / "Makefile").is_file()
    assert (project.dir / EXPORT_REL / "test" / "test.py").is_file()
    assert (project.dir / EXPORT_REL / "LICENSE").is_file()
    assert (project.dir / EXPORT_REL / ".github" / "workflows" / "gds.yaml").is_file()
    assert (project.dir / EXPORT_REL / "bringup" / "README.md").is_file()
    assert (project.dir / EXPORT_REL / "bringup" / "run.py").is_file()
    assert (project.dir / EXPORT_REL / "bringup" / "test_counter.py").is_file()
    assert not (project.dir / EXPORT_REL / "siliconsmith.toml").exists()
    assert not (project.dir / EXPORT_REL / "spec.yaml").exists()
    # The live project is not the export: export lives only under export/tt/.
    assert (project.dir / "siliconsmith.toml").is_file()


def test_export_workflow_is_pinned_to_tt_lock(tmp_path: Path) -> None:
    project = make_verilog_counter(tmp_path)
    export_project(project)
    lock = load_tt_lock()
    text = (project.dir / EXPORT_REL / ".github" / "workflows" / "gds.yaml").read_text()
    action = lock["shuttle"]["gds_action_commit"]
    tools = lock["tt_support_tools"]["commit"]
    assert f"TinyTapeout/tt-gds-action@{action}" in text
    assert f"TinyTapeout/tt-gds-action/precheck@{action}" in text
    assert f"TinyTapeout/tt-gds-action/gl_test@{action}" in text
    assert f"tools-ref: {tools}" in text
    assert "tools-ref: main" not in text
    assert "does not order" in text.lower() or "never orders" in text.lower()


def test_export_copies_makefile_byte_for_byte(tmp_path: Path) -> None:
    project = make_verilog_counter(tmp_path)
    export_project(project)
    assert (project.dir / EXPORT_REL / "test" / "Makefile").read_bytes() == (
        project.dir / "test" / "Makefile"
    ).read_bytes()


def test_export_writes_unverified_bringup_and_never_orders(tmp_path: Path) -> None:
    project = make_verilog_counter(tmp_path)
    result = export_project(project)
    assert result.ok
    readme = (project.dir / EXPORT_REL / "bringup" / "README.md").read_text()
    assert "unverified until run on hardware" in readme.lower()
    assert "never orders" in readme.lower() or "never pays" in readme.lower()
    body = (project.dir / EXPORT_REL / "bringup" / "test_counter.py").read_text()
    assert "import microcotb as cocotb" in body
    workflow = (project.dir / EXPORT_REL / ".github" / "workflows" / "gds.yaml").read_text()
    assert "never orders" in workflow.lower() or "does not order" in workflow.lower()
    assert "submit" in workflow.lower() or "pays" in workflow.lower()


@pytest.mark.parametrize("frontend", ["amaranth", "myhdl"])
def test_export_python_frontend_commits_verilog_and_copies_hdl(
    tmp_path: Path, frontend: str
) -> None:
    project = make_python_frontend_counter(tmp_path, frontend)
    result = export_project(project)
    assert result.ok
    info = yaml.safe_load((project.dir / EXPORT_REL / "info.yaml").read_text())
    language = {"amaranth": "Amaranth", "myhdl": "MyHDL"}[frontend]
    assert info["project"]["language"] == language
    assert info["project"]["source_files"] == ["project.v", "counter.v"]
    assert (project.dir / EXPORT_REL / "src" / "counter.v").is_file()
    assert (project.dir / EXPORT_REL / "src" / "project.v").is_file()
    assert (project.dir / EXPORT_REL / "hdl" / "counter.py").is_file()
    spec = parse_spec(spec_text())
    assert not isinstance(spec, list)
    docs = (project.dir / EXPORT_REL / "docs" / "info.md").read_text()
    assert docs == render_info_md(spec, language=language)
    assert "hdl/" in docs
    assert "Python" in docs
    assert "Verilog" in docs
    lower = docs.lower()
    assert "edit" in lower
    assert "build" in lower


def test_export_replaces_stale_files(tmp_path: Path) -> None:
    project = make_verilog_counter(tmp_path)
    export_project(project)
    junk = project.dir / EXPORT_REL / "stale.txt"
    junk.write_text("leftover\n")
    export_project(project)
    assert not junk.exists()
    assert (project.dir / EXPORT_REL / "info.yaml").is_file()


def test_export_needs_the_generated_verilog(tmp_path: Path) -> None:
    project, _ = create_project(tmp_path, "chip", "amaranth", "Ada", "A chip.")
    with pytest.raises(ToolError, match="emit_verilog"):
        export_project(project)


def test_export_counter_fixture_is_a_tt_tree(tmp_path: Path) -> None:
    dest = tmp_path / "out"
    export_counter_fixture(dest, work=tmp_path / "work")
    info = yaml.safe_load((dest / "info.yaml").read_text())
    assert info["project"]["top_module"] == "tt_um_counter"
    assert "Apache-2.0" in (dest / "src" / "counter.v").read_text()
    assert "AGPL" not in (dest / "src" / "counter.v").read_text()
    assert (dest / "docs" / "info.md").is_file()
    assert (dest / ".github" / "workflows" / "gds.yaml").is_file()


async def test_export_tt_tool_has_no_repo_dir(tmp_path: Path) -> None:
    project = make_verilog_counter(tmp_path)
    async with Client(build_server(tmp_path, None)) as client:
        tools = {t.name: t for t in (await client.list_tools()).tools}
        assert "export_tt" in tools
        props = tools["export_tt"].input_schema.get("properties", {})
        assert "repo_dir" not in props
        assert set(props) == {"project"}
        res = await client.call_tool("export_tt", {"project": "counter"})
        assert res.structured_content is not None
        out = res.structured_content
        assert out["ok"] is True
        assert out["details"]["root"] == EXPORT_REL
        assert "never" in out["summary"].lower() or "not" in out["summary"].lower()
        assert any("hand" in h.lower() or "push" in h.lower() for h in out["next_hints"])
    assert (project.dir / EXPORT_REL / "info.yaml").is_file()


async def test_export_tt_refuses_a_missing_project(tmp_path: Path) -> None:
    async with Client(build_server(tmp_path, None)) as client:
        res = await client.call_tool("export_tt", {"project": "missing"})
        assert res.is_error
