"""Jobs in line follow their folders (tatami/following.py): a job made while its videos were
still being read reckons them once they are; a video added to a folder ticked whole joins the job
waiting, and one that's gone or not worth shrinking leaves it; a video waits in one job at a time;
and what was started stays as it is. With the worker: a video added while a job runs is shrunk by
it, and a job looks at its folders again before it ends."""

import json
import sqlite3
from datetime import timedelta
from pathlib import Path

import pytest

from tatami import hardware, jobs, library, shrink, speeds
from tatami.config import DataPaths
from tatami.core.encode import ENCODERS
from tatami.core.facts import facts_to_json
from tatami.core.hardware import GIB
from tatami.core.progress import STEPS
from tatami.core.speeds import kind_of
from tatami.ffmpeg import Programs
from tatami.hardware import Facts as PcFacts
from tatami.places import Places
from tests.working import (
    CHECKED,
    DAY,
    FOUND,
    H264,
    HEVC,
    MB,
    NVIDIA,
    Clock,
    Stand,
    a_job_of,
    found_again,
    job_state,
    names,
    read,
)

type Worker = tuple[jobs.Jobs, Clock, list[str]]


@pytest.fixture
def unread(tmp_path: Path, conn: sqlite3.Connection) -> Path:
    """Two made-up videos under a source just added: found and ticked, not read yet."""
    folder = tmp_path / "Videos"
    folder.mkdir()
    for name, size in (("Concert 2018.mkv", 8), ("Garden.mp4", 2)):
        (folder / name).write_bytes(b"\0" * size * MB)
    hardware.keep(conn, PcFacts((NVIDIA,), "Intel Core i5-9600K", 6, 24 * GIB), CHECKED)
    library.add_sources(conn, [str(folder)], DAY)
    library.index(conn, str(folder), lambda: FOUND)
    library.tick_all(conn)
    return folder


def estimates(conn: sqlite3.Connection, job_id: int) -> dict[str, float]:
    """Each of a job's videos' work as estimated, in seconds."""
    found: dict[str, float] = {}
    for row in conn.execute(
        "SELECT path, steps FROM job_files WHERE job_id = ? ORDER BY position, id", (job_id,)
    ):
        steps = json.loads(row["steps"])
        found[Path(row["path"]).name] = sum(steps[step]["estimate"] for step in STEPS)
    return found


def small(conn: sqlite3.Connection, name: str) -> None:
    """A video read as already small."""
    with conn:
        conn.execute(
            "UPDATE files SET facts = ? WHERE path LIKE ?",
            (json.dumps(facts_to_json(HEVC)), f"%{name}"),
        )


def test_a_job_made_while_its_videos_are_being_read_reckons_them_once_they_are(
    conn: sqlite3.Connection, unread: Path, worker: Worker
):
    del unread
    found, _clock, _told = worker
    job_id = found.add(conn, "tonight")
    assert estimates(conn, job_id) == {"Concert 2018.mkv": 0.0, "Garden.mp4": 0.0}

    read(conn)
    found.keep_up(conn)

    assert all(seconds > 0 for seconds in estimates(conn, job_id).values())
    row = conn.execute("SELECT codec, duration FROM job_files WHERE job_id = ?", (job_id,))
    assert tuple(row.fetchone()) == ("h264", 600.0)


def test_a_video_read_as_already_small_leaves_the_job_waiting(
    conn: sqlite3.Connection, unread: Path, worker: Worker
):
    del unread
    found, _clock, _told = worker
    job_id = found.add(conn, "tonight")

    small(conn, "Garden.mp4")
    read(conn)
    found.keep_up(conn)

    assert names(conn, job_id) == ["Concert 2018.mkv"]  # as the tree says: one worth shrinking


def test_a_video_the_reader_couldnt_read_stays_for_its_turn_to_say_why(
    conn: sqlite3.Connection, unread: Path, worker: Worker
):
    del unread
    found, _clock, _told = worker
    job_id = found.add(conn, "tonight")

    read(conn)
    with conn:  # that's no word on the video: it may be half copied, or its drive hiccuped
        conn.execute(
            "UPDATE files SET facts = NULL, problem = ? WHERE path LIKE '%Garden.mp4'",
            ("ffprobe couldn't read it: moov atom not found.",),
        )
    found.keep_up(conn)

    assert names(conn, job_id) == ["Concert 2018.mkv", "Garden.mp4"]


