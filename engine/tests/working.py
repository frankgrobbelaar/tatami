"""What the tests of jobs share: a made-up PC, a clock to move, a stand-in for the shrink, and a
few made-up videos read as the reader would (tests/conftest.py makes its fixtures of them)."""

import json
import sqlite3
import threading
from collections.abc import Callable
from datetime import datetime, timedelta
from pathlib import Path

from tatami import jobs, library
from tatami.core.decide import fetching, in_use, look_lost, no_room
from tatami.core.encode import Encoder
from tatami.core.facts import Facts, facts_to_json
from tatami.core.hardware import GIB, Card, Checked, Tried
from tatami.core.progress import Progress, Step
from tatami.core.speeds import kind_of
from tatami.ffmpeg import Programs, Stopped
from tatami.shrink import Choice, Outcome, ShrinkError

NVIDIA = Card("NVIDIA GeForce GTX 1660 SUPER", "nvidia", 6 * GIB, False, "617.42")
DAY = datetime(2026, 12, 22, 14, 0).astimezone()
FOUND = DAY - timedelta(hours=1)  # when the fixtures' videos were found: before any job is made
CHECKED = Checked(
    DAY.isoformat(),
    (Tried("hevc_nvenc", True, None, True, 333.0), Tried("libsvtav1", True, None, True, 64.0)),
    decode_fps=494.0,
    vmaf_fps=135.0,
)
MB = 1_000_000
H264 = Facts("H.264 · 1080p", "h264", 1920, 1080, 25.0, "none", 600.0, False,
             {"hevc": None, "av1": None})  # fmt: skip
HEVC = Facts("HEVC · 1080p", "hevc", 1920, 1080, 25.0, "none", 600.0, False,
             {"hevc": ("small", "Already small: it's HEVC."), "av1": None})  # fmt: skip


class Clock:
    def __init__(self, moment: datetime) -> None:
        self.moment = moment

    def __call__(self) -> datetime:
        return self.moment


class Stand:
    """Stands in for shrink.shrink: reports its steps, stops when asked, and does as `plan`
    says for each video (by name): "done", "hold" (open elsewhere), "room", "tools" (its extra
    layer's tool not here yet), "wait" (till
    stopped), "gate" (done once `release` is set, or stopped before), "lost" (left alone after
    its check, as its look fell short), "fail" (an error while shrinking) or "retry" (made again
    after its check, then waiting till stopped).
    `before` is called with each video's name as its shrink starts."""

    def __init__(self) -> None:
        self.plan: dict[str, list[str]] = {}
        self.order: list[str] = []
        self.started = threading.Event()
        self.release = threading.Event()  # lets a "gate" video go on to be done
        self.before: Callable[[str], None] = lambda _name: None
        self.work: dict[Step, float] = {}  # what one copy of a video is worth, a step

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
        del conn, programs, choice
        worth = tuple(
            (kind_of(encoder.name, encoder.format, 1920, 1080, 25.0, False, step), amount)
            for step, amount in self.work.items()
        )
        self.order.append(path.name)
        self.before(path.name)
        what = self.plan.get(path.name, ["done"])
        action = what.pop(0) if len(what) > 1 else what[0]
        before = path.stat().st_size
        report(Progress("measuring", 10, 100))
        if action == "wait":
            self.started.set()
            while not stop():
                threading.Event().wait(0.01)
            raise Stopped
        if action == "gate":
            self.started.set()
            while not self.release.is_set():
                if stop():
                    raise Stopped
                threading.Event().wait(0.01)
        if action == "hold":
            return Outcome(path, in_use(), before)
        if action == "room":
            return Outcome(path, no_room("D:", 5 * MB), before)
        if action == "tools":
            return Outcome(path, fetching("dovi_tool"), before)
        report(Progress("shrinking", 50, 100, 9.1, 1, 2))
        if action == "fail":
            raise ShrinkError("ffmpeg stopped halfway.")
        report(Progress("checking", 100, 100))
        if action == "lost":
            took: dict[Step, float] = {"measuring": 1.0, "shrinking": 8.0, "checking": 2.0}
            return Outcome(path, look_lost(), before, worst=88.0, seconds=took, work=worth)
        if action == "retry":
            report(Progress("shrinking", 10, 100, 9.1, 1, 2))  # one notch better
            self.started.set()
            while not stop():
                threading.Event().wait(0.01)
            raise Stopped
        return Outcome(
            path, None, before, before // 4, 26.0, 96.0, 93.0, None,
            {"measuring": 1.0, "shrinking": 4.0, "checking": 1.0}, 12.5, work=worth,
        )  # fmt: skip


def read(conn: sqlite3.Connection, facts: Facts = H264) -> None:
    """What the reader does for the videos it hasn't read: their facts kept."""
    with conn:
        conn.execute(
            "UPDATE files SET facts = ? WHERE facts IS NULL", (json.dumps(facts_to_json(facts)),)
        )


def found_again(conn: sqlite3.Connection, folder: Path, moment: datetime = DAY) -> None:
    """What the reader does when a folder is looked at again: its videos found and read."""
    library.index(conn, str(folder), lambda: moment)
    read(conn)


def a_job_of(
    worker: jobs.Jobs, conn: sqlite3.Connection, folder: Path, starts: jobs.Starts, *names: str
) -> int:
    """A job of just these videos of `folder`, ticked on their own: a video waits in one job
    at a time, so two jobs in line never hold the same one."""
    library.keep_ticks(conn, frozenset(str(folder / name) for name in names))
    return worker.add(conn, starts)


def states(conn: sqlite3.Connection) -> dict[str, str]:
    return {
        Path(row["path"]).name: row["state"]
        for row in conn.execute("SELECT path, state FROM job_files ORDER BY position")
    }


def names(conn: sqlite3.Connection, job_id: int) -> list[str]:
    """A job's videos, by name, in the order it takes them."""
    return [
        Path(row["path"]).name
        for row in conn.execute(
            "SELECT path FROM job_files WHERE job_id = ? ORDER BY position, id", (job_id,)
        )
    ]


def job_state(conn: sqlite3.Connection, job_id: int) -> str:
    return conn.execute("SELECT state FROM jobs WHERE id = ?", (job_id,)).fetchone()["state"]


def line(conn: sqlite3.Connection) -> list[int]:
    """The jobs not yet over, in the order they'll run."""
    return [
        int(row["id"])
        for row in conn.execute(
            "SELECT id FROM jobs WHERE state IN ('waiting', 'running', 'paused') "
            "ORDER BY position, id"
        )
    ]
