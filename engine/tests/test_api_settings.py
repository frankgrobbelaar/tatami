"""Preferences chosen during setup and in Settings, and the engine reading them."""

import json
import sqlite3
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from tatami import preferences
from tatami.config import DataPaths
from tatami.ffmpeg import Programs
from tatami.tools import Tools

DEFAULTS = {
    "setUp": False,
    "worker": "card",
    "nightStart": "23:00",
    "nightEnd": "07:00",
    "keepAwake": True,
    "lowPriority": True,
    "leastSaving": 10,
    "originals": "keep",
    "quality": "same",
    "format": "hevc",
    "nameLanguages": False,
    "notifications": True,
    "historyDays": None,
}


def test_a_new_tatami_is_not_set_up_yet(client: TestClient):
    assert client.get("/settings").json() == DEFAULTS


def test_choices_are_kept(client: TestClient, conn: sqlite3.Connection):
    saved = client.put("/settings", json={"setUp": True})

    assert saved.status_code == 200
    assert saved.json() == {**DEFAULTS, "setUp": True}
    assert client.get("/settings").json() == {**DEFAULTS, "setUp": True}
    stored = dict(conn.execute("SELECT key, value FROM settings").fetchall())
    assert json.loads(stored["set_up"]) is True  # what the export carries


def test_the_shrinking_choices_are_kept_under_their_own_names(
    client: TestClient, conn: sqlite3.Connection
):
    chosen = {
        **DEFAULTS,
        "worker": "processor",
        "nightStart": "22:30",
        "nightEnd": "06:00",
        "keepAwake": False,
        "lowPriority": False,
        "leastSaving": 25,
        "originals": "delete",
        "quality": "closer",
        "format": "av1",
        "nameLanguages": True,
        "notifications": False,
    }

    assert client.put("/settings", json=chosen).json() == chosen

    stored = {key: json.loads(value) for key, value in conn.execute("SELECT * FROM settings")}
    assert stored["night_start"] == "22:30"
    assert stored["least_saving"] == 25
    assert preferences.worker(conn) == "processor"
    assert preferences.low_priority(conn) is False
    assert preferences.least_saving(conn) == 0.25
    assert preferences.originals(conn) == "delete"
    assert preferences.quality(conn) == "closer"
    assert preferences.chosen_format(conn) == "av1"
    assert preferences.name_languages(conn) is True


@pytest.mark.parametrize(
    "refused",
    [
        {"setUp": "maybe"},
        {"leastSaving": 0},
        {"leastSaving": 51},
        {"leastSaving": 12.5},
        {"nightStart": "7:00"},
        {"nightEnd": "24:00"},
        {"worker": "gpu"},
        {"originals": "week"},
        {"format": "h264"},
    ],
)
def test_a_choice_tatami_doesnt_offer_is_refused(client: TestClient, refused: dict[str, object]):
    response = client.put("/settings", json={**DEFAULTS, **refused})

    assert response.status_code == 422


def test_a_stored_value_this_tatami_doesnt_know_falls_back_to_the_default(
    client: TestClient, conn: sqlite3.Connection
):
    with conn:
        conn.execute("INSERT INTO settings VALUES ('set_up', ?)", (json.dumps("halfway"),))
        conn.execute("INSERT INTO settings VALUES ('least_saving', ?)", (json.dumps(80),))

    assert client.get("/settings").json() == DEFAULTS
    assert preferences.least_saving(conn) == 0.10


def test_the_engine_reads_the_defaults_before_anything_is_chosen(conn: sqlite3.Connection):
    assert preferences.worker(conn) == "card"
    assert preferences.low_priority(conn) is True
    assert preferences.least_saving(conn) == 0.10
    assert preferences.originals(conn) == "keep"
    assert preferences.quality(conn) == "same"
    assert preferences.chosen_format(conn) == "hevc"
    assert preferences.name_languages(conn) is False


@pytest.mark.parametrize(
    ("key", "value"),
    [
        ("worker", "gpu"),
        ("least_saving", True),
        ("least_saving", "10"),
        ("originals", None),
        ("quality", 3),
        ("format", ["hevc"]),
        ("name_languages", "yes"),
    ],
)
def test_the_engine_reads_a_value_settings_doesnt_offer_as_the_default(
    conn: sqlite3.Connection, key: str, value: object
):
    with conn:
        conn.execute("INSERT INTO settings VALUES (?, ?)", (key, json.dumps(value)))
        conn.execute("INSERT INTO settings VALUES ('low_priority', 'not json')")

    assert preferences.worker(conn) == "card"
    assert preferences.least_saving(conn) == 0.10
    assert preferences.originals(conn) == "keep"
    assert preferences.quality(conn) == "same"
    assert preferences.chosen_format(conn) == "hevc"
    assert preferences.low_priority(conn) is True
    assert preferences.name_languages(conn) is False


def test_the_processor_makes_av1_whatever_the_format_chosen(conn: sqlite3.Connection):
    with conn:
        conn.execute("INSERT INTO settings VALUES ('format', '\"hevc\"')")
    assert preferences.format_made(conn) == "hevc"

    with conn:
        conn.execute("INSERT INTO settings VALUES ('worker', '\"processor\"')")

    assert preferences.format_made(conn) == "av1"


def test_ffmpeg_runs_at_the_priority_chosen(
    conn: sqlite3.Connection, paths: DataPaths, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    tools = tmp_path / "ffmpeg"
    tools.mkdir()
    for name in ("ffmpeg.exe", "ffprobe.exe", "ffmpeg", "ffprobe"):
        (tools / name).write_bytes(b"")
    monkeypatch.setenv("TATAMI_FFMPEG_DIR", str(tools))
    toolbox = Tools(paths)

    low = Programs.as_chosen(toolbox, conn)
    with conn:
        conn.execute("INSERT INTO settings VALUES ('low_priority', 'false')")
    normal = Programs.as_chosen(toolbox, conn)

    assert low is not None
    assert low.low
    assert normal is not None
    assert not normal.low
