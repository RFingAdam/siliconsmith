# SPDX-FileCopyrightText: 2026 Adam Engelbrecht
# SPDX-License-Identifier: AGPL-3.0-or-later

"""`equiv_elab`: does Verilator's elaboration hold every block that Yosys elaborates?

Small hand-written RTLIL texts and trees in the shape of the real ones (a Yosys process is
preceded by attribute lines, one of them `src`; Verilator's nodes have a `type`, a `loc` of the
form `<file letter>,<line>:<col>,<line>:<col>`, and for an ALWAYS a `keyword`).
"""

from __future__ import annotations

from typing import Any

import pytest

from siliconsmith.worker import equiv_elab as ee
from siliconsmith.worker import equiv_tree as et

META = {"files": {"e": {"filename": "core.v"}, "f": {"filename": "project.v"}}}


def il(*sources: str) -> str:
    """RTLIL with one process per `src` value."""
    body = "".join(
        f'  attribute \\src "{s}"\n  process $proc$x{i}\n    assign \\a \\b\n  end\n'
        for i, s in enumerate(sources)
    )
    return f'module \\top\n  attribute \\src "core.v:1.1-9.9"\n  wire \\a\n{body}end\n'


def tree(*nodes: dict[str, Any]) -> dict[str, Any]:
    return {"type": "NETLIST", "modulesp": list(nodes)}


def block(line: int, col: int, keyword: str = "always", file: str = "e") -> dict[str, Any]:
    return {"type": "ALWAYS", "keyword": keyword, "loc": f"{file},{line}:{col},{line}:{col + 6}"}


def call(
    line: int, col: int, name: str = "f", dotted: str = "", kind: str = "FUNCREF", file: str = "e"
) -> dict[str, Any]:
    node = {"type": kind, "name": name, "loc": f"{file},{line}:{col},{line}:{col + 1}"}
    return node | ({"dotted": dotted} if dotted else {})


# -- processes -----------------------------------------------------------------------------------


def test_processes_reads_the_src_of_every_process() -> None:
    assert ee.processes(il("core.v:3.3-5.6", "project.v:11.16-11.21")) == [
        ee.Process("core.v", 3, 3, 5, 6),
        ee.Process("project.v", 11, 16, 11, 21),
    ]


def test_all_attribute_lines_before_a_process_belong_to_it() -> None:
    text = (
        'module \\m\n  attribute \\nosync 1\n  attribute \\src "core.v:4.3-4.9"\n'
        "  attribute \\keep 1\n  process $p\n  end\n"
        '  attribute \\src "core.v:9.9-9.12"\n  wire \\w\n'  # a wire's src is not a process's
        "  process $q\n  end\nend\n"
    )
    with pytest.raises(ee.ElabError):  # $q follows a wire: its attributes do not carry over
        ee.processes(text)
    assert ee.processes(text.split("  process $q")[0]) == [ee.Process("core.v", 4, 3, 4, 9)]


def test_a_src_with_several_parts_gives_every_part() -> None:
    assert ee.processes(il("core.v:3.3-3.9|project.v:5.1-5.4")) == [
        ee.Process("core.v", 3, 3, 3, 9),
        ee.Process("project.v", 5, 1, 5, 4),
    ]


@pytest.mark.parametrize(
    "text",
    [
        "module \\m\n  process $p\n  end\nend\n",  # no src at all
        'module \\m\n  attribute \\src "garbage"\n  process $p\n  end\nend\n',
        'module \\m\n  attribute \\src "core.v:3.3-3.9|junk"\n  process $p\n  end\nend\n',
    ],
)
def test_a_process_without_a_readable_src_fails_closed(text: str) -> None:
    with pytest.raises(ee.ElabError):
        ee.processes(text)


def test_an_rtlil_without_a_process_has_no_places() -> None:
    assert ee.processes("module \\m\n  wire \\a\nend\n") == []


# -- the anchor rule -----------------------------------------------------------------------------


def test_always_and_always_ff_are_anchored_at_the_keyword() -> None:
    text = (
        "module m;\n  always @(posedge clk) q <= d;\n  always_ff @(posedge clk) r <= d;\nendmodule"
    )
    assert ee.anchor(text, 2, 3) == ee.Anchor("always", "always", 2, 3)
    assert ee.anchor(text, 3, 3) == ee.Anchor("always", "always_ff", 3, 3)


