"""Naming the sound tracks that don't say their language, for "Only these languages"
(docs/stack/whisper.md): with "Name sound tracks that have no language" on in Settings > Shrinking
and Whisper downloaded, Whisper listens to three short windows of each such track
(tatami/core/whisper.py) and names its language when it's sure, else says it couldn't tell. What
it says is kept with the video as read (the `named` table), so a track is named once.

It runs in the background between the reader's other work, never while a job has the card (the
videos ticked first), and a job names any track it still needs before deciding what to keep. One
track at a time, whichever asks: the model is loaded when first needed and let go once it hasn't
been used for a minute.
"""

import json
import logging
import sqlite3
import threading
import time
from collections.abc import Callable
from contextlib import closing
from dataclasses import replace
from datetime import datetime
from pathlib import Path
from typing import cast

import numpy as np

from tatami import db, library, preferences, probe
from tatami.config import DataPaths
from tatami.core.facts import facts_from_json
from tatami.core.fields import Json
from tatami.core.languages import canonical, from_whisper
from tatami.core.media import Media, Stream
from tatami.core.ticks import at_or_inside
from tatami.core.whisper import SAMPLE_RATE, WINDOW, verdict, windows
from tatami.ffmpeg import FfmpegError, Programs, Stopped, run_checked
from tatami.tools import Tools
from tatami.whisper import Hearing, Whisper, WhisperError

log = logging.getLogger(__name__)

MODEL = "whisper-small"  # its download (downloads.json)
IDLE = 60.0  # seconds unused after which the model is let go
_LEAST = SAMPLE_RATE  # samples a window needs for Whisper to hear anything: a second


class Naming:
    def __init__(
        self,
        paths: DataPaths,
        toolbox: Tools,
        programs: Callable[[], Programs | None],
        *,
        now: Callable[[], datetime],
        busy: Callable[[], bool] = lambda: False,
        load: Callable[[Path], Hearing] = Whisper,
    ) -> None:
        """`busy` says whether a job has the card (the background waits); `load` loads Whisper
        from its folder (tests pass a stand-in)."""
        self._paths = paths
        self._toolbox = toolbox
        self._programs = programs
        self._now = now
        self._busy = busy
        self._load = load
        self._lock = threading.RLock()
        self._model: Hearing | None = None
        self._used = 0.0
        self._failed: set[int] = set()  # videos the background couldn't name, this run

    def on(self, conn: sqlite3.Connection) -> bool:
        """Whether tracks are named: turned on, and Whisper here."""
        return preferences.name_languages(conn) and self._toolbox.folder(MODEL) is not None

    def names(
        self,
        conn: sqlite3.Connection,
        programs: Programs,
        video_id: int,
        path: Path,
        media: Media,
        stop: Callable[[], bool] = lambda: False,
    ) -> dict[int, str | None]:
        """Each sound track of `media` that doesn't say its language, as Whisper names it (None:
        it couldn't tell), by track: those named before as they were, the rest named now. None
        at all while naming is off; only those named before till Whisper is here. A track Whisper
        can't hear now (it wouldn't load, the sound can't be read) stays unnamed and is kept."""
        if not preferences.name_languages(conn):
            return {}
        found = known(conn, video_id)
        folder = self._toolbox.folder(MODEL)
        if folder is None:
            return found
        for stream in unnamed(media, found):
            try:
                found[stream.index] = self._name(
                    conn, programs, video_id, path, media, stream, folder, stop
                )
            except (FfmpegError, OSError) as error:  # its sound can't be read: the next may
                log.warning("Couldn't hear %s's track %s: %s", path.name, stream.index, error)
            except WhisperError as error:  # Whisper itself: none of the rest can be heard now
                log.warning("Whisper couldn't name %s's tracks: %s", path.name, error)
                break
        return found

    def __call__(self, stopping: Callable[[], bool]) -> bool:
        """Names the next video's tracks in the background (the reader's turn); False when
        there's none to name now."""
        if self._busy():
            self.let_go_when_idle()  # a job may have used it: its memory back once it hasn't
            return False
        with closing(db.connect(self._paths.database)) as conn:
            if not self.on(conn):
                self.release()
                return False
            programs = self._programs()
            found = next_to_name(conn, self._failed) if programs is not None else None
            if programs is None or found is None:
                self.let_go_when_idle()
                return False
            video_id, path = found
            try:
                media = probe.remembered(conn, programs, Path(path), self._now())[1]
                before = known(conn, video_id)
                after = self.names(
                    conn, replace(programs, low=True), video_id, Path(path), media,
                    lambda: self._busy() or stopping(),
                )  # fmt: skip
            except Stopped:
                return False
            except (FfmpegError, OSError) as error:
                log.warning("Couldn't name the sound tracks of %s: %s", path, error)
                after = before = {}
            if len(after) == len(before):  # nothing more came of it: not tried again this run
                self._failed.add(video_id)
        return True

    def release(self) -> None:
        """Lets Whisper go, freeing the graphics card's memory."""
        with self._lock:
            self._model = None

    def let_go_when_idle(self) -> None:
        with self._lock:
            if self._model is not None and time.monotonic() - self._used > IDLE:
                self._model = None

    def _name(
        self,
        conn: sqlite3.Connection,
        programs: Programs,
        video_id: int,
        path: Path,
        media: Media,
        stream: Stream,
        folder: Path,
        stop: Callable[[], bool],
    ) -> str | None:
        length = float(stream.duration or media.duration or 0)
        heard: list[dict[str, float]] = []
        for start in windows(length):
            if stop():
                raise Stopped
            audio = sound(programs, path, stream.index, start, stop)
            if audio.size >= _LEAST:
                heard.append(self._hear(folder, audio))
        code, share = verdict(heard)
        language = from_whisper(code) if code is not None else None
        with conn:
            conn.execute(
                "INSERT INTO named (video_id, track, language, share, named_at) "
                "VALUES (?, ?, ?, ?, ?) ON CONFLICT (video_id, track) DO UPDATE SET "
                "language = excluded.language, share = excluded.share, "
                "named_at = excluded.named_at",
                (video_id, stream.index, language, share, self._now().isoformat()),
            )
        log.info(
            "Whisper named %s's track %s: %s (%.0f%%)",
            path.name, stream.index, language or "couldn't tell", share * 100,
        )  # fmt: skip
        return language

    def _hear(self, folder: Path, audio: np.ndarray) -> dict[str, float]:
        with self._lock:
            if self._model is None:
                try:
                    self._model = self._load(folder)
                except WhisperError:
                    self._toolbox.broken(MODEL)  # downloaded again when next asked for
                    raise
            self._used = time.monotonic()
            return self._model.shares(audio)


