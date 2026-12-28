# Bluetooth-style mixed-signal architecture

This is the honest map of a Bluetooth-style SoC onto what this repository can
actually build with open PDKs and Tiny Tapeout. **A working 2.4 GHz Bluetooth
radio is a non-goal**, especially on a Tiny Tapeout analog tile.

The agent playbook is
[`src/siliconsmith/skills/analog-reality/SKILL.md`](../src/siliconsmith/skills/analog-reality/SKILL.md)
(`explain('analog-reality')`). Analog MCP tools (`create_analog_project`,
`run_spice`, …) are **not in the image yet**. Do not invent those tools, and do
not pretend a digital `create_project` is an analog project.

## How a Bluetooth-style SoC splits

A commercial Bluetooth chip is a mixed-signal SoC with two halves on one die:

- **Digital half:** a CPU (often an Arm Cortex-M), memory, the Bluetooth
  link-layer / baseband logic, the modem's digital signal processing (GFSK
  modulation and demodulation, filters) and peripherals (UART, SPI). That half
  *is* the RTL → tests → synthesis → layout loop the digital track already
  automates.
- **RF/analog half:** LNA, mixer, VCO/PLL (a 2.4 GHz frequency synthesizer),
  PA, ADC/DAC, plus the matching network, balun and antenna interface. That
  half is transistor-level analog: schematic, SPICE, layout, DRC/LVS,
  parasitics, and EM for passives.

