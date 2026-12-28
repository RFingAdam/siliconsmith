# SPDX-FileCopyrightText: 2026 Adam Engelbrecht
# SPDX-License-Identifier: AGPL-3.0-or-later

"""LibreLane `metrics.json`: a flat object of metric name to number, with optional corners."""

from __future__ import annotations

import json
from typing import Any

CORNER_SEP = "__corner:"


def parse_metrics_json(text: str) -> dict[str, Any]:
    """Return a JSON object of metrics, or `{}` if the text is not a usable object."""
    try:
        data = json.loads(text)
    except (ValueError, RecursionError):
        return {}
    if not isinstance(data, dict):
        return {}
    return data


def collect_metrics(files: dict[str, str]) -> dict[str, Any]:
    """Merge every `metrics.json` in a run. `final/metrics.json` wins on duplicate keys."""
    merged: dict[str, Any] = {}
    finals: dict[str, Any] = {}
    for path, text in sorted(files.items()):
        name = path.rsplit("/", 1)[-1]
        if name != "metrics.json":
            continue
        parsed = parse_metrics_json(text)
        if "/final/" in f"/{path}" or path.startswith("final/"):
            finals.update(parsed)
        else:
            merged.update(parsed)
    merged.update(finals)
    return merged


def number(metrics: dict[str, Any], key: str) -> float | None:
    value = metrics.get(key)
    if isinstance(value, bool) or not isinstance(value, int | float):
        return None
    return float(value)


def int_count(metrics: dict[str, Any], key: str) -> int | None:
    value = number(metrics, key)
    if value is None:
        return None
    return int(value)


def split_corner(key: str) -> tuple[str, str | None]:
    if CORNER_SEP not in key:
        return key, None
    base, corner = key.split(CORNER_SEP, 1)
    return base, corner or None


def by_corner(metrics: dict[str, Any], base: str) -> dict[str, float]:
    """Values of `base` and `base__corner:<name>`, keyed by corner (`""` for the aggregate)."""
    out: dict[str, float] = {}
    for key, raw in metrics.items():
        if isinstance(raw, bool) or not isinstance(raw, int | float):
            continue
        name, corner = split_corner(key)
        if name != base:
            continue
        out[corner or ""] = float(raw)
    return out
