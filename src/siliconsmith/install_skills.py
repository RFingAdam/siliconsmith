# SPDX-FileCopyrightText: 2026 Adam Engelbrecht
# SPDX-License-Identifier: AGPL-3.0-or-later
#
# Under section 7 of the GNU AGPL version 3, you are granted the additional
# permission in OUTPUT-EXCEPTION.md: files this module writes into a user's
# project, and the text it copies into them, may be used under Apache-2.0.

"""Copy the packaged `SKILL.md` playbooks into an agent's skills folder.

`siliconsmith install-skills --client claude|codex|cursor [--user]` is the command. The files
come from package data (`siliconsmith.knowledge`); this module never keeps a second copy.
"""

from __future__ import annotations

import os
from collections.abc import Mapping
from pathlib import Path
from typing import Literal

from siliconsmith.knowledge import packaged_skill_texts

ClientName = Literal["claude", "codex", "cursor"]
CLIENTS: tuple[ClientName, ...] = ("claude", "codex", "cursor")

# Project-scoped folders, relative to the working directory.
PROJECT_SKILLS: dict[ClientName, Path] = {
    "claude": Path(".claude") / "skills",
    "cursor": Path(".cursor") / "skills",
    "codex": Path(".agents") / "skills",
}
# User-scoped folders, relative to the home directory (Codex also honours CODEX_HOME).
USER_SKILLS: dict[ClientName, Path] = {
    "claude": Path(".claude") / "skills",
    "cursor": Path(".cursor") / "skills",
    "codex": Path(".codex") / "skills",
}


def _folder(name: ClientName, user: bool, home: Path, cwd: Path) -> Path:
    rel = USER_SKILLS[name] if user else PROJECT_SKILLS[name]
    return (home if user else cwd) / rel


def client_skills_dir(
    client: str,
    *,
    user: bool,
    home: Path,
    cwd: Path,
    env: Mapping[str, str] | None = None,
) -> Path:
    """The destination folder for `--client` / `--user`. Unknown clients raise ValueError."""
    if client == "claude":
        return _folder("claude", user, home, cwd)
    if client == "cursor":
        return _folder("cursor", user, home, cwd)
    if client == "codex":
        if user:
            env = os.environ if env is None else env
            raw = env.get("CODEX_HOME")
            if raw:
                return Path(raw).expanduser() / "skills"
            return _folder("codex", True, home, cwd)
        return _folder("codex", False, home, cwd)
    raise ValueError(f"unknown client {client!r}; choose one of: {', '.join(CLIENTS)}")


def install_into(dest: Path) -> list[Path]:
    """Write every packaged `SKILL.md` under `dest/<name>/SKILL.md`. Returns the files written."""
    dest.mkdir(parents=True, exist_ok=True)
    written: list[Path] = []
    for name, text in packaged_skill_texts():
        path = dest / name / "SKILL.md"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
        written.append(path)
    return written


def install_for_client(
    client: str,
    *,
    user: bool,
    home: Path | None = None,
    cwd: Path | None = None,
    env: Mapping[str, str] | None = None,
) -> tuple[Path, list[Path]]:
    """Resolve the client's skills folder and copy the packaged skills into it."""
    dest = client_skills_dir(
        client,
        user=user,
        home=Path.home() if home is None else home,
        cwd=Path.cwd() if cwd is None else cwd,
        env=env,
    )
    return dest, install_into(dest)