def test_a_video_added_to_a_folder_ticked_whole_joins_the_job_waiting(
    conn: sqlite3.Connection, videos: Path, worker: Worker
):
    found, clock, _told = worker
    job_id = found.add(conn, "tonight")

    clock.moment += timedelta(hours=1)
    (videos / "Holidays" / "Hike.mkv").write_bytes(b"\0" * MB)
    found_again(conn, videos, clock.moment)
    found.keep_up(conn)

    assert names(conn, job_id) == ["Concert 2018.mkv", "Garden.mp4", "Beach.mkv", "Hike.mkv"]
    assert estimates(conn, job_id)["Hike.mkv"] > 0
    added = conn.execute("SELECT added_at FROM job_files WHERE path LIKE '%Hike.mkv'").fetchone()
    assert added["added_at"] == clock.moment.isoformat()  # so Jobs can say why the finish moved
    found.keep_up(conn)
    assert len(names(conn, job_id)) == 4  # taken in once


def test_a_video_found_the_moment_a_job_was_made_joins_it(
    conn: sqlite3.Connection, videos: Path, worker: Worker
):
    """A job is made and what's found is kept one at a time, so a video found at the job's own
    moment and not in it came after."""
    found, clock, _told = worker
    job_id = found.add(conn, "tonight")

    (videos / "Hike.mkv").write_bytes(b"\0" * MB)
    found_again(conn, videos, clock.moment)  # the clock hasn't ticked since
    found.keep_up(conn)

    assert "Hike.mkv" in names(conn, job_id)


def test_a_folder_part_ticked_keeps_exactly_what_was_ticked(
    conn: sqlite3.Connection, videos: Path, worker: Worker
):
    found, clock, _told = worker
    library.set_tick(conn, str(videos / "Garden.mp4"), False)  # Holidays stays ticked whole
    job_id = found.add(conn, "tonight")

    clock.moment += timedelta(hours=1)
    (videos / "Hike.mkv").write_bytes(b"\0" * MB)
    (videos / "Holidays" / "Walk.mkv").write_bytes(b"\0" * MB)
    found_again(conn, videos, clock.moment)
    found.keep_up(conn)

    assert names(conn, job_id) == ["Concert 2018.mkv", "Beach.mkv", "Walk.mkv"]


def test_a_video_that_is_gone_leaves_the_job_waiting(
    conn: sqlite3.Connection, videos: Path, worker: Worker
):
    found, _clock, _told = worker
    job_id = found.add(conn, "tonight")

    (videos / "Garden.mp4").unlink()  # moved, renamed or deleted
    library.index(conn, str(videos), lambda: DAY)
    found.keep_up(conn)

    assert names(conn, job_id) == ["Concert 2018.mkv", "Beach.mkv"]


def test_a_video_whose_source_folder_is_missing_stays_in_its_job(
    conn: sqlite3.Connection,
    videos: Path,
    worker: tuple[jobs.Jobs, Clock, list[str]],
    tmp_path: Path,
):
    """Its letter holds another disk: the folder the owner added is missing whole, and that
    isn't the video being moved or deleted."""
    job_id = a_job_of(worker[0], conn, videos, "tonight", "Garden.mp4")
    with conn:
        conn.execute("DELETE FROM files")  # as an older Tatami's reader left the index then
    videos.rename(tmp_path / "Elsewhere")

    worker[0].keep_up(conn)

    assert names(conn, job_id) == ["Garden.mp4"]


def test_a_video_whose_drive_isnt_connected_stays_in_its_job(
    conn: sqlite3.Connection, videos: Path, paths: DataPaths, stand: Stand
):
    found = jobs.Jobs(
        paths, lambda: Programs(("ffmpeg",), ("ffprobe",)), now=Clock(DAY), shrinker=stand,
        places=Places(root_of=lambda _: paths.root), connected=lambda _path: False,
    )  # fmt: skip
    job_id = found.add(conn, "tonight")

    (videos / "Garden.mp4").unlink()  # it can't be seen: its drive is away
    with conn:
        conn.execute("DELETE FROM files WHERE path LIKE '%Garden.mp4'")
    found.keep_up(conn)

    assert "Garden.mp4" in names(conn, job_id)  # it waits for its drive


