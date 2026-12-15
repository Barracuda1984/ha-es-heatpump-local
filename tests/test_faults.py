"""Fault word decoding (no Home Assistant needed)."""

from __future__ import annotations

import pytest

from custom_components.amitime_local.faults import (
    CODES,
    SEVERITIES,
    decode,
    is_active,
    severity,
)


def _raw(word0: int = 0, word1: int = 0) -> tuple[int, ...]:
    return (word0, word1, 0, 0, 0)


def test_verified_s05() -> None:
    [fault] = decode(_raw(word1=1 << 18))
    assert fault.label == "S05"
    assert fault.verified
    assert fault.as_dict() == {
        "bit": "w1:18",
        "code": "S05",
        "verified": True,
        "name": "Serial port connect error",
        "severity": "unit_stops",
    }


def test_verified_s07() -> None:
    """2026-12-15: S07 alone gave word 1 = 0x00100000, as the S guess predicted."""
    [fault] = decode(_raw(word1=0x00100000))
    assert (fault.bit_name, fault.label, fault.verified) == ("w1:20", "S07", True)
    assert fault.severity == "compressor_stops"


def test_e05_e06_are_a_guess() -> None:
    """2026-12-12: E05 + E06 shown together, so which bit is which is not known."""
    faults = decode(_raw(word0=0x00060000))
    assert [f.label for f in faults] == ["E05?", "E06?"]
    assert not any(f.verified for f in faults)
    assert {f.severity for f in faults} == {"compressor_stops"}


@pytest.mark.parametrize(
    ("raw", "label", "fault_severity"),
    [
        (_raw(word1=1 << 19), "S06?", "compressor_stops"),  # S = bit - 13
        (_raw(word1=1 << 16), "S03?", "unit_stops"),
        (_raw(word1=1 << 25), "S12?", "info"),
        (_raw(word1=1 << 22), "S09?", "reduced"),
        (_raw(word0=1 << 22), "E10?", "unit_stops"),  # E = bit - 12
        (_raw(word0=1 << 21), "w0:21 (unknown)", "unidentified"),  # E09 does not exist
        (_raw(word0=1 << 3), "w0:3 (unknown)", "unidentified"),
        (_raw(word1=1 << 31), "w1:31 (unknown)", "unidentified"),
    ],
)
def test_guessed_codes(raw: tuple[int, ...], label: str, fault_severity: str) -> None:
    [fault] = decode(raw)
    assert fault.label == label
    assert fault.severity == fault_severity
    assert severity(raw, 0.0) == fault_severity


@pytest.mark.parametrize(
    ("raw", "count", "active", "expected"),
    [
        (_raw(), 0.0, False, "none"),
        (_raw(), None, None, None),
        (_raw(), 1.0, True, "unidentified"),  # only the count says so
        (_raw(word1=1 << 18), None, True, "unit_stops"),
        # Worst known one wins; an unknown bit next to it does not hide it.
        (_raw(word0=1 << 3 | 1 << 17, word1=1 << 18), 1.0, True, "unit_stops"),
    ],
)
def test_active_and_severity(
    raw: tuple[int, ...], count: float | None, active: bool | None, expected: str | None
) -> None:
    assert is_active(raw, count) is active
    assert severity(raw, count) == expected


def test_table_is_consistent() -> None:
    assert all(level in SEVERITIES for _, level in CODES.values())
    assert all(code[0] in "ES" and len(code) == 3 for code in CODES)
