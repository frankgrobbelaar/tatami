"""Looking after Tatami while it's open, on a background thread: tonight's backup of its records,
from 03:00 or the first chance after (tatami/backups.py), and each day's clear-out of the
originals whose days are up (tatami/quarantine.py) and of the work nothing will carry on from
(tatami/leftovers.py). The engine's log keeps its last 30 days by itself (tatami/cli.py).
"""

import logging
import threading
from collections.abc import Callable
from contextlib import closing
from datetime import date, datetime, timedelta

from tatami import backups, db, drives, jobs, leftovers, quarantine
from tatami.backups import BackupError
from tatami.config import DataPaths
from tatami.places import Places

log = logging.getLogger(__name__)

EVERY = 300.0  # seconds between looks
_REST = timedelta(hours=1)  # after a backup fails, before it's tried again


class Care:
    def __init__(
        self, paths: DataPaths, *, now: Callable[[], datetime], places: Places | None = None
    ) -> None:
        self._paths = paths
        self._now = now
        self._places = places  # where each drive's work is; tests give a folder of their own
        self._resting_until: datetime | None = None  # after a backup failed
        self._cleared_on: date | None = None  # the day the clear-out last ran
        self._wake = threading.Event()
        self._stopping = threading.Event()
        self._thread: threading.Thread | None = None

    def start(self) -> None:
        """Looks after what's due now, then every few minutes until `stop`."""
        self._thread = threading.Thread(target=self._loop, name="care", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stopping.set()
        self._wake.set()
        if self._thread is not None:
            self._thread.join(timeout=10)

    def look_after(self) -> None:
        """Does what's due: the day's clear-out, and tonight's backup unless the last try failed
        within the hour."""
        now = self._now()
        if self._cleared_on != now.date():
            self._clear_out(now)
        if self._resting_until is not None and now < self._resting_until:
            return
        if backups.due(self._paths, now):
            try:
                backups.back_up(self._paths, now)
            except BackupError as error:
                log.warning("%s", error)
                self._resting_until = now + _REST

    def _clear_out(self, now: datetime) -> None:
        """Deletes the originals whose days are up and the work nothing will carry on from,
        and forgets the jobs' records older than Settings keeps, once a day."""
        try:
            with closing(db.connect(self._paths.database)) as conn:
                drives.look(conn)  # an original kept may be under another letter now
                quarantine.clear_out(conn, now)
                leftovers.clear(conn, now, self._places)
                jobs.forget_old(conn, now)
        except Exception:  # the backup still runs
            log.exception("The clear-out hit a problem")
        self._cleared_on = now.date()

    def _loop(self) -> None:
        while True:
            try:
                self.look_after()
            except Exception:  # care must outlive any one problem
                log.exception("Looking after Tatami hit a problem")
            self._wake.wait(EVERY)
            self._wake.clear()
            if self._stopping.is_set():
                return
