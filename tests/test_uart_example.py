# SPDX-FileCopyrightText: 2026 Adam Engelbrecht
# SPDX-License-Identifier: AGPL-3.0-or-later

"""The M4-1 UART example: spec, pins, tests, export tree, and nightly harden workflow."""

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

EXAMPLE = REPO_ROOT / "examples" / "uart"
WORKFLOW = REPO_ROOT / ".github" / "workflows" / "example-uart.yml"
EXPORT_SCRIPT = REPO_ROOT / "scripts" / "export_tt_uart.py"


def test_spec_parses_and_names_the_uart_pins() -> None:
    spec = parse_spec((EXAMPLE / "spec.yaml").read_text())
    assert not isinstance(spec, list)
    assert spec.clock_hz == 50_000_000
    assert spec.tiles == "1x1"
    assert spec.pins.ui[3] == "UART RX (Tiny Tapeout UART-to-USB)"
    assert spec.pins.uo[4] == "UART TX (Tiny Tapeout UART-to-USB)"
    assert {req.id for req in spec.requirements} == {"R1", "R2", "R3"}
    docs = render_info_md(spec)
    assert "| ui_in[3] | input | UART RX (Tiny Tapeout UART-to-USB) |" in docs
    assert "| uo_out[4] | output | UART TX (Tiny Tapeout UART-to-USB) |" in docs
    assert "115200" in spec.summary or "115200" in spec.requirements[0].text


def test_rtl_is_a_115200_uart_on_the_tt_pins() -> None:
    rtl = (EXAMPLE / "src" / "uart.v").read_text()
    assert "Apache-2.0" in rtl.splitlines()[1]
    assert "AGPL" not in rtl
    assert "module uart (" in rtl
    assert "uo_out[4]" in rtl
    assert "ui_in[3]" in rtl
    assert "tx_shift[0]" in rtl
    assert "434" in rtl and "87" in rtl
    assert "115200" in rtl


def test_cocotb_sends_and_receives_at_both_clocks() -> None:
    text = (EXAMPLE / "test" / "test.py").read_text()
    assert "Apache-2.0" in text.splitlines()[1]
    assert "unit=" in text
    assert "units=" not in text
    assert "BinaryValue" not in text
    assert "cocotb.runner" not in text
    assert "cocotb.fork" not in text
    assert "from cocotb.triggers import Timer" not in text
    assert "115200" in text
    assert "10_000_000" in text and "50_000_000" in text
    assert "87" in text and "434" in text
    report = parse_covers(text, "test/test.py", {"R1", "R2", "R3"})
    assert report.error is None
    names = {t.name: t.covers for t in report.tests}
    assert "test_send_and_receive_at_50mhz" in names
    assert "test_send_and_receive_at_10mhz" in names
    covered = set(report.covered_ids())
    assert covered == {"R1", "R2", "R3"}
    waits = check_waits(text, "test/test.py")
    assert waits.timer_tests == []
    assert not waits.warnings
    # receive_from_tx samples the stop bit mid-bit; tx_busy clears at the end of
    # that bit, so the idle wait must cover a full 10/50 MHz bit period (87/434).
    assert "timeout=clks * 2" in text
    assert "wait_tx_busy(dut, busy=0, timeout=32)" not in text


def test_example_readme_is_beginner_english() -> None:
    text = (EXAMPLE / "README.md").read_text()
    assert "115200" in text
    assert "Tiny Tapeout" in text
    assert "uo_out[4]" in text and "ui_in[3]" in text
    assert "never orders" in text.lower() or "never" in text.lower()
    assert "1x1" in text or "one Tiny Tapeout tile" in text


def test_export_is_a_tt_tree(tmp_path: Path, load_script: Any) -> None:
    dest = tmp_path / "out"
    load_script("export_tt_uart").export_uart_example(dest, work=tmp_path / "work")
    info = yaml.safe_load((dest / "info.yaml").read_text())
    assert info["project"]["top_module"] == "tt_um_uart"
    assert info["project"]["tiles"] == "1x1"
    assert info["project"]["clock_hz"] == 50_000_000
    assert info["project"]["source_files"] == ["project.v", "uart.v"]
    assert info["pinout"]["ui[3]"].startswith("UART RX")
    assert info["pinout"]["uo[4]"].startswith("UART TX")
    assert "Apache-2.0" in (dest / "src" / "uart.v").read_text()
    assert "AGPL" not in (dest / "src" / "uart.v").read_text()
    makefile = (dest / "test" / "Makefile").read_text()
    assert "PROJECT_SOURCES = project.v uart.v" in makefile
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
    assert data["name"] == "example-uart"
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
    assert "export_tt_uart" in text
    assert "never orders or submits" in text.lower()
    gds_runs = "\n".join(str(step.get("run", "")) for step in jobs["gds"]["steps"])
    assert "git init" in gds_runs
    assert "src/uart.v" in gds_runs
    for job in jobs.values():
        assert job["runs-on"] == "ubuntu-24.04"
    assert EXPORT_SCRIPT.is_file()
