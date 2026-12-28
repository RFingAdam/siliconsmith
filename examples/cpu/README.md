<!--
SPDX-FileCopyrightText: 2026 Adam Engelbrecht
SPDX-License-Identifier: Apache-2.0
-->

# Tiny RV32E CPU example

This is a very small **processor** (a CPU) that fits on a **2x2** Tiny Tapeout tile. It is a
subset of **RISC-V RV32E**: 16 registers of 32 bits, the usual RISC-V instruction encoding, and
only the five instructions the Fibonacci program needs (`ADDI`, `ADD`, `BEQ`, `JAL`, `EBREAK`).
There is no data memory and no compiler: the program is built into the chip as a tiny read-only
table.

After reset it computes **Fibonacci** `fib(n)` and puts the low eight bits of the answer on
`uo_out`.

## What it does, in plain English

A CPU is a machine that reads a list of instructions and updates a row of numbered boxes
(registers) until it is told to stop.

**Fibonacci** is the sequence 0, 1, 1, 2, 3, 5, 8, 13, … where each number is the sum of the two
before it. `fib(10)` is 55. The program on this chip does that with a loop:

1. Start with `a = 0`, `b = 1`, and `n` from the input pins.
2. While `n` is not zero: `tmp = a + b`, then `a = b`, `b = tmp`, and `n = n - 1`.
3. Put `a` (which is now `fib(n)`) in register `x10` and halt.

`n` is the low four bits of `ui_in`, sampled while reset is held. Values 0 through 13 fit in the
eight-bit result on `uo_out` (`fib(13)` is 233; `fib(14)` is 377, which would wrap).

| `n` (`ui_in[3:0]`) | `fib(n)` on `uo_out` |
| --- | --- |
| 0 | 0 |
| 1 | 1 |
| 10 | 55 |
| 13 | 233 |

When the program finishes, `uio_out[0]` goes high and stays high, and `uo_out` holds the result.

## Pins

| Pin | Meaning |
| --- | --- |
| `ui_in[3:0]` | Fibonacci index `n`, sampled while reset is low |
| `uo_out[7:0]` | `fib(n)` (low 8 bits of `x10`), valid when halted |
| `uio[0]` | Halted (output, driven) |

The other `uio` pins stay inputs. `ena` is unused (Tiny Tapeout still wires it).

## Tile size

The spec asks for a **2x2** tile (about four times a 1x1). That is well under the issue's limit
of 8x2. A 32-bit register file of 16 registers is the bulky part; the ALU and the 11-instruction
ROM are small. Synthesis in CI records whether it actually fits that 2x2. Bigger tiles cost more
on a shuttle; this example does not need 8x2.

## How to try it in Siliconsmith

From a Siliconsmith project root:

1. Create a Verilog project named `cpu`.
2. Copy `spec.yaml`, `src/cpu.v` and `test/test.py` from this folder over the stubs.
3. `run_tests` on Icarus (and Verilator). The tests run `fib(10)` (55), `fib(0)` (0), `fib(1)`
   (1) and `fib(13)` (233), and check that halt stays high.
4. `synthesize` to see that it fits a 2x2 tile.
5. `export_tt` writes a Tiny Tapeout folder at `export/tt/`. Nightly CI hardens that export and
   runs Tiny Tapeout's precheck. Siliconsmith never orders or pays for a shuttle; you submit by
   hand if you want silicon.

## Honest limits

- This is a teaching core, not a Linux-capable RISC-V. No `LW`/`SW`, no interrupts, no CSRs
  except the reset-time copy of `ui_in[3:0]` into `x11`.
- RV32E would normally have a full integer ISA. This subset is only what Fibonacci needs.
- Passing simulation is not working silicon. Layout still has to close, and bring-up on the demo
  board is something you do yourself after the chip comes back.
