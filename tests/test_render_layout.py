# SPDX-FileCopyrightText: 2026 Adam Engelbrecht
# SPDX-License-Identifier: AGPL-3.0-or-later

"""MCP tool `render_layout`: KLayout CLI screenshot of a saved LibreLane GDS."""

from __future__ import annotations

import ast
from pathlib import Path
from typing import Any

import pytest
from conftest import REPO_ROOT, FakeRunner
from gds_bytes import MINIMAL_PNG, MINIMAL_SVG, PNG_MAGIC, write_minimal_gds
from mcp import Client
from mcp.server.mcpserver.exceptions import ToolError

from siliconsmith.context import ServerContext
from siliconsmith.result import MAX_SUMMARY_CHARS, MAX_SUMMARY_LINES
from siliconsmith.runners.base import WorkerOutcome
from siliconsmith.runners.docker import DockerRunner
from siliconsmith.scaffold import create_project
from siliconsmith.server import build_server
from siliconsmith.tools import TOOL_MODULES
from siliconsmith.tools.read_report import run_out_rel
from siliconsmith.tools.render_layout import (
    DESCRIPTION,
    FORMATS,
    find_gds,
    image_rel,
    render_layout,
)
from siliconsmith.tt_lock import librelane_image

pytestmark = pytest.mark.anyio

COUNTER_RUN = "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa"


def plant_gds(project_dir: Path, run_id: str, rel: str = "final/gds/tt_um_chip.gds") -> Path:
    dest = project_dir / "build" / ".ss" / run_id / "out" / rel
    write_minimal_gds(dest, name="tt_um_chip")
    return dest


class RenderRunner(FakeRunner):
    """Writes the image the worker would, then returns a canned outcome."""

    def run(self, verb: str, request: Any, *, project_dir: Path, timeout_s: float) -> WorkerOutcome:
        assert verb == "render"
        out = project_dir / request["image"]
        out.parent.mkdir(parents=True, exist_ok=True)
        if request["format"] == "svg":
            out.write_text(MINIMAL_SVG)
        else:
            out.write_bytes(MINIMAL_PNG)
        self.calls.append((verb, request, project_dir, timeout_s))
        if self.outcomes:
            return self.outcomes.pop(0)
        return WorkerOutcome(
            exit_code=0,
            result={
                "ok": True,
                "verb": "render",
                "state": "ok",
                "format": request["format"],
                "image": request["image"],
                "gds": request["gds"],
                "bytes": out.stat().st_size,
                "width": 2000,
                "height": 2000,
            },
            stdout_tail="",
            stderr_tail="",
            timed_out=False,
        )


def setup_project(tmp_path: Path, runner: FakeRunner | None = None) -> tuple[Any, Path]:
    project, _ = create_project(tmp_path, "chip", "verilog", "Ada", "A chip.")
    plant_gds(project.dir, COUNTER_RUN)
    server = build_server(tmp_path, "verilog", runner=runner or RenderRunner())
    return server, project.dir


async def call(client: Client, **args: Any) -> dict[str, Any]:
    result = await client.call_tool("render_layout", args)
    assert not result.is_error, result.content
    assert result.structured_content is not None
    data: dict[str, Any] = result.structured_content
    assert set(data) == {"ok", "summary", "details", "artifacts", "next_hints"}
    assert len(data["summary"].splitlines()) <= MAX_SUMMARY_LINES
    assert len(data["summary"]) <= MAX_SUMMARY_CHARS
    return data


async def fail(client: Client, **args: Any) -> str:
    result = await client.call_tool("render_layout", args)
    assert result.is_error
    return str(result.content[0].text)  # type: ignore[union-attr]


