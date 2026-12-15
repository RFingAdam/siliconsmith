# SPDX-FileCopyrightText: 2026 Adam Engelbrecht
# SPDX-License-Identifier: AGPL-3.0-or-later

"""Closed-form checks for the Butterworth-Van Dyke and modified-BVD one-ports."""

from __future__ import annotations

import math

import pytest

from siliconsmith.acoustic import (
    BVD,
    EXAMPLE_C0_F,
    EXAMPLE_FP_HZ,
    EXAMPLE_FS_HZ,
    EXAMPLE_QS,
    MBVD,
)

# Hand values for the documented 1 GHz example (issue #35 parameter set).
_EXAMPLE_C1 = EXAMPLE_C0_F * ((EXAMPLE_FP_HZ / EXAMPLE_FS_HZ) ** 2 - 1)
_EXAMPLE_WS = 2.0 * math.pi * EXAMPLE_FS_HZ
_EXAMPLE_L1 = 1.0 / (_EXAMPLE_WS**2 * _EXAMPLE_C1)
_EXAMPLE_R1 = _EXAMPLE_WS * _EXAMPLE_L1 / EXAMPLE_QS


def test_bvd_from_lumped_fs_fp_and_q_match_closed_form() -> None:
    bvd = BVD(c0=2e-12, c1=1e-13, l1=2e-7, r1=1.5)
    fs = 1.0 / (2.0 * math.pi * math.sqrt(bvd.l1 * bvd.c1))
    fp = fs * math.sqrt(1.0 + bvd.c1 / bvd.c0)
    qs = 2.0 * math.pi * fs * bvd.l1 / bvd.r1
    assert bvd.fs == pytest.approx(fs, rel=1e-15)
    assert bvd.fp == pytest.approx(fp, rel=1e-15)
    assert bvd.q_s == pytest.approx(qs, rel=1e-15)


def test_bvd_from_fs_fp_rebuilds_c1_l1_r1() -> None:
    bvd = BVD.from_fs_fp(fs=EXAMPLE_FS_HZ, fp=EXAMPLE_FP_HZ, c0=EXAMPLE_C0_F, q_s=EXAMPLE_QS)
    assert bvd.c0 == pytest.approx(EXAMPLE_C0_F)
    assert bvd.c1 == pytest.approx(_EXAMPLE_C1, rel=1e-15)
    assert bvd.l1 == pytest.approx(_EXAMPLE_L1, rel=1e-15)
    assert bvd.r1 == pytest.approx(_EXAMPLE_R1, rel=1e-15)
    assert bvd.fs == pytest.approx(EXAMPLE_FS_HZ, rel=1e-14)
    assert bvd.fp == pytest.approx(EXAMPLE_FP_HZ, rel=1e-14)
    assert bvd.q_s == pytest.approx(EXAMPLE_QS, rel=1e-14)


def test_bvd_impedance_matches_parallel_c0_and_motional_arm() -> None:
    bvd = BVD(c0=2e-12, c1=1e-13, l1=1e-7, r1=2.0)
    frequency_hz = 8.5e8
    omega = 2.0 * math.pi * frequency_hz
    motional = bvd.r1 + 1j * omega * bvd.l1 + 1.0 / (1j * omega * bvd.c1)
    admittance = 1j * omega * bvd.c0 + 1.0 / motional
    assert bvd.impedance(frequency_hz) == pytest.approx(1.0 / admittance, rel=1e-14, abs=1e-18)
    assert bvd.admittance(frequency_hz) == pytest.approx(admittance, rel=1e-14, abs=1e-18)


def test_bvd_at_series_resonance_is_r1_in_parallel_with_c0() -> None:
    bvd = BVD.from_fs_fp(fs=EXAMPLE_FS_HZ, fp=EXAMPLE_FP_HZ, c0=EXAMPLE_C0_F, q_s=EXAMPLE_QS)
    omega = 2.0 * math.pi * bvd.fs
    expected = 1.0 / (1.0 / bvd.r1 + 1j * omega * bvd.c0)
    assert bvd.impedance(bvd.fs) == pytest.approx(expected, rel=1e-12, abs=1e-18)


def test_bvd_low_frequency_looks_like_c0_plus_c1() -> None:
    bvd = BVD(c0=2e-12, c1=5e-13, l1=1e-6, r1=0.1)
    frequency_hz = 1.0e5
    omega = 2.0 * math.pi * frequency_hz
    expected = 1.0 / (1j * omega * (bvd.c0 + bvd.c1))
    assert bvd.impedance(frequency_hz) == pytest.approx(expected, rel=1e-6)


