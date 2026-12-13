"""Fault words of the live frame and the panel codes seen for their bits.

No Home Assistant imports. Each fault word is a raw u32 bit field (see
``protocol.LIVE_FAULT_WORDS``); a fault is identified by word *and* bit:
bit 18 was E06 in word 0 and S05 in word 1.

Codes only come from observed incidents, never from a formula:

- 2026-12-12: panel showed E05 + E06, word 0 = 0x00060000 (bits 17, 18).
  Which of the two bits is E05 is not known, hence the question marks.
- 2026-12-13: panel showed S05 (outdoor unit switched off on purpose),
  word 1 = 0x00040000 (bit 18). A single fault, so the pairing is verified.
"""

from __future__ import annotations

from collections.abc import Sequence

from .protocol import LIVE_FAULT_WORDS

# (word position, bit) → panel code. A "?" marks an unconfirmed pairing.
FAULT_CODES: dict[tuple[int, int], str] = {
    (0, 17): "E05?",
    (0, 18): "E06?",
    (1, 18): "S05",
}

# S05: the indoor controller lost the serial link to the outdoor unit. Outdoor
# values in the live frame keep their last value while it is set.
OUTDOOR_COMMUNICATION_FAULT = (1, 18)


def set_bits(raw: Sequence[int]) -> list[tuple[int, int]]:
    """Every (word position, bit) set in the fault words."""
    return [
        (word, bit) for word in LIVE_FAULT_WORDS for bit in range(32) if raw[word] >> bit & 1
    ]


def bit_name(word: int, bit: int) -> str:
    """Short name of a fault bit, e.g. ``w1:18``."""
    return f"w{word}:{bit}"


def code_guess(word: int, bit: int) -> str:
    """Panel code for a fault bit, or the bit's name marked unknown."""
    return FAULT_CODES.get((word, bit), f"{bit_name(word, bit)} (unknown)")


def is_set(raw: Sequence[int], fault: tuple[int, int]) -> bool:
    """Whether one fault bit is set."""
    word, bit = fault
    return bool(raw[word] >> bit & 1)
