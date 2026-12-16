# SPDX-FileCopyrightText: 2026 Adam Engelbrecht
# SPDX-License-Identifier: AGPL-3.0-or-later

"""tt.lock loads with the shuttle tag, action commit and tt-support-tools commit."""

from __future__ import annotations

import re

from conftest import REPO_ROOT

from siliconsmith.tt_lock import load_tt_lock, tt_lock_path


def test_load_tt_lock_matches_the_file_at_the_repo_root() -> None:
    lock = load_tt_lock()
    assert tt_lock_path().resolve() == (REPO_ROOT / "tt.lock").resolve()
    assert lock["shuttle"]["tag"] == "ttsky26e"
    assert lock["shuttle"]["gds_action_tag"] == "ttsky26e"
    assert re.fullmatch(r"[0-9a-f]{40}", lock["shuttle"]["gds_action_commit"])
    assert re.fullmatch(r"[0-9a-f]{40}", lock["tt_support_tools"]["commit"])
    assert lock["tt_support_tools"]["repo"] == "https://github.com/TinyTapeout/tt-support-tools"
