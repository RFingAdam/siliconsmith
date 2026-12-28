# SPDX-FileCopyrightText: 2026 Adam Engelbrecht
# SPDX-License-Identifier: AGPL-3.0-or-later

"""The M4-2 SPI example: spec, pins, tests, export tree, and nightly harden workflow."""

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

EXAMPLE = REPO_ROOT / "examples" / "spi"
WORKFLOW = REPO_ROOT / ".github" / "workflows" / "example-spi.yml"
EXPORT_SCRIPT = REPO_ROOT / "scripts" / "export_tt_spi.py"


def test_spec_parses_and_names_the_spi_pins() -> None:
    spec = parse_spec((EXAMPLE / "spec.yaml").read_text())
    assert not isinstance(spec, list)
    assert spec.clock_hz == 10_000_000
    assert spec.tiles == "1x1"
    assert spec.pins.uio[0] == "SPI CS_n (active-low chip select)"
    assert spec.pins.uio[1].startswith("SPI MOSI")
    assert spec.pins.uio[2] == "SPI SCLK"
    assert spec.pins.uio[3].startswith("SPI MISO")
    assert spec.pins.ui[0].startswith("SPI mode at reset")
    assert {req.id for req in spec.requirements} == {"R1", "R2", "R3"}
    docs = render_info_md(spec)
    assert "| uio[0] | bidirectional | SPI CS_n (active-low chip select) |" in docs
    assert "| uio[3] | bidirectional |" in docs and "MISO" in docs
    assert "mode 0" in spec.requirements[0].text
    assert "mode 3" in spec.requirements[1].text


def test_rtl_is_an_spi_register_file_on_the_tt_pins() -> None:
    rtl = (EXAMPLE / "src" / "spi.v").read_text()
    assert "Apache-2.0" in rtl.splitlines()[1]
    assert "AGPL" not in rtl
    assert "module spi (" in rtl
    assert "uio_in[0]" in rtl
    assert "uio_in[1]" in rtl
    assert "uio_in[2]" in rtl
    assert "8'hA5" in rtl
    assert "mode 0" in rtl.lower() and "mode 3" in rtl.lower()


def test_cocotb_reads_and_writes_four_registers_in_both_modes() -> None:
    text = (EXAMPLE / "test" / "test.py").read_text()
    assert "Apache-2.0" in text.splitlines()[1]
    assert "unit=" in text
    assert "units=" not in text
    assert "BinaryValue" not in text
    assert "cocotb.runner" not in text
    assert "cocotb.fork" not in text
    assert "from cocotb.triggers import Timer" not in text
    assert "mode3=False" in text and "mode3=True" in text
    assert "REGS" in text
    report = parse_covers(text, "test/test.py", {"R1", "R2", "R3"})
    assert report.error is None
    names = {t.name: t.covers for t in report.tests}
    assert "test_mode0_reads_and_writes_registers" in names
    assert "test_mode3_reads_and_writes_registers" in names
    covered = set(report.covered_ids())
    assert covered == {"R1", "R2", "R3"}
    waits = check_waits(text, "test/test.py")
    assert waits.timer_tests == []
    assert not waits.warnings
    # At least four register addresses are written and read back.
    assert "1: 0x11" in text or "1:" in text
    assert len(re.findall(r"\b[1-7]\s*:", text.split("REGS")[1].split("}", 1)[0])) >= 4


def test_example_readme_is_beginner_english() -> None:
    text = (EXAMPLE / "README.md").read_text()
    assert "SPI" in text
    assert "Tiny Tapeout" in text
    assert "mode 0" in text and "mode 3" in text
    assert "register" in text.lower()
    assert "never orders" in text.lower() or "never" in text.lower()
    assert "1x1" in text or "one Tiny Tapeout tile" in text


def test_export_is_a_tt_tree(tmp_path: Path, load_script: Any) -> None:
    dest = tmp_path / "out"
    load_script("export_tt_spi").export_spi_example(dest, work=tmp_path / "work")
    info = yaml.safe_load((dest / "info.yaml").read_text())
    assert info["project"]["top_module"] == "tt_um_spi"
    assert info["project"]["tiles"] == "1x1"
    assert info["project"]["clock_hz"] == 10_000_000
    assert info["project"]["source_files"] == ["project.v", "spi.v"]
    assert info["pinout"]["uio[0]"].startswith("SPI CS")
    assert "MISO" in info["pinout"]["uio[3]"]
    assert "Apache-2.0" in (dest / "src" / "spi.v").read_text()
    assert "AGPL" not in (dest / "src" / "spi.v").read_text()
    makefile = (dest / "test" / "Makefile").read_text()
    assert "PROJECT_SOURCES = project.v spi.v" in makefile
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
    assert data["name"] == "example-spi"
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
    assert "export_tt_spi" in text
    assert "never orders or submits" in text.lower()
    gds_runs = "\n".join(str(step.get("run", "")) for step in jobs["gds"]["steps"])
    assert "git init" in gds_runs
    assert "src/spi.v" in gds_runs
    for job in jobs.values():
        assert job["runs-on"] == "ubuntu-24.04"
    assert EXPORT_SCRIPT.is_file()