@pytest.mark.parametrize("word", ["always_comb", "always_latch"])
def test_always_comb_and_latch_are_anchored_just_after_the_keyword(word: str) -> None:
    text = f"module m;\n  {word} s = sq(a);\nendmodule"
    after = 3 + len(word)  # Yosys: the zero-width spot right after the keyword
    assert ee.anchor(text, 2, after) == ee.Anchor("always", word, 2, 3)


def test_initial_is_skipped_and_a_call_is_anchored_at_its_name() -> None:
    text = "module m;\n  initial x = 0;\n  assign z = top_f(a);\nendmodule"
    assert ee.anchor(text, 2, 10) == ee.Anchor("skip", "initial", 2, 3)
    assert ee.anchor(text, 3, 14) == ee.Anchor("call", "top_f", 3, 14)


def test_a_declared_name_with_a_value_is_a_declaration_and_its_calls_are_listed() -> None:
    text = (
        "module m;\n  reg [7:0] x = f(a) + g (b), y = h(c);\n  reg \\$e  = 0;\n"
        "  wire w = $clog2(3);\nendmodule"
    )
    found = ee.anchor(text, 2, 13)
    assert found == ee.Anchor("decl", "x", 2, 13)
    assert [(c.word, c.line, c.col) for c in ee.initializer_calls(text, found)] == [
        ("f", 2, 17),
        ("g", 2, 24),
    ]
    assert ee.anchor(text, 3, 7) == ee.Anchor("decl", "\\$e", 3, 7)
    assert ee.initializer_calls(text, ee.Anchor("decl", "\\$e", 3, 7)) == []
    assert ee.anchor(text, 4, 8) == ee.Anchor("decl", "w", 4, 8)
    assert ee.initializer_calls(text, ee.Anchor("decl", "w", 4, 8)) == []  # a system function


def test_a_comparison_after_a_name_is_not_a_declaration() -> None:
    assert ee.anchor("assign z = f(a) == 1;", 1, 12) == ee.Anchor("call", "f", 1, 12)


def test_an_escaped_identifier_is_a_call_and_is_found_from_both_sides() -> None:
    text = "assign z = \\my.f (a);"
    assert ee.anchor(text, 1, 12) == ee.Anchor("call", "\\my.f", 1, 12)
    assert ee.anchor(text, 1, 17) == ee.Anchor("call", "\\my.f", 1, 12)


def test_a_tab_counts_as_one_column() -> None:
    text = "module m;\n\talways @* y = ~a;\n\tassign z = f(a);\nendmodule"
    assert ee.anchor(text, 2, 2) == ee.Anchor("always", "always", 2, 2)
    assert ee.anchor(text, 3, 13) == ee.Anchor("call", "f", 3, 13)


@pytest.mark.parametrize(("line", "col"), [(2, 1), (2, 2), (9, 1), (0, 1), (2, 0), (2, 40)])
def test_a_position_with_no_identifier_is_unplaceable(line: int, col: int) -> None:
    assert ee.anchor("module m;\n  (a + b);\nendmodule", line, col) is None


def test_a_position_in_the_middle_of_a_word_is_not_the_start_of_it() -> None:
    text = "assign z = abc(a);"
    assert ee.anchor(text, 1, 12) == ee.Anchor("call", "abc", 1, 12)
    assert ee.anchor(text, 1, 13) is None
    assert ee.anchor(text, 1, 14) is None


# -- unmatched -----------------------------------------------------------------------------------

CORE = (
    "module m;\n  always @* begin y = a; end\n  assign z = f(a);\n  always_comb q = a;\nendmodule\n"
)
CLEAN = {"core.v": CORE, "project.v": "module p;\nendmodule\n"}
HAVE = tree(block(2, 3), call(3, 14), block(4, 3, "always_comb"))
ALL = il("core.v:2.3-2.28", "core.v:3.14-3.15", "core.v:4.14-4.14")


def test_everything_matched_is_none() -> None:
    assert ee.unmatched(HAVE, META, ALL, CLEAN) is None


def test_an_unrelated_extra_node_or_no_process_is_none() -> None:
    assert ee.unmatched(tree(), META, il(), CLEAN) is None
    assert ee.unmatched(tree(block(2, 3), block(8, 3)), META, il("core.v:2.3-2.9"), CLEAN) is None