async def test_render_layout_is_registered_with_project_first(tmp_path: Path) -> None:
    server, _ = setup_project(tmp_path)
    async with Client(server) as client:
        tools = {t.name: t for t in (await client.list_tools()).tools}
    assert "render_layout" in tools
    assert "render_layout" in TOOL_MODULES
    assert next(iter(tools["render_layout"].input_schema["properties"])) == "project"
    assert tools["render_layout"].input_schema["properties"]["format"]["default"] == "png"
    assert TOOL_MODULES.index("read_report") < TOOL_MODULES.index("render_layout")
    assert TOOL_MODULES.index("render_layout") < TOOL_MODULES.index("status")


def test_description_names_klayout_cli_and_formats() -> None:
    assert "KLayout" in DESCRIPTION
    assert "CLI" in DESCRIPTION or "command" in DESCRIPTION.lower()
    assert "import" in DESCRIPTION.lower()
    for name in FORMATS:
        assert name in DESCRIPTION
    assert "png" in DESCRIPTION


def test_source_never_imports_klayout() -> None:
    src = REPO_ROOT / "src"
    offenders = []
    for path in src.rglob("*.py"):
        tree = ast.parse(path.read_text())
        for node in ast.walk(tree):
            names: list[str] = []
            if isinstance(node, ast.Import):
                names = [alias.name for alias in node.names]
            elif isinstance(node, ast.ImportFrom) and node.module:
                names = [node.module]
            if any(name == "klayout" or name.startswith("klayout.") for name in names):
                offenders.append(str(path.relative_to(REPO_ROOT)))
    assert offenders == []


def test_find_gds_prefers_final_gds() -> None:
    files = [
        ("tmp/scratch.gds", 10),
        ("final/gds/tt_um_chip.gds", 100),
        ("reports/notes.txt", 4),
    ]
    assert find_gds(files) == "final/gds/tt_um_chip.gds"


def test_find_gds_falls_back_to_any_gds() -> None:
    assert find_gds([("runs/foo.gds", 20)]) == "runs/foo.gds"


def test_find_gds_missing_is_empty() -> None:
    assert find_gds([("final/metrics.json", 12)]) is None


async def test_png_is_written_and_linked_from_the_summary(tmp_path: Path) -> None:
    server, dest = setup_project(tmp_path)
    async with Client(server) as client:
        data = await call(client, project="chip", run_id=COUNTER_RUN)
    image = image_rel(COUNTER_RUN, "png")
    assert data["ok"] is True
    assert data["details"]["format"] == "png"
    assert data["details"]["image"] == image
    assert data["details"]["run_id"] == COUNTER_RUN
    assert image in data["summary"]
    assert f"]({image})" in data["summary"]
    assert any(a["path"] == image and a["kind"] == "png" for a in data["artifacts"])
    raw = (dest / image).read_bytes()
    assert raw.startswith(PNG_MAGIC)


async def test_svg_format_writes_an_svg(tmp_path: Path) -> None:
    server, dest = setup_project(tmp_path)
    async with Client(server) as client:
        data = await call(client, project="chip", run_id=COUNTER_RUN, format="svg")
    image = image_rel(COUNTER_RUN, "svg")
    assert data["ok"] is True
    assert data["details"]["format"] == "svg"
    assert image in data["summary"]
    assert f"]({image})" in data["summary"]
    text = (dest / image).read_text()
    assert text.lstrip().startswith("<svg")


async def test_usage_errors(tmp_path: Path) -> None:
    server, dest = setup_project(tmp_path)
    async with Client(server) as client:
        message = await fail(client, project="chip", run_id=COUNTER_RUN, format="pdf")
        assert "png" in message and "svg" in message
        message = await fail(client, project="chip", run_id="not-a-job-id")
        assert "32" in message or "hex" in message
        missing = "d" * 32
        message = await fail(client, project="chip", run_id=missing)
        assert "no layout run" in message
        empty = "e" * 32
        (dest / "build" / ".ss" / empty / "out").mkdir(parents=True)
        (dest / "build" / ".ss" / empty / "out" / "metrics.json").write_text("{}")
        message = await fail(client, project="chip", run_id=empty)
        assert "GDS" in message or "gds" in message


