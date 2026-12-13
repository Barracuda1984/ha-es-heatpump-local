"""Frames for the tests: real values captured from a panel (software 218), anonymised identity.

The values come from the developer's heat pump during a hot water cycle. The
identity is replaced by a made-up, locally administered MAC; the CRC is
recomputed by ``build_frame``.
"""

from __future__ import annotations

import struct

from custom_components.amitime_local.protocol import crc16_modbus

IDENTITY = bytes.fromhex("01020000000001") + b"\x01"
MAC = "02:00:00:00:00:01"

LIVE_VALUES = (
    0.0, 0.0, 1.0, 0.0, 0.0, 53.87, 51.28, 51.3, 40.0, 33.01,
    18.8, 18.35, 18.3, 0.0, 0.0, 0.0, 1.0, 0.0, 0.0, 0.0,
    1.0, 69.0, 328.0, 33.7, 5.7, -0.42, 92.91, -4.9, -4.9, 638.0,
    642.0, 8.8, 234.0, 0.0, 1.0, 1.0, 0.0, 48.0, 218.0, 10.0,
    0.6500001, 37.64, 9158.0, 0.0, 0.0,
)

SETTINGS_VALUES = (
    1.0, 218.0, 115.0, 4.0, 14.0, 1.0, 1.0, 0.0, 1.0, 0.0,
    16.0, 25.0, 15.0, 60.0, 20.0, 25.0, 7.0, 0.0, 0.0, 2.0,
    1.0, 2.0, 24.0, 1.0, -20.0, -7.0, 2.0, 7.0, 12.0, 40.0,
    38.0, 36.0, 34.0, 32.0, 0.0, 21.0, 22.0, 35.0, 18.0, 42.0,
    0.0, 70.0, 20.0, 120.0, 0.0, 10.0, 10.0, 1.0, 1.0, 0.0,
    1.0, 200.0, 30.0, 1.0, 48.0, 5.0, 0.0, 15.0, 30.0, 90.0,
    6.0, 0.0, 0.0, 0.0, 35.0, 10.0, 0.0, 24.0, 1.0, 41.0,
    35.0, 31.0, 28.0, 25.0, 35.0, 42.0, 18.0, 0.0, 5.0, 1.0,
    8.0, 1.0, 0.0, 0.0, 1.0, 2.0, 1.0, 0.0, 0.0, 10.0,
    1.0, 1.0, 0.0, 0.0, 1.0, 1.0, 0.0, 0.0, 0.0, 0.0,
    0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 6.0, 4.0, 6.0,
    5.0, 12.0, 3.0, 1.0, 1.0, 1.0, 0.0, 100.0, 2.0, 1.0,
    0.0, 0.0, 0.0, 0.0, -20.0, 0.0, -20.0, 0.0, 0.0, -2.0,
    0.0, 0.0, 0.0, 0.0, 1.0, 0.0, 277.0, 5008.0,
)


def build_frame(frame_type: int, values: tuple[float, ...], identity: bytes = IDENTITY) -> bytes:
    """Build a frame the way the panel does (test helper only)."""
    return build_frame_from_payload(
        frame_type, struct.pack(f"<{len(values)}f", *values), identity
    )


def build_frame_from_payload(
    frame_type: int, payload: bytes, identity: bytes = IDENTITY
) -> bytes:
    """Build a frame around raw payload bytes."""
    body = bytes([frame_type, 0, 0]) + payload
    checked = identity + len(body).to_bytes(2, "little") + body
    return b"\xaa\x55" + checked + crc16_modbus(checked).to_bytes(2, "little") + b"\x3a"


def build_fault_frame(
    word0: int, word1: int, count: float, values: tuple[float, ...] = LIVE_VALUES
) -> bytes:
    """Live frame with the fault words (idx 0 and 1, raw u32) and fault count (idx 4) set.

    Seen on the panel: E05 + E06 gave word0 0x00060000 and count 2 (2026-12-12);
    S05 gave word1 0x00040000 and count 0 (2026-12-13).
    """
    rest = list(values[2:])
    rest[2] = count  # idx 4
    return build_frame_from_payload(
        1,
        word0.to_bytes(4, "little")
        + word1.to_bytes(4, "little")
        + struct.pack(f"<{len(rest)}f", *rest),
    )


LIVE_FRAME = build_frame(1, LIVE_VALUES)
SETTINGS_FRAME = build_frame(2, SETTINGS_VALUES)
