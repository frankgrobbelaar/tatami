"""A drive is known by its volume, not its letter: what's recorded of it goes along when Windows
gives it another one, and another drive with its letter isn't taken for it (tatami/drives.py)."""

import json
import re
import shutil
import sqlite3
import threading
import time
from collections.abc import Callable, Iterator, Sequence
from contextlib import closing
from dataclasses import replace
from datetime import timedelta
from pathlib import Path, PurePath
from typing import Any, Literal, cast

import pytest
from fastapi.testclient import TestClient

from tatami import db, drives, hardware, jobs, library, probe, quarantine, swap
from tatami.care import Care
from tatami.config import DataPaths
from tatami.core.decide import LeftAlone, copy_differs, gone
from tatami.core.hardware import GIB
from tatami.core.letters import Move
from tatami.ffmpeg import Programs, Stopped
from tatami.hardware import Facts as PcFacts
from tatami.places import QUARANTINE, PlaceError, Places
from tatami.planning import in_reach
from tatami.shrink import Choice, Outcome, ShrinkError
from tests.core.reports import audio, report, video
from tests.working import (
    CHECKED,
    DAY,
    FOUND,
    LIBRARY,
    MB,
    NAMES,
    NVIDIA,
    OTHER,
    Clock,
    Letters,
    Stand,
    a_job_of,
    before_volumes,
    job_state,
    names,
    read,
    shrunk,
    states,
    videos_on,
)


@pytest.fixture
def folder(letters: Letters, conn: sqlite3.Connection) -> Path:
    """The library, on E: three made-up videos under a folder added there, read and ticked."""
    folder = videos_on(letters.plug("E", LIBRARY))
    hardware.keep(conn, PcFacts((NVIDIA,), "Intel Core i5-9600K", 6, 24 * GIB), CHECKED)
    library.add_sources(conn, [str(folder)], DAY)
    library.index(conn, str(folder), lambda: FOUND)
    read(conn)
    library.tick_all(conn)
    return folder


@pytest.fixture
def worker(paths: DataPaths, letters: Letters, stand: Stand) -> Iterator[tuple[jobs.Jobs, Clock]]:
    clock = Clock(DAY)
    found = jobs.Jobs(
        paths, lambda: Programs(("ffmpeg",), ("ffprobe",)), now=clock, shrinker=stand,
        places=letters.places(), connected=letters.connected,
    )  # fmt: skip
    yield found, clock
    found.stop()


@pytest.fixture
def reader(client: TestClient) -> Iterator[library.Reader]:
    """The app's own reader, at work as it is while Tatami runs."""
    found = cast("library.Reader", client.app.state.reader)  # type: ignore[attr-defined]
    found.start()
    assert found.wait(10)
    yield found
    found.stop()


