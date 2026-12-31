"""The jobs worker with a stand-in shrink: the order, pausing and resuming, cancelling, a crash
cut short, the night's hours, a drive not connected, a video open elsewhere and a drive without
room. tests/media/test_jobs_e2e.py shrinks for real."""

import json
import sqlite3
import threading
import time
from contextlib import closing
from datetime import timedelta
from pathlib import Path

import pytest

from tatami import db, jobs, library, speeds
from tatami.config import DataPaths
from tatami.core import moved, timeline
from tatami.core.progress import Step
from tatami.core.speeds import kind_of
from tatami.ffmpeg import Programs
from tatami.places import Places
from tests.working import (
    DAY,
    MB,
    Clock,
    Stand,
    a_job_of,
    found_again,
    job_state,
    line,
    states,
)


def video_now(worker: jobs.Jobs) -> int:
    """The video being worked on, as Jobs shows it."""
    live = worker.live()
    assert live is not None
    return live.file_id


def test_a_job_shrinks_every_ticked_video_and_says_so(
    conn: sqlite3.Connection, videos: Path, worker: tuple[jobs.Jobs, Clock, list[str]]
):
    del videos
    found, _clock, told = worker
    job_id = found.add(conn, "now")
    found.start()

    assert found.wait(10)
    assert states(conn) == {"Concert 2018.mkv": "done", "Garden.mp4": "done", "Beach.mkv": "done"}
    assert job_state(conn, job_id) == "done"
    assert told == ["Shrinking is done: 3 videos shrunk · 10 MB back"]
    row = conn.execute("SELECT steps, quality, worst, worst_at FROM job_files LIMIT 1").fetchone()
    assert json.loads(row["steps"])["shrinking"]["took"] == 4.0  # keeping score
    assert (row["quality"], row["worst"], row["worst_at"]) == (96.0, 93.0, 12.5)


def test_a_video_left_alone_after_its_check_keeps_what_its_steps_took(
    conn: sqlite3.Connection,
    videos: Path,
    worker: tuple[jobs.Jobs, Clock, list[str]],
    stand: Stand,
):
    del videos
    found, _clock, _told = worker
    stand.plan["Garden.mp4"] = ["lost"]
    found.add(conn, "now")
    found.start()
    assert found.wait(10)

    row = conn.execute(
        "SELECT state, steps FROM job_files WHERE path LIKE '%Garden.mp4'"
    ).fetchone()
    steps = json.loads(row["steps"])
    assert row["state"] == "left"
    took = {step: steps[step].get("took") for step in ("measuring", "shrinking", "checking")}
    assert took == {"measuring": 1.0, "shrinking": 8.0, "checking": 2.0}  # the time counts


def test_a_video_that_failed_keeps_what_its_finished_steps_took(
    conn: sqlite3.Connection,
    videos: Path,
    worker: tuple[jobs.Jobs, Clock, list[str]],
    stand: Stand,
):
    """The step it failed in wasn't done: its few seconds aren't set against the step's whole
    estimate, or the job would seem to go faster than measured and its time left fall short."""
    del videos
    found, _clock, _told = worker
    stand.plan["Garden.mp4"] = ["fail"]
    found.add(conn, "now")
    found.start()
    assert found.wait(10)

    row = conn.execute("SELECT * FROM job_files WHERE path LIKE '%Garden.mp4'").fetchone()
    steps = json.loads(row["steps"])
    assert row["state"] == "failed"
    assert steps["measuring"]["took"] is not None
    assert steps["shrinking"].get("took") is None  # the step it failed in
    work = jobs.file_work(row, None)
    assert moved.skipped([work]) == steps["shrinking"]["estimate"] + steps["checking"]["estimate"]
    assert steps["checking"].get("took") is None


def test_a_video_made_again_after_its_check_has_those_steps_to_do_again(
    conn: sqlite3.Connection,
    videos: Path,
    worker: tuple[jobs.Jobs, Clock, list[str]],
    stand: Stand,
):
    del videos
    found, _clock, _told = worker
    stand.plan["Concert 2018.mkv"] = ["retry", "done"]
    job_id = found.add(conn, "now")
    found.start()
    assert stand.started.wait(10)

    row = conn.execute("SELECT * FROM job_files WHERE position = 0").fetchone()
    work = jobs.file_work(row, found.live())
    took = {each.step: each.took for each in work.steps}
    assert work.step == "shrinking"
    assert took["measuring"] is not None
    assert (took["shrinking"], took["checking"]) == (None, None)  # its time left isn't nought
    assert timeline.file_left(work, 1.0) > 0

    found.pause(conn, job_id)
    assert found.wait(10)


def test_a_pause_counts_how_long_it_lasted(
    conn: sqlite3.Connection, videos: Path, worker: tuple[jobs.Jobs, Clock, list[str]]
):
    del videos
    found, clock, _told = worker
    job_id = found.add(conn, "now")
    found.pause(conn, job_id)
    clock.moment = DAY + timedelta(minutes=20)
    found.resume(conn, job_id)

    row = conn.execute("SELECT paused_at, paused_for FROM jobs WHERE id = ?", (job_id,)).fetchone()
    assert (row["paused_at"], row["paused_for"]) == (None, 1200.0)


