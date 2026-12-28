# SPDX-FileCopyrightText: 2026 Adam Engelbrecht
# SPDX-License-Identifier: AGPL-3.0-or-later

"""Magic and KLayout DRC reports, plus OpenROAD `violation type:` blocks."""

from __future__ import annotations

import re
import xml.etree.ElementTree as ET
from typing import Any

from siliconsmith.parsers.metrics import collect_metrics, int_count

_SPLIT = "-" * 40
_RULE = re.compile(r"^(.+?)(?:\s*\((.+)\))?$")
_LAYER_RULE = re.compile(r"([\w\-]+)\.([\w\-]+)")
_OR_TYPE = re.compile(r"^violation type:\s*(.+)$", re.IGNORECASE)
_OR_BBOX = re.compile(
    r"bbox = \(([^,]+),\s*([^)]+)\) - \(([^,]+),\s*([^)]+)\) on Layer (\S+)",
    re.IGNORECASE,
)


def parse_magic_drc(text: str, *, source: str = "magic") -> list[dict[str, Any]]:
    """LibreLane Magic `drc.magic.rpt` (same shape as LibreLane `DRC.from_magic`)."""
    items: list[dict[str, Any]] = []
    module = "UNKNOWN"
    description = ""
    rule = "UNKNOWN"
    layer = "UNKNOWN"
    bboxes: list[list[float]] = []
    state = "header"

    def flush() -> None:
        if description or bboxes:
            items.append(
                {
                    "source": source,
                    "rule": rule,
                    "layer": layer,
                    "description": description,
                    "count": max(len(bboxes), 1 if description else 0),
                    "locations": bboxes[:20],
                }
            )

    for raw in text.splitlines():
        line = raw.strip()
        if not line or "[INFO]" in line:
            continue
        if _SPLIT in line:
            # LibreLane DRC.from_magic: header/data + split -> drc; drc + split -> data.
            if state == "data":
                flush()
                bboxes = []
                state = "drc"
            elif state == "header":
                state = "drc"
            else:
                state = "data"
            continue
        if state == "header":
            module = line
            continue
        if state == "drc":
            match = _RULE.match(line)
            description = match.group(0) if match else line
            layer, rule = "UNKNOWN", "UNKNOWN"
            extra = match.group(2) if match else None
            if extra:
                found = _LAYER_RULE.search(extra)
                if found:
                    layer, rule = found.group(1), found.group(2)
            continue
        if state == "data":
            parts = line.replace("um", "").split()
            try:
                coords = [float(p) for p in parts]
            except ValueError:
                continue
            if len(coords) == 4:
                bboxes.append(coords)
    if state == "data":
        flush()
    _ = module
    return items


def parse_openroad_drc(text: str, *, source: str = "openroad") -> list[dict[str, Any]]:
    """OpenROAD detailed-route DRC (`violation type:` / `bbox =` blocks)."""
    grouped: dict[str, dict[str, Any]] = {}
    current = ""
    for raw in text.splitlines():
        line = raw.strip()
        match = _OR_TYPE.match(line)
        if match:
            current = match.group(1).strip()
            grouped.setdefault(
                current,
                {
                    "source": source,
                    "rule": current,
                    "layer": "UNKNOWN",
                    "description": current,
                    "count": 0,
                    "locations": [],
                },
            )
            continue
        match = _OR_BBOX.search(line)
        if match and current:
            item = grouped[current]
            item["layer"] = match.group(5)
            item["count"] = int(item["count"]) + 1
            locs: list[list[float]] = item["locations"]
            if len(locs) < 20:
                locs.append([float(match.group(i)) for i in range(1, 5)])
    return list(grouped.values())


def parse_klayout_xml(text: str, *, source: str = "klayout") -> list[dict[str, Any]]:
    """KLayout marker database (`report-database`) as LibreLane writes it."""
    try:
        root = ET.fromstring(text)
    except ET.ParseError:
        return []
    descriptions: dict[str, str] = {}
    for cat in root.findall(".//category"):
        name = (cat.findtext("name") or "").strip()
        descriptions[name] = (cat.findtext("description") or name).strip()
    grouped: dict[str, dict[str, Any]] = {}
    for item in root.findall(".//item"):
        raw_name = (item.findtext("category") or "").strip().strip("'\"")
        entry = grouped.setdefault(
            raw_name,
            {
                "source": source,
                "rule": raw_name,
                "layer": raw_name.split(".", 1)[0] if raw_name else "UNKNOWN",
                "description": descriptions.get(raw_name, raw_name),
                "count": 0,
                "locations": [],
            },
        )
        entry["count"] = int(entry["count"]) + 1
        value = item.findtext("values/value") or ""
        coords = [float(x) for x in re.findall(r"-?\d+(?:\.\d+)?", value)[:4]]
        locs: list[list[float]] = entry["locations"]
        if len(coords) == 4 and len(locs) < 20:
            locs.append(coords)
    return list(grouped.values())