def known(conn: sqlite3.Connection, video_id: int) -> dict[int, str | None]:
    """The languages Whisper named for a video's tracks, by track."""
    return {
        int(row["track"]): row["language"]
        for row in conn.execute("SELECT track, language FROM named WHERE video_id = ?", (video_id,))
    }


def unnamed(media: Media, named: dict[int, str | None]) -> list[Stream]:
    """A video's sound tracks that don't say their language and Whisper hasn't heard."""
    return [
        stream
        for stream in media.audio
        if canonical(stream.language) is None and stream.index not in named
    ]


def next_to_name(conn: sqlite3.Connection, skipped: set[int]) -> tuple[int, str] | None:
    """The next video under the sources with a sound track to name (its probe's row and path):
    the ticked ones first, then by path. Videos in `skipped` aren't, nor is one whose drive isn't
    connected: it waits for it."""
    reach = library.Reach(library.sources(conn))
    ticked = [row["path"] for row in conn.execute("SELECT path FROM ticks")]
    named = library.named_tracks(conn)
    waiting: list[tuple[bool, str, int]] = []
    for row in conn.execute(
        "SELECT path, video_id, facts FROM files WHERE facts IS NOT NULL AND video_id IS NOT NULL"
    ):
        video_id = int(row["video_id"])
        facts = facts_from_json(_json(row["facts"])) if video_id not in skipped else None
        if facts is None:
            continue
        silent = {
            track.index
            for track in facts.tracks
            if track.kind == "audio" and track.language is None
        }
        if silent and not silent <= named.get(video_id, {}).keys():
            chosen = any(at_or_inside(row["path"], each) for each in ticked)
            waiting.append((not chosen, row["path"], video_id))
    return next(
        ((video_id, path) for _, path, video_id in sorted(waiting) if reach.there(path)), None
    )


def sound(
    programs: Programs, path: Path, track: int, start: float, stop: Callable[[], bool]
) -> np.ndarray:
    """A window of a video's sound track (`track`, its index in the file) from `start` seconds,
    as Whisper hears sound: 16 kHz, one channel, as floats, up to 30 seconds."""
    command = [
        *programs.ffmpeg,
        *("-nostdin", "-v", "error", "-ss", f"{start:.3f}", "-t", str(WINDOW), "-i", str(path)),
        *("-map", f"0:{track}", "-ac", "1", "-ar", str(SAMPLE_RATE), "-f", "f32le", "-"),
    ]
    ran = run_checked(programs, command, "Reading its sound", stop=stop)
    data = ran.data
    return np.frombuffer(data[: len(data) // 4 * 4], np.float32)


def _json(text: str) -> Json:
    try:
        found: object = json.loads(text)
    except ValueError:
        return {}
    return cast("Json", found) if isinstance(found, dict) else {}
