---
name: tt-bringup
description: Use when writing pin-level tests that must also run on the Tiny Tapeout demo board, when export_tt writes the microcotb bring-up script, or when the owner asks how to pick a shuttle.
---

# Demo-board bring-up and shuttles

Pin-level cocotb tests can run on the real chip. `export_tt` turns them into a microcotb script
for the Tiny Tapeout demo board. That script is unverified until the owner runs it on hardware.
Silicon bring-up is the owner's step. Never order, submit, or pay.

## ClockCycles, not Timer

Requirement tests wait with `await ClockCycles(dut.clk, n)`, not `Timer`. ClockCycles is N rising
edges, so the same test works at the board's slower clocks. Timer is an absolute delay; a 10 ns
sim clock and a 10 us board clock make it mean something else.

Drive only the Tiny Tapeout pins: `clk`, `rst_n`, `ena`, `ui_in`, `uio_in`, `uo_out`, `uio_out`,
`uio_oe`. Do not read internal signals; the chip is a black box.

```python
import cocotb
from cocotb.clock import Clock
from cocotb.triggers import ClockCycles


@cocotb.test()
async def test_counts(dut):
    """Covers: R1"""
    cocotb.start_soon(Clock(dut.clk, 10, unit="ns").start())
    dut.ena.value = 1
    dut.ui_in.value = 0
    dut.rst_n.value = 0
    await ClockCycles(dut.clk, 10)
    dut.rst_n.value = 1
    await ClockCycles(dut.clk, 1)
```

`write_test` warns if a test uses Timer. `export_tt` will not adapt that file.

## What export_tt writes

Under `bringup/` in the export: adapted tests (`import microcotb as cocotb`), `run.py` for the
demo board, a README marked unverified until run on hardware, and `requirements.txt` pinning
microcotb unmodified (LGPL-2.1). Siliconsmith does not import microcotb. The owner copies
`bringup/` onto the board and runs `import run; run.main()`.

## Shuttle picking is the owner's

Point the owner at [tinytapeout.com](https://tinytapeout.com/) and the
[calculator](https://app.tinytapeout.com/calculator). Do not quote a price or a close date from
memory. Do not submit, order, or pay. The shuttle guide is `docs/shuttle-guide.md`.
