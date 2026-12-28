# SPDX-FileCopyrightText: 2026 Adam Engelbrecht
# SPDX-License-Identifier: AGPL-3.0-or-later

"""OpenROAD antenna check (`antenna.rpt`) as LibreLane `CheckAntennas` writes it."""

from __future__ import annotations

import re
from typing import Any

from siliconsmith.parsers.metrics import collect_metrics, int_count

_NET = re.compile(r"^\s*Net:\s*(\S+)")
_PIN = re.compile(r"^\s*Pin:\s*(\S+)")
_LAYER = re.compile(r"^\s*Layer:\s*(\S+)")
_REQUIRED = re.compile(r"^\s*Required ratio:\s+([\d.]+)")
_PARTIAL = re.compile(r"^\s*Partial area ratio:\s+([\d.]+)")


def parse_antenna_rpt(text: str) -> list[dict[str, Any]]:
    """Violating nets, worst first (partial/required ratio)."""
    items: list[dict[str, Any]] = []
    net = pin = layer = None
    required: float | None = None
    partial: float | None = None
    for raw in text.splitlines():
        match = _NET.match(raw)
        if match:
            net = match.group(1)
            continue
        match = _PIN.match(raw)
        if match:
            pin = match.group(1)
            continue
        match = _LAYER.match(raw)
        if match:
            layer = match.group(1)
            continue
        match = _REQUIRED.match(raw)
        if match:
            required = float(match.group(1))
            continue
        match = _PARTIAL.match(raw)
        if match:
            partial = float(match.group(1))
            continue
        if "VIOLATED" in raw and net:
            ratio = (partial / required) if required and partial is not None else 0.0
            items.append(
                {
                    "net": net,
                    "pin": pin,
                    "layer": layer,
                    "required_ratio": required,
                    "partial_ratio": partial,
                    "partial_to_required": round(ratio, 4),
                }
            )
    items.sort(key=lambda i: (-float(i["partial_to_required"] or 0), str(i["net"])))
    return items


def parse_antenna(files: dict[str, str], *, top_n: int = 5) -> dict[str, Any]:
    """Antenna leftover counts. Zero is a pass; a leftover count is named, never ignored."""
    metrics = collect_metrics(files)
    metric_count = int_count(metrics, "route__antenna_violation__count")
    if metric_count is None:
        metric_count = int_count(metrics, "magic__antenna_violation__count")
    items: list[dict[str, Any]] = []
    used: list[str] = []
    for path, text in sorted(files.items()):
        name = path.rsplit("/", 1)[-1].lower()
        if name == "antenna.rpt" or name.endswith("antenna.rpt"):
            items = parse_antenna_rpt(text)
            used.append(path)
    count = metric_count if metric_count is not None else len(items)
    if metric_count is None and not used:
        return {
            "ok": False,
            "summary_lines": ["No antenna report found (layout may have stopped before routing)."],
            "details": {"count": None, "items": []},
            "next_hints": [
                "Antenna counts come from layout. A leftover count must be named, not ignored."
            ],
            "artifacts": used,
        }
    worst = items[: max(0, top_n)]
    ok = count == 0
    lines = [
        f"Antenna: {count} violating net(s). "
        "This is manufacturing charge on a long metal, not a radio antenna."
    ]
    for item in worst:
        pin = item["pin"] or "?"
        layer = item["layer"] or "?"
        lines.append(f"{item['net']} pin {pin} layer {layer} P/R {item['partial_to_required']}")
    hints: list[str] = []
    if not ok:
        hints.append(
            "LibreLane usually inserts diodes. Re-run a full layout before changing the RTL. "
            "Never ignore a leftover count."
        )
        hints.append("explain('debug-drc') covers antenna together with DRC.")
    return {
        "ok": ok,
        "summary_lines": lines,
        "details": {"count": count, "items": worst},
        "next_hints": hints,
        "artifacts": used[:20],
    }
