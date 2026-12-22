"""This PC's speeds, kept in the settings ("speeds"): one for each kind of video and step
(tatami/core/speeds.py), blended after every file, so the time left is this PC's own. Before a kind
is measured its speed is the PC check's, scaled to the video's pixels (`speed_of`).
"""

import json
import sqlite3
from typing import cast

from tatami.core.fields import Json
from tatami.core.speeds import Kind, Speed, blend, speeds_from, speeds_to

_KEY = "speeds"


def kept(conn: sqlite3.Connection) -> dict[str, Speed]:
    row = conn.execute("SELECT value FROM settings WHERE key = ?", (_KEY,)).fetchone()
    try:
        found: object = json.loads(row["value"]) if row else {}
    except ValueError:
        return {}
    return speeds_from(cast("Json", found)) if isinstance(found, dict) else {}


def learn(conn: sqlite3.Connection, kind: Kind, measured: float) -> Speed:
    """A file's measured speed for one step, blended into the one kept for its kind."""
    speeds = kept(conn)
    speeds[kind.key] = blend(speeds.get(kind.key), measured)
    _save(conn, speeds)
    return speeds[kind.key]


def speed_of(conn: sqlite3.Connection, kind: Kind, guess: float | None) -> Speed | None:
    """The speed kept for a kind, else `guess` (from the PC check) as a guess, else None."""
    found = kept(conn).get(kind.key)
    if found is not None:
        return found
    return Speed(guess, 0) if guess else None


def forget(conn: sqlite3.Connection) -> None:
    """Back to the PC check's guesses: the speeds were another graphics card's."""
    with conn:
        conn.execute("DELETE FROM settings WHERE key = ?", (_KEY,))


def _save(conn: sqlite3.Connection, speeds: dict[str, Speed]) -> None:
    with conn:
        conn.execute(
            "INSERT INTO settings (key, value) VALUES (?, ?) "
            "ON CONFLICT (key) DO UPDATE SET value = excluded.value",
            (_KEY, json.dumps(speeds_to(speeds))),
        )
