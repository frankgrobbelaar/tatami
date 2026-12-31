"""The local HTTP API the app talks to.

Only the app can use it: the engine listens on 127.0.0.1, and every request must
carry the per-launch token the app passes in TATAMI_TOKEN. Each feature adds its
routes as an APIRouter in its own module, included below.
"""

import logging
import secrets
from collections.abc import AsyncGenerator, Callable
from contextlib import asynccontextmanager, closing
from datetime import datetime
from pathlib import Path
from typing import Annotated, Any

from fastapi import Depends, FastAPI, HTTPException, Request, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.trustedhost import TrustedHostMiddleware
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from tatami import __version__, db, drives, preferences, swap
from tatami.api import backups, data, health, jobs, pc, records, settings, shrink, tools
from tatami.backups import restore_asked
from tatami.care import Care
from tatami.config import DataPaths
from tatami.events import Notify
from tatami.ffmpeg import Programs
from tatami.jobs import Jobs
from tatami.library import Reader
from tatami.naming import Naming
from tatami.pc_check import PcCheck
from tatami.planning import Sampler
from tatami.rescue import Damage, damage
from tatami.tools import Tools

# The app's own pages: the installed app, and the Vite dev server in development.
APP_ORIGINS = ["http://tauri.localhost", "http://localhost:1420"]
LOCAL_HOSTS = ["127.0.0.1", "localhost"]

_bearer = HTTPBearer(auto_error=False)

log = logging.getLogger(__name__)


def create_app(
    token: str,
    paths: DataPaths,
    toolbox: Tools | None = None,
    *,
    work: bool = False,
    notify: Notify = lambda _title, _body, link=None: None,
) -> FastAPI:
    """The API, with its parts. Tests pass their own tools. `work` looks after Tatami in the
    background while the engine runs (tatami/care.py): `tatami serve` turns it on, and passes
    `notify`, which tells the app what's worth a notification."""
    expected = token.encode()

    def require_token(
        credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(_bearer)],
    ) -> None:
        given = credentials.credentials.encode() if credentials else b""
        if not secrets.compare_digest(given, expected):
            raise HTTPException(
                status.HTTP_401_UNAUTHORIZED,
                "Missing or wrong token.",
                headers={"WWW-Authenticate": "Bearer"},
            )

    def require_records(request: Request) -> None:
        """While Tatami's records are damaged, only the way back (and the health check) answers."""
        if request.app.state.damage is not None and not request.url.path.startswith(
            ("/records", "/health")
        ):
            raise HTTPException(
                status.HTTP_503_SERVICE_UNAVAILABLE,
                "Tatami's records are damaged, so it can't do that till they're back.",
            )

    @asynccontextmanager
    async def lifespan(running: FastAPI) -> AsyncGenerator[None]:
        restore_asked(paths, _now())  # a backup chosen, before anything opens it
        found = damage(paths)  # records damaged past use: nothing else can start
        running.state.damage = found
        if found is not None:
            log.error("Tatami's records are damaged: %s", found.problem)
            notify("Tatami's records are damaged", _way_back(found), link="/")
            yield
            return
        with closing(db.connect(paths.database)) as conn:
            db.migrate(conn)
            if work:  # before anything else
                drives.follow(conn)  # drives that have another letter since Tatami last ran
                swap.recover(conn, _now())  # swaps a crash cut short
            set_up = preferences.set_up(conn)
        care: Care = running.state.care
        if work:
            if set_up:  # what Setup fetches that isn't here: a tool an update added
                running.state.tools.start_missing()
            care.start()  # tonight's backup, and the daily clear-out
            running.state.pc.refresh()  # this PC checked when it needs to be
            running.state.jobs.start()  # what a stop cut short settled, then the jobs worked on
            running.state.reader.start()  # the sources read, and the plan measured
        yield
        if work:
            # The worker first: it has a video to give back, and the app waits only so long.
            running.state.jobs.stop()
            running.state.reader.stop()
            care.stop()

    app = FastAPI(
        title="Tatami engine",
        version=__version__,
        lifespan=lifespan,
    )
    app.state.paths = paths
    app.state.damage = None  # Tatami's records damaged past use, found as the engine starts
    app.state.rescued = False  # a way back was taken: the app starts the engine again
    app.state.tools = toolbox or Tools(paths)
    app.state.care = Care(paths, now=_now)
    programs = lambda: _programs(paths, app.state.tools)  # noqa: E731
    busy = lambda: app.state.jobs.has_card()  # noqa: E731 - a job has the card
    app.state.naming = Naming(paths, app.state.tools, programs, now=_now, busy=busy)
    app.state.jobs = Jobs(
        paths, programs, now=_now, notify=notify, naming=app.state.naming,
        fetch=app.state.tools.start_missing,
    )  # fmt: skip
    app.state.pc = PcCheck(paths, programs, now=_now, busy=app.state.jobs.has_card)
    app.state.sampler = Sampler(paths, programs, now=_now, busy=app.state.jobs.has_card)

    def background(stopping: Callable[[], bool]) -> bool:
        """The reader's turn, once everything's read: sound tracks named, then the plan
        measured."""
        return app.state.naming(stopping) or app.state.sampler(stopping)

    # What the reader finds or reads, the jobs in line follow (tatami/following.py).
    app.state.reader = Reader(
        paths, programs, now=_now, sample=background, on_change=app.state.jobs.keep_up,
        find_drives=drives.look,
    )  # fmt: skip
    # The middleware added last runs first: CORS answers the webview's preflight
    # checks, then only requests addressed to this PC get through.
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=LOCAL_HOSTS)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=APP_ORIGINS,
        allow_methods=["*"],
        allow_headers=["Authorization", "Content-Type"],
    )
    guarded = [Depends(require_token), Depends(require_records)]
    for part in (health, tools, settings, data, backups, records, pc, shrink, jobs):
        app.include_router(part.router, dependencies=guarded)
    return app


def _now() -> datetime:
    return datetime.now().astimezone()


def _programs(paths: DataPaths, toolbox: Tools) -> Programs | None:
    """ffmpeg and ffprobe, at the priority the owner chose."""
    with closing(db.connect(paths.database)) as conn:
        return Programs.as_chosen(toolbox, conn)


def _way_back(found: Damage) -> str:
    """What a notification says to do about damaged records."""
    if found.backup is None:
        return "Open Tatami to start again with new records."
    made = found.backup.made
    return f"Open Tatami to restore the backup from {made.day} {made:%B}, {made:%H:%M}."


def openapi_schema() -> dict[str, Any]:
    """The API's OpenAPI schema. It doesn't depend on the token or the data folder."""
    return create_app(secrets.token_hex(), DataPaths(Path())).openapi()
