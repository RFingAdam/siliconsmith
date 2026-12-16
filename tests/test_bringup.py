# SPDX-FileCopyrightText: 2026 Adam Engelbrecht
# SPDX-License-Identifier: AGPL-3.0-or-later

"""Demo-board bring-up generator: adapt ClockCycles tests, skip Timer, never import microcotb."""

from __future__ import annotations

import argparse
import ast
import sys
from pathlib import Path

from siliconsmith.bringup import (
    EXPORT_DIR,
    MICROCOTB_LICENSE,
    MICROCOTB_VERSION,
    UNVERIFIED,
    adapt_for_microcotb,
    check_waits,
    render_bringup_files,
    render_project_bringup,
)
from siliconsmith.cli import build_parser
from siliconsmith.scaffold import create_project

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / "src" / "siliconsmith"

CLOCK_SOURCE = '''\
import cocotb
from cocotb.clock import Clock
from cocotb.triggers import ClockCycles

@cocotb.test()
async def test_counts(dut):
    """Covers: R1"""
    cocotb.start_soon(Clock(dut.clk, 10, unit="ns").start())
    dut.ena.value = 1
    dut.rst_n.value = 0
    await ClockCycles(dut.clk, 10)
    dut.rst_n.value = 1
    await ClockCycles(dut.clk, 1)
'''

TIMER_SOURCE = '''\
import cocotb
from cocotb.triggers import Timer

@cocotb.test()
async def test_waits(dut):
    """Covers: R1"""
    await Timer(10, unit="ns")
'''


