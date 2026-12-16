# SPDX-FileCopyrightText: 2026 Adam Engelbrecht
# SPDX-License-Identifier: AGPL-3.0-or-later
#
# Under section 7 of the GNU AGPL version 3, you are granted the additional
# permission in OUTPUT-EXCEPTION.md: files this module writes into a user's
# project, and the text it copies into them, may be used under Apache-2.0.

"""`job_cancel`: kill a detached job container and record cancelled."""

from __future__ import annotations

import asyncio

from mcp.server import MCPServer
from mcp.types import ToolAnnotations

from siliconsmith.context import ServerContext
from siliconsmith.jobs import as_job_runner, cancel_job, tool_result
from siliconsmith.result import ToolResult
from siliconsmith.tools._common import get_project

DESCRIPTION = """\
Stop a long-running job. It docker-kills the detached container named from the job_id (never an \
arbitrary name from a file the container can write) and records status cancelled. Calling it \
again on a finished job returns that finished status without killing anything else. Use this \
when a layout run is stuck or you no longer want the result.
"""


def job_cancel(ctx: ServerContext, project: str, job_id: str) -> ToolResult:
    proj = get_project(ctx, project)
    runner = as_job_runner(ctx.get_runner())
    return tool_result(cancel_job(runner, proj.dir, job_id))


def register(server: MCPServer, ctx: ServerContext) -> None:
    @server.tool(
        name="job_cancel",
        description=DESCRIPTION,
        annotations=ToolAnnotations(read_only_hint=False, destructive_hint=True),
    )
    async def job_cancel_tool(project: str, job_id: str) -> ToolResult:
        return await asyncio.to_thread(job_cancel, ctx, project, job_id)