def test_a_video_whose_source_was_taken_off_shrink_stays_in_its_job(
    conn: sqlite3.Connection, videos: Path, worker: Worker
):
    found, _clock, _told = worker
    job_id = found.add(conn, "tonight")

    library.remove_source(conn, str(videos))  # off Shrink's From: the job asked for stays
    found.keep_up(conn)

    assert len(names(conn, job_id)) == 3


def test_a_video_waits_in_one_job_at_a_time(conn: sqlite3.Connection, videos: Path, worker: Worker):
    found, clock, _told = worker
    first = found.add(conn, "tonight")
    with pytest.raises(jobs.JobError, match="waiting in a job already"):
        found.add(conn, "now")  # every ticked video is in the first

    clock.moment += timedelta(hours=1)
    (videos / "Hike.mkv").write_bytes(b"\0" * MB)
    found_again(conn, videos, clock.moment)
    second = found.add(conn, "tonight")  # the same ticks: only what the first hasn't
    assert names(conn, second) == ["Hike.mkv"]
    found.keep_up(conn)
    assert "Hike.mkv" not in names(conn, first)

    clock.moment += timedelta(hours=1)
    (videos / "Walk.mkv").write_bytes(b"\0" * MB)
    found_again(conn, videos, clock.moment)
    found.keep_up(conn)
    assert "Walk.mkv" in names(conn, first)  # both took the folder whole: the first in line
    assert "Walk.mkv" not in names(conn, second)


def test_a_video_that_was_started_stays_as_it_is(
    conn: sqlite3.Connection, videos: Path, worker: Worker
):
    del videos
    found, _clock, _told = worker
    job_id = found.add(conn, "tonight")
    with conn:  # as one paused part way: its pieces are kept
        conn.execute(
            "UPDATE job_files SET started_at = ? WHERE path LIKE '%Garden.mp4'", (DAY.isoformat(),)
        )
    before = estimates(conn, job_id)

    small(conn, "Garden.mp4")
    found.keep_up(conn)

    assert estimates(conn, job_id) == before


def test_a_job_that_has_begun_keeps_its_estimates_and_one_that_hasnt_follows_this_pcs_speeds(
    conn: sqlite3.Connection, videos: Path, worker: Worker
):
    found, _clock, _told = worker
    begun = a_job_of(found, conn, videos, "now", "Concert 2018.mkv", "Garden.mp4")
    waiting = a_job_of(found, conn, videos, "tonight", "Holidays/Beach.mkv")
    before = estimates(conn, begun), estimates(conn, waiting)
    with conn:
        conn.execute(
            "UPDATE jobs SET state = 'running', started_at = ? WHERE id = ?",
            (DAY.isoformat(), begun),
        )

    encoder = ENCODERS["hevc_nvenc"]  # this PC turns out to shrink these at half real time
    speeds.learn(conn, kind_of(encoder.name, "hevc", 1920, 1080, 25.0, False, "shrinking"), 0.5)
    found.keep_up(conn)

    assert estimates(conn, begun) == before[0]  # its bar holds still
    assert estimates(conn, waiting)["Beach.mkv"] > before[1]["Beach.mkv"] + 600


def test_a_job_that_has_begun_reckons_a_video_once_its_read(
    conn: sqlite3.Connection, unread: Path, worker: Worker
):
    del unread
    found, _clock, _told = worker
    job_id = found.add(conn, "now")
    with conn:
        conn.execute(
            "UPDATE jobs SET state = 'running', started_at = ? WHERE id = ?",
            (DAY.isoformat(), job_id),
        )

    read(conn)
    found.keep_up(conn)

    assert all(seconds > 0 for seconds in estimates(conn, job_id).values())


