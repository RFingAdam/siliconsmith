# SPDX-FileCopyrightText: 2026 Adam Engelbrecht
# SPDX-License-Identifier: AGPL-3.0-or-later

"""Load `tt.lock`, the pinned Tiny Tapeout shuttle, action and support-tools versions."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import yaml

_SHA1 = 40


def tt_lock_path() -> Path:
    """The `tt.lock` file: the repository root in a checkout, or next to this module in a wheel."""
    here = Path(__file__).resolve()
    for candidate in (here.parents[2] / "tt.lock", here.parent / "tt.lock"):
        if candidate.is_file():
            return candidate
    raise FileNotFoundError(
        "tt.lock was not found at the repository root or next to the siliconsmith package"
    )


def load_tt_lock() -> dict[str, Any]:
    """The Tiny Tapeout pins. Raises if the file is missing or the required keys are not there."""
    path = tt_lock_path()
    raw = yaml.safe_load(path.read_text(encoding="utf-8"))
    if not isinstance(raw, dict):
        raise ValueError(f"{path} is not a YAML mapping")
    _require_sha(raw, ("shuttle", "gds_action_commit"))
    _require_sha(raw, ("tt_support_tools", "commit"))
    shuttle = raw["shuttle"]
    if not isinstance(shuttle, dict) or not shuttle.get("gds_action_tag"):
        raise ValueError(f"{path} is missing shuttle.gds_action_tag")
    tools = raw["tt_support_tools"]
    if not isinstance(tools, dict) or not tools.get("repo"):
        raise ValueError(f"{path} is missing tt_support_tools.repo")
    return raw


def _require_sha(data: dict[str, Any], keys: tuple[str, ...]) -> None:
    cur: Any = data
    for key in keys:
        if not isinstance(cur, dict) or key not in cur:
            raise ValueError(f"tt.lock is missing {'.'.join(keys)}")
        cur = cur[key]
    hex_sha = (
        isinstance(cur, str) and len(cur) == _SHA1 and all(c in "0123456789abcdef" for c in cur)
    )
    if not hex_sha:
        raise ValueError(f"tt.lock {'.'.join(keys)} is not a 40-character lowercase sha1")
