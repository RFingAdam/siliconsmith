# SPDX-FileCopyrightText: 2026 Adam Engelbrecht
# SPDX-License-Identifier: AGPL-3.0-or-later

"""Closed-form checks for the one-dimensional thickness-mode Mason resonator."""

from __future__ import annotations

import cmath
import math

import pytest

from siliconsmith.acoustic import (
    BVD,
    EXAMPLE_C0_F,
    EXAMPLE_FP_HZ,
    EXAMPLE_FS_HZ,
    EXAMPLE_QS,
    Mason,
    thickness_coupling,
)


def test_ieee_thickness_coupling_round_trips_with_series_frequency() -> None:
    kt2 = thickness_coupling(EXAMPLE_FS_HZ, EXAMPLE_FP_HZ)
    # kt^2 = (π/2)(fs/fp) / tan(π fs / (2 fp))
    ratio = EXAMPLE_FS_HZ / EXAMPLE_FP_HZ
    expected = (0.5 * math.pi * ratio) / math.tan(0.5 * math.pi * ratio)
    assert kt2 == pytest.approx(expected, rel=1e-15)
    assert 0.0 < kt2 < 1.0
    mason = Mason.from_fs_fp(fs=EXAMPLE_FS_HZ, fp=EXAMPLE_FP_HZ, c0=EXAMPLE_C0_F)
    assert mason.kt2 == pytest.approx(kt2, rel=1e-15)
    assert mason.series_frequency() == pytest.approx(EXAMPLE_FS_HZ, rel=1e-12)


def test_mason_low_frequency_is_the_free_capacitance() -> None:
    mason = Mason.from_fs_fp(fs=EXAMPLE_FS_HZ, fp=EXAMPLE_FP_HZ, c0=EXAMPLE_C0_F)
    frequency_hz = 1.0e5
    omega = 2.0 * math.pi * frequency_hz
    # Z → (1 - kt^2) / (j ω C0) = 1 / (j ω C^T), C^T = C0 / (1 - kt^2)
    expected = (1.0 - mason.kt2) / (1j * omega * mason.c0)
    assert mason.impedance(frequency_hz) == pytest.approx(expected, rel=1e-8)


def test_lossless_mason_impedance_matches_tan_formula() -> None:
    mason = Mason.from_fs_fp(fs=EXAMPLE_FS_HZ, fp=EXAMPLE_FP_HZ, c0=EXAMPLE_C0_F)
    frequency_hz = 0.97e9
    omega = 2.0 * math.pi * frequency_hz
    phi = 0.5 * math.pi * frequency_hz / mason.fp
    expected = (1.0 - mason.kt2 * math.tan(phi) / phi) / (1j * omega * mason.c0)
    assert mason.impedance(frequency_hz) == pytest.approx(expected, rel=1e-12, abs=1e-18)


def test_lossless_mason_is_a_short_at_fs_and_open_at_fp() -> None:
    mason = Mason.from_fs_fp(fs=EXAMPLE_FS_HZ, fp=EXAMPLE_FP_HZ, c0=EXAMPLE_C0_F)
    assert abs(mason.impedance(mason.series_frequency())) < 1e-3
    assert abs(mason.impedance(mason.fp)) > 1e6


def test_mason_has_a_parallel_pole_at_the_third_harmonic() -> None:
    mason = Mason.from_fs_fp(fs=EXAMPLE_FS_HZ, fp=EXAMPLE_FP_HZ, c0=EXAMPLE_C0_F)
    # φ = 3π/2 at f = 3 fp: tan φ diverges, so |Z| is huge. BVD has no such pole.
    z_third = mason.impedance(3.0 * mason.fp)
    bvd = BVD.from_fs_fp(fs=EXAMPLE_FS_HZ, fp=EXAMPLE_FP_HZ, c0=EXAMPLE_C0_F, q_s=math.inf)
    z_bvd = bvd.impedance(3.0 * mason.fp)
    assert abs(z_third) > 1e6
    assert abs(z_bvd) < 100.0


def test_lossy_mason_uses_complex_phase() -> None:
    mason = Mason.from_fs_fp(fs=EXAMPLE_FS_HZ, fp=EXAMPLE_FP_HZ, c0=EXAMPLE_C0_F, q_m=EXAMPLE_QS)
    frequency_hz = 1.01e9
    omega = 2.0 * math.pi * frequency_hz
    phi = 0.5 * math.pi * (frequency_hz / mason.fp) * (1.0 - 1j / (2.0 * EXAMPLE_QS))
    tan_over_phi = cmath.tan(phi) / phi
    expected = (1.0 - mason.kt2 * tan_over_phi) / (1j * omega * mason.c0)
    assert mason.impedance(frequency_hz) == pytest.approx(expected, rel=1e-12, abs=1e-18)
    assert mason.impedance(frequency_hz).real > 0.0


def test_mason_near_fundamental_tracks_a_fitted_bvd() -> None:
    mason = Mason.from_fs_fp(fs=EXAMPLE_FS_HZ, fp=EXAMPLE_FP_HZ, c0=EXAMPLE_C0_F, q_m=EXAMPLE_QS)
    bvd = BVD.from_fs_fp(fs=EXAMPLE_FS_HZ, fp=EXAMPLE_FP_HZ, c0=EXAMPLE_C0_F, q_s=EXAMPLE_QS)
    frequency_hz = EXAMPLE_FS_HZ * 1.002
    z_m = mason.impedance(frequency_hz)
    z_b = bvd.impedance(frequency_hz)
    assert z_m == pytest.approx(z_b, rel=0.15)


def test_thickness_coupling_rejects_fs_outside_open_interval_to_fp() -> None:
    with pytest.raises(ValueError, match="fs"):
        thickness_coupling(1.05e9, 1.05e9)
    with pytest.raises(ValueError, match="kt2"):
        Mason(c0=1e-12, kt2=1.2, fp=1e9)


def test_mason_rejects_non_positive_frequency() -> None:
    mason = Mason.from_fs_fp(fs=EXAMPLE_FS_HZ, fp=EXAMPLE_FP_HZ, c0=EXAMPLE_C0_F)
    with pytest.raises(ValueError, match="frequency"):
        mason.impedance(0.0)
