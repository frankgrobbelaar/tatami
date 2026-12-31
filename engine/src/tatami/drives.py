"""Drives known by their volume, not their letter (docs/stack/jobs.md, "A drive's letter"). Windows
gives a drive whichever letter is free, so the library's E: can be M: tomorrow, and E: another disk.

Each folder added, the folders of each job, each copy put in place and the folder copies go to are
kept with the volume of their drive (system.volumes). When that has another letter now, all that's
recorded of it goes along (`follow`): the folders added, the videos known and what was read and
measured of them, the ticks, the jobs, and the journal, so originals in its quarantine are still
put back and cleared out on their day. A drive that isn't connected keeps its letter, and is waited
for, whatever has that letter now.

What was recorded before Tatami kept volumes (0.5.3 and before) finds its drive once, by the videos
read on it (`learn`), and so does a share that goes by another name of its server's.
"""

import json
import logging
import sqlite3
from collections.abc import Iterable, Iterator, Mapping, Sequence
from pathlib import Path
from typing import Any, cast

from tatami import db, library, system
from tatami.core.letters import Move, moved, none_under_another, title_moved
from tatami.core.ticks import at_or_inside, key, touch
from tatami.places import QUARANTINE, WORK

log = logging.getLogger(__name__)

_SAMPLE = 40  # videos looked for, to tell which drive a folder was on
_ONE_IN = 4  # and how few of them have to be there: some may have been moved or changed since


def look(conn: sqlite3.Connection) -> bool:
    """Looks for the drives of all that's recorded: those not known yet, then those that have
    another letter now. Whether it found any. It may wait for a disk to spin up, so it's for a
    background thread."""
    learnt = learn(conn)
    return follow(conn) or learnt


def follow(conn: sqlite3.Connection) -> bool:
    """Brings all that's recorded of a drive to the letter it has now. Whether anything moved.
    It asks Windows only which drives there are, so it's quick. All of it goes along or, after a
    problem, none does: it waits for its drive as it was, and nothing is held up, a start least
    of all."""
    try:
        now = system.volumes()
        if not any(_new_letter(path, volume, now) for path, volume in _recorded(conn)):
            return False
        # No video is found, no job made and nothing ticked while their paths change.
        with library.arriving, db.writing(conn):
            moves = _moves(library.sources(conn), now)
            jobs = _move_jobs(conn, moves, now)  # first, as they go by the list as it was
            if moves:
                _move_sources(conn, moves)
                _move_files(conn, moves)
                _move_videos(conn, moves)
                _move_ticks(conn, moves)
            swaps = _move_swaps(conn, moves, now)
            folders = _move_folders(conn, now)
    except Exception:
        log.exception("What's recorded of a drive couldn't go along to its new letter")
        return False
    for each in moves:
        log.info("%s is at %s now: its drive has another letter", each.old, each.new)
    return bool(moves) or jobs or swaps or folders


def _recorded(conn: sqlite3.Connection) -> Iterator[tuple[str, str | None]]:
    """Every path kept with its drive's volume."""
    for each in library.sources(conn):
        yield each.path, each.volume
    for row in conn.execute("SELECT sources FROM jobs WHERE sources IS NOT NULL"):
        yield from cast("dict[str, str | None]", json.loads(row["sources"])).items()
    for row in conn.execute("SELECT target, volume FROM swaps WHERE volume IS NOT NULL"):
        yield row["target"], row["volume"]
    for kept in _choices(conn):
        if folder := kept.data.get("folder"):
            yield folder, kept.data.get("volume")


def learn(conn: sqlite3.Connection) -> bool:
    """Finds the drives of what was recorded before Tatami kept volumes: each folder added, each
    original kept, and the folder copies go to. A share known by another name of its server's is
    found the same way. One that isn't connected is looked for again the next time. Whether it
    found any."""
    reach = library.Reach(())  # each drive asked after once
    learnt = False
    for source in library.sources(conn):
        if (volume := _drive_of(conn, source, reach)) is not None:
            learnt = True
            with conn:
                conn.execute("UPDATE sources SET volume = ? WHERE path = ?", (volume, source.path))
                _keep_volume(conn, source.path, source.volume, volume)
    with conn:
        conn.execute(
            "DELETE FROM read_before WHERE NOT EXISTS (SELECT 1 FROM sources WHERE volume IS NULL)"
        )
    _learn_jobs(conn)
    return _learn_originals(conn, reach) | _learn_folders(conn, reach) | learnt


