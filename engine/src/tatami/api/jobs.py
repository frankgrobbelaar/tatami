"""Jobs: making one, the Jobs screen (the job now with its bar, time left and nights, what's next
and what's done), the actions on a job, a finished video's card with its frames and putting it
back, and forgetting old records (docs/stack/jobs.md). A job with videos the reader has yet to
read says how many (`reading`) and no finish, nor do the jobs behind it: their time isn't known
till they're read."""

import json
import secrets
import sqlite3
import time
from collections import defaultdict
from datetime import datetime, timedelta
from pathlib import Path, PureWindowsPath
from typing import Annotated, Literal, cast

from fastapi import APIRouter, HTTPException, Query, Response, status

from tatami import jobs, library, probe, system
from tatami.api.common import ApiModel, Database, Paths, Reading, Toolbox, Working
from tatami.core import moved, timeline
from tatami.core.facts import label
from tatami.core.keeping import left_out_from_json
from tatami.core.languages import name_of
from tatami.core.layers import layers_of
from tatami.core.progress import STEPS, Step
from tatami.core.ticks import key
from tatami.ffmpeg import FfmpegError, Programs, run_checked
from tatami.swap import SwapError

router = APIRouter(tags=["jobs"])

type When = Literal["now", "tonight"]
type JobState = Literal["waiting", "running", "paused", "done", "cancelled"]
type FileState = Literal[
    "waiting", "measuring", "shrinking", "checking", "swapping", "done", "left", "failed", "putBack"
]
_FORMATS = {"hevc": "HEVC", "av1": "AV1"}


class Making(ApiModel):
    when: When


class Moving(ApiModel):
    """Where a job in line goes: its place among the jobs after the job now, 0 being next."""

    to: int


class EndingAfter(ApiModel):
    """The video a job is to end after: the one it's working on, as Jobs shows it."""

    file: int


class JobSummary(ApiModel):
    id: int
    title: str
    to: Literal["replace", "folder"]
    originals: Literal["keep", "delete"]
    folder: str | None
    when: When
    state: JobState
    videos: int
    # Its waiting videos the reader has yet to read: their time isn't in `work` till they are,
    # so there's no `finish` meanwhile, for it or the jobs behind it.
    reading: int
    done: int
    left_alone: int
    failed: int
    bytes_before: int
    bytes_after: int | None
    work: float
    work_left: float
    finish: str | None
    give_or_take: float | None
    created_at: str
    started_at: str | None
    ended_at: str | None
    # It ended once the video it was on was done, as the owner asked, the rest not started.
    ended_early: bool
    # The video a job in line ends after, by name, when asked to: `work_left` (and the job
    # now's `finish`) are that video's alone, as no other of its videos will be started.
    ends_after: str | None


class StepNow(ApiModel):
    step: Step
    state: Literal["done", "now", "next"]
    seconds: float | None


class FileNow(ApiModel):
    id: int
    path: str
    name: str
    bytes: int
    after: int | None
    step: Step
    steps: list[StepNow]
    progress: float
    speed: float | None
    piece: int
    pieces: int
    left: float | None


class Block(ApiModel):
    start: float
    length: float
    kind: Literal["done", "now", "planned"]
    done: float | None
    file_id: int | None


class Night(ApiModel):
    date: str
    label: str
    note: str
    now: bool
    blocks: list[Block]


class Said(ApiModel):
    said: float
    took: float


class JobNow(JobSummary):
    progress: float
    guess: bool
    why: str | None
    last_night: Said | None
    waiting_for: str | None
    file: FileNow | None
    nights: list[Night]


class Day(ApiModel):
    day: str
    jobs: list[JobSummary]


class JobsNow(ApiModel):
    saved_so_far: int
    now: JobNow | None
    next: list[JobSummary]
    done: list[Day]
    # The job Run now put the job now in place of, while it still waits next: Swap back's.
    swapped_from: int | None = None


class FileRow(ApiModel):
    id: int
    path: str
    name: str
    state: FileState
    reason: str | None
    bytes_before: int
    bytes_after: int | None
    quality: float | None
    worst: float | None
    estimate: float | None
    took: float | None


class JobFiles(JobSummary):
    files: list[FileRow]


class Sized(ApiModel):
    codec: str
    bytes: int


