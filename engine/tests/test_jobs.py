"""The jobs worker with a stand-in shrink: the order, pausing and resuming, cancelling, a crash
cut short, the night's hours, a drive not connected, a video open elsewhere and a drive without
room. tests/media/test_jobs_e2e.py shrinks for real."""

import json
import sqlite3
import threading
from collections.abc import Callable, Iterator
from datetime import datetime, timedelta
from pathlib import Path

import pytest

from tatami import hardware, jobs, library
from tatami.config import DataPaths
from tatami.core.decide import in_use, no_room
from tatami.core.encode import Encoder
from tatami.core.facts import Facts, facts_to_json
from tatami.core.hardware import GIB, Card, Checked, Tried
from tatami.core.progress import Progress
from tatami.ffmpeg import Programs, Stopped
from tatami.hardware import Facts as PcFacts
from tatami.places import Places
from tatami.shrink import Choice, Outcome

NVIDIA = Card("NVIDIA GeForce GTX 1660 SUPER", "nvidia", 6 * GIB, False, "617.42")
DAY = datetime(2026, 12, 22, 14, 0).astimezone()
CHECKED = Checked(
    DAY.isoformat(),
    (Tried("hevc_nvenc", True, None, True, 333.0), Tried("libsvtav1", True, None, True, 64.0)),
    decode_fps=494.0,
    vmaf_fps=135.0,
)
MB = 1_000_000


class Clock:
    def __init__(self, moment: datetime) -> None:
        self.moment = moment

    def __call__(self) -> datetime:
        return self.moment


class Stand:
    """Stands in for shrink.shrink: reports its steps, stops when asked, and does as `plan`
    says for each video (by name): "done", "hold" (open elsewhere), "room" or "wait" (till
    stopped)."""

    def __init__(self) -> None:
        self.plan: dict[str, list[str]] = {}
        self.order: list[str] = []
        self.started = threading.Event()

    def __call__(
        self,
        conn: sqlite3.Connection,
        programs: Programs,
        path: Path,
        choice: Choice,
        encoder: Encoder,
        *,
        report: Callable[[Progress], None],
        stop: Callable[[], bool],
        **_: object,
    ) -> Outcome:
        del conn, programs, choice, encoder
        self.order.append(path.name)
        what = self.plan.get(path.name, ["done"])
        action = what.pop(0) if len(what) > 1 else what[0]
        before = path.stat().st_size
        report(Progress("measuring", 10, 100))
        if action == "wait":
            self.started.set()
            while not stop():
                threading.Event().wait(0.01)
            raise Stopped
        if action == "hold":
            return Outcome(path, in_use(), before)
        if action == "room":
            return Outcome(path, no_room("D:", 5 * MB), before)
        report(Progress("shrinking", 50, 100, 9.1, 1, 2))
        report(Progress("checking", 100, 100))
        return Outcome(
            path, None, before, before // 4, 26.0, 96.0, 93.0, None,
            {"measuring": 1.0, "shrinking": 4.0, "checking": 1.0},
        )  # fmt: skip


@pytest.fixture
def videos(tmp_path: Path, conn: sqlite3.Connection) -> Path:
    """Three made-up videos under a source, read and ticked."""
    folder = tmp_path / "Videos"
    (folder / "Holidays").mkdir(parents=True)
    for name, size in (("Concert 2018.mkv", 8), ("Holidays/Beach.mkv", 4), ("Garden.mp4", 2)):
        (folder / name).write_bytes(b"\0" * size * MB)
    hardware.keep(conn, PcFacts((NVIDIA,), "Intel Core i5-9600K", 6, 24 * GIB), CHECKED)
    library.add_sources(conn, [str(folder)], DAY)
    library.index(conn, str(folder), DAY)
    facts = Facts("H.264 · 1080p", "h264", 1920, 1080, 25.0, "none", 600.0, False,
                  {"hevc": None, "av1": None})  # fmt: skip
    with conn:
        conn.execute("UPDATE files SET facts = ?", (json.dumps(facts_to_json(facts)),))
    library.tick_all(conn)
    return folder


@pytest.fixture
def stand() -> Stand:
    return Stand()


@pytest.fixture
def worker(
    paths: DataPaths, stand: Stand, tmp_path: Path
) -> Iterator[tuple[jobs.Jobs, Clock, list[str]]]:
    clock = Clock(DAY)
    told: list[str] = []
    found = jobs.Jobs(
        paths,
        lambda: Programs(("ffmpeg",), ("ffprobe",)),
        now=clock,
        notify=lambda title, body, link=None: told.append(f"{title}: {body}"),
        shrinker=stand,
        places=Places(root_of=lambda _: tmp_path),  # never a real drive's top
    )
    yield found, clock, told
    found.stop()


def states(conn: sqlite3.Connection) -> dict[str, str]:
    return {
        Path(row["path"]).name: row["state"]
        for row in conn.execute("SELECT path, state FROM job_files ORDER BY position")
    }


def job_state(conn: sqlite3.Connection, job_id: int) -> str:
    return conn.execute("SELECT state FROM jobs WHERE id = ?", (job_id,)).fetchone()["state"]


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
    row = conn.execute("SELECT steps, quality, worst FROM job_files LIMIT 1").fetchone()
    assert json.loads(row["steps"])["shrinking"]["took"] == 4.0  # keeping score
    assert (row["quality"], row["worst"]) == (96.0, 93.0)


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


def test_a_job_put_ahead_goes_first(
    conn: sqlite3.Connection,
    videos: Path,
    worker: tuple[jobs.Jobs, Clock, list[str]],
    stand: Stand,
):
    del videos
    found, _clock, _told = worker
    later = found.add(conn, "tonight")
    first = found.add(conn, "now")
    found.start()
    assert found.wait(10)

    assert job_state(conn, first) == "done"
    assert job_state(conn, later) == "waiting"  # its night hasn't come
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
    library.index(conn, str(videos), DAY)
    facts = Facts("H.264 · 1080p", "h264", 1920, 1080, 25.0, "none", 60.0, False,
                  {"hevc": None, "av1": None})  # fmt: skip
    with conn:
        conn.execute(
            "UPDATE files SET facts = ? WHERE facts IS NULL", (json.dumps(facts_to_json(facts)),)
        )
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
