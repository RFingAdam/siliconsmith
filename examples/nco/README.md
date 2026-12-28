<!--
SPDX-FileCopyrightText: 2026 Adam Engelbrecht
SPDX-License-Identifier: Apache-2.0
-->

# PWM and NCO/DDS example

This is a small **numerically controlled oscillator** (NCO), also called a **direct digital
synthesizer** (DDS), plus a **PWM** (pulse-width modulator) that fits on one Tiny Tapeout tile.
The NCO puts an 8-bit digital sine on `uo_out`. The PWM puts a 1-bit pulse on `uio_out[0]`.

It is RF-flavoured digital: the same phase-accumulator idea that radios use to make a tone, shrunk
to a handful of gates. It is **not** a radio, and it does not drive an analog RF pin.

## What it does, in plain English

A digital sine is a list of heights around a circle. Each clock, this chip adds a **frequency
control word** (FCW) to a **phase accumulator**. Think of the accumulator as an angle: a bigger
FCW means the angle jumps further each tick, so the sine repeats sooner (a higher pitch).

Only the top bits of that angle pick a row in a tiny **look-up table** (LUT) of sine heights.
The rest of the bits are still added every clock — they are the fine print that makes the period
come out right. The LUT stores a quarter of a sine wave (16 unsigned magnitudes). The other three
quarters are mirrors and sign flips of that quarter, which is how a cheap DDS fills a full cycle.

**PWM** is a different analog trick on a digital pin. An 8-bit counter runs 0, 1, …, 255, then
wraps. The pin is high while the counter is below a **duty** value you set, and low the rest of
the time. Average that pulse with a low-pass filter (an RC on the board, or your eye watching an
LED) and you get a voltage proportional to the duty. That is a crude 1-bit **DAC**. If the duty
tracked the NCO's sine sample, the filtered PWM pin would be an analog sine — that is how a DAC
would follow this block. Here the duty is set on `ui_in` so you can test PWM on its own.

## RF terms: phase accumulator, spurs, DAC

| Term | What it means here |
| --- | --- |
| Phase accumulator | A 12-bit register. Each clock: `phase <= phase + FCW`. Frequency is `FCW / 4096 × clock`. |
| Frequency control word | The 8-bit addend on `uio_in`. FCW 64 → 64 clocks per sine cycle; FCW 128 → 32 clocks. |
| Phase truncation | The LUT only sees `phase[11:6]`. The dropped bits still accumulate, but the sine steps in 64 coarse angles. That staircase is a source of **spurs**. |
| Amplitude quantization | Each sample is 8 bits around midscale 128. That also makes spurs (harmonics of the tone). |
| Spurs | Extra FFT bins besides the wanted tone. The tests compare the captured spectrum to a Python model of this same LUT (the same bins as `numpy.fft.fft`). They are not claiming a clean analog sine. |
| Nyquist | You need at least two samples per cycle. FCW 128 is 32 samples/cycle, well above that. FCW 255 would be a mess; this teaching block is meant for the two FCWs the tests use. |
| DAC | `uo_out[7:0]` is the parallel digital sample a real DAC would convert. `uio_out[0]` is PWM, a 1-bit DAC if you filter it. This tile has no analog DAC. |

The wanted FFT bin for N captured samples is `N × FCW / 4096`. The tests capture 256 samples, so
FCW 64 peaks in bin 4 and FCW 128 peaks in bin 8.

## Pins

| Pin | Meaning |
| --- | --- |
| `uio_in[7:0]` | Frequency control word (added to the phase accumulator each clock) |
| `uo_out[7:0]` | 8-bit unsigned sine (midscale 128) |
| `ui_in[7:0]` | PWM duty (0 = always low, 255 = high for 255 of every 256 clocks) |
| `uio_out[0]` | PWM output |
| `uio_oe[0]` | Always 1 (this design drives the PWM pin) |

The other `uio` outputs stay 0. `uio[0]` is bidirectional: FCW bit 0 in, PWM out.

## How to try it in Siliconsmith

From a Siliconsmith project root:

1. Create a Verilog project named `nco`.
2. Copy `spec.yaml`, `src/nco.v` and `test/test.py` from this folder over the stubs.
3. `run_tests` on Icarus (and Verilator). The tests check two frequency words (period and
   spectrum against the Python LUT / `numpy.fft` reference) and five PWM duties.
4. `synthesize` to see that it fits a 1x1 tile.
5. `export_tt` writes a Tiny Tapeout folder at `export/tt/`. Nightly CI hardens that export and
   runs Tiny Tapeout's precheck. Siliconsmith never orders or pays for a shuttle; you submit by
   hand if you want silicon.

## Honest limits

- This is a teaching DDS, not a 32-bit radio NCO with dither, a full-sine ROM, or CORDIC.
- Passing simulation is not working silicon. Layout still has to close, and bring-up on the demo
  board is something you do yourself after the chip comes back.
- A 2.4 GHz Bluetooth radio is not realistic on a Tiny Tapeout tile. This block is a digital sine
  at a tiny fraction of the board clock.
