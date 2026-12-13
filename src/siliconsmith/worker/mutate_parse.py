# SPDX-FileCopyrightText: 2026 Adam Engelbrecht
# SPDX-License-Identifier: AGPL-3.0-or-later

"""Parse Yosys `mutate -list` lines and score how many mutants the tests caught.

Stdlib only: this runs in the container. The host re-validates the same shapes with pydantic.
"""

from __future__ import annotations

import re
from typing import Any

from siliconsmith.worker.limits import (
    MAX_SURVIVORS,
    MUTATE_CELL_MAX,
    MUTATE_MODE_MAX,
    MUTATE_PORT_MAX,
    MUTATE_SRC_MAX,
    MUTATE_WIRE_MAX,
    clip,
)

# A passing original plus this many killed-or-survived mutants is enough to judge the tests.
MIN_SCORED = 4
# Share of scored mutants the tests must fail (kill) for the check to pass.
THRESHOLD = 0.70
DEFAULT_COUNT = 16
MIN_COUNT = 4
MAX_COUNT = 32
DEFAULT_SEED = 1

# Flags Yosys `mutate -mode` emits. Anything else is refused (the line is untrusted text).
_APPLY_FLAGS = frozenset(
    {
        "-mode",
        "-module",
        "-cell",
        "-port",
        "-portbit",
        "-wire",
        "-wirebit",
        "-ctrlbit",
        "-src",
        "-ctrl",
    }
)
_INT_FLAGS = frozenset({"-portbit", "-wirebit", "-ctrlbit"})
_MODE = re.compile(r"^[A-Za-z][A-Za-z0-9]*$")
_IDENT = re.compile(r"^[A-Za-z_][A-Za-z0-9_$]*$")
# A Yosys `src` attribute: file:line, file:line.col, or a range file:line.col-line.col
_SRC = re.compile(r"^[A-Za-z0-9_./+\-]+\.[A-Za-z0-9]+:\d+(?:\.\d+)?(?:-\d+(?:\.\d+)?)?$")
# Characters that would make the line more than one Yosys command, or a shell fragment.
_FORBIDDEN = set(";\n\r`")


class MutateParseError(ValueError):
    """A mutate list line is not a single well-formed `mutate -mode ...` command."""


def tokenize(line: str) -> list[str]:
    """Split a Yosys command into tokens, keeping `"..."` and `{...}` groups whole."""
    out: list[str] = []
    i = 0
    n = len(line)
    while i < n:
        ch = line[i]
        if ch.isspace():
            i += 1
            continue
        if ch == '"':
            j = i + 1
            while j < n and line[j] != '"':
                j += 1
            if j >= n:
                raise MutateParseError("unterminated quote")
            out.append(line[i + 1 : j])
            i = j + 1
            continue
        if ch == "{":
            j = i + 1
            depth = 1
            while j < n and depth:
                if line[j] == "{":
                    depth += 1
                elif line[j] == "}":
                    depth -= 1
                j += 1
            if depth:
                raise MutateParseError("unterminated brace")
            out.append(line[i + 1 : j - 1])
            i = j
            continue
        j = i
        while j < n and not line[j].isspace():
            j += 1
        out.append(line[i:j])
        i = j
    return out