class Tracks(ApiModel):
    sound: int
    subtitles: int
    chapters: bool
    attachments: int


class Checks(ApiModel):
    length: bool
    tracks: bool
    plays_to_end: bool
    name_and_dates: bool


class LeftOut(ApiModel):
    """What a copy left out with "Only these languages": how many sound tracks and subtitles,
    their languages by name, and whether every sound track was kept as none was in a chosen
    language."""

    sound: int
    subtitles: int
    languages: list[str]
    every_sound: bool


class FileCard(ApiModel):
    id: int
    job_id: int
    path: str
    name: str
    folder: str
    shrunk_at: str
    before: Sized
    after: Sized
    quality: float
    worst: float
    target: Literal["same", "closer", "smaller"]
    saved: int
    saved_percent: int
    duration: float
    tracks: Tracks
    left_out: LeftOut | None
    checks: Checks
    # The extra layer the copy kept on every frame: "Dolby Vision", "HDR10+", or both.
    layers: str | None
    moment: float
    can_compare: bool
    kept_until: str | None
    can_put_back: bool
    kept_away: bool  # the original is still kept, on a drive that isn't connected now


class Clearing(ApiModel):
    keep: Literal["day", "week", "month", "none"]


class Forgotten(ApiModel):
    forgotten: int


@router.post("/jobs")
def make_job(body: Making, conn: Database, worker: Working) -> JobSummary:
    """A job of the ticked videos that aren't waiting in one already."""
    try:
        job_id = worker.add(conn, body.when)
    except jobs.JobError as error:
        raise HTTPException(status.HTTP_409_CONFLICT, str(error)) from error
    return _view(conn, worker).summary(job_id)


@router.get("/jobs")
def get_jobs(conn: Database, worker: Working) -> JobsNow:
    view = _view(conn, worker)
    unfinished = [row for row in view.jobs if row["state"] in jobs.UNFINISHED]
    over = [row for row in view.jobs if row["state"] not in jobs.UNFINISHED]
    days: dict[str, list[JobSummary]] = defaultdict(list)
    for row in sorted(over, key=lambda row: (row["ended_at"] or "", row["id"]), reverse=True):
        ended = jobs.moment(row["ended_at"]) or jobs.moment(row["created_at"])
        days[ended.date().isoformat() if ended else ""].append(view.summary(row["id"]))
    return JobsNow(
        saved_so_far=jobs.saved_so_far(conn),
        now=view.now(unfinished[0]["id"]) if unfinished else None,
        next=[view.summary(row["id"]) for row in unfinished[1:]],
        done=[Day(day=day, jobs=found) for day, found in days.items()],
        swapped_from=worker.swapped_from(conn),
    )


@router.get("/jobs/{job_id}")
def get_job(job_id: int, conn: Database, worker: Working) -> JobFiles:
    view = _view(conn, worker)
    summary = view.summary(job_id)
    rows = conn.execute(
        "SELECT * FROM job_files WHERE job_id = ? ORDER BY position, id", (job_id,)
    ).fetchall()
    files: list[FileRow] = []
    for row in rows:
        work = jobs.file_work(row, None)
        took = [each.took for each in work.steps if each.took is not None]
        files.append(
            FileRow(
                id=row["id"],
                path=row["path"],
                name=PureWindowsPath(row["path"]).name,
                state="putBack" if row["state"] == "put_back" else row["state"],
                reason=row["reason"],
                bytes_before=row["bytes_before"],
                bytes_after=row["bytes_after"],
                quality=row["quality"],
                worst=row["worst"],
                estimate=work.work or None,
                took=sum(took) if row["state"] in ("done", "left", "failed") and took else None,
            )
        )
    return JobFiles(**summary.model_dump(), files=files)


@router.post("/jobs/look", status_code=status.HTTP_204_NO_CONTENT)
def look(conn: Database, reader: Reading) -> None:
    """Jobs is on screen: while jobs are in line, their folders are read again once the last
    reading is a minute old, so what was added, moved or taken away shows in them. With none in
    line nothing is read: no drive is woken for it."""
    if conn.execute(
        "SELECT 1 FROM jobs WHERE state IN ('waiting', 'running', 'paused') LIMIT 1"
    ).fetchone():
        reader.stale()


