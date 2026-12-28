# SPDX-FileCopyrightText: 2026 Adam Engelbrecht
# SPDX-License-Identifier: AGPL-3.0-or-later

"""OpenSTA `report_checks` output from LibreLane STA steps (`max.rpt` / `min.rpt`)."""

from __future__ import annotations

import re
from typing import Any

from siliconsmith.parsers.metrics import by_corner, collect_metrics, number

# "  -1.20 slack (VIOLATED)" or "0.39 slack (MET)"
_SLACK = re.compile(
    r"^\s*(-?\d+(?:\.\d+)?)\s+slack\s+\((MET|VIOLATED|Unconstrained)\)\s*$",
    re.IGNORECASE,
)
_START = re.compile(r"^Startpoint:\s+(\S+)")
_END = re.compile(r"^Endpoint:\s+(\S+)")
_PATH_TYPE = re.compile(r"^Path Type:\s+(\S+)", re.IGNORECASE)
_WNS_LINE = re.compile(r"^(\S+):\s+(-?\d+(?:\.\d+)?)\s*$")

SETUP_FILES = ("max.rpt", "wns.max.rpt")
HOLD_FILES = ("min.rpt", "wns.min.rpt")


def _corner_of(path: str) -> str:
    """STA corner from a LibreLane path `<step>/<corner>/max.rpt`."""
    parts = path.replace("\\", "/").split("/")
    if len(parts) >= 2:
        parent = parts[-2]
        if parent and not parent[0].isdigit() and parent not in ("reports", "out"):
            return parent
    return "unknown"


def _kind_from_filename(path: str) -> str:
    name = path.rsplit("/", 1)[-1].lower()
    if "min" in name:
        return "hold"
    return "setup"


def parse_sta_paths(text: str, *, corner: str, default_type: str) -> list[dict[str, Any]]:
    """One dict per path: startpoint, endpoint, slack, corner, path_type, violated."""
    paths: list[dict[str, Any]] = []
    start: str | None = None
    end: str | None = None
    path_type = default_type
    for raw in text.splitlines():
        line = raw.rstrip()
        match = _START.match(line)
        if match:
            start = match.group(1)
            end = None
            path_type = default_type
            continue
        match = _END.match(line)
        if match:
            end = match.group(1)
            continue
        match = _PATH_TYPE.match(line)
        if match:
            token = match.group(1).lower()
            path_type = "hold" if token in ("min", "hold") else "setup"
            continue
        match = _SLACK.match(line)
        if match and start and end:
            slack = float(match.group(1))
            status = match.group(2).upper()
            paths.append(
                {
                    "startpoint": start,
                    "endpoint": end,
                    "slack": slack,
                    "corner": corner,
                    "path_type": path_type,
                    "violated": status == "VIOLATED" or slack < 0,
                }
            )
            start = None
            end = None
    return paths


def parse_wns_table(text: str) -> dict[str, float]:
    """`wns.max.rpt` / `wns.min.rpt`: `{corner: slack}`."""
    out: dict[str, float] = {}
    for raw in text.splitlines():
        match = _WNS_LINE.match(raw.strip())
        if match:
            out[match.group(1)] = float(match.group(2))
    return out


def _prefer_post_pnr(paths: list[str]) -> list[str]:
    post = [p for p in paths if "stapostpnr" in p.lower()]
    return post or paths


def parse_timing(files: dict[str, str], *, top_n: int = 5) -> dict[str, Any]:
    """Worst STA paths across corners, plus WNS/TNS from metrics when present."""
    report_paths = [
        path for path in files if path.rsplit("/", 1)[-1].lower() in ("max.rpt", "min.rpt")
    ]
    report_paths = _prefer_post_pnr(report_paths)
    collected: list[dict[str, Any]] = []
    used: list[str] = []
    for path in sorted(report_paths):
        default = _kind_from_filename(path)
        corner = _corner_of(path)
        collected.extend(parse_sta_paths(files[path], corner=corner, default_type=default))
        used.append(path)
    collected.sort(key=lambda item: (item["slack"], item["corner"], item["startpoint"]))
    worst = collected[: max(0, top_n)]
    metrics = collect_metrics(files)
    setup_ws = by_corner(metrics, "timing__setup__ws")
    hold_ws = by_corner(metrics, "timing__hold__ws")
    setup_tns = by_corner(metrics, "timing__setup__tns")
    hold_tns = by_corner(metrics, "timing__hold__tns")
    violated = [p for p in collected if p["violated"]]
    n_fail = len(violated)
    ok = bool(collected) and not violated
    overall_setup = number(metrics, "timing__setup__ws")
    overall_hold = number(metrics, "timing__hold__ws")
    if overall_setup is not None and overall_setup < 0:
        ok = False
    if overall_hold is not None and overall_hold < 0:
        ok = False
    lines: list[str] = []
    if not collected and overall_setup is None and overall_hold is None:
        lines.append("No STA timing paths found (layout may have stopped before signoff).")
        ok = False
    else:
        lines.append(
            f"Timing: {n_fail} violating path(s) of {len(collected)} parsed; "
            f"showing the worst {len(worst)}."
        )
        if overall_setup is not None:
            lines.append(f"Setup WNS {overall_setup:.4f} ns (aggregate).")
        if overall_hold is not None:
            lines.append(f"Hold WNS {overall_hold:.4f} ns (aggregate).")
        for item in worst:
            flag = "VIOLATED" if item["violated"] else "MET"
            lines.append(
                f"{item['path_type']} {item['slack']:.4f} ns ({flag}) "
                f"{item['startpoint']} -> {item['endpoint']} [{item['corner']}]"
            )
    hints: list[str] = []
    if violated:
        hints.append("explain('debug-timing') says how to read slack, WNS and TNS.")
        if any(p["path_type"] == "setup" and p["violated"] for p in violated):
            hints.append(
                "Setup: pipeline a stage, or lower clock_hz with write_spec. "
                "Never edit CLOCK_PERIOD in src/config.json by hand."
            )
        if any(p["path_type"] == "hold" and p["violated"] for p in violated):
            hints.append("Hold is not fixed by lowering the clock. Re-run a full layout first.")
    return {
        "ok": ok,
        "summary_lines": lines,
        "details": {
            "paths": worst,
            "path_count": len(collected),
            "violating": n_fail if collected else 0,
            "wns_setup": setup_ws,
            "wns_hold": hold_ws,
            "tns_setup": setup_tns,
            "tns_hold": hold_tns,
        },
        "next_hints": hints,
        "artifacts": used[:20],
    }
