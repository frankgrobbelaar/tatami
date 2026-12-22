"""Tatami's command line. The app runs `tatami serve`; the uninstaller runs `tatami export`."""

import faulthandler
import json
import logging
import os
import socket
import sys
import threading
from logging.handlers import TimedRotatingFileHandler
from pathlib import Path
from typing import Annotated

import typer
import uvicorn

from tatami import __version__, commands, events
from tatami.api import create_app, openapi_schema
from tatami.config import DataPaths
from tatami.export import export_data
from tatami.system import end_programs_with_engine

app = typer.Typer(help="Tatami's engine.", no_args_is_help=True, add_completion=False)
commands.register(app)  # probe, search, shrink, put-back and pc-check (tatami/commands.py)


@app.command()
def version() -> None:
    """Print the engine's version."""
    typer.echo(__version__)


@app.command()
def serve(
    port: Annotated[int, typer.Option(help="Port on 127.0.0.1; 0 picks a free one.")] = 0,
    watch_stdin: Annotated[
        bool, typer.Option(help="Stop when stdin closes. The app holds it open while it runs.")
    ] = False,
) -> None:
    """Run the local API for the Tatami app.

    Prints one JSON line, {"event": "ready", "port": N}, once it accepts connections.
    """
    token = os.environ.get("TATAMI_TOKEN")
    if not token:
        typer.echo(
            "TATAMI_TOKEN is not set. The Tatami app sets it when it starts the engine.", err=True
        )
        raise typer.Exit(2)
    paths = DataPaths.default()
    _log_to_file(paths)
    end_programs_with_engine()  # no program it starts outlives it, however it ends

    sock = socket.socket()
    sock.bind(("127.0.0.1", port))
    sock.listen()  # early requests wait in the queue until the server is up
    # While it runs, the engine looks after Tatami in the background (tonight's backup).
    app = create_app(token, paths, work=True, notify=events.notify)
    # A stop waits this long for open answers to end, then ends them, so Tatami's care stops
    # cleanly before the app's patience runs out.
    config = uvicorn.Config(app, log_config=None, access_log=False, timeout_graceful_shutdown=2)
    server = uvicorn.Server(config)
    if watch_stdin:
        stop = threading.Thread(target=stop_when_stdin_closes, args=(server,), daemon=True)
        stop.start()
    typer.echo(json.dumps({"event": "ready", "port": sock.getsockname()[1]}))
    server.run(sockets=[sock])  # one that can't start (its records damaged) ends with 3


@app.command()
def export(folder: Annotated[Path, typer.Argument(help="Folder to write the zip into.")]) -> None:
    """Export everything Tatami knows to one zip in FOLDER."""
    try:
        archive = export_data(DataPaths.default(), folder)
    except Exception as error:
        typer.echo(f"The export failed: {error}", err=True)
        raise typer.Exit(1) from error
    if archive is None:
        typer.echo("Tatami has no data yet, so there is nothing to export.")
    else:
        typer.echo(f"Saved Tatami's data to {archive}")


@app.command()
def openapi(path: Annotated[Path, typer.Argument(help="Where to write the schema.")]) -> None:
    """Write the API's OpenAPI schema: the contract the app's engine types follow."""
    path.write_text(json.dumps(openapi_schema(), indent=2) + "\n", encoding="utf-8", newline="\n")


def stop_when_stdin_closes(server: uvicorn.Server) -> None:
    """Stops the engine once the app exits and its end of the pipe closes. Read straight from
    the pipe, with no buffer between: Python can't end cleanly while a thread holds one."""
    stdin = sys.stdin.fileno()
    while os.read(stdin, 4096):
        pass
    server.should_exit = True


def _log_to_file(paths: DataPaths) -> None:
    """The engine's log, a file a day in the data folder's logs, the last 30 days kept; and
    crash.log beside it, where a library crashing (an access violation, say), which ends the
    engine before Python can log anything, leaves where each thread was."""
    paths.logs.mkdir(parents=True, exist_ok=True)
    handler = TimedRotatingFileHandler(
        paths.logs / "engine.log", when="midnight", backupCount=30, encoding="utf-8"
    )
    handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s"))
    logging.basicConfig(level=logging.INFO, handlers=[handler])
    crashes = (paths.logs / "crash.log").open("a", encoding="utf-8")  # kept open for good
    faulthandler.enable(crashes, all_threads=True)