def test_run_again_judges_videos_by_the_jobs_own_choices(
    conn: sqlite3.Connection, videos: Path, worker: Worker
):
    found, _clock, _told = worker
    job_id = found.add(conn, "now")
    with conn:
        conn.execute("UPDATE jobs SET state = 'cancelled' WHERE id = ?", (job_id,))
    # Shrink's choices have moved to AV1 since, and Garden.mp4 is small enough for that: but the
    # job was for HEVC, in which it's still worth shrinking.
    small_in_av1 = facts_to_json(H264) | {
        "left": {"hevc": None, "av1": ["small", "Already small: it's AV1."]}
    }
    with conn:
        conn.execute(
            "UPDATE files SET facts = ? WHERE path LIKE '%Garden.mp4'", (json.dumps(small_in_av1),)
        )
    library.keep_choices(conn, library.Choices("replace", "keep", None, "same", "av1"))
    (now,) = library.Snapshot(conn).under(str(videos / "Garden.mp4"))
    assert now.state == "small"

    new = found.again(conn, job_id)

    assert new is not None
    assert names(conn, new) == ["Concert 2018.mkv", "Garden.mp4", "Beach.mkv"]


def test_a_video_added_while_a_job_runs_is_shrunk_by_it(
    conn: sqlite3.Connection, videos: Path, worker: Worker, stand: Stand
):
    found, clock, told = worker
    stand.plan["Concert 2018.mkv"] = ["wait", "done"]
    job_id = found.add(conn, "now")
    found.start()
    assert stand.started.wait(10)

    clock.moment += timedelta(minutes=5)
    (videos / "Hike.mkv").write_bytes(b"\0" * 2 * MB)
    found_again(conn, videos, clock.moment)
    found.keep_up()  # as the reader asks, on a thread of its own
    assert "Hike.mkv" in names(conn, job_id)

    found.pause(conn, job_id)
    assert found.wait(10)
    found.resume(conn, job_id)
    assert found.wait(10)

    assert job_state(conn, job_id) == "done"
    assert stand.order[-1] == "Hike.mkv"
    assert told == ["Shrinking is done: 4 videos shrunk · 12 MB back"]


def test_a_job_looks_at_its_folders_again_before_it_ends(
    conn: sqlite3.Connection, videos: Path, worker: Worker, stand: Stand
):
    found, clock, _told = worker

    def added(name: str) -> None:
        if name == "Beach.mkv":  # as its last video starts, another lands in the folder
            clock.moment += timedelta(minutes=1)
            (videos / "Holidays" / "Hike.mkv").write_bytes(b"\0" * MB)

    stand.before = added
    job_id = found.add(conn, "now")
    found.start()
    assert found.wait(10)

    assert stand.order == ["Concert 2018.mkv", "Garden.mp4", "Beach.mkv", "Hike.mkv"]
    assert job_state(conn, job_id) == "done"


def test_a_video_gone_as_its_turn_comes_is_left_alone_not_failed(
    conn: sqlite3.Connection, tmp_path: Path
):
    """Moved, renamed or deleted between the worker's last look and its turn: nothing went
    wrong with Tatami, so it's left alone with why, not failed."""
    outcome = shrink.shrink(
        conn, Programs(("ffmpeg",), ("ffprobe",)), tmp_path / "Concert 2018.mkv", shrink.Choice(),
        ENCODERS["hevc_nvenc"], places=Places(), now=lambda: DAY,
    )  # fmt: skip

    assert outcome.left_alone is not None
    assert (outcome.left_alone.why, outcome.left_alone.final) == ("gone", True)
    assert outcome.left_alone.words == "It isn't there any more: it was moved, renamed or deleted."


def test_a_job_whose_videos_all_went_ends_without_a_word(
    conn: sqlite3.Connection, videos: Path, worker: Worker
):
    found, _clock, told = worker
    job_id = found.add(conn, "now")
    for name in ("Concert 2018.mkv", "Garden.mp4", "Holidays/Beach.mkv"):
        (videos / name).unlink()

    found.start()
    assert found.wait(10)

    assert job_state(conn, job_id) == "done"
    assert names(conn, job_id) == []
    assert told == []  # nothing was shrunk, and there's nothing to say