def _drive_of(conn: sqlite3.Connection, source: library.Source, reach: library.Reach) -> str | None:
    """The volume a folder added is on, when that isn't known, or it's a share that goes by
    another name now; else None."""
    if source.volume is None:
        return _by_its_videos(conn, source, reach)
    here = _another_name(source.path, source.volume, reach)
    if here is None or not reach.drive(source.path):
        return None
    top = system.top_of(source.path)
    known = _spread(
        [
            row
            for row in conn.execute("SELECT path, size, modified FROM files ORDER BY path")
            if at_or_inside(row["path"], source.path)
        ]
    )
    return here if _has(known, Move(top, top)) else None


def _another_name(path: str, volume: str | None, reach: library.Reach) -> str | None:
    """What a share known as `volume` may go by now: what has its letter is the same but for the
    server's name, which may be its address. None when it can't be that: it's here by the name
    it's known by, so the other is another server's."""
    here = reach.volumes.get(system.top_of(path))
    if not volume or not here or volume in reach.volumes.values():
        return None
    return here if system.same_but_server(volume, here) else None


def _keep_volume(conn: sqlite3.Connection, folder: str, known: str | None, volume: str) -> None:
    """What was kept with a folder's drive, as it was `known` till now, is on it too: the
    journal's copies in the folder with their originals, and jobs' own folders."""
    for row in conn.execute("SELECT id, target FROM swaps WHERE volume IS ?", (known,)).fetchall():
        if at_or_inside(row["target"], folder):
            conn.execute("UPDATE swaps SET volume = ? WHERE id = ?", (volume, row["id"]))
    for job in conn.execute("SELECT id, sources FROM jobs WHERE sources IS NOT NULL").fetchall():
        kept = cast("dict[str, str | None]", json.loads(job["sources"]))
        found = {
            path: volume if on == known and at_or_inside(path, folder) else on
            for path, on in kept.items()
        }
        if found != kept:
            conn.execute("UPDATE jobs SET sources = ? WHERE id = ?", (json.dumps(found), job["id"]))


def _learn_jobs(conn: sqlite3.Connection) -> None:
    """The folders of jobs made before Tatami kept them (0.5.3 and before): those on the list
    that their ticks touch. So each keeps to its drives though they leave the list."""
    if conn.execute("SELECT 1 FROM jobs WHERE sources IS NULL").fetchone() is None:
        return
    with db.writing(conn):
        listed = library.sources(conn)
        for job in conn.execute("SELECT id, ticks FROM jobs WHERE sources IS NULL").fetchall():
            ticks = cast("list[str]", json.loads(job["ticks"]))
            own = {
                each.path: each.volume
                for each in listed
                if any(touch(each.path, tick) for tick in ticks)
            }
            if own:
                conn.execute(
                    "UPDATE jobs SET sources = ? WHERE id = ?", (json.dumps(own), job["id"])
                )


def _learn_originals(conn: sqlite3.Connection, reach: library.Reach) -> bool:
    """The drives of originals still kept whose folder is off the list, or was added again since:
    each is told by itself, as no other disk has it in its quarantine."""
    learnt = False
    for row in conn.execute(
        "SELECT id, quarantine, original_size, volume FROM swaps WHERE quarantine IS NOT NULL "
        "AND state IN ('done', 'moving', 'deleting', 'putting_back')"
    ).fetchall():
        top = system.top_of(row["quarantine"])
        drives: Iterable[tuple[str, str]] = ()
        if row["volume"] is None:
            drives = _disks(reach, top)
        elif here := _another_name(row["quarantine"], row["volume"], reach):
            drives = ((top, here),) if reach.drive(top) else ()
        for each, volume in drives:
            if _is_sized(moved(row["quarantine"], [Move(top, each)]), row["original_size"]):
                learnt = True
                with conn:
                    conn.execute("UPDATE swaps SET volume = ? WHERE id = ?", (volume, row["id"]))
                break
    return learnt


def _learn_folders(conn: sqlite3.Connection, reach: library.Reach) -> bool:
    """The drives of the folders copies go to, in Shrink's choices and each job's."""
    there: dict[str, bool] = {}
    learnt = False
    for kept in _choices(conn):
        folder, known = kept.data.get("folder"), kept.data.get("volume")
        if not folder or (known is not None and _another_name(folder, known, reach) is None):
            continue
        if folder not in there:
            there[folder] = reach.drive(folder) and Path(folder).is_dir()
        volume = system.volume_at(folder, reach.volumes) if there[folder] else None
        if volume is not None:
            learnt = True
            with conn:
                kept.keep_volume(conn, folder, volume)
                _keep_volume(conn, folder, known, volume)
    return learnt


