"""Work nothing will carry on from. A shrink keeps its pieces so that a stop loses one at most
(docs/stack/shrinking.md), and a video that then leaves its job (moved, renamed or deleted), fails
for good, or whose job is over, leaves them behind: gigabytes, on the drives Tatami is there to
make room on. The daily care clears out a work folder once it's a week old and no job in line
holds its video.

Only a folder inside a `.tatami-work` that holds a manifest of Tatami's is ever touched, and only
on the drives and in the folders Tatami has videos in.
"""

import json
import logging
import shutil
import sqlite3
from collections.abc import Callable
from datetime import datetime, timedelta
from pathlib import Path, PureWindowsPath
from typing import Any, cast

from tatami import library
from tatami.core import manifest as manifests
from tatami.places import WORK, Places
from tatami.system import on_drive

log = logging.getLogger(__name__)

DAYS_LEFT = 7  # how long work no job holds is kept, for a Run again to carry on from
MANIFEST = "manifest.json"  # as tatami/shrink.py writes it


def clear(
    conn: sqlite3.Connection,
    now: datetime,
    places: Places | None = None,
    *,
    days: int = DAYS_LEFT,
    connected: Callable[[str], bool] = library.connected,
) -> int:
    """Deletes the work folders last written `days` ago or more whose video no job in line
    holds; how many it deleted. `connected` says whether a path's drive is there now."""
    cleared = 0
    for top in _tops(conn, places or Places(), connected):
        for work in _folders(top):
            video = _video(work)
            if video is None or not _old(work, now, days):
                continue
            # Asked each time, as a job may just have begun; and by where the video is on its
            # drive, which may have had another letter when the work began.
            if on_drive(video) in {on_drive(each) for each in library.in_jobs(conn)}:
                continue
            try:
                shutil.rmtree(work)
            except OSError as error:
                log.warning("Couldn't clear out the work left in %s: %s", work, error)
                continue
            cleared += 1
    if cleared:
        log.info("Cleared out %s work folders nothing will carry on from", cleared)
    return cleared


def _tops(conn: sqlite3.Connection, places: Places, connected: Callable[[str], bool]) -> list[Path]:
    """The `.tatami-work` folders there are where Tatami puts them: at the top of each drive it
    has videos on, and beside the videos themselves (where a drive's top can't be written)."""
    folders = {str(row[0]) for row in conn.execute("SELECT DISTINCT folder FROM files")}
    folders |= {str(Path(row[0]).parent) for row in conn.execute("SELECT path FROM job_files")}
    for row in conn.execute("SELECT choices FROM jobs"):  # where the copies went, when to a folder
        folder = cast("dict[str, Any]", json.loads(row[0])).get("folder")
        if folder:
            folders.add(str(folder))
    there: dict[str, bool] = {}
    tops: set[Path] = set()
    for each in folders:
        drive = PureWindowsPath(each).anchor
        if drive not in there:
            there[drive] = connected(each)
        if not there[drive]:
            continue
        path = Path(each)
        tops.add(path / WORK)
        try:
            tops.add(places.root_of(path) / WORK)
        except OSError:
            continue
    return sorted(top for top in tops if _is_dir(top))


def _folders(top: Path) -> list[Path]:
    try:
        return sorted(each for each in top.iterdir() if each.is_dir())
    except OSError:
        return []


def _video(work: Path) -> str | None:
    """The video a work folder is for, by its manifest; None when it holds none of Tatami's."""
    try:
        data: object = json.loads((work / MANIFEST).read_text(encoding="utf-8"))
    except OSError, ValueError:
        return None
    if not isinstance(data, dict):
        return None
    found = manifests.from_json(cast("manifests.Json", data))
    return found.source.path if found is not None else None


def _old(work: Path, now: datetime, days: int) -> bool:
    """Whether nothing in the folder was written for `days`: a piece being made is fresh."""
    try:
        newest = max(each.stat().st_mtime for each in work.iterdir())
    except OSError, ValueError:
        return False
    return datetime.fromtimestamp(newest, now.tzinfo) <= now - timedelta(days=days)


def _is_dir(path: Path) -> bool:
    try:
        return path.is_dir()
    except OSError:
        return False
