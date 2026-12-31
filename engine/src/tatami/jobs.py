"""Jobs: the ticked videos shrunk one at a time by one worker, on a thread of its own, in the jobs'
order (docs/stack/jobs.md). Ported from Mado's queue (mado/jobs.py), for videos, with
tatami/shrink.py's `shrink` as the step.

A job is a row in `jobs` with its choices and the ticks it was made from, and a row in `job_files`
for each video, with each step's estimate. A video waits in one job at a time, and till its turn
comes its job follows its folders (tatami/following.py): videos added to a folder ticked whole
join it, those gone or not worth shrinking leave it, and estimates are reckoned once a video is
read. The reader says when it found something, and the worker looks at the folders of the job
it's on between videos, and once more before the job ends. "Now" jobs go ahead of what
waits (the video being worked on finishes its piece first); jobs for tonight work only in the
night's hours (Settings > Shrinking), and the piece being made at the night's end finishes, then
the work stops till the next night. While a video is worked on, Windows doesn't sleep (with "Keep
the PC awake" on), and ffmpeg runs at low priority unless that's turned off. A job waiting can be
moved in line, or run now in place of the job now, which stops at once and waits next, carrying
on where it stopped (Swap back undoes that). The job now, waiting for its night, starts now when
asked to, and runs straight through from then.

Pausing and cancelling stop ffmpeg at once and lose one piece at most; neither counts as a try.
Only a crash does: a video a crash cut short twice is marked as not working. A video whose drive
isn't connected waits while the others go, and so does one whose drive goes while it's worked on;
a drive that comes back under another letter is known by its volume (tatami/drives.py). One open in
another program waits and is tried again after the others, and once nothing else is left, every
30 s for 10 minutes, then it's left alone with the reason (Run again tries it). A drive without
room for the next copy makes the job wait, telling the owner once, and the job carries on by itself
once there's room; so it does for the drive its copies go to, when that isn't connected.

A job asked to end after the video it's on finishes that one (checked and put in place), starts
no other and ends there, the rest as they were for Run again; the ask can be taken back till then.

What's asked of a job is written to the records first and the video being worked on looked at
after, while the worker says which video it's on before it takes it in the records: an ask that
lands as the worker moves on is seen by one or the other, never by neither.
"""

import ctypes
import json
import logging
import shutil
import sqlite3
import sys
import threading
import time
from collections.abc import Callable, Generator, Sequence
from contextlib import closing, contextmanager
from dataclasses import dataclass, field, replace
from datetime import datetime, timedelta
from pathlib import Path, PurePath, PureWindowsPath
from typing import Any, Literal, cast

from tatami import db, drives, following, library, preferences, speeds, swap, system
from tatami.config import DataPaths
from tatami.core import moved, timeline
from tatami.core.choices import DAYS_KEPT, Quality
from tatami.core.decide import in_use
from tatami.core.keeping import LeftOut, left_out_to_json
from tatami.core.languages import chosen as chosen_languages
from tatami.core.progress import STEPS, Progress, Step
from tatami.core.speeds import Kind
from tatami.core.ticks import at_or_inside, key, touch
from tatami.core.timeline import FileWork, Hours, Pace, StepWork
from tatami.events import Notify
from tatami.ffmpeg import Programs, Stopped
from tatami.naming import Naming
from tatami.places import PlaceError, Places
from tatami.shrink import Choice, Outcome, ShrinkError, shrink
from tatami.swap import SwapError

log = logging.getLogger(__name__)

type Starts = Literal["now", "tonight"]
type Shrinker = Callable[..., Outcome]

TRIES = 2  # starts a video gets, counting one a crash cut short
IDLE = 30.0  # seconds the worker rests with nothing to do; a change wakes it at once
HOLD_EVERY = timedelta(seconds=30)  # a video open in another program is tried again this often
HOLD_FOR = timedelta(minutes=10)  # once nothing else is left, for this long
ROOM_EVERY = timedelta(seconds=30)  # a drive without room is looked at again this often
LOOK_EVERY = 60.0  # seconds between the worker's looks at the folders of the job it's on
OVER = ("done", "left", "failed", "put_back")
UNFINISHED = ("waiting", "running", "paused")
WORKING = ("measuring", "shrinking", "checking", "swapping")
_CUT_SHORT = (
    "Tatami stopped twice while shrinking this one, so it stopped trying. The original is as it "
    "was. Run again tries it."
)
_WENT_WRONG = (
    "Something went wrong inside Tatami, so the original is as it was. Run again tries it; "
    "Tatami's log says what happened."
)


class JobError(Exception):
    """A change to the line the job can't take, in plain words."""


@dataclass
class Live:
    """The video being worked on now, as ffmpeg last reported it."""

    job_id: int
    file_id: int
    began: datetime  # this stretch of work's start
    step: Step = "measuring"
    done: int = 0
    total: int = 0
    speed: float | None = None
    piece: int | None = None
    pieces: int | None = None
    pace: Pace = field(default_factory=Pace)
    step_began: float = field(default_factory=time.monotonic)
    took: dict[str, float] = field(default_factory=dict[str, float])  # the steps done, so far
    spent: dict[str, float] = field(default_factory=dict[str, float])  # each step's, all told

    def moved_to(self, step: Step, moment: float) -> None:
        """The work went on to `step`: the step before is done, with all the time it took. A
        step made again (the copy's look fell short of its check) is to do again, with the
        steps after it, though the time they took still counts."""
        self.spent[self.step] = self.spent.get(self.step, 0.0) + (moment - self.step_began)
        self.took[self.step] = self.spent[self.step]
        if STEPS.index(step) <= STEPS.index(self.step):
            for again in STEPS[STEPS.index(step) :]:
                self.took.pop(again, None)
        self.step, self.step_began = step, moment

    def so_far(self, moment: float) -> dict[Step, float]:
        """What each step has taken so far, the one running till `moment` too."""
        spent: dict[Step, float] = {step: self.spent[step] for step in STEPS if step in self.spent}
        spent[self.step] = spent.get(self.step, 0.0) + (moment - self.step_began)
        return spent


