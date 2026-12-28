# How to pick a Tiny Tapeout shuttle

This is for you, the owner. Siliconsmith prepares a project that is ready to submit. **It never
orders a shuttle, never submits a design, and never pays.** You do those steps by hand on Tiny
Tapeout's own website.

Prices, closing dates and remaining slots change. This page does not quote a current price or a
current close date. Look them up when you decide. A dated snapshot of the calculator default
view is in [Your first chip](first-chip.md#cost). Re-check the calculator before any order.

## What a shuttle is

A shuttle is a shared manufacturing run. Many small designs go on one chip so the cost is shared.
Tiny Tapeout names runs such as SKY26e (SkyWater 130 nm, year 2026, run e) or IHP27a. Each run
has a process (sky130, IHP, GF180), a closing date, a tile budget, and a limited number of
devkits (the boards the chip arrives on).

A **tile** is the area your design rents. Bigger tiles cost more. Siliconsmith's default is 1x1.

A **devkit** is the hardware you get back: a **demo board** (microcontroller, LEDs, switches) plus
a **breakout board** that holds the chip. Tiny Tapeout's FAQ explains this:
<https://tinytapeout.com/faq/>.

You get one chip per devkit. Extra chips mean extra boards.

## How to pick one

1. Open [tinytapeout.com](https://tinytapeout.com/) and read **Our open shuttles**. That list is
   the source of truth for which runs are open, which process they use, and when they close.
2. Check the process. Siliconsmith's digital flow today targets sky130 (the `tt.lock` shuttle tag
   in this repo). An IHP or GF180 shuttle needs a different PDK and is a later milestone. If the
   open run is not sky130, wait or treat analog/other-PDK work as out of scope for this tool.
3. Check that a **devkit** is still available if you want to run the chip on the demo board. A
   shuttle can sell out of boards while tiles remain.
4. Check the price on the [official calculator](https://app.tinytapeout.com/calculator). The
   total depends on tiles, analog pins, the shuttle, identity (individual vs company), and
   shipping. Early-bird prices are limited and only for individuals; Tiny Tapeout says so on
   [tinytapeout.com](https://tinytapeout.com/).
5. Submit **by hand** in the Tiny Tapeout app, from the GitHub repository of the exported
   project. Do not ask an agent to click Buy or Submit.

Siliconsmith never fills in a payment form and never calls Tiny Tapeout's order API.

## After you have a chip

When the board arrives, copy the `bringup/` folder that `export_tt` wrote and run it on the demo
board (see that folder's README). Those tests are **unverified until you run them on hardware**.
A green simulation in Siliconsmith is not a working chip. The silicon bring-up row in
`docs/verification.md` stays an owner step; no Siliconsmith tool records a pass for it.

If a test that passed in simulation fails on the chip, that is a real finding. Do not edit the
test to hide it.

## Links (Tiny Tapeout's pages, not ours)

- Open shuttles and how it works: <https://tinytapeout.com/>
- Price calculator: <https://app.tinytapeout.com/calculator>
- FAQ (devkit, shipping, coupons): <https://tinytapeout.com/faq/>
- Demo-board firmware (includes microcotb): <https://github.com/TinyTapeout/tt-micropython-firmware>
- microcotb (LGPL-2.1, imported unmodified by the exported repo): <https://github.com/psychogenic/microcotb>
