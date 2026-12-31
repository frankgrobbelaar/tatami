"""Network drives: a letter the owner gave a share, which may come to stand for another one, or for
the same one by another name (tatami/drives.py)."""

import json
import shutil
import sqlite3
from collections.abc import Iterator
from datetime import timedelta
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from tatami import drives, hardware, jobs, library, quarantine, swap
from tatami.config import DataPaths
from tatami.core.hardware import GIB
from tatami.ffmpeg import Programs
from tatami.hardware import Facts as PcFacts
from tests.working import (
    CHECKED,
    DAY,
    FILMS,
    FOUND,
    NVIDIA,
    SERIES,
    Clock,
    Letters,
    Stand,
    job_state,
    read,
    shrunk,
    videos_on,
)

BY_ADDRESS = "\\\\192.0.2.10\\films"  # the films share by its server's address


@pytest.fixture
def folder(letters: Letters, conn: sqlite3.Connection) -> Path:
    """The library, on a network drive that's M:: its folder read and ticked."""
    folder = videos_on(letters.plug("M", FILMS))
    hardware.keep(conn, PcFacts((NVIDIA,), "Intel Core i5-9600K", 6, 24 * GIB), CHECKED)
    library.add_sources(conn, [str(folder)], DAY)
    library.index(conn, str(folder), lambda: FOUND)
    read(conn)
    library.tick_all(conn)
    return folder


@pytest.fixture
def worker(paths: DataPaths, letters: Letters, stand: Stand) -> Iterator[jobs.Jobs]:
    found = jobs.Jobs(
        paths, lambda: Programs(("ffmpeg",), ("ffprobe",)), now=Clock(DAY), shrinker=stand,
        places=letters.places(), connected=letters.connected,
    )  # fmt: skip
    yield found
    found.stop()


@pytest.mark.parametrize(
    "added", [False, True], ids=["the folder on the list", "added in its place"]
)
def test_no_video_of_another_share_with_its_letter_is_shrunk(
    conn: sqlite3.Connection,
    folder: Path,
    letters: Letters,
    worker: jobs.Jobs,
    stand: Stand,
    added: bool,
):
    """None of them was ticked, though the paths are the same."""
    job_id = worker.add(conn, "now")
    letters.unplug("M")
    other = videos_on(letters.plug("M", SERIES), first=9)
    if added:
        library.remove_source(conn, str(folder))
        library.add_sources(conn, [str(other)], DAY)
        library.index(conn, str(other), lambda: DAY)
        read(conn)
    drives.look(conn)
    worker.start()
    assert worker.wait(10)

    assert stand.order == []
    assert conn.execute("SELECT waiting_for FROM jobs").fetchone()[0] == f"{folder} to be there"

    letters.unplug("M")
    letters.plug("N", FILMS)  # whatever letter it's given
    drives.look(conn)
    worker.wake()
    assert worker.wait(10)
    assert job_state(conn, job_id) == "done"
    assert sorted(stand.order) == ["Beach.mkv", "Concert 2018.mkv", "Garden.mp4"]


def test_a_share_under_another_name_is_the_same_one(
    conn: sqlite3.Connection, folder: Path, letters: Letters, worker: jobs.Jobs, stand: Stand
):
    """Its server by its address, not its name, say. The videos known there tell it, and all
    that's recorded of it holds: the ticks, the jobs in line, the originals kept."""
    done = shrunk(conn, letters, folder / "Garden.mp4")
    library.index(conn, str(folder), lambda: DAY)
    read(conn)
    job_id = worker.add(conn, "now")
    letters.rename("M", BY_ADDRESS)

    assert library.Reach(library.sources(conn)).another(str(folder)) is True
    drives.look(conn)

    assert library.sources(conn) == [library.Source(str(folder), BY_ADDRESS)]
    assert library.ticked_paths(conn) == {str(folder)}
    worker.start()
    assert worker.wait(10)
    assert job_state(conn, job_id) == "done"
    assert len(stand.order) > 0
    later = DAY + timedelta(days=8)
    assert quarantine.clear_out(conn, later, connected=letters.connected) == 1
    assert swap.latest(conn, done.target) is not None


def test_an_original_kept_on_a_share_under_another_name_is_told_by_itself(
    conn: sqlite3.Connection, folder: Path, letters: Letters
):
    """Its folder is off the list since."""
    done = shrunk(conn, letters, folder / "Garden.mp4")
    library.remove_source(conn, str(folder))
    letters.rename("M", BY_ADDRESS)

    drives.look(conn)

    assert swap.put_back(conn, done.id, DAY).state == "put_back"


def test_the_folder_copies_go_to_on_a_share_under_another_name_is_the_same_one(
    conn: sqlite3.Connection,
    letters: Letters,
    folder: Path,
    client: TestClient,
    worker: jobs.Jobs,
    stand: Stand,
):
    small = letters.plug("N", SERIES) / "Small"
    small.mkdir()
    client.put("/choices", json={"to": "folder", "folder": str(small)})
    job_id = worker.add(conn, "now")
    letters.rename("N", "\\\\192.0.2.10\\series")

    drives.look(conn)

    assert library.choices(conn).volume == "\\\\192.0.2.10\\series"
    kept = json.loads(conn.execute("SELECT choices FROM jobs").fetchone()[0])
    assert kept["volume"] == "\\\\192.0.2.10\\series"
    worker.start()
    assert worker.wait(10)
    assert (job_state(conn, job_id), len(stand.order)) == ("done", 3)
    del folder


def test_another_share_with_its_letter_isnt_the_same_one_under_another_name(
    conn: sqlite3.Connection, folder: Path, letters: Letters
):
    shrunk(conn, letters, folder / "Garden.mp4")
    letters.unplug("M")
    videos_on(letters.plug("M", SERIES), first=9)

    drives.look(conn)

    assert library.sources(conn) == [library.Source(str(folder), FILMS)]
    assert conn.execute("SELECT volume FROM swaps").fetchone()[0] == FILMS
    later = DAY + timedelta(days=8)
    assert quarantine.clear_out(conn, later, connected=letters.connected) == 0  # it waits


def test_a_backup_on_another_share_with_its_letter_isnt_taken_for_it(
    conn: sqlite3.Connection, folder: Path, letters: Letters
):
    """The same videos at the same paths, but it isn't the same share by another name."""
    backup = letters.plug("N", "\\\\server\\backup")
    shutil.copytree(folder.parent, backup, dirs_exist_ok=True)
    letters.unplug("M")
    letters.unplug("N")
    letters.plug("M", "\\\\server\\backup")

    drives.look(conn)

    assert library.sources(conn) == [library.Source(str(folder), FILMS)]
    assert library.Reach(library.sources(conn)).another(str(folder)) is True


def test_a_share_is_found_under_another_letter_though_its_own_has_a_copy_of_it(
    conn: sqlite3.Connection, folder: Path, letters: Letters
):
    """The library's share is here: what has its old letter isn't it by another name."""
    letters.unplug("M")
    top = letters.plug("N", FILMS)
    shutil.copytree(top, letters.plug("M", BY_ADDRESS), dirs_exist_ok=True)

    drives.look(conn)

    assert library.sources(conn) == [library.Source(str(top / "Videos"), FILMS)]
    del folder