@router.post("/jobs/clear")
def clear_jobs(body: Clearing, conn: Database) -> Forgotten:
    keep = {"day": 1, "week": 7, "month": 30}.get(body.keep)
    now = _now()
    return Forgotten(
        forgotten=jobs.forget(conn, now - timedelta(days=keep) if keep is not None else None)
    )


@router.post("/jobs/swap-back")
def swap_back(conn: Database, worker: Working) -> JobSummary:
    """Undoes Run now: the job it stood in for is the job now again."""
    try:
        first = worker.swap_back(conn)
    except jobs.JobError as error:
        raise HTTPException(status.HTTP_409_CONFLICT, str(error)) from error
    return _view(conn, worker).summary(first)


@router.post("/jobs/{job_id}/pause")
def pause(job_id: int, conn: Database, worker: Working) -> JobSummary:
    _job(conn, job_id)
    worker.pause(conn, job_id)
    return _view(conn, worker).summary(job_id)


@router.post("/jobs/{job_id}/resume")
def resume(job_id: int, conn: Database, worker: Working) -> JobSummary:
    _job(conn, job_id)
    worker.resume(conn, job_id)
    return _view(conn, worker).summary(job_id)


@router.post("/jobs/{job_id}/cancel")
def cancel(job_id: int, conn: Database, worker: Working) -> JobSummary:
    _job(conn, job_id)
    worker.cancel(conn, job_id)
    return _view(conn, worker).summary(job_id)


@router.post("/jobs/{job_id}/end-after")
def end_after(job_id: int, body: EndingAfter, conn: Database, worker: Working) -> JobSummary:
    """The job ends once this video of its is done (the one it's working on), starting no
    other; at once when that video is over already."""
    _job(conn, job_id)
    try:
        worker.end_after(conn, job_id, body.file)
    except jobs.JobError as error:
        raise HTTPException(status.HTTP_409_CONFLICT, str(error)) from error
    return _view(conn, worker).summary(job_id)


@router.post("/jobs/{job_id}/keep-going")
def keep_going(job_id: int, conn: Database, worker: Working) -> JobSummary:
    """Takes back the ask to end after its video: the job carries on with the rest."""
    _job(conn, job_id)
    worker.keep_going(conn, job_id)
    return _view(conn, worker).summary(job_id)


@router.post("/jobs/{job_id}/move")
def move(job_id: int, body: Moving, conn: Database, worker: Working) -> JobSummary:
    _job(conn, job_id)
    try:
        worker.move(conn, job_id, body.to)
    except jobs.JobError as error:
        raise HTTPException(status.HTTP_409_CONFLICT, str(error)) from error
    return _view(conn, worker).summary(job_id)


@router.post("/jobs/{job_id}/run-now")
def run_now(job_id: int, conn: Database, worker: Working) -> JobSummary:
    """The job put in place of the job now, which waits next in line; or the job now itself,
    waiting for its night, started now."""
    _job(conn, job_id)
    try:
        worker.run_now(conn, job_id)
    except jobs.JobError as error:
        raise HTTPException(status.HTTP_409_CONFLICT, str(error)) from error
    return _view(conn, worker).summary(job_id)


@router.post("/jobs/{job_id}/again")
def again(job_id: int, conn: Database, worker: Working) -> JobSummary:
    _job(conn, job_id)
    new = worker.again(conn, job_id)
    if new is None:
        raise HTTPException(status.HTTP_409_CONFLICT, "Every video it took in is shrunk already.")
    return _view(conn, worker).summary(new)


@router.get("/jobs/{job_id}/files/{file_id}")
def card(job_id: int, file_id: int, conn: Database, toolbox: Toolbox) -> FileCard:
    return card_of(conn, job_id, file_id, Programs.as_chosen(toolbox, conn))


@router.get(
    "/jobs/{job_id}/files/{file_id}/frame",
    response_class=Response,
    responses={200: {"content": {"image/jpeg": {}}}},
)
def frame(
    job_id: int,
    file_id: int,
    at: Annotated[float, Query(ge=0)],
    which: Literal["before", "after"],
    conn: Database,
    paths: Paths,
    toolbox: Toolbox,
) -> Response:
    """That moment of the original (where it's kept) or the copy, at most 1280 wide."""
    programs = Programs.as_chosen(toolbox, conn)
    if programs is None:
        raise HTTPException(status.HTTP_409_CONFLICT, "ffmpeg isn't here yet.")
    made = frame_of(conn, programs, paths.cache / "frames", job_id, file_id, at, which)
    return Response(made, media_type="image/jpeg")


