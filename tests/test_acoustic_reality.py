# SPDX-FileCopyrightText: 2026 Adam Engelbrecht
# SPDX-License-Identifier: AGPL-3.0-or-later

"""S0-1 acoustic reality note: SAW/BAW are not CMOS Tiny Tapeout parts, sim only."""

from __future__ import annotations

import re
from pathlib import Path

from siliconsmith.knowledge import full_text, load
from siliconsmith.tools.explain import explain_topic

ROOT = Path(__file__).resolve().parent.parent
NOTE = (ROOT / "docs" / "acoustic-reality.md").read_text(encoding="utf-8")
SKILL = (ROOT / "src" / "siliconsmith" / "skills" / "acoustic-reality" / "SKILL.md").read_text(
    encoding="utf-8"
)
BEGINNER = (ROOT / "docs" / "beginner-guide.md").read_text(encoding="utf-8")


def _flat(text: str) -> str:
    """One line, markdown emphasis stripped, so wrapped docs still match."""
    return re.sub(r"\s+", " ", text.replace("*", "").replace("_", "")).lower()


def test_note_and_skill_explain_saw_baw_and_no_fab() -> None:
    for text in (NOTE, SKILL):
        lower = _flat(text)
        assert "saw" in lower and "baw" in lower
        assert "piezoelectric" in lower
        assert "tiny tapeout" in lower
        assert "cmos" in lower
        assert "will not fabricate" in lower or "does not fabricate" in lower
        assert "simulation" in lower
        assert "mask set" in lower


def test_solvers_are_described_accurately() -> None:
    for text in (NOTE, SKILL):
        lower = _flat(text)
        assert "mason" in lower and "bvd" in lower
        assert "equivalent-circuit" in lower or "equivalent circuit" in lower
        assert "we implement" in lower
        assert "elmer" in lower
        assert "piezoelectric fem" in lower or "piezoelectric" in lower
        assert "unverified until s1" in lower
        assert "openems" in lower
        assert "fdtd" in lower
        assert "electromagnetic" in lower
        assert "not" in lower and "piezo" in lower
        assert "not a piezoelectric acoustic solver" in lower


def test_licenses_point_at_third_party_licenses() -> None:
    for text in (NOTE, SKILL):
        assert "THIRD_PARTY_LICENSES.md" in text
        assert "GPL-2.0-or-later" in text
        assert "GPL-3.0" in text


def test_openems_is_not_advertised_as_a_saw_solver() -> None:
    for text in (NOTE, SKILL):
        lower = _flat(text)
        assert "do not advertise it as a saw/baw device simulator" in lower
        assert "openems has simulated" not in lower


def test_elmer_piezo_is_not_claimed_done() -> None:
    for text in (NOTE, SKILL):
        lower = _flat(text)
        assert "do not claim elmer has already simulated" in lower
        assert "unverified until s1" in lower


def test_beginner_guide_points_at_the_note() -> None:
    assert "acoustic-reality.md" in BEGINNER
    assert "no open fabrication path" in BEGINNER.lower()


def test_explain_serves_the_acoustic_reality_skill() -> None:
    result = explain_topic(load(), "acoustic-reality")
    assert result.ok
    assert result.details["matched"] is True
    assert result.details["source"] == "skills/acoustic-reality/SKILL.md"
    assert result.details["title"] == "acoustic-reality"


def test_saw_baw_keywords_find_the_playbook() -> None:
    kb = load()
    saw = explain_topic(kb, "why can't I fabricate a SAW filter on tiny tapeout")
    assert saw.ok and saw.details["matched"] is True
    assert saw.details["source"] == "skills/acoustic-reality/SKILL.md"
    openems = explain_topic(kb, "does openEMS simulate piezoelectric SAW devices")
    assert openems.ok and openems.details["matched"] is True
    assert openems.details["source"] == "skills/acoustic-reality/SKILL.md"


def test_acoustic_reality_headings_cover_the_acceptance() -> None:
    doc = next(d for d in load().skills if d.name == "acoustic-reality")
    headings = {s.heading for s in doc.sections}
    assert "What SAW and BAW devices are" in headings
    assert "Why they are not Tiny Tapeout parts" in headings
    assert "This track does not fabricate" in headings
    assert "Mason and BVD are our equivalent circuits" in headings
    assert "Elmer may do piezoelectric FEM (S1)" in headings
    assert "openEMS is EM FDTD, not piezo" in headings
    assert "Licenses" in headings
    text = full_text(doc)
    assert "THIRD_PARTY_LICENSES.md" in text
    assert "docs/acoustic-reality.md" in text