def test_bvd_high_frequency_looks_like_c0() -> None:
    bvd = BVD(c0=2e-12, c1=5e-13, l1=1e-6, r1=0.1)
    frequency_hz = 1.0e12
    omega = 2.0 * math.pi * frequency_hz
    expected = 1.0 / (1j * omega * bvd.c0)
    assert bvd.impedance(frequency_hz) == pytest.approx(expected, rel=1e-6)


def test_lossless_bvd_is_a_short_at_fs_and_open_at_fp() -> None:
    bvd = BVD.from_fs_fp(fs=EXAMPLE_FS_HZ, fp=EXAMPLE_FP_HZ, c0=EXAMPLE_C0_F, q_s=math.inf)
    assert abs(bvd.impedance(bvd.fs)) < 1e-6
    assert abs(bvd.impedance(bvd.fp)) > 1e6


def test_mbvd_matches_bvd_when_rs_and_r0_are_zero() -> None:
    bvd = BVD.from_fs_fp(fs=EXAMPLE_FS_HZ, fp=EXAMPLE_FP_HZ, c0=EXAMPLE_C0_F, q_s=EXAMPLE_QS)
    mbvd = MBVD(c0=bvd.c0, c1=bvd.c1, l1=bvd.l1, r1=bvd.r1, r0=0.0, rs=0.0)
    frequency_hz = 1.02e9
    assert mbvd.impedance(frequency_hz) == pytest.approx(bvd.impedance(frequency_hz), rel=1e-14)
    assert mbvd.to_bvd() == bvd


def test_mbvd_impedance_matches_larson_closed_form() -> None:
    mbvd = MBVD(c0=1.5e-12, c1=1.5e-13, l1=1.6e-7, r1=1.2, r0=0.4, rs=0.8)
    frequency_hz = 9.7e8
    omega = 2.0 * math.pi * frequency_hz
    dielectric = mbvd.r0 + 1.0 / (1j * omega * mbvd.c0)
    motional = mbvd.r1 + 1j * omega * mbvd.l1 + 1.0 / (1j * omega * mbvd.c1)
    expected = mbvd.rs + 1.0 / (1.0 / dielectric + 1.0 / motional)
    assert mbvd.impedance(frequency_hz) == pytest.approx(expected, rel=1e-14, abs=1e-18)


def test_mbvd_high_frequency_tends_to_rs_plus_r0() -> None:
    mbvd = MBVD(c0=1.5e-12, c1=1.5e-13, l1=1.6e-7, r1=1.2, r0=0.4, rs=0.8)
    z = mbvd.impedance(1.0e15)
    assert z.real == pytest.approx(mbvd.rs + mbvd.r0, rel=1e-6)
    assert abs(z.imag) < 1e-3


def test_mbvd_from_fs_fp_keeps_rs_r0() -> None:
    mbvd = MBVD.from_fs_fp(
        fs=EXAMPLE_FS_HZ,
        fp=EXAMPLE_FP_HZ,
        c0=EXAMPLE_C0_F,
        q_s=EXAMPLE_QS,
        r0=0.3,
        rs=0.9,
    )
    assert mbvd.r0 == 0.3
    assert mbvd.rs == 0.9
    assert mbvd.fs == pytest.approx(EXAMPLE_FS_HZ, rel=1e-14)
    assert mbvd.fp == pytest.approx(EXAMPLE_FP_HZ, rel=1e-14)


@pytest.mark.parametrize(
    ("kwargs", "match"),
    [
        ({"c0": 0.0, "c1": 1e-13, "l1": 1e-7, "r1": 1.0}, "c0"),
        ({"c0": 1e-12, "c1": -1e-13, "l1": 1e-7, "r1": 1.0}, "c1"),
        ({"c0": 1e-12, "c1": 1e-13, "l1": 0.0, "r1": 1.0}, "l1"),
        ({"c0": 1e-12, "c1": 1e-13, "l1": 1e-7, "r1": -0.1}, "r1"),
    ],
)
def test_bvd_rejects_non_physical_elements(kwargs: dict[str, float], match: str) -> None:
    with pytest.raises(ValueError, match=match):
        BVD(**kwargs)


def test_from_fs_fp_rejects_fp_at_or_below_fs() -> None:
    with pytest.raises(ValueError, match="fp"):
        BVD.from_fs_fp(fs=1e9, fp=1e9, c0=1e-12, q_s=100.0)


def test_mbvd_to_bvd_rejects_nonzero_rs_or_r0() -> None:
    mbvd = MBVD(c0=1e-12, c1=1e-13, l1=1e-7, r1=1.0, r0=0.1, rs=0.0)
    with pytest.raises(ValueError, match="r0"):
        mbvd.to_bvd()
