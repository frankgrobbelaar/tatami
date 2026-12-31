"""Paths on a drive that has another letter now: what Tatami recorded under `E:\\Videos` is under
`M:\\Videos` (tatami/drives.py finds where each drive is). Pure.
"""

import re
from collections.abc import Iterator, Sequence
from dataclasses import dataclass

from tatami.core.ticks import at_or_inside, key


@dataclass(frozen=True)
class Move:
    """A folder, or a drive's whole top, as it was recorded, and where it is now."""

    old: str
    new: str


def moved(path: str, moves: Sequence[Move]) -> str:
    """A path as it is since the folders moved: under the new one when it's at or under an old
    one, else as it was. Each path moves once, so drives that swapped letters come out right."""
    move = next((each for each in moves if at_or_inside(path, each.old)), None)
    if move is None:
        return path
    rest = path[len(move.old.rstrip("\\/")) :].strip("\\/")
    return move.new.rstrip("\\/") + "\\" + rest if rest else move.new


def title_moved(title: str, moves: Sequence[Move]) -> str:
    """A job's title (the folders it was made from: "D:\\Videos, F:\\Phone") since they moved."""
    if not moves:
        return title
    longest = sorted(moves, key=lambda each: len(each.old), reverse=True)
    olds = "|".join(f"({re.escape(each.old.rstrip('\\/'))})" for each in longest)

    def now(match: re.Match[str]) -> str:
        assert match.lastindex is not None  # noqa: S101 - one of them matched
        move = longest[match.lastindex - 1]
        # A few letters of other alphabets match one another here, but not as names are compared.
        same = key(match.group()) == key(move.old)
        return move.new.rstrip("\\/") if same else match.group()

    return re.sub(rf"(?:^|(?<=, ))(?:{olds})(?=$|, |\\)", now, title, flags=re.IGNORECASE)


def none_under_another(ticks: Sequence[str]) -> list[str]:
    """Ticks brought together from two places: each once, and none under another."""
    kept: dict[str, str] = {}
    for path in sorted(ticks, key=lambda each: (len(key(each)), key(each))):
        if not any(each in kept for each in _up_from(key(path))):  # thousands may be ticked
            kept[key(path)] = path
    return list(kept.values())


def _up_from(path: str) -> Iterator[str]:
    """A path (as `key` has it), and each folder above it."""
    while path:
        yield path
        path = path.rpartition("\\")[0]