def parse_mutate_line(line: str) -> dict[str, Any]:
    """One `mutate -mode MODE -module NAME ...` command as a dict, or raise."""
    text = line.strip()
    if not text or text.startswith("#"):
        raise MutateParseError("empty")
    if any(ch in _FORBIDDEN for ch in text):
        raise MutateParseError("the line has a character mutate does not emit")
    parts = tokenize(text)
    if not parts or parts[0] != "mutate":
        raise MutateParseError("not a mutate command")
    fields: dict[str, Any] = {"command": text}
    i = 1
    while i < len(parts):
        flag = parts[i]
        if flag not in _APPLY_FLAGS:
            raise MutateParseError(f"unknown flag {flag}")
        i += 1
        if i >= len(parts):
            raise MutateParseError(f"{flag} needs a value")
        value = parts[i]
        i += 1
        key = flag[1:]
        if flag in _INT_FLAGS:
            if not re.fullmatch(r"-?\d+", value):
                raise MutateParseError(f"{flag} is not an integer")
            fields[key] = int(value)
        else:
            fields[key] = value
    mode = fields.get("mode")
    module = fields.get("module")
    if not isinstance(mode, str) or not _MODE.fullmatch(mode):
        raise MutateParseError("missing or bad -mode")
    if not isinstance(module, str) or not _IDENT.fullmatch(module):
        raise MutateParseError("missing or bad -module")
    src = fields.get("src")
    if src is not None and (not isinstance(src, str) or not _SRC.fullmatch(src)):
        raise MutateParseError("bad -src")
    return fields


def parse_list(text: str) -> list[dict[str, Any]]:
    """Well-formed apply commands from a `mutate -list` file; junk lines are dropped."""
    found: list[dict[str, Any]] = []
    seen: set[str] = set()
    for raw in text.splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        try:
            item = parse_mutate_line(line)
        except MutateParseError:
            continue
        command = item["command"]
        if command in seen:
            continue
        seen.add(command)
        found.append(item)
    return found


def describe(item: dict[str, Any]) -> str:
    """One short line naming the fault, for the summary."""
    mode = clip(str(item.get("mode") or "?"), MUTATE_MODE_MAX)
    src = clip(str(item.get("src") or ""), MUTATE_SRC_MAX)
    port = item.get("port")
    portbit = item.get("portbit")
    wire = item.get("wire")
    wirebit = item.get("wirebit")
    if isinstance(port, str) and portbit is not None:
        where = f"{clip(port, MUTATE_PORT_MAX)}[{portbit}]"
    elif isinstance(wire, str) and wirebit is not None:
        where = f"{clip(wire, MUTATE_WIRE_MAX)}[{wirebit}]"
    elif isinstance(port, str):
        where = clip(port, MUTATE_PORT_MAX)
    elif isinstance(wire, str):
        where = clip(wire, MUTATE_WIRE_MAX)
    else:
        cell = item.get("cell")
        where = clip(str(cell), MUTATE_CELL_MAX) if isinstance(cell, str) else "a signal"
    loc = f" at {src}" if src else ""
    return f"{mode} {where}{loc}"


def kill_rate(killed: int, survived: int) -> float | None:
    scored = killed + survived
    if scored <= 0:
        return None
    return killed / scored


def verdict_for(killed: int, survived: int) -> str:
    """`strong`, `weak`, or `too_few`. Invalid and timeout mutants are not scored."""
    scored = killed + survived
    if scored < MIN_SCORED:
        return "too_few"
    rate = killed / scored
    return "strong" if rate >= THRESHOLD else "weak"


def clip_mutant(item: dict[str, Any]) -> dict[str, Any]:
    """The host-facing mutant record, with every text field clipped."""
    out: dict[str, Any] = {
        "mode": clip(str(item.get("mode") or ""), MUTATE_MODE_MAX),
        "module": clip(str(item.get("module") or ""), MUTATE_CELL_MAX),
        "src": clip(str(item.get("src") or ""), MUTATE_SRC_MAX) or None,
        "description": clip(describe(item), MUTATE_SRC_MAX + MUTATE_MODE_MAX + 20),
    }
    for key, limit in (
        ("cell", MUTATE_CELL_MAX),
        ("port", MUTATE_PORT_MAX),
        ("wire", MUTATE_WIRE_MAX),
    ):
        value = item.get(key)
        if isinstance(value, str) and value:
            out[key] = clip(value, limit)
    for key in ("portbit", "wirebit", "ctrlbit"):
        value = item.get(key)
        if isinstance(value, int):
            out[key] = value
    return out


def survivors_for_result(items: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [clip_mutant(item) for item in items[:MAX_SURVIVORS]]
