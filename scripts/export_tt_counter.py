# SPDX-FileCopyrightText: 2026 Adam Engelbrecht
# SPDX-License-Identifier: AGPL-3.0-or-later

"""Export the Verilog counter fixture to a Tiny Tapeout tree (used by tt-compat.yml)."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from siliconsmith.tt_export import export_counter_fixture


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Export the Siliconsmith Verilog counter as a Tiny Tapeout repo."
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
    export_counter_fixture(dest, work=work)
    print(f"exported counter Tiny Tapeout repo to {dest}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
