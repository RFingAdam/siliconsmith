# SPDX-FileCopyrightText: 2026 Adam Engelbrecht
# SPDX-License-Identifier: Apache-2.0

"""cocotb 2.x tests: the built-in RV32E Fibonacci program writes fib(n) to uo_out.

Waits use ClockCycles, not Timer, so the same tests can run on a Tiny Tapeout demo board.
"""

import cocotb
from cocotb.clock import Clock
from cocotb.triggers import ClockCycles, FallingEdge, ReadOnly, RisingEdge

CLOCK_HZ = 10_000_000
HALT_TIMEOUT = 2048
# fib(n) for n that fit in 8 bits. fib(14)=377 does not.
FIB = {0: 0, 1: 1, 2: 1, 10: 55, 13: 233}


def _period_ns(clock_hz: int) -> int:
    return 1_000_000_000 // clock_hz


def fib(n: int) -> int:
    a, b = 0, 1
    for _ in range(n):
        a, b = b, a + b
    return a


async def start(dut, n: int) -> None:
    """Start a 10 MHz clock and latch n on ui_in[3:0] while reset is held.

    Wait for a falling edge before driving pins: a previous ReadOnly sample in
    the same test (or a prior cocotb test in one Icarus run) would otherwise
    raise "Attempting settings a value during the ReadOnly phase."
    """
    cocotb.start_soon(Clock(dut.clk, _period_ns(CLOCK_HZ), unit="ns").start())
    await FallingEdge(dut.clk)
    dut.ena.value = 1
    dut.ui_in.value = n & 0xF
    dut.uio_in.value = 0
    dut.rst_n.value = 0
    await ClockCycles(dut.clk, 5)
    await FallingEdge(dut.clk)
    dut.rst_n.value = 1
    await ClockCycles(dut.clk, 2)


async def sample_uo(dut) -> int:
    await RisingEdge(dut.clk)
    await ReadOnly()
    return int(dut.uo_out.value)


async def halted(dut) -> bool:
    await RisingEdge(dut.clk)
    await ReadOnly()
    oe = int(dut.uio_oe.value)
    assert (oe & 1) == 1, "halt pin should be driven"
    return (int(dut.uio_out.value) & 1) == 1


async def wait_halt(dut, *, timeout: int = HALT_TIMEOUT) -> None:
    for _ in range(timeout):
        if await halted(dut):
            return
    raise AssertionError(f"CPU did not halt within {timeout} cycles")


async def run_fib(dut, n: int) -> int:
    await start(dut, n)
    assert not await halted(dut), "CPU halted before fetching"
    await wait_halt(dut)
    got = await sample_uo(dut)
    assert await halted(dut), "halt dropped after the program finished"
    return got


async def check_fib(dut, n: int) -> None:
    expected = FIB[n]
    assert expected == fib(n)
    got = await run_fib(dut, n)
    assert got == expected, f"fib({n}): uo_out={got:#04x}, expected {expected:#04x}"


@cocotb.test()
async def test_fibonacci_10_on_uo_out(dut):
    """Covers: R1, R2, R3"""
    await check_fib(dut, 10)


@cocotb.test()
async def test_fibonacci_0(dut):
    """Covers: R1, R3"""
    await check_fib(dut, 0)


@cocotb.test()
async def test_fibonacci_1(dut):
    """Covers: R1, R3"""
    await check_fib(dut, 1)


@cocotb.test()
async def test_fibonacci_13_and_halt_stays(dut):
    """Covers: R1, R2"""
    await check_fib(dut, 13)
    # Still halted, still showing 233, a few cycles later.
    for _ in range(8):
        assert await halted(dut)
        assert await sample_uo(dut) == 233