def _disks(reach: library.Reach, top: str) -> Iterator[tuple[str, str]]:
    """The drives to look on for what was at `top`, each with its volume: what has that letter
    now, then the others that Tatami has worked on (it left a folder of its own at their top,
    which a backup of them hasn't). Network drives aren't looked through."""
    here = reach.volumes.get(top)
    if here is not None and reach.drive(top):
        yield top, here
    for each, volume in reach.volumes.items():
        if each != top and volume and not system.is_share(volume) and _worked_on(each):
            yield each, volume


def _worked_on(top: str) -> bool:
    return any((Path(top) / name).is_dir() for name in (WORK, QUARANTINE))


def _is_sized(path: str, size: int) -> bool:
    try:
        return Path(path).stat().st_size == size
    except OSError:
        return False


def _moves(
    sources: Sequence[library.Source],
    now: Mapping[str, str],
    beside: Sequence[library.Source] = (),
) -> list[Move]:
    """The folders added whose drive has another letter now, and where they are. One that would
    come to be where a folder of another drive stays (that drive isn't connected, and had the
    letter before) stays as it's recorded too, and waits: a path is one place, never two. For a
    job's own folders, those on the list that stay are `beside` them."""
    going = {
        each: moved(each.path, [drive])
        for each in sources
        if (drive := _new_letter(each.path, each.volume, now)) is not None
    }
    while True:
        staying = [*(each for each in sources if each not in going), *beside]
        held = [
            each
            for each, to in going.items()
            if any(
                other.volume not in (each.volume, "") and touch(to, other.path) for other in staying
            )
        ]
        if not held:
            return [Move(each.path, to) for each, to in going.items()]
        for each in held:  # which may be in the way of another
            del going[each]


def _new_letter(path: str, volume: str | None, now: Mapping[str, str]) -> Move | None:
    """The top of a path's drive as recorded and as it is now, when that drive (`volume`) has
    another letter; None when it's where it was, isn't connected, or two disks could be it (one
    a clone of the other)."""
    top = system.top_of(path)
    if not volume or now.get(top) == volume:
        return None
    tops = [each for each, found in now.items() if found == volume]
    if not tops or (len(tops) > 1 and not system.is_share(volume)):
        return None
    return Move(top, tops[0])


def _by_its_videos(
    conn: sqlite3.Connection, source: library.Source, reach: library.Reach
) -> str | None:
    """The volume a folder added is on, told by the videos read there before Tatami kept
    volumes: the drive at its letter when that has them, else the one other disk that does, at
    the same paths. None when neither does, or two could be it: it goes by its letter, as it
    did, till one does. With none read there, the folder itself is what there is to go by."""
    here = system.volume_at(source.path, reach.volumes)
    if here == "":
        return here  # a share named in its path, or a letter for a folder: nothing to tell by
    known = _known(conn, source.path)
    top = system.top_of(source.path)
    if not known:
        there = here is not None and reach.drive(source.path) and Path(source.home).is_dir()
        return here if there else None
    found = {each: volume for each, volume in _disks(reach, top) if _has(known, Move(top, each))}
    if _shrunk_in(conn, source.path):  # the originals went by the quarantine there, which stays
        found = {each: on for each, on in found.items() if (Path(each) / QUARANTINE).is_dir()}
    others = [volume for each, volume in found.items() if each != top]
    # At its letter there may be a backup of it, which Tatami never worked on.
    if top in found and (not others or _worked_on(top)):
        return found[top]
    return others[0] if len(others) == 1 else None


def _known(conn: sqlite3.Connection, folder: str) -> Sequence[sqlite3.Row]:
    """Videos read under a folder before Tatami kept volumes, spread over it: those there when it
    was last looked at, or, when none were (up to 0.5.1 another drive with its letter emptied
    it), those ever read there. As they were kept then: what's on another disk with that letter
    may have been read since, at the same paths."""
    rows = [
        row
        for row in conn.execute("SELECT * FROM read_before ORDER BY path")
        if at_or_inside(row["path"], folder)
    ]
    return _spread([row for row in rows if row["listed"]] or rows)


