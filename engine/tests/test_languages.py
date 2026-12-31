"""Only these languages: each video's sound and subtitle tracks in its facts, the languages the
ticked videos have, the plan's sizes with what a copy leaves out, a job keeping the choice it
started with, a finished video's card saying what was left out, and Whisper naming tracks that
don't say their language (a stand-in for the model and for ffmpeg here; tests/media runs both)."""

import json
import sqlite3
from collections.abc import Callable
from contextlib import closing
from datetime import datetime
from pathlib import Path

import numpy as np
import pytest
from fastapi.testclient import TestClient

from tatami import db, hardware, jobs, library, naming, probe
from tatami.api.jobs import card_of
from tatami.config import DataPaths
from tatami.core.encode import ENCODERS, Encoder, recipe
from tatami.core.facts import Facts, Track, facts_from_json, facts_of, facts_to_json
from tatami.core.keeping import LeftOut, left_out_to_json
from tatami.core.media import Media
from tatami.ffmpeg import Programs
from tatami.hardware import Facts as PcFacts
from tatami.migrations import MIGRATIONS
from tatami.naming import Naming, next_to_name
from tatami.shrink import Choice, Outcome
from tatami.tools import Tools
from tatami.whisper import WhisperError
from tests.core.reports import audio, media, subtitle, video
from tests.working import CHECKED, DAY, MB, NVIDIA

PROGRAMS = Programs(("ffmpeg",), ("ffprobe",))


def _facts(*tracks: Track) -> Facts:
    return Facts("H.264 · 1080p", "h264", 1920, 1080, 25.0, "none", 600.0, False,
                 {"hevc": None, "av1": None}, tracks)  # fmt: skip


ENGLISH_SPANISH = _facts(
    Track(1, "audio", "eng", 40 * MB),
    Track(2, "audio", "spa", 40 * MB),
    Track(3, "subtitle", "spa", 1 * MB),
)
JAPANESE_UNSAID = _facts(Track(1, "audio", "jpn", 30 * MB), Track(2, "audio", None, 30 * MB))


