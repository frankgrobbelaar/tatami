"""A job end to end, for real: a source added and read with ffprobe, ticked, planned, shrunk now by
the worker with ffmpeg, the copy in the original's place with its name and times, the card and
its frames, and put back."""

import json
import sqlite3
import sys
from datetime import datetime
from pathlib import Path

import pytest

from tatami import jobs, library, probe, speeds
from tatami.api.jobs import card_of, frame_of
from tatami.config import DataPaths
from tatami.core.encode import Encoder
from tatami.ffmpeg import Programs
from tatami.places import Places
from tatami.planning import Sampler
from tatami.system import Times, file_times, set_file_times
from tests.media.clips import Clips
from tests.media.helpers import ANY_SAVING, NOW, on_drive

pytestmark = pytest.mark.slow

CREATED, ACCESSED, MODIFIED = (
    131_723_568_000_000_000,
    132_065_820_000_000_000,
    132_409_368_000_000_000,
)


def test_a_job_shrinks_a_folder_for_real_and_puts_a_video_back(
    conn: sqlite3.Connection,
    paths: DataPaths,
    programs: Programs,
    encoder: Encoder,
    clips: Clips,
    drive: Path,
    places: Places,
    monkeypatch: pytest.MonkeyPatch,
):
    clip = clips.holiday()
    video = on_drive(clip, drive)
    set_file_times(video, Times(CREATED, ACCESSED, MODIFIED))

    # This PC's encoder, as its check found it; small clips save little, so any saving does.
    def machine(_conn: sqlite3.Connection, _format: str) -> library.Machine:
        return library.Machine(encoder, None, True, "Card")

    def least(_conn: sqlite3.Connection) -> float:
        return ANY_SAVING

    monkeypatch.setattr(library, "machine", machine)
    monkeypatch.setattr(jobs.preferences, "least_saving", least)
    with conn:
        conn.execute(
            "INSERT INTO settings (key, value) VALUES ('format', ?)", (f'"{encoder.format}"',)
        )

    library.add_sources(conn, [str(drive / "Videos")], NOW)
    library.index(conn, str(drive / "Videos"), lambda: NOW)
    while library.read_one(conn, programs, NOW):
        pass
    library.tick_all(conn)
    (found,) = library.Snapshot(conn).ticked()
    assert found.state == "worth"
    assert found.facts is not None
    assert found.facts.label.endswith("p")

    worker = jobs.Jobs(
        paths, lambda: programs, now=lambda: datetime.now().astimezone(), places=places
    )
    job_id = worker.add(conn, "now")
    worker.start()
    try:
        assert worker.wait(600)
    finally:
        worker.stop()

    row = conn.execute("SELECT * FROM job_files WHERE job_id = ?", (job_id,)).fetchone()
    assert row["state"] == "done", row["reason"]
    assert conn.execute("SELECT state FROM jobs").fetchone()["state"] == "done"
    assert row["bytes_after"] < row["bytes_before"]
    assert row["quality"] is not None
    assert row["worst"] is not None
    assert 0 <= row["worst_at"] <= row["duration"]  # where the check found its worst second
    if sys.platform == "win32":
        assert file_times(video).modified == MODIFIED  # the name and times kept
    assert probe.read(programs, video).tatami is not None
    # This PC's speed for videos like it is learnt once a step, from all the time it took.
    took = json.loads(row["steps"])
    learnt = {key.rsplit("/", 1)[1]: speed for key, speed in speeds.kept(conn).items()}
    assert {step: speed.measured for step, speed in learnt.items()} == {
        "measuring": 1, "shrinking": 1, "checking": 1,
    }  # fmt: skip
    assert learnt["shrinking"].value == pytest.approx(
        row["duration"] / took["shrinking"]["took"], rel=0.05
    )
    (on_tree,) = library.Snapshot(conn).videos
    assert on_tree.state == "shrunk"  # before the reader reads it again
    while library.read_one(conn, programs, NOW):
        pass
    (on_tree,) = library.Snapshot(conn).videos
    assert on_tree.state == "shrunk"
    assert on_tree.facts is not None
    assert on_tree.facts.codec == encoder.format  # the copy, read again: "hevc" or "av1"
    assert on_tree.bytes == row["bytes_after"]

    card = card_of(conn, job_id, row["id"], programs)
    assert card.name == video.name
    assert card.after.codec == {"hevc": "HEVC", "av1": "AV1"}[encoder.format]
    assert card.saved == card.before.bytes - card.after.bytes
    assert card.can_put_back
    assert card.kept_until is not None
    assert card.tracks.sound >= 1
    assert card.moment == pytest.approx(row["worst_at"])  # the compare opens there
    for which in ("before", "after"):
        picture = frame_of(conn, programs, paths.cache / "frames", job_id, row["id"], 1.0, which)
        assert picture[:2] == b"\xff\xd8"  # a JPEG

    jobs.put_back(conn, row["id"], NOW)

    assert video.read_bytes() == clip.read_bytes()
    state = conn.execute("SELECT state FROM job_files WHERE id = ?", (row["id"],)).fetchone()
    assert state["state"] == "put_back"
    (on_tree,) = library.Snapshot(conn).videos
    assert on_tree.bytes == row["bytes_before"]  # the original's size, at once
    while library.read_one(conn, programs, NOW):
        pass
    (on_tree,) = library.Snapshot(conn).videos
    assert on_tree.state == "worth"
    assert on_tree.facts is not None
    assert on_tree.facts.codec != encoder.format  # the original, read again


def test_the_plan_measures_a_ticked_video_in_the_background_unless_a_job_has_the_card(
    conn: sqlite3.Connection,
    paths: DataPaths,
    programs: Programs,
    encoder: Encoder,
    clips: Clips,
    drive: Path,
    places: Places,
    monkeypatch: pytest.MonkeyPatch,
):
    on_drive(clips.holiday(), drive)

    def machine(_conn: sqlite3.Connection, _format: str) -> library.Machine:
        return library.Machine(encoder, None, True, "Card")

    monkeypatch.setattr(library, "machine", machine)
    library.add_sources(conn, [str(drive / "Videos")], NOW)
    library.index(conn, str(drive / "Videos"), lambda: NOW)
    while library.read_one(conn, programs, NOW):
        pass
    library.tick_all(conn)
    busy = [True]
    sampler = Sampler(paths, lambda: programs, now=lambda: NOW, busy=lambda: busy[0], places=places)

    assert not sampler(lambda: False)  # a job has the card: nothing measured
    busy[0] = False
    assert sampler(lambda: False)

    (item,) = library.items(conn, library.Snapshot(conn))
    assert item.measured
    assert item.after is not None
    assert not sampler.going([item], card_busy=False)  # nothing more to measure
