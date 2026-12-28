# SPDX-FileCopyrightText: 2026 Adam Engelbrecht
# SPDX-License-Identifier: AGPL-3.0-or-later

"""Netgen LVS: `lvs.netgen.rpt` text and `lvs.netgen.json` stats LibreLane writes."""

from __future__ import annotations

import json
import re
from typing import Any

from siliconsmith.parsers.metrics import collect_metrics, int_count

_MATCH = re.compile(r"Circuits match uniquely", re.IGNORECASE)
_FAIL = re.compile(r"Netlists do not match", re.IGNORECASE)
_PROPERTY = re.compile(r"Property errors were found", re.IGNORECASE)
_RESULT = re.compile(r"Final result:\s*(.+)$", re.IGNORECASE)


def parse_lvs_text(text: str) -> dict[str, Any]:
    """Verdict and mismatches named in the Netgen text report."""
    result = None
    for raw in text.splitlines():
        match = _RESULT.search(raw)
        if match:
            result = match.group(1).strip()
    unique = bool(_MATCH.search(text))
    mismatch = bool(_FAIL.search(text))
    properties = bool(_PROPERTY.search(text))
    ok = unique and not mismatch and not properties
    return {
        "result": result,
        "circuits_match": unique,
        "netlists_mismatch": mismatch,
        "property_errors": properties,
        "ok": ok,
    }


def parse_lvs_json(text: str) -> dict[str, Any]:
    """LibreLane `get_metrics` input: a list of cells, last one is the top."""
    try:
        stats = json.loads(text)
    except (ValueError, RecursionError):
        return {}
    if not isinstance(stats, list) or not stats:
        return {}
    top = stats[-1]
    if not isinstance(top, dict):
        return {}
    pin_fails = 0
    property_fails = 0
    for cell in stats:
        if not isinstance(cell, dict):
            continue
        props = cell.get("properties")
        if isinstance(props, list):
            for item in props:
                if isinstance(item, list):
                    property_fails += len(item)
                elif item:
                    property_fails += 1
    net_fails = len(top.get("badnets") or [])
    device_fails = len(top.get("badelements") or [])
    nets = top.get("nets") or [0, 0]
    net_diff = abs(int(nets[0]) - int(nets[1])) if isinstance(nets, list) and len(nets) >= 2 else 0
    pins = top.get("pins")
    if isinstance(pins, list) and len(pins) >= 2 and isinstance(pins[0], list):
        left, right = pins[0], pins[1]
        for a, b in zip(left, right, strict=False):
            pa = re.sub(r"!$", "", str(a).lower())
            pb = re.sub(r"!$", "", str(b).lower())
            if pa != pb and "(no pin)" not in (pa, pb):
                pin_fails += 1
    errors = net_diff + property_fails + device_fails + net_fails + pin_fails
    return {
        "top": str(top.get("name") or ""),
        "error_count": errors,
        "unmatched_nets": net_fails,
        "unmatched_devices": device_fails,
        "unmatched_pins": pin_fails,
        "net_difference": net_diff,
        "property_fails": property_fails,
    }


def parse_lvs(files: dict[str, str], *, top_n: int = 5) -> dict[str, Any]:
    """LVS clean only when Netgen reports a unique match and the error count is 0."""
    _ = top_n
    metrics = collect_metrics(files)
    metric_errors = int_count(metrics, "design__lvs_error__count")
    text_info: dict[str, Any] = {}
    json_info: dict[str, Any] = {}
    used: list[str] = []
    for path, text in sorted(files.items()):
        name = path.rsplit("/", 1)[-1].lower()
        if name in ("lvs.netgen.rpt", "lvs.rpt") or name.endswith(".lvs.rpt"):
            text_info = parse_lvs_text(text)
            used.append(path)
        elif name in ("lvs.netgen.json", "lvs.json"):
            json_info = parse_lvs_json(text)
            used.append(path)
    if not text_info and not json_info and metric_errors is None:
        return {
            "ok": False,
            "summary_lines": ["No LVS report found (layout may have stopped before signoff)."],
            "details": {"error_count": None, "result": None},
            "next_hints": ["Run a full layout before reading LVS."],
            "artifacts": used,
        }
    errors = metric_errors
    if errors is None and json_info:
        errors = int(json_info.get("error_count") or 0)
    if errors is None:
        errors = 0 if text_info.get("ok") else 1
    ok = errors == 0 and (not text_info or bool(text_info.get("ok")))
    result = text_info.get("result")
    if ok and not result:
        result = "Circuits match uniquely."
    lines = [
        f"LVS: {'clean' if ok else 'failed'} ({errors} error(s){f'; {result}' if result else ''})."
    ]
    details = {
        "error_count": errors,
        "result": result,
        "unmatched_nets": json_info.get("unmatched_nets"),
        "unmatched_devices": json_info.get("unmatched_devices"),
        "unmatched_pins": json_info.get("unmatched_pins"),
        "top": json_info.get("top"),
    }
    hints: list[str] = []
    if not ok:
        hints.append(
            "An LVS fail is more often a tool or wrapper problem than a logic bug. "
            "Do not 'fix' it by editing GDS."
        )
        hints.append("explain('debug-drc') covers LVS together with DRC and antenna.")
    return {
        "ok": ok,
        "summary_lines": lines,
        "details": details,
        "next_hints": hints,
        "artifacts": used[:20],
    }
