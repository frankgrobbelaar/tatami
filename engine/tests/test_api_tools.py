"""GET /tools and POST /tools/{id}/download: ffmpeg on first run, through the API."""

import hashlib
import io
from collections.abc import Iterator
from dataclasses import replace

import pytest
from fastapi.testclient import TestClient

from tatami.api import create_app
from tatami.config import DataPaths
from tatami.tools import Tools, manifest
from tests.conftest import TOKEN
from tests.test_tools import BUILD


@pytest.fixture
def toolbox(paths: DataPaths) -> Tools:
    ffmpeg = next(item for item in manifest() if item.id == "ffmpeg")
    item = replace(ffmpeg, size=len(BUILD), sha256=hashlib.sha256(BUILD).hexdigest())
    return Tools(paths, items=(item,), fetch=lambda url: io.BytesIO(BUILD))


@pytest.fixture
def api(paths: DataPaths, toolbox: Tools) -> Iterator[TestClient]:
    app = create_app(TOKEN, paths, toolbox)
    headers = {"Authorization": f"Bearer {TOKEN}"}
    with TestClient(app, base_url="http://127.0.0.1", headers=headers) as client:
        yield client


def test_the_tools_say_what_they_are_and_that_ffmpeg_is_still_to_fetch(api: TestClient):
    response = api.get("/tools")

    assert response.status_code == 200
    [ffmpeg] = response.json()
    assert ffmpeg == {
        "id": "ffmpeg",
        "name": "ffmpeg",
        "version": "9.1",
        "purpose": (
            "Reads your videos, shrinks them on the graphics card or the processor, and checks "
            "every copy against its original. Tatami fetches it the first time it starts."
        ),
        "licence": "LGPL-3.0-or-later",
        "size": len(BUILD),
        "when": "setup",
        "state": "missing",
        "done": 0,
        "problem": None,
    }


def test_downloading_ffmpeg_makes_it_ready(api: TestClient, toolbox: Tools):
    started = api.post("/tools/ffmpeg/download")
    toolbox.wait("ffmpeg", timeout=10)

    assert started.status_code == 202
    assert started.json()["id"] == "ffmpeg"
    assert api.get("/tools").json()[0]["state"] == "ready"


def test_an_unknown_tool_is_named_in_the_answer(api: TestClient):
    response = api.post("/tools/winamp/download")

    assert response.status_code == 404
    assert response.json() == {"detail": "Tatami doesn't download anything called winamp."}


def test_the_engine_offers_what_it_fetches_itself_and_not_the_installers(paths: DataPaths):
    app = create_app(TOKEN, paths, Tools(paths))
    headers = {"Authorization": f"Bearer {TOKEN}"}
    with TestClient(app, base_url="http://127.0.0.1", headers=headers) as client:
        listed = client.get("/tools").json()

    assert [(tool["id"], tool["when"]) for tool in listed] == [
        ("ffmpeg", "setup"),
        ("dovi-tool", "setup"),
        ("hdr10plus-tool", "setup"),
        ("whisper-small", "asked"),  # once "Name sound tracks that have no language" is on
    ]