def test_a_videos_facts_hold_its_sound_and_subtitles_with_their_sizes():
    film = media(
        "mkv",
        video(),
        audio(1, "pcm_s16le", channels=2, sample_rate="48000", tags={"language": "fre"}),
        audio(2, bit_rate="192000", tags={}),
        subtitle(3, tags={"language": "en"}),
        duration="100.000000",
    )

    found = facts_of(film)

    assert found.tracks == (
        Track(1, "audio", "fra", round(48000 * 2 * 16 * 100 / 8 * 0.6)),  # FLAC's share of PCM
        Track(2, "audio", None, 192000 * 100 // 8),
        Track(3, "subtitle", "eng", 200 * 100 // 8),
    )
    assert facts_from_json(facts_to_json(found)) == found
    french, unsaid, english = found.tracks
    assert found.left_out(["eng"], {}) == (french,)
    assert found.left_out(["fra"], {}) == (english,)
    assert found.left_out(["fra"], {2: "deu"}) == (unsaid, english)
    assert found.left_out(None, {}) == ()


def test_facts_kept_before_they_held_tracks_read_as_none():
    kept = facts_to_json(ENGLISH_SPANISH)
    del kept["tracks"]

    found = facts_from_json(kept)

    assert found is not None
    assert found.tracks == ()


def _library(conn: sqlite3.Connection, folder: Path, facts: dict[str, Facts]) -> None:
    """Made-up videos under a source, read with these facts and ticked."""
    folder.mkdir(parents=True)
    for name in facts:
        (folder / name).write_bytes(b"\0" * 100 * MB)
    hardware.keep(conn, PcFacts((NVIDIA,), "Intel Core i5-9600K", 6, 24 * 2**30), CHECKED)
    library.add_sources(conn, [str(folder)], DAY)
    library.index(conn, str(folder), lambda: DAY)
    with conn:
        for number, row in enumerate(conn.execute("SELECT id, path FROM files").fetchall()):
            conn.execute(
                "INSERT INTO videos (path, size, modified, probe, read_at) "
                "VALUES (?, 1, 1, '{}', ?)",
                (row["path"], DAY.isoformat()),
            )
            conn.execute(
                "UPDATE files SET facts = ?, video_id = ? WHERE id = ?",
                (json.dumps(facts_to_json(facts[Path(row["path"]).name])), number + 1, row["id"]),
            )
    library.tick_all(conn)


def test_the_plan_lists_the_ticked_videos_languages_and_how_many_have_each(
    client: TestClient, conn: sqlite3.Connection, tmp_path: Path
):
    _library(conn, tmp_path / "Videos", {"Concert.mkv": ENGLISH_SPANISH,
                                         "Garden.mkv": JAPANESE_UNSAID})  # fmt: skip

    languages = client.get("/plan").json()["languages"]

    assert languages == [
        {"code": "eng", "name": "English", "videos": 1},
        {"code": "jpn", "name": "Japanese", "videos": 1},
        {"code": "spa", "name": "Spanish", "videos": 1},
        {"code": None, "name": "No language", "videos": 1},
    ]
    garden = conn.execute("SELECT video_id FROM files WHERE path LIKE '%Garden%'").fetchone()[0]
    with conn:
        conn.execute("INSERT INTO named VALUES (?, 2, 'jpn', 0.93, ?)", (garden, DAY.isoformat()))
    named = client.get("/plan").json()["languages"]
    assert named[:2] == [
        {"code": "eng", "name": "English", "videos": 1},
        {"code": "jpn", "name": "Japanese", "videos": 1},  # still one video: the same one
    ]
    assert {"code": None, "name": "No language", "videos": 1} not in named


def test_what_a_copy_leaves_out_comes_off_its_predicted_size(
    client: TestClient, conn: sqlite3.Connection, tmp_path: Path
):
    _library(conn, tmp_path / "Videos", {"Concert.mkv": ENGLISH_SPANISH})
    choices = client.get("/choices").json()
    with conn:  # its search: a copy of 95 MB, which doesn't save the least 10%
        conn.execute(
            "INSERT INTO searches (video_id, encoder, quality, recipe, setting, predicted_size, "
            "mean, worst, probes, seconds, searched_at) SELECT 1, 'hevc_nvenc', 'same', ?, 26, "
            "?, 96, 93, '[]', 10, ? ",
            (recipe(ENCODERS["hevc_nvenc"]), 95 * MB, DAY.isoformat()),
        )

    every = library.Snapshot(conn).videos[0]
    assert (every.state, every.after) == ("left", 95 * MB)

    client.put("/choices", json={**choices, "languages": ["eng"]})
    english = library.Snapshot(conn).videos[0]

    assert english.state == "worth"  # the Spanish sound and subtitles take 41 MB of it
    assert english.after == 95 * MB - round(41 * MB / (1 - 0.004))
    assert client.get("/plan").json()["after"] == english.after


def test_a_job_keeps_the_languages_it_started_with(
    conn: sqlite3.Connection, paths: DataPaths, tmp_path: Path
):
    _library(conn, tmp_path / "Videos", {"Concert.mkv": ENGLISH_SPANISH})
    chosen = library.choices(conn)
    only = library.Choices(
        chosen.to, chosen.originals, chosen.folder, chosen.quality, chosen.format, ("eng", "jpn")
    )
    library.keep_choices(conn, only)
    given: list[frozenset[str] | None] = []

    def shrinking(
        _conn: sqlite3.Connection, _programs: Programs, path: Path, choice: Choice,
        _encoder: Encoder, **_: object,
    ) -> Outcome:  # fmt: skip
        given.append(choice.languages)
        return Outcome(path, None, 100 * MB, 50 * MB, 26.0, 96.0, 93.0)

    worker = jobs.Jobs(paths, lambda: PROGRAMS, now=lambda: DAY, shrinker=shrinking)
    job_id = worker.add(conn, "now")
    library.keep_choices(conn, chosen)  # Shrink back to keeping all
    worker.start()
    try:
        assert worker.wait(10)
    finally:
        worker.stop()

    assert given == [frozenset({"eng", "jpn"})]  # Shrink's choice changed since: not the job's
    row = conn.execute("SELECT choices FROM jobs WHERE id = ?", (job_id,)).fetchone()
    assert json.loads(row["choices"])["languages"] == ["eng", "jpn"]
    again = worker.again(conn, job_id)
    if again is not None:  # its video, shrunk by the stand-in, may count as shrunk already
        row = conn.execute("SELECT choices FROM jobs WHERE id = ?", (again,)).fetchone()
        assert json.loads(row["choices"])["languages"] == ["eng", "jpn"]


def test_a_finished_videos_card_says_what_its_copy_left_out(
    conn: sqlite3.Connection, paths: DataPaths, tmp_path: Path
):
    _library(conn, tmp_path / "Videos", {"Concert.mkv": ENGLISH_SPANISH})
    worker = jobs.Jobs(paths, lambda: PROGRAMS, now=lambda: DAY)
    job_id = worker.add(conn, "now")
    target = tmp_path / "Videos" / "Concert.mkv"
    left = LeftOut(1, 1, ("spa", None))
    with conn:
        swap = conn.execute(
            "INSERT INTO swaps (kind, original, copy, target, keep, original_size, copy_size, "
            "state, started_at) VALUES ('folder', ?, ?, ?, 'week', ?, ?, 'done', ?) RETURNING id",
            (str(target), str(target), str(target), 100 * MB, 50 * MB, DAY.isoformat()),
        ).fetchone()[0]
        conn.execute(
            "UPDATE job_files SET state = 'done', swap_id = ?, bytes_after = ?, left_out = ? "
            "WHERE job_id = ?",
            (swap, 50 * MB, json.dumps(left_out_to_json(left)), job_id),
        )
    file_id = conn.execute("SELECT id FROM job_files WHERE job_id = ?", (job_id,)).fetchone()[0]

    card = card_of(conn, job_id, file_id, None)

    assert card.left_out is not None
    assert card.left_out.model_dump(by_alias=True) == {
        "sound": 1, "subtitles": 1, "languages": ["Spanish", "No language"], "everySound": False,
    }  # fmt: skip


class Hears:
    """Stands in for Whisper: answers each window with the shares it's given, in turn."""

    def __init__(self, *answers: dict[str, float]) -> None:
        self.answers = list(answers)
        self.heard = 0

    def shares(self, audio: np.ndarray) -> dict[str, float]:
        assert audio.dtype == np.float32
        self.heard += 1
        return self.answers[min(self.heard - 1, len(self.answers) - 1)]


@pytest.fixture
def model(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Whisper's folder, here (its files aren't read: the stand-in hears)."""
    folder = tmp_path / "whisper-small"
    folder.mkdir()
    monkeypatch.setenv("TATAMI_WHISPER_SMALL_DIR", str(folder))
    return folder


@pytest.fixture
def windows(monkeypatch: pytest.MonkeyPatch) -> list[tuple[int, float]]:
    """ffmpeg standing in: every window read is two seconds of quiet sound, and noted."""
    read: list[tuple[int, float]] = []

    def sound(_programs: Programs, _path: Path, track: int, start: float,
              _stop: Callable[[], bool]) -> np.ndarray:  # fmt: skip
        read.append((track, start))
        return np.zeros(2 * 16_000, np.float32)

    monkeypatch.setattr(naming, "sound", sound)
    return read


def _naming(paths: DataPaths, hears: Hears, busy: Callable[[], bool] = lambda: False) -> Naming:
    return Naming(paths, Tools(paths), lambda: PROGRAMS, now=lambda: DAY,
                  busy=busy, load=lambda _folder: hears)  # fmt: skip


def _turned_on(conn: sqlite3.Connection) -> None:
    with conn:
        conn.execute("INSERT INTO settings VALUES ('name_languages', 'true')")


FILM = media("mkv", video(), audio(1, tags={}, duration="3600.000"), audio(2),
             audio(3, tags={"language": "und"}), duration="3600.000")  # fmt: skip


def test_whisper_names_each_track_that_doesnt_say_and_keeps_its_answer(
    conn: sqlite3.Connection, paths: DataPaths, model: Path, windows: list[tuple[int, float]]
):
    _turned_on(conn)
    hears = Hears({"ja": 0.9, "en": 0.1}, {"ja": 0.8, "en": 0.2}, {"ja": 0.95, "en": 0.05},
                  {"de": 0.5, "en": 0.5})  # fmt: skip
    conn.execute("INSERT INTO videos (path, size, modified, probe, read_at) VALUES "
                 "('a.mkv', 1, 1, '{}', 'now')")  # fmt: skip

    found = _naming(paths, hears).names(conn, PROGRAMS, 1, Path("a.mkv"), FILM)

    assert found == {1: "jpn", 3: None}  # the second's windows weren't sure
    assert windows[:3] == [(1, 885.0), (1, 1785.0), (1, 2685.0)]
    rows = conn.execute("SELECT track, language, share FROM named ORDER BY track").fetchall()
    assert [(row["track"], row["language"]) for row in rows] == [(1, "jpn"), (3, None)]
    assert rows[0]["share"] == pytest.approx((0.9 + 0.8 + 0.95) / 3)

    again = _naming(paths, Hears()).names(conn, PROGRAMS, 1, Path("a.mkv"), FILM)
    assert again == {1: "jpn", 3: None}  # kept: not heard again
    assert len(windows) == 6


def test_nothing_is_named_while_naming_is_off_or_whisper_isnt_here(
    conn: sqlite3.Connection, paths: DataPaths, windows: list[tuple[int, float]]
):
    conn.execute("INSERT INTO videos (path, size, modified, probe, read_at) VALUES "
                 "('a.mkv', 1, 1, '{}', 'now')")  # fmt: skip
    with conn:
        conn.execute("INSERT INTO named VALUES (1, 1, 'jpn', 0.9, 'then')")

    assert _naming(paths, Hears()).names(conn, PROGRAMS, 1, Path("a.mkv"), FILM) == {}  # off

    _turned_on(conn)  # on, but Whisper isn't downloaded: what was named before
    assert _naming(paths, Hears()).names(conn, PROGRAMS, 1, Path("a.mkv"), FILM) == {1: "jpn"}
    assert windows == []


def test_the_background_names_the_ticked_videos_first_and_waits_for_a_job(
    conn: sqlite3.Connection, paths: DataPaths, model: Path, tmp_path: Path,
    windows: list[tuple[int, float]], monkeypatch: pytest.MonkeyPatch,
):  # fmt: skip
    _library(conn, tmp_path / "Videos", {"A.mkv": JAPANESE_UNSAID, "B.mkv": JAPANESE_UNSAID})
    library.set_tick(conn, str(tmp_path / "Videos" / "A.mkv"), False)
    _turned_on(conn)

    def remembered(
        _conn: sqlite3.Connection, _programs: Programs, _path: Path, _now: datetime
    ) -> tuple[int, Media]:
        return 0, media("mkv", video(), audio(1), audio(2, tags={}))

    monkeypatch.setattr(probe, "remembered", remembered)
    busy = [True]
    background = _naming(paths, Hears({"fr": 0.9}), busy=lambda: busy[0])

    assert not background(lambda: False)  # a job has the card
    busy[0] = False
    assert background(lambda: False)
    assert background(lambda: False)
    assert not background(lambda: False)  # nothing left to name

    named = conn.execute(
        "SELECT files.path FROM named JOIN files ON files.video_id = named.video_id "
        "ORDER BY named.named_at, named.rowid"
    ).fetchall()
    assert [Path(row["path"]).name for row in named] == ["B.mkv", "A.mkv"]  # ticked first


def test_a_video_whose_drive_isnt_connected_waits_to_be_named(
    conn: sqlite3.Connection, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    """Tried while its drive was away, it wouldn't be tried again till Tatami next starts."""
    folder = tmp_path / "Videos"
    _library(conn, folder, {"Garden.mkv": JAPANESE_UNSAID})
    found = next_to_name(conn, set())
    assert found is not None
    assert found[1] == str(folder / "Garden.mkv")

    def not_there(_path: str) -> bool:
        return False

    monkeypatch.setattr(library, "connected", not_there)
    assert next_to_name(conn, set()) is None


def test_the_model_is_let_go_once_unused(
    conn: sqlite3.Connection, paths: DataPaths, model: Path, windows: list[tuple[int, float]],
    monkeypatch: pytest.MonkeyPatch,
):  # fmt: skip
    _turned_on(conn)
    conn.execute("INSERT INTO videos (path, size, modified, probe, read_at) VALUES "
                 "('a.mkv', 1, 1, '{}', 'now')")  # fmt: skip
    loads: list[Path] = []
    hears = Hears({"en": 0.9})

    def load(folder: Path) -> Hears:
        loads.append(folder)
        return hears

    found = Naming(paths, Tools(paths), lambda: PROGRAMS, now=lambda: DAY, load=load)
    found.names(conn, PROGRAMS, 1, Path("a.mkv"), FILM)
    assert len(loads) == 1  # loaded once for every window and track
    monkeypatch.setattr(naming.time, "monotonic", lambda: 10**9)
    found.let_go_when_idle()
    conn.execute("DELETE FROM named")
    found.names(conn, PROGRAMS, 1, Path("a.mkv"), FILM)
    assert len(loads) == 2


def test_a_probe_read_anew_forgets_what_whisper_named(
    conn: sqlite3.Connection, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    path = tmp_path / "A.mkv"
    path.write_bytes(b"\0")
    with conn:
        conn.execute("INSERT INTO videos (path, size, modified, probe, read_at) VALUES "
                     "(?, 0, 0, '{}', 'then')", (str(path),))  # fmt: skip
        conn.execute("INSERT INTO named VALUES (1, 1, 'jpn', 0.9, 'then')")
    report: dict[str, object] = {"format": {"format_name": "matroska,webm"}, "streams": []}
    monkeypatch.setattr(probe, "report", lambda _programs, _path: report)  # pyright: ignore[reportUnknownLambdaType, reportUnknownArgumentType]

    probe.remembered(conn, PROGRAMS, path, datetime.now().astimezone())  # the file changed

    assert conn.execute("SELECT COUNT(*) FROM named").fetchone()[0] == 0


def test_an_older_tatamis_videos_are_read_again_for_their_tracks(paths: DataPaths):
    with closing(db.connect(paths.database)) as conn:
        for number, sql in enumerate(MIGRATIONS[:4], start=1):  # as 0.2.0 left them
            conn.executescript(f"BEGIN;\n{sql}\nPRAGMA user_version = {number};\nCOMMIT;")
        with conn:
            conn.executemany(
                "INSERT INTO files (path, folder, size, modified, facts, problem, seen_at) "
                "VALUES (?, 'D:\\\\', 1, 1, ?, ?, 'x')",
                [
                    ("D:\\\\A.mkv", json.dumps({"label": "H.264 · 1080p"}), None),
                    ("D:\\\\B.mkv", None, "ffprobe couldn't read it"),
                ],
            )

        assert db.migrate(conn) == len(MIGRATIONS)

        rows = conn.execute("SELECT path, facts, problem FROM files ORDER BY path").fetchall()
        assert [(row["facts"], row["problem"]) for row in rows] == [
            (None, None),  # read again from its kept report, now with its tracks
            (None, "ffprobe couldn't read it"),  # as it was
        ]
        assert conn.execute("SELECT COUNT(*) FROM named").fetchone()[0] == 0
        assert "left_out" in [row[1] for row in conn.execute("PRAGMA table_info(job_files)")]


def test_whisper_that_wont_load_names_nothing_and_isnt_tried_for_every_track(
    conn: sqlite3.Connection, paths: DataPaths, model: Path, windows: list[tuple[int, float]]
):
    _turned_on(conn)
    conn.execute("INSERT INTO videos (path, size, modified, probe, read_at) VALUES "
                 "('a.mkv', 1, 1, '{}', 'now')")  # fmt: skip
    loads: list[Path] = []

    def load(folder: Path) -> Hears:
        loads.append(folder)
        raise WhisperError("Tatami couldn't load Whisper (a made-up reason).")

    found = Naming(paths, Tools(paths), lambda: PROGRAMS, now=lambda: DAY, load=load)

    assert found.names(conn, PROGRAMS, 1, Path("a.mkv"), FILM) == {}  # both tracks kept, unnamed
    assert len(loads) == 1
    assert conn.execute("SELECT COUNT(*) FROM named").fetchone()[0] == 0


def test_two_asks_for_the_same_frame_at_once_both_get_it(
    conn: sqlite3.Connection, paths: DataPaths, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    """Found driving the real app: a card asks for its frame twice at once (the page drawn again
    as it opens), and the second ask moved the first's half-made file from under it."""
    from tatami.api import jobs as api_jobs

    _library(conn, tmp_path / "Videos", {"Concert.mkv": ENGLISH_SPANISH})
    worker = jobs.Jobs(paths, lambda: PROGRAMS, now=lambda: DAY)
    job_id = worker.add(conn, "now")
    original = tmp_path / "Videos" / "Concert.mkv"
    with conn:
        conn.execute("UPDATE job_files SET state = 'done' WHERE job_id = ?", (job_id,))
    file_id = conn.execute("SELECT id FROM job_files WHERE job_id = ?", (job_id,)).fetchone()[0]
    asked = [0]

    def ffmpeg(_programs: Programs, command: list[str], *_: object, **__: object) -> None:
        asked[0] += 1
        Path(command[-1]).write_bytes(b"a frame")  # its frame, half made…
        if asked[0] == 1:  # …while the same frame is asked for again, and made
            assert (
                api_jobs.frame_of(
                    conn, PROGRAMS, paths.cache / "frames", job_id, file_id, 1.0, "before"
                )
                == b"a frame"
            )

    monkeypatch.setattr(api_jobs, "run_checked", ffmpeg)

    made = api_jobs.frame_of(conn, PROGRAMS, paths.cache / "frames", job_id, file_id, 1.0, "before")

    assert made == b"a frame"
    assert original.exists()
    assert [each.name.endswith(".part.jpg") for each in (paths.cache / "frames").iterdir()] == [
        False
    ]
