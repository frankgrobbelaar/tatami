"""Only these languages, for real: a copy keeps the sound and subtitles in the languages chosen and
those that don't say, the default moved to a kept track, Whisper's name written on a track that
didn't say its own, and every check passed. And Whisper itself naming English that Windows' own
speech synthesizer says at test time (skipped without the model: set TATAMI_WHISPER_SMALL_DIR to
a folder holding it). No recording goes in the repo."""

import os
import shutil
import sqlite3
import subprocess
from collections.abc import Callable
from pathlib import Path

import pytest

from tatami import probe
from tatami.config import DataPaths
from tatami.core.encode import Encoder
from tatami.core.keeping import LeftOut
from tatami.core.media import Media
from tatami.ffmpeg import Programs
from tatami.naming import Naming
from tatami.places import Places
from tatami.shrink import Choice, shrink
from tatami.tools import Tools
from tests.media.clips import Clips
from tests.media.helpers import ANY_SAVING, NOW, ignore, never, on_drive

pytestmark = pytest.mark.slow

# Read as the tests are collected: each test then runs without it (tests/conftest.py).
_WHISPER = os.environ.get("TATAMI_WHISPER_SMALL_DIR")


class Named:
    """Stands in for Whisper's naming: these languages for the tracks that don't say theirs."""

    def __init__(self, found: dict[int, str | None]) -> None:
        self.found = found

    def names(
        self,
        _conn: sqlite3.Connection,
        _programs: Programs,
        _video_id: int,
        _path: Path,
        _media: Media,
        _stop: Callable[[], bool],
    ) -> dict[int, str | None]:
        return self.found


def _copy(
    conn: sqlite3.Connection,
    programs: Programs,
    encoder: Encoder,
    places: Places,
    video: Path,
    saved: Path,
    languages: frozenset[str],
    named: dict[int, str | None] | None = None,
) -> tuple[LeftOut | None, Media]:
    outcome = shrink(
        conn, programs, video, Choice(folder=saved, least=ANY_SAVING, languages=languages),
        encoder, places=places, now=lambda: NOW, report=ignore, stop=never, every=1.0,
        naming=Named(named or {}),  # type: ignore[arg-type]
    )  # fmt: skip
    assert outcome.done, outcome.left_alone
    return outcome.left_out, probe.read(programs, saved / video.name)


def _tracks(found: Media) -> list[tuple[str, str | None, bool]]:
    return [
        (each.kind, each.language, "default" in each.dispositions)
        for each in found.streams
        if each.kind in ("audio", "subtitle")
    ]


def test_a_copy_keeps_only_the_languages_chosen_and_moves_the_default(
    conn: sqlite3.Connection,
    programs: Programs,
    encoder: Encoder,
    clips: Clips,
    drive: Path,
    places: Places,
    tmp_path: Path,
):
    video = on_drive(clips.talking(), drive)
    before = probe.read(programs, video)

    left, after = _copy(conn, programs, encoder, places, video, tmp_path, frozenset({"eng"}))

    assert _tracks(after) == [
        ("audio", "eng", True),  # the default now: the Spanish went
        ("audio", None, False),  # it doesn't say: kept
        ("subtitle", "eng", True),
    ]
    assert left == LeftOut(1, 2, ("spa", "fra"))
    assert after.video is not None
    assert before.video is not None
    assert (
        probe.frames(programs, video, before).count
        == probe.frames(programs, tmp_path / video.name, after).count
    )  # every frame


def test_whispers_name_is_written_on_the_track_that_didnt_say(
    conn: sqlite3.Connection,
    programs: Programs,
    encoder: Encoder,
    clips: Clips,
    drive: Path,
    places: Places,
    tmp_path: Path,
):
    mkv = on_drive(clips.talking(), drive)
    mp4 = on_drive(clips.talking("mp4"), drive)

    _, from_mkv = _copy(conn, programs, encoder, places, mkv, tmp_path / "a",
                        frozenset({"spa", "fra"}), {3: "fra"})  # fmt: skip
    _, from_mp4 = _copy(conn, programs, encoder, places, mp4, tmp_path / "b",
                        frozenset({"spa", "fra"}), {3: "fra"})  # fmt: skip

    assert _tracks(from_mkv) == [
        ("audio", "spa", True),
        ("audio", "fre", False),  # Whisper's French, as an MKV writes it
        ("subtitle", "spa", True),
        ("subtitle", "fre", False),
    ]
    assert [language for kind, language, _ in _tracks(from_mp4) if kind == "audio"] == [
        "spa",
        "fra",  # as an MP4 writes it
    ]


def test_whisper_names_english_it_hears(
    conn: sqlite3.Connection,
    programs: Programs,
    paths: DataPaths,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
):
    if not _WHISPER or not Path(_WHISPER).is_dir():
        pytest.skip("needs Whisper small: set TATAMI_WHISPER_SMALL_DIR to a folder holding it")
    speech = tmp_path / "speech.wav"
    _say(
        "Good evening. Tonight we walk through a quiet garden by the river, where the old trees "
        "lean over the water and the birds settle in for the night. The gardener tells us how "
        "she planted every rose by hand, many years ago.",
        speech,
    )
    video = tmp_path / "Garden 2020.mkv"
    subprocess.run(
        [
            *programs.ffmpeg, "-nostdin", "-v", "error", "-y",
            *("-f", "lavfi", "-i", "testsrc2=size=320x180:rate=25:duration=12", "-i", str(speech)),
            *("-map", "0:v", "-map", "1:a", "-c:v", "mpeg4", "-c:a", "aac", "-shortest"),
            *("-metadata:s:a:0", "language=und", str(video)),
        ],
        check=True, capture_output=True, timeout=120,
    )  # fmt: skip
    monkeypatch.setenv("TATAMI_WHISPER_SMALL_DIR", _WHISPER)
    with conn:
        conn.execute("INSERT INTO settings VALUES ('name_languages', 'true')")
    video_id, media = probe.remembered(conn, programs, video, NOW)
    naming = Naming(paths, Tools(paths), lambda: programs, now=lambda: NOW)

    assert naming.names(conn, programs, video_id, video, media) == {1: "eng"}
    share = conn.execute("SELECT share FROM named").fetchone()["share"]
    assert share >= 0.9


def _say(words: str, wav: Path) -> None:
    """English said by Windows' own speech synthesizer, into a WAV file."""
    shell = shutil.which("powershell")
    if shell is None:
        pytest.skip("needs Windows' speech synthesizer")
    script = (
        "Add-Type -AssemblyName System.Speech; "
        "$s = New-Object System.Speech.Synthesis.SpeechSynthesizer; "
        f"$s.SetOutputToWaveFile('{wav}'); $s.Speak('{words}'); $s.Dispose()"
    )
    ran = subprocess.run(
        [shell, "-NoProfile", "-NonInteractive", "-Command", script],
        capture_output=True, timeout=120, check=False,
    )  # fmt: skip
    if ran.returncode != 0 or not wav.is_file():
        pytest.skip("Windows' speech synthesizer couldn't speak here")