def frame_of(
    conn: sqlite3.Connection,
    programs: Programs,
    folder: Path,
    job_id: int,
    file_id: int,
    at: float,
    which: Literal["before", "after"],
) -> bytes:
    """A moment of a job's video as a JPEG, kept in `folder` so it's made once."""
    row = _file(conn, job_id, file_id)
    source = _where(row, _swap(conn, row), which)
    if source is None or not source.exists():
        raise HTTPException(
            status.HTTP_404_NOT_FOUND,
            "The original isn't kept any more." if which == "before" else "The copy isn't there.",
        )
    folder.mkdir(parents=True, exist_ok=True)
    stat = source.stat()
    made = folder / f"{file_id}-{which}-{round(at * 10)}-{stat.st_size}-{stat.st_mtime_ns}.jpg"
    if not made.exists():
        # Its own half-made file: the same frame asked for twice at once (a card drawn again as
        # it opens) would otherwise move one ask's file from under the other.
        part = made.with_name(f"{made.stem}.{secrets.token_hex(4)}.part.jpg")
        try:
            run_checked(
                programs,
                [
                    *programs.ffmpeg, "-nostdin", "-v", "error", "-y", "-ss", f"{at:.3f}",
                    "-i", str(source),
                    "-frames:v", "1", "-vf", "scale='min(1280,iw)':-2:flags=lanczos",
                    "-q:v", "3", str(part),
                ],
                "Taking a frame",
                timeout=60,
            )  # fmt: skip
            part.replace(made)
        except (FfmpegError, OSError) as error:
            part.unlink(missing_ok=True)
            raise HTTPException(status.HTTP_500_INTERNAL_SERVER_ERROR, str(error)) from error
    return made.read_bytes()


@router.post("/jobs/{job_id}/files/{file_id}/put-back")
def put_back(job_id: int, file_id: int, conn: Database, toolbox: Toolbox) -> FileCard:
    _file(conn, job_id, file_id)
    try:
        jobs.put_back(conn, file_id, _now())
    except SwapError as error:
        raise HTTPException(status.HTTP_409_CONFLICT, str(error)) from error
    return card_of(conn, job_id, file_id, Programs.as_chosen(toolbox, conn))


