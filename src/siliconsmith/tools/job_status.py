# SPDX-FileCopyrightText: 2026 Adam Engelbrecht
# SPDX-License-Identifier: AGPL-3.0-or-later
#
# Under section 7 of the GNU AGPL version 3, you are granted the additional
# permission in OUTPUT-EXCEPTION.md: files this module writes into a user's
# project, and the text it copies into them, may be used under Apache-2.0.

"""`job_status`: poll a long-running detached container by job id."""

from __future__ import annotations

import asyncio

from mcp.server import MCPServer
from mcp.types import ToolAnnotations

from siliconsmith.context import ServerContext
from siliconsmith.jobs import as_job_runner, refresh_job, tool_result
from siliconsmith.result import ToolResult
from siliconsmith.tools._common import get_project

DESCRIPTION = """\
Look up a long-running job by the job_id that start (or run_layout) returned. Layout takes \
minutes; the start call returns a handle at once so the agent loop is not blocked. status is \
running, succeeded, failed, cancelled or timeout. Job state lives under build/ so this still \
works after the MCP server restarts. Use job_wait to block with progress notifications, or \
job_cancel to stop the container. Unknown or malformed job ids are a tool error.
"""


def job_status(ctx: ServerContext, project: str, job_id: str) -> ToolResult:
    proj = get_project(ctx, project)
    runner = as_job_runner(ctx.get_runner())
    return tool_result(refresh_job(runner, proj.dir, job_id))


def register(server: MCPServer, ctx: ServerContext) -> None:
    @server.tool(
        name="job_status",
        description=DESCRIPTION,
        annotations=ToolAnnotations(read_only_hint=False, destructive_hint=False),
    )
    async def job_status_tool(project: str, job_id: str) -> ToolResult:
        return await asyncio.to_thread(job_status, ctx, project, job_id)
