# SPDX-FileCopyrightText: 2026 Adam Engelbrecht
# SPDX-License-Identifier: AGPL-3.0-or-later

"""Host-side LibreLane report parsers, on saved run fixtures (PLAN.md M2-2)."""

from __future__ import annotations

from conftest import REPO_ROOT

from siliconsmith.parsers import KINDS, parse_run
from siliconsmith.parsers.antenna import parse_antenna_rpt
from siliconsmith.parsers.drc import parse_klayout_xml, parse_magic_drc, parse_openroad_drc
from siliconsmith.parsers.lvs import parse_lvs_json, parse_lvs_text
from siliconsmith.parsers.timing import parse_sta_paths

FIXTURES = REPO_ROOT / "tests" / "fixtures" / "layout"


def load_run(name: str) -> dict[str, str]:
    root = FIXTURES / name
    files: dict[str, str] = {}
    for path in sorted(root.rglob("*")):
        if path.is_file():
            files[path.relative_to(root).as_posix()] = path.read_text()
    return files


def test_fixture_tree_looks_like_librelane() -> None:
    counter = load_run("counter")
    assert "final/metrics.json" in counter
    assert any(p.endswith("/max.rpt") and "stapostpnr" in p for p in counter)
    assert any(p.endswith("drc.magic.rpt") for p in counter)
    assert any(p.endswith("lvs.netgen.rpt") for p in counter)
    assert any(p.endswith("antenna.rpt") for p in counter)


def test_oversize_rtl_is_the_seeded_1x1_multiplier() -> None:
    src = (FIXTURES / "oversize" / "oversize.v").read_text()
    assert "reg [63:0] a" in src
    assert "reg [63:0] b" in src
    assert "a * b" in src
    assert "ui_in" in src
    assert "uo_out" in src
    assert "^" in src


def test_kinds_match_the_mcp_tool() -> None:
    assert KINDS == ("timing", "drc", "lvs", "antenna", "area", "power", "log")


# -- timing --------------------------------------------------------------------------------


def test_sta_paths_have_start_end_slack_corner() -> None:
    text = (FIXTURES / "violations/29-openroad-stapostpnr/max_ss_100C_1v60/max.rpt").read_text()
    paths = parse_sta_paths(text, corner="max_ss_100C_1v60", default_type="setup")
    assert len(paths) == 6
    worst = paths[0]
    assert worst["startpoint"] == "core.a_reg[0]/Q"
    assert worst["endpoint"] == "core.product_reg[0]/D"
    assert worst["slack"] == -1.20
    assert worst["corner"] == "max_ss_100C_1v60"
    assert worst["violated"] is True
    assert all(p["slack"] <= 0 for p in paths)


def test_timing_top_n_5_returns_the_worst_paths() -> None:
    report = parse_run(load_run("violations"), "timing", top_n=5)
    assert report.ok is False
    paths = report.details["paths"]
    assert len(paths) == 5
    slacks = [p["slack"] for p in paths]
    assert slacks == sorted(slacks)
    assert slacks[0] == -1.20
    assert slacks[-1] == -0.22
    for path in paths:
        assert {"startpoint", "endpoint", "slack", "corner"} <= set(path)
        assert path["corner"] == "max_ss_100C_1v60"
        assert path["violated"] is True
    assert any("core.a_reg[0]/Q" in line for line in report.summary_lines)


def test_counter_timing_is_a_pass() -> None:
    report = parse_run(load_run("counter"), "timing", top_n=5)
    assert report.ok is True
    assert report.details["violating"] == 0
    assert all(not p["violated"] for p in report.details["paths"])
    assert "nom_tt_025C_1v80" in {p["corner"] for p in report.details["paths"]}
    assert not report.next_hints


def test_timing_prefers_post_pnr_reports() -> None:
    files = {
        "10-openroad-sta/nom_tt_025C_1v80/max.rpt": (
            "Startpoint: early/Q\nEndpoint: late/D\n         -9.00   slack (VIOLATED)\n"
        ),
        "29-openroad-stapostpnr/nom_tt_025C_1v80/max.rpt": (
            "Startpoint: post/Q\nEndpoint: post/D\n          1.00   slack (MET)\n"
        ),
    }
    report = parse_run(files, "timing", top_n=5)
    assert report.details["paths"][0]["startpoint"] == "post/Q"
    assert report.ok is True


