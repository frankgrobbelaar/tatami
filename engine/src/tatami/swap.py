"""Putting a checked copy in its original's place, and the original back: every step journaled (the
`swaps` table), so a crash at any point leaves nothing half done and the next start finishes or
undoes it (`recover`). From Kura's journal (kura/changes.py), as Tatami needs it.

- Replace: the copy takes on the original's times (created, accessed, modified, SetFileTime) and
  attributes, the original goes to its drive's quarantine (renamed: instant, on the same drive),
  and the copy takes its exact path and name. Kept for its days (the daily clear-out deletes it
  then, tatami/quarantine.py), or deleted once the copy is in place: the owner's choice.
- Save to a new folder: the copy goes to its place under the folder, with the original's name and
  times; the original is untouched.
- Put back (while the original is kept): the copy (Tatami's own file) steps aside, the original
  returns to its path, and the copy is deleted.

Which file is which, after a crash, is told by size: a copy is always smaller (the checks see to
it). Each waits for the drive it's on, by its volume (tatami/drives.py): a disk that's a copy of
that one is never touched. Tatami deletes only its own files, and an original only when the owner
chose that.
"""

import contextlib
import logging
import sqlite3
import threading
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Literal

from tatami import library, system
from tatami.places import Places
from tatami.quarantine import tidy
from tatami.system import (
    READ_ONLY,
    Times,
    attributes,
    file_times,
    in_use,
    set_attributes,
    set_file_times,
    writable,
)

log = logging.getLogger(__name__)

type Keep = Literal["week", "delete"]
type Kind = Literal["replace", "folder"]

ASIDE = ".tatami-copy"  # a copy stepping aside while its original is put back
UNSETTLED = ("moving", "deleting", "putting_back")

# One put back, or one settling of what was cut short, at a time: a put back under way isn't one.
_moving = threading.Lock()


class SwapError(Exception):
    """A swap or a put back couldn't be done. The message is in plain words."""


class InUseError(SwapError):
    """The original is open in another program, so it can't be moved now."""


@dataclass(frozen=True)
class Swap:
    id: int
    kind: Kind
    original: Path
    copy: Path
    target: Path
    quarantine: Path | None
    keep: Keep
    original_size: int
    copy_size: int
    state: str
    problem: str | None
    done_at: str | None
    cleared_at: str | None
    started_at: str
    volume: str | None = None  # the drive it was put on (tatami/drives.py)


def replace(
    conn: sqlite3.Connection,
    original: Path,
    copy: Path,
    *,
    keep: Keep,
    now: datetime,
    places: Places,
    accessed: int | None = None,
) -> Swap:
    """The copy takes the original's place; the original is kept in quarantine its days, or
    deleted once the copy is in place (`keep` "delete"). `accessed` is when the original was
    last opened before Tatami read it: the copy takes that, and the original gets it back."""
    if in_use(original):
        raise InUseError(f"{original.name} is open in another program, so it can't be moved now.")
    times, kept = _times(original, accessed), attributes(original)
    quarantine = _free(places.quarantine_path(original, now.date()))
    swap_id = _journal(conn, "replace", original, copy, original, quarantine, keep, now)
    _dress(copy, times, kept & ~READ_ONLY)
    quarantine.parent.mkdir(parents=True, exist_ok=True)
    try:
        original.rename(quarantine)  # a rename keeps its times and attributes
    except OSError as error:
        _set(conn, swap_id, "failed", f"The original couldn't be moved aside: {error}")
        raise SwapError(f"{original.name} couldn't be moved aside, so it stays: {error}") from error
    try:
        copy.rename(original)
    except OSError as error:
        quarantine.rename(original)  # back as it was
        _set(conn, swap_id, "failed", f"The copy couldn't take its place: {error}")
        raise SwapError(f"The copy couldn't take {original.name}'s place: {error}") from error
    with contextlib.suppress(OSError):  # Tatami's reading it undone, so it comes back as it was
        _dress(quarantine, times, kept)
    return _finish(conn, swap_id, now)


