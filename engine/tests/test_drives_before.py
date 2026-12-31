"""What Tatami 0.5.3 and before recorded doesn't say which drive it's on, only a letter. Each folder
finds its drive once, by the videos read there, and another disk is never taken for it
(tatami/drives.py, `learn`)."""

import os
import sqlite3
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from tatami import drives, hardware, jobs, library, quarantine
from tatami.config import DataPaths
from tatami.core.hardware import GIB
from tatami.ffmpeg import Programs
from tatami.hardware import Facts as PcFacts
from tatami.places import QUARANTINE
from tests.core.reports import audio, report, video
from tests.working import (
    CHECKED,
    DAY,
    FILMS,
    LIBRARY,
    NAMES,
    NVIDIA,
    OTHER,
    SERIES,
    Letters,
    Stand,
    before_volumes,
    job_state,
    shrunk,
    videos_on,
)

AFTER = DAY + timedelta(days=2)  # once Tatami keeps volumes


@pytest.fixture(autouse=True)
def ffprobe(monkeypatch: pytest.MonkeyPatch, conn: sqlite3.Connection) -> None:
    """ffprobe reads every made-up video alike."""
    found = report(video(), audio(1))

    def reads(*_: object) -> dict[str, Any]:
        return found

    monkeypatch.setattr("tatami.probe.report", reads)
    hardware.keep(conn, PcFacts((NVIDIA,), "Intel Core i5-9600K", 6, 24 * GIB), CHECKED)


@pytest.fixture
def folder(letters: Letters, conn: sqlite3.Connection) -> Path:
    """The library as 0.5.3 left it: on E:, a video of it shrunk, its folder read and ticked."""
    folder = videos_on(letters.plug("E", LIBRARY))
    library.add_sources(conn, [str(folder)], DAY)
    _read(conn, DAY)
    library.tick_all(conn)
    shrunk(conn, letters, folder / "Garden.mp4")
    before_volumes(conn)
    return folder


def _read(conn: sqlite3.Connection, moment: datetime) -> bool:
    """What the reader does: the drives looked for, then each folder looked at, and each new
    video read. Whether anything went along with a drive."""
    moved = drives.look(conn)
    for root in library.roots(conn):
        library.index(conn, root, lambda: moment)
    while library.read_one(conn, Programs((), ()), moment):
        pass
    return moved


def _volumes(conn: sqlite3.Connection) -> list[tuple[str, str | None]]:
    """Each folder on the list: its letter, and the volume it's known by."""
    return [(Path(each.path).parts[-2], each.volume) for each in library.sources(conn)]


def _kept(top: Path) -> list[str]:
    return [each.name for each in (top / QUARANTINE).rglob("*") if each.is_file()]


def test_a_folder_learns_its_drive_where_it_was(conn: sqlite3.Connection, folder: Path):
    assert drives.look(conn) is True
    assert drives.look(conn) is False  # once

    assert library.sources(conn) == [library.Source(str(folder), LIBRARY)]
    assert conn.execute("SELECT volume FROM swaps").fetchone()[0] == LIBRARY


def test_a_folder_finds_its_drive_under_another_letter(
    conn: sqlite3.Connection, folder: Path, letters: Letters
):
    letters.unplug("E")
    assert drives.look(conn) is False  # it isn't connected: looked for again the next time
    assert library.sources(conn) == [library.Source(str(folder), None)]
    letters.plug("E", OTHER)
    top = letters.plug("M", LIBRARY)

    assert drives.look(conn) is True

    assert library.sources(conn) == [library.Source(str(top / "Videos"), LIBRARY)]
    row = conn.execute("SELECT quarantine, volume FROM swaps").fetchone()
    assert Path(row["quarantine"]).is_file()
    assert row["volume"] == LIBRARY


def test_a_folder_an_older_tatami_took_for_emptied_is_found_by_what_was_read_there(
    conn: sqlite3.Connection, folder: Path, letters: Letters
):
    """Up to 0.5.1, another drive with its letter had its videos taken for deleted."""
    with conn:
        conn.execute("DELETE FROM files")
    letters.unplug("E")
    top = letters.plug("M", LIBRARY)

    assert drives.look(conn) is True

    assert library.sources(conn) == [library.Source(str(top / "Videos"), LIBRARY)]
    del folder


