---
name: chip-design-loop
description: Use this first, whenever you are asked to design a small digital chip (or any block of one) with the Siliconsmith tools.
---

# The chip design loop

The loop is: spec, then tests, then the design, then check and simulate on two simulators, then synthesize into real gates, then simulate those gates, then prove the gates match the RTL, then check that the tests catch injected faults, then report. It uses only this server's tools. A passing run means the design does what the tests say in simulation. It does not mean working silicon.

Rules that always apply:

- Write the spec and the tests before the design. Every requirement needs a test with `Covers: R<n>`.
- Read `explain('cocotb2-tests')` before writing tests and the style skill for your front-end (`amaranth-style`, `myhdl-style`) before the design.
- Never edit a test to make a wrong design pass, and never weaken a requirement silently.
- Stop after 8 `run_tests` tries per simulator on the same failure and report. If a requirement is unclear, ask the user; in a headless run, write your assumption to `open_questions` with `write_spec` and continue.
- Approving the spec is the owner's step, never yours.
- Use only this server's tools. Passing simulation is not working silicon.
- If the user asks for analog, RF, a radio, or a Bluetooth chip, read `explain('analog-reality')`. Analog/RF is a real track with GitHub issues, not "docs only."

## The steps

1. `create_project` once (name first; every later tool takes that name). Pick amaranth, myhdl or verilog.
2. `write_spec`: write `spec.yaml` first (`clock_hz`, optional `tiles` leave at `"1x1"` — a bigger tile costs money, so ask first), pin meanings and requirements R1, R2, ... in the user's words. Replace the placeholder spec.
3. `write_test`: write the cocotb tests before the design. Every docstring says `Covers: R1` (or `Covers: R1, R2`). Every requirement needs a test.
4. `write_rtl`: write the core module named after the project. Whole files only, never diffs.
5. `emit_verilog`: turns the design into Verilog and lints it. Fix every finding before simulating. A latch or a multiply driven signal is an error.
6. `run_tests` with `simulator="icarus"`, then `simulator="verilator"`. Both must pass; they disagree sometimes, and that is a real finding.
7. `synthesize`, once both simulators pass: real sky130 gates, cells, area and tile fill (see "What synthesis proves").
8. `run_tests(simulator="icarus", gl=true)`: the same tests on the real gates. It synthesizes by itself.
9. `check_equivalence`: proves the gates do the same as your RTL (see "What equivalence proves").
10. `check_mutation`: injects faults and reports whether your tests catch them (see "What the weak-test check proves").
11. `status`: which checks pass for the current files; writes `docs/verification.md` for the owner.

## Export (optional)

After the checks pass, `export_tt` writes a Tiny Tapeout folder at `export/tt/` (fixed path, no `repo_dir`). `info.yaml` and `docs/info.md` come from `spec.yaml`. For Amaranth and MyHDL, call `emit_verilog` first so `src/<name>.v` exists. This does not order, submit or pay. Layout in this MCP is not built yet. The owner pushes and submits by hand.

## What synthesis proves

`synthesize` runs the same checks as `emit_verilog` (a lint problem stops it, with file and line), then Yosys builds the design out of sky130 standard cells, the way Tiny Tapeout's own flow does.

A pass means: the design turns into gates with no combinational loop, no signal driven twice, no undriven output, and no cell that Tiny Tapeout's flow forbids. It also tells you how many cells (flip-flops and logic) and how many um2 the design needs, and the utilization: how much of the tile's usable area those cells would fill.

Utilization is an estimate. Layout (a later milestone) gives the real number. Above 90% placement may struggle; above 100% the design will not fit. It does not prove the gates behave like your RTL (gate-level simulation and the equivalence check do that) and it says nothing about timing yet.

A latch you wrote on purpose (`always_latch`) passes with a warning. An accidental latch (an incomplete `if` in combinational logic) is a lint error with file and line; for MyHDL the message also names your `hdl/` function and line. Call `synthesize` again after every design change; `status` shows Synthesis as stale when the design, the clock or the tile changed.

## What gate-level simulation proves

`run_tests(simulator="icarus", gl=true)` runs your same tests, unchanged, on the real sky130 gates that synthesis made. Its summary starts with "Gate-level simulation"; it never changes the RTL results or waves (its own waves are in `build/waves/icarus-gl/`).

