<!--
SPDX-FileCopyrightText: 2026 Adam Engelbrecht
SPDX-License-Identifier: Apache-2.0
-->

# openEMS on the acoustic track: electromagnetic only

[openEMS](https://github.com/thliebig/openEMS) is a free **electromagnetic** field solver. It
uses the FDTD method (finite-difference time-domain): it steps Maxwell's equations forward in
time on a mesh. Its own README calls it a "3-D FDTD solver for electromagnetic wave
propagation."

**openEMS does not simulate piezoelectric SAW/BAW devices.** It is **not** a piezoelectric
acoustic solver. It has no piezoelectric constitutive law. It does not launch or propagate a
surface acoustic wave or a bulk acoustic wave. An openEMS plot of metal fingers is
electromagnetics of the electrodes, not a SAW filter. Do not advertise it as a SAW/BAW
device simulator.

This folder is the S1-2 scope note, not a device. There is no open SAW/BAW fab in this project.
Simulation only. See `explain('acoustic-reality')` and
[`docs/acoustic-reality.md`](../../../docs/acoustic-reality.md).

## What it could compute, and what that would not be

openEMS is the right tool for EM passives on the analog track: an inductor, a transmission
line, or a matching network. That work is [A3-1](https://github.com/RFingAdam/siliconsmith/issues/30).

On this acoustic track, a *related* EM job could look at:

- the metal of an **interdigital transducer** (the finger electrodes that, on a real SAW wafer,
  launch the acoustic wave), as a pair of conductors;
- a **package cavity** around a resonator, as a metal box;
- an RF **feed** into those electrodes.

Any of those would return S-parameters or fields of the *electrical* structure. None of them
is a piezoelectric resonator. The acoustic resonance in a SAW or BAW device is a sound wave in
a crystal or a thin film. Mason and BVD (S0-2, `src/siliconsmith/acoustic/`) model that as a
circuit. Elmer (S1-1) is the candidate piezoelectric FEM solver. openEMS is not.

## Decision: do not run openEMS here

S1-2 allows one small related EM example if it is useful and CI-tolerable, otherwise a short
written decision not to go further. **This is that decision. We do not add a live openEMS
run, mesh, or geometry on the acoustic track.**

Reasons:

1. **openEMS is not in the toolchain image.** Analog/RF A0 and A3 add analog and EM tools.
   Acoustic work must not outrun analog A0. There is no `run_em` MCP tool yet. Do not invent
   one, and do not run openEMS on the host.
2. **FDTD is not CI-tolerable here.** Even a small 3-D mesh is slow, large, and would pull a
   GPL solver into the image before A3-1 has a documented analog-passive job. Unit tests in
   this repo must not start that binary.
3. **A related EM example would look like a SAW simulation when it is not.** Shipping an IDT
   electrode pattern "run with openEMS" on the acoustic track would invite the claim that we
   simulated a SAW device. The honest statement is the one at the top of this file.
4. **The first real openEMS example belongs to analog A3-1 (#30):** a small passive (inductor,
   line, or matching network), called as an external process, with a documented mesh, or a
   written reason the run cannot be automated. That is EM of passives, which is what openEMS
   actually does.

Use the S0 Mason/BVD models for circuit studies. Use S1-1 for piezoelectric FEM, if Elmer
checks out. Use A3-1 when this project actually runs openEMS. Do not wrap a BVD netlist or an
EM electrode plot in a `tt_um_*` wrapper and call it a filter on silicon.

## Licenses

openEMS is GPL-3.0. Call it only as an external process (never import or vendor it). See
[`THIRD_PARTY_LICENSES.md`](../../../THIRD_PARTY_LICENSES.md). This README is Apache-2.0, like
the other examples.
