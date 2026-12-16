# SPDX-FileCopyrightText: 2026 Adam Engelbrecht
# SPDX-License-Identifier: AGPL-3.0-or-later
#
# Under section 7 of the GNU AGPL version 3, you are granted the additional
# permission in OUTPUT-EXCEPTION.md: files this module writes into a user's
# project, and the text it copies into them, may be used under Apache-2.0.

"""`job_wait`: wait on a job, sending MCP progress so clients do not time out."""

from __future__ import annotations

from mcp.server import MCPServer
from mcp.server.mcpserver import Context
from mcp.types import ToolAnnotations

from siliconsmith.context import ServerContext
from siliconsmith.jobs import WAIT_DEFAULT_S, as_job_runner, tool_result, wait_job
from siliconsmith.result import ToolResult
from siliconsmith.tools._common import get_project

DESCRIPTION = """\
Wait for a long-running job (the job_id that start / run_layout returned) and send MCP progress \
notifications about every 15 seconds so the client does not look stuck. Claude Code aborts a \
stdio call after 30 minutes without progress and moves calls longer than 2 minutes to the \
background; Codex has tool_timeout_sec (1800 s in the README snippet). This call returns after \
timeout_s seconds (default 60, at most 1500) even if the job is still running: call job_wait \
again, or job_status to poll, or job_cancel to stop it. ok is true when the job succeeded or is \
still running; false when it failed, timed out, or was cancelled.
"""


def register(server: MCPServer, ctx: ServerContext) -> None:
    @server.tool(
        name="job_wait",
        description=DESCRIPTION,
        annotations=ToolAnnotations(read_only_hint=False, destructive_hint=False),
    )
    async def job_wait_tool(
        project: str,
        job_id: str,
        mcp_ctx: Context,
        timeout_s: float = WAIT_DEFAULT_S,
    ) -> ToolResult:
        proj = get_project(ctx, project)
        runner = as_job_runner(ctx.get_runner())

        async def on_progress(progress: float, message: str | None) -> None:
            await mcp_ctx.report_progress(progress, message=message)

        record = await wait_job(
            runner, proj.dir, job_id, timeout_s=timeout_s, on_progress=on_progress
        )
        return tool_result(record)
