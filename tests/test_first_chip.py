# SPDX-FileCopyrightText: 2026 Adam Engelbrecht
# SPDX-License-Identifier: AGPL-3.0-or-later

"""M3-3: the 'Your first chip' walkthrough goes idea → submission-ready repo and notes cost."""

from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
GUIDE = ROOT / "docs" / "first-chip.md"
TEXT = GUIDE.read_text(encoding="utf-8")
README = (ROOT / "README.md").read_text(encoding="utf-8")
DOCS_INDEX = (ROOT / "docs" / "README.md").read_text(encoding="utf-8")
BEGINNER = (ROOT / "docs" / "beginner-guide.md").read_text(encoding="utf-8")
SHUTTLE = (ROOT / "docs" / "shuttle-guide.md").read_text(encoding="utf-8")
ISSUES = (ROOT / "ISSUES.md").read_text(encoding="utf-8")

CALCULATOR = "https://app.tinytapeout.com/calculator"

# Relative markdown links: [label](path) or [label](path#anchor). Skip http(s) and mailto.
_REL_LINK = re.compile(r"\[[^\]]+\]\(([^)]+)\)")


def _flat(text: str) -> str:
    """One line, markdown emphasis stripped, so wrapped docs still match."""
    return re.sub(r"\s+", " ", text.replace("*", "").replace("_", "")).lower()


def _cost_section() -> str:
    match = re.search(r"^## Cost\n(.*?)(?=^## |\Z)", TEXT, re.M | re.S)
    assert match is not None, "walkthrough is missing a Cost section"
    return match.group(1)


def test_walkthrough_is_step_by_step_from_idea_to_submission_ready_repo() -> None:
    lower = _flat(TEXT)
    assert TEXT.lstrip().startswith("# Your first chip")
    for phrase in (
        "one-sentence idea",
        "submission-ready",
        "pick a small idea",
        "create a project",
        "push",
        "by hand",
    ):
        assert phrase.lower() in lower, f"missing walkthrough step: {phrase}"
    # Tool names keep their underscores; _flat() would strip them.
    for name in (
        "write_spec",
        "write_test",
        "write_rtl",
        "emit_verilog",
        "run_tests",
        "synthesize",
        "check_equivalence",
        "export_tt",
        "export/tt/",
        "siliconsmith approve",
    ):
        assert name in TEXT, f"missing walkthrough step: {name}"
    assert "1x1" in TEXT
    assert "roughly a thousand gates" in lower or "about a thousand gates" in lower


def test_cost_section_links_calculator_and_says_prices_change() -> None:
    cost = _cost_section()
    assert CALCULATOR in cost
    lower = _flat(cost)
    assert "prices" in lower and "change" in lower
    assert "re-check" in lower and "before any order" in lower


def test_cost_section_records_the_2026_11_11_calculator_default_view() -> None:
    cost = _cost_section()
    assert "2026-11-11" in cost
    assert "default view" in _flat(cost)
    assert "€70" in cost
    assert "€300" in cost
    assert "€15" in cost
    assert "€385" in cost
    lower = _flat(cost)
    assert "tile" in lower
    assert "devkit" in lower
    assert "shipping" in lower
    # 1 tile + 1 devkit + shipping is the snapshot total the issue names.
    assert "1 tile" in lower and "devkit" in lower and "shipping" in lower


def test_walkthrough_never_orders_or_submits() -> None:
    lower = _flat(TEXT)
    assert "never orders" in lower
    assert "never submits" in lower or ("never" in lower and "submit" in lower)
    assert "never pays" in lower or "never paid" in lower
    assert "by hand" in lower
    assert "do not ask an agent to click buy" in lower or "do not ask an agent" in lower


def test_walkthrough_is_honest_about_layout_and_silicon() -> None:
    lower = _flat(TEXT)
    assert "layout" in lower
    assert "not built" in lower
    assert "passing simulation" in lower
    assert "not working silicon" in lower
    assert "unverified until you run them on hardware" in lower
    assert "no siliconsmith tool records a pass" in lower


def test_relative_markdown_links_resolve() -> None:
    missing: list[str] = []
    for target in _REL_LINK.findall(TEXT):
        if target.startswith(("http://", "https://", "mailto:")):
            continue
        path = target.split("#", 1)[0]
        if not path:
            continue
        dest = (GUIDE.parent / path).resolve()
        if not dest.is_file():
            missing.append(target)
    assert missing == []


def test_indexes_point_at_the_walkthrough() -> None:
    assert "docs/first-chip.md" in README
    assert "first-chip.md" in DOCS_INDEX
    assert "first-chip.md" in BEGINNER
    assert "first-chip.md" in SHUTTLE


def test_issues_m3_3_boxes_are_ticked() -> None:
    match = re.search(
        r"^## \[M3-3\].*?\n(.*?)(?=^## |\Z)",
        ISSUES,
        re.M | re.S,
    )
    assert match is not None
    body = match.group(1)
    assert "- [x] Step-by-step guide from idea to submission-ready repo." in body
    assert "- [x] Cost section links the official" in body
    assert CALCULATOR in body
    assert "€70" in body and "€385" in body
    assert "docs/first-chip.md" in body
    assert "test_first_chip" in body
