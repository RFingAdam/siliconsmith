# SPDX-FileCopyrightText: 2026 Adam Engelbrecht
# SPDX-License-Identifier: AGPL-3.0-or-later

"""The owner-facing shuttle guide never orders, never quotes a live price or close date."""

from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
GUIDE = (ROOT / "docs" / "shuttle-guide.md").read_text(encoding="utf-8")
BEGINNER = (ROOT / "docs" / "beginner-guide.md").read_text(encoding="utf-8")
SKILL = (ROOT / "src" / "siliconsmith" / "skills" / "tt-bringup" / "SKILL.md").read_text(
    encoding="utf-8"
)


def test_shuttle_guide_points_at_tiny_tapeout_pages() -> None:
    assert "https://tinytapeout.com/" in GUIDE
    assert "https://app.tinytapeout.com/calculator" in GUIDE
    assert "https://tinytapeout.com/faq/" in GUIDE
    assert "https://github.com/psychogenic/microcotb" in GUIDE
    assert "https://github.com/TinyTapeout/tt-micropython-firmware" in GUIDE


def test_shuttle_guide_never_orders_or_submits() -> None:
    lower = GUIDE.lower()
    assert "never" in lower and "orders" in lower
    assert "never submits" in lower or ("never" in lower and "submit" in lower)
    assert "never pays" in lower
    assert "by hand" in lower
    assert "unverified until you run them on hardware" in lower
    assert "no siliconsmith tool records a pass" in lower


def test_shuttle_guide_does_not_quote_prices_or_close_dates() -> None:
    assert "$" not in GUIDE
    assert "€" not in GUIDE
    assert "EUR" not in GUIDE
    assert "USD" not in GUIDE
    assert not re.search(r"closes?\s+on\b", GUIDE, re.I)
    assert not re.search(r"\b\d{4}-\d{2}-\d{2}\b", GUIDE)
    assert "this page does not quote a current price" in GUIDE.lower()


def test_beginner_guide_and_skill_defer_prices_to_tiny_tapeout() -> None:
    match = re.search(
        r"^## How a Tiny Tapeout submission works\n(.*?)(?=^## |\Z)", BEGINNER, re.M | re.S
    )
    assert match is not None
    shuttle = match.group(1)
    for text in (shuttle, SKILL):
        assert "tinytapeout.com" in text
        assert "calculator" in text
        assert "$" not in text and "€" not in text
    assert "Do not quote a price" in SKILL or "Do not quote" in SKILL
    assert "never order" in SKILL.lower() or "Never order" in SKILL
