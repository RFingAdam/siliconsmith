# Acoustic track: simulation only (SAW/BAW)

This is the honest note for the acoustic track. SAW and BAW filters are real
RF devices, used in phones as high-Q filters. **This project will not
fabricate them.** There is no open SAW/BAW fab in the toolchain. The track
is research: equivalent-circuit models now, FEM experiments later, and
nothing that looks like a mask set.

The agent playbook is
[`src/siliconsmith/skills/acoustic-reality/SKILL.md`](../src/siliconsmith/skills/acoustic-reality/SKILL.md)
(`explain('acoustic-reality')`). Licenses for Elmer, openEMS and ngspice
are in [THIRD_PARTY_LICENSES.md](../THIRD_PARTY_LICENSES.md).

## What SAW and BAW devices are

A **piezoelectric** crystal turns an electric field into a mechanical strain
(and the reverse). SAW and BAW filters use that to make a high-Q RF
resonator from a sound wave in a solid, then wire several resonators as a
ladder or lattice filter.

- **SAW** (surface acoustic wave): metal interdigital transducers (IDTs) on
  a piezoelectric wafer (lithium tantalate, lithium niobate, quartz, and
  similar) launch a wave that travels along the surface. The delay and the
  resonance set the filter.
- **BAW** (bulk acoustic wave): a thin piezoelectric film (aluminium
  nitride, aluminium scandium nitride, and similar) vibrates through its
  thickness. Film bulk acoustic resonators (FBAR) and solidly mounted
  resonators (SMR) are the usual forms.

Industry designs these with acoustic finite-element models,
coupling-of-modes (COM) models, and commercial tools. None of that is a
CMOS standard-cell flow.

## Why they are not Tiny Tapeout parts

Tiny Tapeout shuttles are CMOS (sky130, GF180) or SiGe BiCMOS (IHP
SG13G2). Those PDKs have transistors, resistors, capacitors and, on analog
tiles, a few analog pins. They do not have a piezoelectric film module, a
lithium-tantalate wafer, or the cavity etch a BAW FBAR needs.

The analog tiles in Tiny Tapeout's
[analog specs](https://tinytapeout.com/specs/analog/) are still CMOS analog
on the same die: op-amps, oscillators, simple RF blocks. They are not SAW
or BAW devices. The pads and the package are not an acoustic process
either.

A SAW/BAW filter is not a Tiny Tapeout submission, digital or analog. Do
not wrap a BVD netlist in a `tt_um_*` wrapper and call it a filter on
silicon.

## This track does not fabricate anything

There is no open SAW/BAW foundry in this project, and we will not pretend
otherwise. We will not place an order, submit a shuttle, or talk as if a
simulation is a mask set. Success is a documented, reproducible simulation
and honest skills.

Dedicated MEMS and acoustic fabs exist in industry. They are not in this
toolchain, and this project does not submit to them.

## Mason and BVD: equivalent circuits we implement

Mason and Butterworth-Van Dyke (BVD) are **equivalent-circuit models**,
not process design kits and not third-party programs. The implementations
in `src/siliconsmith/acoustic/` are ours (AGPL-3.0-or-later). ngspice
subcircuits the generator writes are Apache-2.0 (see
`OUTPUT-EXCEPTION.md`).

- **BVD**: clamped capacitance C0 in parallel with a motional arm R1-L1-C1
  around one resonance. Build from C0, C1, L1, R1 or from fs, fp, C0 and
  Qs. The modified circuit (mBVD; Larson, Bradley, Wartenberg and Ruby,
  IEEE Ultrasonics Symposium 2000) adds electrode Rs and dielectric R0.
- **Mason**: a one-dimensional thickness-mode plate with free acoustic
  faces. The electrical input impedance is
  Zin(ω) = [1 − kt² tan(φ)/φ] / (j ω C0), with φ = (π/2)(f/fp). That
  captures the odd thickness harmonics a single BVD arm does not. Our
  code uses the IEEE thickness-coupling relation between fs and fp.

These are circuit studies: impedance and S-parameters versus frequency.
They are not a layout, not a film stack, and not something Tiny Tapeout
can make. Parameter sets are electrical (fs, fp, C0, …), not a PDK.

S0-2 landed the Python models and ngspice BVD/mBVD subcircuits. There is
no MCP tool for them yet.

## Elmer FEM: piezoelectric solver to verify in S1

[Elmer FEM](https://github.com/ElmerCSC/elmerfem) is a GPL-2.0-or-later
finite-element program. We would call its binaries as an external process
(never import or vendor them). The electrostatics solver can couple to
the elasticity solver with piezoelectric material coefficients (Elmer's
own `fem/tests/piezo` example is a beam, not a SAW/BAW resonator).

**Whether that path can mesh a simple acoustic resonator and return a
plausible response is unverified until S1.** S1 either produces a
reproducible example or documents the failure with commands and logs. Do
not claim Elmer has already simulated a SAW or BAW device in this
project.

## openEMS is electromagnetic FDTD, not a piezo solver

[openEMS](https://github.com/thliebig/openEMS) is a free electromagnetic
field solver using the FDTD method (the README: "3-D FDTD solver for
electromagnetic wave propagation"). It is the right tool for EM passives
in the analog track (an inductor, a line, a matching network).

It is **not** a piezoelectric acoustic solver. It has no piezo constitutive
law. It does not simulate piezoelectric SAW/BAW devices and does not
propagate SAW or BAW. Do not advertise it as a SAW/BAW device simulator.

S1-2 does not add a live openEMS run on this track. A related EM structure
(IDT electrodes, a feed, a cavity) would still be electromagnetics of metal,
not the acoustic wave; openEMS is not in the image yet; FDTD is not
CI-tolerable here; and shipping that as an acoustic example would look like
a SAW simulation when it is not. The written decision is
[`examples/acoustic/openems-scope/README.md`](../examples/acoustic/openems-scope/README.md).
The first real openEMS job is analog A3-1 (a small passive). Do not invent
`run_em` on the acoustic track.

## Licenses

Point at [THIRD_PARTY_LICENSES.md](../THIRD_PARTY_LICENSES.md) for every
tool:

| What | License (as verified there) | How we use it |
| --- | --- | --- |
| Mason / BVD / mBVD | Our AGPL-3.0-or-later code (models, not programs) | Python and ngspice subcircuits |
| ngspice | Mixed BSD (core); invoked as a binary | Simulate the lumped circuits |
| Elmer FEM | GPL-2.0-or-later | External process only, S1+ |
| openEMS | GPL-3.0 | External process only; EM FDTD |

Never vendor those tools. Never import a GPL library into Siliconsmith.
