"""Tests for the frame decoder (no Home Assistant needed)."""

from __future__ import annotations

from pathlib import Path
import struct

import pytest

from custom_components.amitime_local.protocol import (
    FRAME_TYPE_LIVE,
    FRAME_TYPE_SETTINGS,
    LIVE_FAULT_COUNT,
    LIVE_FAULT_WORDS,
    Frame,
    FrameDecoder,
    FrameError,
    crc16_modbus,
    parse_frame,
)

from .frames import (
    IDENTITY,
    LIVE_FRAME,
    LIVE_VALUES,
    MAC,
    SETTINGS_FRAME,
    SETTINGS_VALUES,
    build_fault_frame,
    build_frame,
)

CAPTURES = Path(__file__).parent.parent / "captures"


def test_crc16_modbus_reference() -> None:
    """Standard check value of CRC-16/MODBUS."""
    assert crc16_modbus(b"123456789") == 0x4B37


def test_parse_live_frame() -> None:
    frame = parse_frame(LIVE_FRAME)
    assert frame.frame_type == FRAME_TYPE_LIVE
    assert frame.identity == IDENTITY
    assert frame.mac == MAC
    assert frame.values == LIVE_VALUES
    assert len(frame.values) == 45
    assert frame.values[5] == 53.87  # Tuo
    assert frame.values[25] == -0.42  # ambient


def test_parse_settings_frame() -> None:
    frame = parse_frame(SETTINGS_FRAME)
    assert frame.frame_type == FRAME_TYPE_SETTINGS
    assert frame.values == SETTINGS_VALUES
    assert len(frame.values) == 138


def test_raw_words_keep_the_fault_bit_fields() -> None:
    """Idx 0 and 1 are bit fields sent as raw u32 (E05 + E06: 0x00060000 in idx 0,
    S05: 0x00040000 in idx 1). Read as float32 they are denormals; the raw words
    must survive unchanged.
    """
    assert LIVE_FAULT_WORDS == (0, 1)
    frame = parse_frame(build_fault_frame(0x00060000, 0x00040000, 2.0))
    assert frame.raw[0] == 0x00060000
    assert frame.raw[1] == 0x00040000
    assert frame.values[0] == pytest.approx(5.51013e-40)
    assert frame.values[1] == pytest.approx(3.67342e-40)
    assert frame.values[LIVE_FAULT_COUNT] == 2.0
    assert frame.values[5:] == LIVE_VALUES[5:]


def test_raw_words_match_the_values() -> None:
    frame = parse_frame(LIVE_FRAME)
    assert len(frame.raw) == len(frame.values)
    assert frame.raw[5] == struct.unpack("<I", struct.pack("<f", 53.87))[0]


def test_float32_noise_is_rounded() -> None:
    """53.87 is not exact in float32; the decoder gives back the short form."""
    assert parse_frame(build_frame(1, (53.87,) + (0.0,) * 44)).values[0] == 53.87


def test_nan_and_inf_become_none() -> None:
    values = (float("nan"), float("inf")) + (1.0,) * 43
    assert parse_frame(build_frame(1, values)).values[:3] == (None, None, 1.0)


def test_longer_payload_is_accepted() -> None:
    """Newer panel software appends values; the known positions stay."""
    frame = parse_frame(build_frame(1, LIVE_VALUES + (7.0,) * 22))
    assert len(frame.values) == 67
    assert frame.values[:45] == LIVE_VALUES


def test_unknown_frame_type_is_decoded() -> None:
    assert parse_frame(build_frame(9, (1.0, 2.0))).values == (1.0, 2.0)


@pytest.mark.parametrize(
    ("raw", "message"),
    [
        (b"\x00" * 30, "not a frame"),
        (LIVE_FRAME[:-1], "does not match"),
        (LIVE_FRAME[:-1] + b"\x00", "terminator"),
        (LIVE_FRAME[:20] + bytes([LIVE_FRAME[20] ^ 1]) + LIVE_FRAME[21:], "CRC"),
        (build_frame(1, (1.0,) * 44), "only 44 values"),
        (build_frame(2, (1.0,) * 135), "only 135 values"),
    ],
)
def test_invalid_frames(raw: bytes, message: str) -> None:
    with pytest.raises(FrameError, match=message):
        parse_frame(raw)


