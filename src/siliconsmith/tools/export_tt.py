# SPDX-FileCopyrightText: 2026 Adam Engelbrecht
# SPDX-License-Identifier: AGPL-3.0-or-later
#
# Under section 7 of the GNU AGPL version 3, you are granted the additional
# permission in OUTPUT-EXCEPTION.md: files this module writes into a user's
# project, and the text it copies into them, may be used under Apache-2.0.

"""`export_tt`: write a Tiny Tapeout submission repo to the fixed folder `export/tt/`."""

from __future__ import annotations

from mcp.server import MCPServer
from mcp.types import ToolAnnotations

from siliconsmith.context import ServerContext
from siliconsmith.result import Artifact, ToolResult
from siliconsmith.tools._common import get_project
from siliconsmith.tt_export import EXPORT_REL, export_project

DESCRIPTION = """\
Write a Tiny Tapeout submission folder at export/tt/ inside the project. There is no repo_dir \
argument: the path is fixed so an agent cannot write it somewhere else. info.yaml (pinout, \
clock_hz, tiles, title, description, language, top_module, source_files) and the pin table and \
test steps in docs/info.md are generated from spec.yaml. src/, test/ and hdl/ (if present) are \
copied. A bringup/ folder of microcotb tests is written for the Tiny Tapeout demo board \
(unverified until run on hardware). .github/workflows/gds.yaml uses TinyTapeout/tt-gds-action \
and tt-support-tools at the commits pinned in tt.lock.

For Amaranth and MyHDL, Tiny Tapeout builds only Verilog: call emit_verilog first so src/<name>.v \
exists, then export. The Python source is copied under hdl/ (that is what you edit); the Verilog \
in src/ is what Tiny Tapeout builds.

This tool never orders, submits or pays for a shuttle. The owner pushes export/tt/ to GitHub \
and submits on the Tiny Tapeout site by hand.
"""


def register(server: MCPServer, ctx: ServerContext) -> None:
    @server.tool(
        name="export_tt",
        description=DESCRIPTION,
        annotations=ToolAnnotations(read_only_hint=False, destructive_hint=False),
    )
    def export_tt(project: str) -> ToolResult:
        found = get_project(ctx, project)
        result = export_project(found)
        n = len(result.files)
        lines = [
            f"Exported '{project}' to {EXPORT_REL}/ ({n} files).",
            "info.yaml and docs/info.md were generated from spec.yaml.",
            "A bringup/ folder of microcotb tests is included (unverified until run on hardware).",
            "Siliconsmith never orders or submits a Tiny Tapeout shuttle; push this folder "
            "yourself if you want to.",
        ]
        if result.bringup_errors:
            lines.append("Bring-up skipped some tests: " + "; ".join(result.bringup_errors[:3]))
        return ToolResult.from_lines(
            True,
            lines,
            details={
                "project": project,
                "root": result.root,
                "files": result.files,
                "bringup_warnings": list(result.bringup_warnings),
                "bringup_errors": list(result.bringup_errors),
            },
            artifacts=[Artifact(path=rel, kind="export") for rel in result.files[:50]],
            next_hints=[
                f"The Tiny Tapeout repo is {EXPORT_REL}/. Push it to GitHub by hand; do not "
                "order or submit from here.",
                "Copy bringup/ onto the Tiny Tapeout demo board when the chip comes back; "
                "those tests are unverified until run on hardware.",
                "Our CI gate (tt-compat.yml) runs Tiny Tapeout's gds, precheck and gl_test "
                "actions on the exported counter.",
            ],
        )
