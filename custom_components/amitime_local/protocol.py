"""Frame decoder for the data an Amitime heat pump panel pushes through its USR-W600.

No Home Assistant imports: the module is tested on its own.

Frame layout (all observed on panel software 218):

    AA 55 | identity (8) | length (2, LE) | type (1) | reserved (2) | float32 LE × n | CRC (2, LE) | 3A

- identity: ``01`` + the Wi-Fi module's MAC address + ``01``.
- length: number of bytes from the type byte to the end of the payload.
- CRC: CRC16/Modbus over the identity, length, type, reserved bytes and payload.
- type 1: live values (45 floats, every 10 s). Positions 0 and 1 are not floats
  but fault bit fields sent as raw u32 (see ``LIVE_FAULT_WORDS``); ``Frame.raw``
  keeps the payload words as they came.
- type 2: settings (136 or 138 floats, every 60 s). Newer panel software
  appends values, so longer payloads are accepted and the known positions
  stay the same.

The integration only reads this stream; it never builds or sends frames.
"""

from __future__ import annotations

from dataclasses import dataclass
import math
import struct

MAGIC = b"\xaa\x55"
END = 0x3A
HEADER_LEN = 15  # magic, identity, length, type, reserved
TRAILER_LEN = 3  # CRC, terminator
_LENGTH_FIELD_END = 12  # the length field counts from here to the end of the payload
# Longest frame reported anywhere (170 settings values, panel software V2.38) declares
# 683 bytes, per SectorTll/es-heatpump-local; anything far beyond is not a frame.
MAX_DECLARED_LENGTH = 2048

FRAME_TYPE_LIVE = 1
FRAME_TYPE_SETTINGS = 2
# 136 settings values on panel software V2.05 (SectorTll/es-heatpump-local), 138 on 218.
MIN_VALUES = {FRAME_TYPE_LIVE: 45, FRAME_TYPE_SETTINGS: 136}

# Live frame positions for faults. Fault words are bit fields: read them from Frame.raw.
# E05 + E06 (2026-12-12): idx 0 = 0x00060000, idx 4 = 2.
# S05, outdoor unit off (2026-12-13): idx 1 = 0x00040000, idx 4 = 0.
# All 0 in normal operation. Idx 2 (mode) and 3 (heater) are not fault words.
LIVE_FAULT_WORDS = (0, 1)
LIVE_FAULT_COUNT = 4  # number of active E faults (hypothesis; S05 was not counted)


class FrameError(ValueError):
    """A byte sequence that looked like a frame could not be decoded."""


def crc16_modbus(data: bytes) -> int:
    """Return the CRC16/Modbus checksum of ``data``."""
    crc = 0xFFFF
    for byte in data:
        crc ^= byte
        for _ in range(8):
            crc = (crc >> 1) ^ 0xA001 if crc & 1 else crc >> 1
    return crc


def _clean(value: float) -> float | None:
    """Round a float32 to the precision it actually carries; drop NaN and inf."""
    if not math.isfinite(value):
        return None
    return float(f"{value:.7g}")


@dataclass(frozen=True, slots=True)
class Frame:
    """One decoded frame."""

    frame_type: int
    identity: bytes
    values: tuple[float | None, ...]
    raw: tuple[int, ...] = ()  # the same payload words as u32 LE, for bit fields

    @property
    def mac(self) -> str:
        """MAC address of the Wi-Fi module, e.g. ``02:00:00:00:00:01``."""
        return ":".join(f"{b:02x}" for b in self.identity[1:7])


def parse_frame(raw: bytes) -> Frame:
    """Decode one complete frame. Raises FrameError when it is not valid."""
    if len(raw) < HEADER_LEN + TRAILER_LEN or raw[:2] != MAGIC:
        raise FrameError("not a frame")
    declared = int.from_bytes(raw[10:12], "little")
    if len(raw) != _LENGTH_FIELD_END + declared + TRAILER_LEN:
        raise FrameError(f"length field {declared} does not match {len(raw)} bytes")
    if raw[-1] != END:
        raise FrameError(f"bad terminator 0x{raw[-1]:02x}")
    crc = int.from_bytes(raw[-3:-1], "little")
    if crc16_modbus(raw[2:-3]) != crc:
        raise FrameError("CRC mismatch")

    frame_type = raw[12]
    payload = raw[HEADER_LEN:-TRAILER_LEN]
    if len(payload) % 4:
        raise FrameError(f"payload of {len(payload)} bytes is not a multiple of 4")
    count = len(payload) // 4
    if count < MIN_VALUES.get(frame_type, 0):
        raise FrameError(f"type {frame_type} frame with only {count} values")
    values = tuple(_clean(v) for v in struct.unpack(f"<{count}f", payload))
    words = struct.unpack(f"<{count}I", payload)
    return Frame(frame_type, bytes(raw[2:10]), values, words)


class FrameDecoder:
    """Turn a TCP byte stream into frames, resynchronising after garbage.

    Bytes before a frame start, frames with a wrong terminator and frames
    with a bad CRC are dropped and counted; the stream carries on with the
    next frame.
    """

    def __init__(self) -> None:
        self._buffer = bytearray()
        self.frames = 0
        self.errors = 0
        self.last_error: str | None = None

    def feed(self, data: bytes) -> list[Frame]:
        """Add received bytes; return every frame completed by them."""
        buf = self._buffer
        buf += data
        frames: list[Frame] = []
        while True:
            start = buf.find(MAGIC)
            if start < 0:
                # Keep a trailing AA, it may be the first half of the magic.
                del buf[: len(buf) - 1 if buf.endswith(MAGIC[:1]) else len(buf)]
                break
            del buf[:start]
            if len(buf) < _LENGTH_FIELD_END:
                break
            declared = int.from_bytes(buf[10:12], "little")
            if not HEADER_LEN - _LENGTH_FIELD_END <= declared <= MAX_DECLARED_LENGTH:
                self._error("implausible length field")
                del buf[:1]
                continue
            total = _LENGTH_FIELD_END + declared + TRAILER_LEN
            if len(buf) < total:
                break
            if buf[total - 1] != END:
                # Probably a false start inside data: look for the next magic.
                self._error("bad terminator")
                del buf[:1]
                continue
            raw = bytes(buf[:total])
            del buf[:total]
            try:
                frames.append(parse_frame(raw))
            except FrameError as err:
                self._error(str(err))
                continue
            self.frames += 1
        return frames

    def reset(self) -> None:
        """Forget a partial frame, e.g. after a reconnect."""
        self._buffer.clear()

    def _error(self, reason: str) -> None:
        self.errors += 1
        self.last_error = reason
