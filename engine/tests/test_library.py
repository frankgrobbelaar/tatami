"""The file index and the background reader (tatami/library.py): what a look at a folder finds,
drops and keeps, and the reader telling of what it found so the jobs in line follow."""

import os
import sqlite3
import threading
from collections.abc import Iterator
from datetime import datetime, timedelta
from pathlib import Path

import pytest

from tatami import library
from tatami.config import DataPaths
from tatami.ffmpeg import Programs
from tests.working import DAY, FOUND, MB


def paths_in(conn: sqlite3.Connection) -> list[str]:
    """The names of the videos the index holds, in order."""
    return sorted(Path(row["path"]).name for row in conn.execute("SELECT path FROM files"))


def test_a_look_at_a_folder_counts_what_is_new_changed_and_gone(
    conn: sqlite3.Connection, videos: Path
):
    assert library.index(conn, str(videos), lambda: DAY) == 0  # as it was found

    (videos / "Hike.mkv").write_bytes(b"\0" * MB)  # new
    (videos / "Garden.mp4").write_bytes(b"\0" * 3 * MB)  # changed
    (videos / "Holidays" / "Beach.mkv").unlink()  # gone

    assert library.index(conn, str(videos), lambda: DAY) == 3
    assert paths_in(conn) == ["Concert 2018.mkv", "Garden.mp4", "Hike.mkv"]
    unread = conn.execute("SELECT path FROM files WHERE facts IS NULL ORDER BY path").fetchall()
    assert [Path(row["path"]).name for row in unread] == ["Garden.mp4", "Hike.mkv"]


def test_a_new_video_is_found_at_the_moment_the_look_ends(
    conn: sqlite3.Connection, videos: Path, monkeypatch: pytest.MonkeyPatch
):
    """A job made while a folder is being looked through takes in what the look finds: the
    video's moment is the look's end, not its beginning."""
    (videos / "Hike.mkv").write_bytes(b"\0" * MB)
    looked_through: list[bool] = []
    walk = library.walk

    def noting(root: str, unseen: list[str] | None = None) -> Iterator[tuple[str, int, int]]:
        yield from walk(root, unseen)
        looked_through.append(True)

    def clock() -> datetime:
        assert looked_through  # asked only once the folder's been looked through
        return DAY

    monkeypatch.setattr(library, "walk", noting)
    library.index(conn, str(videos), clock)

    seen = conn.execute("SELECT seen_at FROM files WHERE path LIKE '%Hike.mkv'").fetchone()
    assert seen["seen_at"] == DAY.isoformat()
    kept = conn.execute("SELECT seen_at FROM files WHERE path LIKE '%Garden.mp4'").fetchone()
    assert kept["seen_at"] == FOUND.isoformat()  # one known keeps the moment it was found


def test_videos_under_a_folder_that_couldnt_be_listed_are_kept(
    conn: sqlite3.Connection, videos: Path, monkeypatch: pytest.MonkeyPatch
):
    """A folder that's there but can't be listed for a moment (locked, or a share that dropped)
    isn't an empty one: what's known under it stays."""
    scandir = os.scandir
    locked = str(videos / "Holidays")

    def refusing(path: str):
        if os.path.normcase(path) == os.path.normcase(locked):
            raise PermissionError(13, "Access is denied", path)
        return scandir(path)

    monkeypatch.setattr(os, "scandir", refusing)
    (videos / "Garden.mp4").unlink()

    assert library.index(conn, str(videos), lambda: DAY) == 1  # only what's known to be gone
    assert paths_in(conn) == ["Beach.mkv", "Concert 2018.mkv"]


def test_nothing_is_dropped_when_the_drive_goes_while_its_looked_through(
    conn: sqlite3.Connection, videos: Path, monkeypatch: pytest.MonkeyPatch
):
    there = iter([True, False])  # there as the look begins, gone as it ends

    def connected(_path: str) -> bool:
        return next(there)

    def nothing(_root: str, _unseen: list[str] | None = None) -> Iterator[tuple[str, int, int]]:
        return iter(())

    monkeypatch.setattr(library, "connected", connected)
    monkeypatch.setattr(library, "walk", nothing)

    assert library.index(conn, str(videos), lambda: DAY) == 0
    assert len(paths_in(conn)) == 3


def test_a_folder_taken_off_while_its_looked_through_leaves_nothing_behind(
    conn: sqlite3.Connection, videos: Path, monkeypatch: pytest.MonkeyPatch
):
    """Walking a big folder takes a while: one added by mistake may be off the list again by its
    end, and its videos mustn't stay counted with no folder to remove them by."""
    walk = library.walk

    def removed_meanwhile(
        root: str, unseen: list[str] | None = None
    ) -> Iterator[tuple[str, int, int]]:
        found = list(walk(root, unseen))
        library.remove_source(conn, str(videos))
        return iter(found)

    monkeypatch.setattr(library, "walk", removed_meanwhile)

    assert library.index(conn, str(videos), lambda: DAY) == 0
    assert paths_in(conn) == []