A pass means the gates behave as the tests say. This is what catches reset and initial-value bugs (a register that only works because the simulator started it at 0, while a real flip-flop powers up unknown), X (unknown) values that reach the outputs, and any other place where the gates and the RTL simulation disagree.

It does not prove timing: the cell models use a fixed 1 ns unit delay, with no real gate delays, wire delays or clock-to-output times. Timing comes with layout in a later milestone. Nor does it prove the design is right where the tests say nothing.

When a gate-level test fails, the summary says "First difference on the pins": the signal, the clock cycle, and the RTL value against the gate-level value (x means unknown). Look at `build/waves/icarus-gl/tb.fst` with `inspect_waves`. In a gate-level run the tests can only touch the `tb` pins (`explain('cocotb2-tests')`).

An x on a pin has two usual causes: an input the test never drove (`ui_in`, `uio_in`, `ena`): the RTL treats an unknown `if` as false, the gates do not. Or a register with no reset, or one that relies on an `initial` value, which a real chip ignores: use the reset. The summary names an undriven input.

## What equivalence proves

`check_equivalence` synthesizes again by itself, then a proof program (Yosys) compares the gates with your RTL. A small design takes about 10 seconds, big ones a minute or more. Read the first line of the summary, then run `status`.

"Equivalent" means: every output value the RTL defines matches the gates, for every power-up state of the flip-flops (every 0/1 start value of each gate flip-flop, exactly). Where the RTL says x (do not care) the gates may do anything. Registers without a reset are only compared for a consistent power-up. It catches a register in the gates that reset never sets.

A register that keeps an initial value (`reg x = 0`, `initial`, Amaranth `init=`) which reset does not set comes back `not_equivalent` (`rtl_initial_value`) or not proven (`initial_values`): reset it with `rst_n`.

It does not catch bugs in the RTL itself, including a wrong reset in the RTL: both sides share them, so only your tests can. Reset is 1 cycle, compared from cycle 2. Gate-level simulation is still the check for reset and power-up behaviour.

`not_equivalent` names the output bit and the first differing clock cycle (x means it depends on power-up). Fix and rerun (tests pass? See below).

`not_proven` is never a pass. Latches, derived or falling-edge clocks, z (tri-state), flops with async set and reset are unsupported and come back not proven, as does a proof that runs out of time. Tell the user it is not checked. An `error` (a loop, an unknown cell) is no pass either.

## When the verdict is not your bug

A `not_equivalent` on a design whose RTL tests pass can be a bug in the synthesis program, not in your RTL: `run_tests` with `gl=true` runs your tests on the gates and, when they reach the inputs that differ, fails there too.
A known one: Yosys 0.62 (fixed in 0.68; LibreLane 3.0.14 and Tiny Tapeout pin 0.62) builds wrong gates when a design holds an unsigned subtract wider than its operands (`a - b` into a wider result) and a signed compare of the same operands (`$signed(a) < $signed(b)`), in one `case`, an `if` chain, a `?:` or separate assigns alike.
Amaranth (`a.as_signed() < b.as_signed()`) and MyHDL (`a.signed() < b.signed()`) designs hit it too. Write the compare from the sign bits instead: `lt = (a[3] != b[3]) ? a[3] : (a < b);` for 4-bit `a` and `b`.

A state machine that synthesis re-encodes can end as not proven (`unproven_points`): a limit of the proof, not a bug in the design. Yosys's `fsm` pass often turns a beginner `case` machine into one-hot, and the induction cannot pair those state bits. Run gate-level simulation (`run_tests` with `gl=true`) for the reset and power-up behaviour those bits affect.
So can a proof that runs out of time (`time_limit`), and it is NOT a pass: arithmetic such as multipliers, multiply-accumulate, or CRC/XOR chains mixed with adders is hard for the solver. The budget grows with the netlist's cell count (the verdict names it); a smaller width or splitting the logic can help.

## What equivalence does not see

"Equivalent" means the gates match the RTL as Yosys reads it. The check refuses the common constructs a simulator reads differently (`guard_sim_synth_differ`) and names them: macros and `ifdef`, `include`, `bit`/`int` (a `for (int i = 0; ...)` or `for (bit [3:0] i = 0; ...)` index is fine), `unique`/`priority`, `casex`, `===`, x or z literals, `#` delays and a `lint_off` of a race warning.
It also compares each parameter's value and width as Yosys elaborates it (`write_rtlil` after `hierarchy`) with the simulator's, and refuses a disagreement.

