# SPDX-FileCopyrightText: 2026 Adam Engelbrecht
# SPDX-License-Identifier: AGPL-3.0-or-later

"""Host-side parsers for LibreLane layout reports (PLAN.md M2-2).

Stdlib only: unit tests feed saved run fixtures, and the `read_report` tool reads the same
files through `paths.py`. LibreLane, Magic, KLayout and netgen are never imported.
"""

from __future__ import annotations

from siliconsmith.parsers.run import KINDS, ParsedReport, parse_run

__all__ = ["KINDS", "ParsedReport", "parse_run"]