def _is_magic_report(path: str) -> bool:
    name = path.replace("\\", "/").lower()
    base = name.rsplit("/", 1)[-1]
    if base in ("drc.magic.rpt", "magic.drc.rpt", "drc_violations.magic.rpt"):
        return True
    return base == "drc.rpt" and "magic" in name


def _is_klayout_report(path: str) -> bool:
    name = path.replace("\\", "/").lower()
    base = name.rsplit("/", 1)[-1]
    if base in ("drc.klayout.xml", "drc_violations.klayout.xml"):
        return True
    return "klayout" in name and name.endswith((".xml", ".lyrdb", ".rpt")) and "drc" in name


def parse_drc(files: dict[str, str], *, top_n: int = 5) -> dict[str, Any]:
    """Worst DRC rules from Magic, KLayout and OpenROAD, plus metric counts."""
    metrics = collect_metrics(files)
    magic_count = int_count(metrics, "magic__drc_error__count")
    klayout_count = int_count(metrics, "klayout__drc_error__count")
    items: list[dict[str, Any]] = []
    used: list[str] = []
    saw_magic = saw_klayout = False
    for path, text in sorted(files.items()):
        name = path.rsplit("/", 1)[-1].lower()
        if _is_magic_report(path):
            found = parse_magic_drc(text)
            items.extend(found)
            used.append(path)
            saw_magic = True
            if magic_count is None:
                magic_count = sum(int(i["count"]) for i in found)
        elif _is_klayout_report(path):
            found = parse_klayout_xml(text)
            items.extend(found)
            used.append(path)
            saw_klayout = True
            if klayout_count is None:
                klayout_count = sum(int(i["count"]) for i in found)
        elif name.endswith(".rpt") and "violation type:" in text.lower():
            found = parse_openroad_drc(text)
            items.extend(found)
            used.append(path)
    items.sort(key=lambda i: (-int(i["count"]), str(i["rule"])))
    worst = items[: max(0, top_n)]
    magic_n = magic_count if magic_count is not None else 0
    klayout_n = klayout_count if klayout_count is not None else 0
    skipped = (not saw_magic and magic_count is None) or (not saw_klayout and klayout_count is None)
    ok = (
        magic_n == 0
        and klayout_n == 0
        and not skipped
        and (saw_magic or magic_count is not None)
        and (saw_klayout or klayout_count is not None)
    )
    if not saw_magic and magic_count is None and not saw_klayout and klayout_count is None:
        return {
            "ok": False,
            "summary_lines": ["No DRC report found (layout may have stopped before signoff)."],
            "details": {
                "magic_count": None,
                "klayout_count": None,
                "items": [],
                "skipped_checker": True,
            },
            "next_hints": [
                "Run a full layout before reading DRC. explain('debug-drc') covers the counts."
            ],
            "artifacts": used,
        }
    magic_s = str(magic_count) if magic_count is not None else "skipped"
    klayout_s = str(klayout_count) if klayout_count is not None else "skipped"
    lines = [
        f"DRC: Magic {magic_s}, KLayout {klayout_s}. "
        "Tiny Tapeout needs 0 from both; a skipped checker is not a pass."
    ]
    for item in worst:
        lines.append(
            f"{item['source']} {item['rule']} ({item['layer']}): {item['count']} "
            f"{item['description'][:120]}"
        )
    hints: list[str] = []
    if not ok:
        hints.append("explain('debug-drc') covers Magic, KLayout, density and tiles.")
        if magic_n or klayout_n:
            hints.append(
                "Do not turn DRC off or hand-edit GDS. Shrink the logic or lower "
                "PL_TARGET_DENSITY_PCT a little if routing is congested."
            )
        if skipped:
            hints.append("A skipped checker is not a pass; re-run layout through signoff.")
    return {
        "ok": ok,
        "summary_lines": lines,
        "details": {
            "magic_count": magic_count,
            "klayout_count": klayout_count,
            "items": worst,
            "skipped_checker": skipped,
        },
        "next_hints": hints,
        "artifacts": used[:20],
    }
