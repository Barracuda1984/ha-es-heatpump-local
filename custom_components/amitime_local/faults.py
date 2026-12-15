"""Fault words of the live frame: which panel code a bit is and how severe it is.

No Home Assistant imports. Each fault word is a raw u32 bit field (see
``protocol.LIVE_FAULT_WORDS``); a fault is identified by word *and* bit: bit 18
was E06 in word 0 and S05 in word 1.

Observed incidents (panel software 218):

- 2026-12-12: E05 + E06 on the panel, word 0 = 0x00060000 (bits 17, 18).
  Which of the two bits is E05 is not known.
- 2026-12-13: S05 alone (outdoor unit switched off on purpose),
  word 1 = 0x00040000 (bit 18). Verified.
- 2026-12-15: S07 alone (water outlet above 57 °C during hot water),
  word 1 = 0x00100000 (bit 20). Verified; it was predicted by the guess below.

Every other bit is decoded by a **guess** that fits these points: word 0 holds
the E codes at bit = code + 12, word 1 the S codes at bit = code + 13 (two
verified points: S05 and S07). Guessed
codes end with "?" and carry ``verified: False``.

Names and severities come from the ES installation manual R32 V8 v3.1,
Appendix A ("Heat pump status" column); the codes seen so far match its texts.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

from .protocol import LIVE_FAULT_WORDS

# Severity, from harmless to worst; "none" = no fault, "unidentified" = a fault the
# table cannot name (unknown bit, or only the fault count is set).
SEVERITY_NONE = "none"
SEVERITY_INFO = "info"  # unit keeps on working
SEVERITY_REDUCED = "reduced"  # compressor slows down or a defrost is cut short
SEVERITY_COMPRESSOR_STOPS = "compressor_stops"
SEVERITY_UNIT_STOPS = "unit_stops"
SEVERITY_UNIDENTIFIED = "unidentified"
SEVERITIES = (
    SEVERITY_NONE,
    SEVERITY_INFO,
    SEVERITY_REDUCED,
    SEVERITY_COMPRESSOR_STOPS,
    SEVERITY_UNIT_STOPS,
    SEVERITY_UNIDENTIFIED,
)
_RANK = {severity: rank for rank, severity in enumerate(SEVERITIES)}

_C = SEVERITY_COMPRESSOR_STOPS
_U = SEVERITY_UNIT_STOPS

# Code → (name, severity), from the manual. E09 does not exist there.
CODES: dict[str, tuple[str, str]] = {
    "E01": ("Communication failure between operation panel and indoor or outdoor PCB", _C),
    "E02": ("Communication failure between outdoor power PCB and driver PCB", _C),
    "E03": ("Compressor phase current failure", _C),
    "E04": ("Compressor phase current overload", _C),
    "E05": ("Compressor driver failure", _C),
    "E06": ("Module VDC over high/low voltage failure", _C),
    "E07": ("AC current failure", _C),
    "E08": ("EEPROM failure", _C),
    "E10": ("Communication error", _U),
    "E11": ("Clock error", _U),
    "E12": ("External memory error", _U),
    "E13": ("High pressure protection", _U),
    "E14": ("Low pressure protection", _U),
    "E15": ("Power plus offline", _U),
    "E16": ("Power plus generic alarm", _U),
    "E17": ("EVO sensor error", _U),
    "E18": ("Low superheat EVO", _U),
    "E19": ("Low evaporating temperature EVO", _U),
    # E20 and up do not fit in word 0 under the bit = code + 12 guess.
    "S01": ("Indoor anti-freezing protection in cooling", _C),  # "speed down or stop"
    "S02": ("Too small water flow rate", _C),
    "S03": ("Water flow switch failure", _U),
    "S04": ("Communication failure", _U),
    "S05": ("Serial port connect error", _U),
    "S06": ("Water outlet temperature too low protection in cooling", _C),
    "S07": ("Water outlet temperature too high protection in heating/hot water", _C),
    "S08": ("Unit defrosting failure (restart by repowering)", _U),
    "S09": ("Water outlet temperature too low protection in defrosting", SEVERITY_REDUCED),
    # S10/S11: status "compressor stops", but the unit stays off until repowered.
    "S10": ("Too small water flow rate failure (restart by repowering)", _U),
    "S11": ("Indoor anti-freezing failure in cooling (restart by repowering)", _U),
    "S12": ("Floor curing function failed to finish", SEVERITY_INFO),
}

# (word position, bit) → code, seen on the panel together with that bit alone.
VERIFIED: dict[tuple[int, int], str] = {(1, 18): "S05", (1, 20): "S07"}

# Guess: word position → (code letter, bit of code 00).
_WORD_GROUPS: dict[int, tuple[str, int]] = {0: ("E", 12), 1: ("S", 13)}

# S05: the indoor controller lost the serial link to the outdoor unit. Outdoor
# values in the live frame keep their last value while it is set.
OUTDOOR_COMMUNICATION_FAULT = (1, 18)


@dataclass(frozen=True, slots=True)
class DecodedFault:
    """One set fault bit and what it probably means."""

    word: int
    bit: int
    code: str | None  # None when even the guess finds no such code
    verified: bool

    @property
    def bit_name(self) -> str:
        """Short name of the bit, e.g. ``w1:18``."""
        return f"w{self.word}:{self.bit}"

    @property
    def label(self) -> str:
        """``S05``, ``E05?`` (guess) or ``w1:5 (unknown)``."""
        if self.code is None:
            return f"{self.bit_name} (unknown)"
        return self.code if self.verified else f"{self.code}?"

    @property
    def name(self) -> str | None:
        return CODES[self.code][0] if self.code else None

    @property
    def severity(self) -> str:
        return CODES[self.code][1] if self.code else SEVERITY_UNIDENTIFIED

    def as_dict(self) -> dict[str, str | bool | None]:
        return {
            "bit": self.bit_name,
            "code": self.code,
            "verified": self.verified,
            "name": self.name,
            "severity": self.severity,
        }


def _decode_bit(word: int, bit: int) -> DecodedFault:
    if (code := VERIFIED.get((word, bit))) is not None:
        return DecodedFault(word, bit, code, verified=True)
    letter, offset = _WORD_GROUPS[word]
    code = f"{letter}{bit - offset:02d}"
    return DecodedFault(word, bit, code if code in CODES else None, verified=False)


def decode(raw: Sequence[int]) -> list[DecodedFault]:
    """Every set bit of the fault words, decoded."""
    return [
        _decode_bit(word, bit)
        for word in LIVE_FAULT_WORDS
        for bit in range(32)
        if raw[word] >> bit & 1
    ]


def is_active(raw: Sequence[int], count: float | None) -> bool | None:
    """Any fault word non-zero, or a non-zero fault count (it only covers E faults)."""
    if any(raw[word] for word in LIVE_FAULT_WORDS):
        return True
    return None if count is None else count > 0


def severity(raw: Sequence[int], count: float | None) -> str | None:
    """Worst severity of the active faults; ``unidentified`` when none can be named."""
    active = is_active(raw, count)
    if active is None:
        return None
    if not active:
        return SEVERITY_NONE
    faults = decode(raw)
    if not faults:
        return SEVERITY_UNIDENTIFIED
    known = [f.severity for f in faults if f.code is not None]
    if not known:
        return SEVERITY_UNIDENTIFIED
    return max(known, key=_RANK.__getitem__)


def is_set(raw: Sequence[int], fault: tuple[int, int]) -> bool:
    """Whether one fault bit is set."""
    word, bit = fault
    return bool(raw[word] >> bit & 1)
