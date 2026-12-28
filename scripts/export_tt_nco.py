# SPDX-FileCopyrightText: 2026 Adam Engelbrecht
# SPDX-License-Identifier: AGPL-3.0-or-later

"""Export the NCO/PWM example to a Tiny Tapeout tree (used by example-nco.yml)."""

from __future__ import annotations

import argparse
import shutil
import sys
from pathlib import Path

from siliconsmith.scaffold import create_project
from siliconsmith.tt_export import EXPORT_REL, export_project
from siliconsmith.wrapper import generate_wrapper

REPO = Path(__file__).resolve().parent.parent
EXAMPLE = REPO / "examples" / "nco"
NCO_PORTS: dict[str, str] = {
    "ui_in": "input",
    "uo_out": "output",
    "uio_in": "input",
    "uio_out": "output",
    "uio_oe": "output",
    "ena": "input",
    "clk": "input",
    "rst_n": "input",
}


def export_nco_example(dest: Path, *, work: Path) -> Path:
    """Scaffold the NCO example, export it, and copy `export/tt/` to `dest`."""
    if not EXAMPLE.is_dir():
        raise FileNotFoundError(f"NCO example was not found at {EXAMPLE}")
    dest = dest.resolve()
    work = work.resolve()
    work.mkdir(parents=True, exist_ok=True)
    project, _ = create_project(
        work,
        "nco",
        "verilog",
        "Adam Engelbrecht",
        "A 12-bit DDS sine on uo_out and an 8-bit PWM on uio_out[0].",
    )
    (project.dir / "spec.yaml").write_text((EXAMPLE / "spec.yaml").read_text())
    (project.dir / "src" / "nco.v").write_text((EXAMPLE / "src" / "nco.v").read_text())
    (project.dir / "src" / "project.v").write_text(
        generate_wrapper("nco", NCO_PORTS, "Adam Engelbrecht")
    )
    (project.dir / "test" / "test.py").write_text((EXAMPLE / "test" / "test.py").read_text())
    export_project(project)
    if dest.exists():
        shutil.rmtree(dest)
    shutil.copytree(project.dir / EXPORT_REL, dest)
    return dest


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Export the Siliconsmith NCO/PWM example as a Tiny Tapeout repo."
    )
    parser.add_argument(
        "--dest",
        type=Path,
        required=True,
        help="directory to write the Tiny Tapeout tree into (replaced if it exists)",
    )
    parser.add_argument(
        "--work",
        type=Path,
        default=None,
        help="scratch directory for the Siliconsmith project (default: dest's parent / work)",
    )
    args = parser.parse_args(argv)
    dest: Path = args.dest
    work: Path = args.work if args.work is not None else dest.parent / "ss-export-work"
    export_nco_example(dest, work=work)
    print(f"exported NCO Tiny Tapeout repo to {dest}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