def test_package_does_not_import_microcotb() -> None:
    before = set(sys.modules)
    import siliconsmith.bringup as bringup

    assert "microcotb" not in sys.modules
    assert not any(name == "microcotb" or name.startswith("microcotb.") for name in sys.modules)
    text = (SRC / "bringup.py").read_text(encoding="utf-8")
    tree = ast.parse(text)
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            assert all(alias.name.split(".", 1)[0] != "microcotb" for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            assert node.module is None or not node.module.startswith("microcotb")
    assert bringup.MICROCOTB_LICENSE == "LGPL-2.1"
    assert not [n for n in set(sys.modules) - before if n.split(".", 1)[0] == "microcotb"]


def test_host_python_files_do_not_name_microcotb_as_an_import() -> None:
    for path in SRC.rglob("*.py"):
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                assert all(alias.name.split(".", 1)[0] != "microcotb" for alias in node.names), path
            elif isinstance(node, ast.ImportFrom) and node.module:
                assert not node.module.startswith("microcotb"), path


def test_timer_is_rejected() -> None:
    report = check_waits(TIMER_SOURCE, "test/test.py")
    assert report.error is None
    assert report.timer_tests and report.timer_tests[0].name == "test_waits"
    assert any("Timer" in w and "ClockCycles" in w for w in report.warnings)
    export = render_bringup_files(
        name="chip", author="Ada Lovelace", sources={"test/test.py": TIMER_SOURCE}
    )
    assert export.skipped == ("test/test.py",)
    assert export.adapted == ()
    assert any("Timer" in err for err in export.errors)
    body = export.files[f"{EXPORT_DIR}/test_chip.py"]
    assert "Replace this after" in body or "No ClockCycles tests" in body
    assert "await Timer" not in body


def test_clock_cycles_tests_are_adapted() -> None:
    export = render_bringup_files(
        name="chip", author="Ada Lovelace", sources={"test/test.py": CLOCK_SOURCE}
    )
    assert export.adapted == ("test/test.py",)
    assert export.skipped == ()
    assert export.errors == ()
    body = export.files[f"{EXPORT_DIR}/test_chip.py"]
    assert "import microcotb as cocotb" in body
    assert "from microcotb.clock import Clock" in body
    assert "from microcotb.triggers import ClockCycles" in body
    assert "import cocotb\n" not in body
    assert "from cocotb." not in body
    assert 'Clock(dut.clk, 10, "us")' in body
    assert "unit=" not in body
    assert "units=" not in body
    assert UNVERIFIED in body or "Unverified until run on hardware" in body


def test_exported_files_import_microcotb_unmodified() -> None:
    export = render_bringup_files(
        name="chip", author="Ada Lovelace", sources={"test/test.py": CLOCK_SOURCE}
    )
    req = export.files[f"{EXPORT_DIR}/requirements.txt"]
    assert f"microcotb=={MICROCOTB_VERSION}" in req
    assert "unmodified" in req.lower()
    assert MICROCOTB_LICENSE in req
    run = export.files[f"{EXPORT_DIR}/run.py"]
    assert "import microcotb as cocotb" in run
    tree = ast.parse(run)
    top_imports = [
        node
        for node in tree.body
        if isinstance(node, ast.Import | ast.ImportFrom)
        and not (isinstance(node, ast.ImportFrom) and node.module == "__future__")
    ]
    assert top_imports == []  # hardware imports stay inside main()
    readme = export.files[f"{EXPORT_DIR}/README.md"]
    assert UNVERIFIED in readme
    assert "never orders" in readme.lower() or "never pays" in readme.lower()
    assert export.as_dict()["unverified"] is True
    assert export.as_dict()["owner_step"] is True
    assert export.as_dict()["microcotb"]["import"] == "unmodified"


def test_adapt_rewrites_clock_forms() -> None:
    text = (
        "Clock(dut.clk, 10, unit='ns')\n"
        'Clock(dut.clk, 20, units="ns")\n'
        'Clock(sig, 5, "ms")\n'
        "import cocotb\n"
        "import cocotb as c\n"
        "from cocotb.triggers import ClockCycles\n"
    )
    got = adapt_for_microcotb(text)
    assert 'Clock(dut.clk, 10, "us")' in got
    assert 'Clock(dut.clk, 20, "us")' in got
    assert 'Clock(sig, 5, "us")' in got
    assert "import microcotb as cocotb" in got
    assert "import microcotb as c" in got
    assert "from microcotb.triggers import ClockCycles" in got
    assert "units=" not in got


def test_mixed_sources_skip_only_timer_files() -> None:
    export = render_bringup_files(
        name="chip",
        author="Ada Lovelace",
        sources={"test/good.py": CLOCK_SOURCE, "test/bad.py": TIMER_SOURCE},
    )
    assert export.adapted == ("test/good.py",)
    assert export.skipped == ("test/bad.py",)
    body = export.files[f"{EXPORT_DIR}/test_chip.py"]
    assert "from test/good.py" in body
    assert "await Timer" not in body
    assert "test/bad.py" in export.files[f"{EXPORT_DIR}/README.md"]


def test_conftest_and_non_python_are_not_read(tmp_path: Path) -> None:
    project, _ = create_project(tmp_path, "chip", "verilog", "Ada Lovelace", "A chip.")
    (project.dir / "test" / "conftest.py").write_text("raise RuntimeError('imported')\n")
    (project.dir / "test" / "notes.txt").write_text("not a test\n")
    export = render_project_bringup(project, "Ada Lovelace")
    assert "test/conftest.py" not in export.adapted
    assert "test/conftest.py" not in export.skipped
    assert "test/test.py" in export.adapted
    body = export.files[f"{EXPORT_DIR}/test_chip.py"]
    assert "import microcotb as cocotb" in body
    assert "RuntimeError" not in body


def test_syntax_error_is_skipped() -> None:
    export = render_bringup_files(
        name="chip", author="Ada Lovelace", sources={"test/x.py": "def (:\n"}
    )
    assert export.skipped == ("test/x.py",)
    assert export.errors


def test_cli_has_no_bringup_command() -> None:
    parser = build_parser()
    sub = next(a for a in parser._actions if isinstance(a, argparse._SubParsersAction))
    assert "bringup" not in sub.choices
    assert set(sub.choices) == {"server", "status", "approve", "install-skills", "export-tt"}


def test_check_waits_never_imports_the_file() -> None:
    source = "open('/no/such/file', 'w').write('x')\n" + TIMER_SOURCE
    report = check_waits(source, "test/boom.py")
    assert report.timer_tests
    assert "test_never_import" not in sys.modules


def test_third_party_licenses_record_microcotb() -> None:
    text = (ROOT / "THIRD_PARTY_LICENSES.md").read_text(encoding="utf-8")
    assert "microcotb" in text
    assert "LGPL-2.1" in text
    assert "does not import it" in text
    assert "0.7.6" in text