def test_render_layout_asks_the_worker_for_klayout(
    tmp_path: Path,
) -> None:
    runner = RenderRunner()
    project, _ = create_project(tmp_path, "chip", "verilog", "Ada", "A chip.")
    plant_gds(project.dir, COUNTER_RUN)
    ctx = ServerContext(root=tmp_path, default_frontend="verilog", runner=runner)
    result = render_layout(ctx, "chip", COUNTER_RUN, "png")
    assert result.ok
    assert runner.calls
    verb, request, _, _ = runner.calls[0]
    assert verb == "render"
    assert request["format"] == "png"
    assert request["gds"].endswith(".gds")
    assert request["image"] == image_rel(COUNTER_RUN, "png")


def test_render_layout_does_not_wipe_the_layout_run(tmp_path: Path) -> None:
    runner = RenderRunner()
    project, _ = create_project(tmp_path, "chip", "verilog", "Ada", "A chip.")
    gds = plant_gds(project.dir, COUNTER_RUN)
    ctx = ServerContext(root=tmp_path, default_frontend="verilog", runner=runner)
    render_layout(ctx, "chip", COUNTER_RUN, "png")
    assert gds.is_file()
    assert (project.dir / "build" / ".ss" / COUNTER_RUN / "out").is_dir()


def test_docker_runner_uses_the_pinned_librelane_image(tmp_path: Path) -> None:
    class Spy(DockerRunner):
        def __init__(self) -> None:
            super().__init__("ghcr.io/example/toolchain:ctx-abc")
            self.seen: dict[str, object] = {}

        def run(self, verb: str, request: Any, **kwargs: Any) -> WorkerOutcome:  # type: ignore[override]
            self.seen = {"verb": verb, "request": request, **kwargs}
            out = Path(kwargs["project_dir"]) / request["image"]
            out.parent.mkdir(parents=True, exist_ok=True)
            out.write_bytes(MINIMAL_PNG)
            return WorkerOutcome(
                exit_code=0,
                result={
                    "ok": True,
                    "state": "ok",
                    "format": "png",
                    "image": request["image"],
                    "gds": request["gds"],
                    "bytes": len(MINIMAL_PNG),
                    "width": 2000,
                    "height": 2000,
                },
                stdout_tail="",
                stderr_tail="",
                timed_out=False,
            )

    spy = Spy()
    project, _ = create_project(tmp_path, "chip", "verilog", "Ada", "A chip.")
    plant_gds(project.dir, COUNTER_RUN)
    ctx = ServerContext(root=tmp_path, default_frontend="verilog", runner=spy)
    result = render_layout(ctx, "chip", COUNTER_RUN, "png")
    assert result.ok
    assert spy.seen["verb"] == "render"
    assert spy.seen["image"] == librelane_image()
    assert spy.seen["entrypoint"] == "python3"
    assert spy.seen["timeout_s"] == 120.0


def test_librelane_image_is_digest_pinned() -> None:
    name = librelane_image()
    assert name.startswith("ghcr.io/librelane/librelane:3.0.14@sha256:")
    assert len(name.split("@", 1)[1]) == len("sha256:") + 64


def test_run_out_rel_matches_read_report() -> None:
    assert run_out_rel(COUNTER_RUN) == f"build/.ss/{COUNTER_RUN}/out"


def test_worker_failure_is_a_tool_error(tmp_path: Path) -> None:
    runner = FakeRunner(
        WorkerOutcome(
            exit_code=0,
            result={
                "ok": False,
                "verb": "render",
                "error": {"kind": "FileNotFoundError", "message": "klayout"},
            },
            stdout_tail="",
            stderr_tail="",
            timed_out=False,
        )
    )
    project, _ = create_project(tmp_path, "chip", "verilog", "Ada", "A chip.")
    plant_gds(project.dir, COUNTER_RUN)
    ctx = ServerContext(root=tmp_path, default_frontend="verilog", runner=runner)
    with pytest.raises(ToolError, match="klayout"):
        render_layout(ctx, "chip", COUNTER_RUN, "png")
