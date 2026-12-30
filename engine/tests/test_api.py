"""The API's door: the health check, the token, this PC only, and the app's window alone."""

import pytest
from fastapi.testclient import TestClient

from tatami import __version__
from tatami.api import create_app
from tatami.config import DataPaths
from tatami.migrations import MIGRATIONS
from tests.conftest import TOKEN


def test_health_reports_version_data_folder_and_schema(client: TestClient, paths: DataPaths):
    response = client.get("/health")

    assert response.status_code == 200
    assert response.json() == {
        "status": "ok",
        "version": __version__,
        "dataDir": str(paths.root),
        "schemaVersion": len(MIGRATIONS),
    }


def test_starting_makes_the_records_on_the_first_day(paths: DataPaths):
    assert not paths.database.exists()

    with TestClient(create_app(TOKEN, paths), base_url="http://127.0.0.1"):
        pass

    assert paths.database.is_file()


def test_requests_without_the_token_are_refused(client: TestClient):
    response = client.get("/health", headers={"Authorization": ""})

    assert response.status_code == 401


def test_requests_with_a_wrong_token_are_refused(client: TestClient):
    response = client.get("/health", headers={"Authorization": "Bearer guess"})

    assert response.status_code == 401


def test_requests_addressed_to_another_host_are_refused(paths: DataPaths):
    app = create_app(TOKEN, paths)
    headers = {"Authorization": f"Bearer {TOKEN}"}
    with TestClient(app, base_url="http://tatami.example", headers=headers) as client:
        response = client.get("/health")

    assert response.status_code == 400


def test_the_app_window_may_call_the_api(client: TestClient):
    response = client.options(
        "/health",
        headers={
            "Origin": "http://tauri.localhost",
            "Access-Control-Request-Method": "GET",
            "Access-Control-Request-Headers": "authorization",
        },
    )

    assert response.status_code == 200
    assert response.headers["access-control-allow-origin"] == "http://tauri.localhost"


def test_other_web_pages_may_not(client: TestClient):
    response = client.options(
        "/health",
        headers={
            "Origin": "https://somewhere.example",
            "Access-Control-Request-Method": "GET",
        },
    )

    assert response.status_code == 400
    assert "access-control-allow-origin" not in response.headers


def test_stopping_tells_the_worker_first(paths: DataPaths, monkeypatch: pytest.MonkeyPatch):
    """The app gives the engine only a few seconds to stop, and the worker has a video to give
    back: it hears before the reader, which may be part way through a folder, is waited for."""
    app = create_app(TOKEN, paths, work=True)
    stopped: list[str] = []
    for name in ("reader", "jobs", "care"):
        part = getattr(app.state, name)
        monkeypatch.setattr(part, "start", lambda: None)
        monkeypatch.setattr(part, "stop", lambda name=name: stopped.append(name))
    monkeypatch.setattr(app.state.pc, "refresh", lambda: None)

    with TestClient(app, base_url="http://127.0.0.1"):
        pass

    assert stopped == ["jobs", "reader", "care"]