def test_a_declaration_with_a_value_needs_the_calls_in_it() -> None:
    text = {"core.v": "module m;\n  reg [7:0] x = f(a);\n  reg y = 0;\nendmodule\n"}
    rtlil = il("core.v:2.13-2.24", "core.v:3.7-3.12")
    assert ee.unmatched(tree(call(2, 17)), META, rtlil, text) is None
    got = ee.unmatched(tree(), META, rtlil, text)
    assert got is not None and "the call of `f` at core.v, line 2" in got


def test_initial_blocks_need_nothing() -> None:
    text = {"core.v": "module m;\n  initial x = 0;\nendmodule\n"}
    assert ee.unmatched(tree(), META, il("core.v:2.10-2.10"), text) is None


def test_a_missing_always_is_named_with_file_and_line() -> None:
    got = ee.unmatched(tree(call(3, 14), block(4, 3, "always_comb")), META, ALL, CLEAN)
    assert got is not None
    assert "Yosys keeps the always block at core.v, line 2" in got
    assert "1/0" in got and "Give the constant a defined value" in got


def test_a_one_assignment_block_that_verilator_lacks_is_a_difference() -> None:
    # no excuse for a plain block: `{t, y} = {cnt, t}` reads t before it writes it, and the
    # positions are the only thing that shows the block is missing (Verilator runs with -fno-dfg,
    # so it keeps such a block at its keyword)
    text = {
        "core.v": "module m;\n  always @(*) {t, y} = {cnt, t};\n  always @* y = 8'd0;\nendmodule\n"
    }
    for src in ("core.v:2.3-2.37", "core.v:3.3-3.21"):
        got = ee.unmatched(tree(), META, il(src), text)
        assert got is not None and "always block at core.v" in got


def test_an_always_comb_in_a_branch_only_yosys_keeps_is_found() -> None:
    text = {"core.v": "module m;\n  always_comb\\y = \\; ^ t;\nendmodule\n"}
    got = ee.unmatched(tree(), META, il("core.v:2.14-2.14"), text)
    assert got is not None and "always block at core.v, line 2" in got


def test_an_escaped_name_after_always_comb_is_not_a_declaration() -> None:
    text = "module m;\n  always_comb\\y = \\; ^ t;\nendmodule"
    assert ee.anchor(text, 2, 14, zero_width=True) == ee.Anchor("always", "always_comb", 2, 3)
    assert ee.anchor(text, 2, 14) == ee.Anchor("decl", "\\y", 2, 14)  # a real declaration


def test_a_declaration_value_scan_does_not_stop_inside_an_escaped_name() -> None:
    text = "module m;\n  wire \\;  = f(a);\nendmodule"
    found = ee.anchor(text, 2, 8)
    assert found == ee.Anchor("decl", "\\;", 2, 8)
    assert [c.word for c in ee.initializer_calls(text, found)] == ["f"]


def test_a_package_scoped_call_is_anchored_at_the_function_name() -> None:
    text = "module m;\n  assign z = pkg::mix(a, b);\nendmodule"
    assert ee.anchor(text, 2, 14) == ee.Anchor("call", "mix", 2, 19)


def test_an_array_element_is_anchored_as_an_array_and_needs_its_calls() -> None:
    # Yosys turns `assign q = taps[i];` into a process of its own, at the array name
    text = "module m;\n  assign q = taps [i];\nendmodule"
    assert ee.anchor(text, 2, 14) == ee.Anchor("array", "taps", 2, 14)
    assert ee.unmatched(tree(), META, il("core.v:2.14-2.22"), {"core.v": text}) is None
    text = "module m;\n  assign m[f(i)] = g(a);\nendmodule"
    found = ee.anchor(text, 2, 10)
    assert found == ee.Anchor("array", "m", 2, 10)
    calls = ee.initializer_calls(text, found)
    assert [(c.word, c.line, c.col) for c in calls] == [("f", 2, 12), ("g", 2, 20)]
    rtlil = il("core.v:2.10-2.24")
    assert ee.unmatched(tree(call(2, 12), call(2, 20)), META, rtlil, {"core.v": text}) is None
    got = ee.unmatched(tree(call(2, 12)), META, rtlil, {"core.v": text})
    assert got is not None and "call of `g` at core.v, line 2" in got