class Jobs:
    def __init__(
        self,
        paths: DataPaths,
        programs: Callable[[], Programs | None],
        *,
        now: Callable[[], datetime],
        notify: Notify = lambda _title, _body, link=None: None,
        shrinker: Shrinker = shrink,
        places: Places | None = None,
        connected: Callable[[str], bool] = library.connected,
        naming: Naming | None = None,
        fetch: Callable[[], object] = lambda: None,
    ) -> None:
        """`shrinker` shrinks one video (tests pass a stand-in); `connected` says whether a
        path's drive is there; `naming` names sound tracks that don't say their language;
        `fetch` starts fetching the tools Setup fetches that aren't here (tatami/tools.py), for
        a video whose extra layer waits for one."""
        self._paths = paths
        self._naming = naming
        self._programs = programs
        self._fetch = fetch
        self._now = now
        self._notify = notify
        self._shrink = shrinker
        self._places = places or Places()
        self._connected = connected
        self._lock = threading.Lock()
        self._wake = threading.Event()
        self._stopping = threading.Event()
        self._idle = threading.Event()
        self._idle.set()
        self._asked = 0
        self._thread: threading.Thread | None = None
        self._live: Live | None = None
        self._pausing: set[int] = set()
        self._cancelling: set[int] = set()
        # Stopping at once to go back in line: for a job run in its place, or as the job is to
        # end after another of its videos.
        self._yielding: set[int] = set()
        self._floor: dict[int, float] = {}  # each job's bar so far: it never moves back
        self._told_room: set[str] = set()
        self._following = threading.Lock()  # the line changes its videos one caller at a time
        self._looked: tuple[int, float] | None = None  # the job whose folders were looked at, when

    # The worker's life

    def start(self) -> None:
        """Settles what a crash cut short, then works through what's waiting."""
        with closing(db.connect(self._paths.database)) as conn:
            recover(conn, self._now())
        self._stopping.clear()
        self._idle.clear()
        self._thread = threading.Thread(target=self._loop, name="jobs", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stopping.set()
        self._wake.set()
        if self._thread is not None:
            self._thread.join(timeout=15)

    def wake(self) -> None:
        with self._lock:
            self._asked += 1
            self._idle.clear()
        self._wake.set()

    def wait(self, timeout: float | None = None) -> bool:
        """Till nothing more can be done now (tests). True when so."""
        return self._idle.wait(timeout)

    def has_card(self) -> bool:
        """Whether a video is being worked on: the plan's measuring and the PC check's timing
        wait."""
        with self._lock:
            return self._live is not None

    def live(self) -> Live | None:
        with self._lock:
            return self._live

    def floor(self, job_id: int, value: float) -> float:
        """A job's bar as shown: never back from where it was."""
        with self._lock:
            shown = max(self._floor.get(job_id, 0.0), value)
            self._floor[job_id] = shown
            return shown

    # What the owner asks

    def add(self, conn: sqlite3.Connection, starts: Starts) -> int:
        """A job of the videos ticked now, with the choices as they are: "now" ahead of what
        waits, "tonight" behind it. A video waiting in a job already stays in that one. Returns
        its number; raises JobError when there's no video for it."""
        with self._following, library.arriving:
            snapshot = library.Snapshot(conn)
            if not snapshot.ticked():
                raise JobError("Tick the videos to shrink first.")
            videos = snapshot.to_start()
            if not videos:
                raise JobError("Every ticked video is waiting in a job already.")
            decisions = sorted(snapshot.ticks)
            job_id = _new_job(
                conn, snapshot, snapshot.choices, decisions, videos, starts, self._now()
            )
        self.wake()
        return job_id

    def again(self, conn: sqlite3.Connection, job_id: int) -> int | None:
        """A new job from a job's ticks and choices, of the videos not yet shrunk under them
        (judged by its own choices, not Shrink's as they are now): a folder ticked whole takes
        in videos added since. None when there are none."""
        row = conn.execute("SELECT * FROM jobs WHERE id = ?", (job_id,)).fetchone()
        if row is None:
            return None
        decided = cast("list[str]", json.loads(row["ticks"]))
        chosen = following.choices_of(row)
        with self._following, library.arriving:
            snapshot = library.Snapshot(conn, chosen)
            own = library.sources_of(conn, job_id)
            others = library.of_another_drive(snapshot.sources, own)
            # Those a job shrank already (replaced, or copied to a folder): the reader may not
            # have read them again yet.
            shrunk = {
                key(each["original"])
                for each in conn.execute(
                    "SELECT original FROM swaps WHERE state IN ('done', 'cleared')"
                )
            }
            videos = [
                video
                for video in snapshot.videos
                if video.tickable
                and key(video.path) not in shrunk
                and key(video.path) not in snapshot.in_jobs
                and any(at_or_inside(video.path, each) for each in decided)
                and not any(at_or_inside(video.path, each) for each in others)
            ]
            if not videos:
                return None  # every video it took in is shrunk, or waits in a job
            new = _new_job(conn, snapshot, chosen, decided, videos, row["starts"], self._now())
        self.wake()
        return new

    def keep_up(self, conn: sqlite3.Connection | None = None) -> None:
        """Brings the jobs in line up to date with their folders (tatami/following.py). The
        reader asks when it found or read something, on its own thread, and the worker before
        each video. A job that changed shows its bar as it stands now: with more to do, it
        moves back once, rather than sitting still till the work catches up."""
        if conn is None:
            with closing(db.connect(self._paths.database)) as own:
                self.keep_up(own)
            return
        with self._following, library.arriving:  # no path changes its letter meanwhile
            changed = following.follow(conn, self._now(), connected=self._connected)
        if changed:
            with self._lock:
                for job_id in changed:
                    self._floor.pop(job_id, None)
            self.wake()

    def pause(self, conn: sqlite3.Connection, job_id: int) -> None:
        """The piece being made stops at once; nothing more of the job starts till it resumes."""
        with conn:
            conn.execute(
                "UPDATE jobs SET state = 'paused', paused_at = ? "
                "WHERE id = ? AND state IN ('waiting', 'running')",
                (self._stamp(), job_id),
            )
        with self._lock:
            if self._live is not None and self._live.job_id == job_id:
                self._pausing.add(job_id)
        self.wake()

    def resume(self, conn: sqlite3.Connection, job_id: int) -> None:
        """Carries on, counting how long it was paused in the hours it may work in."""
        row = conn.execute(
            "SELECT starts, paused_at FROM jobs WHERE id = ? AND state = 'paused'", (job_id,)
        ).fetchone()
        since = moment(row["paused_at"]) if row is not None else None
        paused = 0.0
        if row is not None and since is not None:
            starts: Starts = "tonight" if row["starts"] == "tonight" else "now"
            paused = moved.job_seconds(since, self._now(), starts, night_hours(conn))
        with conn:
            conn.execute(
                "UPDATE jobs SET state = CASE WHEN started_at IS NULL THEN 'waiting' "
                "ELSE 'running' END, paused_for = paused_for + ?, paused_at = NULL "
                "WHERE id = ? AND state = 'paused'",
                (paused, job_id),
            )
        with self._lock:
            self._pausing.discard(job_id)
        self._told_room.clear()
        self.wake()

    def move(self, conn: sqlite3.Connection, job_id: int, to: int) -> None:
        """A job in line moved to place `to` among those after the job now (0 is next), the
        others keeping their order. The job now stays where it is: Run now puts another in its
        place."""
        order = _line(conn)
        if job_id not in order[1:]:
            raise JobError(
                "Only a job waiting its turn moves in line."
                if job_id in order
                else "That job is over, or isn't there."
            )
        rest = [each for each in order[1:] if each != job_id]
        rest.insert(max(0, min(to, len(rest))), job_id)
        _renumber(conn, [order[0], *rest])
        self.wake()

    def run_now(self, conn: sqlite3.Connection, job_id: int) -> None:
        """A job in line put in place of the job now: it goes to the head of the line and runs
        straight through (a job for tonight runs now when asked to), resumed if it was paused.
        The job that was running stops at once, losing the piece being made as a pause does,
        and waits next in line, to carry on where it stopped when its turn comes. The job now
        itself, made for tonight, runs straight through from now rather than wait for its night;
        one that runs straight through already is left as it is."""
        order = _line(conn)
        if job_id not in order:
            raise JobError("That job is over, or isn't there.")
        starts = conn.execute("SELECT starts FROM jobs WHERE id = ?", (job_id,)).fetchone()[0]
        if order[0] == job_id:
            if starts == "tonight":
                self.resume(conn, job_id)
                with conn:
                    _straight_through(conn, job_id, self._stamp())
                self.wake()
            return
        self.resume(conn, job_id)
        swap = {"in": job_id, "out": order[0], "starts": starts}
        with conn:
            _straight_through(conn, job_id, self._stamp())
            conn.execute(
                "INSERT INTO settings (key, value) VALUES (?, ?) "
                "ON CONFLICT (key) DO UPDATE SET value = excluded.value",
                (_SWAP, json.dumps(swap)),
            )
        _renumber(conn, [job_id, *(each for each in order if each != job_id)])
        self._yield(order[0])
        self.wake()

    def swapped_from(self, conn: sqlite3.Connection) -> int | None:
        """The job Run now put the job now in place of, while it still waits next."""
        swap = _swap(conn)
        return swap["out"] if swap is not None else None

    def swap_back(self, conn: sqlite3.Connection) -> int:
        """Undoes Run now: the job it stood in for goes back at the head of the line, and the
        job that was run now waits next, with its hours as they were (a job for tonight goes
        back to nights only). Returns the job that's now first."""
        swap = _swap(conn)
        if swap is None:
            raise JobError("There's nothing to swap back: the line has changed since.")
        order = _line(conn)
        with conn:
            conn.execute(
                "UPDATE jobs SET starts = ?1, "
                "now_since = CASE WHEN ?1 = 'tonight' THEN NULL ELSE now_since END WHERE id = ?2",
                (swap["starts"], swap["in"]),
            )
            conn.execute("DELETE FROM settings WHERE key = ?", (_SWAP,))
        _renumber(conn, [swap["out"], swap["in"], *order[2:]])
        self._yield(swap["in"])
        self.wake()
        return swap["out"]

    def _yield(self, job_id: int) -> None:
        """The job's video stops at once, if it's being worked on, for a job put in its place:
        its piece being made is dropped, as a pause drops it, and the rest is kept."""
        with self._lock:
            if self._live is not None and self._live.job_id == job_id:
                self._yielding.add(job_id)

    def cancel(self, conn: sqlite3.Connection, job_id: int) -> None:
        """Ends a job: the video being worked on stops at once (one being put in place finishes
        first: nothing is left half moved); the videos done stay done."""
        _end(conn, job_id, "cancelled", self._stamp())
        with self._lock:  # looked at once the records say so: the worker takes no video of it now
            if self._live is not None and self._live.job_id == job_id:
                self._cancelling.add(job_id)
        self.wake()

    def end_after(self, conn: sqlite3.Connection, job_id: int, file_id: int) -> None:
        """The job ends once this video of its is done, checked and put in place (the one being
        worked on, as the owner saw it): no other video of it starts, and those done stay done
        (Run again takes the rest). When that video is over already, the job ends there and
        then, and a video started since goes back in line; when it went back in line itself (a
        pause, the night's end), it's finished once the job carries on, and no other is.
        Raises JobError when the video isn't the job's."""
        known = conn.execute(
            "SELECT 1 FROM job_files WHERE id = ? AND job_id = ?", (file_id, job_id)
        ).fetchone()
        if known is None:
            raise JobError("That video isn't in this job.")
        with conn:
            conn.execute(
                "UPDATE jobs SET ends_after = ? "
                "WHERE id = ? AND state IN ('waiting', 'running', 'paused')",
                (file_id, job_id),
            )
        with self._lock:  # on another of its videos by now: that one stops, as none was to start
            live = self._live
            if live is not None and live.job_id == job_id and live.file_id != file_id:
                self._yielding.add(job_id)
        self.wake()

    def keep_going(self, conn: sqlite3.Connection, job_id: int) -> None:
        """Takes back the ask to end after a video: the job carries on with the rest."""
        with conn:
            conn.execute(
                "UPDATE jobs SET ends_after = NULL "
                "WHERE id = ? AND state IN ('waiting', 'running', 'paused')",
                (job_id,),
            )
        self.wake()

    # The worker

    def _loop(self) -> None:
        while not self._stopping.is_set():
            with self._lock:
                seen = self._asked
            try:
                worked = self._next()
            except Exception:  # the worker must outlive any one problem
                log.exception("A job hit a problem")
                worked = False
            if not worked:
                with self._lock:
                    if self._asked == seen:
                        self._idle.set()
                self._wake.wait(IDLE)
                self._wake.clear()

    def _next(self) -> bool:
        """Works on the next video that may go now. False when none can."""
        with closing(db.connect(self._paths.database)) as conn:
            self._settle(conn)
            self.keep_up(conn)
            if self._end_as_asked(conn):
                return True
            job = _head(conn)
            if job is None or job["state"] == "paused":
                _stay_awake(False)
                return False
            now = self._now()
            hours = night_hours(conn)
            if job["starts"] == "tonight" and not timeline.at_night(now, hours):
                wait_for(conn, job["id"], f"the night ({hours.start:%H:%M})")
                _stay_awake(preferences_keep_awake(conn))  # so the night's work starts
                return False
            programs = self._programs()
            kept = cast("dict[str, Any]", json.loads(job["choices"]))
            machine = library.machine(conn, kept.get("format", "hevc"))
            if programs is None or machine.encoder is None:
                wait_for(
                    conn,
                    job["id"],
                    "ffmpeg to be fetched" if programs is None else "an encoder that works here",
                )
                return False
            only: int | None = job["ends_after"]  # asked to end after this video: no other goes
            if only is None:
                self._look(conn, job)
            chosen = self._choose(conn, job["id"], now, only)
            if chosen is None and only is None:  # nothing left, unless its folders hold more now
                self._look(conn, job, at_once=True)
                chosen = self._choose(conn, job["id"], now)
            if isinstance(chosen, int):
                chosen = self._folder_away(kept) or chosen
            if isinstance(chosen, str):
                if drives.look(conn):  # a drive that has another letter now
                    return True
                wait_for(conn, job["id"], chosen)
                return False
            if chosen is None:
                self._finished(conn, job["id"])
                return True
            live = Live(int(job["id"]), chosen, self._now())
            with self._lock:
                self._live = live  # said before it's taken: what's asked from here on stops it
            file = self._take(conn, live)
            if file is None:  # the job was paused, cancelled, put behind another or asked to
                self._let_go(live.job_id)  # end after another video, in that moment
                return True
            awake = preferences_keep_awake(conn)
            with _awake(awake):
                self._run(conn, job, file, programs, machine, live)
            return True

    def _settle(self, conn: sqlite3.Connection) -> None:
        """A swap or a put back cut short as its drive went is settled once the drive is back
        (tatami/swap.py), whatever letter it has, and its video with it."""
        if not swap.cut_short(conn):
            return
        drives.follow(conn)
        for each in swap.recover(conn, self._now()):
            settled(conn, each, self._now())

    def _take(self, conn: sqlite3.Connection, live: Live) -> sqlite3.Row | None:
        """Marks the job as running and its video as being worked on, when the job is still
        the one to work on (not paused, cancelled or put behind another since the worker looked,
        nor asked to end after another video) and the video still waits. None otherwise, with
        nothing changed."""
        stamp = live.began.isoformat()
        with conn:
            still = conn.execute(
                "UPDATE jobs SET state = 'running', started_at = COALESCE(started_at, ?1), "
                "waiting_for = NULL WHERE id = ?2 AND state IN ('waiting', 'running') "
                "AND (ends_after IS NULL OR ends_after = ?3) "
                "AND id = (SELECT id FROM jobs WHERE state IN ('waiting', 'running', 'paused') "
                "ORDER BY position, id LIMIT 1) RETURNING id",
                (stamp, live.job_id, live.file_id),
            ).fetchone()
            if still is None:
                return None
            file: sqlite3.Row | None = conn.execute(
                "UPDATE job_files SET state = 'measuring', attempts = attempts + 1, "
                "started_at = COALESCE(started_at, ?) WHERE id = ? AND state = 'waiting' "
                "RETURNING *",
                (stamp, live.file_id),
            ).fetchone()
        return file

    def _let_go(self, job_id: int) -> None:
        """No video of the job is being worked on any more: what was asked of it while one was
        has been done."""
        with self._lock:
            self._live = None
            self._pausing.discard(job_id)
            self._yielding.discard(job_id)
            self._cancelling.discard(job_id)

    def _end_as_asked(self, conn: sqlite3.Connection) -> bool:
        """Ends each job asked to end after a video once that video is over (done, left alone or
        failed), or isn't the job's any more. True when one ended."""
        asked = conn.execute(
            "SELECT id FROM jobs WHERE state IN ('waiting', 'running', 'paused') "
            "AND ends_after IS NOT NULL AND NOT EXISTS (SELECT 1 FROM job_files "
            "WHERE job_files.id = jobs.ends_after AND job_files.job_id = jobs.id "
            "AND job_files.state NOT IN ('done', 'left', 'failed', 'put_back'))"
        ).fetchall()
        for row in asked:
            self._ended_early(conn, int(row["id"]))
        return bool(asked)

    def _look(self, conn: sqlite3.Connection, job: sqlite3.Row, *, at_once: bool = False) -> None:
        """Looks at the folders of the job being worked on again (what it was ticked for, while
        that's still under Shrink's From), when the last look is a minute old or `at_once`: a
        video added since joins it, and one that's gone leaves it. Only this job's folders, and
        only while it works: a job waiting for its night wakes no drive."""
        job_id = int(job["id"])
        with self._lock:
            looked = self._looked if not at_once else None
        if looked is not None and looked[0] == job_id and time.monotonic() - looked[1] < LOOK_EVERY:
            return
        roots = library.roots(conn)
        found = 0
        for decided in cast("list[str]", json.loads(job["ticks"])):
            if any(at_or_inside(decided, root) for root in roots):
                found += library.index(conn, decided, self._now)
        with self._lock:
            self._looked = (job_id, time.monotonic())
        if found:
            self.keep_up(conn)

    def _choose(
        self, conn: sqlite3.Connection, job_id: int, now: datetime, only: int | None = None
    ) -> int | str | None:
        """The next video of a job that may go now; what the job waits for when none may; None
        when none is left. With `only`, that video or none: the job ends after it."""
        rows = conn.execute(
            "SELECT id, path, held_since, held_until, reason FROM job_files "
            "WHERE job_id = ?1 AND state = 'waiting' AND (?2 IS NULL OR id = ?2) "
            "ORDER BY held_since IS NOT NULL, position, id",
            (job_id, only),
        ).fetchall()
        if not rows:
            return None
        reach = library.Reach(library.sources_of(conn, job_id), self._connected)
        waits: list[str] = []
        others_left = any(row["held_since"] is None for row in rows)
        for row in rows:
            if not reach.drive(row["path"]):
                waits.append(f"{library.drive_of(row['path'])} to be connected")
                continue
            home = reach.missing(row["path"])  # its letter may be another drive's now
            if home is not None:
                waits.append(f"{home} to be there")
                continue
            until = moment(row["held_until"])
            if until is not None and until > now:
                waits.append(row["reason"] or f"{PurePath(row['path']).name} to be closed")
                continue
            if row["held_since"] is not None and others_left and row["reason"] is None:
                continue  # open in another program: tried again once the others are done
            return int(row["id"])
        return waits[0] if waits else None

    def _folder_away(self, kept: dict[str, Any]) -> str | None:
        """What a job waits for when its copies go to a folder whose drive isn't there now."""
        folder = kept.get("folder") if kept.get("to") == "folder" else None
        if not folder:
            return None
        if not self._connected(folder):
            return f"{library.drive_of(folder)} to be connected"
        if not system.same_drive(folder, kept.get("volume"), system.volumes()):
            return f"{folder} to be there"
        return None

    def _went(
        self, conn: sqlite3.Connection, job_id: int, path: Path, kept: dict[str, Any]
    ) -> bool:
        """Whether the video's drive, or the one its copy goes to, went while it was worked on:
        that's no fault of the video's."""
        reach = library.Reach(library.sources_of(conn, job_id), self._connected)
        return not reach.there(str(path)) or self._folder_away(kept) is not None

    def _run(
        self,
        conn: sqlite3.Connection,
        job: sqlite3.Row,
        file: sqlite3.Row,
        programs: Programs,
        machine: library.Machine,
        live: Live,
    ) -> None:
        encoder = machine.encoder
        assert encoder is not None  # noqa: S101 - chosen only with one
        job_id, file_id, began = live.job_id, live.file_id, live.began
        kept = cast("dict[str, Any]", json.loads(job["choices"]))
        path = Path(file["path"])
        roots = [each.path for each in library.sources_of(conn, job_id)]
        choice = _choice(conn, kept, path, [*roots, *json.loads(job["ticks"])], encoder.format)

        def report(progress: Progress) -> None:
            moment = time.monotonic()
            with self._lock:
                if progress.step != live.step:
                    live.moved_to(progress.step, moment)
                    live.pace = Pace()
                    _set_step(conn, file_id, progress.step)
                live.done, live.total = progress.done, progress.total
                live.speed = progress.speed if progress.speed is not None else live.speed
                live.piece, live.pieces = progress.piece, progress.pieces
                live.pace.feed(moment, progress.done)

        def rest() -> bool:
            """The night's over, or a job was put ahead: the piece being made finishes first.
            Asked of the records as they are now: the job may have been told to run straight
            through since, or the night's hours changed."""
            head = _head(conn)
            if head is None or int(head["id"]) != job_id:
                return True
            return head["starts"] == "tonight" and not timeline.at_night(
                self._now(), night_hours(conn)
            )

        def stop() -> bool:
            with self._lock:
                asked = (
                    job_id in self._pausing
                    or job_id in self._cancelling
                    or job_id in self._yielding
                )
                step = live.step
            return asked or self._stopping.is_set() or (step != "shrinking" and rest())

        try:
            outcome = self._shrink(
                conn, programs, path, choice, encoder,
                keeps_hdr10=machine.keeps_hdr10, places=self._places, now=self._now,
                report=report, stop=stop, rest=rest, naming=self._naming,
            )  # fmt: skip
        except Stopped:
            self._stopped(conn, job_id, file_id, began, path, choice, self._so_far(live))
        except Exception as error:
            known = isinstance(error, ShrinkError)
            if known:
                log.warning("Shrinking %s failed: %s %s", path, error, error.said[-5:])
            else:
                log.exception("Shrinking %s hit a problem", path)
            if self._went(conn, job_id, path, kept):  # back in line, till it's there again
                self._back(conn, file_id, began, seconds=self._so_far(live))
            else:
                self._over(
                    conn, file_id, began, "failed", reason=str(error) if known else _WENT_WRONG,
                    seconds=self._steps_done(live),
                )  # fmt: skip
        else:
            left = outcome.left_alone
            if left is not None and left.final and self._went(conn, job_id, path, kept):
                # Not there, or not to be read, as its drive went: that says nothing of it.
                self._back(conn, file_id, began, seconds=dict(outcome.seconds))
            else:
                self._outcome(conn, job_id, file_id, began, outcome, encoder.format)
        finally:
            self._let_go(job_id)

    def _stopped(
        self,
        conn: sqlite3.Connection,
        job_id: int,
        file_id: int,
        began: datetime,
        path: Path,
        choice: Choice,
        seconds: dict[Step, float],
    ) -> None:
        """Back in line, not a try; the pieces made are kept, unless the job was cancelled (as
        the records say, which a cancel writes before the worker is told to stop)."""
        self._back(conn, file_id, began, seconds=seconds)
        state = conn.execute("SELECT state FROM jobs WHERE id = ?", (job_id,)).fetchone()[0]
        if state == "cancelled":
            target = choice.folder / (choice.inside or path.name) if choice.folder else path
            try:
                work = self._places.work_folder(path, target)
            except OSError, PlaceError:  # its drive isn't there: cleared out later
                return
            shutil.rmtree(work, ignore_errors=True)  # Tatami's own pieces only

    def _outcome(
        self,
        conn: sqlite3.Connection,
        job_id: int,
        file_id: int,
        began: datetime,
        outcome: Outcome,
        made: str,
    ) -> None:
        reason = outcome.left_alone
        if reason is None:
            self._over(
                conn, file_id, began, "done", after=outcome.after, quality=outcome.mean,
                worst=outcome.worst, worst_at=outcome.worst_at,
                swap_id=outcome.swap.id if outcome.swap else None,
                seconds=dict(outcome.seconds), made=made, left_out=outcome.left_out,
                work=outcome.work,
            )  # fmt: skip
            return
        if reason.final:  # the time it took counts in the job's correction, as a done one's
            self._over(
                conn, file_id, began, "left", reason=reason.words,
                seconds=dict(outcome.seconds), work=outcome.work,
            )  # fmt: skip
            return
        now = self._now()
        spent = dict(outcome.seconds)
        if reason.why == "offline":
            self._back(conn, file_id, began, seconds=spent)
        elif reason.why == "fetching":  # a tool its extra layer needs: fetched, then again
            self._fetch()
            self._back(
                conn, file_id, began, until=now + ROOM_EVERY,
                why="the tools that keep its extra layer", seconds=spent,
            )  # fmt: skip
        elif reason.why == "room":
            drive = library.drive_of(str(outcome.path))
            self._back(
                conn, file_id, began, until=now + ROOM_EVERY, why=f"room on {drive}", seconds=spent
            )
            if drive not in self._told_room:
                self._told_room.add(drive)
                self._tell(conn, f"{drive} needs room", reason.words)
        else:  # open in another program
            row = conn.execute(
                "SELECT held_since FROM job_files WHERE id = ?", (file_id,)
            ).fetchone()
            since = moment(row["held_since"]) if row is not None else None
            if since is not None and now - since >= HOLD_FOR:
                self._over(conn, file_id, began, "left", reason=in_use().words, seconds=spent)
                return
            with conn:
                conn.execute(
                    "UPDATE job_files SET held_since = COALESCE(held_since, ?) WHERE id = ?",
                    (now.isoformat(), file_id),
                )
            self._back(conn, file_id, began, until=now + HOLD_EVERY, seconds=spent)

    def _back(
        self,
        conn: sqlite3.Connection,
        file_id: int,
        began: datetime,
        *,
        until: datetime | None = None,
        why: str | None = None,
        seconds: dict[Step, float] | None = None,
    ) -> None:
        """A video back in line (its try given back), waiting till `until` for `why`. The time
        its steps took this stretch is kept (`spent`), to count with the next stretch's."""
        self._ran(conn, file_id, began)
        row = conn.execute("SELECT steps FROM job_files WHERE id = ?", (file_id,)).fetchone()
        steps = cast("dict[str, dict[str, float | None]]", json.loads(row["steps"]))
        for step, took in (seconds or {}).items():
            entry = steps.setdefault(step, {"estimate": 0.0})
            entry["spent"] = float(entry.get("spent") or 0.0) + took
        with conn:
            conn.execute(
                "UPDATE job_files SET state = 'waiting', attempts = MAX(attempts - 1, 0), "
                "held_until = ?, reason = ?, steps = ? WHERE id = ?",
                (until.isoformat() if until else None, why, json.dumps(steps), file_id),
            )

    def _over(
        self,
        conn: sqlite3.Connection,
        file_id: int,
        began: datetime,
        state: str,
        *,
        reason: str | None = None,
        after: int | None = None,
        quality: float | None = None,
        worst: float | None = None,
        worst_at: float | None = None,
        swap_id: int | None = None,
        seconds: dict[Step, float] | None = None,
        made: str | None = None,
        left_out: LeftOut | None = None,
        work: Sequence[tuple[Kind, float]] = (),
    ) -> None:
        """A video over, with what each of its steps took. From `work` (what one copy of it is
        worth in a step, once it has been made and checked) this PC's speed for videos like it
        is learnt: that work over all the time the step took, every stretch of work told and a
        copy made again too, as that's what the next one like it may take."""
        self._ran(conn, file_id, began)
        row = conn.execute("SELECT steps FROM job_files WHERE id = ?", (file_id,)).fetchone()
        steps = cast("dict[str, dict[str, float | None]]", json.loads(row["steps"]))
        for step, entry in steps.items():  # what each step took, every stretch of work told
            spent = entry.pop("spent", None)
            took = (seconds or {}).get(cast("Step", step))
            if took is not None or spent is not None:
                entry["took"] = (took or 0.0) + (spent or 0.0)
        for step, took in (seconds or {}).items():
            steps.setdefault(step, {"estimate": 0.0, "took": took})
        for kind, amount in work:
            took = steps.get(kind.step, {}).get("took")
            if took and amount > 0:
                speeds.learn(conn, kind, amount / took)
        with conn:
            conn.execute(
                "UPDATE job_files SET state = ?, reason = ?, bytes_after = COALESCE(?, "
                "bytes_after), quality = ?, worst = ?, worst_at = ?, swap_id = ?, steps = ?, "
                "made = ?, left_out = ?, ended_at = ?, held_since = NULL, held_until = NULL "
                "WHERE id = ?",
                (
                    state,
                    reason,
                    after,
                    quality,
                    worst,
                    worst_at,
                    swap_id,
                    json.dumps(steps),
                    made,
                    json.dumps(left_out_to_json(left_out)) if left_out is not None else None,
                    self._stamp(),
                    file_id,
                ),
            )
        if swap_id is not None:  # the tree shows it shrunk at once, and reads the copy again
            target = conn.execute("SELECT target FROM swaps WHERE id = ?", (swap_id,)).fetchone()
            if target is not None:
                library.read_again(conn, target["target"])

    def _ran(self, conn: sqlite3.Connection, file_id: int, began: datetime) -> None:
        """Notes a stretch of work on a video, for the nights' timeline."""
        row = conn.execute("SELECT runs FROM job_files WHERE id = ?", (file_id,)).fetchone()
        runs = cast("list[list[str]]", json.loads(row["runs"])) if row else []
        runs.append([began.isoformat(), self._now().isoformat()])
        with conn:
            conn.execute("UPDATE job_files SET runs = ? WHERE id = ?", (json.dumps(runs), file_id))

    def _finished(self, conn: sqlite3.Connection, job_id: int) -> bool:
        """A job with nothing left: done, and the owner told what it came to. Not when a video
        joined it at the last moment (the worker takes it next; False then), and with no word
        when every video left it before its turn: there's nothing to tell."""
        if not _end(conn, job_id, "done", self._stamp(), none_left=True):
            return False
        videos, shrunk, back = _came_to(conn, job_id)
        if videos:
            words = f"{shrunk} video{'' if shrunk == 1 else 's'} shrunk · {size_words(back)} back"
            self._tell(conn, "Shrinking is done", words)
        return True

    def _ended_early(self, conn: sqlite3.Connection, job_id: int) -> None:
        """A job over as the owner asked, after the video it was on: done when that was its
        last; else ended with the rest not started, and the owner told what it came to (it may
        be an hour since they asked)."""
        if self._finished(conn, job_id) or not _end(conn, job_id, "cancelled", self._stamp()):
            return
        videos, shrunk, back = _came_to(conn, job_id)
        words = f"{shrunk} of {videos} videos shrunk · {size_words(back)} back"
        self._tell(conn, "Shrinking ended early", words)

    def _tell(self, conn: sqlite3.Connection, title: str, body: str) -> None:
        if _notifications(conn):
            self._notify(title, body, link="/jobs")

    def _stamp(self) -> str:
        return self._now().isoformat()

    def _so_far(self, live: Live) -> dict[Step, float]:
        with self._lock:
            return live.so_far(time.monotonic())

    def _steps_done(self, live: Live) -> dict[Step, float]:
        """What the steps a video finished took, for one that failed: the step it failed in
        isn't one, so its seconds aren't set against that step's whole estimate."""
        with self._lock:
            return {step: live.took[step] for step in STEPS if step in live.took}


def preferences_keep_awake(conn: sqlite3.Connection) -> bool:
    row = conn.execute("SELECT value FROM settings WHERE key = 'keep_awake'").fetchone()
    return row is None or json.loads(row["value"]) is not False


def _notifications(conn: sqlite3.Connection) -> bool:
    row = conn.execute("SELECT value FROM settings WHERE key = 'notifications'").fetchone()
    return row is None or json.loads(row["value"]) is not False


def night_hours(conn: sqlite3.Connection) -> Hours:
    """The night's hours, as Settings > Shrinking has them."""

    def clock(name: str, default: str) -> str:
        row = conn.execute("SELECT value FROM settings WHERE key = ?", (name,)).fetchone()
        value = json.loads(row["value"]) if row else default
        return value if isinstance(value, str) else default

    start = timeline.clock(clock("night_start", "23:00"), timeline.time(23, 0))
    end = timeline.clock(clock("night_end", "07:00"), timeline.time(7, 0))
    return Hours(start, end)


def _new_job(
    conn: sqlite3.Connection,
    snapshot: library.Snapshot,
    chosen: library.Choices,
    decisions: Sequence[str],
    videos: Sequence[library.Video],
    starts: str,
    now: datetime,
) -> int:
    """A job of `videos` (those under `decisions` that are worth shrinking and wait in no other
    job), each with its steps' estimates."""
    machine = snapshot.machine
    kept = speeds.kept(conn)
    folders = {
        each.path: each.volume
        for each in snapshot.sources
        if any(touch(each.path, decided) for decided in decisions)
    }
    title = ", ".join(folders) or ", ".join(decisions)
    if chosen.folder and chosen.volume is None:
        chosen = replace(chosen, volume=system.volume_at(chosen.folder, system.volumes()))
    choices = library.choices_json(chosen)
    with conn:
        if starts == "now":
            first = conn.execute(
                "SELECT MIN(position) FROM jobs WHERE state IN ('waiting', 'running', 'paused')"
            ).fetchone()[0]
            position = (first if first is not None else 1) - 1
        else:
            last = conn.execute("SELECT MAX(position) FROM jobs").fetchone()[0]
            position = (last or 0) + 1
        job_id = int(
            conn.execute(
                "INSERT INTO jobs (title, starts, choices, ticks, sources, state, position, "
                "created_at) VALUES (?, ?, ?, ?, ?, 'waiting', ?, ?) RETURNING id",
                (
                    title,
                    starts,
                    json.dumps(choices),
                    json.dumps(list(decisions)),
                    json.dumps(folders),
                    position,
                    now.isoformat(),
                ),
            ).fetchone()[0]
        )
        rows: list[tuple[object, ...]] = []
        for at, video in enumerate(videos):
            found = following.reckoned(machine, kept, video)
            rows.append(
                (
                    job_id,
                    video.path,
                    at,
                    found.bytes,
                    found.after,
                    found.codec,
                    found.duration,
                    found.steps_json(),
                    int(found.guess),
                )
            )
        conn.executemany(
            "INSERT INTO job_files (job_id, path, position, state, bytes_before, bytes_after, "
            "codec, duration, steps, guess) VALUES (?, ?, ?, 'waiting', ?, ?, ?, ?, ?, ?)",
            rows,
        )
    return job_id


def _choice(
    conn: sqlite3.Connection,
    kept: dict[str, Any],
    path: Path,
    under: Sequence[str],
    format_: str,
) -> Choice:
    """How a job's video is shrunk, by the job's choices: in a new folder, under the name of the
    folder it's `under` (the job's own, then what was ticked) and the same sub-folders."""
    folder = kept.get("folder") if kept.get("to") == "folder" else None
    inside: PurePath | None = None
    if folder:
        base = next((each for each in under if at_or_inside(str(path), each)), None)
        if base is not None and key(base) != key(str(path)):
            parent = PureWindowsPath(base)
            inside = PurePath(parent.name or "") / PureWindowsPath(str(path)).relative_to(parent)
    quality = cast("Quality", kept.get("quality", "same"))
    languages = chosen_languages(kept.get("languages"))
    return Choice(
        quality=quality,
        format="av1" if format_ == "av1" else "hevc",
        keep="delete" if kept.get("originals") == "delete" else "week",
        folder=Path(folder) if folder else None,
        inside=inside,
        least=preferences.least_saving(conn),
        languages=frozenset(languages) if languages is not None else None,
    )


def _came_to(conn: sqlite3.Connection, job_id: int) -> tuple[int, int, int]:
    """A job's videos, how many of them were shrunk, and the bytes that gave back."""
    row = conn.execute(
        "SELECT COUNT(*) AS videos, COUNT(*) FILTER (WHERE state = 'done') AS shrunk, "
        "SUM(CASE WHEN state = 'done' THEN bytes_before - bytes_after ELSE 0 END) AS back "
        "FROM job_files WHERE job_id = ?",
        (job_id,),
    ).fetchone()
    return int(row["videos"]), int(row["shrunk"] or 0), int(row["back"] or 0)


def _straight_through(conn: sqlite3.Connection, job_id: int, stamp: str) -> None:
    """A job for tonight made one for now, and when: it runs straight through from here, and
    waits for its night no longer."""
    conn.execute(
        "UPDATE jobs SET starts = 'now', now_since = ?, "
        "waiting_for = CASE WHEN waiting_for LIKE 'the night%' THEN NULL ELSE waiting_for END "
        "WHERE id = ? AND starts = 'tonight'",
        (stamp, job_id),
    )


_SWAP = "last_swap"  # the settings row: what Run now last did, for Swap back


def _swap(conn: sqlite3.Connection) -> dict[str, Any] | None:
    """What Run now last did ({"in", "out", "starts"}), while it still stands: the job it ran is
    the job now, and the one it stood in for waits next."""
    row = conn.execute("SELECT value FROM settings WHERE key = ?", (_SWAP,)).fetchone()
    if row is None:
        return None
    swap = cast("dict[str, Any]", json.loads(row["value"]))
    order = _line(conn)
    if order[:2] != [swap.get("in"), swap.get("out")]:
        return None
    return swap


def _line(conn: sqlite3.Connection) -> list[int]:
    """The jobs not yet over, in the order they run: the job now first."""
    return [
        int(row["id"])
        for row in conn.execute(
            "SELECT id FROM jobs WHERE state IN ('waiting', 'running', 'paused') "
            "ORDER BY position, id"
        )
    ]


def _renumber(conn: sqlite3.Connection, order: Sequence[int]) -> None:
    """The jobs in line given places in `order`, from the first's place on: a job for now still
    goes ahead of them all, and one for tonight behind."""
    with conn:
        first = conn.execute(
            "SELECT MIN(position) FROM jobs WHERE state IN ('waiting', 'running', 'paused')"
        ).fetchone()[0]
        start = int(first) if first is not None else 0
        for place, job_id in enumerate(order):
            conn.execute("UPDATE jobs SET position = ? WHERE id = ?", (start + place, job_id))


def _head(conn: sqlite3.Connection) -> sqlite3.Row | None:
    """The job at the head of the line: the first not yet over."""
    row: sqlite3.Row | None = conn.execute(
        "SELECT * FROM jobs WHERE state IN ('waiting', 'running', 'paused') "
        "ORDER BY position, id LIMIT 1"
    ).fetchone()
    return row


def wait_for(conn: sqlite3.Connection, job_id: int, why: str) -> None:
    """A job waiting for `why`: "the night (23:00)", "room on D:". What it waited for last,
    but for the night, is kept to say why its finish moved."""
    with conn:
        if why.startswith("the night"):
            conn.execute("UPDATE jobs SET waiting_for = ? WHERE id = ?", (why, job_id))
        else:
            conn.execute(
                "UPDATE jobs SET waiting_for = ?, waited_on = ? WHERE id = ?", (why, why, job_id)
            )


def _set_step(conn: sqlite3.Connection, file_id: int, step: Step) -> None:
    with conn:
        conn.execute("UPDATE job_files SET state = ? WHERE id = ?", (step, file_id))


def _end(
    conn: sqlite3.Connection, job_id: int, state: str, stamp: str, *, none_left: bool = False
) -> bool:
    """A job over: done or cancelled. False when it was over already, or with `none_left`
    (a job done) when a video of it still waits or is being worked on."""
    with conn:
        ended = conn.execute(
            "UPDATE jobs SET state = ?, ended_at = ?, waiting_for = NULL "
            "WHERE id = ? AND state IN ('waiting', 'running', 'paused') AND (? OR NOT EXISTS ("
            "SELECT 1 FROM job_files WHERE job_id = jobs.id "
            "AND state NOT IN ('done', 'left', 'failed', 'put_back')))",
            (state, stamp, job_id, int(not none_left)),
        ).rowcount
    return bool(ended)


def recover(conn: sqlite3.Connection, now: datetime) -> None:
    """After Tatami stopped mid-video: a video whose copy got into place (the swap journal says
    so, tatami/swap.py settled it first) is done, and one whose original got back is put back;
    the rest go back in line, unless a crash cut them short twice."""
    with conn:
        conn.execute(
            "UPDATE job_files SET state = 'put_back' WHERE state = 'done' "
            "AND swap_id IN (SELECT id FROM swaps WHERE state = 'put_back')"
        )
    for row in conn.execute(
        f"SELECT * FROM job_files WHERE state IN {WORKING!r}"  # noqa: S608 - fixed words
    ).fetchall():
        swapped = conn.execute(
            "SELECT * FROM swaps WHERE original = ? AND state IN ('done', 'cleared') "
            "AND started_at >= ? ORDER BY id DESC LIMIT 1",
            (row["path"], row["started_at"] or ""),
        ).fetchone()
        with conn:
            if swapped is not None:
                conn.execute(
                    "UPDATE job_files SET state = 'done', bytes_after = ?, swap_id = ?, "
                    "ended_at = ? WHERE id = ?",
                    (swapped["copy_size"], swapped["id"], now.isoformat(), row["id"]),
                )
            elif row["attempts"] >= TRIES:
                conn.execute(
                    "UPDATE job_files SET state = 'failed', reason = ?, ended_at = ? WHERE id = ?",
                    (_CUT_SHORT, now.isoformat(), row["id"]),
                )
            else:
                conn.execute("UPDATE job_files SET state = 'waiting' WHERE id = ?", (row["id"],))


def settled(conn: sqlite3.Connection, done: swap.Swap, now: datetime) -> None:
    """A swap cut short has been settled (tatami/swap.py), and its job's video with it: done when
    its copy got into place, put back when its original did, else in line as it was."""
    with conn:
        if done.state == "put_back":
            conn.execute("UPDATE job_files SET state = 'put_back' WHERE swap_id = ?", (done.id,))
        elif done.state in ("done", "cleared"):
            conn.execute(
                "UPDATE job_files SET state = 'done', bytes_after = ?, swap_id = ?, ended_at = ?, "
                "reason = NULL, held_since = NULL, held_until = NULL WHERE id = ("
                "SELECT id FROM job_files WHERE path = ? AND state IN ('waiting', 'failed') "
                "AND started_at <= ? ORDER BY started_at DESC, id DESC LIMIT 1)",
                (done.copy_size, done.id, now.isoformat(), str(done.original), done.started_at),
            )
    library.read_again(conn, str(done.target))


def put_back(conn: sqlite3.Connection, file_id: int, now: datetime) -> None:
    """A job's video put back as it was, journaled (tatami/swap.py): only while its original is
    kept. Raises SwapError when it can't be."""
    row = conn.execute("SELECT swap_id FROM job_files WHERE id = ?", (file_id,)).fetchone()
    if row is None or row["swap_id"] is None:
        raise SwapError("This video wasn't replaced, so there's nothing to put back.")
    done = swap.put_back(conn, row["swap_id"], now)
    with conn:
        conn.execute("UPDATE job_files SET state = 'put_back' WHERE id = ?", (file_id,))
    library.read_again(conn, str(done.target))


_SAVED = "saved_by_forgotten_jobs"  # the settings row: what forgotten jobs saved, in bytes
_SAVING = (
    "SELECT COALESCE(SUM(bytes_before - bytes_after), 0) FROM job_files "
    "WHERE state = 'done' AND bytes_after IS NOT NULL"
)


def saved_so_far(conn: sqlite3.Connection) -> int:
    """The bytes every shrunk video saved, those of jobs since forgotten too."""
    row = conn.execute("SELECT value FROM settings WHERE key = ?", (_SAVED,)).fetchone()
    forgotten = json.loads(row["value"]) if row is not None else 0
    if not isinstance(forgotten, int) or isinstance(forgotten, bool):
        forgotten = 0
    return int(conn.execute(_SAVING).fetchone()[0]) + forgotten


def forget(conn: sqlite3.Connection, before: datetime | None) -> int:
    """Forgets the records of jobs that ended before `before` (every job over, with None).
    Videos never change, and a job with an original still kept stays, so it can be put back.
    What a forgotten job saved still counts in what's saved so far. Returns how many jobs were
    forgotten."""
    forgotten = 0
    for row in conn.execute(
        "SELECT id, ended_at FROM jobs WHERE state IN ('done', 'cancelled')"
    ).fetchall():
        ended = moment(row["ended_at"])
        if before is not None and (ended is None or ended >= before):
            continue
        kept = conn.execute(
            "SELECT 1 FROM job_files JOIN swaps ON swaps.id = job_files.swap_id "
            "WHERE job_files.job_id = ? AND swaps.state = 'done' "
            "AND swaps.quarantine IS NOT NULL LIMIT 1",
            (row["id"],),
        ).fetchone()
        if kept is not None:
            continue
        with conn:
            total = saved_so_far(conn)
            conn.execute("DELETE FROM jobs WHERE id = ?", (row["id"],))
            # What's no longer in the records: the forgotten jobs' savings, this one's now too.
            unrecorded = total - int(conn.execute(_SAVING).fetchone()[0])
            conn.execute(
                "INSERT INTO settings (key, value) VALUES (?, ?) "
                "ON CONFLICT (key) DO UPDATE SET value = excluded.value",
                (_SAVED, json.dumps(unrecorded)),
            )
        forgotten += 1
    return forgotten


def forget_old(conn: sqlite3.Connection, now: datetime) -> int:
    """Each day: the records older than Settings > Your data keeps (forever unless chosen)."""
    row = conn.execute("SELECT value FROM settings WHERE key = 'history_days'").fetchone()
    days = json.loads(row["value"]) if row is not None else None
    if not isinstance(days, int) or isinstance(days, bool) or days <= 0:
        return 0
    return forget(conn, now - timedelta(days=days))


def size_words(size: int) -> str:
    """ "1.5 TB", "210 GB", "38 MB"."""
    if size >= 1e12:
        return f"{size / 1e12:.1f} TB"
    if size >= 1e9:
        return f"{size / 1e9:.0f} GB" if size >= 1e10 else f"{size / 1e9:.1f} GB"
    return f"{max(round(size / 1e6), 0)} MB"


def moment(stamp: object) -> datetime | None:
    if not isinstance(stamp, str) or not stamp:
        return None
    try:
        found = datetime.fromisoformat(stamp)
    except ValueError:
        return None
    return found if found.tzinfo else found.astimezone()


def _stay_awake(wanted: bool) -> None:
    """Keeps Windows from sleeping while a job for tonight waits for its night, so it starts,
    or lets it sleep again (the worker's thread asks for this, and only it)."""
    if sys.platform == "win32":
        continuous, system = 0x80000000, 0x00000001  # ES_CONTINUOUS, ES_SYSTEM_REQUIRED
        ctypes.windll.kernel32.SetThreadExecutionState(continuous | (system if wanted else 0))


@contextmanager
def _awake(wanted: bool) -> Generator[None]:
    """Keeps Windows from sleeping while a video is worked on (the screen may still turn off)."""
    if sys.platform != "win32" or not wanted:
        yield
        return
    continuous, system = 0x80000000, 0x00000001  # ES_CONTINUOUS, ES_SYSTEM_REQUIRED
    kernel = ctypes.windll.kernel32
    kernel.SetThreadExecutionState(continuous | system)
    try:
        yield
    finally:
        kernel.SetThreadExecutionState(continuous)


# What the Jobs screen shows


def _with_spent(
    took: float | None, steps: dict[str, dict[str, float | None]], each: StepWork
) -> float | None:
    """A step the video running has done this stretch, with what earlier stretches spent on it."""
    if took is None:
        return None
    return took + float(steps.get(each.step, {}).get("spent") or 0.0)


def file_work(row: sqlite3.Row, live: Live | None) -> FileWork:
    """A job's video's work, for the bar and the time left."""
    steps = cast("dict[str, dict[str, float | None]]", json.loads(row["steps"]))
    work = tuple(
        StepWork(
            step,
            float(steps.get(step, {}).get("estimate") or 0.0),
            steps.get(step, {}).get("took"),
        )
        for step in STEPS
    )
    over = row["state"] in OVER
    if live is not None and live.file_id == row["id"] and not over:
        done_steps = tuple(
            StepWork(each.step, each.estimate, _with_spent(live.took.get(each.step), steps, each))
            for each in work
        )
        within = live.done / live.total if live.total else 0.0
        return FileWork(int(row["id"]), done_steps, False, live.step, within)
    return FileWork(int(row["id"]), work, over)


def kept_until(done_at: str | None) -> str | None:
    """The day a kept original goes."""
    done = moment(done_at)
    return (done + timedelta(days=DAYS_KEPT)).date().isoformat() if done else None
