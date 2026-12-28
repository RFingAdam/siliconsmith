# SPDX-FileCopyrightText: 2026 Adam Engelbrecht
# SPDX-License-Identifier: Apache-2.0

"""cocotb 2.x tests: send and receive 8N1 bytes at 115200 baud from 10 MHz and 50 MHz clocks.

Waits use ClockCycles, not Timer, so the same tests can run on a Tiny Tapeout demo board.
"""

import cocotb
from cocotb.clock import Clock
from cocotb.triggers import ClockCycles, FallingEdge, ReadOnly, RisingEdge

BAUD = 115200
BYTES = (0x00, 0x55, 0xA5, 0xFF)
CLKS_PER_BIT = {10_000_000: 87, 50_000_000: 434}


def _period_ns(clock_hz: int) -> int:
    return 1_000_000_000 // clock_hz


def _ui(rx: int = 1, clock_sel: int = 0, nibble: int = 0, we: int = 0) -> int:
    return ((rx & 1) << 3) | ((clock_sel & 1) << 2) | ((nibble & 1) << 1) | (we & 1)


async def start(dut, clock_hz: int) -> int:
    """Start the clock, hold reset, and latch the 10/50 MHz baud divider."""
    clks = CLKS_PER_BIT[clock_hz]
    clock_sel = 1 if clock_hz == 10_000_000 else 0
    cocotb.start_soon(Clock(dut.clk, _period_ns(clock_hz), unit="ns").start())
    dut.ena.value = 1
    dut.uio_in.value = 0
    dut.ui_in.value = _ui(rx=1, clock_sel=clock_sel)
    dut.rst_n.value = 0
    await ClockCycles(dut.clk, 5)
    await FallingEdge(dut.clk)
    dut.rst_n.value = 1
    await FallingEdge(dut.clk)
    return clks


async def sample_uo(dut) -> int:
    await RisingEdge(dut.clk)
    await ReadOnly()
    return int(dut.uo_out.value)


async def tx_line(dut) -> int:
    return ((await sample_uo(dut)) >> 4) & 1


async def wait_tx_busy(dut, *, busy: int, timeout: int) -> None:
    """Poll uo_out[6] until it matches `busy`.

    TX stays busy until the *end* of the stop bit. receive_from_tx samples mid-bit,
    so the remaining half bit is 43 clocks at 10 MHz and 217 at 50 MHz. A 32-cycle
    poll is too short; gate-level CI failed both clocks that way.
    """
    for _ in range(timeout):
        if ((await sample_uo(dut)) >> 6) & 1 == busy:
            return
    raise AssertionError(f"tx_busy did not become {busy}")


async def pulse_tx_write(dut, value: int, clock_sel: int) -> None:
    """Load uio_in and pulse ui_in[0] for one clock, keeping RX idle."""
    await FallingEdge(dut.clk)
    dut.uio_in.value = value
    dut.ui_in.value = _ui(rx=1, clock_sel=clock_sel, we=1)
    await FallingEdge(dut.clk)
    dut.ui_in.value = _ui(rx=1, clock_sel=clock_sel, we=0)


async def receive_from_tx(dut, clks_per_bit: int) -> int:
    """Sample uo_out[4] in the middle of each 8N1 bit."""
    for _ in range(clks_per_bit * 16):
        if await tx_line(dut) == 0:
            break
    else:
        raise AssertionError("no UART start bit on uo_out[4]")
    await ClockCycles(dut.clk, clks_per_bit // 2)
    await ReadOnly()
    assert ((int(dut.uo_out.value) >> 4) & 1) == 0, "start bit at mid-bit"
    value = 0
    for i in range(8):
        await ClockCycles(dut.clk, clks_per_bit)
        await ReadOnly()
        value |= ((int(dut.uo_out.value) >> 4) & 1) << i
    await ClockCycles(dut.clk, clks_per_bit)
    await ReadOnly()
    assert ((int(dut.uo_out.value) >> 4) & 1) == 1, "stop bit"
    return value


async def drive_rx(dut, bit: int, clock_sel: int) -> None:
    await FallingEdge(dut.clk)
    dut.ui_in.value = _ui(rx=bit, clock_sel=clock_sel)


async def send_to_rx(dut, value: int, clks_per_bit: int, clock_sel: int) -> None:
    """Drive an 8N1 frame onto ui_in[3]."""
    bits = [0, *[(value >> i) & 1 for i in range(8)], 1]
    for bit in bits:
        await drive_rx(dut, bit, clock_sel)
        await ClockCycles(dut.clk, clks_per_bit)


async def wait_rx_valid(dut, clks_per_bit: int) -> None:
    for _ in range(clks_per_bit * 16):
        if ((await sample_uo(dut)) >> 5) & 1:
            return
    raise AssertionError("rx_valid did not go high")


async def read_rx_byte(dut, clock_sel: int) -> int:
    """Read the received byte as two nibbles on uo_out[3:0]."""
    await FallingEdge(dut.clk)
    dut.ui_in.value = _ui(rx=1, clock_sel=clock_sel, nibble=0)
    low = (await sample_uo(dut)) & 0xF
    await FallingEdge(dut.clk)
    dut.ui_in.value = _ui(rx=1, clock_sel=clock_sel, nibble=1)
    high = (await sample_uo(dut)) & 0xF
    return (high << 4) | low


async def check_tx_rx(dut, clock_hz: int) -> None:
    clks = await start(dut, clock_hz)
    clock_sel = 1 if clock_hz == 10_000_000 else 0
    assert BAUD == 115200
    for value in BYTES:
        await pulse_tx_write(dut, value, clock_sel)
        await wait_tx_busy(dut, busy=1, timeout=32)
        got = await receive_from_tx(dut, clks)
        assert got == value, f"TX {clock_hz} Hz sent {value:#04x}, line had {got:#04x}"
        await wait_tx_busy(dut, busy=0, timeout=clks * 2)

        await send_to_rx(dut, value, clks, clock_sel)
        await wait_rx_valid(dut, clks)
        got = await read_rx_byte(dut, clock_sel)
        assert got == value, f"RX {clock_hz} Hz drove {value:#04x}, nibble read {got:#04x}"
        uo = await sample_uo(dut)
        assert ((uo >> 7) & 1) == 0, "unexpected framing error"


@cocotb.test()
async def test_send_and_receive_at_50mhz(dut):
    """Covers: R1, R2"""
    await check_tx_rx(dut, 50_000_000)


@cocotb.test()
async def test_send_and_receive_at_10mhz(dut):
    """Covers: R1, R2, R3"""
    await check_tx_rx(dut, 10_000_000)
