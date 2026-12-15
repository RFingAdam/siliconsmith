# SPDX-FileCopyrightText: 2026 Adam Engelbrecht
# SPDX-License-Identifier: AGPL-3.0-or-later

"""Butterworth-Van Dyke (BVD) and modified-BVD (mBVD) one-port resonators.

BVD is the lumped equivalent circuit of a piezoelectric resonator near one
thickness mode: the clamped capacitance `C0` in parallel with the motional arm
`R1-L1-C1`.

    o----+--------+----o
         |        |
        C0       R1
         |        |
         |       L1
         |        |
         |       C1
         |        |
         +--------+

Closed forms used here, with ωs = 1/√(L1 C1) and ωp = ωs √(1 + C1/C0):

- fs = ωs / 2π, fp = ωp / 2π
- Qs = ωs L1 / R1  (infinity when R1 = 0)
- Zin(ω) = 1 / (jω C0 + 1 / (R1 + jω L1 + 1/(jω C1)))

The modified circuit (Larson et al., IEEE Ultrason. Symp. 2000) adds electrode
resistance `Rs` in series with the one-port and dielectric loss `R0` in series
with `C0`. When both extras are zero, mBVD reduces to BVD.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

from siliconsmith.acoustic import _check


def _motional(c0: float, fs: float, fp: float, q_s: float) -> tuple[float, float, float]:
    """C1, L1, R1 from fs, fp, C0 and the series quality factor."""
    _check.positive("fs", fs)
    _check.positive("fp", fp)
    _check.positive("c0", c0)
    _check.quality("q_s", q_s)
    if fp <= fs:
        raise ValueError("fp must be greater than fs")
    c1 = c0 * ((fp / fs) ** 2 - 1.0)
    omega = 2.0 * math.pi * fs
    l1 = 1.0 / (omega * omega * c1)
    r1 = 0.0 if math.isinf(q_s) else omega * l1 / q_s
    return c1, l1, r1


@dataclass(frozen=True)
class BVD:
    """One-port BVD resonator: C0 in parallel with R1-L1-C1."""

    c0: float
    c1: float
    l1: float
    r1: float

    def __post_init__(self) -> None:
        _check.positive("c0", self.c0)
        _check.positive("c1", self.c1)
        _check.positive("l1", self.l1)
        _check.nonnegative("r1", self.r1)

    @classmethod
    def from_fs_fp(cls, *, fs: float, fp: float, c0: float, q_s: float) -> BVD:
        """Build the motional arm from fs, fp, C0 and Qs."""
        c1, l1, r1 = _motional(c0, fs, fp, q_s)
        return cls(c0=c0, c1=c1, l1=l1, r1=r1)

    @property
    def fs(self) -> float:
        return 1.0 / (2.0 * math.pi * math.sqrt(self.l1 * self.c1))

    @property
    def fp(self) -> float:
        return self.fs * math.sqrt(1.0 + self.c1 / self.c0)

    @property
    def q_s(self) -> float:
        if self.r1 == 0.0:
            return math.inf
        return 2.0 * math.pi * self.fs * self.l1 / self.r1

    def admittance(self, frequency_hz: float) -> complex:
        _check.frequency_hz(frequency_hz)
        omega = 2.0 * math.pi * frequency_hz
        motional = self.r1 + 1j * omega * self.l1 + 1.0 / (1j * omega * self.c1)
        if motional == 0:
            return complex("inf")
        return 1j * omega * self.c0 + 1.0 / motional

    def impedance(self, frequency_hz: float) -> complex:
        y = self.admittance(frequency_hz)
        if y == 0:
            return complex("inf")
        return 1.0 / y


@dataclass(frozen=True)
class MBVD:
    """Modified BVD: Rs, then (C0-R0) in parallel with R1-L1-C1."""

    c0: float
    c1: float
    l1: float
    r1: float
    r0: float = 0.0
    rs: float = 0.0

    def __post_init__(self) -> None:
        _check.positive("c0", self.c0)
        _check.positive("c1", self.c1)
        _check.positive("l1", self.l1)
        _check.nonnegative("r1", self.r1)
        _check.nonnegative("r0", self.r0)
        _check.nonnegative("rs", self.rs)

    @classmethod
    def from_fs_fp(
        cls,
        *,
        fs: float,
        fp: float,
        c0: float,
        q_s: float,
        r0: float = 0.0,
        rs: float = 0.0,
    ) -> MBVD:
        c1, l1, r1 = _motional(c0, fs, fp, q_s)
        return cls(c0=c0, c1=c1, l1=l1, r1=r1, r0=r0, rs=rs)

    @property
    def fs(self) -> float:
        return 1.0 / (2.0 * math.pi * math.sqrt(self.l1 * self.c1))

    @property
    def fp(self) -> float:
        return self.fs * math.sqrt(1.0 + self.c1 / self.c0)

    @property
    def q_s(self) -> float:
        if self.r1 == 0.0:
            return math.inf
        return 2.0 * math.pi * self.fs * self.l1 / self.r1

    def to_bvd(self) -> BVD:
        if self.r0 != 0.0:
            raise ValueError("r0 must be 0 to reduce mBVD to BVD")
        if self.rs != 0.0:
            raise ValueError("rs must be 0 to reduce mBVD to BVD")
        return BVD(c0=self.c0, c1=self.c1, l1=self.l1, r1=self.r1)

    def impedance(self, frequency_hz: float) -> complex:
        _check.frequency_hz(frequency_hz)
        omega = 2.0 * math.pi * frequency_hz
        dielectric = self.r0 + 1.0 / (1j * omega * self.c0)
        motional = self.r1 + 1j * omega * self.l1 + 1.0 / (1j * omega * self.c1)
        y = 0.0j
        if dielectric != 0:
            y += 1.0 / dielectric
        if motional != 0:
            y += 1.0 / motional
        if y == 0:
            return complex("inf")
        return self.rs + 1.0 / y
