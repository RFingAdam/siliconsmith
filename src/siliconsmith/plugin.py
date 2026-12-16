# SPDX-FileCopyrightText: 2026 Adam Engelbrecht
# SPDX-License-Identifier: AGPL-3.0-or-later
#
# Under section 7 of the GNU AGPL version 3, you are granted the additional
# permission in OUTPUT-EXCEPTION.md: files this module writes into a user's
# project, and the text it copies into them, may be used under Apache-2.0.

"""Claude Code plugin manifest and a way to materialize a standalone plugin directory.

The committed plugin (`.claude-plugin/` at the repo root) points `skills` at
`src/siliconsmith/skills/`, which is the one packaged copy of the playbooks. `write_plugin`
copies those files into a destination so a wheel install can load the same plugin without a
git checkout. Tests compare both forms to the package data so a second copy cannot drift in git.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from siliconsmith._version import __version__
from siliconsmith.install_skills import install_into

PLUGIN_NAME = "siliconsmith"
PLUGIN_DISPLAY_NAME = "Siliconsmith"
PLUGIN_DESCRIPTION = (
    "MCP server and skills for designing small chips with open-source tools, aimed at Tiny Tapeout."
)
AUTHOR_NAME = "Adam Engelbrecht"
AUTHOR_URL = "https://github.com/RFingAdam"
REPO_URL = "https://github.com/RFingAdam/siliconsmith"
# Relative to the plugin root. Claude Code rejects a path that escapes that root, so the
# packaged skills have to live inside it. In this repository that is the package data itself.
REPO_SKILLS_PATH = "./src/siliconsmith/skills/"
STANDALONE_SKILLS_PATH = "./skills/"
KEYWORDS = ("chip-design", "tiny-tapeout", "mcp", "hdl", "sky130")


def dumps(data: dict[str, Any]) -> str:
    """Pretty JSON with a trailing newline, the form the committed plugin files use."""
    return json.dumps(data, indent=2) + "\n"


def mcp_servers() -> dict[str, dict[str, object]]:
    """The stdio MCP server entry the plugin enables. `siliconsmith-mcp` must be on PATH."""
    return {"siliconsmith": {"command": "siliconsmith-mcp", "args": []}}


def plugin_manifest(*, skills: str, version: str | None = __version__) -> dict[str, Any]:
    """`plugin.json` body for the current Claude Code manifest format.

    `skills` is a directory relative to the plugin root, starting with `./`.
    """
    manifest: dict[str, Any] = {
        "name": PLUGIN_NAME,
        "displayName": PLUGIN_DISPLAY_NAME,
    }
    if version is not None:
        manifest["version"] = version
    manifest.update(
        {
            "description": PLUGIN_DESCRIPTION,
            "author": {"name": AUTHOR_NAME, "url": AUTHOR_URL},
            "homepage": REPO_URL,
            "repository": REPO_URL,
            "license": "AGPL-3.0-or-later",
            "keywords": list(KEYWORDS),
            "skills": [skills],
            "mcpServers": mcp_servers(),
        }
    )
    return manifest


def repo_plugin_manifest() -> dict[str, Any]:
    """The committed `.claude-plugin/plugin.json`: skills are the package directory."""
    return plugin_manifest(skills=REPO_SKILLS_PATH)


def marketplace_manifest() -> dict[str, Any]:
    """The committed `.claude-plugin/marketplace.json`. Source `.` is this repository."""
    return {
        "name": PLUGIN_NAME,
        "owner": {"name": AUTHOR_NAME, "url": REPO_URL},
        "metadata": {
            "description": "Siliconsmith: MCP server and skills for open-source chip design."
        },
        "plugins": [
            {
                "name": PLUGIN_NAME,
                "source": ".",
                "description": PLUGIN_DESCRIPTION,
            }
        ],
    }


def write_plugin(dest: Path) -> Path:
    """Write a standalone plugin directory whose skills are copied from the package data.

    `dest` becomes the plugin root: `.claude-plugin/plugin.json`, `.mcp.json`, and `skills/`.
    """
    dest = dest.expanduser()
    dest.mkdir(parents=True, exist_ok=True)
    plugin_dir = dest / ".claude-plugin"
    plugin_dir.mkdir(exist_ok=True)
    manifest = plugin_manifest(skills=STANDALONE_SKILLS_PATH)
    (plugin_dir / "plugin.json").write_text(dumps(manifest), encoding="utf-8")
    (dest / ".mcp.json").write_text(dumps({"mcpServers": mcp_servers()}), encoding="utf-8")
    install_into(dest / "skills")
    return dest