def save_to(
    conn: sqlite3.Connection,
    original: Path,
    copy: Path,
    target: Path,
    now: datetime,
    *,
    accessed: int | None = None,
) -> Swap:
    """The copy goes to `target` (in the folder the owner chose), with the original's times
    (its last access as it was before Tatami read it) and attributes; the original stays as it
    is."""
    if target.exists():
        raise SwapError(f"{target} is there already, so Tatami leaves it as it is.")
    times, kept = _times(original, accessed), attributes(original)
    swap_id = _journal(conn, "folder", original, copy, target, None, "week", now)
    _dress(copy, times, kept & ~READ_ONLY)
    target.parent.mkdir(parents=True, exist_ok=True)
    try:
        copy.rename(target)
    except OSError as error:
        _set(conn, swap_id, "failed", f"The copy couldn't be saved there: {error}")
        raise SwapError(f"The copy couldn't be saved to {target}: {error}") from error
    _dress(target, times, kept)
    _set(conn, swap_id, "done", None, done_at=now)
    return _row(conn, swap_id)


def put_back(conn: sqlite3.Connection, swap_id: int, now: datetime) -> Swap:
    """The original back in its place, and the copy deleted. Only while the original is kept."""
    swap = _row(conn, swap_id)
    if swap.kind != "replace" or swap.quarantine is None:
        raise SwapError(
            "A copy saved to a folder left its original as it was: nothing to put back."
        )
    if swap.state == "put_back":
        return swap
    if swap.state == "done" and not _is_there(swap):
        raise SwapError(
            f"{swap.target.name}'s original is on a drive that isn't connected now. Connect it "
            "and try again."
        )
    if swap.state != "done" or not swap.quarantine.exists():
        raise SwapError(
            f"{swap.original.name}'s original isn't kept any more, so it can't come back."
        )
    if swap.target.exists() and in_use(swap.target):
        raise InUseError(
            f"{swap.target.name} is open in another program, so it can't be moved now."
        )
    if in_use(swap.quarantine):  # read just now: by a scan, or for its card's picture
        raise InUseError(
            f"{swap.target.name}'s original is open in another program, so it can't be moved "
            "now. Try again in a moment."
        )
    with _moving:
        _set(conn, swap_id, "putting_back", None)
        try:
            return _put_back(conn, _row(conn, swap_id), now)
        except OSError as error:
            if _sized(swap.target, swap.copy_size) and swap.quarantine.exists():
                _set(conn, swap_id, "done", None)  # nothing moved: as it was
            raise SwapError(
                f"{swap.target.name}'s original couldn't be put back: {error}"
            ) from error


def latest(conn: sqlite3.Connection, target: Path) -> Swap | None:
    """The latest swap that put a copy at `target`."""
    row = conn.execute(
        "SELECT * FROM swaps WHERE target = ? ORDER BY id DESC LIMIT 1", (str(target),)
    ).fetchone()
    return _swap(row) if row is not None else None


def made_by_tatami(conn: sqlite3.Connection, path: Path, size: int) -> bool:
    """Whether a file is a copy Tatami put there (its tag aside: a transport stream has none)."""
    row = conn.execute(
        "SELECT 1 FROM swaps WHERE target = ? AND copy_size = ? AND state IN ('done', 'cleared')",
        (str(path), size),
    ).fetchone()
    return row is not None


def recover(conn: sqlite3.Connection, now: datetime) -> list[Swap]:
    """Settles swaps a crash cut short, or their drive's going, by what's on disk: a swap that
    got as far as moving the original aside is finished when its copy is there to take its
    place, and undone when it isn't; one that hadn't is marked failed (the original is as it
    was); a put back carries on. One whose drive isn't connected waits for it. Run as the engine
    starts, before any shrink, and between them after that (tatami/jobs.py)."""
    settled: list[Swap] = []
    with _moving:
        for swap in cut_short(conn):
            if not _is_there(swap):
                continue
            try:
                settled.append(_settle(conn, swap, now))
            except (OSError, SwapError) as error:  # never in the way of the engine starting
                log.warning("Couldn't settle swap %s (%s): %s", swap.id, swap.original, error)
    return settled


