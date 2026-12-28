<!--
SPDX-FileCopyrightText: 2026 Adam Engelbrecht
SPDX-License-Identifier: Apache-2.0
-->

# UART TX/RX example

This is a small **UART** (the serial port PCs have used for decades) that fits on one Tiny
Tapeout tile. It sends and receives bytes at **115200 baud**, 8 data bits, no parity, one stop
bit (8N1), which is what a serial terminal expects.

You can talk to it from a PC through the Tiny Tapeout demo board's USB serial port: the board
wires `uo_out[4]` to USB as TX and `ui_in[3]` as RX.

## What it does, in plain English

Imagine a garden hose that can carry only one drop at a time. A UART sends a byte (eight bits)
as a stream of high and low voltages:

1. A **start bit** (low) says "a byte is coming".
2. Eight **data bits**, least-significant bit first.
3. A **stop bit** (high) says "that was the whole byte".

The other end counts the chip's clock and samples in the middle of each bit. This design does
that in both directions: **TX** (the chip talks) and **RX** (the chip listens).

The clock on a Tiny Tapeout board is usually 10 MHz or 50 MHz. 115200 bits per second is much
slower than that, so the design counts clock cycles per bit:

| Clock | Cycles per bit | How to select it |
| --- | --- | --- |
| 50 MHz (default, `spec.yaml`) | 434 | Hold `ui_in[2]` at 0 while reset is released |
| 10 MHz | 87 | Hold `ui_in[2]` at 1 while reset is released |

The rounding error is well under 1%, which UART receivers tolerate.

## Pins

| Pin | Meaning |
| --- | --- |
| `ui_in[3]` | Serial RX (from the PC) |
| `uo_out[4]` | Serial TX (to the PC) |
| `uio_in[7:0]` | Parallel byte to transmit |
| `ui_in[0]` | Pulse high for one clock to send `uio_in` |
| `uo_out[6]` | TX busy (wait until this is 0 before sending another byte) |
| `uo_out[5]` | RX has a new byte |
| `uo_out[3:0]` | Received byte, four bits at a time |
| `ui_in[1]` | 0 = low nibble of the received byte, 1 = high nibble |
| `uo_out[7]` | Framing error (stop bit was not high) |
| `ui_in[2]` | Clock select, sampled while reset is low |

`uo_out[4]` is the serial output, so the received byte cannot occupy all eight `uo_out` bits at
once. Read the low nibble, then set `ui_in[1]` and read the high nibble.

The bidirectional pins stay inputs (`uio_oe` is 0). Put the byte you want to send on `uio_in`.

## How to try it in Siliconsmith

From a Siliconsmith project root:

1. Create a Verilog project named `uart`.
2. Copy `spec.yaml`, `src/uart.v` and `test/test.py` from this folder over the stubs.
3. `run_tests` on Icarus (and Verilator). The tests send and receive `0x00`, `0x55`, `0xA5` and
   `0xFF` at 115200 baud, once at 50 MHz and once at 10 MHz.
4. `synthesize` to see that it fits a 1x1 tile.
5. `export_tt` writes a Tiny Tapeout folder at `export/tt/`. Nightly CI hardens that export and
   runs Tiny Tapeout's precheck. Siliconsmith never orders or pays for a shuttle; you submit by
   hand if you want silicon.

## Honest limits

- This is a teaching UART, not a 16550 with FIFOs and baud-rate registers.
- Passing simulation is not working silicon. Layout still has to close, and bring-up on the demo
  board is something you do yourself after the chip comes back.