def _all_text(conn: sqlite3.Connection) -> str:
    """Everything recorded, as text."""
    tables = [row[0] for row in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")]
    rows = [tuple(row) for name in tables for row in conn.execute(f"SELECT * FROM {name}")]  # noqa: S608
    text = "\n".join(str(each) for each in rows).casefold()
    return re.sub(r"\\+", lambda _: "\\", text)  # as written in JSON too


def _roomy(_drive: str) -> tuple[int, int]:
    """The size and the room of whatever has a letter."""
    return 4000 * GIB, 2000 * GIB


def _known(conn: sqlite3.Connection) -> list[str]:
    return [row["path"] for row in conn.execute("SELECT path FROM files ORDER BY path")]


def _files_of(conn: sqlite3.Connection, job_id: int) -> list[tuple[object, ...]]:
    """A job's videos as they wait in it: each one's path, size and estimates."""
    rows = conn.execute(
        "SELECT path, state, bytes_before, steps FROM job_files WHERE job_id = ? ORDER BY id",
        (job_id,),
    )
    return [tuple(row) for row in rows]


def test_all_thats_recorded_goes_along_when_a_drive_has_another_letter(
    conn: sqlite3.Connection, folder: Path, letters: Letters, worker: tuple[jobs.Jobs, Clock]
):
    library.keep_choices(
        conn,
        replace(library.choices(conn), to="folder", folder=str(folder.parent / "Small"),
                volume=LIBRARY),
    )  # fmt: skip
    job_id = worker[0].add(conn, "tonight")
    done = shrunk(conn, letters, folder / "Garden.mp4")
    before = _all_text(conn)
    letters.unplug("E")
    top = letters.plug("M", LIBRARY)

    assert drives.follow(conn) is True

    now = _all_text(conn)
    old, new = (str(each).casefold() for each in (folder.parent, top))
    assert old not in now
    assert before.replace(old, new) == now  # and nothing else changed
    assert library.roots(conn) == [str(top / "Videos")]
    assert library.choices(conn).folder == str(top / "Small")
    assert len(names(conn, job_id)) == 3
    assert swap.latest(conn, top / "Videos" / "Garden.mp4") is not None
    assert done.quarantine is not None
    assert drives.follow(conn) is False  # it went once


def test_drives_that_swapped_letters_each_keep_their_own(
    conn: sqlite3.Connection, folder: Path, letters: Letters
):
    del folder
    phone = letters.plug("F", OTHER) / "Videos"
    phone.mkdir()
    (phone / "Garden.mp4").write_bytes(b"\0" * 9 * MB)
    library.add_sources(conn, [str(phone)], DAY)
    library.index(conn, str(phone), lambda: FOUND)
    letters.unplug("E")
    letters.unplug("F")
    now_f, now_e = letters.plug("F", LIBRARY), letters.plug("E", OTHER)

    assert drives.follow(conn) is True

    assert library.roots(conn) == [str(now_f / "Videos"), str(now_e / "Videos")]
    sizes = {
        row["path"]: row["size"] // MB
        for row in conn.execute("SELECT path, size FROM files WHERE path LIKE '%Garden.mp4'")
    }
    assert sizes == {
        str(now_f / "Videos" / "Garden.mp4"): 3,
        str(now_e / "Videos" / "Garden.mp4"): 9,
    }
    assert library.index(conn, str(now_f / "Videos"), lambda: DAY) == 0  # as it's known
    assert library.index(conn, str(now_e / "Videos"), lambda: DAY) == 0


def test_another_drive_with_its_letter_isnt_taken_for_it(
    conn: sqlite3.Connection, folder: Path, letters: Letters
):
    """Even one with the same folder: it may be a backup, or another collection altogether."""
    letters.unplug("E")
    other = letters.plug("E", OTHER) / "Videos"
    other.mkdir()
    (other / "Garden.mp4").write_bytes(b"\0" * 9 * MB)

    assert drives.look(conn) is False
    reach = library.Reach(library.sources(conn))
    assert reach.drive(str(folder)) is True
    assert reach.another(str(folder)) is True
    assert reach.missing(str(folder / "Garden.mp4")) == str(folder)
    assert library.index(conn, str(folder), lambda: DAY) == 0  # nothing's dropped, or read there
    assert len(_known(conn)) == 3


def test_a_drive_that_isnt_connected_keeps_its_letter(
    conn: sqlite3.Connection, folder: Path, letters: Letters
):
    letters.unplug("E")

    assert drives.look(conn) is False
    assert library.roots(conn) == [str(folder)]


def test_a_job_carries_on_when_its_drive_comes_back_under_another_letter(
    conn: sqlite3.Connection,
    folder: Path,
    letters: Letters,
    worker: tuple[jobs.Jobs, Clock],
    stand: Stand,
):
    found, _clock = worker
    job_id = found.add(conn, "now")
    letters.unplug("E")
    found.start()
    assert found.wait(10)
    row = conn.execute("SELECT waiting_for FROM jobs").fetchone()
    assert row["waiting_for"] == "E: to be connected"

    letters.plug("E", OTHER)  # another drive has its letter meanwhile
    found.wake()
    assert found.wait(10)
    row = conn.execute("SELECT waiting_for FROM jobs").fetchone()
    assert row["waiting_for"] == f"{folder} to be there"
    assert stand.order == []

    top = letters.plug("M", LIBRARY)
    found.wake()
    assert found.wait(10)

    assert job_state(conn, job_id) == "done"
    assert sorted(stand.order) == ["Beach.mkv", "Concert 2018.mkv", "Garden.mp4"]
    row = conn.execute("SELECT title, waited_on FROM jobs").fetchone()
    assert row["title"] == str(top / "Videos")


def test_a_folder_added_anew_under_the_new_letter_is_the_one_that_was(
    conn: sqlite3.Connection, folder: Path, letters: Letters, worker: tuple[jobs.Jobs, Clock]
):
    """As 0.5.2 asked for when a letter changed: its folder is on the list twice, once under each
    letter. It's one folder: what's known of it comes together, and the ticks hold."""
    job_id = worker[0].add(conn, "tonight")
    letters.unplug("E")
    now = letters.plug("M", LIBRARY) / "Videos"
    library.add_sources(conn, [str(now)], DAY)
    library.index(conn, str(now), lambda: DAY)
    read(conn)
    library.keep_ticks(conn, library.ticked_paths(conn) | {str(now / "Garden.mp4")})
    assert len(library.roots(conn)) == 2

    assert drives.follow(conn) is True

    assert library.roots(conn) == [str(now)]
    assert _known(conn) == sorted(str(now / Path(name)) for name in NAMES)
    assert library.ticked_paths(conn) == {str(now)}
    assert len(names(conn, job_id)) == 3
    del folder


@pytest.mark.parametrize("volumes", ["kept", "not kept yet"])
def test_a_folder_added_under_two_letters_comes_together_under_a_third(
    conn: sqlite3.Connection,
    folder: Path,
    letters: Letters,
    worker: tuple[jobs.Jobs, Clock],
    volumes: str,
):
    """As 0.5.2 asked for when a letter changed, and then it changed again: both are old now."""
    (folder.parent / QUARANTINE).mkdir()  # Tatami has worked on it
    letters.unplug("E")
    then = letters.plug("F", LIBRARY) / "Videos"
    library.add_sources(conn, [str(then)], DAY)
    library.index(conn, str(then), lambda: FOUND)
    read(conn)
    library.tick_all(conn)
    with conn:  # read under both, under F: last
        for at, top in enumerate((folder, then)):
            conn.execute(
                "INSERT INTO videos (path, size, modified, probe, read_at) "
                "SELECT path, size, modified, '{}', ? FROM files WHERE path LIKE ?",
                (f"2026-12-2{at}", f"{top}%"),
            )
        conn.execute(
            "UPDATE files SET video_id = (SELECT id FROM videos WHERE videos.path = files.path)"
        )
    job_id = worker[0].add(conn, "tonight")
    if volumes == "not kept yet":
        before_volumes(conn)
    letters.unplug("F")
    now = letters.plug("M", LIBRARY) / "Videos"

    assert drives.look(conn) is True

    paths = sorted(str(now / Path(name)) for name in NAMES)
    assert library.roots(conn) == [str(now)]
    assert library.ticked_paths(conn) == {str(now)}
    assert _known(conn) == paths
    videos = conn.execute("SELECT path, read_at FROM videos ORDER BY path").fetchall()
    assert [tuple(row) for row in videos] == [(path, "2026-12-21") for path in paths]
    assert conn.execute("SELECT COUNT(video_id), COUNT(facts) FROM files").fetchone()[:] == (3, 3)
    assert sorted(names(conn, job_id)) == ["Beach.mkv", "Concert 2018.mkv", "Garden.mp4"]
    if volumes == "kept":
        assert conn.execute("SELECT title FROM jobs").fetchone()[0] == str(now)


def test_a_problem_as_all_goes_along_leaves_it_all_as_it_was(
    conn: sqlite3.Connection,
    folder: Path,
    letters: Letters,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
):
    """The engine asks as it starts: whatever goes wrong here, it starts, and the drive waits."""

    def fails(*_: object) -> None:
        raise sqlite3.IntegrityError("made up")

    before = _all_text(conn)
    letters.unplug("E")
    letters.plug("M", LIBRARY)
    monkeypatch.setattr(drives, "_move_jobs", fails)

    assert drives.follow(conn) is False

    assert _all_text(conn) == before
    assert "couldn't go along" in caplog.text
    del folder


def test_a_drive_stays_as_recorded_where_another_known_drives_folder_was(
    conn: sqlite3.Connection, folder: Path, letters: Letters
):
    """Two drives of the owner's, each with a Videos folder, and one takes the other's letter
    while that's away: a path can only be one of them, so it waits rather than mix the two."""
    phone = letters.plug("F", OTHER) / "Videos"
    phone.mkdir()
    library.add_sources(conn, [str(phone)], DAY)
    letters.unplug("E")
    letters.unplug("F")
    letters.plug("E", OTHER)

    assert drives.follow(conn) is False

    assert library.roots(conn) == [str(folder), str(phone)]


def test_a_drive_held_back_holds_back_the_next(
    conn: sqlite3.Connection, folder: Path, letters: Letters
):
    """Three drives with a folder alike: the library's letter is free for no one while the drive
    that has it now can't leave its own, as a third's folder was there and that one's away."""
    phone = videos_on(letters.plug("M", OTHER), first=12)
    third = videos_on(letters.plug("F", "9C0D-1E2F"), first=22)
    library.add_sources(conn, [str(phone), str(third)], DAY)
    for letter in "EMF":
        letters.unplug(letter)
    letters.plug("M", LIBRARY)
    letters.plug("F", OTHER)

    assert drives.follow(conn) is False
    assert library.roots(conn) == [str(folder), str(phone), str(third)]

    last = letters.plug("G", "9C0D-1E2F") / "Videos"
    assert drives.follow(conn) is True
    assert library.sources(conn) == [
        library.Source(str(phone), LIBRARY),
        library.Source(str(third), OTHER),
        library.Source(str(last), "9C0D-1E2F"),
    ]


@pytest.mark.parametrize("asked", ["a folder added", "a video unticked", "a choice made"])
def test_whats_asked_as_a_drive_goes_along_isnt_lost(
    conn: sqlite3.Connection,
    paths: DataPaths,
    folder: Path,
    letters: Letters,
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
    asked: str,
):
    """The owner asks for it on Shrink in the very moment all that's recorded is moved."""
    phone = letters.plug("F", OTHER)
    letters.unplug("E")
    top = letters.plug("M", LIBRARY)
    ask: dict[str, Callable[[], object]] = {
        "a folder added": lambda: client.post("/sources", json={"paths": [str(phone)]}),
        "a video unticked": lambda: client.post("/ticks/none"),
        "a choice made": lambda: client.put("/choices", json={"quality": "closer"}),
    }
    threads: list[threading.Thread] = []
    moves = drives._move_ticks  # pyright: ignore[reportPrivateUsage]

    def meanwhile(conn_: sqlite3.Connection, found: Sequence[Move]) -> None:
        threads.append(threading.Thread(target=ask[asked]))
        threads[0].start()
        time.sleep(0.2)  # it has read what's recorded, and waits to write by it
        moves(conn_, found)

    monkeypatch.setattr(drives, "_move_ticks", meanwhile)
    assert drives.follow(conn) is True
    threads[0].join(10)

    here = str(top / "Videos")
    assert library.roots(conn) == [here, *([str(phone)] if asked == "a folder added" else [])]
    ticked = set[str]() if asked == "a video unticked" else {here}
    assert library.ticked_paths(conn) == ticked
    if asked == "a choice made":
        assert library.choices(conn).quality == "closer"
    del folder, paths


def test_a_video_unticked_as_a_drive_goes_along_leaves_the_others_ticked(
    conn: sqlite3.Connection,
    paths: DataPaths,
    folder: Path,
    letters: Letters,
    monkeypatch: pytest.MonkeyPatch,
):
    """Shrink's ticks are worked out from those there are, and then kept in their place."""
    phone = videos_on(letters.plug("F", OTHER), first=12)
    library.add_sources(conn, [str(phone)], DAY)
    library.index(conn, str(phone), lambda: FOUND)
    read(conn)
    library.tick_all(conn)
    letters.unplug("E")
    top = letters.plug("M", LIBRARY)
    followed: list[threading.Thread] = []
    keep = library.keep_ticks

    def follows() -> None:
        with closing(db.connect(paths.database)) as own:
            drives.follow(own)

    def meanwhile(conn_: sqlite3.Connection, found: frozenset[str]) -> None:
        followed.append(threading.Thread(target=follows))
        followed[0].start()
        time.sleep(0.2)
        keep(conn_, found)

    monkeypatch.setattr(library, "keep_ticks", meanwhile)

    library.set_tick(conn, str(phone / "Garden.mp4"), False)
    followed[0].join(10)

    assert library.ticked_paths(conn) == {
        str(top / "Videos"), str(phone / "Concert 2018.mkv"), str(phone / "Holidays"),
    }  # fmt: skip
    del folder


def test_a_folder_isnt_added_where_an_absent_drives_was(
    conn: sqlite3.Connection, folder: Path, letters: Letters, client: TestClient
):
    """Its videos would be taken for the other's. The owner is told why, and what to do."""
    letters.unplug("E")
    other = letters.plug("E", OTHER)
    (other / "Videos").mkdir()

    answer = client.post("/sources", json={"paths": [str(other / "Trips"), str(other / "Videos")]})

    assert answer.status_code == 409
    assert answer.json()["detail"] == (
        f"{folder} was added from another drive that was E: then. "
        "Take it off the list to add folders from the drive that's E: now."
    )
    assert library.roots(conn) == [str(folder)]  # none of them

    library.remove_source(conn, str(folder))
    assert client.post("/sources", json={"paths": [str(other / "Videos")]}).status_code == 200
    assert [each.volume for each in library.sources(conn)] == [OTHER]


def test_shrink_says_a_drive_isnt_connected_while_another_has_its_letter(
    folder: Path, letters: Letters, client: TestClient
):
    (root,) = client.get("/sources").json()["roots"]
    assert (root["path"], root["connected"], root["found"]) == (str(folder), True, True)

    letters.unplug("E")
    letters.plug("E", OTHER)

    (root,) = client.get("/sources").json()["roots"]
    assert (root["connected"], root["found"]) == (False, True)


def test_shrink_follows_a_drive_plugged_in_while_its_open(
    conn: sqlite3.Connection,
    folder: Path,
    letters: Letters,
    client: TestClient,
    reader: library.Reader,
    monkeypatch: pytest.MonkeyPatch,
):
    """It asks for the plan every few seconds. The owner connects the drive, as it says to, and
    it comes back under another letter: it's looked for there and then, not a minute later."""
    monkeypatch.setattr("tatami.api.shrink._disk", _roomy)
    target = letters.plug("G", OTHER) / "Small"
    library.keep_choices(
        conn, replace(library.choices(conn), to="folder", folder=str(target), volume=OTHER)
    )
    assert client.get("/plan").json()["away"] == []
    assert reader.wait(10)

    letters.unplug("E")
    letters.unplug("G")
    assert client.get("/plan").json()["away"] == [str(folder), str(target)]
    assert reader.wait(10)
    tops = letters.plug("M", LIBRARY), letters.plug("E", OTHER)
    assert client.get("/plan").json()["away"] == [str(folder), str(target)]
    assert reader.wait(10)

    plan = client.get("/plan").json()
    assert (plan["away"], plan["videos"], plan["problem"]) == ([], 3, None)
    assert library.roots(conn) == [str(tops[0] / "Videos")]
    assert client.get("/choices").json()["folder"] == str(tops[1] / "Small")


def test_shrink_open_wakes_no_drive_while_the_same_ones_are_there(
    folder: Path,
    letters: Letters,
    client: TestClient,
    reader: library.Reader,
    monkeypatch: pytest.MonkeyPatch,
):
    """The folders are read again as a drive comes or goes, and when Shrink is opened: not each
    time it asks what the ticks come to."""
    asked: list[bool] = []
    monkeypatch.setattr(reader, "ask", lambda: asked.append(True))

    client.get("/plan")
    assert asked == []
    letters.plug("G", OTHER)
    client.get("/plan")
    assert asked == [True]
    del folder


def test_an_original_kept_is_cleared_out_on_its_day_under_another_letter(
    conn: sqlite3.Connection, folder: Path, letters: Letters
):
    shrunk(conn, letters, folder / "Garden.mp4")
    letters.unplug("E")
    other = letters.plug("E", OTHER)
    later = DAY + timedelta(days=8)

    assert quarantine.clear_out(conn, later, connected=letters.connected) == 0
    assert conn.execute("SELECT state FROM swaps").fetchone()["state"] == "done"  # it waits

    top = letters.plug("M", LIBRARY)
    drives.look(conn)
    assert quarantine.clear_out(conn, later, connected=letters.connected) == 1

    assert conn.execute("SELECT state FROM swaps").fetchone()["state"] == "cleared"
    assert not any(each.is_file() for each in (top / QUARANTINE).rglob("*"))
    assert list(other.iterdir()) == []


def test_an_original_kept_is_put_back_under_another_letter(
    conn: sqlite3.Connection, folder: Path, letters: Letters
):
    done = shrunk(conn, letters, folder / "Garden.mp4")
    letters.unplug("E")
    top = letters.plug("M", LIBRARY)
    drives.look(conn)

    assert swap.put_back(conn, done.id, DAY).state == "put_back"

    assert (top / "Videos" / "Garden.mp4").stat().st_size == 3 * MB


def test_a_backup_read_while_the_library_is_away_isnt_the_library_moved(
    conn: sqlite3.Connection,
    folder: Path,
    letters: Letters,
    monkeypatch: pytest.MonkeyPatch,
):
    """It's read for itself: what was read and measured of the library's own stays with them."""
    asked: list[Path] = []

    def reads(_programs: Programs, path: Path) -> dict[str, Any]:
        asked.append(path)
        return report(video(), audio(1))

    monkeypatch.setattr("tatami.probe.report", reads)
    film = folder / "Garden.mp4"
    known, _ = probe.remembered(conn, Programs((), ()), film, DAY)
    backup = letters.plug("F", OTHER) / film.name
    shutil.copy2(film, backup)
    letters.unplug("E")

    found, _ = probe.remembered(conn, Programs((), ()), backup, DAY)

    assert found != known
    letters.plug("E", LIBRARY)
    assert probe.remembered(conn, Programs((), ()), film, DAY)[0] == known
    assert asked == [film, backup]  # each once


def test_a_drives_originals_dont_go_along_with_another_that_had_its_letter(
    conn: sqlite3.Connection, folder: Path, letters: Letters
):
    """Two drives used in turn as E:, each with a Videos folder: the first was taken off the list
    for the second's, as Tatami says to."""
    done = shrunk(conn, letters, folder / "Garden.mp4")
    letters.unplug("E")
    other = videos_on(letters.plug("E", OTHER), first=20)
    library.remove_source(conn, str(folder))
    library.add_sources(conn, [str(other)], DAY)
    letters.unplug("E")
    other = letters.plug("M", OTHER) / "Videos"
    assert drives.follow(conn) is True
    assert library.roots(conn) == [str(other)]

    top = letters.plug("G", LIBRARY)
    drives.follow(conn)

    assert swap.latest(conn, top / "Videos" / "Garden.mp4") is not None
    assert swap.put_back(conn, done.id, DAY).state == "put_back"
    assert (top / "Videos" / "Garden.mp4").stat().st_size == 3 * MB
    assert (other / "Garden.mp4").stat().st_size == 21 * MB  # the other's own


@pytest.fixture
def mirror(conn: sqlite3.Connection, folder: Path, letters: Letters) -> tuple[swap.Swap, Path]:
    """A video of the library's shrunk, and a disk that's a whole copy of the library (its
    quarantine too) with its letter, while the library is away. The swap, and the copy's top."""
    done = shrunk(conn, letters, folder / "Garden.mp4")
    top = letters.plug("F", OTHER)
    shutil.copytree(folder.parent, top, dirs_exist_ok=True)
    letters.unplug("E")
    letters.unplug("F")
    return done, letters.plug("E", OTHER)


def test_an_original_is_never_put_back_on_another_drive(
    conn: sqlite3.Connection, mirror: tuple[swap.Swap, Path], letters: Letters
):
    done, copied = mirror

    with pytest.raises(swap.SwapError, match="a drive that isn't connected"):
        swap.put_back(conn, done.id, DAY)

    assert (copied / "Videos" / "Garden.mp4").stat().st_size == MB  # as it was
    top = letters.plug("M", LIBRARY)
    drives.follow(conn)
    assert swap.put_back(conn, done.id, DAY).state == "put_back"
    assert (top / "Videos" / "Garden.mp4").stat().st_size == 3 * MB


def test_an_original_cleared_out_isnt_thought_kept_for_another_drives(
    conn: sqlite3.Connection, mirror: tuple[swap.Swap, Path], letters: Letters
):
    with conn:
        conn.execute("UPDATE swaps SET state = 'cleared', cleared_at = 'x'")

    quarantine.clear_out(conn, DAY + timedelta(days=9), connected=letters.connected)

    assert conn.execute("SELECT state FROM swaps").fetchone()["state"] == "cleared"
    assert any(each.is_file() for each in (mirror[1] / QUARANTINE).rglob("*"))  # never touched


@pytest.mark.parametrize("letter", ["E", "M"], ids=["its letter", "another"])
@pytest.mark.parametrize("copy", ["there", "lost"])
def test_a_swap_cut_short_is_settled_once_its_drive_is_back(
    conn: sqlite3.Connection,
    folder: Path,
    letters: Letters,
    worker: tuple[jobs.Jobs, Clock],
    stand: Stand,
    letter: str,
    copy: str,
):
    """The drive went between the original's going aside and the copy's coming in, and Tatami
    started without it: the video is at neither place till then, which isn't its being deleted."""
    found, _ = worker
    film = folder / "Garden.mp4"
    job_id = a_job_of(found, conn, folder, "now", "Garden.mp4", "Concert 2018.mkv")
    done = shrunk(conn, letters, film)
    if copy == "there":
        done.copy.parent.mkdir(exist_ok=True)
        film.rename(done.copy)
    else:
        film.unlink()
    with conn:
        conn.execute("UPDATE swaps SET state = 'moving', done_at = NULL")
        conn.execute(
            "UPDATE job_files SET state = 'swapping', started_at = ? WHERE path = ?",
            (DAY.isoformat(), str(film)),
        )
    letters.unplug("E")
    swap.recover(conn, DAY)
    found.start()
    assert found.wait(10)
    assert states(conn)["Garden.mp4"] == "waiting"

    top = letters.plug(letter, LIBRARY)
    found.wake()
    assert found.wait(10)

    assert job_state(conn, job_id) == "done"
    assert (top / "Videos" / "Garden.mp4").stat().st_size == (MB if copy == "there" else 3 * MB)
    assert ("Garden.mp4" in stand.order) == (copy == "lost")  # shrunk again, else done
    row = conn.execute(
        "SELECT state, bytes_after, swap_id FROM job_files WHERE path LIKE '%Garden.mp4'"
    ).fetchone()
    assert row["state"] == "done"
    if copy == "there":
        assert (row["bytes_after"], row["swap_id"]) == (MB, done.id)


@pytest.mark.parametrize("starts_again", [True, False])
def test_a_put_back_cut_short_shows_so_on_its_job_once_its_settled(
    conn: sqlite3.Connection,
    folder: Path,
    letters: Letters,
    worker: tuple[jobs.Jobs, Clock],
    starts_again: bool,
):
    found, _ = worker
    done = shrunk(conn, letters, folder / "Garden.mp4")
    a_job_of(found, conn, folder, "now", "Garden.mp4")
    with conn:
        conn.execute("UPDATE jobs SET state = 'done', ended_at = 'x'")
        conn.execute("UPDATE job_files SET state = 'done', swap_id = ?", (done.id,))
        conn.execute("UPDATE swaps SET state = 'putting_back'")
    if starts_again:
        swap.recover(conn, DAY)  # as the engine starts
        found.start()
    else:
        letters.unplug("E")
        found.start()
        assert found.wait(10)
        letters.plug("M", LIBRARY)
        found.wake()
    assert found.wait(10)

    assert states(conn) == {"Garden.mp4": "put_back"}
    assert conn.execute("SELECT state FROM swaps").fetchone()["state"] == "put_back"


def test_a_swap_cut_short_waits_for_its_drive_to_be_connected(
    conn: sqlite3.Connection, folder: Path, letters: Letters
):
    """Tatami closed as a copy was put in place and started again without the drive: the swap
    isn't written off as never made, and it's finished at a start that finds the drive."""
    done = shrunk(conn, letters, folder / "Garden.mp4")
    with conn:
        conn.execute("UPDATE swaps SET state = 'moving', done_at = NULL")
    letters.unplug("E")

    assert swap.recover(conn, DAY) == []
    letters.plug("E", OTHER)
    assert swap.recover(conn, DAY) == []
    assert conn.execute("SELECT state FROM swaps").fetchone()["state"] == "moving"

    letters.plug("M", LIBRARY)
    drives.follow(conn)
    assert [(each.id, each.state) for each in swap.recover(conn, DAY)] == [(done.id, "done")]


@pytest.mark.parametrize("instead", ["nothing", "the other drive's"])
def test_a_job_waits_for_its_own_drive_though_its_folder_was_taken_off_the_list(
    conn: sqlite3.Connection,
    folder: Path,
    letters: Letters,
    worker: tuple[jobs.Jobs, Clock],
    stand: Stand,
    instead: str,
):
    """As Shrink says to, for another drive's folder to be added there. The other one holds the
    same videos, as a backup does, and more: none of them was ticked, so none is the job's."""
    found, _ = worker
    job_id = found.add(conn, "now")
    before = _files_of(conn, job_id)
    letters.unplug("E")
    other = videos_on(letters.plug("E", OTHER), first=20)
    (other / "Recital 2016.mkv").write_bytes(b"\0" * MB)
    library.remove_source(conn, str(folder))
    if instead == "the other drive's":
        library.add_sources(conn, [str(other)], DAY)
        library.index(conn, str(other), lambda: DAY)
        read(conn)

    found.start()
    assert found.wait(10)

    assert stand.order == []
    assert _files_of(conn, job_id) == before
    row = conn.execute("SELECT state, waiting_for FROM jobs").fetchone()
    assert tuple(row) == ("waiting", f"{folder} to be there")

    letters.unplug("E")
    letters.plug("E", LIBRARY)
    found.wake()
    assert found.wait(10)
    assert job_state(conn, job_id) == "done"
    assert sorted(stand.order) == ["Beach.mkv", "Concert 2018.mkv", "Garden.mp4"]


def test_a_job_goes_along_with_its_drive_though_its_folder_was_taken_off_the_list(
    conn: sqlite3.Connection,
    folder: Path,
    letters: Letters,
    worker: tuple[jobs.Jobs, Clock],
    stand: Stand,
):
    found, _ = worker
    job_id = found.add(conn, "now")
    library.remove_source(conn, str(folder))
    letters.unplug("E")
    letters.plug("E", OTHER)
    top = letters.plug("M", LIBRARY)

    found.start()
    assert found.wait(10)

    assert job_state(conn, job_id) == "done"
    assert sorted(stand.order) == ["Beach.mkv", "Concert 2018.mkv", "Garden.mp4"]
    row = conn.execute("SELECT title, ticks FROM jobs").fetchone()
    assert (row["title"], json.loads(row["ticks"])) == (str(top / "Videos"), [str(top / "Videos")])


def test_a_job_lets_go_of_videos_gone_from_its_drive_with_their_folder_off_the_list(
    conn: sqlite3.Connection,
    folder: Path,
    letters: Letters,
    worker: tuple[jobs.Jobs, Clock],
    stand: Stand,
):
    """A folder moved or renamed is waited for while it's on the list; off it, it's gone."""
    found, _ = worker
    job_id = found.add(conn, "now")
    folder.rename(folder.with_name("Films"))
    found.start()
    assert found.wait(10)
    assert conn.execute("SELECT waiting_for FROM jobs").fetchone()[0] == f"{folder} to be there"

    library.remove_source(conn, str(folder))
    found.wake()
    assert found.wait(10)

    assert job_state(conn, job_id) == "done"
    assert (stand.order, names(conn, job_id)) == ([], [])
    del letters


def test_a_job_run_again_takes_nothing_of_another_drives(
    conn: sqlite3.Connection, folder: Path, letters: Letters, worker: tuple[jobs.Jobs, Clock]
):
    """Its folder was taken off the list, and one of another drive's added in its place."""
    found, _ = worker
    job_id = found.add(conn, "now")
    found.cancel(conn, job_id)
    library.remove_source(conn, str(folder))
    letters.unplug("E")
    other = videos_on(letters.plug("E", OTHER), first=12)
    library.add_sources(conn, [str(other)], DAY)
    library.index(conn, str(other), lambda: FOUND)
    read(conn)

    assert found.again(conn, job_id) is None


def test_copies_keep_their_sub_folders_though_the_folder_is_taken_off_the_list(
    conn: sqlite3.Connection,
    paths: DataPaths,
    folder: Path,
    letters: Letters,
    client: TestClient,
):
    """A job of one of its folders, saving to a new folder, has the whole of it there."""
    small = letters.plug("G", OTHER) / "Small"
    client.put("/choices", json={"to": "folder", "folder": str(small)})
    library.keep_ticks(conn, frozenset({str(folder / "Holidays")}))
    inside: list[object] = []

    def notes(*given: object, **_: object) -> Outcome:
        choice = given[3]
        assert isinstance(choice, Choice)
        inside.append(choice.inside)
        return Outcome(folder / "Holidays" / "Beach.mkv", gone(), MB)

    found = jobs.Jobs(
        paths, lambda: Programs(("ffmpeg",), ("ffprobe",)), now=lambda: DAY, shrinker=notes,
        places=letters.places(), connected=letters.connected,
    )  # fmt: skip
    found.add(conn, "now")
    library.remove_source(conn, str(folder))

    found.start()
    try:
        assert found.wait(10)
    finally:
        found.stop()

    assert inside == [PurePath("Videos", "Holidays", "Beach.mkv")]


def test_a_job_goes_by_the_folder_on_the_list_that_took_its_own_in(
    conn: sqlite3.Connection,
    folder: Path,
    letters: Letters,
    worker: tuple[jobs.Jobs, Clock],
    stand: Stand,
):
    """The whole drive, added after the job was made of one folder: that's what's waited for
    then, whatever letter it has, and no longer the one folder once that's renamed."""
    found, _ = worker
    job_id = found.add(conn, "now")
    library.add_sources(conn, [str(folder.parent)], DAY)
    assert library.roots(conn) == [str(folder.parent)]
    letters.unplug("E")
    top = letters.plug("M", LIBRARY)
    assert drives.follow(conn) is True
    assert conn.execute("SELECT title FROM jobs").fetchone()[0] == str(top / "Videos")
    (top / "Videos").rename(top / "Films")

    found.start()
    assert found.wait(10)

    assert job_state(conn, job_id) == "done"
    assert (stand.order, names(conn, job_id)) == ([], [])


def test_a_job_waits_for_the_drive_its_copies_go_to(
    conn: sqlite3.Connection,
    folder: Path,
    letters: Letters,
    worker: tuple[jobs.Jobs, Clock],
    stand: Stand,
):
    del folder
    target = letters.plug("G", OTHER) / "Small"
    library.keep_choices(
        conn, replace(library.choices(conn), to="folder", folder=str(target), volume=OTHER)
    )
    found, _clock = worker
    job_id = found.add(conn, "now")
    letters.unplug("G")
    found.start()
    assert found.wait(10)

    assert conn.execute("SELECT waiting_for FROM jobs").fetchone()[0] == "G: to be connected"
    assert stand.order == []

    top = letters.plug("H", OTHER)
    found.wake()
    assert found.wait(10)

    assert job_state(conn, job_id) == "done"
    kept = json.loads(conn.execute("SELECT choices FROM jobs").fetchone()[0])
    assert kept["folder"] == str(top / "Small")
    assert library.choices(conn).folder == str(top / "Small")


def test_the_folder_copies_go_to_is_kept_with_its_drive(
    conn: sqlite3.Connection, folder: Path, letters: Letters, client: TestClient
):
    del folder
    target = letters.plug("G", OTHER) / "Small"

    kept = client.put("/choices", json={"to": "folder", "folder": str(target)}).json()
    assert (kept["to"], kept["folder"]) == ("folder", str(target))
    assert library.choices(conn).volume == OTHER

    letters.unplug("G")  # another choice made while it's away: still the drive it was on
    client.put("/choices", json={"quality": "closer"})
    assert library.choices(conn).volume == OTHER

    letters.plug("G", "9C0D-1E2F")  # nor is a drive that has its letter taken for it
    client.put("/choices", json={"quality": "same"})
    assert library.choices(conn).volume == OTHER

    client.put("/choices", json={"folder": str(target)})  # till it's picked again, on this one
    assert library.choices(conn).volume == "9C0D-1E2F"


def test_a_choice_made_on_a_screen_from_before_leaves_the_folder_where_its_drive_is(
    conn: sqlite3.Connection, folder: Path, letters: Letters, client: TestClient
):
    """Shrink sends the choice made and no other, so what it still shows of the folder the
    copies go to, under the letter its drive had, isn't put back."""
    client.put("/choices", json={"to": "folder", "folder": str(letters.plug("G", OTHER) / "Small")})
    letters.unplug("G")
    top = letters.plug("H", OTHER)
    letters.plug("G", "9C0D-1E2F")
    drives.follow(conn)

    kept = client.put("/choices", json={"quality": "closer"}).json()

    assert (kept["quality"], kept["folder"]) == ("closer", str(top / "Small"))
    assert library.choices(conn).volume == OTHER
    del folder


def test_the_days_clear_out_looks_for_the_drives_first(
    conn: sqlite3.Connection, paths: DataPaths, folder: Path, letters: Letters
):
    """Tatami may sit in the tray for days, with nothing else asking after the drives."""
    done = shrunk(conn, letters, folder / "Garden.mp4")
    letters.unplug("E")
    top = letters.plug("M", LIBRARY)

    Care(paths, now=lambda: DAY + timedelta(days=8), places=letters.places()).look_after()

    assert swap.latest(conn, top / "Videos" / "Garden.mp4") is not None
    assert conn.execute("SELECT state FROM swaps WHERE id = ?", (done.id,)).fetchone()[0] == (
        "cleared"
    )


def test_the_reader_looks_for_the_drives_before_it_reads(
    conn: sqlite3.Connection, paths: DataPaths, folder: Path, letters: Letters
):
    told: list[list[str]] = []
    reader = library.Reader(
        paths, lambda: None, now=lambda: DAY, find_drives=drives.look,
        on_change=lambda: told.append(library.roots(conn)),
    )  # fmt: skip
    letters.unplug("E")
    top = letters.plug("M", LIBRARY)
    (top / "Videos" / "Hike.mkv").write_bytes(b"\0" * MB)
    reader.start()
    try:
        assert reader.wait(10)
    finally:
        reader.stop()

    assert library.roots(conn) == [str(top / "Videos")]
    assert str(top / "Videos" / "Hike.mkv") in _known(conn)
    assert told[0] == [str(top / "Videos")]  # the jobs in line hear of it
    del folder


class Goes:
    """A shrink whose drive goes part way, the first time: then `ends` is how it ends."""

    def __init__(self, stand: Stand, goes: Callable[[], None], ends: Exception | LeftAlone) -> None:
        self._stand, self._goes, self._ends = stand, goes, ends
        self._gone = False

    def __call__(self, *given: object, **named: object) -> Outcome:
        if self._gone:
            return self._stand(*given, **named)  # pyright: ignore[reportArgumentType, reportCallIssue]
        self._gone = True
        self._goes()
        if isinstance(self._ends, LeftAlone):
            return Outcome(Path(str(given[2])), self._ends, 0)
        raise self._ends


@pytest.mark.parametrize(
    "ends",
    [
        ShrinkError("ffmpeg stopped halfway."),
        OSError(21, "The device isn't ready"),
        gone(),
        copy_differs("The copy doesn't play cleanly."),
    ],
    ids=["ffmpeg stopped", "a file couldn't be reached", "the video isn't there", "in the check"],
)
@pytest.mark.parametrize("letter", ["E", "G"], ids=["the video's drive", "the copies' drive"])
def test_a_video_whose_drive_goes_while_its_worked_on_goes_back_in_line(
    conn: sqlite3.Connection,
    paths: DataPaths,
    folder: Path,
    letters: Letters,
    stand: Stand,
    ends: Exception | LeftAlone,
    letter: str,
):
    """Unplugged part way: that's no fault of the video's, so it isn't one that failed. It
    carries on once the drive is back."""
    del folder
    target = letters.plug("G", OTHER) / "Small"
    library.keep_choices(
        conn, replace(library.choices(conn), to="folder", folder=str(target), volume=OTHER)
    )
    volume = LIBRARY if letter == "E" else OTHER
    found = jobs.Jobs(
        paths, lambda: Programs(("ffmpeg",), ("ffprobe",)), now=Clock(DAY),
        shrinker=Goes(stand, lambda: letters.unplug(letter), ends),
        places=letters.places(), connected=letters.connected,
    )  # fmt: skip
    job_id = found.add(conn, "now")
    found.start()
    try:
        assert found.wait(10)
        rows = conn.execute("SELECT state, attempts FROM job_files").fetchall()
        assert {(row["state"], row["attempts"]) for row in rows} == {("waiting", 0)}
        assert conn.execute("SELECT waiting_for FROM jobs").fetchone()[0] == (
            f"{letter}: to be connected"
        )
        letters.plug(letter, volume)
        found.wake()
        assert found.wait(10)
    finally:
        found.stop()

    assert job_state(conn, job_id) == "done"
    assert len(stand.order) == 3


class Nowhere(Places):
    """No drive to work on: it went."""

    def work_folder(self, source: Path, destination: Path) -> Path:
        raise PlaceError(f"Tatami can't write on the drive of {destination}.")


def test_a_job_cancelled_as_its_drive_goes_leaves_the_next_to_start(
    conn: sqlite3.Connection,
    paths: DataPaths,
    folder: Path,
    letters: Letters,
    stand: Stand,
    caplog: pytest.LogCaptureFixture,
):
    """Its pieces can't be cleared now (the day's clear-out does it), which isn't a problem."""
    found = jobs.Jobs(
        paths, lambda: Programs(("ffmpeg",), ("ffprobe",)), now=Clock(DAY),
        shrinker=Goes(stand, lambda: found.cancel(conn, first), Stopped()),
        places=Nowhere(), connected=letters.connected,
    )  # fmt: skip
    library.keep_ticks(conn, frozenset({str(folder / "Garden.mp4")}))
    first = found.add(conn, "now")
    library.keep_ticks(conn, frozenset({str(folder / "Concert 2018.mkv")}))
    second = found.add(conn, "tonight")
    with conn:
        conn.execute("UPDATE jobs SET starts = 'now'")
    found.start()
    try:
        assert found.wait(10)
    finally:
        found.stop()

    assert (job_state(conn, first), job_state(conn, second)) == ("cancelled", "done")
    assert [each.message for each in caplog.records if each.levelname == "ERROR"] == []


def test_the_plan_measures_no_video_whose_drive_isnt_connected(
    conn: sqlite3.Connection, folder: Path, letters: Letters
):
    """Tried while its drive was away, it wouldn't be tried again till Tatami next starts."""
    del folder
    snapshot = library.Snapshot(conn)
    found = library.items(conn, snapshot)
    assert len(in_reach(found, library.Reach(snapshot.sources))) == 3

    letters.unplug("E")
    assert in_reach(found, library.Reach(snapshot.sources)) == []
    letters.plug("E", OTHER)
    assert in_reach(found, library.Reach(snapshot.sources)) == []


@pytest.mark.parametrize("another", [False, True], ids=["none has its letter", "another has"])
@pytest.mark.parametrize(
    ("to", "away", "problem"),
    [
        ("replace", "E", "E: isn't connected. Connect it, or untick its videos."),
        ("folder", "G", "G: isn't connected. Connect it, or choose a folder on another drive."),
        ("folder", "E", None),  # its videos wait for it: the copies' drive is there
    ],
)
def test_the_plan_says_a_drive_isnt_connected_rather_than_that_it_has_no_room(
    conn: sqlite3.Connection,
    folder: Path,
    letters: Letters,
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
    *,
    to: Literal["replace", "folder"],
    away: str,
    problem: str | None,
    another: bool,
):
    del folder
    target = letters.plug("G", OTHER) / "Small"
    library.keep_choices(
        conn, replace(library.choices(conn), to=to, folder=str(target), volume=OTHER)
    )

    monkeypatch.setattr("tatami.api.shrink._disk", _roomy)
    assert client.get("/plan").json()["problem"] is None

    letters.unplug(away)
    if another:
        letters.plug(away, "9C0D-1E2F")
    plan = client.get("/plan").json()

    assert (plan["fits"], plan["problem"]) == (problem is None, problem)
    assert [each["drive"] for each in plan["drives"] if each["size"] == 0] == [f"{away}:"]
