"""Work nothing will carry on from is cleared out, and nothing else is (tatami/leftovers.py)."""

import os
import sqlite3
from datetime import timedelta
from fractions import Fraction
from pathlib import Path

from tatami import jobs, leftovers, shrink
from tatami.core.manifest import Manifest, Piece, Source
from tatami.places import WORK, Places
from tests.working import DAY, Clock, a_job_of

OLD = timedelta(days=8)


def _places(top: Path) -> Places:
    return Places(root_of=lambda _: top)  # never a real drive's top


def _aged(work: Path, age: timedelta) -> None:
    then = (DAY - age).timestamp()
    for each in work.iterdir():
        os.utime(each, (then, then))


def _work(top: Path, video: Path, *, age: timedelta, name: str = "0123456789abcdef") -> Path:
    """A shrink's work for `video` as a stop left it under `top`, last written `age` ago."""
    work = top / WORK / name
    work.mkdir(parents=True)
    pieces = (Piece(0, 0, 240, Fraction(0), None, Fraction(10)),)
    left = Manifest(
        Source(str(video), 1_000_000, 1_700_000_000_000_000_000),
        "hevc_nvenc", 24.0, "same", 93.0, Fraction(1, 1000), 0, 240, pieces,
    )  # fmt: skip
    shrink._write(work, left)  # pyright: ignore[reportPrivateUsage]
    (work / "piece0000.nut").write_bytes(b"\0" * 64)
    _aged(work, age)
    return work


def test_work_no_job_holds_is_cleared_once_its_a_week_old(
    conn: sqlite3.Connection, videos: Path, tmp_path: Path
):
    """Its video was moved away part way through: nothing will ever carry on from its pieces."""
    left = _work(tmp_path, videos / "Moved away.mkv", age=OLD)

    assert leftovers.clear(conn, DAY, _places(tmp_path)) == 1

    assert not left.exists()
    assert (tmp_path / WORK).is_dir()


def test_work_is_kept_a_week_for_a_run_again_to_carry_on_from(
    conn: sqlite3.Connection, videos: Path, tmp_path: Path
):
    left = _work(tmp_path, videos / "Garden.mp4", age=timedelta(days=6))

    assert leftovers.clear(conn, DAY, _places(tmp_path)) == 0

    assert (left / "piece0000.nut").is_file()


def test_work_is_kept_while_a_job_in_line_holds_its_video(
    conn: sqlite3.Connection,
    videos: Path,
    worker: tuple[jobs.Jobs, Clock, list[str]],
    tmp_path: Path,
):
    """A job paused for a month carries on from its pieces when it's resumed."""
    a_job_of(worker[0], conn, videos, "tonight", "Garden.mp4")
    left = _work(tmp_path, videos / "Garden.mp4", age=timedelta(days=30))

    assert leftovers.clear(conn, DAY, _places(tmp_path)) == 0

    assert (left / "piece0000.nut").is_file()


def test_work_with_a_piece_just_written_is_kept(
    conn: sqlite3.Connection, videos: Path, tmp_path: Path
):
    left = _work(tmp_path, videos / "Moved away.mkv", age=OLD)
    (left / "piece0001.nut").write_bytes(b"\0" * 64)  # written now, whatever the manifest's age

    assert leftovers.clear(conn, DAY, _places(tmp_path)) == 0

    assert left.is_dir()


def test_only_tatamis_own_work_is_cleared(conn: sqlite3.Connection, videos: Path, tmp_path: Path):
    top = tmp_path / WORK
    someones = top / "holiday-edits"
    someones.mkdir(parents=True)
    (someones / "notes.txt").write_text("mine", encoding="utf-8")
    unreadable = top / "fedcba9876543210"
    unreadable.mkdir()
    (unreadable / "manifest.json").write_text('{"source": "who knows"}', encoding="utf-8")
    (top / "stray.bin").write_bytes(b"\0")
    for each in (someones, unreadable):
        _aged(each, OLD)

    assert leftovers.clear(conn, DAY, _places(tmp_path)) == 0

    assert (someones / "notes.txt").is_file()
    assert (unreadable / "manifest.json").is_file()
    assert (top / "stray.bin").is_file()


def test_work_on_a_drive_that_isnt_connected_waits_for_it(
    conn: sqlite3.Connection, videos: Path, tmp_path: Path
):
    left = _work(tmp_path, videos / "Moved away.mkv", age=OLD)

    cleared = leftovers.clear(conn, DAY, _places(tmp_path), connected=lambda _path: False)

    assert cleared == 0
    assert left.is_dir()


def test_work_kept_beside_a_video_is_found_too(
    conn: sqlite3.Connection, videos: Path, tmp_path: Path
):
    """Where a drive's top can't be written, a video's own folder holds its work."""
    beside = _work(videos / "Holidays", videos / "Holidays" / "Moved away.mkv", age=OLD)
    elsewhere = tmp_path / "Elsewhere"  # no folder of Tatami's: never looked in
    apart = _work(elsewhere, elsewhere / "Walk.mkv", age=OLD)

    assert leftovers.clear(conn, DAY, _places(tmp_path / "top")) == 1

    assert not beside.exists()
    assert apart.is_dir()
