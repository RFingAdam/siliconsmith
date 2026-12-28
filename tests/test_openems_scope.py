# SPDX-FileCopyrightText: 2026 Adam Engelbrecht
# SPDX-License-Identifier: AGPL-3.0-or-later

"""S1-2: openEMS is EM-only on the acoustic track; no live FDTD example."""

from __future__ import annotations

import re
from pathlib import Path

from siliconsmith.knowledge import load
from siliconsmith.tools.explain import explain_topic

ROOT = Path(__file__).resolve().parent.parent
EXAMPLE = ROOT / "examples" / "acoustic" / "openems-scope" / "README.md"
SKILL = ROOT / "src" / "siliconsmith" / "skills" / "acoustic-reality" / "SKILL.md"
NOTE = ROOT / "docs" / "acoustic-reality.md"
PLAN = ROOT / "PLAN.md"


def _flat(text: str) -> str:
    """One line, markdown emphasis stripped, so wrapped docs still match."""
    return re.sub(r"\s+", " ", text.replace("*", "").replace("_", "")).lower()


def test_example_readme_is_apache() -> None:
    # Split so reuse lint does not read this assertion as a header.
    tag = "SPDX-License-" + "Identifier: Apache-2.0"
    head = EXAMPLE.read_text(encoding="utf-8").splitlines()[:6]
    assert any(tag in line for line in head)
    assert not any("AGPL" in line for line in head)


def test_skill_and_example_say_openems_does_not_simulate_piezo_saw_baw() -> None:
    for path in (SKILL, EXAMPLE, NOTE):
        lower = _flat(path.read_text(encoding="utf-8"))
        assert "openems" in lower
        assert "does not simulate piezoelectric saw/baw" in lower
        assert "not a piezoelectric acoustic solver" in lower
        assert "do not advertise it as a saw/baw device simulator" in lower
        assert "electromagnetic" in lower
        assert "fdtd" in lower


def test_example_is_a_written_decision_not_to_run_openems() -> None:
    lower = _flat(EXAMPLE.read_text(encoding="utf-8"))
    assert "decision" in lower
    assert "do not add a live openems" in lower or "do not run openems" in lower
    assert "not in the toolchain image" in lower or "not in the image" in lower
    assert "not ci-tolerable" in lower
    assert "a3-1" in lower or "#30" in lower
    assert "would look like a saw" in lower
    assert "interdigital transducer" in lower or "idt" in lower
    assert "package cavity" in lower or "cavity" in lower
    assert "feed" in lower
    assert "simulation only" in lower
    assert "no open saw/baw fab" in lower


def test_example_does_not_claim_a_completed_openems_run() -> None:
    lower = _flat(EXAMPLE.read_text(encoding="utf-8"))
    assert "openems has simulated" not in lower
    assert "this run produced" not in lower
    assert "s-parameters from openems" not in lower
    example_dir = EXAMPLE.parent
    extras = [p.name for p in example_dir.iterdir() if p.name != "README.md"]
    assert extras == [], extras


def test_skill_and_note_point_at_the_example() -> None:
    for path in (SKILL, NOTE):
        text = path.read_text(encoding="utf-8")
        assert "examples/acoustic/openems-scope/README.md" in text
        assert "A3-1" in text or "#30" in text
        lower = _flat(text)
        assert "does not add a live openems run" in lower


def test_plan_records_the_em_only_decision() -> None:
    lower = _flat(PLAN.read_text(encoding="utf-8"))
    assert "does not simulate piezoelectric saw/baw" in lower
    assert "examples/acoustic/openems-scope" in lower
    assert "no live" in lower and "fdtd" in lower


def test_explain_still_serves_openems_from_acoustic_reality() -> None:
    result = explain_topic(load(), "does openEMS simulate piezoelectric SAW devices")
    assert result.ok and result.details["matched"] is True
    assert result.details["source"] == "skills/acoustic-reality/SKILL.md"
    lower = _flat(result.details["text"])
    assert "does not simulate piezoelectric saw/baw" in lower
    assert "examples/acoustic/openems-scope/README.md" in result.details["text"]
