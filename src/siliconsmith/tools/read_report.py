# SPDX-FileCopyrightText: 2026 Adam Engelbrecht
# SPDX-License-Identifier: AGPL-3.0-or-later
#
# Under section 7 of the GNU AGPL version 3, you are granted the additional
# permission in OUTPUT-EXCEPTION.md: files this module writes into a user's
# project, and the text it copies into them, may be used under Apache-2.0.

"""`read_report`: parse LibreLane timing, DRC, LVS, antenna, area, power or log reports."""

from __future__ import annotations

import asyncio
from pathlib import Path

from mcp.server import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from mcp.types import ToolAnnotations

from siliconsmith.context import ServerContext
from siliconsmith.jobs import parse_job_id
from siliconsmith.parsers import KINDS, parse_run
from siliconsmith.paths import (
    FileTooLargeError,
    MissingFileError,
    project_lock,
    safe_read,
    walk_under,
)
from siliconsmith.result import Artifact, ToolResult
from siliconsmith.tools._common import get_project

DEFAULT_TOP_N = 5
MAX_TOP_N = 50
MAX_FILES = 400
MAX_REPORT_BYTES = 4 * 1024 * 1024
RUN_OUT = "build/.ss/{run_id}/out"

DESCRIPTION = """\
Parse a saved LibreLane layout run. project is the project name; run_id is the 32-hex token \
that start / run_layout / the job tools returned. kind is timing, drc, lvs, antenna, area, \
power or log. top_n (default 5) is how many of the worst items to keep: for timing, the worst \
paths with startpoint, endpoint, slack and corner; for DRC and antenna, the worst rules or \
nets. Reports are read from build/.ss/<run_id>/out (the LibreLane run folder). Usage errors \
(bad kind or run_id, missing run) raise a tool error. A design failure (negative slack, DRC, \
LVS, antenna leftovers, utilization / GPL-0302) returns ok=false with next_hints. Power is \
informational (ok=true when a report exists).
"""


def run_out_rel(run_id: str) -> str:
    return RUN_OUT.format(run_id=parse_job_id(run_id))


def _check_args(kind: str, top_n: int) -> str:
    name = kind.strip().lower()
    if name not in KINDS:
        raise ToolError(f"kind {kind!r} is not a layout report; use one of: {', '.join(KINDS)}")
    if not isinstance(top_n, int) or isinstance(top_n, bool) or top_n < 1 or top_n > MAX_TOP_N:
        raise ToolError(f"top_n must be an integer from 1 to {MAX_TOP_N} (default {DEFAULT_TOP_N})")
    return name


def _load_run_files(project_dir: Path, run_id: str) -> dict[str, str]:
    rel = run_out_rel(run_id)
    try:
        listing = walk_under(project_dir, rel, allow_hidden=True, limit=MAX_FILES)
    except MissingFileError:
        raise ToolError(
            f"no layout run {run_id!r} under {rel}; start layout (run_layout) and use the "
            "run_id it returned, then call read_report"
        ) from None
    if len(listing) > MAX_FILES:
        listing = listing[:MAX_FILES]
    files: dict[str, str] = {}
    prefix = rel.rstrip("/") + "/"
    for path, size in listing:
        if size > MAX_REPORT_BYTES:
            continue
        if not path.startswith(prefix):
            continue
        try:
            data = safe_read(project_dir, path, MAX_REPORT_BYTES, allow_hidden=True)
        except (MissingFileError, FileTooLargeError, ToolError):
            continue
        try:
            files[path[len(prefix) :]] = data.decode("utf-8")
        except UnicodeDecodeError:
            continue
    if not files:
        raise ToolError(f"layout run {run_id!r} has no readable report files under {rel}")
    return files


def read_report(
    ctx: ServerContext,
    project: str,
    run_id: str,
    kind: str = "timing",
    top_n: int = DEFAULT_TOP_N,
) -> ToolResult:
    parsed_kind = _check_args(kind, top_n)
    parse_job_id(run_id)
    proj = get_project(ctx, project)
    with project_lock(proj.dir):
        files = _load_run_files(proj.dir, run_id)
    report = parse_run(files, parsed_kind, top_n=top_n)
    details = {"kind": parsed_kind, "run_id": run_id, "top_n": top_n, **report.details}
    artifacts = [
        Artifact(path=f"{run_out_rel(run_id)}/{rel}", kind=parsed_kind)
        for rel in report.artifacts[:20]
    ]
    return ToolResult.from_lines(
        report.ok,
        report.summary_lines or [f"No {parsed_kind} findings."],
        details=details,
        artifacts=artifacts,
        next_hints=report.next_hints,
    )


def register(server: MCPServer, ctx: ServerContext) -> None:
    @server.tool(
        name="read_report",
        description=DESCRIPTION,
        annotations=ToolAnnotations(read_only_hint=True),
    )
    async def read_report_tool(
        project: str,
        run_id: str,
        kind: str = "timing",
        top_n: int = DEFAULT_TOP_N,
    ) -> ToolResult:
        return await asyncio.to_thread(read_report, ctx, project, run_id, kind, top_n)
