"""Shared test setup: every test gets its own empty data folder, and sees no development copy
of a tool. The tests of jobs share a few made-up videos, a stand-in for the shrink and a worker
on a clock of its own (tests/working.py)."""

import os
import sqlite3
from collections.abc import Iterator
from contextlib import closing
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from tatami import db, hardware, jobs, library
from tatami.api import create_app
from tatami.config import DataPaths
from tatami.core.hardware import GIB
from tatami.ffmpeg import Programs
from tatami.hardware import Facts as PcFacts
from tatami.places import Places
from tests.working import CHECKED, DAY, FOUND, MB, NVIDIA, Clock, Letters, Stand, read

TOKEN = "test-token"


@pytest.fixture(autouse=True)
def no_development_tools(monkeypatch: pytest.MonkeyPatch) -> None:
    """Tatami fetches its tools in every test as on any PC: a developer's TATAMI_FFMPEG_DIR
    (which tests/media reads as it's collected, to run ffmpeg itself) isn't seen."""
    for name in [key for key in os.environ if key.startswith("TATAMI_") and key.endswith("_DIR")]:
        monkeypatch.delenv(name)


@pytest.fixture(autouse=True)
def no_real_drives_top(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """The day's clear-out looks for leftover work at the top of each drive Tatami has videos on
    (tatami/leftovers.py): in a test that's a folder of the test's own, never a real drive's."""
    monkeypatch.setattr("tatami.leftovers.Places", lambda: Places(root_of=lambda _: tmp_path))


@pytest.fixture(autouse=True)
def no_real_drives(monkeypatch: pytest.MonkeyPatch) -> None:
    """No test asks Windows which drives this PC has: none has a volume to know it by, unless the
    test makes some up (tests/test_drives.py)."""

    def none() -> dict[str, str]:
        return {}

    monkeypatch.setattr("tatami.system.volumes", none)


@pytest.fixture
def letters(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Letters:
    """Made-up drives, to plug in under one letter and then another."""
    found = Letters(tmp_path / "drives")
    monkeypatch.setattr("tatami.system.volumes", found.now)
    monkeypatch.setattr("tatami.system.top_of", found.top_of)
    monkeypatch.setattr("tatami.library.connected", found.connected)
    monkeypatch.setattr("tatami.library.drive_of", found.drive_of)
    return found


@pytest.fixture
def paths(tmp_path: Path) -> DataPaths:
    return DataPaths(tmp_path / "Tatami")


@pytest.fixture
def client(paths: DataPaths) -> Iterator[TestClient]:
    """A client that talks to the API the way the app does: on 127.0.0.1, with the token."""
    app = create_app(TOKEN, paths)
    headers = {"Authorization": f"Bearer {TOKEN}"}
    with TestClient(app, base_url="http://127.0.0.1", headers=headers) as test_client:
        yield test_client


@pytest.fixture
def conn(paths: DataPaths) -> Iterator[sqlite3.Connection]:
    """The data folder's database, migrated to the latest schema."""
    with closing(db.connect(paths.database)) as connection:
        db.migrate(connection)
        yield connection


@pytest.fixture
def videos(tmp_path: Path, conn: sqlite3.Connection) -> Path:
    """Three made-up videos under a source, read and ticked."""
    folder = tmp_path / "Videos"
    (folder / "Holidays").mkdir(parents=True)
    for name, size in (("Concert 2018.mkv", 8), ("Holidays/Beach.mkv", 4), ("Garden.mp4", 2)):
        (folder / name).write_bytes(b"\0" * size * MB)
    hardware.keep(conn, PcFacts((NVIDIA,), "Intel Core i5-9600K", 6, 24 * GIB), CHECKED)
    library.add_sources(conn, [str(folder)], DAY)
    library.index(conn, str(folder), lambda: FOUND)
    read(conn)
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