@pytest.mark.parametrize("letter", ["E", "M"], ids=["its letter", "another"])
def test_a_folder_most_of_whose_videos_went_long_ago_finds_its_drive(
    conn: sqlite3.Connection, folder: Path, letters: Letters, letter: str
):
    """What was read is kept when a video goes, so a well used folder has far more of those than
    videos: the ones it had when it was last looked at count."""
    for number in range(12):
        (folder / f"Trip {number}.mkv").write_bytes(b"\0" * (number + 1))
    _read(conn, DAY)
    for number in range(12):
        (folder / f"Trip {number}.mkv").unlink()
    _read(conn, DAY)
    before_volumes(conn)
    letters.unplug("E")
    top = letters.plug(letter, LIBRARY)

    drives.look(conn)

    assert library.sources(conn) == [library.Source(str(top / "Videos"), LIBRARY)]
    assert conn.execute("SELECT COUNT(*) FROM read_before").fetchone()[0] == 0  # it's done with


def test_a_folder_with_none_of_its_videos_where_they_were_goes_by_its_letter(
    conn: sqlite3.Connection, folder: Path
):
    """Another disk with its letter would look the same. Added again, it's known."""
    (folder / "By year" / "Holidays").mkdir(parents=True)
    for name in NAMES:
        (folder / name).rename(folder / "By year" / name)

    for _ in range(2):
        _read(conn, AFTER)
        assert _volumes(conn) == [("E", None)]
    assert len(library.Snapshot(conn).ticked()) == 2  # and the one shrunk

    library.remove_source(conn, str(folder))
    library.add_sources(conn, [str(folder)], AFTER)
    assert _volumes(conn) == [("E", LIBRARY)]


@pytest.mark.parametrize("whole", [True, False], ids=["the whole drive", "a folder on it"])
@pytest.mark.parametrize("holds", ["nothing", "videos of its own", "some of the same"])
def test_another_disk_with_its_letter_isnt_taken_for_it(
    conn: sqlite3.Connection, folder: Path, letters: Letters, whole: bool, holds: str
):
    """Tatami's first start since the update finds the library away and a stick with its letter.
    By the letter alone, as before, till the library is there again: then it's known, and its
    originals are cleared out on their day."""
    if whole:
        library.add_sources(conn, [str(folder.parent)], DAY)
        _read(conn, DAY)
        before_volumes(conn)
    for number in range(20):  # a library, not three videos
        (folder / f"Trip {number}.mkv").write_bytes(b"\0" * (number + 1))
    _read(conn, DAY)
    before_volumes(conn)
    same = (folder / "Trip 7.mkv").stat()
    letters.unplug("E")
    stick = letters.plug("E", OTHER)
    if holds != "nothing":
        videos = videos_on(stick, first=9)
        if holds == "some of the same":
            (videos / "Trip 7.mkv").write_bytes(b"\0" * same.st_size)
            os.utime(videos / "Trip 7.mkv", ns=(same.st_atime_ns, same.st_mtime_ns))

    for _ in range(3):
        _read(conn, AFTER)
        assert [volume for _, volume in _volumes(conn)] == [None]

    letters.unplug("E")
    top = letters.plug("E", LIBRARY)
    for _ in range(2):
        _read(conn, AFTER)
    assert [volume for _, volume in _volumes(conn)] == [LIBRARY]
    assert _kept(top) == ["Garden.mp4"]
    assert quarantine.clear_out(conn, DAY + timedelta(days=8), connected=letters.connected) == 1
    assert _kept(top) == []