PORTS = "module m;\n  sub u (.a(x),\n    .q(arr[0]),\n    .r(f(b)));\nendmodule"


def test_a_port_connection_is_anchored_at_its_name_from_the_blanks_before_it() -> None:
    assert ee.anchor(PORTS, 3, 4) == ee.Anchor("port", "q", 3, 6)  # on the blanks before `.q(`
    assert ee.anchor(PORTS, 3, 5) == ee.Anchor("port", "q", 3, 6)  # on the dot
    assert ee.anchor(PORTS, 2, 40) == ee.Anchor("port", "q", 3, 6)  # past the end of the row
    assert ee.anchor(PORTS, 2, 10) == ee.Anchor("port", "a", 2, 11)  # right after `(`
    # Only after `(` or `,`: anything else before the dot is not a port connection.
    assert ee.anchor("x = (a)  .q(b);", 1, 8) is None


def test_the_calls_of_a_port_connection_must_be_in_the_tree() -> None:
    rtlil = il("core.v:4.4-4.13")
    found = ee.anchor(PORTS, 4, 4)
    assert found == ee.Anchor("port", "r", 4, 6)
    assert [(c.word, c.line, c.col) for c in ee.initializer_calls(PORTS, found)] == [("f", 4, 8)]
    assert ee.unmatched(tree(call(4, 8)), META, rtlil, {"core.v": PORTS}) is None
    got = ee.unmatched(tree(), META, rtlil, {"core.v": PORTS})
    assert got is not None and "call of `f` at core.v, line 4" in got
    assert "EN && f(a)" in got and "generate" in got  # the dead-call advice


def test_a_call_or_a_value_split_over_lines_is_read_past_the_line_end() -> None:
    text = (
        "module m;\n  assign y = rd\n    (ui_in);\n  assign z = g\n    .f(a);\n"
        "  wire w\n    = h(a);\nendmodule"
    )
    assert ee.anchor(text, 2, 14) == ee.Anchor("call", "rd", 2, 14)
    assert ee.anchor(text, 4, 14) == ee.Anchor("call", "g", 4, 14)  # and the dotted rule refuses it
    found = ee.anchor(text, 6, 8)
    assert found == ee.Anchor("decl", "w", 6, 8)
    assert [(c.word, c.line, c.col) for c in ee.initializer_calls(text, found)] == [("h", 7, 7)]


def test_the_value_scan_counts_brackets() -> None:
    text = "module m;\n  wire [7:0] x = f(a, g(b)), y = h(c);\n  sub u (.q(k(d)));\nendmodule"
    found = ee.anchor(text, 2, 14)
    assert found == ee.Anchor("decl", "x", 2, 14)
    # the `,` inside f(...) does not end the value, the one after it does: not `h`
    assert [(c.word, c.col) for c in ee.initializer_calls(text, found)] == [("f", 18), ("g", 23)]
    port = ee.anchor(text, 3, 10)
    assert port == ee.Anchor("port", "q", 3, 11)
    # the `)` that closes the port list ends the value
    assert [(c.word, c.col) for c in ee.initializer_calls(text, port)] == [("k", 13)]


def test_an_escaped_name_in_a_value_is_a_name_not_a_call() -> None:
    text = "module m;\n  wire w = \\my(a) + f(b), v = g(c);\nendmodule"
    found = ee.anchor(text, 2, 8)
    assert found == ee.Anchor("decl", "w", 2, 8)
    assert [(c.word, c.col) for c in ee.initializer_calls(text, found)] == [("f", 21)]


def test_a_call_of_an_escaped_name_in_a_value_is_listed() -> None:
    """`\\f (a)`: an escaped name ends at the blank, and the `(` after it opens a call, which
    Verilator must keep like any other call in the value."""
    text = "module m;\n  wire w = \\f (a) + g(b), v = \\h  (c);\nendmodule"
    found = ee.anchor(text, 2, 8)
    assert found == ee.Anchor("decl", "w", 2, 8)
    calls = ee.initializer_calls(text, found)
    assert [(c.word, c.line, c.col) for c in calls] == [("\\f", 2, 12), ("g", 2, 21)]


def test_a_hierarchical_call_is_still_a_call_for_the_position_check() -> None:
    text = "module m;\n  assign z = g.f(a);\nendmodule"
    assert ee.anchor(text, 2, 14) == ee.Anchor("call", "g", 2, 14)


