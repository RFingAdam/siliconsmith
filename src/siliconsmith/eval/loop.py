# SPDX-FileCopyrightText: 2026 Adam Engelbrecht
# SPDX-License-Identifier: AGPL-3.0-or-later

"""One design through the Siliconsmith MCP loop for a chosen model."""

from __future__ import annotations

import json
from typing import Any, Protocol

from siliconsmith.eval.cost import Usage
from siliconsmith.eval.models import Completer, Message, ToolCall
from siliconsmith.eval.prompts import Prompt
from siliconsmith.eval.report import DesignResult
from siliconsmith.eval.tools import mcp_tools_to_openai
from siliconsmith.server import INSTRUCTIONS

DEFAULT_MAX_ITERATIONS = 8


class McpSession(Protocol):
    async def list_tools(self) -> Any: ...

    async def call_tool(self, name: str, arguments: dict[str, Any] | None = None) -> Any: ...


def _tool_text(result: Any) -> str:
    if getattr(result, "is_error", False):
        content = getattr(result, "content", None) or []
        if content:
            first = content[0]
            return str(getattr(first, "text", first))
        return "tool error"
    data = getattr(result, "structured_content", None)
    if isinstance(data, dict):
        return json.dumps(data)
    if content := getattr(result, "content", None):
        first = content[0]
        return str(getattr(first, "text", first))
    return "{}"


def _run_tests_passed(name: str, result: Any) -> bool:
    if name != "run_tests" or getattr(result, "is_error", False):
        return False
    data = getattr(result, "structured_content", None)
    return isinstance(data, dict) and data.get("ok") is True


def _system_prompt(prompt: Prompt) -> str:
    return (
        f"{INSTRUCTIONS} You are being scored on a fixed prompt set. Use only the listed "
        f"tools. Create a Verilog project named {prompt.project}. A design passes only when "
        "run_tests returns ok=true on icarus. Do not call approve. Stop after the tests pass."
    )


async def run_design_loop(
    prompt: Prompt,
    *,
    model: Completer,
    mcp: McpSession,
    max_iterations: int = DEFAULT_MAX_ITERATIONS,
) -> DesignResult:
    """Drive `prompt` until run_tests passes, the model stops, or `max_iterations` turns."""
    listed = await mcp.list_tools()
    tools = mcp_tools_to_openai(listed.tools)
    messages: list[Message] = [
        Message(role="system", content=_system_prompt(prompt)),
        Message(role="user", content=prompt.prompt),
    ]
    usage = Usage(0, 0)
    n_tools = 0
    passed = False
    stop_reason = "max_iterations"
    turns = 0
    while turns < max_iterations:
        turns += 1
        reply, used = model.complete(messages, tools)
        usage = usage + used
        messages.append(reply)
        if not reply.tool_calls:
            stop_reason = "no_tool_calls"
            break
        for call in reply.tool_calls:
            n_tools += 1
            result = await _invoke(mcp, call)
            messages.append(Message(role="tool", content=_tool_text(result), tool_call_id=call.id))
            if _run_tests_passed(call.name, result):
                passed = True
        if passed:
            stop_reason = "passed"
            break
    return DesignResult(
        id=prompt.id,
        title=prompt.title,
        passed=passed,
        iterations=turns,
        tool_calls=n_tools,
        usage=usage,
        cost_usd=None,
        stop_reason=stop_reason,
    )


async def _invoke(mcp: McpSession, call: ToolCall) -> Any:
    try:
        return await mcp.call_tool(call.name, call.arguments)
    except Exception as exc:
        return type(
            "Raised",
            (),
            {
                "is_error": True,
                "structured_content": None,
                "content": [type("Text", (), {"text": f"{type(exc).__name__}: {exc}"})()],
            },
        )()
