"""Jobs in line follow their folders (docs/stack/jobs.md): from when a job is made till each
video's turn comes, the job keeps up with what the reader finds.

A job is made from the ticks and the choices as they were, and its videos wait in it. Folders
change meanwhile, and the reader learns more of what's in them, so each job in line is brought up
to date in the line's order (`follow`):

- A video found under its ticks since it was made joins it. A folder ticked whole takes in what's
  added to it; one part ticked keeps exactly what was ticked, as its ticks are the videos
  themselves. A video waits in one job at a time: one waiting in another job isn't taken.
- Its folders are those it was made from, on the drives they were on (tatami/drives.py). Another
  drive's folder, added since where one of them was, isn't the job's.
- A video that's gone (moved, renamed or deleted, while its drive is there) leaves it, and so
  does one that turned out not worth shrinking once it was read or measured (already small,
  shrunk already, left alone), as the tree says of it. One the index doesn't hold but that's
  still there (its source was taken off Shrink) stays: the job was asked for. So does one the
  reader couldn't read: that's no word on the video, and its turn says what's wrong with it.
- A video's sizes and its steps' estimates are reckoned again when what they were reckoned from
  changed: it was read (a job made while its videos were still being read has no estimate for
  them till then), it changed, or it was measured. A job that hasn't begun is reckoned whole,
  with this PC's speeds as they are now; once it has, its other estimates stay as they were, so
  its bar holds still.

Only a video waiting that was never started changes: one being worked on, one that began (its
pieces are kept) and one that's over stay as they are.
"""

import json
import sqlite3
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any, cast

from tatami import library, speeds
from tatami.core.languages import chosen as chosen_languages
from tatami.core.progress import STEPS, Step
from tatami.core.speeds import Speed
from tatami.core.ticks import at_or_inside, key


@dataclass(frozen=True)
class Reckoned:
    """What a job keeps of a video waiting in it: its size now and predicted, its picture, and
    each step's seconds on this PC (whether they're the PC check's guess)."""

    bytes: int
    after: int | None
    codec: str | None
    duration: float | None
    steps: dict[Step, float]
    guess: bool

    @property
    def work(self) -> float:
        return sum(self.steps.values())

    def steps_json(self) -> str:
        """As `job_files.steps` holds them: each step's estimate, what it took beside it later."""
        return json.dumps({step: {"estimate": self.steps[step]} for step in STEPS})


def reckoned(machine: library.Machine, kept: dict[str, Speed], video: library.Video) -> Reckoned:
    """A video as a job keeps it, by this PC's speeds as they are."""
    steps, guess = library.estimate(machine, kept, video.facts, measured=video.measured)
    facts = video.facts
    return Reckoned(
        video.bytes,
        video.after,
        facts.codec if facts is not None else None,
        facts.duration if facts is not None else None,
        {step: steps.get(step, 0.0) for step in STEPS},
        guess,
    )


def choices_of(job: sqlite3.Row) -> library.Choices:
    """A job's own choices, as it was made with them."""
    kept = cast("dict[str, Any]", json.loads(job["choices"]))
    return library.Choices(
        kept.get("to", "replace"),
        kept.get("originals", "keep"),
        kept.get("folder"),
        kept.get("quality", "same"),
        kept.get("format", "hevc"),
        chosen_languages(kept.get("languages")),
        kept.get("volume"),
    )


def follow(
    conn: sqlite3.Connection,
    now: datetime,
    *,
    connected: Callable[[str], bool] = library.connected,
) -> set[int]:
    """Brings every job in line up to date with its folders, the first in line first. Returns
    the jobs it changed."""
    line = conn.execute(
        "SELECT id, choices, ticks, created_at, started_at FROM jobs "
        "WHERE state IN ('waiting', 'running', 'paused') ORDER BY position, id"
    ).fetchall()
    if not line:
        return set()
    kept = speeds.kept(conn)
    held = set(library.in_jobs(conn))
    # A video's place: its drive, and the folder the owner added on it.
    reach = library.Reach(library.sources(conn), connected)
    snapshots: dict[str, tuple[library.Snapshot, dict[str, library.Video]]] = {}
    changed: set[int] = set()
    for job in line:
        if job["choices"] not in snapshots:  # each video judged by the job's own choices
            snapshot = library.Snapshot(conn, choices_of(job))
            by_key = {key(video.path): video for video in snapshot.videos}
            snapshots[job["choices"]] = snapshot, by_key
        snapshot, by_key = snapshots[job["choices"]]
        its_own = reach.of(library.sources_of(conn, job["id"]))
        if _follow(conn, job, snapshot, by_key, kept, held, now, its_own):
            changed.add(int(job["id"]))
    return changed


