# SPDX-FileCopyrightText: 2026 Adam Engelbrecht
# SPDX-License-Identifier: AGPL-3.0-or-later

"""Claude Code plugin packaging: committed manifest, generated plugin, no drifting skill copies."""

from __future__ import annotations

import json
import re
import subprocess
from pathlib import Path

from conftest import REPO_ROOT

from siliconsmith._version import __version__
from siliconsmith.knowledge import packaged_skill_texts, raw_text
from siliconsmith.plugin import (
    PLUGIN_NAME,
    REPO_SKILLS_PATH,
    STANDALONE_SKILLS_PATH,
    dumps,
    marketplace_manifest,
    mcp_servers,
    plugin_manifest,
    repo_plugin_manifest,
    write_plugin,
)

PLUGIN_JSON = REPO_ROOT / ".claude-plugin" / "plugin.json"
MARKETPLACE_JSON = REPO_ROOT / ".claude-plugin" / "marketplace.json"
# Claude Code reserved prefixes: a name that starts with these fails validation.
RESERVED_PREFIXES = ("claude-", "anthropic-", "anthropics-", "cc-plugin-")
RESERVED_NAMES = frozenset({"claude", "anthropic", "anthropics", "claude-code", "claude-mods"})
NAME_RE = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")


def _tracked() -> list[str]:
    out = subprocess.run(
        ["git", "ls-files", "-co", "--exclude-standard"],
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
        check=True,
    ).stdout
    return [line for line in out.splitlines() if line]


def test_committed_plugin_json_matches_code() -> None:
    assert PLUGIN_JSON.read_text(encoding="utf-8") == dumps(repo_plugin_manifest())


def test_committed_marketplace_json_matches_code() -> None:
    assert MARKETPLACE_JSON.read_text(encoding="utf-8") == dumps(marketplace_manifest())


def test_plugin_manifest_is_current_claude_code_format() -> None:
    data = json.loads(PLUGIN_JSON.read_text(encoding="utf-8"))
    assert data["name"] == PLUGIN_NAME
    assert NAME_RE.fullmatch(data["name"])
    assert not data["name"].startswith(RESERVED_PREFIXES)
    assert data["name"] not in RESERVED_NAMES
    assert data["version"] == __version__
    assert data["description"].strip()
    assert data["author"]["name"]
    assert data["license"] == "AGPL-3.0-or-later"
    skills = data["skills"]
    assert skills == [REPO_SKILLS_PATH]
    assert all(isinstance(p, str) and p.startswith("./") and ".." not in p for p in skills)
    servers = data["mcpServers"]
    assert servers == mcp_servers()
    assert servers["siliconsmith"]["command"] == "siliconsmith-mcp"
    assert servers["siliconsmith"]["args"] == []


def test_marketplace_source_is_this_repository() -> None:
    data = json.loads(MARKETPLACE_JSON.read_text(encoding="utf-8"))
    assert data["name"] == PLUGIN_NAME
    assert data["owner"]["name"]
    assert data["plugins"] == [
        {
            "name": PLUGIN_NAME,
            "source": ".",
            "description": data["plugins"][0]["description"],
        }
    ]


def test_repo_plugin_skills_path_is_the_package_directory() -> None:
    rel = json.loads(PLUGIN_JSON.read_text(encoding="utf-8"))["skills"][0]
    folder = (REPO_ROOT / rel).resolve()
    assert folder == (REPO_ROOT / "src/siliconsmith/skills").resolve()
    names = {p.parent.name for p in folder.glob("*/SKILL.md")}
    assert names == {name for name, _ in packaged_skill_texts()}


def test_no_committed_skill_copies() -> None:
    """The only SKILL.md files in git are the package data. A plugin copy would drift."""
    skill_mds = [rel for rel in _tracked() if rel.endswith("SKILL.md")]
    expected = sorted(
        f"src/siliconsmith/skills/{name}/SKILL.md" for name, _ in packaged_skill_texts()
    )
    assert skill_mds == expected


def test_generated_plugin_skills_match_package(tmp_path: Path) -> None:
    dest = write_plugin(tmp_path / "plugin")
    manifest = json.loads((dest / ".claude-plugin" / "plugin.json").read_text(encoding="utf-8"))
    assert manifest == plugin_manifest(skills=STANDALONE_SKILLS_PATH)
    mcp = json.loads((dest / ".mcp.json").read_text(encoding="utf-8"))
    assert mcp == {"mcpServers": mcp_servers()}
    for name, text in packaged_skill_texts():
        path = dest / "skills" / name / "SKILL.md"
        assert path.read_text(encoding="utf-8") == text
        assert text == raw_text(name)
    extra = list((dest / "skills").glob("*/SKILL.md"))
    assert len(extra) == len(packaged_skill_texts())
    assert not (dest / "skills" / "glossary" / "SKILL.md").exists()
