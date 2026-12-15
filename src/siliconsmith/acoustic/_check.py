# SPDX-FileCopyrightText: 2026 Adam Engelbrecht
# SPDX-License-Identifier: AGPL-3.0-or-later

"""Shared parameter checks for the acoustic equivalent-circuit models."""

from __future__ import annotations

import math


def positive(name: str, value: float) -> None:
    if not math.isfinite(value) or value <= 0.0:
        raise ValueError(f"{name} must be a finite number greater than 0")


def nonnegative(name: str, value: float) -> None:
    if not math.isfinite(value) or value < 0.0:
        raise ValueError(f"{name} must be a finite number >= 0")


def quality(name: str, value: float) -> None:
    if value == math.inf:
        return
    if not math.isfinite(value) or value <= 0.0:
        raise ValueError(f"{name} must be greater than 0, or infinity")


def frequency_hz(value: float) -> None:
    if not math.isfinite(value) or value <= 0.0:
        raise ValueError("frequency must be a finite number greater than 0")
