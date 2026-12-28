# SPDX-FileCopyrightText: 2026 Adam Engelbrecht
# SPDX-License-Identifier: AGPL-3.0-or-later

"""Convert MCP tool descriptors into OpenAI and Anthropic tool schemas."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Any


def _schema(tool: Any) -> dict[str, Any]:
    raw = getattr(tool, "input_schema", None)
    if raw is None:
        raw = getattr(tool, "inputSchema", None)
    if isinstance(raw, Mapping):
        return dict(raw)
    return {"type": "object", "properties": {}}


def mcp_tools_to_openai(tools: Sequence[Any]) -> list[dict[str, Any]]:
    return [
        {
            "type": "function",
            "function": {
                "name": tool.name,
                "description": tool.description or "",
                "parameters": _schema(tool),
            },
        }
        for tool in tools
    ]


def mcp_tools_to_anthropic(tools: Sequence[Any]) -> list[dict[str, Any]]:
    return [
        {
            "name": tool.name,
            "description": tool.description or "",
            "input_schema": _schema(tool),
        }
        for tool in tools
    ]


def openai_tools_to_anthropic(tools: Sequence[Mapping[str, Any]]) -> list[dict[str, Any]]:
    converted: list[dict[str, Any]] = []
    for tool in tools:
        if "function" in tool and isinstance(tool["function"], Mapping):
            fn = tool["function"]
            converted.append(
                {
                    "name": str(fn.get("name", "")),
                    "description": str(fn.get("description", "")),
                    "input_schema": dict(
                        fn.get("parameters") or {"type": "object", "properties": {}}
                    ),
                }
            )
        else:
            converted.append(dict(tool))
    return converted
