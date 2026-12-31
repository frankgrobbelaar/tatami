"""The daily clear-out: an original kept in quarantine is deleted once its days are up (7,
`DAYS_KEPT`). Only files the journal put in a quarantine's day folder are ever deleted here,
whatever the records say: a path outside one is left alone. Folders it empties go too. An
original on a drive that isn't connected (another may have its letter) waits for it: it's deleted
on the first day the drive is there.
"""

import logging
import sqlite3
from collections.abc import Callable, Mapping
from datetime import datetime, timedelta
from pathlib import Path

from tatami import library, system
from tatami.core.choices import DAYS_KEPT
from tatami.places import QUARANTINE
from tatami.system import writable

log = logging.getLogger(__name__)


def clear_out(
    conn: sqlite3.Connection,
    now: datetime,
    days: int = DAYS_KEPT,
    *,
    connected: Callable[[str], bool] = library.connected,
) -> int:
    """Deletes the originals kept `days` days since their copies took their places; how many it
    deleted. `connected` says whether a path's drive is there now."""
    drives = system.volumes()
    _still_there(conn, drives)
    rows = conn.execute(
        "SELECT id, quarantine, done_at, volume FROM swaps "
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
        if not connected(str(path)) or not system.same_drive(str(path), row["volume"], drives):
            continue  # its drive isn't connected: on the first day it is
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


def _still_there(conn: sqlite3.Connection, drives: Mapping[str, str]) -> None:
    """Originals written off as cleared that are still in their quarantine are kept ones again,
    for the clear-out to delete: up to 0.4.0 an original whose drive wasn't connected on its day
    was marked cleared, and stayed on the drive for good. Not one in the quarantine of a disk
    that's a copy of its own (`drives` are those there now)."""
    rows = conn.execute(
        "SELECT id, quarantine, volume FROM swaps WHERE kind = 'replace' AND state = 'cleared' "
        "AND keep = 'week' AND quarantine IS NOT NULL"
    ).fetchall()
    found = [
        row["id"]
        for row in rows
        if in_quarantine(Path(row["quarantine"]))
        and system.same_drive(row["quarantine"], row["volume"], drives)
        and Path(row["quarantine"]).is_file()
    ]
    with conn:
        for swap_id in found:
            conn.execute(
                "UPDATE swaps SET state = 'done', cleared_at = NULL WHERE id = ?", (swap_id,)
            )
    if found:
        log.info("%s originals marked cleared are still kept: clearing them out", len(found))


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
