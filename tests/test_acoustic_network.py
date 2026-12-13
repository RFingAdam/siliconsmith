# SPDX-FileCopyrightText: 2026 Adam Engelbrecht
# SPDX-License-Identifier: AGPL-3.0-or-later

"""S-parameters and frequency sweeps of the acoustic one-ports."""

from __future__ import annotations

import math

import pytest

from siliconsmith.acoustic import (
    BVD,
    EXAMPLE_C0_F,
    EXAMPLE_F_START_HZ,
    EXAMPLE_F_STOP_HZ,
    EXAMPLE_FP_HZ,
    EXAMPLE_FS_HZ,
    EXAMPLE_N_FREQS,
    example_bvd,
    example_mason,
    example_mbvd,
    frequencies_hz,
    s11,
    sweep,
)


def test_s11_closed_form_for_open_short_and_matched() -> None:
    assert s11(1e12 + 0j, z0=50.0) == pytest.approx(1.0 + 0j, abs=1e-8)
    assert s11(0.0 + 0j, z0=50.0) == pytest.approx(-1.0 + 0j, abs=1e-15)
    assert s11(50.0 + 0j, z0=50.0) == pytest.approx(0.0 + 0j, abs=1e-15)


def test_s11_matches_the_one_port_formula() -> None:
    z = 12.0 + 34.0j
    z0 = 50.0
    assert s11(z, z0=z0) == pytest.approx((z - z0) / (z + z0), rel=1e-15)


def test_lossless_bvd_s11_sits_on_the_unit_circle() -> None:
    bvd = BVD.from_fs_fp(fs=EXAMPLE_FS_HZ, fp=EXAMPLE_FP_HZ, c0=EXAMPLE_C0_F, q_s=math.inf)
    for frequency_hz in (0.5e9, 0.9e9, 1.2e9, 2.0e9):
        gamma = s11(bvd.impedance(frequency_hz))
        assert abs(gamma) == pytest.approx(1.0, rel=1e-10)


def test_example_sweep_covers_the_documented_range() -> None:
    bvd = example_bvd()
    assert bvd.fs == pytest.approx(EXAMPLE_FS_HZ)
    assert bvd.fp == pytest.approx(EXAMPLE_FP_HZ)
    freqs = frequencies_hz(EXAMPLE_F_START_HZ, EXAMPLE_F_STOP_HZ, EXAMPLE_N_FREQS)
    response = sweep(bvd, freqs, z0=50.0)
    assert response.frequency_hz[0] == EXAMPLE_F_START_HZ
    assert response.frequency_hz[-1] == EXAMPLE_F_STOP_HZ
    assert len(response.frequency_hz) == EXAMPLE_N_FREQS
    assert len(response.impedance_ohm) == EXAMPLE_N_FREQS
    assert len(response.s11) == EXAMPLE_N_FREQS
    assert response.z0_ohm == 50.0
    i_mid = EXAMPLE_N_FREQS // 2
    assert response.impedance_ohm[i_mid] == pytest.approx(
        bvd.impedance(response.frequency_hz[i_mid]), rel=1e-14
    )
    assert response.s11[i_mid] == pytest.approx(s11(response.impedance_ohm[i_mid]), rel=1e-14)


def test_example_models_share_the_documented_fs_fp_c0() -> None:
    bvd = example_bvd()
    mbvd = example_mbvd()
    mason = example_mason()
    assert bvd.c0 == mbvd.c0 == mason.c0 == EXAMPLE_C0_F
    assert bvd.fs == pytest.approx(EXAMPLE_FS_HZ)
    assert mason.fp == pytest.approx(EXAMPLE_FP_HZ)
    assert mbvd.rs > 0.0 and mbvd.r0 > 0.0


def test_sweep_rejects_non_positive_z0() -> None:
    with pytest.raises(ValueError, match="z0"):
        sweep(example_bvd(), (1e9, 1.1e9), z0=0.0)


def test_frequencies_hz_is_inclusive_and_linear() -> None:
    freqs = frequencies_hz(10.0, 20.0, 5)
    assert freqs == pytest.approx((10.0, 12.5, 15.0, 17.5, 20.0))
