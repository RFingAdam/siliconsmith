# SPDX-FileCopyrightText: 2026 Adam Engelbrecht
# SPDX-License-Identifier: AGPL-3.0-or-later

"""Parsing Yosys `mutate -list` lines and scoring kill rate (no Yosys needed)."""

from __future__ import annotations

import pytest

from siliconsmith.worker.mutate_parse import (
    MIN_SCORED,
    THRESHOLD,
    MutateParseError,
    clip_mutant,
    describe,
    kill_rate,
    parse_list,
    parse_mutate_line,
    survivors_for_result,
    tokenize,
    verdict_for,
)

LINE = (
    "mutate -mode invert -module counter -cell $and$counter.v:12$1 "
    "-port Y -portbit 0 -src counter.v:12"
)


def test_tokenize_keeps_quoted_and_braced_groups() -> None:
    assert tokenize('mutate -cell "$and$x.v:1$2" -src {foo.v:3}') == [
        "mutate",
        "-cell",
        "$and$x.v:1$2",
        "-src",
        "foo.v:3",
    ]


def test_a_typical_list_line_parses() -> None:
    item = parse_mutate_line(LINE)
    assert item["mode"] == "invert"
    assert item["module"] == "counter"
    assert item["cell"] == "$and$counter.v:12$1"
    assert item["port"] == "Y" and item["portbit"] == 0
    assert item["src"] == "counter.v:12"
    assert item["command"] == LINE


def test_yosys_list_lines_with_inv_and_src_ranges_parse() -> None:
    line = (
        "mutate -mode inv -module counter -cell $and$counter.v:12$1 "
        "-port Y -portbit 0 -wire count -wirebit 3 "
        "-src /work/build/.ss/abc/out/counter.v:12.1-12.20"
    )
    item = parse_mutate_line(line)
    assert item["mode"] == "inv"
    assert item["wire"] == "count" and item["wirebit"] == 3
    assert item["src"].endswith("counter.v:12.1-12.20")
    const1 = (
        "mutate -mode const1 -module counter -cell $dff$counter.v:8$2 "
        "-port D -portbit 0 -src counter.v:8.4"
    )
    assert parse_mutate_line(const1)["mode"] == "const1"


@pytest.mark.parametrize(
    "bad",
    [
        "",
        "read_verilog foo.v",
        "mutate -mode invert -module x; rm -rf /",
        "mutate -mode invert -module x `id`",
        "mutate -mode invert",
        "mutate -mode 1bad -module counter",
        "mutate -mode invert -module 9counter",
        "mutate -unknown x -mode invert -module counter",
        "mutate -mode invert -module counter -portbit zz",
        'mutate -cell "unterminated',
        "mutate -mode invert -module counter -src /etc/passwd",
    ],
)
def test_junk_lines_are_refused(bad: str) -> None:
    with pytest.raises(MutateParseError):
        parse_mutate_line(bad)


def test_parse_list_drops_junk_and_duplicates() -> None:
    text = "\n".join(
        [
            "# a comment",
            LINE,
            LINE,  # duplicate
            "not a mutate command",
            "mutate -mode const -module counter -wire uo_out -wirebit 3 -src counter.v:20",
            "",
        ]
    )
    found = parse_list(text)
    assert len(found) == 2
    assert found[0]["mode"] == "invert" and found[1]["mode"] == "const"


def test_describe_names_the_port_and_source() -> None:
    item = parse_mutate_line(LINE)
    assert describe(item) == "invert Y[0] at counter.v:12"


def test_kill_rate_and_verdict() -> None:
    assert kill_rate(0, 0) is None
    assert kill_rate(7, 3) == pytest.approx(0.7)
    assert verdict_for(0, 0) == "too_few"
    assert verdict_for(MIN_SCORED - 1, 0) == "too_few"
    assert verdict_for(7, 3) == "strong"  # exactly the threshold
    assert verdict_for(6, 4) == "weak"
    assert 6 / 10 < THRESHOLD <= 7 / 10


def test_clip_mutant_and_survivors_are_capped() -> None:
    item = parse_mutate_line(LINE)
    clipped = clip_mutant(item)
    assert clipped["mode"] == "invert" and clipped["src"] == "counter.v:12"
    assert "Y[0]" in clipped["description"]
    many = [item] * 20
    assert len(survivors_for_result(many)) == 12
