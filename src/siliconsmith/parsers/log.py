# SPDX-FileCopyrightText: 2026 Adam Engelbrecht
# SPDX-License-Identifier: AGPL-3.0-or-later

"""LibreLane flow logs: failing step, GPL-0302, and other placement overflow messages."""

from __future__ import annotations

import re
from typing import Any

_GPL = re.compile(r"GPL-0302")
_UTIL_HIGH = re.compile(r"Utilization is too high", re.IGNORECASE)
_TOO_FULL = re.compile(r"too full", re.IGNORECASE)
_STEP_FAIL = re.compile(
    r"(?:Error:\s+|\[ERROR\]\s+)?(?:Step\s+)?'?([A-Za-z][\w.]+)'?\s+failed",
    re.IGNORECASE,
)
_OPENROAD_STEP = re.compile(r"OpenROAD\.(\w+)\s+failed", re.IGNORECASE)

LOG_SUFFIXES = (".log", ".txt", ".rpt")


def _is_log(path: str) -> bool:
    name = path.lower()
    if name.endswith("metrics.json"):
        return False
    return name.endswith(LOG_SUFFIXES) or name.endswith("error.log") or "error" in name


def placement_failure(files: dict[str, str]) -> dict[str, Any]:
    """Scan logs for GPL-0302 / utilization overflow and a named failing step."""
    gpl = False
    failed_step: str | None = None
    snippets: list[str] = []
    used: list[str] = []
    for path, text in sorted(files.items()):
        if (
            not _is_log(path)
            and "gpl-0302" not in text.lower()
            and "failed" not in text.lower()
            and path.rsplit("/", 1)[-1].endswith(".json")
        ):
            continue
        if _GPL.search(text) or _UTIL_HIGH.search(text):
            gpl = True
            used.append(path)
        if _TOO_FULL.search(text) and "placement" in text.lower():
            gpl = True
            used.append(path)
        for raw in text.splitlines():
            if _GPL.search(raw) or _UTIL_HIGH.search(raw):
                snippets.append(raw.strip()[:240])
            match = _STEP_FAIL.search(raw) or _OPENROAD_STEP.search(raw)
            if match and failed_step is None:
                failed_step = match.group(1)
                used.append(path)
    # Unique, keep order.
    seen: set[str] = set()
    ordered: list[str] = []
    for path in used:
        if path not in seen:
            seen.add(path)
            ordered.append(path)
    return {
        "gpl_0302": gpl,
        "failed_step": failed_step,
        "snippets": snippets[:8],
        "artifacts": ordered,
    }


def parse_log(files: dict[str, str], *, top_n: int = 5) -> dict[str, Any]:
    """Failing step and overflow messages from the LibreLane run log."""
    fail = placement_failure(files)
    snippets = fail["snippets"][: max(0, top_n)]
    gpl = bool(fail["gpl_0302"])
    step = fail["failed_step"]
    ok = not gpl and step is None
    if ok:
        lines = ["No placement overflow or named failing step in the saved logs."]
    else:
        lines = []
        if step:
            lines.append(f"Failing step: {step}.")
        if gpl:
            lines.append("GPL-0302: utilization is too high (the core is too full).")
        lines.extend(snippets)
    hints: list[str] = []
    if gpl or (step and "place" in str(step).lower()):
        hints.append(
            "Reduce the logic (fewer bits, no wide multipliers, share work over several clocks)."
        )
        hints.append("Ask the owner about raising tiles. Never change tiles yourself.")
        hints.append("explain('debug-drc') covers GPL-0302 and PL_TARGET_DENSITY_PCT.")
    elif step:
        hints.append(f"The flow stopped at {step}. Read that kind of report next.")
    return {
        "ok": ok,
        "summary_lines": lines,
        "details": {
            "gpl_0302": gpl,
            "failed_step": step,
            "snippets": snippets,
        },
        "next_hints": hints,
        "artifacts": fail["artifacts"][:20],
    }
