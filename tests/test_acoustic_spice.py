# SPDX-FileCopyrightText: 2026 Adam Engelbrecht
# SPDX-License-Identifier: AGPL-3.0-or-later

"""ngspice subcircuits emitted from the BVD and mBVD models."""

from __future__ import annotations

from siliconsmith.acoustic import example_bvd, example_mbvd
from siliconsmith.acoustic.spice import bvd_subcircuit, mbvd_subcircuit

_APACHE = "SPDX-License-" + "Identifier: Apache-2.0"


def test_bvd_subcircuit_carries_the_lumped_values_and_an_apache_header() -> None:
    bvd = example_bvd()
    text = bvd_subcircuit(bvd, name="bvd_resonator")
    assert _APACHE in text
    assert "SPDX-FileCopyrightText: 2026 Adam Engelbrecht" in text
    assert ".subckt bvd_resonator p n" in text
    assert ".ends bvd_resonator" in text
    assert f"{bvd.c0:.12g}" in text
    assert f"{bvd.c1:.12g}" in text
    assert f"{bvd.l1:.12g}" in text
    assert f"{bvd.r1:.12g}" in text
    assert "simulation only" in text.lower()


def test_mbvd_subcircuit_includes_rs_and_r0() -> None:
    mbvd = example_mbvd()
    text = mbvd_subcircuit(mbvd, name="mbvd_resonator")
    assert _APACHE in text
    assert ".subckt mbvd_resonator p n" in text
    assert f"{mbvd.rs:.12g}" in text
    assert f"{mbvd.r0:.12g}" in text
    assert f"{mbvd.c0:.12g}" in text
    assert f"{mbvd.r1:.12g}" in text
    assert f"{mbvd.l1:.12g}" in text
    assert f"{mbvd.c1:.12g}" in text
