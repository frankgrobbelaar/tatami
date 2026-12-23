"""The numbers under Shrink (docs/stack/jobs.md): the ticked videos' size now and after, what they
save, the work on this PC, and each drive's room: what comes back, and what it needs free while
the job works. And which videos the background search measures for them. Pure.

A video measured (its quality search kept) is predicted by its search; the rest by how much the
measured ones of their kind shrank (codec, height and HDR), else all the measured ones. Before any
is measured there's no "after".
"""

from collections import defaultdict
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Literal

type To = Literal["replace", "folder"]
type Originals = Literal["keep", "delete"]
type Kind = tuple[str, int, bool]  # the picture's codec, height class and HDR

SAMPLES = 24  # the most videos the background search measures for the plan
ROOM_SHARE = 2.1  # free space a shrink wants over its copy's size: its pieces and the copy at once
# A Dolby Vision or HDR10+ video's: its joined picture and that with its layer in beside them too
# (tatami/layers.py lets each go as soon as the next is made).
LAYERED_SHARE = 3.1
ROOM_SPARE = 200_000_000  # and this much more, bytes
UNMEASURED_SHARE = 0.5  # a copy's size beside its original, for room, before any is measured


@dataclass(frozen=True)
class Item:
    """A ticked video, as the plan sees it."""

    path: str
    bytes: int
    drive: str  # its drive: "D:"
    kind: Kind
    work: float  # seconds of work on this PC, every step
    guess: bool  # its speeds are the PC check's, not yet this PC's own
    after: int | None = None  # its copy's size, as its quality search predicted
    measured: bool = False  # its quality search has run
    layered: bool = False  # it's Dolby Vision or HDR10+: its work wants more room


@dataclass(frozen=True)
class Room:
    drive: str
    size: int
    free: int
    comes_back: int
    needs: int
    fits: bool


@dataclass(frozen=True)
class Numbers:
    videos: int
    bytes: int
    after: int | None
    saves: int | None
    saves_percent: int | None
    work: float | None
    measured: int
    guess: bool
    rooms: tuple[Room, ...]
    fits: bool


def predicted(items: Sequence[Item]) -> list[int | None]:
    """Each video's copy, predicted: by its own search, else by how its kind's measured videos
    shrank, else all the measured ones'; None before any is measured."""
    by_kind: dict[Kind, list[int]] = defaultdict(lambda: [0, 0])
    total = [0, 0]
    for item in items:
        if item.measured and item.after is not None and item.bytes > 0:
            by_kind[item.kind][0] += item.after
            by_kind[item.kind][1] += item.bytes
            total[0] += item.after
            total[1] += item.bytes
    found: list[int | None] = []
    for item in items:
        if item.measured and item.after is not None:
            found.append(item.after)
            continue
        after, before = by_kind.get(item.kind, total)
        found.append(round(item.bytes * after / before) if before > 0 else None)
    return found


def numbers(
    items: Sequence[Item],
    *,
    to: To,
    originals: Originals,
    into: str | None,
    disks: Mapping[str, tuple[int, int]],
) -> Numbers:
    """The plan's numbers for the ticked videos. `into` is the drive a new folder is on; `disks`
    each drive's size and free bytes."""
    afters = predicted(items)
    known = all(after is not None for after in afters) and bool(items)
    before = sum(item.bytes for item in items)
    after = sum(each or 0 for each in afters) if known else None
    saves = before - after if after is not None else None
    percent = round(saves * 100 / before) if saves is not None and before > 0 else None
    room_after = [
        each if each is not None else round(item.bytes * UNMEASURED_SHARE)
        for item, each in zip(items, afters, strict=True)
    ]
    rooms = _rooms(items, room_after, to=to, originals=originals, into=into, disks=disks)
    return Numbers(
        videos=len(items),
        bytes=before,
        after=after,
        saves=saves,
        saves_percent=percent,
        work=sum(item.work for item in items) if items else None,
        measured=sum(1 for item in items if item.measured),
        guess=any(item.guess for item in items),
        rooms=rooms,
        fits=all(room.fits for room in rooms),
    )


def _rooms(
    items: Sequence[Item],
    afters: Sequence[int],
    *,
    to: To,
    originals: Originals,
    into: str | None,
    disks: Mapping[str, tuple[int, int]],
) -> tuple[Room, ...]:
    """Each drive the job touches: what comes back on it, and the most it needs free at a time.
    Replacing and deleting once checked needs room for one video's work at a time; keeping the
    originals their days needs room for every copy too, as they stay till the clear-out; a new
    folder takes every copy on its drive, and gives nothing back on the originals'."""
    comes: dict[str, int] = defaultdict(int)
    copies: dict[str, int] = defaultdict(int)
    alone: dict[str, int] = defaultdict(int)  # the most one video's work wants, its copy too
    beside: dict[str, int] = defaultdict(int)  # the most it wants beside its copy
    for item, after in zip(items, afters, strict=True):
        if to == "replace":
            comes[item.drive] += max(item.bytes - after, 0)
            target = item.drive
        else:
            comes[item.drive] += 0
            target = into or item.drive
        copies[target] += after
        share = LAYERED_SHARE if item.layered else ROOM_SHARE
        alone[target] = max(alone[target], round(after * share))
        beside[target] = max(beside[target], round(after * (share - 1)))
    found: list[Room] = []
    for drive in sorted(set(comes) | set(copies)):
        size, free = disks.get(drive, (0, 0))
        if drive not in copies:
            needs = 0
        elif to == "replace" and originals == "delete":
            needs = alone[drive] + ROOM_SPARE
        else:  # every copy stays, and the biggest work beside them while it's made
            needs = copies[drive] + beside[drive] + ROOM_SPARE
        found.append(Room(drive, size, free, comes[drive], needs, free >= needs))
    return tuple(found)


def samples(items: Sequence[Item], limit: int = SAMPLES) -> list[str]:
    """The videos the background search measures: those not measured, across kinds in turn
    (codec, height, HDR), each kind's biggest first, as they weigh most in the numbers."""
    kinds: dict[Kind, list[Item]] = defaultdict(list)
    for item in items:
        if not item.measured:
            kinds[item.kind].append(item)
    queues = [
        sorted(each, key=lambda item: (-item.bytes, item.path))
        for _, each in sorted(kinds.items(), key=lambda pair: (-len(pair[1]), pair[0]))
    ]
    chosen: list[str] = []
    while len(chosen) < limit and any(queues):
        for queue in queues:
            if queue and len(chosen) < limit:
                chosen.append(queue.pop(0).path)
    return chosen