class _View:
    """Every job as the Jobs screen sees it now: the bar, the time left and the finish, laid in
    the jobs' order from now."""

    def __init__(self, conn: sqlite3.Connection, worker: jobs.Jobs) -> None:
        self.conn = conn
        self.worker = worker
        self.now_at = _now()
        self.hours = jobs.night_hours(conn)
        self.live = worker.live()
        self.jobs = conn.execute(
            "SELECT * FROM jobs ORDER BY CASE WHEN state IN ('waiting', 'running', 'paused') "
            "THEN 0 ELSE 1 END, position, id"
        ).fetchall()
        self.files: dict[int, list[sqlite3.Row]] = defaultdict(list)
        for row in conn.execute("SELECT * FROM job_files ORDER BY job_id, position, id"):
            self.files[row["job_id"]].append(row)
        unread = {
            key(row["path"])
            for row in conn.execute(
                "SELECT path FROM files WHERE facts IS NULL AND problem IS NULL"
            )
        }
        self.left: dict[int, float] = {}
        self.finish: dict[int, datetime | None] = {}
        self.reading: dict[int, int] = {}
        cursor: datetime | None = self.now_at
        for row in self.jobs:
            if row["state"] not in jobs.UNFINISHED:
                continue
            left = self._left(row["id"])
            self.left[row["id"]] = left
            reading = sum(
                1
                for each in self.files[row["id"]]
                if each["state"] == "waiting"
                and each["started_at"] is None
                and key(each["path"]) in unread
                # asked to end after a video: the others won't start, read or not
                and row["ends_after"] in (None, each["id"])
            )
            self.reading[row["id"]] = reading
            if row["state"] == "paused" or reading or cursor is None:
                cursor = None  # no finish for it, nor for the jobs behind it
                self.finish[row["id"]] = None
                continue
            cursor = timeline.lay(left, cursor, row["starts"], self.hours)
            self.finish[row["id"]] = cursor

    def row(self, job_id: int) -> sqlite3.Row:
        found = next((row for row in self.jobs if row["id"] == job_id), None)
        if found is None:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "There's no such job.")
        return found

    def works(self, job_id: int) -> list[timeline.FileWork]:
        return [jobs.file_work(row, self.live) for row in self.files[job_id]]

    def _left(self, job_id: int) -> float:
        """The work a job has left: every video's not yet over, or, asked to end after one,
        that video's alone."""
        works = self.works(job_id)
        factor = timeline.correction(works)
        only = self.row(job_id)["ends_after"]
        total = 0.0
        for work in works:
            if only is not None and work.id != only:
                continue
            if self.live is not None and self.live.file_id == work.id:
                total += self._live_left(work, factor)
            else:
                total += timeline.file_left(work, factor)
        return total

    def _live_left(self, work: timeline.FileWork, factor: float) -> float:
        live = self.live
        if live is None:
            return timeline.file_left(work, factor)
        pace = live.pace.value
        frames_left = max(live.total - live.done, 0) if live.total else None
        return timeline.file_left(work, factor, frames_left=frames_left, pace=pace)

    def guess(self, job_id: int) -> bool:
        rows = self.files[job_id]
        if any(row["state"] == "done" for row in rows):
            return False
        return any(row["guess"] for row in rows if row["state"] not in jobs.OVER)

    def summary(self, job_id: int) -> JobSummary:
        row = self.row(job_id)
        rows = self.files[job_id]
        kept = cast("dict[str, object]", json.loads(row["choices"]))
        works = self.works(job_id)
        left = self.left.get(job_id, 0.0)
        unfinished = row["state"] in jobs.UNFINISHED
        finish = self.finish.get(job_id)
        reading = self.reading.get(job_id, 0)
        folder = kept.get("folder")
        return JobSummary(
            id=row["id"],
            title=row["title"],
            to="folder" if kept.get("to") == "folder" else "replace",
            originals="delete" if kept.get("originals") == "delete" else "keep",
            folder=folder if isinstance(folder, str) else None,
            when="tonight" if row["starts"] == "tonight" else "now",
            state=row["state"],
            videos=len(rows),
            reading=reading,
            done=sum(1 for each in rows if each["state"] == "done"),
            left_alone=sum(1 for each in rows if each["state"] == "left"),
            failed=sum(1 for each in rows if each["state"] == "failed"),
            bytes_before=sum(each["bytes_before"] for each in rows),
            bytes_after=_after(rows, over=not unfinished),
            work=sum(each.work for each in works),
            work_left=left if unfinished else 0.0,
            finish=finish.isoformat() if unfinished and finish is not None else None,
            give_or_take=timeline.give_or_take(left, self.guess(job_id))
            if unfinished and not reading
            else None,
            created_at=row["created_at"],
            started_at=row["started_at"],
            ended_at=row["ended_at"],
            ended_early=row["state"] == "cancelled" and row["ends_after"] is not None,
            ends_after=self._ends_after(row),
        )

    def _ends_after(self, row: sqlite3.Row) -> str | None:
        """The name of the video a job in line is to end after, when asked to."""
        if row["ends_after"] is None or row["state"] not in ("waiting", "running", "paused"):
            return None
        return next(
            (
                PureWindowsPath(each["path"]).name
                for each in self.files[row["id"]]
                if each["id"] == row["ends_after"]
            ),
            None,
        )

    def now(self, job_id: int) -> JobNow:
        row = self.row(job_id)
        summary = self.summary(job_id)
        works = self.works(job_id)
        progress = self.worker.floor(job_id, timeline.progress(works))
        last = self._last_night(job_id, works) if row["starts"] == "tonight" else None
        return JobNow(
            **summary.model_dump(),
            progress=progress,
            guess=self.guess(job_id),
            why=self._why(job_id, works),
            last_night=Said(said=last[0], took=last[1]) if last is not None else None,
            waiting_for=row["waiting_for"],
            file=self._file_now(job_id, works),
            nights=self._nights(job_id, works) if row["starts"] == "tonight" else [],
        )

    def _why(self, job_id: int, works: list[timeline.FileWork]) -> str | None:
        """Why the job's finish moved since it began (core/moved.py), while it's going."""
        row = self.row(job_id)
        if row["state"] == "paused":
            return None
        starts: timeline.Starts = "tonight" if row["starts"] == "tonight" else "now"
        since = jobs.moment(row["now_since"])  # made for tonight, told to run now then
        rows = self.files[job_id]
        paused = float(row["paused_for"] or 0.0)
        stopped = 0.0
        began = jobs.moment(row["started_at"])
        if began is not None:
            worked = 0.0
            for each in rows:
                for start, end in cast("list[list[str]]", json.loads(each["runs"])):
                    begun, over = jobs.moment(start), jobs.moment(end)
                    if begun is not None and over is not None:
                        worked += moved.job_seconds(begun, over, starts, self.hours, since)
            live = self.live
            if live is not None and live.job_id == job_id:
                worked += moved.job_seconds(live.began, self.now_at, starts, self.hours, since)
            available = moved.job_seconds(began, self.now_at, starts, self.hours, since)
            stopped = max(available - worked - paused, 0.0)
        left = [work for work, each in zip(works, rows, strict=True) if each["state"] == "left"]
        # Videos added to its folders since it began (tatami/following.py): more to do.
        joined = [
            work
            for work, each in zip(works, rows, strict=True)
            if began is not None
            and (added := jobs.moment(each["added_at"])) is not None
            and added > began
        ]
        return moved.why(
            moved.Moved(
                paused=paused,
                stopped=stopped,
                waited_on=row["waited_on"],
                slower=moved.slower(works, timeline.correction(works)),
                skipped=moved.skipped(left),
                left_alone=len(left),
                added=sum(work.work for work in joined),
                joined=len(joined),
                work=sum(work.work for work in works),
            )
        )

    def _last_night(
        self, job_id: int, works: list[timeline.FileWork]
    ) -> tuple[float, float] | None:
        """How last night's estimate went, for a job for tonight (core/moved.py)."""
        finished = [
            (work, jobs.moment(each["ended_at"]) if each["state"] in jobs.OVER else None)
            for work, each in zip(works, self.files[job_id], strict=True)
        ]
        return moved.last_night(finished, self.now_at, self.hours)

    def _file_now(self, job_id: int, works: list[timeline.FileWork]) -> FileNow | None:
        live = self.live
        if live is None or live.job_id != job_id:
            return None
        row = next((each for each in self.files[job_id] if each["id"] == live.file_id), None)
        work = next((each for each in works if each.id == live.file_id), None)
        if row is None or work is None:
            return None
        factor = timeline.correction(works)
        current = STEPS.index(live.step)
        steps: list[StepNow] = []
        for at, each in enumerate(work.steps):
            if at < current:
                steps.append(StepNow(step=each.step, state="done", seconds=each.took))
            elif at == current:
                elapsed = max(time.monotonic() - live.step_began, 0.0)
                rest = timeline.file_left(
                    timeline.FileWork(work.id, (each,), False, each.step, work.within),
                    factor,
                    frames_left=max(live.total - live.done, 0) if live.total else None,
                    pace=live.pace.value,
                )
                steps.append(StepNow(step=each.step, state="now", seconds=elapsed + rest))
            else:
                steps.append(StepNow(step=each.step, state="next", seconds=each.estimate * factor))
        return FileNow(
            id=row["id"],
            path=row["path"],
            name=PureWindowsPath(row["path"]).name,
            bytes=row["bytes_before"],
            after=row["bytes_after"],
            step=live.step,
            steps=steps,
            progress=min(live.done / live.total, 1.0) if live.total else 0.0,
            speed=live.speed,
            piece=live.piece or 0,
            pieces=live.pieces or 0,
            left=self._live_left(work, factor),
        )

    def _nights(self, job_id: int, works: list[timeline.FileWork]) -> list[Night]:
        rows = self.files[job_id]
        factor = timeline.correction(works)
        runs: list[timeline.Run] = []
        ended: list[datetime] = []
        for row in rows:
            for start, end in cast("list[list[str]]", json.loads(row["runs"])):
                begun, over = jobs.moment(start), jobs.moment(end)
                if begun is not None and over is not None:
                    runs.append(timeline.Run(row["id"], begun, over))
            stamp = jobs.moment(row["ended_at"])
            if row["state"] in jobs.OVER and stamp is not None:
                ended.append(stamp)
        running = None
        live = self.live
        if live is not None and live.job_id == job_id:
            work = next((each for each in works if each.id == live.file_id), None)
            if work is not None:
                left = self._live_left(work, factor)
                running = timeline.Running(live.file_id, live.began, left)
        only = self.row(job_id)["ends_after"]  # asked to end after it: no other is planned
        planned = [
            (work.id, timeline.file_left(work, factor))
            for work, row in zip(works, rows, strict=True)
            if row["state"] == "waiting"
            and (live is None or live.file_id != work.id)
            and (only is None or work.id == only)
        ]
        found = timeline.nights(
            runs=runs,
            running=running,
            planned=planned,
            ended=ended,
            moment=self.now_at,
            hours=self.hours,
            finish=self.finish.get(job_id),
        )
        return [
            Night(
                date=night.date.isoformat(),
                label=night.label,
                note=night.note,
                now=night.now,
                blocks=[
                    Block(
                        start=block.start,
                        length=block.length,
                        kind=block.kind,
                        done=block.done,
                        file_id=block.file_id,
                    )
                    for block in night.blocks
                ],
            )
            for night in found
        ]


