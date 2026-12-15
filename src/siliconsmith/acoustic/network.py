# SPDX-FileCopyrightText: 2026 Adam Engelbrecht
# SPDX-License-Identifier: AGPL-3.0-or-later

"""One-port S-parameters and frequency sweeps of acoustic equivalent circuits."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Protocol

from siliconsmith.acoustic import _check


class OnePort(Protocol):
    def impedance(self, frequency_hz: float) -> complex: ...


@dataclass(frozen=True)
class FrequencyResponse:
    """Zin and S11 on a stated frequency grid, referenced to `z0_ohm`."""

    frequency_hz: tuple[float, ...]
    impedance_ohm: tuple[complex, ...]
    s11: tuple[complex, ...]
    z0_ohm: float


def s11(z: complex, z0: float = 50.0) -> complex:
    """One-port reflection coefficient (Z - Z0) / (Z + Z0)."""
    _check.positive("z0", z0)
    return (z - z0) / (z + z0)


def frequencies_hz(start: float, stop: float, n: int) -> tuple[float, ...]:
    """Inclusive linear grid from `start` to `stop` with `n` points."""
    _check.positive("start", start)
    _check.positive("stop", stop)
    if n < 2:
        raise ValueError("n must be at least 2")
    if stop <= start:
        raise ValueError("stop must be greater than start")
    step = (stop - start) / (n - 1)
    return tuple(start + i * step for i in range(n))


def sweep(model: OnePort, frequencies: Sequence[float], z0: float = 50.0) -> FrequencyResponse:
    """Input impedance and S11 of `model` at each frequency, referred to `z0`."""
    _check.positive("z0", z0)
    freqs = tuple(float(f) for f in frequencies)
    impedances = tuple(model.impedance(f) for f in freqs)
    return FrequencyResponse(
        frequency_hz=freqs,
        impedance_ohm=impedances,
        s11=tuple(s11(z, z0=z0) for z in impedances),
        z0_ohm=z0,
    )
