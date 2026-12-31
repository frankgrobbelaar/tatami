"""A trial of each video's copy before any of the work (tatami/trial.py), with ffmpeg itself: it
lets by every video a copy can keep whole, and finds in a moment what its container wouldn't give
back, which only the check after the whole shrink would have found."""

import sqlite3
from pathlib import Path

import pytest

from tatami import probe, trial
from tatami.core.choices import Format
from tatami.core.decide import CONTAINERS, READ_AS
from tatami.core.encode import Encoder, picture_options
from tatami.core.keeping import keeping
from tatami.core.pieces import MUXERS
from tatami.ffmpeg import Programs, run_checked
from tatami.places import Places
from tatami.shrink import Choice
from tests.media.clips import Clips
from tests.media.helpers import ANY_SAVING, on_drive, same_frames, shrunk

pytestmark = pytest.mark.slow


@pytest.mark.parametrize(
    ("container", "format_"),
    [(container, format_) for container, held in CONTAINERS.items() for format_ in sorted(held)],
)
def test_each_container_gives_back_the_formats_tatami_puts_in_it(
    programs: Programs,
    encoder: Encoder,
    svt: Encoder,
    tmp_path: Path,
    container: str,
    format_: Format,
):
    """And ffprobe calls it the kind of file its name says."""
    maker = encoder if encoder.format == format_ else svt
    if maker.format != format_:
        pytest.skip("no HEVC encoder works on this PC")
    copy = tmp_path / f"copy.{container}"
    command = [
        *(*programs.ffmpeg, "-nostdin", "-v", "error", "-f", "lavfi", "-i"),
        *("testsrc2=size=640x360:rate=24", "-frames:v", "12"),
        *(*picture_options(maker, maker.starts["same"]), "-f", MUXERS[container], str(copy)),
    ]

    run_checked(programs, command, "Making it")

    found = probe.read(programs, copy)
    assert found.format_name == READ_AS[container]
    assert found.video is not None
    assert found.video.codec == format_


@pytest.mark.parametrize(
    "which",
    [
        "holiday",
        "phone",
        "by_the_millisecond",
        "concert",
        "talking",
        "turned",
        "garden",
        "floating",
        "chapters_together",
        "short_commentary",
        "cinema",
    ],
)
def test_a_video_a_copy_can_keep_whole_passes(
    programs: Programs, encoder: Encoder, clips: Clips, tmp_path: Path, which: str
):
    clip: Path = getattr(clips, which)()
    media = probe.read(programs, clip)
    work = tmp_path / "trial"

    found = trial.refused(programs, clip, media, encoder, keeping(media, None, {}), work)

    assert found is None
    assert not work.exists()


@pytest.mark.parametrize("container", ["mkv", "mp4"])
def test_a_video_shrunk_with_only_some_languages_passes(
    programs: Programs, encoder: Encoder, clips: Clips, tmp_path: Path, container: str
):
    clip = clips.talking(container)
    media = probe.read(programs, clip)
    keep = keeping(media, ["eng", "fra"], {3: "fra"})
    assert keep.left_out

    assert trial.refused(programs, clip, media, encoder, keep, tmp_path / "trial") is None


def test_a_track_its_copy_would_turn_on_is_found_before_any_of_the_work(
    conn: sqlite3.Connection,
    programs: Programs,
    encoder: Encoder,
    clips: Clips,
    drive: Path,
    places: Places,
):
    clip = clips.quiet_subtitles()
    video = on_drive(clip, drive)

    outcome = shrunk(conn, programs, video, encoder, places)

    assert outcome.left_alone is not None
    assert (outcome.left_alone.why, outcome.left_alone.words) == (
        "trial",
        "A .mp4 copy would turn on its subtitles, which are off unless they're chosen.",
    )
    assert outcome.seconds == {}  # nothing was measured
    assert conn.execute("SELECT COUNT(*) FROM searches").fetchone()[0] == 0
    assert video.read_bytes() == clip.read_bytes()  # untouched
    assert not list((drive / ".tatami-work").iterdir())
    kept = conn.execute("SELECT refused FROM videos").fetchone()
    assert kept["refused"] == outcome.left_alone.words


def test_the_same_video_is_shrunk_without_the_track(
    conn: sqlite3.Connection,
    programs: Programs,
    encoder: Encoder,
    clips: Clips,
    drive: Path,
    places: Places,
):
    video = on_drive(clips.quiet_subtitles(), drive)
    english = Choice(languages=frozenset({"eng"}), least=ANY_SAVING)

    outcome = shrunk(conn, programs, video, encoder, places, choice=english)

    assert outcome.done, outcome.left_alone
    copy = probe.read(programs, video)
    assert [each.kind for each in copy.streams] == ["video", "audio"]


@pytest.mark.parametrize("which", ["chapters_together", "cinema"])
def test_what_an_mp4_holds_that_ffmpeg_writes_its_own_way_is_kept(
    conn: sqlite3.Connection,
    programs: Programs,
    encoder: Encoder,
    clips: Clips,
    drive: Path,
    places: Places,
    tmp_path: Path,
    which: str,
):
    """Chapters that start together, and Dolby TrueHD."""
    clip: Path = getattr(clips, which)()
    choice = Choice(folder=tmp_path / "saved", least=ANY_SAVING)

    outcome = shrunk(conn, programs, on_drive(clip, drive), encoder, places, choice=choice)

    assert outcome.done, outcome.left_alone
    before, after = same_frames(programs, clip, tmp_path / "saved" / clip.name)
    assert [each.codec for each in after.audio] == [each.codec for each in before.audio]
    assert [(each.start, each.title) for each in after.chapters] == [
        (each.start, each.title) for each in before.chapters
    ]