def _view(conn: sqlite3.Connection, worker: jobs.Jobs) -> _View:
    return _View(conn, worker)


def line_ends(conn: sqlite3.Connection, worker: jobs.Jobs) -> tuple[bool, datetime | None]:
    """Whether jobs are in line, and when the last of them will be done: where a job started
    behind them begins. None when that can't be said (one is paused, or still being read)."""
    view = _view(conn, worker)
    line = [row["id"] for row in view.jobs if row["state"] in jobs.UNFINISHED]
    return bool(line), view.finish.get(line[-1]) if line else None


def _after(rows: list[sqlite3.Row], *, over: bool = False) -> int | None:
    """The size after: what the done ones came to, the rest as predicted (by how those known
    shrank when a video has no prediction of its own); None while nothing is known. Once the
    job is over (a cancelled one too), what wasn't shrunk is as it was."""
    if over:
        return sum(
            row["bytes_after"]
            if row["state"] == "done" and row["bytes_after"] is not None
            else row["bytes_before"]
            for row in rows
        )
    known_after = known_before = 0
    for row in rows:
        if row["bytes_after"] is not None and row["state"] not in ("left", "failed", "put_back"):
            known_after += row["bytes_after"]
            known_before += row["bytes_before"]
    total = 0
    for row in rows:
        if row["state"] in ("left", "failed", "put_back"):
            total += row["bytes_before"]
        elif row["bytes_after"] is not None:
            total += row["bytes_after"]
        elif known_before > 0:
            total += round(row["bytes_before"] * known_after / known_before)
        else:
            return None
    return total