def test_a_pause_of_a_job_for_tonight_counts_only_its_night_hours(
    conn: sqlite3.Connection, videos: Path, worker: tuple[jobs.Jobs, Clock, list[str]]
):
    del videos
    found, clock, _told = worker
    job_id = found.add(conn, "tonight")
    found.pause(conn, job_id)  # at 14:00
    clock.moment = DAY.replace(hour=16)
    found.resume(conn, job_id)
    found.pause(conn, job_id)
    clock.moment = DAY.replace(hour=23, minute=30)
    found.resume(conn, job_id)

    row = conn.execute("SELECT paused_for FROM jobs WHERE id = ?", (job_id,)).fetchone()
    assert row["paused_for"] == 1800.0  # 23:00 to 23:30, not the afternoon


def test_what_a_job_last_waited_for_is_kept_but_not_the_night(
    conn: sqlite3.Connection, videos: Path, worker: tuple[jobs.Jobs, Clock, list[str]]
):
    del videos
    found, _clock, _told = worker
    job_id = found.add(conn, "tonight")
    jobs.wait_for(conn, job_id, "room on D:")
    jobs.wait_for(conn, job_id, "the night (23:00)")

    row = conn.execute("SELECT waiting_for, waited_on FROM jobs WHERE id = ?", (job_id,)).fetchone()
    assert (row["waiting_for"], row["waited_on"]) == ("the night (23:00)", "room on D:")


