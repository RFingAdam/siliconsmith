# SPDX-FileCopyrightText: 2026 Adam Engelbrecht
# SPDX-License-Identifier: AGPL-3.0-or-later
#
# Under section 7 of the GNU AGPL version 3, you are granted the additional
# permission in OUTPUT-EXCEPTION.md: files this module writes into a user's
# project, and the text it copies into them, may be used under Apache-2.0.

"""`render_layout`: PNG or SVG of a saved LibreLane GDS, via the KLayout CLI."""

from __future__ import annotations

import asyncio
from pathlib import Path
from typing import Any, Literal

from mcp.server import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from mcp.types import ToolAnnotations
from pydantic import BaseModel, ConfigDict, Field, ValidationError

from siliconsmith.context import ServerContext
from siliconsmith.jobs import parse_job_id
from siliconsmith.paths import (
    FileTooLargeError,
    MissingFileError,
    project_lock,
    safe_read,
    walk_under,
)
from siliconsmith.result import Artifact, ToolResult
from siliconsmith.runners.docker import DockerRunner, ToolchainError
from siliconsmith.tools._common import get_project
from siliconsmith.tools.read_report import run_out_rel
from siliconsmith.tt_lock import librelane_image

FORMATS = ("png", "svg")
DEFAULT_FORMAT = "png"
RENDER_TIMEOUT_S = 120.0
MAX_FILES = 400
MAX_IMAGE_BYTES = 16 * 1024 * 1024
PNG_MAGIC = b"\x89PNG\r\n\x1a\n"
LIBRELANE_ENTRYPOINT = "python3"

DESCRIPTION = """\
Render a PNG or SVG of the final GDS from a saved LibreLane layout run. project is the project \
name; run_id is the 32-hex token that start / run_layout / the job tools returned. format is \
png (default) or svg. The picture is produced by the KLayout CLI as an external process \
(KLayout is GPL; this tool never imports the klayout Python module). The image path is \
returned in details.image and artifacts, and linked from the summary. The GDS is read from \
build/.ss/<run_id>/out (preferring final/gds/*.gds). Usage errors (bad format or run_id, \
missing run or GDS, missing LibreLane image) raise a tool error.
"""


class _Strict(BaseModel):
    model_config = ConfigDict(strict=True, extra="ignore")


class _RenderResult(_Strict):
    state: Literal["ok", "missing_gds", "klayout_missing", "klayout_failed"]
    format: Literal["png", "svg"]
    image: str = Field(min_length=1, max_length=400)
    gds: str = Field(min_length=1, max_length=400)
    bytes: int | None = Field(default=None, ge=0)
    width: int | None = Field(default=None, ge=1)
    height: int | None = Field(default=None, ge=1)
    message: str | None = Field(default=None, max_length=800)


def image_rel(run_id: str, fmt: str) -> str:
    return f"build/.ss/{parse_job_id(run_id)}/layout.{fmt}"


def find_gds(files: list[tuple[str, int]]) -> str | None:
    """Pick the final GDS from a LibreLane `out/` listing of (relative path, size)."""
    gds = [(path, size) for path, size in files if path.lower().endswith(".gds")]
    if not gds:
        return None
    preferred = [(path, size) for path, size in gds if path.startswith("final/gds/")]
    pool = preferred or gds
    named = [path for path, _ in pool if "tt_um_" in Path(path).name]
    if len(named) == 1:
        return named[0]
    return max(pool, key=lambda item: item[1])[0]


def _check_format(fmt: str) -> str:
    name = fmt.strip().lower()
    if name not in FORMATS:
        raise ToolError(f"format {fmt!r} is not a layout image; use one of: {', '.join(FORMATS)}")
    return name


def _list_run_files(project_dir: Path, run_id: str) -> list[tuple[str, int]]:
    rel = run_out_rel(run_id)
    try:
        listing = walk_under(project_dir, rel, allow_hidden=True, limit=MAX_FILES)
    except MissingFileError:
        raise ToolError(
            f"no layout run {run_id!r} under {rel}; start layout (run_layout) and use the "
            "run_id it returned, then call render_layout"
        ) from None
    prefix = rel.rstrip("/") + "/"
    files: list[tuple[str, int]] = []
    for path, size in listing:
        if path.startswith(prefix):
            files.append((path[len(prefix) :], size))
    return files


def _run_worker(ctx: ServerContext, request: dict[str, Any], project_dir: Path) -> Any:
    runner = ctx.get_runner()
    if isinstance(runner, DockerRunner):
        return runner.run(
            "render",
            request,
            project_dir=project_dir,
            timeout_s=RENDER_TIMEOUT_S,
            image=librelane_image(),
            entrypoint=LIBRELANE_ENTRYPOINT,
        )
    return runner.run("render", request, project_dir=project_dir, timeout_s=RENDER_TIMEOUT_S)


