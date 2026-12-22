"""A copy keeps everything its original holds but the picture it makes again: every sound and
subtitle track in order with its language, title and default or forced mark, fonts, chapters,
the file's own tags, a cover, the way the picture is turned, and HDR10's details. Integer PCM up
to 24 bits becomes FLAC (bit for bit, its depth kept) where the container takes FLAC."""

import sqlite3
from pathlib import Path

import pytest

from tatami import probe
from tatami.core.checks import same_mastering
from tatami.core.encode import Encoder
from tatami.core.media import Media
from tatami.ffmpeg import Programs
from tatami.places import Places
from tatami.shrink import Choice
from tests.media.clips import Clips
from tests.media.helpers import ANY_SAVING, on_drive, same_frames, shrunk

pytestmark = pytest.mark.slow


def _copy(
    conn: sqlite3.Connection,
    programs: Programs,
    encoder: Encoder,
    clip: Path,
    drive: Path,
    places: Places,
    saved: Path,
) -> tuple[Media, Media]:
    video = on_drive(clip, drive)
    outcome = shrunk(
        conn, programs, video, encoder, places, choice=Choice(folder=saved, least=ANY_SAVING)
    )
    assert outcome.done, outcome.left_alone
    return same_frames(programs, clip, saved / clip.name)


def test_an_mkv_keeps_every_track_and_label(
    conn: sqlite3.Connection,
    programs: Programs,
    encoder: Encoder,
    clips: Clips,
    drive: Path,
    places: Places,
    tmp_path: Path,
):
    before, after = _copy(conn, programs, encoder, clips.concert(), drive, places, tmp_path)

    assert [each.kind for each in after.streams] == [each.kind for each in before.streams]
    codecs = [each.codec for each in after.streams]
    assert codecs == [encoder.format, "aac", "flac", "subrip", "ass", "ttf"]
    flac = after.streams[2]
    assert flac.bits == 24  # the PCM's depth, kept
    for was, now in zip(before.streams, after.streams, strict=True):
        assert now.language == was.language
        assert now.title == was.title
        assert now.dispositions == was.dispositions
    assert after.streams[5].filename == "Made Up Sans.ttf"
    assert after.streams[5].tags.get("mimetype") == "application/x-truetype-font"
    assert after.chapters == before.chapters
    assert after.tags.get("title") == "Concert 2018"
    assert after.tags.get("COMMENT") == before.tags.get("COMMENT") == "A made-up concert"
    assert after.tatami is not None
    assert after.tatami.startswith("Tatami ")


def test_a_turned_mp4_keeps_its_turn_its_cover_its_subtitles_and_chapters(
    conn: sqlite3.Connection,
    programs: Programs,
    encoder: Encoder,
    clips: Clips,
    drive: Path,
    places: Places,
    tmp_path: Path,
):
    before, after = _copy(conn, programs, encoder, clips.turned(), drive, places, tmp_path)

    assert before.video is not None
    assert after.video is not None
    assert after.video.rotation == before.video.rotation == 90
    assert (after.video.width, after.video.height) == (before.video.width, before.video.height)
    codecs = [each.codec for each in after.streams if each.kind != "data"]
    assert codecs == [encoder.format, "aac", "flac", "mov_text", "png"]
    cover = next(each for each in after.streams if each.codec == "png")
    assert "attached_pic" in cover.dispositions
    assert [each.language for each in after.streams if each.kind == "audio"] == ["eng", "jpn"]
    assert [chapter.title for chapter in after.chapters] == ["Opening", "Encore"]
    assert after.tatami is not None  # as the encoding tool


def test_a_mov_keeps_its_pcm_and_float_pcm_is_copied(
    conn: sqlite3.Connection,
    programs: Programs,
    encoder: Encoder,
    clips: Clips,
    drive: Path,
    places: Places,
    tmp_path: Path,
):
    _, mov = _copy(conn, programs, encoder, clips.garden(), drive, places, tmp_path / "a")
    _, mkv = _copy(conn, programs, encoder, clips.floating(), drive, places, tmp_path / "b")

    assert [each.codec for each in mov.streams] == [encoder.format, "pcm_s24le"]
    assert mov.tatami is not None
    assert [each.codec for each in mkv.streams] == [encoder.format, "pcm_f32le"]


def test_hdr10s_details_are_kept(
    conn: sqlite3.Connection,
    programs: Programs,
    encoder: Encoder,
    clips: Clips,
    drive: Path,
    places: Places,
    tmp_path: Path,
):
    clip = clips.fireworks()
    original = probe.read(programs, clip)
    assert original.video is not None
    assert original.video.hdr == "hdr10"

    _, after = _copy(conn, programs, encoder, clip, drive, places, tmp_path)

    assert after.video is not None
    assert after.video.hdr == "hdr10"
    assert after.video.light == original.video.light == (1000, 400)
    assert original.video.mastering is not None
    assert same_mastering(original.video.mastering, after.video.mastering)  # as near as units go
