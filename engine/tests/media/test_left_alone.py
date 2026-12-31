"""Videos Tatami leaves as they are, each with its reason: interlaced (idet tells when the file
doesn't), a container that can't hold HEVC or AV1, two pictures, a cover an MKV copy would lose,
a file that isn't the kind its name says, Tatami's own copy, a video already small, and one whose
copy would save less than the least saving. (Dolby Vision, HDR10+ and data tracks a container
refuses can't be made with Tatami's ffmpeg: tests/core/test_decide.py covers them from ffprobe's
reports.)"""

import sqlite3
import subprocess
from pathlib import Path

import pytest

from tatami.core.encode import Encoder, picture_options
from tatami.ffmpeg import Programs
from tatami.places import Places
from tatami.shrink import Choice
from tests.media.clips import Clips
from tests.media.helpers import ANY_SAVING, on_drive, shrunk

pytestmark = pytest.mark.slow


@pytest.mark.parametrize(
    ("which", "why"),
    [
        ("woven", "interlaced"),
        ("woven_quietly", "interlaced"),
        ("program_stream", "container"),
        ("two_views", "pictures"),
        ("covered", "cover"),
        ("misnamed", "kind"),
    ],
)
def test_videos_tatami_cant_shrink_whole_are_left_alone(
    conn: sqlite3.Connection,
    programs: Programs,
    encoder: Encoder,
    clips: Clips,
    drive: Path,
    places: Places,
    which: str,
    why: str,
):
    clip = getattr(clips, which)()
    video = on_drive(clip, drive)

    outcome = shrunk(conn, programs, video, encoder, places)

    assert outcome.left_alone is not None
    assert outcome.left_alone.why == why
    assert video.read_bytes() == clip.read_bytes()  # untouched
    assert not (drive / ".tatami-work").exists() or not list((drive / ".tatami-work").iterdir())


def test_chapters_ffmpeg_lists_out_of_order_are_left_alone_before_any_work(
    conn: sqlite3.Connection,
    programs: Programs,
    encoder: Encoder,
    clips: Clips,
    drive: Path,
    places: Places,
):
    """Two chapters sharing an ID in the file: ffmpeg lists the later over the earlier, and a
    copy made from its list reads back a chapter short. So it's left as it is, with why."""
    clip = clips.shared_chapter_id()
    video = on_drive(clip, drive)

    outcome = shrunk(conn, programs, video, encoder, places)

    assert outcome.left_alone is not None
    assert outcome.left_alone.why == "chapters"
    assert video.read_bytes() == clip.read_bytes()  # untouched
    assert conn.execute("SELECT COUNT(*) FROM searches").fetchone()[0] == 0  # nothing measured


def test_tatamis_own_copy_is_left_alone(
    conn: sqlite3.Connection,
    programs: Programs,
    encoder: Encoder,
    clips: Clips,
    drive: Path,
    places: Places,
):
    video = on_drive(clips.holiday(), drive)
    assert shrunk(conn, programs, video, encoder, places).done

    again = shrunk(conn, programs, video, encoder, places)

    assert again.left_alone is not None
    assert again.left_alone.why == "shrunk"


def test_a_video_already_small_is_left_alone(
    conn: sqlite3.Connection,
    programs: Programs,
    encoder: Encoder,
    clips: Clips,
    drive: Path,
    places: Places,
):
    small = drive / "Videos" / f"Lecture 2023.{'mkv'}"
    command = [
        *programs.ffmpeg, "-nostdin", "-v", "error", "-y", "-i", str(clips.holiday()),
        *picture_options(encoder, encoder.highest), "-c:a", "copy", str(small),
    ]  # fmt: skip
    subprocess.run(command, check=True, timeout=120, capture_output=True)

    outcome = shrunk(conn, programs, small, encoder, places)

    assert outcome.left_alone is not None
    assert outcome.left_alone.why == "small"


def test_a_copy_that_would_save_too_little_is_left_alone_after_measuring(
    conn: sqlite3.Connection,
    programs: Programs,
    encoder: Encoder,
    clips: Clips,
    drive: Path,
    places: Places,
):
    video = on_drive(clips.holiday(), drive)

    outcome = shrunk(conn, programs, video, encoder, places, choice=Choice(least=0.99))

    assert outcome.left_alone is not None
    assert outcome.left_alone.why == "saving"
    assert "save enough" in outcome.left_alone.words
    measured = conn.execute("SELECT COUNT(*) FROM searches").fetchone()[0]
    assert measured == 1  # remembered: asking again doesn't measure again
    assert ANY_SAVING == 0.0