def _follow(
    conn: sqlite3.Connection,
    job: sqlite3.Row,
    snapshot: library.Snapshot,
    by_key: dict[str, library.Video],
    kept: dict[str, Speed],
    held: set[str],
    now: datetime,
    reach: library.Reach,
) -> bool:
    """One job brought up to date. `held` are the videos waiting in a job in line, which those
    it takes in join; `reach` is that of the job's own folders."""
    others = library.of_another_drive(snapshot.sources, reach.sources)

    def its_own(video: library.Video) -> bool:
        return not any(at_or_inside(video.path, each) for each in others)

    job_id = int(job["id"])
    decisions = cast("list[str]", json.loads(job["ticks"]))
    begun = job["started_at"] is not None
    rows = conn.execute(
        "SELECT id, path, state, started_at, position, bytes_before, bytes_after, steps, guess "
        "FROM job_files WHERE job_id = ?",
        (job_id,),
    ).fetchall()
    mine = {key(row["path"]) for row in rows}
    changed = False
    with conn:
        for row in rows:
            if row["state"] != "waiting" or row["started_at"] is not None:
                continue
            video = by_key.get(key(row["path"]))
            if video is None or not its_own(video):
                # Not in the index: gone, unless it just isn't listed there.
                if reach.there(row["path"]) and not Path(row["path"]).exists():
                    changed |= _leave(conn, row["id"])
            elif video.tickable:
                found = reckoned(snapshot.machine, kept, video)
                changed |= _reckon_again(conn, row, found, begun)
            elif video.facts is not None or video.state != "left":  # not just unreadable
                changed |= _leave(conn, row["id"])
        last = max((int(row["position"]) for row in rows), default=-1)
        for video in snapshot.videos:
            each = key(video.path)
            if (
                not video.tickable
                or each in mine
                or each in held
                or not _since(video.seen_at, job["created_at"])
                or not any(at_or_inside(video.path, decided) for decided in decisions)
                or not its_own(video)
            ):
                continue
            last += 1
            taken = _take_in(conn, job_id, video.path, last, now, snapshot, kept, video)
            if taken:
                held.add(each)
            changed |= taken
    return changed


def _leave(conn: sqlite3.Connection, file_id: int) -> bool:
    """A video out of its job, unless its turn came meanwhile."""
    gone = conn.execute(
        "DELETE FROM job_files WHERE id = ? AND state = 'waiting' AND started_at IS NULL",
        (file_id,),
    ).rowcount
    return bool(gone)


def _reckon_again(conn: sqlite3.Connection, row: sqlite3.Row, found: Reckoned, begun: bool) -> bool:
    """A waiting video's sizes and estimates as they're reckoned now, when they differ: all of
    them while its job hasn't begun, and after that only when what they were reckoned from
    changed (it was read, it changed, or it was measured)."""
    steps = cast("dict[str, dict[str, float | None]]", json.loads(row["steps"]))
    was = {step: float(steps.get(step, {}).get("estimate") or 0.0) for step in STEPS}
    if (
        was == found.steps
        and row["bytes_before"] == found.bytes
        and row["bytes_after"] == found.after
        and bool(row["guess"]) == found.guess
    ):
        return False
    if begun and not (
        row["bytes_before"] != found.bytes
        or (sum(was.values()) <= 0 < found.work)
        or (row["bytes_after"] is None and found.after is not None)
    ):
        return False
    updated = conn.execute(
        "UPDATE job_files SET bytes_before = ?, bytes_after = ?, codec = ?, duration = ?, "
        "steps = ?, guess = ? WHERE id = ? AND state = 'waiting' AND started_at IS NULL",
        (
            found.bytes,
            found.after,
            found.codec,
            found.duration,
            found.steps_json(),
            int(found.guess),
            row["id"],
        ),
    ).rowcount
    return bool(updated)


def _take_in(
    conn: sqlite3.Connection,
    job_id: int,
    path: str,
    position: int,
    now: datetime,
    snapshot: library.Snapshot,
    kept: dict[str, Speed],
    video: library.Video,
) -> bool:
    """A video joins a job already made, last in it, unless the job ended meanwhile."""
    found = reckoned(snapshot.machine, kept, video)
    added = conn.execute(
        "INSERT INTO job_files (job_id, path, position, state, bytes_before, bytes_after, "
        "codec, duration, steps, guess, added_at) "
        "SELECT ?, ?, ?, 'waiting', ?, ?, ?, ?, ?, ?, ? WHERE EXISTS "
        "(SELECT 1 FROM jobs WHERE id = ? AND state IN ('waiting', 'running', 'paused'))",
        (
            job_id,
            path,
            position,
            found.bytes,
            found.after,
            found.codec,
            found.duration,
            found.steps_json(),
            int(found.guess),
            now.isoformat(),
            job_id,
        ),
    ).rowcount
    return bool(added)


def _since(seen_at: str, made_at: str) -> bool:
    """Whether the index found a video after its job was made. A job is made and what's found
    is kept one at a time (`library.arriving`), so one found at the very moment the job was
    made, and not in it, came after."""
    try:
        return datetime.fromisoformat(seen_at) >= datetime.fromisoformat(made_at)
    except TypeError, ValueError:
        return False