def _spread(rows: Sequence[sqlite3.Row]) -> Sequence[sqlite3.Row]:
    """As many as are looked for, from all over."""
    return rows[:: max(1, len(rows) // _SAMPLE)][:_SAMPLE]


def _shrunk_in(conn: sqlite3.Connection, folder: str) -> bool:
    """Whether Tatami has put a copy in an original's place there."""
    rows = conn.execute("SELECT target FROM swaps WHERE kind = 'replace' AND state != 'failed'")
    return any(at_or_inside(row["target"], folder) for row in rows)


def _has(known: Sequence[sqlite3.Row], drive: Move) -> bool:
    """Whether enough of these videos are on a drive as they were read, at the same paths on it
    (`drive` is its top's Move from theirs)."""
    there = 0
    for row in known:
        try:
            stat = Path(moved(row["path"], [drive])).stat()
        except OSError:
            continue
        there += (stat.st_size, stat.st_mtime_ns) == (row["size"], row["modified"])
    return there > 0 and there * _ONE_IN >= len(known)


def _move_sources(conn: sqlite3.Connection, moves: Sequence[Move]) -> None:
    """The folders added. One that comes to be inside another, or the same as one added anew
    under the new letter, goes into it."""
    rows = conn.execute("SELECT id, path, added_at, volume FROM sources ORDER BY id").fetchall()
    paths = [moved(row["path"], moves) for row in rows]
    kept = none_under_another(paths)
    conn.execute("DELETE FROM sources")
    for row, path in zip(rows, paths, strict=True):
        if path in kept:
            kept.remove(path)
            conn.execute(
                "INSERT INTO sources (id, path, added_at, volume) VALUES (?, ?, ?, ?)",
                (row["id"], path, row["added_at"], row["volume"]),
            )


def _move_files(conn: sqlite3.Connection, moves: Sequence[Move]) -> None:
    """The videos known."""
    rows = conn.execute("SELECT id, path FROM files ORDER BY id DESC").fetchall()
    going, twice = _going(rows, moves)
    conn.executemany("DELETE FROM files WHERE id = ?", twice)
    # Out of each other's way first: two drives may have swapped letters.
    conn.executemany("UPDATE files SET path = '?' || id WHERE id = ?", [(each,) for each in going])
    conn.executemany(
        "UPDATE files SET path = ?, folder = ? WHERE id = ?",
        [(path, library.parent_of(path), each) for each, path in going.items()],
    )


def _move_videos(conn: sqlite3.Connection, moves: Sequence[Move]) -> None:
    """What was read of the videos, with what was measured of them."""
    rows = conn.execute("SELECT id, path FROM videos ORDER BY read_at DESC, id DESC").fetchall()
    going, twice = _going(rows, moves)
    conn.executemany("UPDATE files SET facts = NULL WHERE video_id = ?", twice)  # read again
    conn.executemany("DELETE FROM videos WHERE id = ?", twice)
    conn.executemany("UPDATE videos SET path = '?' || id WHERE id = ?", [(each,) for each in going])
    conn.executemany(
        "UPDATE videos SET path = ? WHERE id = ?", [(path, each) for each, path in going.items()]
    )


def _going(
    rows: Sequence[sqlite3.Row], moves: Sequence[Move]
) -> tuple[dict[int, str], list[tuple[int]]]:
    """The rows whose path moves, by id, with their new paths. And the ids of those that go
    nowhere, as the video is known at its new path already: its folder was added anew under that
    letter, or under two that are both old now (the first of `rows` is kept, the last known)."""
    paths = {int(row["id"]): moved(row["path"], moves) for row in rows}
    taken = {key(row["path"]) for row in rows if paths[row["id"]] == row["path"]}
    going: dict[int, str] = {}
    twice: list[tuple[int]] = []
    for row in rows:
        path = paths[row["id"]]
        if path == row["path"]:
            continue
        if key(path) in taken:
            twice.append((row["id"],))
        else:
            taken.add(key(path))
            going[row["id"]] = path
    return going, twice


def _move_ticks(conn: sqlite3.Connection, moves: Sequence[Move]) -> None:
    ticks = [row["path"] for row in conn.execute("SELECT path FROM ticks")]
    conn.execute("DELETE FROM ticks")
    conn.executemany(
        "INSERT INTO ticks (path) VALUES (?)",
        [(each,) for each in none_under_another([moved(each, moves) for each in ticks])],
    )


def _move_jobs(conn: sqlite3.Connection, moves: Sequence[Move], now: Mapping[str, str]) -> bool:
    """The jobs and their videos, each with the drives it was made with: those in line carry on,
    and Run again finds the others. Whether any moved."""
    old = {each.old for each in moves}
    staying = [each for each in library.sources(conn) if each.path not in old]
    changed = False
    for job in conn.execute("SELECT id, title, ticks, sources FROM jobs").fetchall():
        along = _moves(library.sources_of(conn, job["id"]), now, staying)
        if not along:
            continue
        changed = True
        ticks = cast("list[str]", json.loads(job["ticks"]))
        title, folders = title_moved(job["title"], along), job["sources"]
        if folders is not None:
            kept = cast("dict[str, str | None]", json.loads(folders))
            now_at = {moved(path, along): volume for path, volume in kept.items()}
            title, folders = ", ".join(now_at) or title, json.dumps(now_at)
        conn.execute(
            "UPDATE jobs SET title = ?, ticks = ?, sources = ? WHERE id = ?",
            (
                title,
                json.dumps(sorted(none_under_another([moved(each, along) for each in ticks]))),
                folders,
                job["id"],
            ),
        )
        _move_job_files(conn, job["id"], along)
    return changed


def _move_job_files(conn: sqlite3.Connection, job_id: int, moves: Sequence[Move]) -> None:
    rows = conn.execute(
        "SELECT id, path, state FROM job_files WHERE job_id = ? ORDER BY state = 'waiting', id",
        (job_id,),
    ).fetchall()
    seen: set[str] = set()
    for row in rows:
        path = moved(row["path"], moves)
        if row["state"] == "waiting" and key(path) in seen:
            # Its folder was ticked under two letters, so the job had it twice.
            conn.execute("DELETE FROM job_files WHERE id = ?", (row["id"],))
        elif path != row["path"]:
            conn.execute("UPDATE job_files SET path = ? WHERE id = ?", (path, row["id"]))
        seen.add(key(path))


def _move_swaps(conn: sqlite3.Connection, moves: Sequence[Move], now: Mapping[str, str]) -> bool:
    """The journal: each copy with the drive it was put on, its original in the quarantine there
    too, and with no other that had its letter; and an original left where it was (the copy saved
    to a folder) with its own folder. One whose drive isn't known goes with its folder's, all of
    it."""
    tops = [Move(system.top_of(each.old), system.top_of(each.new)) for each in moves]
    changed = False
    for row in conn.execute(
        "SELECT id, kind, original, copy, target, quarantine, volume FROM swaps"
    ).fetchall():
        drive = _new_letter(row["target"], row["volume"], now)
        if row["volume"] is None:
            on = (top for each, top in zip(moves, tops, strict=True)
                  if at_or_inside(row["target"], each.old))  # fmt: skip
            drive = next(on, None)
        along = [drive] if drive is not None else []
        if row["volume"] is None or row["kind"] == "folder":
            along += moves
        was = (row["original"], row["copy"], row["target"], row["quarantine"])
        found = tuple(moved(path, along) if path else path for path in was)
        if found != was:
            changed = True
            conn.execute(
                "UPDATE swaps SET original = ?, copy = ?, target = ?, quarantine = ? WHERE id = ?",
                (*found, row["id"]),
            )
    return changed


def _move_folders(conn: sqlite3.Connection, now: Mapping[str, str]) -> bool:
    """The folder copies go to, in Shrink's choices and each job's."""
    changed = False
    for kept in _choices(conn):
        folder = kept.data.get("folder")
        drive = _new_letter(folder, kept.data.get("volume"), now) if folder else None
        if folder and drive is not None:
            changed = True
            kept.keep(conn, {**kept.data, "folder": moved(folder, [drive])})
    return changed


class _Choices:
    """Choices as they're kept: Shrink's own (`job` None) or a job's."""

    def __init__(self, job: int | None, value: str) -> None:
        self.job = job
        try:
            found: object = json.loads(value)
        except ValueError:  # damaged: read as none made, as Shrink reads them
            found = None
        self.data = cast("dict[str, Any]", found) if isinstance(found, dict) else {}

    def keep(self, conn: sqlite3.Connection, data: Mapping[str, Any]) -> None:
        value = json.dumps(data)
        if self.job is None:
            conn.execute("UPDATE settings SET value = ? WHERE key = ?", (value, library.CHOICES))
        else:
            conn.execute("UPDATE jobs SET choices = ? WHERE id = ?", (value, self.job))

    def keep_volume(self, conn: sqlite3.Connection, folder: str, volume: str) -> None:
        """The volume of the drive `folder` is on, and nothing else: another choice may have been
        made while the drive was waited for."""
        if self.job is None:
            conn.execute(
                "UPDATE settings SET value = json_set(value, '$.volume', ?) "
                "WHERE key = ? AND json_extract(value, '$.folder') = ?",
                (volume, library.CHOICES, folder),
            )
        else:
            conn.execute(
                "UPDATE jobs SET choices = json_set(choices, '$.volume', ?) WHERE id = ?",
                (volume, self.job),
            )


def _choices(conn: sqlite3.Connection) -> list[_Choices]:
    own = conn.execute("SELECT value FROM settings WHERE key = ?", (library.CHOICES,)).fetchone()
    return [
        *([_Choices(None, own["value"])] if own is not None else []),
        *(_Choices(row["id"], row["choices"]) for row in conn.execute("SELECT * FROM jobs")),
    ]
