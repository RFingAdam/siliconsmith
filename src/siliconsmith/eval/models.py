# SPDX-FileCopyrightText: 2026 Adam Engelbrecht
# SPDX-License-Identifier: AGPL-3.0-or-later

"""Chat types and HTTP clients for OpenAI-compatible and Anthropic Messages APIs."""

from __future__ import annotations

import json
import urllib.error
import urllib.request
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any, Protocol

from siliconsmith.eval.cost import Usage
from siliconsmith.eval.tools import openai_tools_to_anthropic

OPENAI_URL = "https://api.openai.com/v1/chat/completions"
ANTHROPIC_URL = "https://api.anthropic.com/v1/messages"
ANTHROPIC_VERSION = "2023-06-01"
HTTP_TIMEOUT_S = 120.0
ERROR_BODY_CHARS = 500


@dataclass(frozen=True)
class ToolCall:
    id: str
    name: str
    arguments: dict[str, Any]


@dataclass
class Message:
    role: str
    content: str = ""
    tool_calls: tuple[ToolCall, ...] = ()
    tool_call_id: str | None = None


class Completer(Protocol):
    def complete(
        self, messages: list[Message], tools: list[dict[str, Any]]
    ) -> tuple[Message, Usage]: ...


class HttpTransport(Protocol):
    def post_json(
        self, url: str, headers: Mapping[str, str], body: Mapping[str, Any]
    ) -> dict[str, Any]: ...


class ModelError(RuntimeError):
    """The model HTTP call failed. The message must not include the API key."""


