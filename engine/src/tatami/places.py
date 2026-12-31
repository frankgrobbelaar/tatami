"""Where Tatami keeps its work and the originals it sets aside: on the same drive as the video, so
putting a copy in place, or an original aside or back, is a rename, instant and whole.

Each drive's top folder holds them, hidden: `.tatami-work` (a folder for each video being shrunk,
its pieces and its manifest) and `.tatami-quarantine\\<date>\\<path on the drive>` (originals kept
for their days). Where Tatami can't write in a drive's top folder (one locked down), the video's
own folder holds them instead: always writable when replacing the video is possible at all, as
that needs the folder written to. Tests point the top folder somewhere of their own (`root_of`).
"""

import contextlib
import hashlib
import logging
from collections.abc import Callable
from datetime import date
from pathlib import Path

from tatami.system import hide, on_drive, volume_of

log = logging.getLogger(__name__)

WORK = ".tatami-work"
QUARANTINE = ".tatami-quarantine"
_TRIAL = ".tatami-trial"


class PlaceError(Exception):
    """Nowhere on the video's drive takes Tatami's files."""


class Places:
    def __init__(self, root_of: Callable[[Path], Path] = volume_of) -> None:
        self._root_of = root_of

    def root_of(self, path: Path) -> Path:
        return self._root_of(path)

    def work_folder(self, source: Path, destination: Path) -> Path:
        """The folder a shrink of `source` works in, on `destination`'s drive: named by a digest
        of the source's path on its drive, so a shrink stopped part way finds its pieces again,
        whatever letter the drive has by then."""
        top = self._top(destination, WORK)
        work = top / _digest(on_drive(str(source)))
        before = top / _digest(str(source).casefold())  # up to 0.5.3, by its letter too
        if before.is_dir() and not work.exists():
            with contextlib.suppress(OSError):
                before.rename(work)
        return work

    def quarantine_path(self, original: Path, day: date) -> Path:
        """Where an original is kept: under its drive's quarantine, by day, at its own path on
        the drive (`D:\\.tatami-quarantine\\2026-12-22\\Videos\\Concert 2018.mkv`)."""
        top = self._top(original, QUARANTINE)
        root = self._root_of(original)
        try:
            inside = original.relative_to(root) if top.parent == root else Path(original.name)
        except ValueError:
            inside = Path(original.name)
        return top / day.isoformat() / inside

    def _top(self, path: Path, name: str) -> Path:
        """`name` in the drive's top folder, made and hidden; else in the path's own folder."""
        problem: OSError | None = None
        for base in (self._root_of(path), path.parent):
            place = base / name
            try:
                place.mkdir(parents=True, exist_ok=True)
                trial = place / _TRIAL
                trial.write_bytes(b"")
                trial.unlink()
            except OSError as error:
                problem = error
                continue
            hide(place)
            return place
        raise PlaceError(
            f"Tatami can't write on the drive of {path}, neither at its top nor beside it: "
            f"{problem}"
        )


def _digest(path: str) -> str:
    return hashlib.sha256(path.encode("utf-8")).hexdigest()[:16]
