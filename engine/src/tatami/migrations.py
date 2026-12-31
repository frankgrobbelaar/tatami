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
    # 3. Shrink and Jobs (docs/stack/jobs.md): the folders and files added (sources); the paths
    # ticked, each with everything under it (a ticked folder takes in videos added later); every
    # video the background reader found under the sources, with what the tree and the plan need
    # from its probe; the jobs, each with its choices and the ticks it was made from; and each
    # job's videos, with each step's estimate beside what it took.
    """
    CREATE TABLE sources (
        id       INTEGER PRIMARY KEY,
        path     TEXT NOT NULL UNIQUE,  -- a folder or a single video, as added
        added_at TEXT NOT NULL
    ) STRICT;

    CREATE TABLE ticks (
        path TEXT PRIMARY KEY  -- ticked, with everything under it; never under another tick
    ) STRICT;

    CREATE TABLE files (
        id       INTEGER PRIMARY KEY,
        path     TEXT NOT NULL UNIQUE,
        folder   TEXT NOT NULL,      -- the folder it's in
        size     INTEGER NOT NULL,
        modified INTEGER NOT NULL,   -- nanoseconds since 1970, as the file system says
        video_id INTEGER REFERENCES videos (id) ON DELETE SET NULL,  -- its probe, once read
        facts    TEXT,               -- JSON: what the tree and the plan need, once read
        problem  TEXT,               -- why it couldn't be read
        seen_at  TEXT NOT NULL
    ) STRICT;

    CREATE INDEX files_by_folder ON files (folder);

    CREATE TABLE jobs (
        id          INTEGER PRIMARY KEY,
        title       TEXT NOT NULL,     -- its roots: "D:\\Videos, F:\\Phone"
        starts      TEXT NOT NULL,     -- now or tonight
        choices     TEXT NOT NULL,     -- JSON: to, originals, folder, quality, format
        ticks       TEXT NOT NULL,     -- JSON: the paths ticked, as decisions
        state       TEXT NOT NULL,     -- waiting, running, paused, done or cancelled
        position    INTEGER NOT NULL,  -- its place in line
        waiting_for TEXT,              -- "the night (23:00)", "room on D:"…
        created_at  TEXT NOT NULL,
        started_at  TEXT,
        ended_at    TEXT,
        told        INTEGER NOT NULL DEFAULT 0  -- the owner was told it ended
    ) STRICT;

    CREATE TABLE job_files (
        id           INTEGER PRIMARY KEY,
        job_id       INTEGER NOT NULL REFERENCES jobs (id) ON DELETE CASCADE,
        path         TEXT NOT NULL,
        position     INTEGER NOT NULL,
        -- waiting, measuring, shrinking, checking, swapping, done, left, failed or put_back
        state        TEXT NOT NULL,
        reason       TEXT,             -- left alone or failed, in a sentence
        bytes_before INTEGER NOT NULL,
        bytes_after  INTEGER,          -- done: as it came out; else predicted, when known
        codec        TEXT,             -- the original's picture: "h264"
        made         TEXT,             -- the copy's: "hevc" or "av1"
        quality      REAL,             -- VMAF's mean on the check's fresh windows
        worst        REAL,             -- and its worst second
        duration     REAL,
        steps        TEXT NOT NULL,    -- JSON: each step's estimate in seconds, and what it took
        guess        INTEGER NOT NULL, -- the estimate is the PC check's, no video's yet
        attempts     INTEGER NOT NULL DEFAULT 0,  -- starts a crash cut short count
        held_since   TEXT,             -- open in another program since
        held_until   TEXT,             -- tried again then
        runs         TEXT NOT NULL DEFAULT '[]',  -- JSON: [start, end] of each stretch of work
        swap_id      INTEGER REFERENCES swaps (id),
        started_at   TEXT,
        ended_at     TEXT
    ) STRICT;

    CREATE INDEX job_files_by_job ON job_files (job_id, position);
    """,
    # 4. What moved a job's finish, for the Jobs screen's "The finish moved": how long the owner
    # paused it, and what it last waited for; and where a finished video's check found its worst
    # second, where its card's before and after open.
    """
    ALTER TABLE jobs ADD COLUMN paused_at TEXT;  -- paused since, while it is
    ALTER TABLE jobs ADD COLUMN paused_for REAL NOT NULL DEFAULT 0;  -- seconds, in its hours
    ALTER TABLE jobs ADD COLUMN waited_on TEXT;  -- "room on D:", "F: to be connected"…
    ALTER TABLE job_files ADD COLUMN worst_at REAL;  -- seconds after the start
    """,
    # 5. "Only these languages": the languages Whisper names for sound tracks that don't say
    # their own, kept with the video as read (gone when it's read anew); what each finished
    # video's copy left out; and every video's facts read again from its kept report, as they
    # now hold its sound and subtitle tracks.
    """
    CREATE TABLE named (
        video_id INTEGER NOT NULL REFERENCES videos (id) ON DELETE CASCADE,
        track    INTEGER NOT NULL,  -- the sound track's index in the file
        language TEXT,              -- as Tatami keeps it ("jpn"); NULL: Whisper couldn't tell
        share    REAL NOT NULL,     -- how much of Whisper's answer that language held
        named_at TEXT NOT NULL,
        PRIMARY KEY (video_id, track)
    ) STRICT;

    ALTER TABLE job_files ADD COLUMN left_out TEXT;  -- JSON: what the copy left out, by kind

    UPDATE files SET facts = NULL WHERE problem IS NULL;
    """,
    # 6. Jobs in line follow their folders (tatami/following.py): when a video joined a job
    # already made, so Jobs can say why its finish moved. And how making a video's copy ended
    # when it was left alone after all of the work (its look fell short, it came out no smaller,
    # a check refused it), kept with its quality search, so the tree says so and no job makes it
    # again as it is (tatami/search.py).
    """
    ALTER TABLE job_files ADD COLUMN added_at TEXT;  -- NULL: its job was made with it

    ALTER TABLE searches ADD COLUMN tried TEXT;          -- that reason's kind: look, bigger…
    ALTER TABLE searches ADD COLUMN tried_words TEXT;    -- and its words
    ALTER TABLE searches ADD COLUMN tried_size INTEGER;  -- bigger: the copy's bytes, every track
    ALTER TABLE searches ADD COLUMN tried_by TEXT;       -- the Tatami that tried: "0.5.0"
    ALTER TABLE searches ADD COLUMN tried_at TEXT;
    """,
    # 7. Two things the owner asks of a job: to end once the video it's on is done (it ends
    # after that one, and starts no other), and to run now though it was made for tonight (when
    # that was, so the hours before it count as a night job's in why its finish moved).
    """
    ALTER TABLE jobs ADD COLUMN ends_after INTEGER;  -- the job_files id it ends after
    ALTER TABLE jobs ADD COLUMN now_since TEXT;      -- it was for tonight till then
    """,
    # 8. What a trial of a video's copy found its own container wouldn't give back, before any of
    # the work (tatami/trial.py): kept with the video, so the tree says so and no job takes it.
    """
    ALTER TABLE videos ADD COLUMN refused TEXT;     -- why, in plain words
    ALTER TABLE videos ADD COLUMN refused_by TEXT;  -- the Tatami that tried: "0.6.0"
    """,
    # 9. Drives known by their volume, not their letter (tatami/drives.py): the one each folder
    # added is on, and the one each copy was put on (its original's quarantine with it). A disk's
    # is its serial number, a network drive's its share; '' is one with neither; NULL isn't known
    # yet. The folder the copies go to has its own beside it, in the choices, and so have the
    # folders a job's videos are under: the job is asked for, whatever becomes of them on Shrink.
    # And the videos read till then, as they were: they tell which drive each folder was on.
    """
    ALTER TABLE sources ADD COLUMN volume TEXT;  -- "1A2B-3C4D"
    ALTER TABLE swaps ADD COLUMN volume TEXT;
    ALTER TABLE jobs ADD COLUMN sources TEXT;    -- JSON: {"D:\\Videos": "1A2B-3C4D"}

    CREATE TABLE read_before (  -- emptied once each folder's drive is known
        path     TEXT PRIMARY KEY,
        size     INTEGER NOT NULL,
        modified INTEGER NOT NULL,
        listed   INTEGER NOT NULL  -- still there when its folder was last looked at
    ) STRICT;
    INSERT INTO read_before SELECT path, size, modified,
        EXISTS (SELECT 1 FROM files WHERE files.video_id = videos.id) FROM videos;
    """,
)
