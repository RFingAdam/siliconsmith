# SPDX-FileCopyrightText: 2026 Adam Engelbrecht
# SPDX-License-Identifier: AGPL-3.0-or-later

"""The M4-4 tiny CPU example: spec, pins, Fibonacci tests, export tree, and nightly harden."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

import yaml
from conftest import REPO_ROOT

from siliconsmith.bringup import check_waits
from siliconsmith.covers import parse_covers
from siliconsmith.spec import parse_spec
from siliconsmith.tt_docs import render_info_md
from siliconsmith.tt_lock import load_tt_lock

EXAMPLE = REPO_ROOT / "examples" / "cpu"
WORKFLOW = REPO_ROOT / ".github" / "workflows" / "example-cpu.yml"
EXPORT_SCRIPT = REPO_ROOT / "scripts" / "export_tt_cpu.py"

# Hand-assembled RV32E encodings of the built-in Fibonacci program (byte offsets in comments).
ROM = {
    0: 0x00000293,  # addi x5, x0, 0
    1: 0x00100313,  # addi x6, x0, 1
    2: 0x00058393,  # addi x7, x11, 0
    3: 0x00038C63,  # beq  x7, x0, +24
    4: 0x00628433,  # add  x8, x5, x6
    5: 0x00030293,  # addi x5, x6, 0
    6: 0x00040313,  # addi x6, x8, 0
    7: 0xFFF38393,  # addi x7, x7, -1
    8: 0xFEDFF06F,  # jal  x0, -20
    9: 0x00028513,  # addi x10, x5, 0
    10: 0x00100073,  # ebreak
}


def _addi(rd: int, rs1: int, imm: int) -> int:
    return ((imm & 0xFFF) << 20) | (rs1 << 15) | (rd << 7) | 0x13


def _add(rd: int, rs1: int, rs2: int) -> int:
    return (rs2 << 20) | (rs1 << 15) | (rd << 7) | 0x33


def _beq(rs1: int, rs2: int, offset: int) -> int:
    imm = offset & 0x1FFF
    return (
        (((imm >> 12) & 1) << 31)
        | (((imm >> 5) & 0x3F) << 25)
        | (rs2 << 20)
        | (rs1 << 15)
        | (((imm >> 1) & 0xF) << 8)
        | (((imm >> 11) & 1) << 7)
        | 0x63
    )


def _jal(rd: int, offset: int) -> int:
    imm = offset & 0x1FFFFF
    return (
        (((imm >> 20) & 1) << 31)
        | (((imm >> 1) & 0x3FF) << 21)
        | (((imm >> 11) & 1) << 20)
        | (((imm >> 12) & 0xFF) << 12)
        | (rd << 7)
        | 0x6F
    )


def test_rom_encodings_match_the_assembler() -> None:
    assert ROM[0] == _addi(5, 0, 0)
    assert ROM[1] == _addi(6, 0, 1)
    assert ROM[2] == _addi(7, 11, 0)
    assert ROM[3] == _beq(7, 0, 24)
    assert ROM[4] == _add(8, 5, 6)
    assert ROM[5] == _addi(5, 6, 0)
    assert ROM[6] == _addi(6, 8, 0)
    assert ROM[7] == _addi(7, 7, -1)
    assert ROM[8] == _jal(0, -20)
    assert ROM[9] == _addi(10, 5, 0)
    assert ROM[10] == 0x00100073


def test_spec_parses_and_names_the_cpu_pins() -> None:
    spec = parse_spec((EXAMPLE / "spec.yaml").read_text())
    assert not isinstance(spec, list)
    assert spec.clock_hz == 10_000_000
    assert spec.tiles == "2x2"
    assert "Fibonacci" in spec.pins.ui[0]
    assert "fib(n)" in spec.pins.uo[0]
    assert spec.pins.uio[0].startswith("halted")
    assert {req.id for req in spec.requirements} == {"R1", "R2", "R3"}
    docs = render_info_md(spec)
    assert "| ui_in[0] | input |" in docs and "Fibonacci" in docs
    assert "| uo_out[0] | output |" in docs and "fib(n)" in docs


def test_rtl_is_an_rv32e_fibonacci_on_the_tt_pins() -> None:
    rtl = (EXAMPLE / "src" / "cpu.v").read_text()
    assert "Apache-2.0" in rtl.splitlines()[1]
    assert "AGPL" not in rtl
    assert "module cpu (" in rtl
    assert "ui_in[3:0]" in rtl
    assert "uo_out" in rtl
    assert "halted" in rtl
    assert "_unused" in rtl
    assert "UNUSEDSIGNAL" not in rtl
    assert "lint_off" not in rtl
    for word, encoding in ROM.items():
        needle = f"32'h{encoding:08X}"
        assert needle in rtl, f"ROM word {word} missing {needle}"
    assert "32'h00100073" in rtl  # ebreak / default
    assert "x11" in rtl  # n latched from pins at reset


def test_cocotb_runs_fibonacci_onto_uo_out() -> None:
    text = (EXAMPLE / "test" / "test.py").read_text()
    assert "Apache-2.0" in text.splitlines()[1]
    assert "unit=" in text
    assert "units=" not in text
    assert "BinaryValue" not in text
    assert "cocotb.runner" not in text
    assert "cocotb.fork" not in text
    assert "from cocotb.triggers import Timer" not in text
    assert "55" in text and "10" in text
    assert "uo_out" in text
    report = parse_covers(text, "test/test.py", {"R1", "R2", "R3"})
    assert report.error is None
    names = {t.name: t.covers for t in report.tests}
    assert "test_fibonacci_10_on_uo_out" in names
    assert "test_fibonacci_0" in names
    assert "test_fibonacci_1" in names
    assert "test_fibonacci_13_and_halt_stays" in names
    covered = set(report.covered_ids())
    assert covered == {"R1", "R2", "R3"}
    waits = check_waits(text, "test/test.py")
    assert waits.timer_tests == []
    assert not waits.warnings


def test_example_readme_is_beginner_english() -> None:
    text = (EXAMPLE / "README.md").read_text()
    assert "Fibonacci" in text
    assert "Tiny Tapeout" in text
    assert "2x2" in text
    assert "8x2" in text  # the limit, with 2x2 as the actual size
    assert "uo_out" in text
    assert "never orders" in text.lower() or "never" in text.lower()
    assert "RV32E" in text or "RISC-V" in text


def test_export_is_a_tt_tree(tmp_path: Path, load_script: Any) -> None:
    dest = tmp_path / "out"
    load_script("export_tt_cpu").export_cpu_example(dest, work=tmp_path / "work")
    info = yaml.safe_load((dest / "info.yaml").read_text())
    assert info["project"]["top_module"] == "tt_um_cpu"
    assert info["project"]["tiles"] == "2x2"
    assert info["project"]["clock_hz"] == 10_000_000
    assert info["project"]["source_files"] == ["project.v", "cpu.v"]
    assert "Fibonacci" in info["pinout"]["ui[0]"]
    assert "fib(n)" in info["pinout"]["uo[0]"]
    assert "Apache-2.0" in (dest / "src" / "cpu.v").read_text()
    assert "AGPL" not in (dest / "src" / "cpu.v").read_text()
    makefile = (dest / "test" / "Makefile").read_text()
    assert "PROJECT_SOURCES = project.v cpu.v" in makefile
    assert (dest / "docs" / "info.md").is_file()
    assert (dest / ".github" / "workflows" / "gds.yaml").is_file()
    assert "never orders" in (dest / ".github" / "workflows" / "gds.yaml").read_text().lower()


def test_nightly_workflow_hardens_and_prechecks() -> None:
    lock = load_tt_lock()
    action = lock["shuttle"]["gds_action_commit"]
    tag = lock["shuttle"]["gds_action_tag"]
    tools = lock["tt_support_tools"]["commit"]
    text = WORKFLOW.read_text()
    data = yaml.safe_load(text)
    assert data["name"] == "example-cpu"
    # PyYAML 1.1 treats the key `on:` as boolean True.
    assert "schedule:" in text and "cron:" in text
    jobs = data["jobs"]
    assert set(jobs) >= {"export", "gds", "precheck", "gl_test"}
    assert jobs["gds"]["needs"] == "export"
    assert jobs["precheck"]["needs"] == "gds"
    assert jobs["gl_test"]["needs"] == "gds"
    uses = [step.get("uses", "") for job in jobs.values() for step in job.get("steps", [])]
    assert f"TinyTapeout/tt-gds-action@{action}" in uses
    assert f"TinyTapeout/tt-gds-action/precheck@{action}" in uses
    assert f"TinyTapeout/tt-gds-action/gl_test@{action}" in uses
    assert tools in text
    assert f"# {tag}" in text or tag in text
    assert re.search(rf"tools-ref:\s*{tools}", text)
    assert "tools-ref: main" not in text
    assert "export_tt_cpu" in text
    assert "never orders or submits" in text.lower()
    gds_runs = "\n".join(str(step.get("run", "")) for step in jobs["gds"]["steps"])
    assert "git init" in gds_runs
    assert "src/cpu.v" in gds_runs
    for job in jobs.values():
        assert job["runs-on"] == "ubuntu-24.04"
    assert EXPORT_SCRIPT.is_file()
