---
name: acoustic-reality
description: Use when asked about SAW or BAW filters, acoustic resonators, Mason or BVD models, Elmer FEM, or openEMS on the acoustic track; this track is simulation only and does not fabricate devices.
---

# Acoustic reality: simulation only

SAW and BAW filters are piezoelectric RF devices. They are not CMOS Tiny Tapeout parts. This track will not fabricate them. There is no open SAW/BAW fab in the toolchain. Success is a documented simulation, not a mask set.

Do not wrap an equivalent circuit in a `tt_um_*` wrapper and call it a filter on silicon. Do not order, submit, or pay for a foundry run. Licenses: `THIRD_PARTY_LICENSES.md`.

## What SAW and BAW devices are

A piezoelectric crystal turns an electric field into mechanical strain, and the reverse. SAW and BAW filters use that to make a high-Q RF resonator from a sound wave in a solid, then wire several resonators as a ladder or lattice.

- **SAW** (surface acoustic wave): metal interdigital transducers on a piezoelectric wafer (lithium tantalate, lithium niobate, quartz, and similar) launch a wave that stays near the surface.
- **BAW** (bulk acoustic wave): a thin piezoelectric film (aluminium nitride, aluminium scandium nitride, and similar) vibrates through its thickness. FBAR and SMR are the usual forms.

Industry designs these with acoustic FEM, COM models, and commercial tools. That is not a CMOS standard-cell flow. See `explain('SAW')` and `explain('BAW')`.

## Why they are not Tiny Tapeout parts

Tiny Tapeout shuttles are CMOS (sky130, GF180) or SiGe BiCMOS (IHP SG13G2). Those PDKs have transistors, resistors and capacitors. They do not have a piezoelectric film, a lithium-tantalate wafer, or the cavity etch a BAW FBAR needs.

Analog tiles ([Tiny Tapeout analog specs](https://tinytapeout.com/specs/analog/)) are still CMOS analog on the same die: op-amps, oscillators, simple RF blocks. They are not SAW or BAW devices. The pads and the package are not an acoustic process.

A SAW/BAW filter is not a Tiny Tapeout submission, digital or analog.

## This track does not fabricate

There is no open SAW/BAW foundry in this project. Do not talk as if a simulation is a mask set. Do not place an order or submit a shuttle. Dedicated MEMS and acoustic fabs exist in industry; they are not in this toolchain, and this project does not submit to them.

The owner-facing note is `docs/acoustic-reality.md`.

## Mason and BVD are our equivalent circuits

Mason and Butterworth-Van Dyke (BVD) are **equivalent-circuit models we implement**, not process design kits and not third-party programs. Code: `src/siliconsmith/acoustic/` (AGPL-3.0-or-later). Parameter sets are electrical (fs, fp, C0, C1, L1, R1), not a PDK.

- **BVD**: clamped capacitance C0 in parallel with motional R1-L1-C1 around one resonance. mBVD (Larson et al., IEEE Ultrason. Symp. 2000) adds electrode Rs and dielectric R0.
- **Mason**: 1-D thickness-mode plate with free faces. Zin(ω) = [1 − kt² tan(φ)/φ] / (j ω C0). That includes odd thickness harmonics a single BVD arm misses.

Use them for impedance and S-parameter circuit studies. They are not a layout and not something Tiny Tapeout can make. There is no MCP tool for them yet. Do not invent `bvd_model` or `run_fem` calls.

## Elmer may do piezoelectric FEM (S1)

[Elmer FEM](https://github.com/ElmerCSC/elmerfem) is GPL-2.0-or-later. Call its binaries as an external process only; never import or vendor them. Its electrostatics solver can couple to elasticity with piezoelectric coefficients.

**Whether that path can mesh a simple acoustic resonator and return a plausible response is unverified until S1.** S1 either lands a reproducible example or documents the failure. Do not claim Elmer has already simulated a SAW or BAW device here.

## openEMS is EM FDTD, not piezo

[openEMS](https://github.com/thliebig/openEMS) is an **electromagnetic** FDTD solver (its README: a 3-D FDTD solver for electromagnetic wave propagation). It is the right tool for EM passives in the analog track (an inductor, a line, a matching network).

It is **not** a piezoelectric acoustic solver. It has no piezo constitutive law. It does not simulate piezoelectric SAW/BAW devices and does not propagate SAW or BAW. Do not advertise it as a SAW/BAW device simulator.

S1-2 does not add a live openEMS run on this track. A related EM structure (IDT electrodes, a feed, a cavity) would still be electromagnetics of metal, not the acoustic wave, and openEMS is not in the image yet. The written decision is `examples/acoustic/openems-scope/README.md`. The first real openEMS job is analog A3-1 (#30). Do not invent `run_em` on the acoustic track.

## Licenses

Point at `THIRD_PARTY_LICENSES.md` for every tool. Mason and BVD are models we wrote (AGPL-3.0-or-later), not third-party programs. Elmer is GPL-2.0-or-later, openEMS is GPL-3.0, ngspice is mixed BSD; all are external processes only. Never vendor them.
