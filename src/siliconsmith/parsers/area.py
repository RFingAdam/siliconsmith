# SPDX-FileCopyrightText: 2026 Adam Engelbrecht
# SPDX-License-Identifier: AGPL-3.0-or-later

"""Layout utilization and placement overflow (GPL-0302) from LibreLane metrics and logs."""

from __future__ import annotations

from typing import Any

from siliconsmith.parsers.log import placement_failure
from siliconsmith.parsers.metrics import collect_metrics, number

WARN_ABOVE = 0.9
TOO_BIG_ABOVE = 1.0


def _utilization(metrics: dict[str, Any]) -> float | None:
    value = number(metrics, "design__instance__utilization")
    if value is None:
        return None
    # LibreLane reports a fraction (0.6 = 60%). A percentage (60) is accepted too.
    if value > 1.5:
        return value / 100.0
    return value


def parse_area(files: dict[str, str], *, top_n: int = 5) -> dict[str, Any]:
    """Real fill after placement. Above 1.0, or GPL-0302, is a utilization failure."""
    _ = top_n
    metrics = collect_metrics(files)
    util = _utilization(metrics)
    cell_area = number(metrics, "design__instance__area")
    if cell_area is None:
        cell_area = number(metrics, "design__instance__area__stdcell")
    core_area = number(metrics, "design__core__area")
    die_area = number(metrics, "design__die__area")
    fail = placement_failure(files)
    gpl = fail["gpl_0302"]
    if util is None and not gpl and not fail["failed_step"]:
        return {
            "ok": False,
            "summary_lines": [
                "No area or utilization report found (layout may have stopped early)."
            ],
            "details": {
                "utilization": None,
                "gpl_0302": False,
                "failed_step": None,
            },
            "next_hints": ["synthesize already estimates fill; layout reports the real number."],
            "artifacts": fail["artifacts"],
        }
    too_big = gpl or (util is not None and util > TOO_BIG_ABOVE)
    warn = util is not None and WARN_ABOVE < util <= TOO_BIG_ABOVE
    ok = not too_big and not warn and util is not None
    pct = f"{util * 100:.1f}%" if util is not None else "unknown"
    lines = [f"Layout utilization {pct} of the core."]
    if cell_area is not None and core_area is not None:
        lines.append(f"Cell area {cell_area:.1f} um2 in a {core_area:.1f} um2 core.")
    elif cell_area is not None:
        lines.append(f"Cell area {cell_area:.1f} um2.")
    if die_area is not None:
        lines.append(f"Die area {die_area:.1f} um2.")
    if gpl:
        lines.append("Placement failed: GPL-0302 (utilization too high / the core is too full).")
    elif too_big:
        lines.append("The design does not fit the tile (utilization above 100%).")
    elif warn:
        lines.append("That is tight (above 90%), so routing and DRC may struggle.")
    hints: list[str] = []
    if too_big or gpl:
        hints.append(
            "Reduce the logic (fewer bits, no wide multipliers, share work over several clocks)."
        )
        hints.append(
            "Ask the owner about raising tiles (1x2, 2x2, ...). Never change tiles yourself. "
            "Headless: write open_questions and keep the current tile."
        )
        hints.append(
            "Raising PL_TARGET_DENSITY_PCT a little (LibreLane 3 name, a percent; Tiny Tapeout "
            "starts at 60, usual ceiling about 80) can help GPL-0302 if the design almost fits."
        )
        hints.append("explain('debug-drc') covers placement overflow and density.")
    return {
        "ok": ok and not gpl,
        "summary_lines": lines,
        "details": {
            "utilization": util,
            "cell_area_um2": cell_area,
            "core_area_um2": core_area,
            "die_area_um2": die_area,
            "gpl_0302": gpl,
            "failed_step": fail["failed_step"],
            "verdict": "too_big" if too_big or gpl else ("warn" if warn else "ok"),
        },
        "next_hints": hints,
        "artifacts": fail["artifacts"][:20],
    }
