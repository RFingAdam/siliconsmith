# SPDX-FileCopyrightText: 2026 Adam Engelbrecht
# SPDX-License-Identifier: AGPL-3.0-or-later

"""Export the UART example to a Tiny Tapeout tree (used by example-uart.yml)."""

from __future__ import annotations

import argparse
import shutil
import sys
from pathlib import Path

from siliconsmith.scaffold import create_project
from siliconsmith.tt_export import EXPORT_REL, export_project
from siliconsmith.wrapper import generate_wrapper

REPO = Path(__file__).resolve().parent.parent
EXAMPLE = REPO / "examples" / "uart"
UART_PORTS: dict[str, str] = {
    "ui_in": "input",
    "uo_out": "output",
    "uio_in": "input",
    "uio_out": "output",
    "uio_oe": "output",
    "ena": "input",
    "clk": "input",
    "rst_n": "input",
}


def export_uart_example(dest: Path, *, work: Path) -> Path:
    """Scaffold the UART example, export it, and copy `export/tt/` to `dest`."""
    if not EXAMPLE.is_dir():
        raise FileNotFoundError(f"UART example was not found at {EXAMPLE}")
    dest = dest.resolve()
    work = work.resolve()
    work.mkdir(parents=True, exist_ok=True)
    project, _ = create_project(
        work,
        "uart",
        "verilog",
        "Adam Engelbrecht",
        "A 115200 baud 8N1 UART that talks to a PC through the Tiny Tapeout demo board.",
    )
    (project.dir / "spec.yaml").write_text((EXAMPLE / "spec.yaml").read_text())
    (project.dir / "src" / "uart.v").write_text((EXAMPLE / "src" / "uart.v").read_text())
    (project.dir / "src" / "project.v").write_text(
        generate_wrapper("uart", UART_PORTS, "Adam Engelbrecht")
    )
    (project.dir / "test" / "test.py").write_text((EXAMPLE / "test" / "test.py").read_text())
    export_project(project)
    if dest.exists():
        shutil.rmtree(dest)
    shutil.copytree(project.dir / EXPORT_REL, dest)
    return dest


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Export the Siliconsmith UART example as a Tiny Tapeout repo."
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
    export_uart_example(dest, work=work)
    print(f"exported UART Tiny Tapeout repo to {dest}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