Joining the two halves on one die, and verifying them together, is an A4
stretch ([A4-2](https://github.com/RFingAdam/siliconsmith/issues/33)), not an
early milestone. This note is the map. It is not a radio.

## Explicit non-goal: a working 2.4 GHz Bluetooth radio

A **working 2.4 GHz Bluetooth radio is not realistic** on a Tiny Tapeout analog
tile. Sky130 is a 130 nm process with limited RF transistor models. Tiny
Tapeout's pads and package are not made for GHz signals, and the area is tiny.
This is a **judgement from the specs, not something we have measured**.

IHP SG13G2 is a SiGe BiCMOS process aimed at RF, so it is the more promising
open PDK for RF experiments *(unverified how well Tiny Tapeout's IHP pads
handle GHz)*. Even there, a certified Bluetooth stack, a 2.4 GHz PLL, a PA
that meets the radio's mask, and a Bluetooth-quality LNA are **not** the bar.

Do not wrap digital RTL in a `tt_um_*` wrapper and call it a radio. Do not
claim a Bluetooth-quality LNA, mixer, VCO/PLL or PA on a TT analog tile.

## What this repo can actually build

Tiny Tapeout digital tiles hold about 1,000 gates each
([FAQ](https://www.tinytapeout.com/faq/)), with up to 8x2 tiles, and the IO
tops out near 66 MHz
([clock spec](https://tinytapeout.com/specs/clock/)). Analog slots are a
different template: 1x2 or 2x2 tiles, up to six analog pins `ua[0..5]`, 1.8 V
or 3.3 V on sky130
([analog specs](https://tinytapeout.com/specs/analog/)), with analog templates
for GF180 and IHP too. Digital tiles hold digital logic only.

| SoC block | Role in a Bluetooth-style chip | What this repo can actually build |
| --- | --- | --- |
| CPU | Host / link-layer control | Tiny RV32E in [`examples/cpu`](../examples/cpu/) ([M4-4](https://github.com/RFingAdam/siliconsmith/issues/18)). Not a Cortex-M, and not a certified stack. |
| UART, SPI | Host peripherals | Landed digital examples: [`examples/uart`](../examples/uart/), [`examples/spi`](../examples/spi/). |
| NCO / DDS | Digital IF / modem-adjacent sine | [`examples/nco`](../examples/nco/) ([M4-3](https://github.com/RFingAdam/siliconsmith/issues/17)): RF-flavoured digital sine on `uo_out`. A DAC that would follow it is analog, and is not this example. |
| Baseband / GFSK modem | Link layer and digital modem | A GFSK modulator is a realistic *slice*, not a filed example. A full Bluetooth stack is out of scope. |
| Oscillator | Clock / VCO precursor | [A2-1](https://github.com/RFingAdam/siliconsmith/issues/27): ring (or similar) through layout on a TT analog tile. |
| VCO | Piece of a PLL / synthesizer | [A2-2](https://github.com/RFingAdam/siliconsmith/issues/28): topology and tuning curve from SPICE; layout if it fits. Not a 2.4 GHz Bluetooth synthesizer. |
| LNA | RX front end | [A2-3](https://github.com/RFingAdam/siliconsmith/issues/29): circuit and sim, honest gain/NF/match for the PDK. A Bluetooth-quality 2.4 GHz LNA on a TT analog tile is not the bar. |
| Mixer | Up / down conversion | Named so the map is complete. **Not a first target.** |
| PA | TX power amplifier | Named so the map is complete. **Not a first target.** Do not claim a Bluetooth-quality PA on a TT analog tile. |
| VCO/PLL at 2.4 GHz | Frequency synthesizer | Not realistic on a TT analog tile. The VCO issue is a simple oscillator study, not a radio synth. |
| Matching, balun, antenna | RF interface | [A3-1](https://github.com/RFingAdam/siliconsmith/issues/30): openEMS on a small EM passive. openEMS is electromagnetic FDTD, not a radio. |
| SAW / BAW filter | RF filter in a phone | Acoustic track, **simulation only**. See [acoustic-reality.md](acoustic-reality.md). No open fab path. |

People do build op-amps, comparators, bandgaps, ring oscillators and simple
LNAs/VCOs on open PDKs this way. That is the realistic analog work. The
open-source analog flow, once A0–A3 land: Xschem → ngspice → Magic or KLayout
(CLI) → netgen LVS, plus openEMS for a small passive. Those tools are external
processes only, never imported. Analog tools are **not in the image** yet
([A0-1](https://github.com/RFingAdam/siliconsmith/issues/22)).

## Digital slices we can try

These are RTL on digital Tiny Tapeout tiles. They are the digital half of the
Bluetooth-style split, not a radio:

- **NCO/DDS** ([`examples/nco`](../examples/nco/),
  [M4-3](https://github.com/RFingAdam/siliconsmith/issues/17)): a digital sine
  from a phase accumulator (LUT) on `uo_out`. This is the RF-flavoured digital
  example. It is not a radio, and it does not drive an analog RF pin.
- **UART** and **SPI**: [`examples/uart`](../examples/uart/),
  [`examples/spi`](../examples/spi/). Peripherals a host would use to talk to a
  modem, not a modem themselves.
- **Tiny CPU** ([`examples/cpu`](../examples/cpu/),
  [M4-4](https://github.com/RFingAdam/siliconsmith/issues/18)): a processor
  core for the "Bluetooth SoC" question. Not a Cortex-M and not a Bluetooth
  stack.

A GFSK modulator or a small FIR/DDC would also fit this half. None of those is
a certified Bluetooth link layer.

## Analog slices we can try

First analog/RF targets, on sky130 and/or IHP, sized with Tiny Tapeout analog
tiles in mind:

1. Ring (or similar) **oscillator** through layout
   ([A2-1](https://github.com/RFingAdam/siliconsmith/issues/27)).
2. **VCO**: circuit and sim; layout if it fits
   ([A2-2](https://github.com/RFingAdam/siliconsmith/issues/28)).
3. **LNA**: circuit and sim, with honest bandwidth and noise figures for the
   PDK ([A2-3](https://github.com/RFingAdam/siliconsmith/issues/29)).
4. Then a Tiny Tapeout analog-tile export of whichever block is cleanest
   (`export_tt_analog`,
   [A3-2](https://github.com/RFingAdam/siliconsmith/issues/31)). The owner
   submits by hand. Never order or pay.

**Mixer, PA and a 2.4 GHz PLL are not first targets.** Mixed-signal co-sim of
digital NCO bits driving a simple analog block is
[A4-2](https://github.com/RFingAdam/siliconsmith/issues/33). Still no radio
claim, and no commercial simulator.

## Acoustic filters are a different track

SAW and BAW devices are piezoelectric RF filters. They are not CMOS Tiny
Tapeout parts, and this project will not fabricate them. See
[acoustic-reality.md](acoustic-reality.md) and `explain('acoustic-reality')`.
