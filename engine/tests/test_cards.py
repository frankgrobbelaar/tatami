"""A finished video's card: what it says became of the original kept 7 days."""

import sqlite3
from pathlib import Path

import pytest

from tatami import jobs, library
from tatami.api.jobs import FileCard, card_of
from tatami.config import DataPaths
from tatami.ffmpeg import Programs
from tests.working import DAY, MB, Clock, a_job_of


def _card(
    conn: sqlite3.Connection,
    videos: Path,
    paths: DataPaths,
    kept_at: Path,
    state: str = "done",
    volume: str | None = None,
) -> FileCard:
    """The card of a video replaced by its copy, its original kept at `kept_at`, on the drive
    known by `volume`."""
    worker = jobs.Jobs(paths, lambda: Programs(("ffmpeg",), ("ffprobe",)), now=Clock(DAY))
    job_id = a_job_of(worker, conn, videos, "now", "Garden.mp4")
    target = str(videos / "Garden.mp4")
    with conn:
        swap = conn.execute(
            "INSERT INTO swaps (kind, original, copy, target, quarantine, keep, original_size, "
            "copy_size, state, started_at, done_at, volume) "
            "VALUES ('replace', ?, ?, ?, ?, 'week', ?, ?, ?, ?, ?, ?) RETURNING id",
            (target, target, target, str(kept_at), 2 * MB, MB, state, DAY.isoformat(),
             DAY.isoformat(), volume),
        ).fetchone()[0]  # fmt: skip
        conn.execute(
            "UPDATE job_files SET state = 'done', swap_id = ?, bytes_after = ? WHERE job_id = ?",
            (swap, MB, job_id),
        )
    file_id = conn.execute("SELECT id FROM job_files WHERE job_id = ?", (job_id,)).fetchone()[0]
    return card_of(conn, job_id, file_id, None)


def _not_connected(_path: str) -> bool:
    return False


def test_an_original_kept_where_it_can_be_reached_can_be_put_back(
    conn: sqlite3.Connection, videos: Path, paths: DataPaths, tmp_path: Path
):
    kept_at = tmp_path / ".tatami-quarantine" / "2026-12-22" / "Garden.mp4"
    kept_at.parent.mkdir(parents=True)
    kept_at.write_bytes(b"\0")

    card = _card(conn, videos, paths, kept_at)

    assert (card.can_put_back, card.kept_away) == (True, False)
    assert card.kept_until is not None


def test_an_original_kept_on_a_drive_that_isnt_connected_is_said_to_be_kept(
    conn: sqlite3.Connection,
    videos: Path,
    paths: DataPaths,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
):
    """It can't be put back now, and it isn't deleted either: the card mustn't say it was."""
    monkeypatch.setattr(library, "connected", _not_connected)
    kept_at = tmp_path / ".tatami-quarantine" / "2026-12-22" / "Garden.mp4"

    card = _card(conn, videos, paths, kept_at)

    assert (card.can_put_back, card.kept_until, card.kept_away) == (False, None, True)


def test_an_original_whose_drives_letter_is_anothers_now_is_said_to_be_kept(
    conn: sqlite3.Connection, videos: Path, paths: DataPaths, tmp_path: Path
):
    kept_at = tmp_path / ".tatami-quarantine" / "2026-12-22" / "Garden.mp4"

    card = _card(conn, videos, paths, kept_at, volume="1A2B-3C4D")

    assert (card.can_put_back, card.kept_until, card.kept_away) == (False, None, True)


def test_an_original_cleared_out_isnt_kept_anywhere(
    conn: sqlite3.Connection,
    videos: Path,
    paths: DataPaths,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
):
    monkeypatch.setattr(library, "connected", _not_connected)
    kept_at = tmp_path / ".tatami-quarantine" / "2026-12-22" / "Garden.mp4"

    card = _card(conn, videos, paths, kept_at, "cleared")

    assert (card.can_put_back, card.kept_until, card.kept_away) == (False, None, False)