@pytest.mark.parametrize("known", [True, False], ids=["since the update", "not yet"])
def test_a_job_from_before_keeps_to_its_drive_though_its_folder_leaves_the_list(
    conn: sqlite3.Connection,
    paths: DataPaths,
    folder: Path,
    letters: Letters,
    stand: Stand,
    known: bool,
):
    """As Shrink says to, for another drive's folder to be added there, with nothing ticked."""
    worker = jobs.Jobs(
        paths, lambda: Programs(("ffmpeg",), ("ffprobe",)), now=lambda: DAY, shrinker=stand,
        places=letters.places(), connected=letters.connected,
    )  # fmt: skip
    if known:
        drives.look(conn)
    job_id = worker.add(conn, "now")
    if known:  # as 0.5.3 made it, before the update
        with conn:
            conn.execute("UPDATE jobs SET sources = NULL")
    drives.look(conn)
    letters.unplug("E")
    other = videos_on(letters.plug("E", OTHER), first=9)
    library.remove_source(conn, str(folder))
    library.add_sources(conn, [str(other)], AFTER)
    _read(conn, AFTER)

    worker.start()
    try:
        assert worker.wait(10)
        assert stand.order == []
        letters.unplug("E")
        letters.plug("M", LIBRARY)
        worker.wake()
        assert worker.wait(10)
    finally:
        worker.stop()

    assert job_state(conn, job_id) == "done"
    assert sorted(stand.order) == ["Beach.mkv", "Concert 2018.mkv"]


def test_a_backup_isnt_taken_for_the_drive_that_isnt_connected(
    conn: sqlite3.Connection, folder: Path, letters: Letters
):
    """It has the same videos at the same paths, but Tatami has never worked on it."""
    _copy_to(letters.plug("F", OTHER), folder)
    letters.unplug("E")

    assert drives.look(conn) is False

    assert library.sources(conn) == [library.Source(str(folder), None)]


def test_a_backup_with_its_letter_isnt_taken_for_the_drive_that_has_another(
    conn: sqlite3.Connection, folder: Path, letters: Letters
):
    letters.unplug("E")
    top = letters.plug("M", LIBRARY)
    _copy_to(letters.plug("E", OTHER), top / "Videos")

    assert drives.look(conn) is True

    assert library.sources(conn) == [library.Source(str(top / "Videos"), LIBRARY)]
    del folder


def test_a_backup_with_its_letter_isnt_taken_for_the_drive_that_isnt_connected(
    conn: sqlite3.Connection, folder: Path, letters: Letters
):
    """One dock, say, and two disks used in it in turn. The library's originals tell them apart:
    a backup has none in its quarantine, and the one with them isn't here."""
    _copy_to(letters.plug("F", OTHER), folder)
    letters.unplug("E")
    letters.unplug("F")
    letters.plug("E", OTHER)

    for _ in range(3):
        _read(conn, AFTER)
        assert _volumes(conn) == [("E", None)]

    letters.unplug("E")
    top = letters.plug("E", LIBRARY)
    for _ in range(2):
        _read(conn, AFTER)
    assert _volumes(conn) == [("E", LIBRARY)]
    assert quarantine.clear_out(conn, DAY + timedelta(days=8), connected=letters.connected) == 1
    assert _kept(top) == []


def _copy_to(top: Path, videos: Path) -> None:
    """A copy of the videos on another disk, at the same paths and with their times."""
    copied = videos_on(top)
    for name in NAMES:
        (copied / name).write_bytes((videos / name).read_bytes())
        stat = (videos / name).stat()
        os.utime(copied / name, ns=(stat.st_atime_ns, stat.st_mtime_ns))


def test_two_drives_with_a_folder_alike_are_never_mixed(
    conn: sqlite3.Connection, folder: Path, letters: Letters
):
    """The library has the letter another of the owner's drives had, and that one's away."""
    phone = videos_on(letters.plug("M", OTHER), first=20)
    library.add_sources(conn, [str(phone)], DAY)
    _read(conn, DAY)
    shrunk(conn, letters, phone / "Concert 2018.mkv")
    before_volumes(conn)
    letters.unplug("E")
    letters.unplug("M")
    top = letters.plug("M", LIBRARY)

    _read(conn, AFTER)

    assert library.roots(conn) == [str(folder), str(phone)]  # a path can only be one of them
    assert library.ticked_paths(conn) == {str(folder)}

    letters.plug("F", OTHER)  # both here: each by its own videos
    for _ in range(2):
        _read(conn, AFTER)

    assert _volumes(conn) == [("M", LIBRARY), ("F", OTHER)]
    assert quarantine.clear_out(conn, DAY + timedelta(days=8), connected=letters.connected) == 2
    assert _kept(top) == []


