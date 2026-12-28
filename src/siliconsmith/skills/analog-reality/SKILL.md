---
name: analog-reality
description: Use when the work is analog or RF, when a user asks for a radio or Bluetooth chip, or when you need the split between this digital track and the analog/RF track.
---

# Analog reality

Siliconsmith has three tracks on one MCP server and one toolchain: digital (this loop), analog/RF, and acoustic (simulation only). Analog is a real track with GitHub issues, MCP tools and a Tiny Tapeout analog export. It is not "docs only". The analog tools are not in this install yet; until they appear in the tool list, point the owner at those issues rather than inventing a flow.

A working 2.4 GHz Bluetooth radio is a **non-goal**, especially on a Tiny Tapeout analog tile. The owner-facing architecture note is `docs/analog-reality.md`.

## Digital and analog are different halves

A Bluetooth-style chip splits in two. That split is how this repo is organised, not a claim that we will build a radio.

- **Digital half:** CPU, memory, link-layer/baseband, digital modem (GFSK, filters) and peripherals. That is the RTL → tests → synthesis → layout loop this server already runs. A realistic open-source slice is an NCO/DDS ([M4-3](https://github.com/RFingAdam/siliconsmith/issues/17)), a GFSK modulator, or a small CPU — not a certified stack.
- **RF/analog half:** LNA, mixer, PLL/VCO, PA, ADC/DAC, matching, balun and antenna. That is transistor-level analog: schematic, SPICE, layout, DRC/LVS, parasitics, and EM for passives.

The two halves join on one die. Mixed-signal co-sim is an A4 stretch, not an early milestone.

Digital Tiny Tapeout tiles hold digital logic only (`ui_in`, `uo_out`, `uio_*`). Analog Tiny Tapeout slots are a different template: 1x2 or 2x2 tiles, up to six analog pins `ua[0..5]`, 1.8 V or 3.3 V. Do not put analog transistors on a digital tile, and do not promise a radio from digital RTL.

## How a Bluetooth-style SoC maps onto this repo

This is a map, not a radio. See `docs/analog-reality.md`.

- **NCO/DDS** (`examples/nco`, [M4-3](https://github.com/RFingAdam/siliconsmith/issues/17)): RF-flavoured digital sine. Not a radio. UART, SPI and a tiny CPU (`examples/cpu`) already exist as SoC-style digital slices.
- **Oscillator** through layout ([A2-1](https://github.com/RFingAdam/siliconsmith/issues/27)).
- **VCO** circuit and sim ([A2-2](https://github.com/RFingAdam/siliconsmith/issues/28)).
- **LNA** circuit and sim ([A2-3](https://github.com/RFingAdam/siliconsmith/issues/29)). A Bluetooth-quality 2.4 GHz LNA on a TT analog tile is not the bar.

Mixer, PA and a 2.4 GHz PLL are **not first targets**. Analog MCP tools are not in this install yet. Do not invent them.

## What is realistic on Tiny Tapeout

Tiny Tapeout analog slots exist on sky130 ([analog specs](https://tinytapeout.com/specs/analog/)), with analog templates for GF180 and IHP too. People do build op-amps, comparators, bandgaps, ring oscillators and simple LNAs/VCOs this way.

First analog/RF targets in this repo:

1. A ring oscillator (or similar) through layout (A2-1, #27).
2. A VCO: circuit and sim; layout if it fits (A2-2, #28).
3. An LNA: circuit and sim, with honest bandwidth and noise figures for the PDK (A2-3, #29).
4. Then a Tiny Tapeout analog-tile export of whichever block is cleanest (`export_tt_analog`, #31). The owner submits by hand. Never order or pay.

The open-source analog flow, once A0–A3 land: Xschem → ngspice → Magic or KLayout (CLI) → netgen LVS, plus openEMS for a small EM passive. Those tools are called as external processes, never imported.

## Honest non-goals

- A working 2.4 GHz Bluetooth radio is **not realistic** on a Tiny Tapeout analog tile. Sky130 has limited RF transistor models, Tiny Tapeout's pads and package are not made for GHz signals, and the area is tiny. This is a judgement from the specs, not a measurement. IHP SG13G2 is a more promising open PDK for RF experiments (unverified how well TT's IHP pads handle GHz).
- Do not claim a Bluetooth-quality LNA, PA or PLL on a TT analog tile.
- SAW and BAW filters have **no open fabrication path** in this project. They belong to the acoustic track (`explain('acoustic-reality')`), which is design and simulation only. openEMS is an electromagnetic FDTD solver for analog passives; it is not a piezoelectric acoustic solver. S1-2 does not run it there (`examples/acoustic/openems-scope/README.md`).
- Analog tools that are not in this server's tool list do not exist in this install. Do not run Xschem, ngspice, Magic, netgen or openEMS on the host, and do not pretend a digital `create_project` is an analog project.

## Analog/RF issues, not docs only

The analog/RF track is filed as GitHub issues with label `track:analog-rf`. Read those, and `ISSUES.md`, instead of treating analog as documentation:

- The analog/RF issue list: https://github.com/RFingAdam/siliconsmith/issues?q=is%3Aissue%20label%3Atrack%3Aanalog-rf
- A0 (hello-world sim): analog tools in the image (#22), `create_analog_project` / `run_spice` / `read_spice_plot` (#23), inverter or current mirror (#24).
- A1 (layout): analog DRC (#25), netgen LVS and extraction (#26).
- A2 (blocks): oscillator through layout (#27), VCO (#28), LNA (#29).
- A3: openEMS on a small passive (#30), `export_tt_analog` (#31).
- A4: this architecture note (`docs/analog-reality.md`); optional digital+analog co-sim (#33). Still no radio claim.

When the user asks for analog or RF work, say which of those issues covers it, and that the analog MCP tools land with A0. Do not invent analog tools, and do not call analog "docs only".

When analog tools such as `create_analog_project` appear in this server's tool list, use those. Until then, stay on the digital loop (`explain('chip-design-loop')`) unless the owner is working the analog issues themselves.