def test_a_source_whose_folder_is_missing_keeps_its_videos(
    conn: sqlite3.Connection, videos: Path, tmp_path: Path
):
    """A drive's letter can come to hold another disk (drives swapped, or given new letters):
    the folder the owner added is missing whole, which isn't its videos being deleted. Nothing
    is forgotten: it's as a drive that isn't connected."""
    videos.rename(tmp_path / "Elsewhere")

    assert not library.Reach(library.sources(conn)).there(str(videos / "Garden.mp4"))
    assert library.index(conn, str(videos), lambda: DAY) == 0
    assert library.index(conn, str(videos / "Holidays"), lambda: DAY) == 0
    assert len(paths_in(conn)) == 3


def test_the_reader_forgets_nothing_it_cant_reach(
    conn: sqlite3.Connection, videos: Path, tmp_path: Path
):
    """Videos to be read (again, after an update that reads more of them) whose folder isn't
    there now wait for it: they aren't taken for deleted."""
    with conn:
        conn.execute("UPDATE files SET facts = NULL")
    videos.rename(tmp_path / "Elsewhere")

    assert library.read_one(conn, Programs(("ffmpeg",), ("ffprobe",)), DAY) is False

    assert len(paths_in(conn)) == 3


def test_the_reader_forgets_nothing_on_a_drive_that_isnt_connected(
    conn: sqlite3.Connection, videos: Path, monkeypatch: pytest.MonkeyPatch
):
    with conn:
        conn.execute("UPDATE files SET facts = NULL")
    for name in ("Concert 2018.mkv", "Holidays/Beach.mkv", "Garden.mp4"):
        (videos / name).unlink()  # as a drive that went: nothing under its letter

    def not_there(_path: str) -> bool:
        return False

    monkeypatch.setattr(library, "connected", not_there)

    assert library.read_one(conn, Programs(("ffmpeg",), ("ffprobe",)), DAY) is False

    assert len(paths_in(conn)) == 3


def test_a_video_whose_place_went_as_it_was_read_is_kept(
    conn: sqlite3.Connection, videos: Path, tmp_path: Path
):
    """The reader asks which places are there once for a while of reading (an unplugged share
    can take a while to answer). What it knew can be a moment old: a video that can't be read
    is forgotten only if its place is there as it's dropped."""
    with conn:
        conn.execute("UPDATE files SET facts = NULL")
    videos.rename(tmp_path / "Elsewhere")

    def a_moment_ago(_path: str) -> bool:
        return True

    read = library.read_one(conn, Programs(("ffmpeg",), ("ffprobe",)), DAY, is_there=a_moment_ago)

    assert read is False  # nothing more can be read till the places are asked after again
    assert len(paths_in(conn)) == 3


def test_a_video_deleted_before_it_was_read_is_forgotten(conn: sqlite3.Connection, videos: Path):
    with conn:
        conn.execute("UPDATE files SET facts = NULL")
    (videos / "Concert 2018.mkv").unlink()
    (videos / "Garden.mp4").unlink()
    (videos / "Holidays" / "Beach.mkv").unlink()

    assert library.read_one(conn, Programs(("ffmpeg",), ("ffprobe",)), DAY) is True

    assert len(paths_in(conn)) == 2  # the one whose turn it was


def test_a_folder_that_is_gone_takes_its_videos_with_it(conn: sqlite3.Connection, videos: Path):
    (videos / "Holidays" / "Beach.mkv").unlink()
    (videos / "Holidays").rmdir()

    assert library.index(conn, str(videos / "Holidays"), lambda: DAY) == 1
    assert paths_in(conn) == ["Concert 2018.mkv", "Garden.mp4"]


def test_the_reader_tells_of_what_it_found(
    conn: sqlite3.Connection, videos: Path, paths: DataPaths
):
    told = threading.Event()
    count: list[int] = []

    def on_change() -> None:
        count.append(1)
        told.set()

    reader = library.Reader(paths, lambda: None, now=lambda: DAY + timedelta(hours=1),
                            on_change=on_change)  # fmt: skip
    reader.start()
    try:
        assert reader.wait(10)
        assert count == []  # the sources are as they were: nothing to tell

        (videos / "Hike.mkv").write_bytes(b"\0" * MB)
        reader.ask(str(videos))
        assert told.wait(10)
        assert reader.wait(10)
    finally:
        reader.stop()
    assert count == [1]
    assert "Hike.mkv" in paths_in(conn)


def test_the_reader_reads_on_when_telling_of_it_fails(
    conn: sqlite3.Connection, videos: Path, paths: DataPaths
):
    def on_change() -> None:
        raise RuntimeError("the jobs' records are busy")

    reader = library.Reader(paths, lambda: None, now=lambda: DAY, on_change=on_change)
    reader.start()
    try:
        (videos / "Hike.mkv").write_bytes(b"\0" * MB)
        reader.ask(str(videos))
        assert reader.wait(10)
    finally:
        reader.stop()
    assert "Hike.mkv" in paths_in(conn)