@pytest.mark.parametrize("again", [True, False], ids=["added again since", "off the list"])
def test_an_original_kept_finds_its_drive_by_itself(
    conn: sqlite3.Connection, folder: Path, letters: Letters, again: bool
):
    """Its folder was taken off the list: nothing else says which drive it's on."""
    library.remove_source(conn, str(folder))
    if again:
        library.add_sources(conn, [str(folder)], AFTER)
    drives.look(conn)
    letters.unplug("E")
    top = letters.plug("M", LIBRARY)
    letters.plug("E", OTHER)
    drives.look(conn)

    row = conn.execute("SELECT quarantine, volume FROM swaps").fetchone()

    assert Path(row["quarantine"]).is_relative_to(top)
    assert row["volume"] == LIBRARY
    assert quarantine.clear_out(conn, DAY + timedelta(days=8), connected=letters.connected) == 1
    assert _kept(top) == []


def test_an_original_kept_is_found_under_another_letter(
    conn: sqlite3.Connection, folder: Path, letters: Letters
):
    library.remove_source(conn, str(folder))
    letters.unplug("E")
    top = letters.plug("M", LIBRARY)

    assert drives.look(conn) is True

    row = conn.execute("SELECT quarantine, volume FROM swaps").fetchone()
    assert Path(row["quarantine"]).is_relative_to(top)
    assert row["volume"] == LIBRARY


def test_another_share_with_its_letter_isnt_taken_for_it(
    conn: sqlite3.Connection, letters: Letters
):
    films = videos_on(letters.plug("M", FILMS))
    library.add_sources(conn, [str(films)], DAY)
    _read(conn, DAY)
    before_volumes(conn)
    letters.unplug("M")
    videos_on(letters.plug("M", SERIES), first=9)
    for _ in range(2):
        _read(conn, AFTER)
        assert _volumes(conn) == [("M", None)]

    letters.unplug("M")
    letters.plug("M", FILMS)
    letters.plug("N", SERIES)
    _read(conn, AFTER)

    assert _volumes(conn) == [("M", FILMS)]


def test_a_share_thats_off_is_asked_after_once_a_look(
    conn: sqlite3.Connection, letters: Letters, monkeypatch: pytest.MonkeyPatch, client: TestClient
):
    """It can take Windows many seconds to say it isn't there, each time it's asked."""
    top = letters.plug("Z", FILMS)
    library.add_sources(conn, [str(videos_on(top))], DAY)
    _read(conn, DAY)
    chosen = {**client.get("/choices").json(), "to": "folder", "folder": str(top / "Small")}
    client.put("/choices", json=chosen)
    with conn:
        conn.execute("UPDATE settings SET value = json_set(value, '$.volume', NULL) "
                     "WHERE key = 'choices'")  # fmt: skip
    before_volumes(conn)
    asked: list[str] = []

    def off(path: str) -> bool:
        asked.append(path)
        return not Path(path).is_relative_to(top)

    monkeypatch.setattr("tatami.library.connected", off)
    (top / "Videos").rename(top / "off")  # nothing on it answers, though its letter is there

    drives.learn(conn)

    assert len(asked) == 1
    assert library.sources(conn) == [library.Source(str(top / "Videos"), None)]


def test_a_choice_made_as_the_folder_copies_go_to_learns_its_drive_isnt_lost(
    conn: sqlite3.Connection, letters: Letters, client: TestClient, monkeypatch: pytest.MonkeyPatch
):
    target = letters.plug("G", OTHER) / "Small"
    target.mkdir()
    client.put("/choices", json={"to": "folder", "folder": str(target)})
    with conn:
        conn.execute("UPDATE settings SET value = json_set(value, '$.volume', NULL) "
                     "WHERE key = 'choices'")  # fmt: skip
    is_dir = Path.is_dir

    def spins_up(path: Path, **named: bool) -> bool:
        if path == target:  # the owner makes a choice while the drive is waited for
            client.put("/choices", json={"quality": "closer"})
        return is_dir(path, **named)

    monkeypatch.setattr(Path, "is_dir", spins_up)

    drives.learn(conn)

    kept = library.choices(conn)
    assert (kept.quality, kept.folder, kept.volume) == ("closer", str(target), OTHER)
