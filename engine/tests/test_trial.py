"""A trial of a video's copy, before any of the work: what it says when ffmpeg can't put the
copy together, and when it can't tell; what's kept of it, and what the tree makes of that. A small
Python program stands in for ffmpeg here; tests/media/test_trial.py runs ffmpeg itself."""

import json
import shutil
import sqlite3
import sys
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace

import pytest

from tatami import library, shrink, trial
from tatami.core.decide import LeftAlone
from tatami.core.encode import ENCODERS
from tatami.core.keeping import keeping
from tatami.core.media import Media
from tatami.ffmpeg import Programs, Stopped
from tatami.places import Places
from tests.core.reports import audio, media, report, subtitle, video
from tests.working import DAY

NVENC = ENCODERS["hevc_nvenc"]
NEVER = Programs(("no-ffmpeg",), ("no-ffprobe",))  # nothing here may ask ffmpeg or ffprobe
CONCERT = media("mkv", video(), audio(1), subtitle(2, tags={"language": "spa"}), size=1000)
WHY = LeftAlone("trial", "A .mkv copy would turn on its subtitles.")

# A stand-in for ffmpeg: it makes the picture and mux a file each, unless `refuses` is among the
# command's words: then it says why, as ffmpeg does, and stops.
_FAKE = """
import sys
words = sys.argv[1:]
refuses = {refuses!r}
if any(word in words for word in refuses):
    print("[nut @ 0x1] read_timestamp failed.", file=sys.stderr)
    print("[matroska @ 0x2] Subtitle codec 94213 is not supported", file=sys.stderr)
    print("[out#0/matroska @ 0x3] Could not write header: Invalid argument", file=sys.stderr)
    sys.exit(1)
open(words[-1], "wb").write(b"made up")
"""


@pytest.fixture
def work(tmp_path: Path) -> Path:
    return tmp_path / "work" / "trial"


def ffmpeg(tmp_path: Path, *refuses: str) -> Programs:
    script = tmp_path / "fake_ffmpeg.py"
    script.write_text(_FAKE.format(refuses=refuses), encoding="utf-8")
    return Programs((sys.executable, str(script)), NEVER.ffprobe)


def tried(programs: Programs, work: Path, film: Media = CONCERT) -> LeftAlone | None:
    path = Path("Concert 2018.mkv")
    return trial.refused(programs, path, film, NVENC, keeping(film, None, {}), work)


def test_a_track_ffmpeg_cant_put_in_a_copy_refuses_the_video_in_ffmpegs_words(
    tmp_path: Path, work: Path
):
    found = tried(ffmpeg(tmp_path, "1:2"), work)  # the subtitles' track

    assert found is not None
    assert (found.why, found.final) == ("trial", True)
    assert found.words == (
        "A .mkv copy couldn't hold all that it does: ffmpeg said “Subtitle codec 94213 is not "
        "supported.”"
    )
    assert not work.exists()


def test_a_trial_that_fails_for_another_reason_says_nothing_of_the_video(
    tmp_path: Path, work: Path
):
    """The made-up picture alone wouldn't go in either, or couldn't be made (the card is busy)."""
    assert tried(ffmpeg(tmp_path, "0:0"), work) is None
    assert tried(ffmpeg(tmp_path, "lavfi"), work) is None
    assert tried(NEVER, work) is None
    assert not work.exists()


def test_without_room_to_try_the_whole_of_it_nothing_is_said(
    tmp_path: Path, work: Path, monkeypatch: pytest.MonkeyPatch
):
    def full(_folder: Path) -> SimpleNamespace:
        return SimpleNamespace(free=999)

    monkeypatch.setattr(shutil, "disk_usage", full)

    assert tried(ffmpeg(tmp_path, "1:2"), work) is None


def test_a_trial_stops_when_asked(tmp_path: Path, work: Path):
    with pytest.raises(Stopped):
        trial.refused(
            ffmpeg(tmp_path), Path("Concert 2018.mkv"), CONCERT, NVENC,
            keeping(CONCERT, None, {}), work, lambda: True,
        )  # fmt: skip

    assert not work.exists()


@pytest.fixture
def film(tmp_path: Path, conn: sqlite3.Connection, videos: Path) -> Path:
    """A made-up film a trial refused, read and ticked, with Spanish subtitles."""
    path = videos / "Concert 2018.mkv"
    stat = path.stat()
    streams = (video(), audio(1), subtitle(2, tags={"language": "spa"}))
    kept = report(*streams, size=stat.st_size)
    with conn:
        conn.execute(
            "INSERT INTO videos (path, size, modified, probe, read_at, refused, refused_by) "
            "VALUES (?, ?, ?, ?, ?, ?, ?)",
            (str(path), stat.st_size, stat.st_mtime_ns, json.dumps(kept), DAY.isoformat(),
             WHY.words, trial.__version__),
        )  # fmt: skip
        conn.execute("UPDATE files SET facts = NULL WHERE path = ?", (str(path),))
    assert library.read_one(conn, NEVER, DAY)
    return path


def on_the_tree(conn: sqlite3.Connection, film: Path) -> tuple[str, str | None]:
    (found,) = (each for each in library.Snapshot(conn).videos if each.path == str(film))
    return found.state, found.reason


def shrunk(conn: sqlite3.Connection, film: Path, tmp_path: Path, *languages: str) -> shrink.Outcome:
    choice = shrink.Choice(languages=frozenset(languages) if languages else None)
    return shrink.shrink(
        conn, NEVER, film, choice, NVENC, places=Places(root_of=lambda _: tmp_path),
        now=lambda: DAY,
    )  # fmt: skip


def test_a_video_its_trial_refused_is_left_alone_on_the_tree_and_in_a_job(
    conn: sqlite3.Connection, film: Path, tmp_path: Path
):
    assert on_the_tree(conn, film) == ("left", WHY.words)
    assert str(film) not in [each.path for each in library.Snapshot(conn).ticked()]

    outcome = shrunk(conn, film, tmp_path)  # ffmpeg isn't asked again

    assert outcome.left_alone == WHY


def test_a_newer_tatami_tries_it_again(conn: sqlite3.Connection, film: Path):
    with conn:
        conn.execute("UPDATE videos SET refused_by = '0.0.1'")

    assert on_the_tree(conn, film) == ("worth", None)


def test_only_these_languages_may_leave_out_the_track_refused(conn: sqlite3.Connection, film: Path):
    """What a trial found with every track kept says nothing of a copy without one of them."""
    english = library.Choices("replace", "keep", None, "same", "hevc", ("eng",))
    library.keep_choices(conn, english)
    assert on_the_tree(conn, film) == ("worth", None)

    library.keep_choices(conn, replace(english, languages=("eng", "spa")))  # none left out

    assert on_the_tree(conn, film) == ("left", WHY.words)


def test_a_refusal_goes_when_the_video_changes(conn: sqlite3.Connection, film: Path):
    film.write_bytes(b"\0" * 5)
    library.read_again(conn, str(film))

    assert on_the_tree(conn, film) == ("unknown", None)