It cannot see an index from a signal that goes outside the range (x in a simulator, some value in the gates), also in a function, a division by a signal that is 0, a function that reads its own local before writing it, or an unset function result.
Nor a constant Yosys reads differently (`$rtoi`). Yosys 0.62 can give an undefined value for a select outside the range inside a constant function, work a constant function's `case` expression out at its own width, or make a loop variable declared narrower than its start wider.
An `initial` value is missed when the next value in the reset cycle depends on another register's power-up x.
Gate-level simulation (`run_tests` with `gl=true`) checks simulation behaviour: run both.

## Writing RTL the equivalence check accepts

Write `always @(*)` (a list of level signals is refused) and `function automatic`.
Write every signal of a combinational block at the top of the block, before any `if`, `case` or loop. A block that can read a signal before it writes it on some path (a branch, a case item or a loop pass that does not write it first) is refused: a simulator does not rerun the block for its own write, the gates do.
A `function` may read only its arguments (pass the rest in), every argument must be an `input` (return the value; Icarus cannot compile an `output` argument) and a `task` is refused; so is a hierarchical function call (`g.f(a)`) and a hierarchical name in a function (`g.k`; a member of an argument or local, such as `p.lo` of a struct `p`, is fine unless `p` is also a label, module, instance or call name (the port name in a connection such as `.p(p)` does not count), or declared inside an `if`).
In MyHDL the core must be the plain single module MyHDL writes, and a level-sensitive block must have the plain shape `@always_comb` writes and list every signal it reads; otherwise it is refused, so use `@always_comb`.
Use a parameter, not a macro, and keep a back-tick or a double quote out of an escaped name (``\v`X``, `\M"`): Icarus expands a macro there.
Never switch off a race warning (`BLKSEQ`, `MULTIDRIVEN`, ...) with `lint_off`, also not as one code of a list such as `lint_off WIDTH,BLKSEQ` or in lower case (`lint_off blkseq`): every code of the list is judged, whatever its case.

## Lint comments and long names

The check reads a `lint_off` comment the way Verilator reads it. Verilator deletes every `//` and `/*` inside a comment before it reads the codes, so `/* verilator lint_off WIDTH//,BLKSEQ */` is refused as `lint_off BLKSEQ`.
Give the reason for a `lint_off` in a second `//` comment (`// verilator lint_off WIDTH // why`) or in a `/* */` that closes on the same line. Verilator ends a `// verilator lint_off` comment (and a `lint_on`, `lint_save` or `lint_restore` one) at its first `/`, so a single `/` or an open `/*` after the codes is refused.
The check also lints the RTL again with every comment removed, and refuses a race, latch or x warning (`BLKSEQ`, `MULTIDRIVEN`, `LATCH`, ...) that a comment hid from the first lint.
Keep parameter names short and without `__` or `$`. Verilator shortens a name of 128 characters or more as it encodes it (each `__`, each `$` and each special character of an escaped name counts as several), so the check cannot compare its values and refuses it.

## Constants the equivalence check accepts

Give every parameter a defined value. One with an x or z bit (`1/0`, `5 % 0`, `0 ** -1`, `A[6]` of a 4-bit `A`, a function that returns x) is refused, and so is any other constant that comes out x (`8'd5 / 8'd0`), a constant index outside the range (even `ui_in[9]`, and in a branch a constant never selects), and RTL that Icarus (`iverilog -g2012`) cannot compile.
A parameter that Icarus and Verilator work out to different values, in any instance or loop pass, is refused too: a select outside the range inside a constant function is x to the simulator, and an `if` or `!` there turns the x into 0 or 1. Keep every select inside the range. An untyped `localparam` that overflows (`1 << 31`) is refused (Icarus makes it wider): give it a type or a size.
In a generate `if`, `case` or `for` condition, a `/` or `%` by anything but a plain nonzero number (a localparam whose value is one number counts as one), a `**` unless its base is a plain nonzero number or its exponent a plain number of 0 or more, and a call of your own function other than `clog2` of a plain number are refused: compute any other call in a localparam first (`localparam AW = clog2(DEPTH);`, then `if (AW == 4)`).
Give a number of 2**31 or more a size (`32'd3000000000`). Choose with a generate `if`, not with a constant inside an expression that holds a call (`EN ? f(a) : a`, `EN && f(a)`, `f(a) & {8{EN}}`): Verilator folds that call away, and outside an always block the check refuses it.

## Widths of untyped localparams

An untyped `localparam` takes the width of its value, and the simulator (Icarus) works that value out without losing bits. `localparam M = 8'hff + 8'h00;` is 255 everywhere, but 9 bits wide in Icarus and 8 in Verilator and the gates, so `{M, M}`, `$bits(M)` or `&M` give the simulation other bits than the chip.
The check compares each parameter's width and sign as well as its value, and refuses such a difference: give the localparam a size or a type (`localparam [7:0] M = 8'hff + 8'h00;`).
It accepts a width of exactly 32 bits in Verilator that Icarus makes wider (`W - 1` has 33 bits there, `W * 2` 64, and so has `32'hffff_ffff + 32'h0`): used as a number (a counter limit, a range) it reads the same. It does not detect a concatenation, `$bits`, `^` or an expression that overflows 32 bits on such a localparam, so give it a type (`localparam integer M = W - 1;`) when you use it that way.
Give a signed binary, octal or hex number a size (`32'sh8`, not `'sh8`: Icarus reads `'sh8` as -8, the gates as +8), and keep a number without a size to 32 bits of digits (`'h0_0000_000F` is 36 bits in the gates, 32 in the simulator): both are refused.
`$countones` and `$countbits` are refused as a parameter value, a generate condition, or mixed with a signed operand: Yosys 0.62 makes their result unsigned, a simulator a signed int. A plain popcount (`assign y = $countones(a);`) is fine.

## Constant calls

A call of your function with constant arguments (numbers, parameters, genvars) anywhere but in the value of a parameter or localparam (its range or type is not its value) is refused when the function reads a vector at a computed index that the check cannot prove inside the declared range, or divides by something it cannot prove nonzero: a simulator works the call out itself, and an `if (!v[k])` in the function turns the x of a bit outside the range into 0 or 1 that the gates need not give.
Instead, compute such a call in an integer localparam first (`localparam integer V = pick(4'b1010, 6);`, inside the generate loop for a genvar argument) and use `V`; only such a value is compared with the simulator's, so the same call in a `real` or string parameter is refused too.
A select outside the range that Yosys finds once it inlines a function or unrolls a loop (`pick(ui_in[3:0], 6)` reading bit 6 of a 4-bit argument) is refused as well. So is one in an arm of `?:` that a constant condition never selects (`(i == 7) ? 1'b0 : getbit(v, i + 1)` in a loop): guard it with an `if (i < 7)` instead.
Keep a `localparam` inside a function one number as written (`localparam W = 8;`, `localparam [32:0] M = 33'h1_0000_0000;`, also `-1` and `2 ** 4`): Verilator leaves out a function it only works out as a constant (`wire [h(3):0] w`), so such a local is not compared, and `1 << 32`, `8'hff + 8'h01` or `$bits(a)` there is refused. Move a computed one out of the function.

## Narrow constant arguments

A call whose argument is narrower than the function's input is refused, wherever it is (a localparam too), when a part of the argument that reads no signal (numbers, parameters, genvars, a `for` loop's variable, a function's own variables) holds `+`, `-`, `*`, `<<`, `**`, `~` or a unary minus that can carry past the argument's own width.
A simulator works the argument out at the input's width, Yosys 0.62 such a part at the argument's width first: `clog2(LAST + 1'b1)` with `localparam [3:0] LAST = 4'd15` is 16 in the simulator and 0 in the gates, and a generate `if` on it takes another branch. The operand of a size or type cast that widens it is refused the same way (`8'(LAST + 1'b1)`, `int'(LAST + 1'b1)`).
Write `clog2(LAST + 1)` (an unsized number makes the sum 32 bits), widen an operand (`{4'd0, LAST} + 8'd1` for an 8-bit input), or compute the value in a typed localparam first (`localparam integer N = LAST + 1'b1;`, then `clog2(N)`).
A sum that fits (`LAST + 1'b1` with `LAST = 14`) passes, and so does `f(count + 4'd1)`: only the parts without a signal are worked out first.
Each copy of a module is judged with its own parameter values; `$clog2(...)`, enum items, a cast to an enum type (`mode_t'(ui_in[1:0])`) and an input sized `[$clog2(N)-1:0]` pass.

## Loop starts and typedef parameters

Yosys 0.62 can make a `for` loop's variable only as wide as its start value, and a generate loop's genvar exactly as wide (a simulator: 32 bits), so `g + 4'd9`, or a localparam or parameter made from `g`, can lose its carry. Start loops and generate loops from an unsized number (`i = 15`, `g = 7`) or an integer localparam, not from a narrower one such as `localparam [3:0] FIRST`; a generate loop whose start or step is narrower than 32 bits is refused.
The value of a parameter or localparam whose type is a typedef counts as the operand of a cast to that type: Yosys 0.62 works `localparam byte_t K = LAST + 4'd1;` out at 4 bits (0 in the gates, 16 in the simulator). Give it a plain type (`localparam [7:0] K`) or widen an operand.

## Indices a constant call may use

Proven: an index from a simple `for` loop inside the range (`for (i = 0; i < 8; i++)` on 8 bits), one whose declared width fits (a 2-bit index into 4 bits) and constants or parameters with one value, also through `+ - *`, so a bit-reverse helper `rev(8'h81)` is fine. A constant select of one of these (`k[1:0]`) counts too, with the range of its width only, not its loop's (the divisor `i[7:0] + 8'd1` of an 8-bit divide is not proven nonzero).
Not proven: a 3-bit index into 4 bits, a loop to `i <= 8` over 8 bits, `v[i - 1]` from `i = 0`, a `signed` argument as index, a `while` loop (write it as a `for` loop), a fill literal `'1`/`'0`, a size cast `3'(N)` (write `N[2:0]`), another local or an element of an array as index, even through a select (`v[m[0]]`, `v[loc[1:0]]`). A loop step other than 1, a `$bits` bound, a shift or `^` whose covering interval stays inside the range can be proven.
An argument that can be x refuses even a proven call: an x or z bit, a divide, another call, a cast, or a real (`1.0e999`, a `real` or untyped parameter that holds one, `$sqrt(-1)`), because a simulator turns an infinite or NaN real into an all-x integer, which reads x at the index. Pass plain integers.

## Reals and hierarchical names

A real or a hierarchical name (`g.R`) in an argument refuses any call of your functions, wherever it is (also a `localparam` value or an override: `localparam [7:0] K = g(R)`) and whatever else the argument reads (`f(R + i)`; `f(stage[i-1].q)`: keep the stages in an array, `f(q[i-1])`). Yosys works the call out with a number, silently, where a simulator has x.
Work an integer out first (`localparam integer N = R;`) and pass `N`. A `real`, untyped, `time` or typedef parameter whose value is not a plain number counts as a real (an untyped string too); one declared `integer`, `logic`, `reg` or with a packed range holds bits (`localparam [39:0] MSG = "HELLO";`).
Only a parameter declared in code that no tool builds (a generate branch not chosen, a module nothing instantiates) needs no value: a dead call with a live real or a real literal is still refused.
An infinite or NaN real converted to an integer anywhere else is refused too (`wire [3:0] w = integer'(R);`, `v = R;` in a function, `w <= R;`; Yosys warns `converting real value inf to binary 32'x`). Use a real only to compute an integer `localparam`, right there (`localparam integer DIV = CLK_HZ / BAUD;` with `// verilator lint_off REALCVT`; Yosys 0.62 cannot use a real in a function or an `int'()` cast), and keep it finite.
Not detected: a real parameter override (Yosys keeps six decimals: `1.0e-9` becomes 0) and a real in a signal expression (`ui_in == 2.5`, rounded first).

## Simulator limits

Icarus 12 stops with an internal error on a parameter whose type is a typedef with two packed dimensions (`typedef logic [1:0][3:0] pair_t;` then `localparam pair_t P`; Yosys already rejects `localparam [1:0][3:0] P`); that is refused with the line quoted: declare it as a plain vector (`localparam [7:0] P`) and take the pieces with part-selects (`P[4*i +: 4]`).
The check does not see these Icarus 12 quirks: `$bits` is unsigned in Icarus (signed in Verilator and Yosys), `$dimensions` of a parameter is 0 (1 elsewhere), an enum item's value is worked out at its own width (`E_A = 4'd15 + 4'd1` is 0), and a `$signed(...)` expression connected to a wider input port is padded with zeros where the gates extend its sign. Connect a signed wire of the port's width instead.
Nor does it see Yosys 0.62 working a constant `case` item, or a constant function's `case` expression, out at its own width (`case (w) LAST + 1'b1:` with a 4-bit `LAST` is 0 in the gates), making a loop variable as wide as a narrow sized start (`for (i = 4'd8; ...)`: write `i = 8`), or making a loop variable declared narrower than its start value wider.

## Too big for the tile

If `synthesize` says "Too big for 1x1", make the design smaller first: fewer bits, no wide multipliers or big arrays, one shared piece of logic over several clocks. The tool stops a design that is far too big before the slow step, so you hear quickly. Only if the design really needs more room, ask the owner about a bigger tile in `spec.yaml` (`tiles`): bigger tiles cost money, so it is the owner's decision.

In a headless run, write the assumption to `open_questions` with `write_spec`; never change `tiles` yourself.

The clock is checked too: above about 66 MHz Tiny Tapeout's pins cannot keep up, and `synthesize` warns.

## Writing the spec

Keep each requirement testable: one sentence that a test can check with a number or a yes or no. "The count goes up by one on every clock while ui_in[0] is 1" is testable. "The counter is fast" is not.

Use the user's words. Do not add requirements the user did not ask for, and do not drop one silently. State anything you had to assume in `open_questions`. The clock is `clock_hz` in `spec.yaml`; it is the only place it is written. See `explain('tt-rules')` for the pin interface.

## Writing tests first

Tests are the contract. Write them from the requirements, not from your design. Do not assume a reset value that the spec does not state: read the value after reset and check changes relative to it. See `explain('cocotb2-tests')` for idioms that work, and `explain('amaranth-style')` or `explain('myhdl-style')` for the design side.

## When something fails

Read the first failing test in the `run_tests` summary: it gives the file, the line, the assertion, and the expected and actual values. If the cause is not clear, rerun that test with `run_tests(waves=True, test_filter=...)` and look at signals with `inspect_waves`. Fix the design. A filtered rerun, or one with waves, is for diagnosis only: finish with full runs (no `test_filter`) on both simulators, because only those count in `status`.

Never edit a test to make a wrong design pass. Edit a test only when the test itself is wrong, and say why. Never weaken a requirement silently; change it in `write_spec` and tell the user.

A layout timing or DRC failure is a later step (M2). When those reports exist, start with `explain('debug-timing')` or `explain('debug-drc')`.

## Stop rules

- At most 8 `run_tests` iterations per simulator on the same failure. Then stop and report what you tried and what you saw.
- If a requirement is unclear, stop and ask the user.
- In a headless run with nobody to ask, write your assumptions to `open_questions` with `write_spec` and continue.
- Use only the tools this server lists. Do not run other tools on the host to check or build the design.

## Approval is the owner's step

The owner approves the spec, from a terminal, with `siliconsmith approve`. It is an honest-use convention, not a security boundary, and you must never run it yourself. Tell the user that approval is their step.

## What the weak-test check proves

`check_mutation` injects small faults (Yosys `mutate`) into the core and reruns your tests. A mutant is killed when a test fails, survived when every test still passes.

"The tests look strong" (`ok` true) means the original tests passed and they killed at least 70% of the scored sample (at least four killed or survived). Invalid and timed-out mutants are not scored.

"The tests look weak" is never a pass. The summary names surviving faults. Write a test that would fail if that signal were wrong (including `uio_out`/`uio_oe` if they stay 0), then call it again.

It does not prove the design is right, only that these tests notice these faults. Survivors can be equivalent faults. A test that `assert True` will look weak. Call it after the tests pass on both simulators. Status shows Weak-test check as stale when the design or the tests change.

## What done looks like

`status` shows the check, both simulations, requirement coverage, Synthesis, Gate-level simulation, Equivalence and Weak-test check as pass. The spec approval shows as the owner's step, still open. Layout in this MCP is not available yet. `export_tt` can write a Tiny Tapeout-shaped folder (microcotb tests stay unverified until run on hardware), but that is not a tapeout: say so rather than implying the chip is ready to submit.
When layout reports exist, `explain('debug-timing')` and `explain('debug-drc')` say how to read them. Analog and RF work is a separate track: `explain('analog-reality')`. Submitting to a shuttle is always done by the owner by hand.
