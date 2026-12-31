import sqlite3
from contextlib import closing
from pathlib import Path

import pytest

from tatami import db
from tatami.migrations import MIGRATIONS


def test_migrate_brings_a_new_database_to_the_latest_version(tmp_path: Path):
    with closing(db.connect(tmp_path / "tatami.db")) as conn:
        assert db.migrate(conn) == len(MIGRATIONS)
        assert db.schema_version(conn) == len(MIGRATIONS)


def test_migrate_is_safe_to_run_again(tmp_path: Path):
    with closing(db.connect(tmp_path / "tatami.db")) as conn:
        db.migrate(conn)
        assert db.migrate(conn) == len(MIGRATIONS)


def test_a_database_from_a_newer_tatami_is_left_alone(tmp_path: Path):
    with closing(db.connect(tmp_path / "tatami.db")) as conn:
        conn.execute(f"PRAGMA user_version = {len(MIGRATIONS) + 1}")

        with pytest.raises(db.NewerDatabaseError):
            db.migrate(conn)

        assert db.schema_version(conn) == len(MIGRATIONS) + 1


def test_jobs_made_before_they_could_end_early_are_as_they_were(tmp_path: Path):
    with closing(db.connect(tmp_path / "tatami.db")) as conn:
        for number, sql in enumerate(MIGRATIONS[:6], start=1):  # as 0.5.3 left them
            conn.executescript(f"BEGIN;\n{sql}\nPRAGMA user_version = {number};\nCOMMIT;")
        with conn:
            conn.execute(
                "INSERT INTO jobs (title, starts, choices, ticks, state, position, created_at) "
                "VALUES ('D:\\Videos', 'tonight', '{}', '[]', 'waiting', 1, 'x')"
            )

        assert db.migrate(conn) == len(MIGRATIONS)

        job = conn.execute("SELECT * FROM jobs").fetchone()
        assert (job["title"], job["starts"], job["state"]) == ("D:\\Videos", "tonight", "waiting")
        assert (job["ends_after"], job["now_since"]) == (None, None)


def test_videos_read_before_their_copies_were_tried_are_refused_by_none(tmp_path: Path):
    with closing(db.connect(tmp_path / "tatami.db")) as conn:
        for number, sql in enumerate(MIGRATIONS[:7], start=1):
            conn.executescript(f"BEGIN;\n{sql}\nPRAGMA user_version = {number};\nCOMMIT;")
        with conn:
            conn.execute(
                "INSERT INTO videos (path, size, modified, probe, read_at) "
                "VALUES ('D:\\Videos\\Concert 2018.mkv', 9, 9, '{}', 'x')"
            )

        assert db.migrate(conn) == len(MIGRATIONS)

        kept = conn.execute("SELECT * FROM videos").fetchone()
        assert kept["path"] == "D:\\Videos\\Concert 2018.mkv"
        assert (kept["refused"], kept["refused_by"]) == (None, None)


def test_folders_and_copies_from_before_volumes_were_kept_have_none_yet(tmp_path: Path):
    """And what was read till then is put by, to tell their drives by."""
    with closing(db.connect(tmp_path / "tatami.db")) as conn:
        for number, sql in enumerate(MIGRATIONS[:8], start=1):
            conn.executescript(f"BEGIN;\n{sql}\nPRAGMA user_version = {number};\nCOMMIT;")
        with conn:
            conn.execute("INSERT INTO sources (path, added_at) VALUES ('E:\\Videos', 'x')")
            conn.execute(
                "INSERT INTO videos (path, size, modified, probe, read_at) "
                "VALUES ('E:\\Videos\\Garden.mp4', 9, 8, '{}', 'x'), "
                "('E:\\Videos\\Hike.mkv', 7, 6, '{}', 'x')"
            )
            conn.execute(
                "INSERT INTO files (path, folder, size, modified, seen_at, video_id) "
                "VALUES ('E:\\Videos\\Garden.mp4', 'E:\\Videos', 9, 8, 'x', 1)"
            )
            conn.execute(
                "INSERT INTO jobs (title, starts, choices, ticks, state, position, created_at) "
                "VALUES ('E:\\Videos', 'now', '{}', '[]', 'waiting', 1, 'x')"
            )
            conn.execute(
                "INSERT INTO swaps (kind, original, copy, target, keep, original_size, "
                "copy_size, state, started_at) "
                "VALUES ('replace', 'a', 'b', 'c', 'week', 9, 3, 'done', 'x')"
            )

        assert db.migrate(conn) == len(MIGRATIONS)

        source = conn.execute("SELECT * FROM sources").fetchone()
        assert (source["path"], source["volume"]) == ("E:\\Videos", None)
        assert conn.execute("SELECT volume FROM swaps").fetchone()["volume"] is None
        assert conn.execute("SELECT sources FROM jobs").fetchone()["sources"] is None
        before = conn.execute("SELECT * FROM read_before ORDER BY path").fetchall()
        assert [tuple(row) for row in before] == [
            ("E:\\Videos\\Garden.mp4", 9, 8, 1),
            ("E:\\Videos\\Hike.mkv", 7, 6, 0),  # moved or deleted since it was read
        ]


def test_a_failing_migration_changes_nothing(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    broken = "CREATE TABLE half_done (id INTEGER); THIS IS NOT SQL;"
    monkeypatch.setattr(db, "MIGRATIONS", (*MIGRATIONS, broken))

    with closing(db.connect(tmp_path / "tatami.db")) as conn:
        with pytest.raises(sqlite3.OperationalError):
            db.migrate(conn)

        assert db.schema_version(conn) == len(MIGRATIONS)
        tables = {row["name"] for row in conn.execute("SELECT name FROM sqlite_master")}
        assert "settings" in tables
        assert "half_done" not in tables