def _job(conn: sqlite3.Connection, job_id: int) -> sqlite3.Row:
    row: sqlite3.Row | None = conn.execute("SELECT * FROM jobs WHERE id = ?", (job_id,)).fetchone()
    if row is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "There's no such job.")
    return row


def _file(conn: sqlite3.Connection, job_id: int, file_id: int) -> sqlite3.Row:
    row: sqlite3.Row | None = conn.execute(
        "SELECT * FROM job_files WHERE id = ? AND job_id = ?", (file_id, job_id)
    ).fetchone()
    if row is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "There's no such video in that job.")
    return row


def _swap(conn: sqlite3.Connection, row: sqlite3.Row) -> sqlite3.Row | None:
    if row["swap_id"] is None:
        return None
    found: sqlite3.Row | None = conn.execute(
        "SELECT * FROM swaps WHERE id = ?", (row["swap_id"],)
    ).fetchone()
    return found


def _where(row: sqlite3.Row, kept: sqlite3.Row | None, which: str) -> Path | None:
    """Where the original (kept, or where it was) or the copy is now."""
    if kept is None:
        return Path(row["path"]) if which == "before" else None
    if which == "after":
        return None if row["state"] == "put_back" else Path(kept["target"])
    if kept["kind"] == "replace":
        if row["state"] == "put_back":
            return Path(kept["original"])
        return Path(kept["quarantine"]) if kept["quarantine"] else None
    return Path(kept["original"])


