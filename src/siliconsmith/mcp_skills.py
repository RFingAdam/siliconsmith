# SPDX-FileCopyrightText: 2026 Adam Engelbrecht
# SPDX-License-Identifier: AGPL-3.0-or-later
#
# Under section 7 of the GNU AGPL version 3, you are granted the additional
# permission in OUTPUT-EXCEPTION.md: files this module writes into a user's
# project, and the text it copies into them, may be used under Apache-2.0.

"""MCP prompts and resources for the packaged skills and glossary.

Each document is one prompt (invoked by name) and one resource (`siliconsmith://skill/<name>`).
Both return the packaged file text, the same bytes `explain` and `install-skills` read.
"""

from __future__ import annotations

from mcp.server import MCPServer

from siliconsmith.knowledge import Doc, load, raw_text

SKILL_URI_PREFIX = "siliconsmith://skill/"


def skill_uri(name: str) -> str:
    return f"{SKILL_URI_PREFIX}{name}"


def _register_doc(server: MCPServer, doc: Doc) -> None:
    name = doc.name
    description = doc.description
    uri = skill_uri(name)

    @server.prompt(name=name, title=name, description=description)
    def skill_prompt() -> str:
        return raw_text(name)

    @server.resource(uri, name=name, description=description, mime_type="text/markdown")
    def skill_resource() -> str:
        return raw_text(name)


def register(server: MCPServer) -> None:
    """Attach one prompt and one resource per packaged skill, plus the glossary."""
    for doc in load().docs:
        _register_doc(server, doc)
