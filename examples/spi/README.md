<!--
SPDX-FileCopyrightText: 2026 Adam Engelbrecht
SPDX-License-Identifier: Apache-2.0
-->

# SPI peripheral with register file

This is a small **SPI slave** (the chip-to-chip bus used by sensors, flash chips, and many
peripherals) that fits on one Tiny Tapeout tile. A master can **read and write eight 8-bit
registers** over SPI, in **mode 0** and **mode 3**.

## What it does, in plain English

SPI is a short conversation between a **master** (usually a microcontroller) and a **slave**
(this chip). Four wires carry the talk:

1. **CS_n** (chip select, active low) — the master pulls this low to say "I am talking to you".
2. **SCLK** — the clock the master toggles for each bit.
3. **MOSI** — bits the master sends to the slave.
4. **MISO** — bits the slave sends back.

A **register file** is a row of labeled mailboxes. Each mailbox holds one byte. The master names
a mailbox, then either puts a new byte in it (write) or asks what is in it (read).

Each transaction, while CS_n is low, is two bytes, most-significant bit first:

1. **Command:** bit 7 is 1 for a read and 0 for a write; bits 6–0 are the address (0–7).
2. **Data:** the byte to write, or a dummy byte while the slave returns the stored value on MISO.

| Address | Name | Reset | Notes |
| --- | --- | --- | --- |
| 0 | ID | `0xA5` | Read-only. Writes are ignored. |
| 1–7 | DATA | `0x00` | Read/write scratch registers. |

## SPI modes 0 and 3

SPI has four clocking styles. This design supports the two most common:

| Mode | CPOL | CPHA | Clock while idle | When a bit is sampled |
| --- | --- | --- | --- | --- |
| 0 | 0 | 0 | Low | Rising edge |
| 3 | 1 | 1 | High | Rising edge |

Hold `ui_in[0]` at 0 while reset is released for mode 0, or at 1 for mode 3. The tests do both.

## Pins

| Pin | Meaning |
| --- | --- |
| `uio[0]` | SPI CS_n (input, idle high) |
| `uio[1]` | SPI MOSI (input) |
| `uio[2]` | SPI SCLK (input; idle low in mode 0, idle high in mode 3) |
| `uio[3]` | SPI MISO (output while CS_n is low, otherwise high-impedance) |
| `ui_in[0]` | Mode select at reset (0 = mode 0, 1 = mode 3) |
| `uo_out[7:0]` | Data from the last completed 16-bit transfer (handy on the demo board) |

MISO is the only bidirectional pin that this design drives. The other `uio` pins stay inputs.

## How to try it in Siliconsmith

From a Siliconsmith project root:

1. Create a Verilog project named `spi`.
2. Copy `spec.yaml`, `src/spi.v` and `test/test.py` from this folder over the stubs.
3. `run_tests` on Icarus (and Verilator). The tests write and read registers 1–4 (and check the
   ID at address 0) once in SPI mode 0 and once in mode 3.
4. `synthesize` to see that it fits a 1x1 tile.
5. `export_tt` writes a Tiny Tapeout folder at `export/tt/`. Nightly CI hardens that export and
   runs Tiny Tapeout's precheck. Siliconsmith never orders or pays for a shuttle; you submit by
   hand if you want silicon.

## Honest limits

- This is a teaching SPI slave, not a full-duplex FIFO or a QSPI flash controller.
- Passing simulation is not working silicon. Layout still has to close, and bring-up on the demo
  board is something you do yourself after the chip comes back.
