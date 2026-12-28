# SPDX-FileCopyrightText: 2026 Adam Engelbrecht
# SPDX-License-Identifier: AGPL-3.0-or-later

"""Command line entry point: `siliconsmith`.

`server` starts the MCP server. `status <dir>` prints the validation table and rewrites
`docs/verification.md`. `approve <dir>` is the owner's approval of the spec; it needs a terminal.
`export-tt <dir>` writes a Tiny Tapeout repo to `export/tt/` inside the project.
`install-skills` copies the packaged playbooks into a Claude Code, Codex or Cursor skills folder.
"""

from __future__ import annotations

import argparse
import sys
from collections.abc import Sequence
from pathlib import Path
from typing import TYPE_CHECKING

from siliconsmith._version import __version__
from siliconsmith.install_skills import CLIENTS, install_for_client

if TYPE_CHECKING:
    from siliconsmith.project import Project


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="siliconsmith",
        description="Siliconsmith: open-source chip design toolchain for AI coding agents.",
    )
    parser.add_argument("--version", action="version", version=__version__)
    sub = parser.add_subparsers(dest="command")
    # `server` is dispatched in main() before parsing, so its own options stay in server.py.
    sub.add_parser(
        "server",
        help="run the MCP server over stdio or streamable HTTP (see `siliconsmith server --help`)",
    )
    install = sub.add_parser(
        "install-skills",
        help="copy the packaged skills into a Claude Code, Codex or Cursor skills folder",
        description=(
            "Copy Siliconsmith's SKILL.md playbooks from the package into an agent's skills "
            "folder. Without --user the files go in this directory (.claude/skills, "
            ".cursor/skills or .agents/skills). With --user they go in the home-directory "
            "folder (~/.claude/skills, ~/.cursor/skills or ~/.codex/skills)."
        ),
    )
    install.add_argument(
        "--client",
        required=True,
        choices=CLIENTS,
        help="which agent's skills folder to write",
    )
    install.add_argument(
        "--user",
        action="store_true",
        help="install into the home-directory skills folder (all projects), not this directory",
    )
    for name, text in (
        ("status", "show which validation steps pass and write docs/verification.md"),
        ("approve", "the owner approves spec.yaml (needs a terminal; agents must not run this)"),
        (
            "export-tt",
            "write a Tiny Tapeout repo to export/tt/ (never orders or submits a shuttle)",
        ),
    ):
        command = sub.add_parser(name, help=text, description=text)
        command.add_argument("dir", help="the project folder (it contains siliconsmith.toml)")
        if name == "status":
            command.add_argument(
                "--image",
                help="toolchain image name:tag the server uses (default: SILICONSMITH_IMAGE or "
                "the image for this checkout); a different image makes the table stale",
            )
    return parser


def _load(directory: str) -> Project | None:
    """The project in `directory`, or None after printing why it is not one."""
    from mcp.server.mcpserver.exceptions import ToolError

    from siliconsmith.project import load_project

    path = Path(directory).expanduser().resolve()
    try:
        return load_project(path.parent, path.name)
    except ToolError as exc:
        print(f"siliconsmith: {directory} is not a Siliconsmith project: {exc}", file=sys.stderr)
        return None


def _status(directory: str, image: str | None) -> int:
    from mcp.server.mcpserver.exceptions import ToolError

    from siliconsmith.ledger import load_ledger
    from siliconsmith.runners.docker import image_name
    from siliconsmith.status import refresh_status

    project = _load(directory)
    if project is None:
        return 2
    try:
        image = image or image_name()
        report = refresh_status(project, image)
        runs = load_ledger(project.dir).ledger.runs
    except ToolError as exc:
        print(f"siliconsmith: {exc}", file=sys.stderr)
        return 1
    print("\n".join(report.summary_lines()))
    if runs and runs[-1].image != image:
        print(
            f"Note: the last run used image {runs[-1].image} but this table used {image}, so "
            "steps may show stale only because of the image. If the server runs with a different "
            "SILICONSMITH_IMAGE, pass it with --image."
        )
    return 0


def _export_tt(directory: str) -> int:
    from mcp.server.mcpserver.exceptions import ToolError

    from siliconsmith.tt_export import EXPORT_REL, export_project

    project = _load(directory)
    if project is None:
        return 2
    try:
        result = export_project(project)
    except ToolError as exc:
        print(f"siliconsmith: {exc}", file=sys.stderr)
        return 1
    print(f"exported {project.name} to {project.dir / EXPORT_REL} ({len(result.files)} files)")
    print("A bringup/ folder of microcotb tests is included (unverified until run on hardware).")
    print("Siliconsmith never orders or submits a Tiny Tapeout shuttle.")
    return 0


def _approve(directory: str) -> int:
    from siliconsmith.approval import REFUSAL, approve_project, have_terminal

    # The terminal check comes first, so a pipe or an agent's subprocess learns nothing else.
    if not have_terminal(sys.stdin, sys.stdout):
        print(REFUSAL)
        return 1
    project = _load(directory)
    if project is None:
        return 2
    return approve_project(project, stdin=sys.stdin, stdout=sys.stdout)


def _install_skills(client: str, user: bool) -> int:
    dest, written = install_for_client(client, user=user)
    if not written:
        print("siliconsmith: no skills found in the package", file=sys.stderr)
        return 1
    where = "user" if user else "project"
    print(f"Installed {len(written)} {where} skills for {client} into {dest}")
    for path in written:
        print(f"  {path.parent.name}")
    return 0


def main(argv: Sequence[str] | None = None) -> int:
    args_list = list(sys.argv[1:] if argv is None else argv)
    if args_list[:1] == ["server"]:
        # Imported here so `siliconsmith --version` does not load the MCP SDK.
        from siliconsmith.server import main as server_main

        return server_main(args_list[1:], prog="siliconsmith server")
    parser = build_parser()
    args = parser.parse_args(args_list)
    if args.command == "status":
        return _status(args.dir, args.image)
    if args.command == "approve":
        return _approve(args.dir)
    if args.command == "export-tt":
        return _export_tt(args.dir)
    if args.command == "install-skills":
        return _install_skills(args.client, args.user)
    parser.print_help()
    return 0


if __name__ == "__main__":
    sys.exit(main())
