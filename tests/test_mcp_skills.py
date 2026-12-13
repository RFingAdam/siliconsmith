# SPDX-FileCopyrightText: 2026 Adam Engelbrecht
# SPDX-License-Identifier: AGPL-3.0-or-later

"""MCP prompts and resources serve the packaged skill text."""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Any

import pytest
from mcp import Client, StdioServerParameters
from mcp.types import TextContent, TextResourceContents

from siliconsmith.knowledge import load, raw_text
from siliconsmith.mcp_skills import skill_uri
from siliconsmith.server import build_server

pytestmark = pytest.mark.anyio


def _doc_names() -> set[str]:
    return {d.name for d in load().docs}


def _prompt_text(result: Any) -> str:
    messages = result.messages
    assert messages, result
    content = messages[0].content
    if isinstance(content, str):
        return content
    if isinstance(content, TextContent):
        return content.text
    text = getattr(content, "text", None)
    if isinstance(text, str):
        return text
    raise AssertionError(f"unexpected prompt content: {content!r}")


def _resource_text(result: Any) -> str:
    contents = result.contents
    assert contents, result
    first = contents[0]
    if isinstance(first, TextResourceContents):
        return first.text
    text = getattr(first, "text", None)
    if isinstance(text, str):
        return text
    raise AssertionError(f"unexpected resource content: {first!r}")


async def test_list_prompts_and_resources_cover_every_document(tmp_path: Path) -> None:
    names = _doc_names()
    async with Client(build_server(tmp_path, None)) as client:
        prompts = (await client.list_prompts()).prompts
        resources = (await client.list_resources()).resources
    assert {p.name for p in prompts} == names
    assert {r.name for r in resources} == names
    assert {str(r.uri) for r in resources} == {skill_uri(n) for n in names}
    for resource in resources:
            assert resource.mime_type == "text/markdown"


async def test_prompts_and_resources_match_package_files(tmp_path: Path) -> None:
    async with Client(build_server(tmp_path, None)) as client:
        for doc in load().docs:
            expected = raw_text(doc.name)
            prompt = await client.get_prompt(doc.name)
            assert _prompt_text(prompt) == expected
            resource = await client.read_resource(skill_uri(doc.name))
            assert _resource_text(resource) == expected


async def test_explain_and_resource_share_the_same_source_file(tmp_path: Path) -> None:
    async with Client(build_server(tmp_path, None)) as client:
        explained = await client.call_tool("explain", {"topic": "chip-design-loop"})
        assert explained.structured_content is not None
        source = explained.structured_content["details"]["source"]
        assert source == "skills/chip-design-loop/SKILL.md"
        resource = await client.read_resource(skill_uri("chip-design-loop"))
        assert _resource_text(resource) == raw_text("chip-design-loop")
        assert "The chip design loop" in _resource_text(resource)


async def test_stdio_entry_point_exposes_prompts_and_resources(tmp_path: Path) -> None:
    params = StdioServerParameters(
        command=sys.executable, args=["-m", "siliconsmith.server", "--root", str(tmp_path)]
    )
    async with Client(params) as client:
        names = {p.name for p in (await client.list_prompts()).prompts}
        uris = {str(r.uri) for r in (await client.list_resources()).resources}
        text = _resource_text(await client.read_resource(skill_uri("glossary")))
    assert names == _doc_names()
    assert skill_uri("tt-rules") in uris
    assert text == raw_text("glossary")
    assert "## Latch" in text
