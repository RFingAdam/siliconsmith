# SPDX-FileCopyrightText: 2026 Adam Engelbrecht
# SPDX-License-Identifier: AGPL-3.0-or-later

"""#68: Amaranth FSM with an Array and a Switch. The referee can run out of time on a busy host."""

from amaranth.hdl import Array, ClockDomain, Const, Module, Mux, Signal
from amaranth.lib import wiring
from amaranth.lib.wiring import In, Out

TABLE = [0x11, 0x22, 0x44, 0x88]


class Core(wiring.Component):
    clk: In(1)
    rst_n: In(1)
    ena: In(1)
    ui_in: In(8)
    uio_in: In(8)
    uo_out: Out(8)
    uio_out: Out(8)
    uio_oe: Out(8)

    def elaborate(self, platform):
        m = Module()
        m.domains.sync = cd = ClockDomain("sync")
        m.d.comb += [cd.clk.eq(self.clk), cd.rst.eq(~self.rst_n)]
        rom = Array(Const(v, 8) for v in TABLE)
        pick = Signal(8)
        with m.Switch(self.ui_in[1:3]):
            with m.Case(0):
                m.d.comb += pick.eq(rom[0])
            with m.Case(1):
                m.d.comb += pick.eq(rom[1])
            with m.Case(2):
                m.d.comb += pick.eq(rom[2])
            with m.Default():
                m.d.comb += pick.eq(rom[3])
        with m.FSM(init="IDLE") as fsm:
            with m.State("IDLE"), m.If(self.ui_in[0]):
                m.next = "GO"
            with m.State("GO"), m.If(~self.ui_in[0]):
                m.next = "HOLD"
            with m.State("HOLD"):
                m.next = "IDLE"
        m.d.comb += [
            self.uo_out.eq((pick | Mux(fsm.ongoing("HOLD"), 0xFF, 0)) ^ self.uio_in),
            self.uio_out.eq(0),
            self.uio_oe.eq(0),
        ]
        return m


def top() -> wiring.Component:
    return Core()