def cut_short(conn: sqlite3.Connection) -> list[Swap]:
    """The swaps and puts back not yet settled."""
    rows = conn.execute(
        f"SELECT * FROM swaps WHERE state IN {UNSETTLED!r} ORDER BY id"  # noqa: S608 - fixed words
    )
    return [_swap(row) for row in rows]


def _is_there(swap: Swap) -> bool:
    """Whether the drive a swap was made on is there now, and not another with its letter."""
    target = str(swap.target)
    return library.connected(target) and system.same_drive(target, swap.volume, system.volumes())


def _settle(conn: sqlite3.Connection, swap: Swap, now: datetime) -> Swap:
    if swap.state == "putting_back":
        return _put_back(conn, swap, now)
    if swap.state == "deleting":
        return _finish(conn, swap.id, now)
    if swap.kind == "folder":
        if _sized(swap.target, swap.copy_size):
            _set(conn, swap.id, "done", None, done_at=now)
        else:
            _set(conn, swap.id, "failed", "Stopped before the copy was saved.")
        return _row(conn, swap.id)
    assert swap.quarantine is not None  # noqa: S101 - a replace always has one
    aside = _sized(swap.quarantine, swap.original_size)
    if not aside:
        _set(conn, swap.id, "failed", "Stopped before the swap: the original is as it was.")
        return _row(conn, swap.id)
    if _sized(swap.target, swap.copy_size):
        return _finish(conn, swap.id, now)
    if not swap.target.exists() and _sized(swap.copy, swap.copy_size):
        swap.copy.rename(swap.target)
        return _finish(conn, swap.id, now)
    if swap.target.exists():
        _set(
            conn, swap.id, "failed", f"Stopped part way: the original is kept at {swap.quarantine}."
        )
        return _row(conn, swap.id)
    swap.quarantine.rename(swap.target)
    _set(conn, swap.id, "failed", "Stopped part way: the original was put back as it was.")
    return _row(conn, swap.id)


def _finish(conn: sqlite3.Connection, swap_id: int, now: datetime) -> Swap:
    """The copy in place: dressed in the original's times and attributes, and the original
    deleted when the owner chose that."""
    swap = _row(conn, swap_id)
    assert swap.quarantine is not None  # noqa: S101 - a replace always has one
    if swap.quarantine.exists():
        _dress(swap.target, file_times(swap.quarantine), attributes(swap.quarantine))
    if swap.keep == "delete":
        _set(conn, swap_id, "deleting", None)
        if swap.quarantine.exists():
            writable(swap.quarantine).unlink()
        with contextlib.suppress(OSError):
            tidy(swap.quarantine.parent)
        _set(conn, swap_id, "cleared", None, done_at=now)
        _cleared(conn, swap_id, now)
        log.info("Replaced %s; its original is deleted, as chosen", swap.target)
    else:
        _set(conn, swap_id, "done", None, done_at=now)
        log.info("Replaced %s; its original is kept in %s", swap.target, swap.quarantine)
    return _row(conn, swap_id)