# -- DRC / LVS / antenna / power -----------------------------------------------------------


def test_magic_drc_parses_lu3_and_bboxes() -> None:
    text = (FIXTURES / "violations/31-magic-drc/reports/drc.magic.rpt").read_text()
    items = parse_magic_drc(text)
    rules = {i["rule"]: i for i in items}
    assert "LU.3" in rules or "3" in rules
    lu = next(i for i in items if "LU.3" in i["description"] or i["rule"] == "LU.3")
    assert lu["count"] == 2
    assert lu["locations"][0] == [5.045, 10.880, 5.235, 11.070]


def test_klayout_and_openroad_drc_parsers() -> None:
    xml = (FIXTURES / "violations/32-klayout-drc/reports/drc.klayout.xml").read_text()
    kitems = parse_klayout_xml(xml)
    assert kitems[0]["rule"] == "met1.short"
    assert kitems[0]["count"] == 2
    or_text = (
        FIXTURES / "violations/25-openroad-detailedrouting/reports/congestion.rpt"
    ).read_text()
    oitems = parse_openroad_drc(or_text)
    assert {i["rule"] for i in oitems} == {"Short", "Metal spacing"}


def test_drc_fail_is_not_a_pass_and_skipped_checker_is_named() -> None:
    report = parse_run(load_run("violations"), "drc", top_n=5)
    assert report.ok is False
    assert report.details["magic_count"] == 3
    assert report.details["klayout_count"] == 2
    assert report.details["skipped_checker"] is False
    assert any("LU.3" in line or "met1" in line.lower() for line in report.summary_lines)
    empty = parse_run({}, "drc")
    assert empty.ok is False
    assert empty.details["skipped_checker"] is True


def test_counter_drc_lvs_antenna_power_pass() -> None:
    files = load_run("counter")
    drc = parse_run(files, "drc")
    lvs = parse_run(files, "lvs")
    ant = parse_run(files, "antenna")
    power = parse_run(files, "power")
    assert drc.ok and lvs.ok and ant.ok and power.ok
    assert drc.details["magic_count"] == 0
    assert lvs.details["error_count"] == 0
    assert ant.details["count"] == 0
    assert power.details["total_w"] == 9.247e-05


def test_lvs_and_antenna_failures() -> None:
    files = load_run("violations")
    lvs = parse_run(files, "lvs")
    assert lvs.ok is False
    assert lvs.details["error_count"] == 2
    text = parse_lvs_text(files["33-netgen-lvs/reports/lvs.netgen.rpt"])
    assert text["ok"] is False
    stats = parse_lvs_json(files["33-netgen-lvs/reports/lvs.netgen.json"])
    assert stats["unmatched_nets"] == 1
    ant = parse_run(files, "antenna", top_n=5)
    assert ant.ok is False
    assert ant.details["count"] == 2
    items = parse_antenna_rpt(files["28-openroad-checkantennas/reports/antenna.rpt"])
    assert items[0]["net"] == "net162"
    assert items[0]["partial_to_required"] > items[1]["partial_to_required"]


# -- oversize / area / log -----------------------------------------------------------------


def test_oversize_utilization_failure_has_next_hints() -> None:
    files = load_run("oversize")
    area = parse_run(files, "area")
    log = parse_run(files, "log")
    assert area.ok is False
    assert area.details["gpl_0302"] is True
    assert area.details["utilization"] == 1.42
    assert area.details["verdict"] == "too_big"
    assert log.ok is False
    assert log.details["failed_step"] == "OpenROAD.GlobalPlacement"
    joined = " ".join(area.next_hints).lower()
    assert "tile" in joined
    assert "logic" in joined
    assert "pl_target_density_pct" in joined
    assert any("tile" in h.lower() for h in log.next_hints)
    assert any("logic" in h.lower() for h in log.next_hints)


def test_counter_area_is_comfortable() -> None:
    report = parse_run(load_run("counter"), "area")
    assert report.ok is True
    assert report.details["verdict"] == "ok"
    assert report.details["utilization"] == 0.42
    assert not report.next_hints
