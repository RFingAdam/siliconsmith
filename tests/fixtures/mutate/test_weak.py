# SPDX-FileCopyrightText: 2026 Adam Engelbrecht
# SPDX-License-Identifier: AGPL-3.0-or-later

"""A test that passes no matter what the design does. The mutation check should call this weak."""

import cocotb


@cocotb.test()
async def test_does_nothing(dut):
    """Covers: R1"""
    assert True