def openai_headers(api_key: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {api_key}"}


def anthropic_headers(api_key: str) -> dict[str, str]:
    return {"x-api-key": api_key, "anthropic-version": ANTHROPIC_VERSION}


def _usage_map(payload: Mapping[str, Any]) -> Mapping[str, Any]:
    raw = payload.get("usage")
    return raw if isinstance(raw, Mapping) else {}


def parse_arguments(raw: str) -> dict[str, Any]:
    try:
        data = json.loads(raw)
    except json.JSONDecodeError:
        return {}
    return data if isinstance(data, dict) else {}


def parse_openai_response(payload: Mapping[str, Any]) -> tuple[Message, Usage]:
    choices = payload.get("choices")
    if not isinstance(choices, list) or not choices:
        raise ModelError("OpenAI response had no choices")
    first = choices[0]
    if not isinstance(first, Mapping):
        raise ModelError("OpenAI choice was not an object")
    raw_message = first.get("message")
    if not isinstance(raw_message, Mapping):
        raise ModelError("OpenAI choice had no message")
    calls: list[ToolCall] = []
    for item in raw_message.get("tool_calls") or ():
        if not isinstance(item, Mapping):
            continue
        fn = item.get("function")
        if not isinstance(fn, Mapping):
            continue
        calls.append(
            ToolCall(
                id=str(item.get("id", "")),
                name=str(fn.get("name", "")),
                arguments=parse_arguments(str(fn.get("arguments", "{}"))),
            )
        )
    content = raw_message.get("content")
    usage_raw = _usage_map(payload)
    usage = Usage(
        int(usage_raw.get("prompt_tokens", 0) or 0),
        int(usage_raw.get("completion_tokens", 0) or 0),
    )
    return (
        Message(
            role="assistant",
            content="" if content is None else str(content),
            tool_calls=tuple(calls),
        ),
        usage,
    )


def parse_anthropic_response(payload: Mapping[str, Any]) -> tuple[Message, Usage]:
    blocks = payload.get("content") or []
    if not isinstance(blocks, list):
        raise ModelError("Anthropic response content was not a list")
    texts: list[str] = []
    calls: list[ToolCall] = []
    for block in blocks:
        if not isinstance(block, Mapping):
            continue
        kind = block.get("type")
        if kind == "text":
            texts.append(str(block.get("text", "")))
        elif kind == "tool_use":
            raw_input = block.get("input")
            arguments = dict(raw_input) if isinstance(raw_input, Mapping) else {}
            calls.append(
                ToolCall(
                    id=str(block.get("id", "")),
                    name=str(block.get("name", "")),
                    arguments=arguments,
                )
            )
    usage_raw = _usage_map(payload)
    usage = Usage(
        int(usage_raw.get("input_tokens", 0) or 0),
        int(usage_raw.get("output_tokens", 0) or 0),
    )
    return (
        Message(role="assistant", content="\n".join(texts), tool_calls=tuple(calls)),
        usage,
    )


def _request_headers(extra: Mapping[str, str]) -> dict[str, str]:
    return {"Content-Type": "application/json", **dict(extra)}


class UrllibTransport:
    """POST JSON with stdlib urllib. Timeouts and HTTP errors never include header values."""

    def post_json(
        self, url: str, headers: Mapping[str, str], body: Mapping[str, Any]
    ) -> dict[str, Any]:
        data = json.dumps(body).encode("utf-8")
        request = urllib.request.Request(
            url, data=data, headers=_request_headers(headers), method="POST"
        )
        try:
            with urllib.request.urlopen(request, timeout=HTTP_TIMEOUT_S) as response:
                payload = json.loads(response.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            detail = exc.read().decode("utf-8", errors="replace")[:ERROR_BODY_CHARS]
            raise ModelError(f"HTTP {exc.code} from {url}: {detail}") from None
        except urllib.error.URLError as exc:
            raise ModelError(f"request to {url} failed: {exc.reason}") from None
        if not isinstance(payload, dict):
            raise ModelError(f"{url} did not return a JSON object")
        return payload


def _openai_messages(messages: Sequence[Message]) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    for message in messages:
        if message.role == "tool":
            out.append(
                {
                    "role": "tool",
                    "tool_call_id": message.tool_call_id or "",
                    "content": message.content,
                }
            )
            continue
        item: dict[str, Any] = {"role": message.role, "content": message.content or None}
        if message.tool_calls:
            item["tool_calls"] = [
                {
                    "id": call.id,
                    "type": "function",
                    "function": {"name": call.name, "arguments": json.dumps(call.arguments)},
                }
                for call in message.tool_calls
            ]
        out.append(item)
    return out


def _split_system(messages: Sequence[Message]) -> tuple[str, list[Message]]:
    system: list[str] = []
    rest: list[Message] = []
    for message in messages:
        if message.role == "system":
            system.append(message.content)
        else:
            rest.append(message)
    return "\n\n".join(system), rest


def _anthropic_messages(messages: Sequence[Message]) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    pending_tools: list[dict[str, Any]] = []
    for message in messages:
        if message.role == "tool":
            pending_tools.append(
                {
                    "type": "tool_result",
                    "tool_use_id": message.tool_call_id or "",
                    "content": message.content,
                }
            )
            continue
        if pending_tools:
            out.append({"role": "user", "content": pending_tools})
            pending_tools = []
        if message.role == "assistant":
            content: list[dict[str, Any]] = []
            if message.content:
                content.append({"type": "text", "text": message.content})
            for call in message.tool_calls:
                content.append(
                    {"type": "tool_use", "id": call.id, "name": call.name, "input": call.arguments}
                )
            out.append({"role": "assistant", "content": content or [{"type": "text", "text": ""}]})
        elif message.role == "user":
            out.append({"role": "user", "content": message.content})
    if pending_tools:
        out.append({"role": "user", "content": pending_tools})
    return out


@dataclass
class OpenAIClient:
    model: str
    api_key: str
    transport: HttpTransport = field(default_factory=UrllibTransport)

    def complete(
        self, messages: list[Message], tools: list[dict[str, Any]]
    ) -> tuple[Message, Usage]:
        body = {"model": self.model, "messages": _openai_messages(messages), "tools": tools}
        payload = self.transport.post_json(OPENAI_URL, openai_headers(self.api_key), body)
        return parse_openai_response(payload)


@dataclass
class AnthropicClient:
    model: str
    api_key: str
    transport: HttpTransport = field(default_factory=UrllibTransport)
    max_tokens: int = 8192

    def complete(
        self, messages: list[Message], tools: list[dict[str, Any]]
    ) -> tuple[Message, Usage]:
        system, rest = _split_system(messages)
        body: dict[str, Any] = {
            "model": self.model,
            "max_tokens": self.max_tokens,
            "messages": _anthropic_messages(rest),
            "tools": openai_tools_to_anthropic(tools),
        }
        if system:
            body["system"] = system
        payload = self.transport.post_json(ANTHROPIC_URL, anthropic_headers(self.api_key), body)
        return parse_anthropic_response(payload)
