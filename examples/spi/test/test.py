# SPDX-FileCopyrightText: 2026 Adam Engelbrecht
# SPDX-License-Identifier: Apache-2.0

"""cocotb 2.x SPI master: read and write four-plus registers in modes 0 and 3.

Waits use ClockCycles, not Timer, so the same tests can run on a Tiny Tapeout demo board.
"""

import cocotb
from cocotb.clock import Clock
from cocotb.triggers import ClockCycles, FallingEdge, ReadOnly, RisingEdge

CLOCK_HZ = 10_000_000
HALF = 8
ID = 0xA5
# Four distinct values, including 0xA5 so a mix-up with the ID register fails.
REGS = {1: 0x11, 2: 0xA5, 3: 0x5A, 4: 0xFF}


def _period_ns(clock_hz: int) -> int:
    return 1_000_000_000 // clock_hz


def pack_uio(cs_n: int, mosi: int, sclk: int) -> int:
    return (cs_n & 1) | ((mosi & 1) << 1) | ((sclk & 1) << 2)


async def start(dut, *, mode3: bool) -> None:
    """Start a 10 MHz clock and latch the SPI mode while reset is held."""
    cocotb.start_soon(Clock(dut.clk, _period_ns(CLOCK_HZ), unit="ns").start())
    sclk = 1 if mode3 else 0
    dut.ena.value = 1
    dut.ui_in.value = 1 if mode3 else 0
    dut.uio_in.value = pack_uio(1, 0, sclk)
    dut.rst_n.value = 0
    await ClockCycles(dut.clk, 5)
    await FallingEdge(dut.clk)
    dut.rst_n.value = 1
    await ClockCycles(dut.clk, 5)


async def drive(dut, *, cs_n: int, mosi: int, sclk: int) -> None:
    await FallingEdge(dut.clk)
    dut.uio_in.value = pack_uio(cs_n, mosi, sclk)
    await ClockCycles(dut.clk, HALF)


async def sample_miso(dut) -> int:
    await RisingEdge(dut.clk)
    await ReadOnly()
    oe = int(dut.uio_oe.value)
    assert ((oe >> 3) & 1) == 1, "MISO should be driven while CS_n is low"
    return (int(dut.uio_out.value) >> 3) & 1


async def start_xfer(dut, *, mode3: bool) -> None:
    sclk = 1 if mode3 else 0
    await drive(dut, cs_n=1, mosi=0, sclk=sclk)
    await drive(dut, cs_n=0, mosi=0, sclk=sclk)


async def end_xfer(dut, *, mode3: bool) -> None:
    if not mode3:
        await drive(dut, cs_n=0, mosi=0, sclk=0)
    await drive(dut, cs_n=1, mosi=0, sclk=1 if mode3 else 0)


async def xfer_byte(dut, value: int) -> int:
    """Shift one MSB-first byte. Both modes pulse SCLK low then high for each bit."""
    got = 0
    for i in range(8):
        bit = (value >> (7 - i)) & 1
        await drive(dut, cs_n=0, mosi=bit, sclk=0)
        await drive(dut, cs_n=0, mosi=bit, sclk=1)
        got = (got << 1) | await sample_miso(dut)
    return got


async def spi_write(dut, addr: int, data: int, *, mode3: bool) -> None:
    await start_xfer(dut, mode3=mode3)
    await xfer_byte(dut, addr & 0x7F)
    await xfer_byte(dut, data & 0xFF)
    await end_xfer(dut, mode3=mode3)


async def spi_read(dut, addr: int, *, mode3: bool) -> int:
    await start_xfer(dut, mode3=mode3)
    await xfer_byte(dut, 0x80 | (addr & 0x7F))
    value = await xfer_byte(dut, 0x00)
    await end_xfer(dut, mode3=mode3)
    return value


async def check_register_file(dut, *, mode3: bool) -> None:
    await start(dut, mode3=mode3)
    ident = await spi_read(dut, 0, mode3=mode3)
    assert ident == ID, f"ID register: got {ident:#04x}, expected {ID:#04x}"

    await spi_write(dut, 0, 0x00, mode3=mode3)
    ident = await spi_read(dut, 0, mode3=mode3)
    assert ident == ID, f"ID after write 0x00: got {ident:#04x}"

    for addr, value in REGS.items():
        before = await spi_read(dut, addr, mode3=mode3)
        assert before == 0, f"reg {addr} after reset: got {before:#04x}"
        await spi_write(dut, addr, value, mode3=mode3)

    for addr, value in REGS.items():
        got = await spi_read(dut, addr, mode3=mode3)
        assert got == value, f"reg {addr}: wrote {value:#04x}, read {got:#04x}"

    ident = await spi_read(dut, 0, mode3=mode3)
    assert ident == ID, f"ID still {ID:#04x} after register writes, got {ident:#04x}"


@cocotb.test()
async def test_mode0_reads_and_writes_registers(dut):
    """Covers: R1, R3"""
    await check_register_file(dut, mode3=False)


@cocotb.test()
async def test_mode3_reads_and_writes_registers(dut):
    """Covers: R2, R3"""
    await check_register_file(dut, mode3=True)
