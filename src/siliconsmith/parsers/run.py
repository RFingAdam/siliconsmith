# SPDX-FileCopyrightText: 2026 Adam Engelbrecht
# SPDX-License-Identifier: AGPL-3.0-or-later

"""Dispatch a LibreLane run directory (as `{relative path: text}`) to one kind of parser."""

from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from typing import Any

from siliconsmith.parsers.antenna import parse_antenna
from siliconsmith.parsers.area import parse_area
from siliconsmith.parsers.drc import parse_drc
from siliconsmith.parsers.log import parse_log
from siliconsmith.parsers.lvs import parse_lvs
from siliconsmith.parsers.power import parse_power
from siliconsmith.parsers.timing import parse_timing

KINDS = ("timing", "drc", "lvs", "antenna", "area", "power", "log")

_PARSERS: dict[str, Callable[..., dict[str, Any]]] = {
    "timing": parse_timing,
    "drc": parse_drc,
    "lvs": parse_lvs,
    "antenna": parse_antenna,
    "area": parse_area,
    "power": parse_power,
    "log": parse_log,
}


@dataclass
class ParsedReport:
    """Structured result of one `kind` of layout report."""

    kind: str
    ok: bool
    summary_lines: list[str]
    details: dict[str, Any] = field(default_factory=dict)
    next_hints: list[str] = field(default_factory=list)
    artifacts: list[str] = field(default_factory=list)


def parse_run(files: Mapping[str, str], kind: str, *, top_n: int = 5) -> ParsedReport:
    """Parse saved LibreLane reports of `kind`. `files` maps run-relative paths to text."""
    parser = _PARSERS[kind]
    raw = parser(dict(files), top_n=top_n)
    return ParsedReport(
        kind=kind,
        ok=bool(raw.get("ok")),
        summary_lines=list(raw.get("summary_lines") or []),
        details=dict(raw.get("details") or {}),
        next_hints=list(raw.get("next_hints") or []),
        artifacts=list(raw.get("artifacts") or []),
    )
