"""This PC as Setup and Settings show it: GET /pc and POST /pc/test."""

import sqlite3
from collections.abc import Iterator
from datetime import datetime

import pytest
from fastapi.testclient import TestClient

from tatami import hardware, speeds
from tatami.api import create_app
from tatami.config import DataPaths
from tatami.core.hardware import GIB, Card, Checked, Tried
from tatami.core.progress import Step
from tatami.core.speeds import kind_of
from tatami.hardware import Facts
from tatami.pc_check import PcCheck
from tests.conftest import TOKEN

NVIDIA = Card("NVIDIA GeForce GTX 1660 SUPER", "nvidia", 6 * GIB, False, "617.42")
FACTS = Facts((NVIDIA,), "Intel Core i5-9600K", 6, 24 * GIB)
NOW = datetime(2026, 12, 22, 18, 0).astimezone()
CHECKED = Checked(
    NOW.isoformat(),
    (
        Tried("hevc_nvenc", True, None, True, 333.0),
        Tried("av1_nvenc", False, "No capable devices found.", None, None),
        Tried("hevc_amf", False, "DLL amfrt64.dll failed to open.", None, None),
        Tried("av1_amf", False, "DLL amfrt64.dll failed to open.", None, None),
        Tried("hevc_qsv", False, "Error creating a MFX session: -9.", None, None),
        Tried("av1_qsv", False, "Error creating a MFX session: -9.", None, None),
        Tried("libsvtav1", True, None, True, 64.0),
    ),
    decode_fps=494.0,
    vmaf_fps=135.0,
    timed_at=NOW.isoformat(),
)


@pytest.fixture
def pc_client(paths: DataPaths) -> Iterator[TestClient]:
    """The API with this PC as FACTS says, and no ffmpeg to test it with."""
    app = create_app(TOKEN, paths)
    app.state.pc = PcCheck(paths, lambda: None, now=lambda: NOW, looking=lambda: FACTS)
    headers = {"Authorization": f"Bearer {TOKEN}"}
    with TestClient(app, base_url="http://127.0.0.1", headers=headers) as test_client:
        yield test_client


@pytest.mark.parametrize(("method", "route"), [("GET", "/pc"), ("POST", "/pc/test")])
def test_this_pc_needs_the_token(pc_client: TestClient, method: str, route: str):
    response = pc_client.request(method, route, headers={"Authorization": "Bearer guess"})

    assert response.status_code == 401


def test_before_its_checked_nothing_is_known_to_work(pc_client: TestClient):
    found = pc_client.get("/pc").json()

    assert found["card"] == {
        "name": "NVIDIA GeForce GTX 1660 SUPER",
        "maker": "nvidia",
        "memory": 6 * GIB,
        "integrated": False,
        "driver": "617.42",
    }
    assert found["checkedAt"] is None
    assert found["chosen"] == {"hevc": None, "av1": None}
    assert [each["name"] for each in found["encoders"]][:2] == ["hevc_nvenc", "av1_nvenc"]
    assert all(each["works"] is None for each in found["encoders"])
    assert all(each["hourOf1080p"] is None for each in found["encoders"])
    assert all(each["measuredOn"] == 0 for each in found["encoders"])


def test_once_checked_each_encoder_says_whether_it_works_and_how_long_an_hour_takes(
    pc_client: TestClient, conn: sqlite3.Connection
):
    hardware.keep(conn, FACTS, CHECKED)

    found = pc_client.get("/pc").json()

    nvenc = found["encoders"][0]
    assert nvenc == {
        "name": "hevc_nvenc",
        "label": nvenc["label"],
        "format": "hevc",
        "place": "card",
        "works": True,
        "problem": None,
        "hdr10": True,
        "fps": 333.0,
        "realtime": pytest.approx(333.0 / 24),
        "hourOf1080p": pytest.approx(471.4, abs=0.5),  # the check's guess: about 8 minutes
        "measuredOn": 0,
    }
    av1 = next(each for each in found["encoders"] if each["name"] == "av1_nvenc")
    assert av1["works"] is False
    assert av1["problem"] == "No capable devices found."
    assert av1["hourOf1080p"] is None
    assert found["chosen"] == {"hevc": "hevc_nvenc", "av1": "libsvtav1"}
    assert found["checkedAt"] == NOW.isoformat()
    assert found["decodeFps"] == 494.0
    assert found["vmafFps"] == 135.0
    assert found["testing"] is False
    assert found["checking"] is None


def test_an_hour_of_1080p_follows_the_videos_shrunk_here(
    pc_client: TestClient, conn: sqlite3.Connection
):
    hardware.keep(conn, FACTS, CHECKED)
    steps: tuple[tuple[Step, float], ...] = (
        ("measuring", 4.0),
        ("shrinking", 12.0),
        ("checking", 20.0),
    )
    for step, speed in steps:
        for _ in range(3):
            speeds.learn(
                conn, kind_of("hevc_nvenc", "hevc", 1920, 1080, 23.976, False, step), speed
            )

    nvenc = pc_client.get("/pc").json()["encoders"][0]

    assert nvenc["hourOf1080p"] == pytest.approx(120 / 4.0 + 3600 / 12.0 + 3720 / 20.0)
    assert nvenc["measuredOn"] == 3


def test_with_the_processor_chosen_av1_is_made_there_and_hevc_not_at_all(
    pc_client: TestClient, conn: sqlite3.Connection
):
    hardware.keep(conn, FACTS, CHECKED)
    settings = pc_client.get("/settings").json()
    pc_client.put("/settings", json={**settings, "worker": "processor"})

    assert pc_client.get("/pc").json()["chosen"] == {"hevc": None, "av1": "libsvtav1"}


def test_testing_without_ffmpeg_answers_with_the_pc_as_it_is(pc_client: TestClient):
    response = pc_client.post("/pc/test")

    assert response.status_code == 200
    assert response.json()["testing"] is False