def test_a_missing_call_is_named() -> None:
    got = ee.unmatched(tree(block(2, 3), block(4, 3, "always_comb")), META, ALL, CLEAN)
    assert got is not None and "the call of `f` at core.v, line 3" in got


def test_the_keyword_must_be_the_same() -> None:
    wrong = tree(block(2, 3), call(3, 14), block(4, 3, "always"))  # not always_comb
    got = ee.unmatched(wrong, META, ALL, CLEAN)
    assert got is not None and "core.v, line 4" in got


def test_a_call_node_at_another_column_does_not_match() -> None:
    got = ee.unmatched(tree(block(2, 3), call(3, 15), block(4, 3, "always_comb")), META, ALL, CLEAN)
    assert got is not None and "call of `f`" in got


def test_a_task_call_matches_a_call_process() -> None:
    have = tree(block(2, 3), call(3, 14, kind="TASKREF"), block(4, 3, "always_comb"))
    assert ee.unmatched(have, META, ALL, CLEAN) is None


def test_a_node_of_the_wrong_file_does_not_match() -> None:
    have = tree(block(2, 3, file="f"), call(3, 14), block(4, 3, "always_comb"))
    got = ee.unmatched(have, META, ALL, CLEAN)
    assert got is not None and "core.v, line 2" in got


def test_a_dotted_call_is_refused_even_when_everything_else_matches() -> None:
    have = tree(block(2, 3), call(3, 14, "f", "g"), block(4, 3, "always_comb"))
    got = ee.unmatched(have, META, ALL, CLEAN)
    assert got is not None and "hierarchical name (`g.f`, core.v, line 3)" in got


def test_a_dotted_call_in_a_file_that_is_not_ours_is_not_judged() -> None:
    have = tree(
        block(2, 3), call(3, 14), block(4, 3, "always_comb"), call(1, 1, "s", "std", file="z")
    )
    assert (
        ee.unmatched(have, {"files": {**META["files"], "z": {"filename": "std.sv"}}}, ALL, CLEAN)
        is None
    )


def test_a_position_that_cannot_be_placed_fails_closed() -> None:
    got = ee.unmatched(HAVE, META, il("core.v:1.1-1.5"), CLEAN)  # `module`: no known kind
    assert got is not None and "cannot place a block that Yosys keeps (core.v, line 1)" in got
    got = ee.unmatched(HAVE, META, il("core.v:2.1-2.2"), CLEAN)  # blanks only
    assert got is not None and "cannot place a block that Yosys keeps (core.v, line 2)" in got


def test_a_process_of_another_file_fails_closed() -> None:
    got = ee.unmatched(HAVE, META, il("elsewhere.v:2.3-2.9"), CLEAN)
    assert got is not None and "cannot place a block that Yosys keeps (elsewhere.v, line 2)" in got


def test_the_first_problem_by_file_order_then_line_is_reported() -> None:
    clean = {"project.v": "module p;\n  always @* y = a;\nendmodule\n", "core.v": CORE}
    rtlil = il("core.v:2.3-2.9", "project.v:2.3-2.9", "core.v:3.14-3.15")
    got = ee.unmatched(tree(), META, rtlil, clean)  # nothing in the tree
    assert got is not None and "project.v, line 2" in got  # project.v comes first in `clean`
    got = ee.unmatched(tree(block(2, 3, file="f")), META, rtlil, clean)
    assert got is not None and "core.v, line 2" in got  # then core.v by line


def test_an_unreadable_input_raises() -> None:
    with pytest.raises(ee.ElabError):
        ee.unmatched(HAVE, META, "module \\m\n  process $p\n  end\nend\n", CLEAN)
    with pytest.raises(et.TreeError):
        ee.unmatched([], META, ALL, CLEAN)
    with pytest.raises(et.TreeError):
        ee.unmatched(HAVE, {}, ALL, CLEAN)


def test_a_positional_port_to_an_array_element_is_a_port() -> None:
    """#69: `sub u (arr[0]);` — Yosys lands on the blanks before `arr[`."""
    text = "module m;\n  sub u (arr[0],\n    b[1]);\nendmodule"
    assert ee.anchor(text, 2, 10) == ee.Anchor("port", "arr", 2, 10)
    assert ee.anchor(text, 3, 4) == ee.Anchor("port", "b", 3, 5)


