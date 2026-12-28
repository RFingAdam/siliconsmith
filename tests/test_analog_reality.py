# SPDX-FileCopyrightText: 2026 Adam Engelbrecht
# SPDX-License-Identifier: AGPL-3.0-or-later

"""A4-1: Bluetooth-style mixed-signal architecture note on open PDKs and Tiny Tapeout."""

from __future__ import annotations

import re
from pathlib import Path

from siliconsmith.knowledge import full_text, load
from siliconsmith.tools.explain import explain_topic

ROOT = Path(__file__).resolve().parent.parent
NOTE = (ROOT / "docs" / "analog-reality.md").read_text(encoding="utf-8")
SKILL = (ROOT / "src" / "siliconsmith" / "skills" / "analog-reality" / "SKILL.md").read_text(
    encoding="utf-8"
)
BEGINNER = (ROOT / "docs" / "beginner-guide.md").read_text(encoding="utf-8")
DOCS_INDEX = (ROOT / "docs" / "README.md").read_text(encoding="utf-8")
README = (ROOT / "README.md").read_text(encoding="utf-8")

NCO_DDS = "https://github.com/RFingAdam/siliconsmith/issues/17"
OSCILLATOR = "https://github.com/RFingAdam/siliconsmith/issues/27"
VCO = "https://github.com/RFingAdam/siliconsmith/issues/28"
LNA = "https://github.com/RFingAdam/siliconsmith/issues/29"


def _flat(text: str) -> str:
    """One line, markdown emphasis stripped, so wrapped docs still match."""
    return re.sub(r"\s+", " ", text.replace("*", "").replace("_", "")).lower()


def test_note_maps_bluetooth_soc_blocks() -> None:
    lower = _flat(NOTE)
    for needle in (
        "bluetooth",
        "baseband",
        "modem",
        "cpu",
        "lna",
        "mixer",
        "vco",
        "pll",
        "pa",
        "tiny tapeout",
        "sky130",
        "open pdk",
    ):
        assert needle in lower, needle


def test_explicit_nongoal_is_a_working_24ghz_radio() -> None:
    for text in (NOTE, SKILL):
        lower = _flat(text)
        assert "2.4 ghz" in lower
        assert "bluetooth radio" in lower
        assert "not realistic" in lower
        assert "analog tile" in lower
        assert "non-goal" in lower or "not a goal" in lower or "nongoal" in lower


def test_note_and_skill_cross_link_nco_and_analog_blocks() -> None:
    for text in (NOTE, SKILL):
        assert NCO_DDS in text
        assert OSCILLATOR in text
        assert VCO in text
        assert LNA in text
        lower = _flat(text)
        assert "nco" in lower and "dds" in lower
        assert "oscillator" in lower


def test_note_does_not_claim_a_radio_or_finished_analog_tools() -> None:
    lower = _flat(NOTE)
    assert "judgement from the specs" in lower or "judgment from the specs" in lower
    assert "not something we have measured" in lower or "not a measurement" in lower
    assert "not in the image" in lower or "not in this install" in lower
    assert "examples/nco" in NOTE
    assert "examples/cpu" in NOTE
    assert "create_analog_project" in NOTE  # named as planned, not as if it already runs
    assert "do not invent" in lower or "do not pretend" in lower


def test_mixer_and_pa_are_mapped_not_first_targets() -> None:
    lower = _flat(NOTE)
    assert "mixer" in lower
    assert "pa" in lower or "power amplifier" in lower
    assert "not a first target" in lower or "not first targets" in lower


def test_beginner_guide_and_indexes_point_at_the_note() -> None:
    assert "analog-reality.md" in BEGINNER
    assert "analog-reality.md" in DOCS_INDEX
    assert "docs/analog-reality.md" in README


def test_explain_serves_the_analog_reality_skill() -> None:
    result = explain_topic(load(), "analog-reality")
    assert result.ok
    assert result.details["matched"] is True
    assert result.details["source"] == "skills/analog-reality/SKILL.md"
    assert result.details["title"] == "analog-reality"


def test_bluetooth_architecture_keywords_find_the_playbook() -> None:
    kb = load()
    radio = explain_topic(kb, "can I build a 2.4 GHz Bluetooth radio on a Tiny Tapeout analog tile")
    assert radio.ok and radio.details["matched"] is True
    assert radio.details["source"] == "skills/analog-reality/SKILL.md"
    nco = explain_topic(kb, "NCO DDS Bluetooth digital half")
    assert nco.ok and nco.details["matched"] is True
    assert nco.details["source"] == "skills/analog-reality/SKILL.md"


def test_skill_points_at_the_owner_note() -> None:
    doc = next(d for d in load().skills if d.name == "analog-reality")
    text = full_text(doc)
    assert "docs/analog-reality.md" in text
    headings = {s.heading for s in doc.sections}
    assert "How a Bluetooth-style SoC maps onto this repo" in headings
