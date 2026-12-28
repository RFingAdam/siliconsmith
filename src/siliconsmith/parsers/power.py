# SPDX-FileCopyrightText: 2026 Adam Engelbrecht
# SPDX-License-Identifier: AGPL-3.0-or-later

"""OpenSTA `report_power` and LibreLane `power__*` metrics."""

from __future__ import annotations

import re
from typing import Any

from siliconsmith.parsers.metrics import by_corner, collect_metrics, number

# "Total                  5.801e-05  3.445e-05  3.579e-09  9.247e-05 (100.0%)"
_TOTAL = re.compile(
    r"^Total\s+([+-]?\d+(?:\.\d+)?(?:[eE][+-]?\d+)?)\s+"
    r"([+-]?\d+(?:\.\d+)?(?:[eE][+-]?\d+)?)\s+"
    r"([+-]?\d+(?:\.\d+)?(?:[eE][+-]?\d+)?)\s+"
    r"([+-]?\d+(?:\.\d+)?(?:[eE][+-]?\d+)?)",
    re.IGNORECASE,
)
_GROUP = re.compile(
    r"^(Sequential|Combinational|Clock|Macro|Pad)\s+"
    r"([+-]?\d+(?:\.\d+)?(?:[eE][+-]?\d+)?)\s+"
    r"([+-]?\d+(?:\.\d+)?(?:[eE][+-]?\d+)?)\s+"
    r"([+-]?\d+(?:\.\d+)?(?:[eE][+-]?\d+)?)\s+"
    r"([+-]?\d+(?:\.\d+)?(?:[eE][+-]?\d+)?)",
    re.IGNORECASE,
)


def parse_power_rpt(text: str) -> dict[str, Any]:
    """Watts from an OpenSTA power report (internal, switching, leakage, total)."""
    groups: dict[str, dict[str, float]] = {}
    total: dict[str, float] | None = None
    for raw in text.splitlines():
        line = raw.strip()
        match = _TOTAL.match(line)
        if match:
            total = {
                "internal": float(match.group(1)),
                "switching": float(match.group(2)),
                "leakage": float(match.group(3)),
                "total": float(match.group(4)),
            }
            continue
        match = _GROUP.match(line)
        if match:
            groups[match.group(1).lower()] = {
                "internal": float(match.group(2)),
                "switching": float(match.group(3)),
                "leakage": float(match.group(4)),
                "total": float(match.group(5)),
            }
    return {"total": total, "groups": groups}


def parse_power(files: dict[str, str], *, top_n: int = 5) -> dict[str, Any]:
    """Power in watts. Layout power is informational; it does not fail the chip."""
    _ = top_n
    metrics = collect_metrics(files)
    reports: list[dict[str, Any]] = []
    used: list[str] = []
    for path, text in sorted(files.items()):
        name = path.rsplit("/", 1)[-1].lower()
        if name == "power.rpt" or name.endswith("/power.rpt"):
            parsed = parse_power_rpt(text)
            parsed["path"] = path
            reports.append(parsed)
            used.append(path)
    total = number(metrics, "power__total")
    internal = number(metrics, "power__internal__total")
    switching = number(metrics, "power__switching__total")
    leakage = number(metrics, "power__leakage__total")
    if total is None:
        for report in reports:
            t = report.get("total")
            if isinstance(t, dict) and t.get("total") is not None:
                total = float(t["total"])
                internal = t.get("internal") if internal is None else internal
                switching = t.get("switching") if switching is None else switching
                leakage = t.get("leakage") if leakage is None else leakage
                break
    if total is None and not reports:
        return {
            "ok": False,
            "summary_lines": ["No power report found (layout may have stopped before STA)."],
            "details": {"total_w": None, "by_corner": {}},
            "next_hints": ["Power comes from post-layout STA. Run a full layout first."],
            "artifacts": used,
        }
    by = by_corner(metrics, "power__total")
    lines = []
    if total is not None:
        lines.append(f"Total power {total:.4e} W.")
        bits = []
        if internal is not None:
            bits.append(f"internal {internal:.4e}")
        if switching is not None:
            bits.append(f"switching {switching:.4e}")
        if leakage is not None:
            bits.append(f"leakage {leakage:.4e}")
        if bits:
            lines.append(", ".join(bits) + " W.")
    else:
        lines.append("Power report present; totals were not parsed.")
    for corner, watts in sorted(by.items()):
        if corner:
            lines.append(f"{corner}: {watts:.4e} W.")
    return {
        "ok": True,
        "summary_lines": lines,
        "details": {
            "total_w": total,
            "internal_w": internal,
            "switching_w": switching,
            "leakage_w": leakage,
            "by_corner": by,
            "reports": reports[:5],
        },
        "next_hints": [],
        "artifacts": used[:20],
    }
