# SPDX-FileCopyrightText: 2026 Adam Engelbrecht
# SPDX-License-Identifier: AGPL-3.0-or-later

"""One-dimensional thickness-mode Mason model of a piezoelectric plate.

Both acoustic faces are traction-free. The electrical input impedance is

    Zin(ω) = [1 - kt² tan(φ) / φ] / (j ω C0)

with φ = (π/2) (f / fp). C0 is the clamped capacitance, fp is the half-wave
(parallel) frequency of the fundamental, and kt² is the thickness coupling.

The IEEE relation between the lossless series and parallel frequencies of the
fundamental is

    kt² = (π/2) (fs / fp) / tan(π fs / (2 fp))

Optional mechanical loss uses a complex phase φ → φ (1 - j / (2 Qm)), a
first-order model of a complex wave speed. This is an equivalent-circuit
model for simulation; it is not a fabrication path.
"""

from __future__ import annotations

import cmath
import math
from dataclasses import dataclass

from siliconsmith.acoustic import _check

_POLE_COS = 1e-16
_SERIES_ITERS = 80


def thickness_coupling(fs: float, fp: float) -> float:
    """IEEE thickness coupling kt² from the fundamental fs and fp."""
    _check.positive("fs", fs)
    _check.positive("fp", fp)
    if not 0.0 < fs < fp:
        raise ValueError("fs must be in (0, fp)")
    ratio = fs / fp
    angle = 0.5 * math.pi * ratio
    tan_angle = math.tan(angle)
    if tan_angle <= 0.0:
        raise ValueError("kt2 is undefined for this fs/fp pair")
    kt2 = (0.5 * math.pi * ratio) / tan_angle
    if not 0.0 < kt2 < 1.0:
        raise ValueError("kt2 must be in (0, 1) for this fs/fp pair")
    return kt2


def _tan_over_phi(phi: complex) -> complex:
    """tan(φ) / φ, with the φ → 0 limit equal to 1 and poles kept finite."""
    if abs(phi) < 1e-15:
        return 1.0 + 0.0j
    cosine = cmath.cos(phi)
    if abs(cosine) < _POLE_COS:
        # Pole of tan(φ): return a huge value whose real part has the right sign.
        sine = cmath.sin(phi)
        direction = sine / phi
        magnitude = 1.0 / _POLE_COS
        if direction.real < 0.0:
            magnitude = -magnitude
        return complex(magnitude, 0.0)
    return cmath.sin(phi) / cosine / phi


@dataclass(frozen=True)
class Mason:
    """Thickness-extensional Mason one-port with free acoustic faces."""

    c0: float
    kt2: float
    fp: float
    q_m: float | None = None

    def __post_init__(self) -> None:
        _check.positive("c0", self.c0)
        if not 0.0 < self.kt2 < 1.0:
            raise ValueError("kt2 must be in (0, 1)")
        _check.positive("fp", self.fp)
        if self.q_m is not None:
            _check.quality("q_m", self.q_m)

    @classmethod
    def from_fs_fp(cls, *, fs: float, fp: float, c0: float, q_m: float | None = None) -> Mason:
        return cls(c0=c0, kt2=thickness_coupling(fs, fp), fp=fp, q_m=q_m)

    def series_frequency(self) -> float:
        """Lossless fundamental series resonance: tan(φ) = φ / kt², φ in (0, π/2)."""
        lo = 1e-12
        hi = 0.5 * math.pi - 1e-12
        for _ in range(_SERIES_ITERS):
            mid = 0.5 * (lo + hi)
            if self.kt2 * math.tan(mid) > mid:
                hi = mid
            else:
                lo = mid
        phi = 0.5 * (lo + hi)
        return phi * 2.0 * self.fp / math.pi

    def _phase(self, frequency_hz: float) -> complex:
        phi = 0.5 * math.pi * (frequency_hz / self.fp)
        if self.q_m is None:
            return phi + 0.0j
        return phi * (1.0 - 1j / (2.0 * self.q_m))

    def impedance(self, frequency_hz: float) -> complex:
        _check.frequency_hz(frequency_hz)
        omega = 2.0 * math.pi * frequency_hz
        phi = self._phase(frequency_hz)
        return (1.0 - self.kt2 * _tan_over_phi(phi)) / (1j * omega * self.c0)