def test_a_positional_concat_is_not_a_port() -> None:
    """#69 neighbour: `sub u ({arr[0]});` cannot be placed (Yosys cannot name the connection)."""
    text = "module m;\n  sub u ({arr[0]});\nendmodule"
    # col 10 is `{` (`  sub u ({arr[0]});`)
    assert ee.anchor(text, 2, 10) is None
    # `{hi, lo}` is the same: the `{` is not a port name
    assert ee.anchor("module m;\n  sub u ({hi, lo});\nendmodule", 2, 10) is None
    # `assign {arr[0][0], arr[0][7:1]} = d;` is an `other` (posarrx): not a known kind
    assign = "module m;\n  assign {arr[0][0], arr[0][7:1]} = d;\nendmodule"
    assert ee.anchor(assign, 2, 3) == ee.Anchor("other", "assign", 2, 3)


def test_a_dead_call_inside_an_always_is_skipped() -> None:
    """#69: Yosys emits a process for a dead call inside an always Verilator keeps; skip it."""
    text = {
        "core.v": (
            "module m;\n  always @* begin\n    y = EN ? f(a) : a;\n  end\n"
            "  assign z = g(a);\nendmodule\n"
        )
    }
    rtlil = il("core.v:3.13-3.16", "core.v:5.14-5.17")
    have = tree(block(2, 3), call(5, 14, "g"))
    assert ee.unmatched(have, META, rtlil, text) is None
    got = ee.unmatched(tree(block(2, 3)), META, rtlil, text)
    assert got is not None and "call of `g`" in got


def test_a_dead_call_outside_an_always_is_still_refused() -> None:
    text = {"core.v": "module m;\n  assign z = EN ? f(a) : a;\nendmodule\n"}
    got = ee.unmatched(tree(), META, il("core.v:2.18-2.21"), text)
    assert got is not None and "call of `f`" in got


def test_parameters_reads_src_and_bits() -> None:
    rtlil = (
        'module \\top\n  attribute \\src "core.v:4.3-4.20"\n'
        "  parameter \\WIDTH 32'00000000000000000000000000001000\n"
        '  attribute \\src "core.v:5.3-5.20"\n'
        "  parameter \\K 4'1010\nend\n"
    )
    got = ee.parameters(rtlil)
    assert got == [
        ee.YosysParam("core.v", 4, "WIDTH", 8, 32),
        ee.YosysParam("core.v", 5, "K", 10, 4),
    ]


def test_an_unreadable_parameter_fails_closed() -> None:
    """An empty dump is unreadable. A parameter with no `src` is a Yosys copy (instance-array
    default) and is skipped, not a refusal of a legal design."""
    with pytest.raises(ee.ElabError):
        ee.parameters("")
    mixed = (
        "module \\m\n  parameter \\INV 1'0\n"
        '  attribute \\src "core.v:4.3-4.20"\n'
        "  parameter \\WIDTH 32'00000000000000000000000000001000\nend\n"
    )
    assert ee.parameters(mixed) == [ee.YosysParam("core.v", 4, "WIDTH", 8, 32)]


def test_yosys_vs_simulator_disagreement_names_the_parameter() -> None:
    rtlil = 'module \\top\n  attribute \\src "core.v:6.3-6.20"\n  parameter \\M 8\'11111111\nend\n'
    sim: et.ParamValues = {("core.v", 6, "M"): [(("tt_um_core", "core"), 0)]}
    got = ee.disagreement(rtlil, sim, ["core.v"])
    assert got is not None and "parameter `M`" in got
    assert "value 0 in a simulator (Icarus) but 255 in Yosys" in got
    agree: et.ParamValues = {("core.v", 6, "M"): [(("tt_um_core", "core"), 255)]}
    assert ee.disagreement(rtlil, agree, ["core.v"]) is None


def test_a_signed_rtlil_constant_is_read() -> None:
    rtlil = 'module \\top\n  attribute \\src "core.v:4.3-4.20"\n  parameter \\N 4\'s1000\nend\n'
    got = ee.parameters(rtlil)
    assert got == [ee.YosysParam("core.v", 4, "N", 8, 4)]


