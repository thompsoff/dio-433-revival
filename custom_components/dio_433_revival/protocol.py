"""Self-learning 433 MHz protocol (KAKU / Nexa / DiO 1.0). Pure Python, no Home Assistant.

Telegram: sync mark + long space, then 32 symbols (36 when dimming):
26-bit remote id, group bit, on/off bit (or "X" when dimming), 4-bit unit,
optional 4-bit dim level. Each symbol is two mark/space pairs:
0 = short,long   1 = long,short   X = short,short
"""

from __future__ import annotations

from collections.abc import Collection
from dataclasses import dataclass
import secrets

MAX_REMOTE_ID = (1 << 26) - 1

_MARK = range(100, 701)
_SYNC_SPACE = range(2000, 3801)
_SHORT_SPACE = range(80, 800)
_LONG_SPACE = range(800, 2001)


@dataclass(frozen=True, slots=True)
class Frame:
    """One decoded telegram. Exactly one of `on` and `dim` is set."""

    remote_id: int
    unit: int  # 0..15 as sent on air
    group: bool = False
    on: bool | None = None
    dim: int | None = None  # 0..15

    def matches(self, remote_id: int, unit: int) -> bool:
        """Return True if a receiver paired with (remote_id, unit) obeys this frame."""
        return self.remote_id == remote_id and (self.group or self.unit == unit)


def _symbol(timings: list[int], i: int) -> str | None:
    mark1, space1, mark2, space2 = timings[i : i + 4]
    if mark1 not in _MARK or mark2 not in _MARK:
        return None
    first, second = -space1, -space2
    if first in _SHORT_SPACE:
        if second in _LONG_SPACE:
            return "0"
        return "X" if second in _SHORT_SPACE else None
    if first in _LONG_SPACE and second in _SHORT_SPACE:
        return "1"
    return None


def _decode_at(timings: list[int], start: int) -> Frame | None:
    symbols: list[str] = []
    i = start + 2
    while len(symbols) < 36 and i + 4 <= len(timings):
        if (symbol := _symbol(timings, i)) is None:
            break
        symbols.append(symbol)
        i += 4
        # A plain on/off telegram stops at 32 symbols
        if len(symbols) == 32 and symbols[27] != "X":
            break
    if len(symbols) < 32:
        return None
    dimming = symbols[27] == "X"
    if dimming and len(symbols) != 36:
        return None
    text = "".join(symbols)
    if "X" in text[:27] or "X" in text[28:]:
        return None
    return Frame(
        remote_id=int(text[:26], 2),
        group=text[26] == "1",
        on=None if dimming else text[27] == "1",
        unit=int(text[28:32], 2),
        dim=int(text[32:36], 2) if dimming else None,
    )


def decode(timings: list[int]) -> Frame | None:
    """Return the first telegram found in raw signed timings (+mark, -space)."""
    for start in range(len(timings) - 129):
        if timings[start] in _MARK and -timings[start + 1] in _SYNC_SPACE:
            if frame := _decode_at(timings, start):
                return frame
    return None


def generate_remote_id(taken: Collection[int]) -> int:
    """Return a random remote id that is not in `taken`."""
    while True:
        candidate = secrets.randbelow(MAX_REMOTE_ID - 1) + 1
        if candidate not in taken:
            return candidate


def parse_remote_id(value: str) -> int:
    """Parse a remote id typed by the user (decimal or 0x hexadecimal)."""
    number = int(str(value).strip(), 0)
    if not 0 <= number <= MAX_REMOTE_ID:
        raise ValueError("remote id out of range")
    return number


def mask(remote_id: int) -> str:
    """Short display form that does not reveal the whole id."""
    return f"••{remote_id & 0xFFFF:04X}"


class PressFilter:
    """Collapse the repeated frames of one button press into a single press."""

    def __init__(self, window: float = 0.6) -> None:
        self._window = window
        self._last: dict[Frame, float] = {}

    def is_new(self, frame: Frame, now: float) -> bool:
        previous = self._last.get(frame)
        self._last[frame] = now
        if len(self._last) > 64:
            self._last = {
                key: seen for key, seen in self._last.items() if now - seen < self._window
            }
        return previous is None or now - previous >= self._window
