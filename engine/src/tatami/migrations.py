"""The database schema, as an append-only list of migrations.

Migration N upgrades the database from version N-1 to N; the version lives in
SQLite's `PRAGMA user_version`. Never edit a migration once it has shipped in a
release: add a new one at the end instead.
"""

from typing import Final

MIGRATIONS: Final[tuple[str, ...]] = (
    # 1. Settings: Tatami's preferences, and what the engine notes for itself (how the last
    # restore went), one JSON value per key.
    """
    CREATE TABLE settings (
        key   TEXT PRIMARY KEY,
        value TEXT NOT NULL  -- JSON
    ) STRICT;
    """,
    # 2. Videos as read (ffprobe's report, and idet's answer when the file doesn't say whether
    # it's interlaced), keyed by path, size and modified time; the quality searches made on them,
    # one per encoder and quality; and the journal of swaps: every copy put in its original's
    # place or saved to a folder, and every original put back, step by step, so engine start
    # can finish or undo one a crash cut short.
    """
    CREATE TABLE videos (
        id         INTEGER PRIMARY KEY,
        path       TEXT NOT NULL UNIQUE,
        size       INTEGER NOT NULL,
        modified   INTEGER NOT NULL,  -- nanoseconds since 1970, as the file system says
        probe      TEXT NOT NULL,     -- ffprobe's JSON report
        interlaced INTEGER,           -- idet's answer when ffprobe couldn't tell: 1, 0 or NULL
        read_at    TEXT NOT NULL
    ) STRICT;

    CREATE TABLE searches (
        video_id       INTEGER NOT NULL REFERENCES videos (id) ON DELETE CASCADE,
        encoder        TEXT NOT NULL,  -- "hevc_nvenc"
        quality        TEXT NOT NULL,  -- same, closer or smaller
        recipe         TEXT NOT NULL,  -- how the encoder was driven: another way searches again
        setting        REAL,           -- the most compressed that kept the look; NULL for none
        predicted_size INTEGER,        -- bytes
        mean           REAL,           -- VMAF at that setting
        worst          REAL,           -- its worst 1-second moment
        probes         TEXT NOT NULL,  -- JSON: every setting tried, with its scores and size
        left_alone     TEXT,           -- why it isn't worth shrinking, in plain words
        why            TEXT,           -- and that reason's kind (tatami/core/decide.py)
        seconds        REAL NOT NULL,  -- how long the search took
        searched_at    TEXT NOT NULL,
        PRIMARY KEY (video_id, encoder, quality)
    ) STRICT;

    CREATE TABLE swaps (
        id            INTEGER PRIMARY KEY,
        kind          TEXT NOT NULL,     -- replace, or folder (saved to a new folder)
        original      TEXT NOT NULL,     -- the original's path
        copy          TEXT NOT NULL,     -- where the checked copy was made, in the work folder
        target        TEXT NOT NULL,     -- where the copy goes
        quarantine    TEXT,              -- where the original is kept (replace)
        keep          TEXT NOT NULL,     -- week (kept its days, then cleared out) or delete
        original_size INTEGER NOT NULL,
        copy_size     INTEGER NOT NULL,
        -- moving, deleting, done, cleared, putting_back, put_back or failed
        state         TEXT NOT NULL,
        problem       TEXT,
        started_at    TEXT NOT NULL,
        done_at       TEXT,              -- when the copy was in place: the original's days count
        cleared_at    TEXT               -- when the original was deleted
    ) STRICT;

    CREATE INDEX swaps_by_state ON swaps (state);
    CREATE INDEX swaps_by_target ON swaps (target);
    """,
)
