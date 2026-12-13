# SPDX-FileCopyrightText: 2026 Adam Engelbrecht
# SPDX-License-Identifier: AGPL-3.0-or-later

"""Strong tests for the mutation check: they watch the count and the unused uio pins.

A test that only reads uo_out lets a fault on uio_out survive. Checking that uio_out and
uio_oe stay 0 is what makes this fixture look strong.
"""

import cocotb
from cocotb.clock import Clock
from cocotb.triggers import ClockCycles, FallingEdge


async def start(dut):
    cocotb.start_soon(Clock(dut.clk, 10, unit="ns").start())
    dut.ena.value = 1
    dut.ui_in.value = 0
    dut.uio_in.value = 0
    dut.rst_n.value = 0
    await ClockCycles(dut.clk, 5)
    await FallingEdge(dut.clk)
    dut.rst_n.value = 1


async def run_enabled(dut, cycles):
    await FallingEdge(dut.clk)
    dut.ui_in.value = 1
    await ClockCycles(dut.clk, cycles, rising=True)
    await FallingEdge(dut.clk)
    dut.ui_in.value = 0
    return int(dut.uo_out.value)


def pins_idle(dut):
    assert int(dut.uio_out.value) == 0
    assert int(dut.uio_oe.value) == 0


@cocotb.test()
async def test_reset_clears_count(dut):
    """Covers: R1"""
    await start(dut)
    await FallingEdge(dut.clk)
    assert int(dut.uo_out.value) == 0
    pins_idle(dut)


@cocotb.test()
async def test_counts_when_enabled(dut):
    """Covers: R1"""
    await start(dut)
    count = await run_enabled(dut, 10)
    assert count == 10, f"uo_out after 10 enabled clocks: expected 10, got {count}"
    pins_idle(dut)


@cocotb.test()
async def test_holds_when_disabled(dut):
    """Covers: R2"""
    await start(dut)
    assert await run_enabled(dut, 7) == 7
    await ClockCycles(dut.clk, 20)
    assert int(dut.uo_out.value) == 7
    pins_idle(dut)