def _fail_from_worker(raw: _RenderResult) -> ToolError:
    if raw.state == "missing_gds":
        return ToolError(
            f"layout run has no GDS at {raw.gds}; run_layout with stage=full (or signoff) first"
        )
    if raw.state == "klayout_missing":
        image = librelane_image()
        return ToolError(
            "klayout was not found inside the layout container; "
            f"run `docker pull {image}` and call render_layout again"
        )
    detail = raw.message or "klayout failed"
    return ToolError(f"KLayout CLI could not render the GDS: {detail}")


def _verify_image(project_dir: Path, rel: str, fmt: str) -> int:
    try:
        data = safe_read(project_dir, rel, MAX_IMAGE_BYTES, allow_hidden=True)
    except MissingFileError:
        raise ToolError(f"KLayout CLI did not write {rel}") from None
    except FileTooLargeError:
        raise ToolError(
            f"{rel} is larger than {MAX_IMAGE_BYTES} bytes; the screenshot is too big to keep"
        ) from None
    if fmt == "png" and not data.startswith(PNG_MAGIC):
        raise ToolError(f"{rel} is not a PNG (KLayout CLI wrote an unreadable file)")
    if fmt == "svg" and b"<svg" not in data[:400].lower():
        raise ToolError(f"{rel} is not an SVG (KLayout CLI wrote an unreadable file)")
    return len(data)


def render_layout(
    ctx: ServerContext, project: str, run_id: str, fmt: str = DEFAULT_FORMAT
) -> ToolResult:
    parsed_fmt = _check_format(fmt)
    parse_job_id(run_id)
    proj = get_project(ctx, project)
    image = image_rel(run_id, parsed_fmt)
    with project_lock(proj.dir):
        files = _list_run_files(proj.dir, run_id)
        gds_rel = find_gds(files)
        if gds_rel is None:
            raise ToolError(
                f"layout run {run_id!r} has no GDS under {run_out_rel(run_id)}; "
                "run_layout with stage=full (or signoff) first, then call render_layout"
            )
        gds = f"{run_out_rel(run_id)}/{gds_rel}"
        request = {"gds": gds, "image": image, "format": parsed_fmt}
        try:
            outcome = _run_worker(ctx, request, proj.dir)
        except ToolchainError as exc:
            raise ToolError(str(exc)) from exc
    if outcome.timed_out:
        raise ToolError(
            f"rendering {gds} took longer than {RENDER_TIMEOUT_S:.0f} s; "
            "call render_layout again, or check that the LibreLane image is healthy"
        )
    raw = outcome.result
    if raw is None:
        raise ToolError(
            "the layout renderer failed inside the container. Call toolchain_info, then "
            f"`docker pull {librelane_image()}` if the LibreLane image is missing."
        )
    if isinstance(raw.get("error"), dict):
        err = raw["error"]
        kind = str(err.get("kind") or "")
        message = str(err.get("message") or "")
        raise ToolError(f"the layout renderer failed ({kind}: {message[:300]})")
    try:
        parsed = _RenderResult.model_validate(raw)
    except ValidationError:
        raise ToolError("the layout renderer returned an unreadable result") from None
    if parsed.state != "ok":
        raise _fail_from_worker(parsed)
    size = _verify_image(proj.dir, image, parsed_fmt)
    label = parsed_fmt.upper()
    linked = f"[{Path(image).name}]({image})"
    lines = [
        f"Rendered a {label} of the final GDS.",
        f"{linked} ({size} bytes).",
    ]
    details: dict[str, Any] = {
        "run_id": run_id,
        "format": parsed_fmt,
        "image": image,
        "gds": gds,
        "bytes": size,
        "width": parsed.width,
        "height": parsed.height,
    }
    return ToolResult.from_lines(
        True,
        lines,
        details=details,
        artifacts=[Artifact(path=image, kind=parsed_fmt)],
        next_hints=[
            "Open the image path in artifacts, or call read_report for timing and DRC numbers."
        ],
    )


def register(server: MCPServer, ctx: ServerContext) -> None:
    @server.tool(
        name="render_layout",
        description=DESCRIPTION,
        annotations=ToolAnnotations(read_only_hint=False, destructive_hint=False),
    )
    async def render_layout_tool(
        project: str, run_id: str, format: str = DEFAULT_FORMAT
    ) -> ToolResult:
        return await asyncio.to_thread(render_layout, ctx, project, run_id, format)
