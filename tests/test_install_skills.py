# SPDX-FileCopyrightText: 2026 Adam Engelbrecht
# SPDX-License-Identifier: AGPL-3.0-or-later

"""`siliconsmith install-skills` copies package data into each agent's skills folder."""

from __future__ import annotations

from pathlib import Path

import pytest

from siliconsmith.cli import main
from siliconsmith.install_skills import (
    CLIENTS,
    PROJECT_SKILLS,
    USER_SKILLS,
    ClientName,
    client_skills_dir,
    install_for_client,
    install_into,
)
from siliconsmith.knowledge import packaged_skill_texts, raw_text


def _assert_skills(dest: Path) -> None:
    texts = packaged_skill_texts()
    assert texts
    for name, text in texts:
        path = dest / name / "SKILL.md"
        assert path.is_file(), name
        assert path.read_text(encoding="utf-8") == text
        assert text == raw_text(name)
    assert not (dest / "glossary.md").exists()
    assert not (dest / "glossary" / "SKILL.md").exists()


def test_unknown_client_raises() -> None:
    with pytest.raises(ValueError, match="unknown client"):
        client_skills_dir("windsurf", user=False, home=Path("/h"), cwd=Path("/c"))


@pytest.mark.parametrize("client", CLIENTS)
def test_project_and_user_destinations(client: ClientName, tmp_path: Path) -> None:
    home = tmp_path / "home"
    cwd = tmp_path / "proj"
    home.mkdir()
    cwd.mkdir()
    project = client_skills_dir(client, user=False, home=home, cwd=cwd)
    user = client_skills_dir(client, user=True, home=home, cwd=cwd)
    assert project == cwd / PROJECT_SKILLS[client]
    assert user == home / USER_SKILLS[client]
    assert project != user


def test_codex_user_honours_codex_home(tmp_path: Path) -> None:
    home = tmp_path / "home"
    cwd = tmp_path / "proj"
    custom = tmp_path / "codex-home"
    dest = client_skills_dir(
        "codex", user=True, home=home, cwd=cwd, env={"CODEX_HOME": str(custom)}
    )
    assert dest == custom / "skills"


@pytest.mark.parametrize("client", CLIENTS)
def test_install_for_client_writes_package_bytes(client: ClientName, tmp_path: Path) -> None:
    home = tmp_path / "home"
    cwd = tmp_path / "proj"
    dest, written = install_for_client(client, user=False, home=home, cwd=cwd)
    assert dest == cwd / PROJECT_SKILLS[client]
    assert {p.parent.name for p in written} == {name for name, _ in packaged_skill_texts()}
    _assert_skills(dest)
    user_dest, _ = install_for_client(client, user=True, home=home, cwd=cwd)
    _assert_skills(user_dest)


def test_install_overwrites_existing_skill(tmp_path: Path) -> None:
    dest = tmp_path / "skills"
    first = packaged_skill_texts()[0]
    stale = dest / first[0] / "SKILL.md"
    stale.parent.mkdir(parents=True)
    stale.write_text("stale\n", encoding="utf-8")
    extra = dest / "my-own-skill" / "SKILL.md"
    extra.parent.mkdir()
    extra.write_text("keep me\n", encoding="utf-8")
    install_into(dest)
    assert stale.read_text(encoding="utf-8") == first[1]
    assert extra.read_text(encoding="utf-8") == "keep me\n"


def test_cli_installs_into_cwd(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    chips = tmp_path / "chips"
    chips.mkdir()
    monkeypatch.chdir(chips)
    assert main(["install-skills", "--client", "claude"]) == 0
    out = capsys.readouterr().out
    dest = chips / ".claude" / "skills"
    assert str(dest) in out
    assert "chip-design-loop" in out
    _assert_skills(dest)


def test_cli_user_flag_uses_home(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    home = tmp_path / "home"
    home.mkdir()
    monkeypatch.setattr("siliconsmith.install_skills.Path.home", lambda: home)
    assert main(["install-skills", "--client", "cursor", "--user"]) == 0
    dest = home / ".cursor" / "skills"
    assert str(dest) in capsys.readouterr().out
    _assert_skills(dest)


def test_cli_requires_client() -> None:
    with pytest.raises(SystemExit) as info:
        main(["install-skills"])
    assert info.value.code == 2


def test_cli_rejects_unknown_client() -> None:
    with pytest.raises(SystemExit) as info:
        main(["install-skills", "--client", "windsurf"])
    assert info.value.code == 2