def test_an_integer_minus_one_matches_the_simulator() -> None:
    """`localparam integer M = -1`: Icarus's signed -1 is 32 ones in Yosys."""
    rtlil = (
        'module \\top\n  attribute \\src "core.v:6.3-6.40"\n'
        "  parameter \\M 32'" + "1" * 32 + "\nend\n"
    )
    sim: et.ParamValues = {("core.v", 6, "M"): [(("tt_um_core", "core"), -1)]}
    assert ee.disagreement(rtlil, sim, ["core.v"]) is None
    shapes: et.ParamShapes = {("core.v", 6, "M"): [(("tt_um_core", "core"), (32, True))]}
    assert ee.shape_disagreement(rtlil, shapes, ["core.v"]) is None


def test_yosys_xz_in_a_parameter_is_refused() -> None:
    rtlil = 'module \\top\n  attribute \\src "core.v:6.3-6.20"\n  parameter \\Q 4\'xx01\nend\n'
    sim: et.ParamValues = {("core.v", 6, "Q"): [(("tt_um_core", "core"), 0)]}
    got = ee.disagreement(rtlil, sim, ["core.v"])
    assert got is not None and "parameter `Q`" in got and "x or z bit" in got


def test_yosys_vs_simulator_width_disagreement_names_the_parameter() -> None:
    """wcat: the numbers agree (255) and Icarus is 9 bits where Yosys keeps 8."""
    rtlil = (
        'module \\top\n  attribute \\src "core.v:14.3-14.20"\n  parameter \\M 8\'11111111\nend\n'
    )
    sim: et.ParamValues = {("core.v", 14, "M"): [(("tt_um_core", "core"), 255)]}
    shapes: et.ParamShapes = {("core.v", 14, "M"): [(("tt_um_core", "core"), (9, False))]}
    assert ee.disagreement(rtlil, sim, ["core.v"]) is None
    got = ee.shape_disagreement(rtlil, shapes, ["core.v"])
    assert got is not None and "parameter `M`" in got
    assert "9 bits in a simulator (Icarus) and 8 bits in Yosys" in got
    same: et.ParamShapes = {("core.v", 14, "M"): [(("tt_um_core", "core"), (8, False))]}
    assert ee.shape_disagreement(rtlil, same, ["core.v"]) is None


def test_a_32_bit_yosys_width_that_icarus_makes_wider_passes() -> None:
    """wint: Yosys and Verilator keep 32 bits; Icarus is 33. Taught code, used as a number."""
    rtlil = (
        'module \\top\n  attribute \\src "core.v:8.3-8.20"\n'
        "  parameter \\W 32'" + "0" * 31 + "1\nend\n"
    )
    shapes: et.ParamShapes = {("core.v", 8, "W"): [(("tt_um_core", "core"), (33, True))]}
    assert ee.shape_disagreement(rtlil, shapes, ["core.v"]) is None


def test_typeparam_value_differs_from_the_simulator() -> None:
    """Round 27 typeparam: Yosys 0.62 folds `localparam byte_t K = LAST + 4'd1` at 4 bits (0)."""
    rtlil = 'module \\top\n  attribute \\src "core.v:18.3-18.40"\n  parameter \\K 4\'0000\nend\n'
    sim: et.ParamValues = {("core.v", 18, "K"): [(("tt_um_core", "core"), 16)]}
    got = ee.disagreement(rtlil, sim, ["core.v"])
    assert got is not None and "parameter `K`" in got
    assert "value 16 in a simulator (Icarus) but 0 in Yosys" in got


def test_clogarg_values_and_widths_that_agree_pass() -> None:
    """clogarg / enumcast / clogrange: Yosys and Icarus agree, so the comparison lets them
    through."""
    rtlil = (
        'module \\top\n  attribute \\src "core.v:12.3-12.40"\n'
        "  parameter \\AW 32'" + "0" * 28 + "0100\nend\n"
    )
    sim: et.ParamValues = {("core.v", 12, "AW"): [(("tt_um_core", "core"), 4)]}
    shapes: et.ParamShapes = {("core.v", 12, "AW"): [(("tt_um_core", "core"), (32, True))]}
    assert ee.disagreement(rtlil, sim, ["core.v"]) is None
    assert ee.shape_disagreement(rtlil, shapes, ["core.v"]) is None


def test_an_empty_dump_fails_closed_for_width_too() -> None:
    with pytest.raises(ee.ElabError):
        ee.shape_disagreement("", {}, ["core.v"])
