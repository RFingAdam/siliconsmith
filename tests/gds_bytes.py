# SPDX-FileCopyrightText: 2026 Adam Engelbrecht
# SPDX-License-Identifier: AGPL-3.0-or-later

"""A tiny valid GDSII stream, generated in tests so the repo never commits a layout binary."""

from __future__ import annotations

import struct
from pathlib import Path

# 1x1 RGB PNG, so a stub klayout and FakeRunner can write a real image without Qt.
MINIMAL_PNG = (
    b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01"
    b"\x08\x02\x00\x00\x00\x90wS\xde\x00\x00\x00\x0cIDATx\x9cc\xf8\x0f"
    b"\x00\x00\x01\x01\x00\x05\x18\xd8N\x00\x00\x00\x00IEND\xaeB`\x82"
)
MINIMAL_SVG = '<svg xmlns="http://www.w3.org/2000/svg" width="8" height="8"/>\n'
PNG_MAGIC = b"\x89PNG\r\n\x1a\n"


def _record(rtype: int, dtype: int, payload: bytes = b"") -> bytes:
    if len(payload) % 2:
        payload += b"\0"
    return struct.pack(">HBB", 4 + len(payload), rtype, dtype) + payload


def _ascii(text: str) -> bytes:
    data = text.encode("ascii")
    return data if len(data) % 2 == 0 else data + b"\0"


def _real8(value: float) -> bytes:
    if value == 0.0:
        return b"\x00" * 8
    sign = 0x80 if value < 0 else 0
    mag = abs(value)
    exp = 0
    while mag >= 1.0:
        mag /= 16.0
        exp += 1
    while mag < 0.0625:
        mag *= 16.0
        exp -= 1
    mantissa = int(mag * (1 << 56) + 0.5)
    if mantissa >= (1 << 56):
        mantissa >>= 4
        exp += 1
    return bytes([sign | ((exp + 64) & 0x7F)]) + mantissa.to_bytes(7, "big")


def minimal_gds(*, name: str = "TOP", layer: int = 64, datatype: int = 20) -> bytes:
    """One closed 10 µm rectangle (sky130 met1 is layer 64 / datatype 20)."""
    time = struct.pack(">12h", *([2026, 1, 1, 0, 0, 0] * 2))
    xy = struct.pack(">10i", 0, 0, 10_000, 0, 10_000, 10_000, 0, 10_000, 0, 0)
    return b"".join(
        [
            _record(0x00, 0x02, struct.pack(">h", 600)),
            _record(0x01, 0x02, time),
            _record(0x02, 0x06, _ascii("LIB")),
            _record(0x03, 0x05, _real8(1e-3) + _real8(1e-9)),
            _record(0x05, 0x02, time),
            _record(0x06, 0x06, _ascii(name)),
            _record(0x08, 0x00),
            _record(0x0D, 0x02, struct.pack(">h", layer)),
            _record(0x0E, 0x02, struct.pack(">h", datatype)),
            _record(0x10, 0x03, xy),
            _record(0x11, 0x00),
            _record(0x07, 0x00),
            _record(0x04, 0x00),
        ]
    )


def write_minimal_gds(path: Path, **kwargs: str | int) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(minimal_gds(**kwargs))  # type: ignore[arg-type]
    return path
