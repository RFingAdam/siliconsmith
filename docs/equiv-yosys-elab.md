# Spike: Yosys 0.62 elaboration dump for equivalence (#67)

The Icarus-vs-Verilator parameter comparison stands in for Yosys. It fails wherever Yosys 0.62
differs from both, or Icarus differs from both. This spike asked which Yosys output gives
per-instance parameter values and widths, generate choices and constant-call results, with file
and line.

## What works

`write_rtlil elab.il` after `hierarchy` (the same read flags as the proof, no `proc`) emits each
elaborated module with:

```
attribute \src "core.v:12.5-12.24"
parameter \M 32'00000000000000000000000000001000
```

`equiv_elab.parameters` reads every `parameter \NAME W'bits` (optional `'s`) that has an `\src`
attribute on the same or a preceding line, and maps `(file, line, name)` to the integer value
and the written width. Yosys copies a default into each element of an instance array with no
`\src` (`INV` on `arradd`, `K` on `arrnest`); those are skipped, not compared.
`equiv_elab.disagreement` compares the sourced values with Icarus's (unsigned or two's-complement
reading, so `localparam integer M = -1` matches). `equiv_elab.shape_disagreement` compares
widths, with the same 32-bit taught-code exception as Icarus vs Verilator. An empty dump is
fail-closed (`not_proven`).

`read_verilog -dump_ast2` and `-dump_vlog2` were not used: they dump before `hierarchy`, so they
do not name instance paths, and their format is not stable across Yosys 0.62 patches. `$paramod`
module names encode overrides but not the source line.

Generate choices show up as which `$paramod` modules exist and which processes they contain.
Constant-call results that become a parameter value are in the `parameter` lines; a call that
only steers a generate `if` shows up as which branch's process is kept (already compared with
Verilator by `equiv_elab.unmatched`).

## Fixtures

| Fixture | What Yosys 0.62 does | Dump enough? |
| --- | --- | --- |
| `wcat`, `wsum` | Untyped sum is as wide as the operands (8 / 4 bits); Icarus is wider | Yes: width is the `W` of `W'bits` |
| `k07`, `kd4`, `kp1` | Narrow argument folded at its own width | Value of the localparam / override is in the dump; `narrow_argument` still refuses the call because the dump does not name the argument width of every inlined call |
| `sgnarg` | `$signed(4'h8)` is −8, then overflow | Same: the parameter value is there; the argument rule stays |
| `loopst`, `genst` | Loop / genvar as wide as the start | The dump does not name the genvar width of the loop header; `_narrow_genvar` stays |
| `typeparam` | Typedef-typed localparam folded at the value's width | Yes: the parameter value differs from Icarus |
| `clogarg`, `enumcast`, `clogrange` | `$clog2` / enum / range-bound inputs agree | Yes: values match Icarus, so the comparison lets them through |

## What it does not replace

`narrow_argument` and `_narrow_genvar` stay. The dump names parameters Yosys kept, not every
intermediate width inside a function it inlined, and not the declared width of a generate
loop's genvar. A constant select outside the range in a never-taken arm still comes from
Yosys's "out of bounds" warning, not from this dump.