def card_of(
    conn: sqlite3.Connection, job_id: int, file_id: int, programs: Programs | None
) -> FileCard:
    row = _file(conn, job_id, file_id)
    job = _job(conn, job_id)
    kept = _swap(conn, row)
    if row["state"] not in ("done", "put_back") or kept is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "That video isn't shrunk.")
    choices = cast("dict[str, object]", json.loads(job["choices"]))
    target = Path(kept["target"])
    before, after = int(row["bytes_before"]), int(row["bytes_after"] or kept["copy_size"])
    original = _where(row, kept, "before")
    still_kept = (
        kept["kind"] == "replace"
        and kept["state"] == "done"
        and row["state"] == "done"
        and kept["quarantine"] is not None
    )
    put_back_ok = still_kept and Path(kept["quarantine"]).exists()
    # Kept its days, on a drive that isn't there now: it waits for the drive, not deleted.
    away = (
        still_kept
        and not put_back_ok
        and kept["keep"] == "week"
        and not (
            library.connected(kept["quarantine"])
            and system.same_drive(kept["quarantine"], kept["volume"], system.volumes())
        )
    )
    quality = choices.get("quality")
    tracks = _tracks(conn, programs, target)
    return FileCard(
        id=row["id"],
        job_id=job_id,
        path=str(target),
        name=target.name,
        folder=str(target.parent),
        shrunk_at=row["ended_at"] or job["created_at"],
        before=Sized(codec=_codec(row["codec"]), bytes=before),
        after=Sized(codec=_FORMATS.get(row["made"] or "", row["made"] or "HEVC"), bytes=after),
        quality=float(row["quality"] or 0.0),
        worst=float(row["worst"] or 0.0),
        target=quality if quality in ("same", "closer", "smaller") else "same",
        saved=before - after,
        saved_percent=round((before - after) * 100 / before) if before else 0,
        duration=float(row["duration"] or 0.0),
        tracks=tracks,
        left_out=_left_out(row["left_out"]),
        checks=Checks(length=True, tracks=True, plays_to_end=True, name_and_dates=True),
        layers=_layers(conn, programs, target),
        moment=_opens_at(row),
        can_compare=original is not None and original.exists() and target.exists(),
        kept_until=jobs.kept_until(kept["done_at"]) if put_back_ok else None,
        can_put_back=put_back_ok,
        kept_away=away,
    )


def _opens_at(row: sqlite3.Row) -> float:
    """Where a finished video's before and after open: its check's worst second, else (a video
    shrunk before Tatami kept that) its middle."""
    duration = float(row["duration"] or 0.0)
    worst_at = row["worst_at"]
    if not isinstance(worst_at, float | int) or worst_at < 0:
        return duration / 2
    return min(float(worst_at), duration) if duration > 0 else float(worst_at)


def _tracks(conn: sqlite3.Connection, programs: Programs | None, path: Path) -> Tracks:
    """The copy's tracks, as ffprobe reads them (kept, so read once)."""
    if programs is None or not path.exists():
        return Tracks(sound=0, subtitles=0, chapters=False, attachments=0)
    try:
        _video_id, media = probe.remembered(conn, programs, path, _now())
    except FfmpegError, OSError:
        return Tracks(sound=0, subtitles=0, chapters=False, attachments=0)
    return Tracks(
        sound=len(media.audio),
        subtitles=len(media.subtitles),
        chapters=bool(media.chapters),
        attachments=len(media.of("attachment")),
    )


def _left_out(kept: str | None) -> LeftOut | None:
    """What a finished video's copy left out, as its job kept it."""
    if not kept:
        return None
    try:
        found = left_out_from_json(json.loads(kept))
    except ValueError:
        return None
    if found is None:
        return None
    return LeftOut(
        sound=found.sound,
        subtitles=found.subtitles,
        languages=[name_of(code) for code in found.languages],
        every_sound=found.every_sound,
    )


def _layers(conn: sqlite3.Connection, programs: Programs | None, path: Path) -> str | None:
    """The Dolby Vision or HDR10+ the copy carries, which its checks proved on every frame."""
    if programs is None or not path.exists():
        return None
    try:
        _video_id, media = probe.remembered(conn, programs, path, _now())
    except FfmpegError, OSError:
        return None
    found = layers_of(media)
    return found.words if found is not None else None


def _codec(codec: str | None) -> str:
    return label(codec, 0, 0).split(" · ")[0] if codec else "Unknown"


def _now() -> datetime:
    return datetime.now().astimezone()