def test_payload_not_multiple_of_four() -> None:
    frame = bytearray(build_frame(9, (1.0,)))
    # Grow the payload by one byte, fix the length field and the CRC.
    body = bytes(frame[12:-3]) + b"\x00"
    checked = IDENTITY + len(body).to_bytes(2, "little") + body
    raw = b"\xaa\x55" + checked + crc16_modbus(checked).to_bytes(2, "little") + b"\x3a"
    with pytest.raises(FrameError, match="multiple of 4"):
        parse_frame(raw)


def _feed_in_chunks(decoder: FrameDecoder, data: bytes, size: int) -> list[Frame]:
    return [f for i in range(0, len(data), size) for f in decoder.feed(data[i : i + size])]


@pytest.mark.parametrize("chunk", [1, 2, 7, 64, 4096])
def test_decoder_handles_any_fragmentation(chunk: int) -> None:
    stream = LIVE_FRAME + SETTINGS_FRAME + LIVE_FRAME
    decoder = FrameDecoder()
    frames = _feed_in_chunks(decoder, stream, chunk)
    assert [f.frame_type for f in frames] == [1, 2, 1]
    assert decoder.frames == 3
    assert decoder.errors == 0


def test_decoder_skips_leading_garbage() -> None:
    decoder = FrameDecoder()
    frames = decoder.feed(b"\x01\x02\xaa\x03garbage" + LIVE_FRAME)
    assert len(frames) == 1
    assert decoder.errors == 0


def test_decoder_keeps_half_magic_between_reads() -> None:
    decoder = FrameDecoder()
    assert decoder.feed(b"noise" + LIVE_FRAME[:1]) == []
    assert len(decoder.feed(LIVE_FRAME[1:])) == 1


def test_decoder_drops_bad_crc_and_continues() -> None:
    broken = LIVE_FRAME[:40] + bytes([LIVE_FRAME[40] ^ 0xFF]) + LIVE_FRAME[41:]
    decoder = FrameDecoder()
    frames = decoder.feed(broken + SETTINGS_FRAME)
    assert [f.frame_type for f in frames] == [2]
    assert decoder.errors == 1
    assert decoder.last_error == "CRC mismatch"


def test_decoder_resyncs_after_truncated_frame() -> None:
    """A frame cut short (e.g. a reconnect) must not swallow the next one."""
    decoder = FrameDecoder()
    frames = decoder.feed(LIVE_FRAME[:100] + SETTINGS_FRAME + LIVE_FRAME)
    assert [f.frame_type for f in frames][-2:] == [2, 1]
    assert decoder.errors >= 1


def test_decoder_rejects_implausible_length() -> None:
    fake = b"\xaa\x55" + IDENTITY + (60000).to_bytes(2, "little")
    decoder = FrameDecoder()
    frames = decoder.feed(fake + LIVE_FRAME)
    assert len(frames) == 1
    assert decoder.last_error == "implausible length field"


def test_decoder_reset_drops_partial_frame() -> None:
    decoder = FrameDecoder()
    decoder.feed(LIVE_FRAME[:50])
    decoder.reset()
    assert decoder.feed(LIVE_FRAME[50:]) == []
    assert len(decoder.feed(LIVE_FRAME)) == 1


@pytest.mark.skipif(not any(CAPTURES.glob("*.bin")), reason="no local captures")
def test_local_captures_decode_cleanly() -> None:
    """Developer check: every raw capture in captures/ decodes without errors."""
    for path in sorted(CAPTURES.glob("*.bin")):
        decoder = FrameDecoder()
        frames = _feed_in_chunks(decoder, path.read_bytes(), 97)
        assert frames, path.name
        assert decoder.errors == 0, (path.name, decoder.last_error)
        assert {f.frame_type for f in frames} <= {FRAME_TYPE_LIVE, FRAME_TYPE_SETTINGS}
        assert all(len(f.values) >= 45 for f in frames)
        # No fault during the captures (2026-11-29, normal operation).
        live = [f for f in frames if f.frame_type == FRAME_TYPE_LIVE]
        assert all(f.raw[i] == 0 for f in live for i in LIVE_FAULT_WORDS), path.name
        assert all(f.values[LIVE_FAULT_COUNT] == 0 for f in live), path.name