def _put_back(conn: sqlite3.Connection, swap: Swap, now: datetime) -> Swap:
    assert swap.quarantine is not None  # noqa: S101 - only replaces are put back
    aside = swap.quarantine.with_name(swap.quarantine.name + ASIDE)
    if not any(each.exists() for each in (swap.target, swap.quarantine, aside)):
        # Neither the copy nor the original can be seen: their drive isn't connected. A put
        # back cut short stays so, and is finished once the drive is there.
        raise FileNotFoundError(f"{swap.target.anchor or swap.target} isn't connected")
    if _sized(swap.target, swap.copy_size):
        writable(swap.target).rename(aside)
    if not swap.target.exists() and _sized(swap.quarantine, swap.original_size):
        try:
            swap.quarantine.rename(swap.target)
        except OSError as error:  # opened by another program just then
            log.warning("Couldn't move %s back in: %s", swap.quarantine, error)
    if not _sized(swap.target, swap.original_size):
        if not swap.target.exists() and aside.exists():
            aside.rename(swap.target)  # the copy stays: never nothing at the video's path
        _set(conn, swap.id, "done", "The original couldn't be put back.")
        raise SwapError(f"{swap.target.name}'s original couldn't be put back.")
    if aside.exists():
        writable(aside).unlink()
    with contextlib.suppress(OSError):
        tidy(swap.quarantine.parent)
    _set(conn, swap.id, "put_back", None, done_at=now)
    log.info("Put back %s", swap.target)
    return _row(conn, swap.id)


def _journal(
    conn: sqlite3.Connection,
    kind: Kind,
    original: Path,
    copy: Path,
    target: Path,
    quarantine: Path | None,
    keep: Keep,
    now: datetime,
) -> int:
    with conn:
        cursor = conn.execute(
            "INSERT INTO swaps (kind, original, copy, target, quarantine, keep, original_size, "
            "copy_size, state, started_at, volume) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'moving', ?, ?)",
            (
                kind,
                str(original),
                str(copy),
                str(target),
                str(quarantine) if quarantine is not None else None,
                keep,
                original.stat().st_size,
                copy.stat().st_size,
                now.isoformat(),
                system.volume_at(str(target), system.volumes()),
            ),
        )
    return int(cursor.lastrowid or 0)


def _set(
    conn: sqlite3.Connection,
    swap_id: int,
    state: str,
    problem: str | None,
    *,
    done_at: datetime | None = None,
) -> None:
    with conn:
        conn.execute(
            "UPDATE swaps SET state = ?, problem = ?, done_at = COALESCE(?, done_at) WHERE id = ?",
            (state, problem, done_at.isoformat() if done_at else None, swap_id),
        )


def _cleared(conn: sqlite3.Connection, swap_id: int, now: datetime) -> None:
    with conn:
        conn.execute("UPDATE swaps SET cleared_at = ? WHERE id = ?", (now.isoformat(), swap_id))


def _row(conn: sqlite3.Connection, swap_id: int) -> Swap:
    row = conn.execute("SELECT * FROM swaps WHERE id = ?", (swap_id,)).fetchone()
    if row is None:
        raise SwapError("Tatami has no record of that.")
    return _swap(row)


def _swap(row: sqlite3.Row) -> Swap:
    return Swap(
        id=row["id"],
        kind=row["kind"],
        original=Path(row["original"]),
        copy=Path(row["copy"]),
        target=Path(row["target"]),
        quarantine=Path(row["quarantine"]) if row["quarantine"] else None,
        keep=row["keep"],
        original_size=row["original_size"],
        copy_size=row["copy_size"],
        state=row["state"],
        problem=row["problem"],
        done_at=row["done_at"],
        cleared_at=row["cleared_at"],
        started_at=row["started_at"],
        volume=row["volume"],
    )


def _times(original: Path, accessed: int | None) -> Times:
    """The original's times, with its last access as it was before Tatami read it, if known."""
    times = file_times(original)
    return times if accessed is None else Times(times.created, accessed, times.modified)


def _dress(path: Path, times: Times, kept: int) -> None:
    """A file given these times and attributes (read-only last: it stops the times being set)."""
    writable(path)
    set_file_times(path, times)
    set_attributes(path, kept)


def _sized(path: Path, size: int) -> bool:
    try:
        return path.is_file() and path.stat().st_size == size
    except OSError:
        return False


def _free(path: Path) -> Path:
    """`path`, or "name (2).ext" beside it when that's taken (the same video shrunk twice in a
    day)."""
    found, number = path, 2
    while found.exists() or found.with_name(found.name + ASIDE).exists():
        found = path.with_name(f"{path.stem} ({number}){path.suffix}")
        number += 1
    return found
