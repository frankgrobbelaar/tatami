import json
import os
import subprocess
import sys
from contextlib import closing
from pathlib import Path

import httpx2
import pytest
from typer.testing import CliRunner

from tatami import __version__, db
from tatami.cli import app, stop_when_stdin_closes
from tatami.config import DataPaths
from tests.conftest import TOKEN

runner = CliRunner()


def test_version_prints_the_engine_version():
    result = runner.invoke(app, ["version"])

    assert result.exit_code == 0
    assert result.stdout.strip() == __version__


def test_serve_needs_the_token_from_the_app(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.delenv("TATAMI_TOKEN", raising=False)

    result = runner.invoke(app, ["serve"])

    assert result.exit_code == 2
    assert "TATAMI_TOKEN is not set" in result.stderr


def _engine() -> list[str]:
    """The engine from source, or the bundled build when TATAMI_ENGINE_EXE names it."""
    if bundled := os.environ.get("TATAMI_ENGINE_EXE"):
        return [str(Path(bundled).resolve())]
    return [sys.executable, "-m", "tatami"]


def _logs(home: Path) -> str:
    """What an engine that ended badly logged: its log, and where a crash left each thread."""
    return "\n".join(
        f"{log.name}:\n{log.read_text(encoding='utf-8')}"
        for log in (home / "logs" / "engine.log", home / "logs" / "crash.log")
        if log.is_file()
    )


def test_serve_announces_its_port_and_stops_when_the_app_goes_away(tmp_path: Path):
    """The handshake the app's shell relies on (see app/src-tauri/src/engine.rs). CI runs this
    against the bundled engine too, naming it in TATAMI_ENGINE_EXE."""
    home = tmp_path / "Tatami"
    env = {**os.environ, "TATAMI_TOKEN": TOKEN, "TATAMI_DATA_DIR": str(home)}
    command = [*_engine(), "serve", "--watch-stdin"]
    with subprocess.Popen(
        command, env=env, stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True
    ) as engine:
        assert engine.stdin is not None
        assert engine.stdout is not None
        ready = json.loads(engine.stdout.readline())
        assert ready["event"] == "ready"

        try:
            response = httpx2.get(
                f"http://127.0.0.1:{ready['port']}/health",
                headers={"Authorization": f"Bearer {TOKEN}"},
                timeout=30,
            )
        except httpx2.TransportError as error:  # it went away: how it ended, and its log, say why
            try:
                ended = engine.wait(timeout=10)
            except subprocess.TimeoutExpired:
                engine.kill()
                ended = "still running"
            pytest.fail(
                f"The engine didn't answer ({error!r}); it ended with {ended}.\n{_logs(home)}"
            )
        assert response.status_code == 200

        engine.stdin.close()
        assert engine.wait(timeout=30) == 0, _logs(home)

    assert (home / "logs" / "engine.log").is_file()  # it logs in its data folder


def test_a_crash_inside_a_library_leaves_where_each_thread_was(tmp_path: Path):
    """A library crashing (an access violation, say) ends the engine before Python can log it:
    crash.log, beside the engine's log, says where it was."""
    crashing = (
        "import faulthandler; from pathlib import Path; from tatami.cli import _log_to_file; "
        "from tatami.config import DataPaths; "
        f"_log_to_file(DataPaths(Path({str(tmp_path)!r}))); faulthandler._read_null()"
    )

    ended = subprocess.run([sys.executable, "-c", crashing], capture_output=True, timeout=60)

    assert ended.returncode != 0
    said = (tmp_path / "logs" / "crash.log").read_text(encoding="utf-8")
    assert "Windows fatal exception: access violation" in said
    assert "Current thread" in said  # and where it was


def test_the_app_going_stops_the_engine(monkeypatch: pytest.MonkeyPatch):
    class Stdin:
        def fileno(self) -> int:
            return 0

    class Server:
        should_exit = False

    def closed(_fd: int, _size: int) -> bytes:
        return b""  # the app's end of the pipe closed

    monkeypatch.setattr("tatami.cli.sys.stdin", Stdin())
    monkeypatch.setattr("tatami.cli.os.read", closed)
    server = Server()

    stop_when_stdin_closes(server)  # type: ignore[arg-type]

    assert server.should_exit


def test_an_engine_with_damaged_records_stays_up_to_offer_the_way_back(tmp_path: Path):
    """Its records damaged past opening: it starts anyway, answering only what the way back
    needs, and ends when the app goes away."""
    home = tmp_path / "Tatami"
    home.mkdir()
    (home / "tatami.db").write_bytes(b"not a database at all" * 200)
    env = {**os.environ, "TATAMI_TOKEN": TOKEN, "TATAMI_DATA_DIR": str(home)}
    command = [*_engine(), "serve", "--watch-stdin"]
    with subprocess.Popen(
        command, env=env, stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True
    ) as engine:
        assert engine.stdin is not None
        assert engine.stdout is not None
        ready = json.loads(engine.stdout.readline())
        found = httpx2.get(
            f"http://127.0.0.1:{ready['port']}/records",
            headers={"Authorization": f"Bearer {TOKEN}"},
            timeout=30,
        ).json()

        engine.stdin.close()
        assert engine.wait(timeout=30) == 0

    assert found == {
        "problem": "file is not a database",
        "badRead": False,
        "backup": None,
        "made": None,
    }


def test_an_engine_that_cant_start_says_so_and_ends_cleanly(tmp_path: Path):
    """Its records from a newer Tatami: it announced its port, then couldn't start."""
    home = tmp_path / "Tatami"
    home.mkdir()
    with closing(db.connect(home / "tatami.db")) as conn:
        conn.execute("PRAGMA user_version = 999")
    env = {**os.environ, "TATAMI_TOKEN": TOKEN, "TATAMI_DATA_DIR": str(home)}
    command = [*_engine(), "serve", "--watch-stdin"]
    with subprocess.Popen(
        command,
        env=env,
        stdin=subprocess.PIPE,  # held open, as the app holds it, while the engine ends
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    ) as engine:
        assert engine.stdout is not None
        assert engine.stderr is not None
        engine.stdout.read()
        said = engine.stderr.read()
        code = engine.wait(timeout=60)

    assert code == 3  # uvicorn's for a start that failed: an ending, not a crash
    assert "Fatal Python error" not in said


def test_export_says_when_there_is_nothing_yet(monkeypatch: pytest.MonkeyPatch, tmp_path: Path):
    monkeypatch.setenv("TATAMI_DATA_DIR", str(tmp_path / "Tatami"))

    result = runner.invoke(app, ["export", str(tmp_path / "exports")])

    assert result.exit_code == 0
    assert result.stdout.strip() == "Tatami has no data yet, so there is nothing to export."


def test_export_says_where_it_saved_the_zip(monkeypatch: pytest.MonkeyPatch, tmp_path: Path):
    monkeypatch.setenv("TATAMI_DATA_DIR", str(tmp_path / "Tatami"))
    with closing(db.connect(DataPaths.default().database)) as conn:
        db.migrate(conn)

    result = runner.invoke(app, ["export", str(tmp_path / "exports")])

    assert result.exit_code == 0
    assert result.stdout.startswith(f"Saved Tatami's data to {tmp_path / 'exports'}")


def test_openapi_writes_the_contract(tmp_path: Path):
    result = runner.invoke(app, ["openapi", str(tmp_path / "openapi.json")])

    assert result.exit_code == 0
    written = json.loads((tmp_path / "openapi.json").read_text(encoding="utf-8"))
    assert written["info"]["title"] == "Tatami engine"
