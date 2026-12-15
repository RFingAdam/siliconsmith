# SPDX-FileCopyrightText: 2026 Adam Engelbrecht
# SPDX-License-Identifier: AGPL-3.0-or-later

"""Acoustic equivalent-circuit models (Mason, BVD, mBVD).

These are simulation models for SAW/BAW-style resonators. There is no open fab
path for them in this project. Parameter sets are electrical (fs, fp, C0, C1,
L1, R1), not a process design kit.
"""

from __future__ import annotations

from siliconsmith.acoustic.bvd import BVD, MBVD
from siliconsmith.acoustic.mason import Mason, thickness_coupling
from siliconsmith.acoustic.network import FrequencyResponse, frequencies_hz, s11, sweep

# Documented 1 GHz example used by the S0-2 tests (round numbers, not a device).
# Sweep: 0.90 GHz to 1.20 GHz, 301 points. Port impedance 50 Ω.
EXAMPLE_FS_HZ = 1.0e9
EXAMPLE_FP_HZ = 1.05e9
EXAMPLE_C0_F = 1.5e-12
EXAMPLE_QS = 800.0
EXAMPLE_R0_OHM = 0.5
EXAMPLE_RS_OHM = 1.0
EXAMPLE_F_START_HZ = 0.90e9
EXAMPLE_F_STOP_HZ = 1.20e9
EXAMPLE_N_FREQS = 301
EXAMPLE_Z0_OHM = 50.0


def example_bvd() -> BVD:
    """BVD resonator for the documented 1 GHz parameter set."""
    return BVD.from_fs_fp(fs=EXAMPLE_FS_HZ, fp=EXAMPLE_FP_HZ, c0=EXAMPLE_C0_F, q_s=EXAMPLE_QS)


def example_mbvd() -> MBVD:
    """mBVD resonator for the documented 1 GHz set, with Rs and R0."""
    return MBVD.from_fs_fp(
        fs=EXAMPLE_FS_HZ,
        fp=EXAMPLE_FP_HZ,
        c0=EXAMPLE_C0_F,
        q_s=EXAMPLE_QS,
        r0=EXAMPLE_R0_OHM,
        rs=EXAMPLE_RS_OHM,
    )


def example_mason() -> Mason:
    """Mason resonator for the documented 1 GHz set, with Qm = Qs."""
    return Mason.from_fs_fp(fs=EXAMPLE_FS_HZ, fp=EXAMPLE_FP_HZ, c0=EXAMPLE_C0_F, q_m=EXAMPLE_QS)


__all__ = [
    "BVD",
    "EXAMPLE_C0_F",
    "EXAMPLE_FP_HZ",
    "EXAMPLE_FS_HZ",
    "EXAMPLE_F_START_HZ",
    "EXAMPLE_F_STOP_HZ",
    "EXAMPLE_N_FREQS",
    "EXAMPLE_QS",
    "EXAMPLE_R0_OHM",
    "EXAMPLE_RS_OHM",
    "EXAMPLE_Z0_OHM",
    "MBVD",
    "FrequencyResponse",
    "Mason",
    "example_bvd",
    "example_mason",
    "example_mbvd",
    "frequencies_hz",
    "s11",
    "sweep",
    "thickness_coupling",
]
