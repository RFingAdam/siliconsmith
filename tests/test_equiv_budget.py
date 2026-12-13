# SPDX-FileCopyrightText: 2026 Adam Engelbrecht
# SPDX-License-Identifier: AGPL-3.0-or-later

"""#68: fixtures and docs for arithmetic and re-encoded-FSM proof-budget cases."""

from __future__ import annotations

from pathlib import Path

from siliconsmith.worker import equiv, equiv_script

ROOT = Path(__file__).resolve().parent.parent
DESIGNS = ROOT / "tests" / "fixtures" / "equiv_designs"
DOCS = ROOT / "docs" / "equiv-budget.md"

# Each design named in issue #68 has a fixture. The expected idle-host verdict is in
# docs/equiv-budget.md; the files here are what the check actually runs.
FIXTURES: dict[str, tuple[str, ...]] = {
    "mul8": ("verilog.v",),
    "mulacc": ("verilog.v",),
    "xoradd": ("verilog.v",),
    "crc32": ("verilog.v",),
    "crc8sum": ("verilog.v",),
    "regfile": ("verilog.v",),
    "amfsm": ("amaranth.py",),
    "fifo4": ("verilog.v",),
    "myfor": ("myhdl.py",),
    "fsmoh": ("verilog.v",),
    "uarttx": ("verilog.v",),
}


def test_each_issue_68_design_has_a_fixture() -> None:
    missing = [
        f"{name}/{fname}"
        for name, files in FIXTURES.items()
        for fname in files
        if not (DESIGNS / name / fname).is_file()
    ]
    assert missing == [], missing


def test_equiv_budget_doc_names_every_fixture_and_the_idle_load_protocol() -> None:
    text = DOCS.read_text(encoding="utf-8")
    for name in FIXTURES:
        assert f"`{name}`" in text, name
    assert "idle" in text.lower() and "four" in text.lower()
    assert "run_tests" in text and "gl=True" in text
    assert "budget_s" in text and "deadline_s" in text


def test_stage1_pairs_reencoded_fsm_bits_before_it_saves_the_model() -> None:
    """equiv_struct runs after equiv_make and before the saved model, so unpaired one-hot
    state bits get a structural match before induction and before the base case."""
    script = equiv_script.stage1("chip", "netlist.v", 5)
    make = script.index("equiv_make gold gate equiv")
    struct = script.index("equiv_struct")
    save = script.index("write_rtlil equiv.il")
    assert make < struct < save
    assert "equiv_simple -seq 5" in script
    assert "equiv_make -encfile" not in script  # gold recodes with synthesis; widths would clash


def test_budget_for_grows_an_8x8_multiply_sized_netlist() -> None:
    tiny_step, tiny_whole = equiv.budget_for(None)
    assert (tiny_step, tiny_whole) == (120.0, 300.0)
    step, whole = equiv.budget_for(400)
    assert step == 120.0 + 400 / 20.0
    assert whole == 600.0
    capped, twice = equiv.budget_for(10_000)
    assert capped == 120.0 + 180.0 and twice == 600.0