def test_forgetting_finished_jobs_keeps_what_they_saved(
    conn: sqlite3.Connection, videos: Path, worker: tuple[jobs.Jobs, Clock, list[str]]
):
    del videos
    found, _clock, _told = worker
    found.add(conn, "now")
    found.start()
    assert found.wait(10)
    saved = jobs.saved_so_far(conn)
    assert saved == 14 * MB - (8 * MB // 4 + 4 * MB // 4 + 2 * MB // 4)

    assert jobs.forget(conn, None) == 1
    assert conn.execute("SELECT COUNT(*) FROM jobs").fetchone()[0] == 0
    assert jobs.saved_so_far(conn) == saved  # the records go, what was saved stays counted


def test_pausing_stops_at_once_and_resuming_carries_on(
    conn: sqlite3.Connection,
    videos: Path,
    worker: tuple[jobs.Jobs, Clock, list[str]],
    stand: Stand,
):
    del videos
    found, _clock, _told = worker
    stand.plan["Concert 2018.mkv"] = ["wait", "done"]
    job_id = found.add(conn, "now")
    found.start()
    assert stand.started.wait(10)

    found.pause(conn, job_id)
    assert found.wait(10)
    assert job_state(conn, job_id) == "paused"
    row = conn.execute("SELECT state, attempts FROM job_files WHERE position = 0").fetchone()
    assert (row["state"], row["attempts"]) == ("waiting", 0)  # back in line, not a try

    found.resume(conn, job_id)
    assert found.wait(10)
    assert job_state(conn, job_id) == "done"


def test_a_video_paused_part_way_counts_the_time_of_both_its_runs(
    conn: sqlite3.Connection,
    videos: Path,
    worker: tuple[jobs.Jobs, Clock, list[str]],
    stand: Stand,
):
    """A video stopped part way (paused, or the night over) and carried on later took the time
    of every stretch of work on it, not just its last: else the job's correction takes it for
    quicker than it was, and the time left comes out short."""
    del videos
    found, _clock, _told = worker
    stand.plan["Concert 2018.mkv"] = ["wait", "done"]
    job_id = found.add(conn, "now")
    found.start()
    assert stand.started.wait(10)
    threading.Event().wait(0.3)  # measuring, for a while

    found.pause(conn, job_id)
    assert found.wait(10)
    found.resume(conn, job_id)
    assert found.wait(10)

    row = conn.execute("SELECT state, steps FROM job_files WHERE position = 0").fetchone()
    steps = json.loads(row["steps"])
    assert row["state"] == "done"
    assert steps["measuring"]["took"] >= 1.0 + 0.3  # the stand's second, and the first run's
    assert steps["shrinking"]["took"] == pytest.approx(4.0)
    assert "spent" not in steps["measuring"]


def test_cancelling_ends_the_job_and_keeps_what_is_done(
    conn: sqlite3.Connection,
    videos: Path,
    worker: tuple[jobs.Jobs, Clock, list[str]],
    stand: Stand,
):
    del videos
    found, _clock, _told = worker
    stand.plan["Garden.mp4"] = ["wait"]
    job_id = found.add(conn, "now")
    found.start()
    assert stand.started.wait(10)

    found.cancel(conn, job_id)
    assert found.wait(10)

    assert job_state(conn, job_id) == "cancelled"
    assert states(conn) == {
        "Concert 2018.mkv": "done",
        "Garden.mp4": "waiting",
        "Beach.mkv": "waiting",
    }


def test_a_cancelled_jobs_video_put_down_for_the_job_behind_has_its_pieces_cleared(
    conn: sqlite3.Connection,
    videos: Path,
    worker: tuple[jobs.Jobs, Clock, list[str]],
    stand: Stand,
    tmp_path: Path,
):
    """A cancel is written to the records before the worker is told to stop: in between, the
    worker may put the video down for the job now at the head of the line, and must still
    clear the pieces as for any cancelled job."""
    found, _clock, _told = worker
    cancelled = a_job_of(found, conn, videos, "now", "Concert 2018.mkv")
    behind = a_job_of(found, conn, videos, "tonight", "Garden.mp4")
    video = videos / "Concert 2018.mkv"
    pieces = Places(root_of=lambda _: tmp_path).work_folder(video, video)
    pieces.mkdir(parents=True)
    (pieces / "piece 0001.mkv").write_bytes(b"\0")
    stand.plan["Concert 2018.mkv"] = ["wait"]
    found.start()
    assert stand.started.wait(10)

    with conn:  # what `cancel` writes first
        conn.execute(
            "UPDATE jobs SET state = 'cancelled', ended_at = ? WHERE id = ?",
            (DAY.isoformat(), cancelled),
        )
    assert found.wait(10)

    assert not pieces.exists()
    assert (job_state(conn, cancelled), job_state(conn, behind)) == ("cancelled", "waiting")


def test_a_job_asked_to_end_after_its_video_finishes_it_and_starts_no_other(
    conn: sqlite3.Connection,
    videos: Path,
    worker: tuple[jobs.Jobs, Clock, list[str]],
    stand: Stand,
):
    del videos
    found, _clock, told = worker
    stand.plan["Concert 2018.mkv"] = ["gate"]
    job_id = found.add(conn, "now")
    found.start()
    assert stand.started.wait(10)

    found.end_after(conn, job_id, video_now(found))
    stand.release.set()
    assert found.wait(10)

    assert job_state(conn, job_id) == "cancelled"
    assert states(conn) == {
        "Concert 2018.mkv": "done",
        "Garden.mp4": "waiting",
        "Beach.mkv": "waiting",
    }
    assert stand.order == ["Concert 2018.mkv"]
    assert told == ["Shrinking ended early: 1 of 3 videos shrunk · 6 MB back"]
    assert not conn.execute("SELECT ended_at IS NULL FROM jobs").fetchone()[0]


def test_a_job_asked_to_end_after_its_last_video_is_simply_done(
    conn: sqlite3.Connection,
    videos: Path,
    worker: tuple[jobs.Jobs, Clock, list[str]],
    stand: Stand,
):
    found, _clock, told = worker
    stand.plan["Garden.mp4"] = ["gate"]
    job_id = a_job_of(found, conn, videos, "now", "Garden.mp4")
    found.start()
    assert stand.started.wait(10)

    found.end_after(conn, job_id, video_now(found))
    stand.release.set()
    assert found.wait(10)

    assert job_state(conn, job_id) == "done"
    assert told == ["Shrinking is done: 1 video shrunk · 2 MB back"]


def test_a_job_asked_to_end_carries_on_when_the_ask_is_taken_back(
    conn: sqlite3.Connection,
    videos: Path,
    worker: tuple[jobs.Jobs, Clock, list[str]],
    stand: Stand,
):
    del videos
    found, _clock, _told = worker
    stand.plan["Concert 2018.mkv"] = ["gate"]
    job_id = found.add(conn, "now")
    found.start()
    assert stand.started.wait(10)

    found.end_after(conn, job_id, video_now(found))
    found.keep_going(conn, job_id)
    stand.release.set()
    assert found.wait(10)

    assert job_state(conn, job_id) == "done"
    assert set(states(conn).values()) == {"done"}


def test_a_job_asked_to_end_still_finishes_its_video_after_a_pause(
    conn: sqlite3.Connection,
    videos: Path,
    worker: tuple[jobs.Jobs, Clock, list[str]],
    stand: Stand,
):
    """The video it was on goes back in line with a pause; resumed, the job finishes that one,
    and only that one."""
    del videos
    found, _clock, _told = worker
    stand.plan["Concert 2018.mkv"] = ["gate", "done"]
    job_id = found.add(conn, "now")
    found.start()
    assert stand.started.wait(10)

    found.end_after(conn, job_id, video_now(found))
    found.pause(conn, job_id)
    assert found.wait(10)
    assert job_state(conn, job_id) == "paused"
    found.resume(conn, job_id)
    assert found.wait(10)

    assert job_state(conn, job_id) == "cancelled"
    assert stand.order == ["Concert 2018.mkv", "Concert 2018.mkv"]
    assert list(states(conn).values()) == ["done", "waiting", "waiting"]


def test_a_job_asked_to_end_after_a_video_thats_over_ends_there_and_then(
    conn: sqlite3.Connection,
    videos: Path,
    worker: tuple[jobs.Jobs, Clock, list[str]],
    stand: Stand,
):
    """The owner asked as the video they saw was finishing, and the worker had gone on to the
    next by then: that one goes back in line, as none was to start."""
    del videos
    found, _clock, told = worker
    stand.plan["Garden.mp4"] = ["gate"]
    job_id = found.add(conn, "now")
    found.start()
    assert stand.started.wait(10)  # Concert 2018.mkv is done, and Garden.mp4 being worked on
    seen = conn.execute("SELECT id FROM job_files WHERE state = 'done'").fetchone()["id"]

    found.end_after(conn, job_id, seen)
    assert found.wait(10)

    assert job_state(conn, job_id) == "cancelled"
    assert list(states(conn).values()) == ["done", "waiting", "waiting"]
    assert stand.order == ["Concert 2018.mkv", "Garden.mp4"]
    assert told == ["Shrinking ended early: 1 of 3 videos shrunk · 6 MB back"]
    tried = conn.execute("SELECT attempts FROM job_files WHERE position = 1").fetchone()[0]
    assert tried == 0  # stopping it wasn't a try


def test_a_job_can_only_end_after_a_video_of_its_own(
    conn: sqlite3.Connection, videos: Path, worker: tuple[jobs.Jobs, Clock, list[str]]
):
    found, _clock, _told = worker
    first = a_job_of(found, conn, videos, "now", "Concert 2018.mkv")
    second = a_job_of(found, conn, videos, "tonight", "Garden.mp4")
    other = conn.execute("SELECT id FROM job_files WHERE job_id = ?", (second,)).fetchone()["id"]

    with pytest.raises(jobs.JobError):
        found.end_after(conn, first, other)

    assert conn.execute("SELECT ends_after FROM jobs WHERE id = ?", (first,)).fetchone()[0] is None


def test_a_job_asked_to_end_ends_when_its_video_fails_instead(
    conn: sqlite3.Connection,
    videos: Path,
    worker: tuple[jobs.Jobs, Clock, list[str]],
    stand: Stand,
):
    del videos
    found, _clock, told = worker
    stand.plan["Concert 2018.mkv"] = ["gate", "fail"]
    job_id = found.add(conn, "now")
    found.start()
    assert stand.started.wait(10)
    found.end_after(conn, job_id, video_now(found))
    found.pause(conn, job_id)
    assert found.wait(10)

    found.resume(conn, job_id)
    assert found.wait(10)

    assert job_state(conn, job_id) == "cancelled"
    assert list(states(conn).values()) == ["failed", "waiting", "waiting"]
    assert told == ["Shrinking ended early: 0 of 3 videos shrunk · 0 MB back"]


@pytest.mark.parametrize(("ask", "state"), [("cancel", "cancelled"), ("pause", "paused")])
def test_a_job_stopped_as_the_worker_looks_for_its_next_video_starts_none(
    conn: sqlite3.Connection, videos: Path, paths: DataPaths, stand: Stand, ask: str, state: str
):
    """The owner's ask lands after the worker has seen the job at the head of the line, and
    before it takes a video of it: the job stays as asked, with no video started."""
    del videos
    asked: list[str] = []

    def programs() -> Programs:  # the worker asks for these once it has the job in hand
        if not asked:
            asked.append(ask)
            with closing(db.connect(paths.database)) as other:
                getattr(found, ask)(other, job_id)
        return Programs(("ffmpeg",), ("ffprobe",))

    found = jobs.Jobs(
        paths, programs, now=Clock(DAY), shrinker=stand, places=Places(root_of=lambda _: paths.root)
    )
    job_id = found.add(conn, "now")
    found.start()
    try:
        assert found.wait(10)
    finally:
        found.stop()

    assert asked == [ask]
    assert job_state(conn, job_id) == state
    assert stand.order == []
    assert set(states(conn).values()) == {"waiting"}


def test_a_video_a_crash_cut_short_twice_stops_being_tried(
    conn: sqlite3.Connection, videos: Path, worker: tuple[jobs.Jobs, Clock, list[str]]
):
    del videos
    found, _clock, _told = worker
    found.add(conn, "now")
    with conn:
        conn.execute("UPDATE job_files SET state = 'shrinking', attempts = 2 WHERE position = 0")
        conn.execute("UPDATE job_files SET state = 'checking', attempts = 1 WHERE position = 1")

    jobs.recover(conn, DAY)

    assert list(states(conn).values()) == ["failed", "waiting", "waiting"]


def test_a_job_for_tonight_waits_for_the_night(
    conn: sqlite3.Connection,
    videos: Path,
    worker: tuple[jobs.Jobs, Clock, list[str]],
    stand: Stand,
):
    del videos
    found, clock, _told = worker
    job_id = found.add(conn, "tonight")
    found.start()
    assert found.wait(10)

    row = conn.execute("SELECT state, waiting_for FROM jobs WHERE id = ?", (job_id,)).fetchone()
    assert (row["state"], row["waiting_for"]) == ("waiting", "the night (23:00)")
    assert stand.order == []

    clock.moment = DAY.replace(hour=23, minute=5)
    found.wake()
    assert found.wait(10)
    assert job_state(conn, job_id) == "done"


def test_a_job_for_tonight_keeps_to_the_nights_hours_as_they_are_now(
    conn: sqlite3.Connection,
    videos: Path,
    worker: tuple[jobs.Jobs, Clock, list[str]],
    stand: Stand,
):
    """The night made shorter in Settings while a film is being worked on: it's put down at the
    new end, as Jobs says it will be."""
    found, clock, _told = worker
    job_id = a_job_of(found, conn, videos, "tonight", "Concert 2018.mkv")
    stand.plan["Concert 2018.mkv"] = ["wait"]
    clock.moment = DAY.replace(hour=23, minute=5)
    found.start()
    assert stand.started.wait(10)

    with conn:
        conn.execute("INSERT INTO settings (key, value) VALUES ('night_end', '\"23:30\"')")
    clock.moment = DAY.replace(hour=23, minute=45)
    assert found.wait(10)

    row = conn.execute("SELECT waiting_for FROM jobs WHERE id = ?", (job_id,)).fetchone()
    assert row["waiting_for"] == "the night (23:00)"
    assert stand.order == ["Concert 2018.mkv"]


def test_a_job_put_ahead_goes_first(
    conn: sqlite3.Connection,
    videos: Path,
    worker: tuple[jobs.Jobs, Clock, list[str]],
    stand: Stand,
):
    found, _clock, _told = worker
    later = a_job_of(found, conn, videos, "tonight", "Concert 2018.mkv")
    first = a_job_of(found, conn, videos, "now", "Garden.mp4", "Holidays/Beach.mkv")
    found.start()
    assert found.wait(10)

    assert job_state(conn, first) == "done"
    assert job_state(conn, later) == "waiting"  # its night hasn't come
    assert stand.order == ["Garden.mp4", "Beach.mkv"]


def test_a_waiting_job_moves_to_another_place_in_line(
    conn: sqlite3.Connection, videos: Path, worker: tuple[jobs.Jobs, Clock, list[str]]
):
    found, _clock, _told = worker
    (videos / "Hike.mkv").write_bytes(b"\0" * MB)
    found_again(conn, videos)
    first = a_job_of(found, conn, videos, "now", "Concert 2018.mkv")
    second, third, fourth = (
        a_job_of(found, conn, videos, "tonight", name)
        for name in ("Garden.mp4", "Holidays/Beach.mkv", "Hike.mkv")
    )

    found.move(conn, fourth, 0)  # next after the job now
    assert line(conn) == [first, fourth, second, third]
    found.move(conn, fourth, 9)  # past the end: last
    assert line(conn) == [first, second, third, fourth]
    found.move(conn, second, 1)
    assert line(conn) == [first, third, second, fourth]
    with pytest.raises(jobs.JobError):
        found.move(conn, first, 1)  # the job now isn't in line behind itself


def test_run_now_puts_a_waiting_job_in_place_of_the_one_running(
    conn: sqlite3.Connection,
    videos: Path,
    worker: tuple[jobs.Jobs, Clock, list[str]],
    stand: Stand,
):
    found, _clock, _told = worker
    stand.plan["Concert 2018.mkv"] = ["wait", "done"]
    running = a_job_of(found, conn, videos, "now", "Concert 2018.mkv", "Garden.mp4")
    waiting = a_job_of(found, conn, videos, "tonight", "Holidays/Beach.mkv")
    found.start()
    assert stand.started.wait(10)

    found.run_now(conn, waiting)
    assert found.wait(10)

    assert job_state(conn, waiting) == "done"  # a job for tonight runs now when asked to
    assert job_state(conn, running) == "done"  # then the one it stood in for carried on
    starts = conn.execute("SELECT starts FROM jobs WHERE id = ?", (waiting,)).fetchone()[0]
    assert starts == "now"
    # stopped at once, then the other job's video, then its own again
    assert stand.order == ["Concert 2018.mkv", "Beach.mkv", "Concert 2018.mkv", "Garden.mp4"]
    tried = conn.execute(
        "SELECT attempts FROM job_files WHERE job_id = ? AND path LIKE '%Concert 2018.mkv'",
        (running,),
    ).fetchone()[0]
    assert tried == 1  # stopping for another job didn't count as a try


def test_run_now_resumes_a_paused_job_and_the_job_now_waits_next(
    conn: sqlite3.Connection, videos: Path, worker: tuple[jobs.Jobs, Clock, list[str]]
):
    found, _clock, _told = worker
    now = a_job_of(found, conn, videos, "now", "Concert 2018.mkv")
    later = a_job_of(found, conn, videos, "tonight", "Garden.mp4")
    found.pause(conn, later)

    found.run_now(conn, later)

    assert line(conn) == [later, now]
    assert job_state(conn, later) == "waiting"
    found.run_now(conn, later)  # it's the job now already: nothing changes
    assert line(conn) == [later, now]
    with pytest.raises(jobs.JobError):
        found.run_now(conn, 999)


def test_run_now_starts_the_job_now_that_waits_for_its_night(
    conn: sqlite3.Connection,
    videos: Path,
    worker: tuple[jobs.Jobs, Clock, list[str]],
    stand: Stand,
):
    del videos
    found, clock, _told = worker
    job_id = found.add(conn, "tonight")
    found.start()
    assert found.wait(10)
    assert stand.order == []  # it's 14:00, and it waits for 23:00

    clock.moment = DAY + timedelta(hours=1)
    found.run_now(conn, job_id)
    row = conn.execute(
        "SELECT starts, now_since, waiting_for FROM jobs WHERE id = ?", (job_id,)
    ).fetchone()
    assert (row["starts"], row["now_since"]) == ("now", clock.moment.isoformat())
    assert row["waiting_for"] is None  # not for the night any more
    assert found.wait(10)

    assert job_state(conn, job_id) == "done"
    assert found.swapped_from(conn) is None  # no job was put aside for it


def test_a_job_told_to_run_now_mid_video_works_on_past_the_nights_end(
    conn: sqlite3.Connection,
    videos: Path,
    worker: tuple[jobs.Jobs, Clock, list[str]],
    stand: Stand,
):
    """Asked as its night began, a video already taken up: that video isn't put down at the
    night's end as a night job's would be."""
    found, clock, _told = worker
    job_id = a_job_of(found, conn, videos, "tonight", "Concert 2018.mkv")
    stand.plan["Concert 2018.mkv"] = ["gate"]
    clock.moment = DAY.replace(hour=23, minute=5)
    found.start()
    assert stand.started.wait(10)

    found.run_now(conn, job_id)
    clock.moment = DAY.replace(hour=7, minute=30) + timedelta(days=1)  # the night's over
    threading.Event().wait(0.2)  # long enough for the worker to have asked whether to rest
    stand.release.set()
    assert found.wait(10)

    assert job_state(conn, job_id) == "done"
    assert stand.order == ["Concert 2018.mkv"]  # worked on once, never put down


def test_run_now_resumes_the_job_now_when_it_was_paused_for_tonight(
    conn: sqlite3.Connection, videos: Path, worker: tuple[jobs.Jobs, Clock, list[str]]
):
    del videos
    found, _clock, _told = worker
    job_id = found.add(conn, "tonight")
    found.pause(conn, job_id)

    found.run_now(conn, job_id)

    row = conn.execute("SELECT state, starts FROM jobs WHERE id = ?", (job_id,)).fetchone()
    assert (row["state"], row["starts"]) == ("waiting", "now")


def test_a_job_for_tonight_run_now_keeps_when_and_swapping_back_forgets_it(
    conn: sqlite3.Connection, videos: Path, worker: tuple[jobs.Jobs, Clock, list[str]]
):
    found, _clock, _told = worker
    first = a_job_of(found, conn, videos, "now", "Concert 2018.mkv")
    second = a_job_of(found, conn, videos, "tonight", "Garden.mp4")

    def since(job_id: int) -> str | None:
        return conn.execute("SELECT now_since FROM jobs WHERE id = ?", (job_id,)).fetchone()[0]

    found.run_now(conn, second)
    assert (since(first), since(second)) == (None, DAY.isoformat())

    found.swap_back(conn)
    assert since(second) is None  # for tonight again, as it was


def test_swapping_back_puts_the_line_and_each_jobs_hours_as_they_were(
    conn: sqlite3.Connection, videos: Path, worker: tuple[jobs.Jobs, Clock, list[str]]
):
    found, _clock, _told = worker
    first, second, third = (  # the first waiting for its night
        a_job_of(found, conn, videos, "tonight", name)
        for name in ("Concert 2018.mkv", "Garden.mp4", "Holidays/Beach.mkv")
    )

    found.run_now(conn, third)
    assert line(conn) == [third, first, second]
    assert found.swapped_from(conn) == first

    found.swap_back(conn)
    assert line(conn) == [first, third, second]
    starts = dict(conn.execute("SELECT id, starts FROM jobs").fetchall())
    assert starts == {first: "tonight", second: "tonight", third: "tonight"}
    assert found.swapped_from(conn) is None
    with pytest.raises(jobs.JobError):
        found.swap_back(conn)  # nothing to swap back now


def test_a_swap_is_forgotten_once_the_line_changes_otherwise(
    conn: sqlite3.Connection, videos: Path, worker: tuple[jobs.Jobs, Clock, list[str]]
):
    found, _clock, _told = worker
    first, second, third = (
        a_job_of(found, conn, videos, "tonight", name)
        for name in ("Concert 2018.mkv", "Garden.mp4", "Holidays/Beach.mkv")
    )
    found.run_now(conn, third)

    found.move(conn, second, 0)  # the job swapped out isn't next any more

    assert found.swapped_from(conn) is None
    with pytest.raises(jobs.JobError):
        found.swap_back(conn)
    assert line(conn) == [third, second, first]


def test_videos_whose_source_folder_is_missing_wait_as_for_a_drive(
    conn: sqlite3.Connection, videos: Path, paths: DataPaths, stand: Stand, tmp_path: Path
):
    """The letter is there but the folder the owner added isn't (another disk under that
    letter): its videos wait for it, and the job says which folder. They aren't dropped from the
    job, nor left alone as gone."""
    found = jobs.Jobs(
        paths, lambda: Programs(("ffmpeg",), ("ffprobe",)), now=Clock(DAY), shrinker=stand,
        places=Places(root_of=lambda _: paths.root),
    )  # fmt: skip
    job_id = found.add(conn, "now")
    videos.rename(tmp_path / "Elsewhere")
    found.start()
    try:
        assert found.wait(10)
    finally:
        found.stop()

    row = conn.execute("SELECT state, waiting_for FROM jobs WHERE id = ?", (job_id,)).fetchone()
    assert row["waiting_for"] == f"{videos} to be there"
    assert stand.order == []
    assert set(states(conn).values()) == {"waiting"}
    assert len(states(conn)) == 3


def test_videos_carry_on_once_their_source_folder_is_back(
    conn: sqlite3.Connection, videos: Path, paths: DataPaths, stand: Stand, tmp_path: Path
):
    found = jobs.Jobs(
        paths, lambda: Programs(("ffmpeg",), ("ffprobe",)), now=Clock(DAY), shrinker=stand,
        places=Places(root_of=lambda _: paths.root),
    )  # fmt: skip
    job_id = found.add(conn, "now")
    videos.rename(tmp_path / "Elsewhere")
    found.start()
    try:
        assert found.wait(10)
        assert stand.order == []
        (tmp_path / "Elsewhere").rename(videos)
        found.wake()
        assert found.wait(10)
    finally:
        found.stop()

    row = conn.execute("SELECT state, waiting_for FROM jobs WHERE id = ?", (job_id,)).fetchone()
    assert (row["state"], row["waiting_for"]) == ("done", None)
    assert set(states(conn).values()) == {"done"}
    assert len(stand.order) == 3


def test_a_drive_not_connected_waits(
    conn: sqlite3.Connection, videos: Path, paths: DataPaths, stand: Stand
):
    del videos
    found = jobs.Jobs(
        paths, lambda: Programs(("ffmpeg",), ("ffprobe",)), now=Clock(DAY), shrinker=stand,
        places=Places(root_of=lambda _: paths.root), connected=lambda _path: False,
    )  # fmt: skip
    job_id = found.add(conn, "now")
    found.start()
    try:
        assert found.wait(10)
    finally:
        found.stop()

    row = conn.execute("SELECT state, waiting_for FROM jobs WHERE id = ?", (job_id,)).fetchone()
    assert row["waiting_for"].endswith("to be connected")
    assert stand.order == []


def test_a_video_open_elsewhere_is_tried_after_the_others_then_left_alone(
    conn: sqlite3.Connection,
    videos: Path,
    worker: tuple[jobs.Jobs, Clock, list[str]],
    stand: Stand,
):
    del videos
    found, clock, _told = worker
    stand.plan["Concert 2018.mkv"] = ["hold"]
    job_id = found.add(conn, "now")
    found.start()
    assert found.wait(10)

    assert stand.order[:3] == ["Concert 2018.mkv", "Garden.mp4", "Beach.mkv"]
    assert states(conn)["Concert 2018.mkv"] == "waiting"
    for _ in range(25):  # every 30 s, till its 10 minutes are up
        clock.moment += timedelta(seconds=31)
        found.wake()
        assert found.wait(10)
    assert states(conn)["Concert 2018.mkv"] == "left"
    assert job_state(conn, job_id) == "done"


def test_a_drive_without_room_makes_the_job_wait_and_tells_once(
    conn: sqlite3.Connection,
    videos: Path,
    worker: tuple[jobs.Jobs, Clock, list[str]],
    stand: Stand,
):
    found_on = videos
    found, clock, told = worker
    stand.plan["Concert 2018.mkv"] = ["room", "room", "done"]
    job_id = found.add(conn, "now")
    found.start()
    assert found.wait(10)

    row = conn.execute("SELECT state, waiting_for FROM jobs WHERE id = ?", (job_id,)).fetchone()
    assert row["waiting_for"] == f"room on {library.drive_of(str(found_on))}"
    clock.moment += timedelta(seconds=31)
    found.wake()
    assert found.wait(10)
    clock.moment += timedelta(seconds=31)
    found.wake()
    assert found.wait(10)

    assert job_state(conn, job_id) == "done"
    assert sum(1 for each in told if "needs room" in each) == 1


def test_a_video_whose_extra_layers_tool_isnt_here_waits_while_its_fetched(
    conn: sqlite3.Connection, videos: Path, paths: DataPaths, stand: Stand, tmp_path: Path
):
    del videos
    clock = Clock(DAY)
    fetched: list[bool] = []
    found = jobs.Jobs(
        paths, lambda: Programs(("ffmpeg",), ("ffprobe",)), now=clock, shrinker=stand,
        places=Places(root_of=lambda _: tmp_path), fetch=lambda: fetched.append(True),
    )  # fmt: skip
    stand.plan["Concert 2018.mkv"] = ["tools", "done"]
    job_id = found.add(conn, "now")
    found.start()
    try:
        assert found.wait(10)
        row = conn.execute("SELECT waiting_for FROM jobs WHERE id = ?", (job_id,)).fetchone()
        assert row["waiting_for"] == "the tools that keep its extra layer"
        assert fetched == [True]
        clock.moment += timedelta(seconds=31)
        found.wake()
        assert found.wait(10)

        assert job_state(conn, job_id) == "done"
        left = conn.execute(
            "SELECT COUNT(*) FROM job_files WHERE job_id = ? AND state = 'left'", (job_id,)
        ).fetchone()[0]
        assert left == 0  # it waited, and was shrunk once its tool came
    finally:
        found.stop()


def test_run_again_takes_only_what_is_not_shrunk(
    conn: sqlite3.Connection,
    videos: Path,
    worker: tuple[jobs.Jobs, Clock, list[str]],
):
    found, _clock, _told = worker
    job_id = found.add(conn, "now")
    found.start()
    assert found.wait(10)
    (videos / "Holidays" / "Hike.mkv").write_bytes(b"\0" * MB)  # added since
    found_again(conn, videos)
    with conn:
        # The stand-in made no swap: say these were shrunk, as a real shrink's swap would.
        for row in conn.execute("SELECT path, bytes_after FROM job_files").fetchall():
            conn.execute(
                "INSERT INTO swaps (kind, original, copy, target, keep, original_size, copy_size, "
                "state, started_at) VALUES ('replace', ?, ?, ?, 'week', 1, ?, 'done', ?)",
                (row["path"], row["path"], row["path"], 0, DAY.isoformat()),
            )

    new = found.again(conn, job_id)

    assert new is not None
    rows = conn.execute("SELECT path FROM job_files WHERE job_id = ?", (new,)).fetchall()
    assert [Path(row["path"]).name for row in rows] == ["Hike.mkv"]


def _speed(conn: sqlite3.Connection, step: Step) -> float | None:
    """This PC's speed for a step of the fixtures' videos, as kept; None before one is."""
    kept = speeds.kept(conn).get(kind_of("hevc_nvenc", "hevc", 1920, 1080, 25.0, False, step).key)
    return kept.value if kept is not None else None


def test_a_finished_video_teaches_this_pcs_speed_for_each_step(
    conn: sqlite3.Connection,
    videos: Path,
    worker: tuple[jobs.Jobs, Clock, list[str]],
    stand: Stand,
):
    found, _clock, _told = worker
    stand.work = {"shrinking": 400.0, "checking": 500.0}  # one copy of it, made and checked
    a_job_of(found, conn, videos, "now", "Garden.mp4")
    found.start()
    assert found.wait(10)

    # The stand-in's video took 4 seconds to shrink and 1 to check.
    assert (_speed(conn, "shrinking"), _speed(conn, "checking")) == (100.0, 500.0)


def test_a_video_left_alone_after_its_check_teaches_its_speed_too(
    conn: sqlite3.Connection,
    videos: Path,
    worker: tuple[jobs.Jobs, Clock, list[str]],
    stand: Stand,
):
    """Its copy was made twice and checked twice before it was left alone: all of that time
    for one copy's work, which is what the next video like it may take."""
    found, _clock, _told = worker
    stand.work = {"shrinking": 400.0, "checking": 500.0}
    stand.plan["Garden.mp4"] = ["lost"]
    a_job_of(found, conn, videos, "now", "Garden.mp4")
    found.start()
    assert found.wait(10)

    assert (_speed(conn, "shrinking"), _speed(conn, "checking")) == (50.0, 250.0)


def test_a_video_carried_on_after_a_stop_teaches_its_speed_by_every_stretch(
    conn: sqlite3.Connection,
    videos: Path,
    worker: tuple[jobs.Jobs, Clock, list[str]],
    stand: Stand,
):
    found, _clock, _told = worker
    stand.work = {"shrinking": 400.0, "checking": 500.0}
    stand.plan["Garden.mp4"] = ["retry", "done"]  # stopped while shrinking, then carried on
    job_id = a_job_of(found, conn, videos, "now", "Garden.mp4")
    found.start()
    assert stand.started.wait(10)
    time.sleep(0.05)
    found.pause(conn, job_id)
    assert found.wait(10)
    assert _speed(conn, "shrinking") is None  # nothing's learnt from a part of a video

    found.resume(conn, job_id)
    assert found.wait(10)

    learnt = _speed(conn, "shrinking")
    assert learnt is not None
    assert learnt < 400.0 / 4.0  # the stretch before the stop counts with the last one's 4 s


def test_a_video_that_fails_teaches_nothing(
    conn: sqlite3.Connection,
    videos: Path,
    worker: tuple[jobs.Jobs, Clock, list[str]],
    stand: Stand,
):
    found, _clock, _told = worker
    stand.work = {"shrinking": 400.0, "checking": 500.0}
    stand.plan["Garden.mp4"] = ["fail"]
    a_job_of(found, conn, videos, "now", "Garden.mp4")
    found.start()
    assert found.wait(10)

    assert _speed(conn, "shrinking") is None
