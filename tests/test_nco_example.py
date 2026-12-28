# SPDX-FileCopyrightText: 2026 Adam Engelbrecht
# SPDX-License-Identifier: AGPL-3.0-or-later

"""The M4-3 PWM/NCO example: spec, pins, tests, export tree, and nightly harden workflow."""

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

EXAMPLE = REPO_ROOT / "examples" / "nco"
WORKFLOW = REPO_ROOT / ".github" / "workflows" / "example-nco.yml"
EXPORT_SCRIPT = REPO_ROOT / "scripts" / "export_tt_nco.py"
MAG = (0, 12, 25, 37, 49, 60, 71, 81, 90, 98, 106, 112, 117, 122, 125, 126)


def test_spec_parses_and_names_the_nco_pins() -> None:
    spec = parse_spec((EXAMPLE / "spec.yaml").read_text())
    assert not isinstance(spec, list)
    assert spec.clock_hz == 10_000_000
    assert spec.tiles == "1x1"
    assert spec.pins.uo[0].lower().startswith("nco sine")
    assert spec.pins.uo[7].lower().startswith("nco sine")
    assert "frequency" in spec.pins.uio[0].lower() or "frequency" in spec.pins.uio[7].lower()
    assert "PWM" in spec.pins.ui[0] or "duty" in spec.pins.ui[0].lower()
    assert {req.id for req in spec.requirements} == {"R1", "R2", "R3"}
    docs = render_info_md(spec)
    assert "| uo_out[0] | output |" in docs and "sine" in docs.lower()
    assert "PWM" in docs or "pwm" in docs.lower()
    assert "sine" in spec.summary.lower() or "NCO" in spec.summary or "DDS" in spec.summary


def test_rtl_is_a_lut_nco_and_pwm_on_the_tt_pins() -> None:
    rtl = (EXAMPLE / "src" / "nco.v").read_text()
    assert "Apache-2.0" in rtl.splitlines()[1]
    assert "AGPL" not in rtl
    assert "module nco (" in rtl
    assert "uo_out" in rtl
    assert "phase" in rtl
    assert "{4'd0, fcw}" in rtl
    assert "pwm_cnt" in rtl
    assert "uio_out" in rtl
    assert "wire _unused" in rtl
    assert "/* verilator lint_off" not in rtl
    for value in MAG:
        assert f"8'd{value}" in rtl
    # Quarter-wave table plus quadrant fold, not a 256-entry ROM and not CORDIC.
    assert "4'd15 - raw_idx" in rtl
    assert "cordic" not in rtl.lower()


def test_cocotb_checks_period_spectrum_and_pwm() -> None:
    text = (EXAMPLE / "test" / "test.py").read_text()
    assert "Apache-2.0" in text.splitlines()[1]
    assert "unit=" in text
    assert "units=" not in text
    assert "BinaryValue" not in text
    assert "cocotb.runner" not in text
    assert "cocotb.fork" not in text
    assert "from cocotb.triggers import Timer" not in text
    assert "numpy.fft" in text
    assert "def fft(" in text
    assert "FCW_SLOW" in text and "FCW_FAST" in text
    assert "PWM_DUTIES" in text
    report = parse_covers(text, "test/test.py", {"R1", "R2", "R3"})
    assert report.error is None
    names = {t.name: t.covers for t in report.tests}
    assert "test_frequency_word_slow_period_and_spectrum" in names
    assert "test_frequency_word_fast_period_and_spectrum" in names
    assert "test_pwm_duty_cycle" in names
    covered = set(report.covered_ids())
    assert covered == {"R1", "R2", "R3"}
    waits = check_waits(text, "test/test.py")
    assert waits.timer_tests == []
    assert not waits.warnings
    reset_body = text.split("async def reset_with")[1].split("dut.ui_in.value")[0]
    assert "await FallingEdge(dut.clk)" in reset_body
    assert "matching_phase" in text
    mag_text = text.split("MAG = (")[1].split(")")[0]
    got_mag = tuple(int(x) for x in re.findall(r"\b(\d+)", mag_text))
    assert got_mag == MAG


def test_example_readme_explains_rf_terms() -> None:
    text = (EXAMPLE / "README.md").read_text()
    lower = text.lower()
    assert "phase accumulator" in lower
    assert "spur" in lower
    assert "dac" in lower
    assert "frequency control word" in lower or "fcw" in lower
    assert "Tiny Tapeout" in text
    assert "uo_out" in text
    assert "never orders" in lower or "never" in lower
    assert "1x1" in text or "one Tiny Tapeout tile" in text
    assert "bluetooth" not in lower or "not" in lower


def test_export_is_a_tt_tree(tmp_path: Path, load_script: Any) -> None:
    dest = tmp_path / "out"
    load_script("export_tt_nco").export_nco_example(dest, work=tmp_path / "work")
    info = yaml.safe_load((dest / "info.yaml").read_text())
    assert info["project"]["top_module"] == "tt_um_nco"
    assert info["project"]["tiles"] == "1x1"
    assert info["project"]["clock_hz"] == 10_000_000
    assert info["project"]["source_files"] == ["project.v", "nco.v"]
    assert "sine" in info["pinout"]["uo[0]"].lower() or "NCO" in info["pinout"]["uo[0]"]
    assert "Apache-2.0" in (dest / "src" / "nco.v").read_text()
    assert "AGPL" not in (dest / "src" / "nco.v").read_text()
    makefile = (dest / "test" / "Makefile").read_text()
    assert "PROJECT_SOURCES = project.v nco.v" in makefile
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
    assert data["name"] == "example-nco"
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
    assert "export_tt_nco" in text
    assert "never orders or submits" in text.lower()
    gds_runs = "\n".join(str(step.get("run", "")) for step in jobs["gds"]["steps"])
    assert "git init" in gds_runs
    assert "src/nco.v" in gds_runs
    for job in jobs.values():
        assert job["runs-on"] == "ubuntu-24.04"
    assert EXPORT_SCRIPT.is_file()
