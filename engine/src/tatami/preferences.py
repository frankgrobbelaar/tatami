"""The owner's preferences as the engine uses them. The API's Settings (tatami/api/settings.py) say
how they're stored: a row each in the settings table, keyed by its snake_case name, its value as
JSON. A value missing, damaged or not one Settings offers reads as its default. From Kura.
"""

import json
import sqlite3

from tatami.core.choices import (
    FORMATS,
    LEAST_SAVING,
    LEAST_SAVINGS,
    ORIGINALS,
    QUALITIES,
    WORKERS,
    Format,
    Originals,
    Quality,
    Worker,
)


def set_up(conn: sqlite3.Connection) -> bool:
    """Whether Setup's steps are done on this PC."""
    return _stored(conn, "set_up") is True


def worker(conn: sqlite3.Connection) -> Worker:
    """What does the work: the graphics card (the default) or the processor."""
    return _one_of(_stored(conn, "worker"), WORKERS, "card")


def low_priority(conn: sqlite3.Connection) -> bool:
    """Whether ffmpeg runs at below-normal priority, so the PC stays quick for everything else:
    on unless turned off."""
    return _stored(conn, "low_priority") is not False


def least_saving(conn: sqlite3.Connection) -> float:
    """The least share a copy must save to replace its original: 0.10 for the default 10%."""
    value = _stored(conn, "least_saving")
    if isinstance(value, bool) or not isinstance(value, int) or value not in LEAST_SAVINGS:
        value = LEAST_SAVING
    return value / 100


def originals(conn: sqlite3.Connection) -> Originals:
    """What becomes of a replaced original: kept for its days (the default), or deleted once its
    copy is checked and in place."""
    return _one_of(_stored(conn, "originals"), ORIGINALS, "keep")


def quality(conn: sqlite3.Connection) -> Quality:
    """The quality a shrink aims for unless another is chosen: "Looks the same"."""
    return _one_of(_stored(conn, "quality"), QUALITIES, "same")


def chosen_format(conn: sqlite3.Connection) -> Format:
    """The format a shrink makes unless another is chosen: HEVC."""
    return _one_of(_stored(conn, "format"), FORMATS, "hevc")


def name_languages(conn: sqlite3.Connection) -> bool:
    """Whether Whisper names the sound tracks that don't say their language: off unless turned
    on in Settings > Shrinking."""
    return _stored(conn, "name_languages") is True


def format_made(conn: sqlite3.Connection) -> Format:
    """The format a shrink makes with the owner's choices: AV1 whatever the format chosen when
    the processor does the work (it can't make HEVC)."""
    return "av1" if worker(conn) == "processor" else chosen_format(conn)


def _one_of[T: str](value: object, offered: tuple[T, ...], default: T) -> T:
    return next((each for each in offered if each == value), default)


def _stored(conn: sqlite3.Connection, key: str) -> object:
    row = conn.execute("SELECT value FROM settings WHERE key = ?", (key,)).fetchone()
    if row is None:
        return None
    try:
        value: object = json.loads(row["value"])
    except ValueError:
        return None
    return value
