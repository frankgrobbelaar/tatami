"""The daily clear-out: an original kept in quarantine is deleted once its days are up (7,
`DAYS_KEPT`). Only files the journal put in a quarantine's day folder are ever deleted here,
whatever the records say: a path outside one is left alone. Folders it empties go too.
"""

import logging
import sqlite3
from datetime import datetime, timedelta
from pathlib import Path

from tatami.core.choices import DAYS_KEPT
from tatami.places import QUARANTINE
from tatami.system import writable

log = logging.getLogger(__name__)


def clear_out(conn: sqlite3.Connection, now: datetime, days: int = DAYS_KEPT) -> int:
    """Deletes the originals kept `days` days since their copies took their places; how many it
    deleted."""
    rows = conn.execute(
        "SELECT id, quarantine, done_at FROM swaps "
        "WHERE kind = 'replace' AND state = 'done' AND keep = 'week' AND done_at IS NOT NULL"
    ).fetchall()
    cleared = 0
    for row in rows:
        try:
            due = datetime.fromisoformat(row["done_at"]) + timedelta(days=days) <= now
        except ValueError:
            due = False
        if not due:
            continue
        path = Path(row["quarantine"]) if row["quarantine"] else None
        if path is None or not in_quarantine(path):
            log.warning("Swap %s's original isn't in a quarantine, so it's left alone", row["id"])
            continue
        try:
            if path.exists():
                writable(path).unlink()
                cleared += 1
            tidy(path.parent)
        except OSError as error:
            log.warning("Couldn't clear out %s: %s", path, error)
            continue
        with conn:
            conn.execute(
                "UPDATE swaps SET state = 'cleared', cleared_at = ? WHERE id = ?",
                (now.isoformat(), row["id"]),
            )
    if cleared:
        log.info("Cleared out %s originals whose days were up", cleared)
    return cleared


def in_quarantine(path: Path) -> bool:
    """Whether a path is inside a quarantine's day folder (`.tatami-quarantine\\2026-12-22\\…`)."""
    parts = path.parts
    for place, part in enumerate(parts[:-2]):
        if part.casefold() == QUARANTINE and _is_day(parts[place + 1]):
            return True
    return False


def _is_day(name: str) -> bool:
    try:
        datetime.strptime(name, "%Y-%m-%d")
    except ValueError:
        return False
    return True


def tidy(folder: Path) -> None:
    """Removes folders an original's going left empty (the clear-out, a put back, or deleting it
    once its copy is in place), up to the quarantine itself."""
    while folder.name.casefold() != QUARANTINE and in_quarantine(folder / "x"):
        try:
            folder.rmdir()
        except OSError:
            return  # not empty
        folder = folder.parent
