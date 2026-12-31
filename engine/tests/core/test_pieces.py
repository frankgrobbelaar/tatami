"""Shrinking in pieces: the plan, the pieces' commands, the join and the final mux."""

from fractions import Fraction
from pathlib import PurePath
from typing import Any

import pytest

from tatami.core.encode import CARD_DECODING, ENCODERS
from tatami.core.keeping import keeping
from tatami.core.pieces import (
    OFFSET,
    Frames,
    concat_list,
    frames_from_packets,
    mux_command,
    piece_command,
    plan_pieces,
)
from tests.core.reports import attachment, audio, media, subtitle, video

FFMPEG = ("ffmpeg",)
TB = Fraction(1, 1000)


def _frames(count: int, *, gop: int = 48, step: int = 42, start: int = 0) -> Frames:
    """`count` frames `step` ticks apart, a keyframe every `gop`."""
    rows = [f"{start + n * step},{step},{'K__' if n % gop == 0 else '___'}" for n in range(count)]
    return frames_from_packets(rows, TB)


def test_packets_in_any_order_become_frames_in_time_order():
    rows = ["0,40,K__", "120,40,___", "40,40,___", "80,40,___", "-40,40,_D_", "N/A"]

    found = frames_from_packets(rows, TB)

    assert found.times == (0, 40, 80, 120)
    assert found.keys == (0,)
    assert found.end == 160


def test_a_variable_frame_rate_is_told_from_the_gaps():
    assert not _frames(100).variable
    rounded = frames_from_packets([f"{round(n * 1001 / 30)},33,___" for n in range(90)], TB)
    assert not rounded.variable  # 29.97 in a 1/1000 time base: 33 and 34
    vfr = frames_from_packets(["0,33,K__", "33,33,___", "133,33,___", "166,33,___"], TB)
    assert vfr.variable


def test_pieces_start_at_keyframes_about_every_few_minutes():
    frames = _frames(12_000, step=42, gop=48)  # 504 s: pieces at 0, 181 and 363 s

    pieces = plan_pieces(frames, Fraction(0), every=180)

    assert [piece.number for piece in pieces] == [0, 1, 2]
    assert sum(piece.frames for piece in pieces) == frames.count
    for piece in pieces:
        assert piece.first in frames.keys
    assert pieces[0].seek == 0
    assert pieces[-1].span is None  # the last reads to the end


def test_a_short_last_piece_joins_the_one_before():
    frames = _frames(24 * 200, step=42, gop=48)  # 200 s: a 20 s piece would be left over

    pieces = plan_pieces(frames, Fraction(0), every=180)

    assert len(pieces) == 1
    assert pieces[0].frames == frames.count


def test_each_piece_seeks_halfway_from_the_frame_before_and_reads_halfway_past_its_last():
    frames = _frames(600, step=40, gop=100)  # 24 s at 25 a second

    pieces = plan_pieces(frames, Fraction(0), every=8)

    second = pieces[1]
    assert second.first == 8000
    assert second.seek == Fraction(8000 - 20, 1000)
    assert second.span is not None
    # its last frame is at 15960; the next piece's first at 16000
    assert second.seek + second.span == Fraction(15960 + 16000, 2000)
    assert second.duration == Fraction(8)


def test_the_files_own_start_is_taken_off_the_seek():
    frames = _frames(600, step=40, gop=100, start=1400)

    pieces = plan_pieces(frames, Fraction(14, 10), every=8)

    assert pieces[1].seek == Fraction(1400 + 8000 - 20, 1000) - Fraction(14, 10)


def test_a_piece_keeps_every_frames_time():
    piece = plan_pieces(_frames(600, step=40, gop=100), Fraction(0), every=8)[1]
    options = ["-c:v", "hevc_nvenc"]

    command = piece_command(FFMPEG, PurePath("Concert 2018.mkv"), 0, piece, options, PurePath("p"))

    for wanted in (
        "-copyts",
        "-noautorotate",
        "passthrough",
        "-enc_time_base:v",
        "-output_ts_offset",
    ):
        assert wanted in command
    assert command[command.index("-frames:v") + 1] == str(piece.frames)
    assert "-hwaccel" not in command  # unless asked: the card can't decode everything
    decoded = piece_command(
        FFMPEG, PurePath("a.mkv"), 0, piece, options, PurePath("p"), decode=CARD_DECODING
    )
    assert decoded.index("-hwaccel") < decoded.index("-i")
    assert command[command.index("-f") + 1] == "nut"
    assert command.index("-ss") < command.index("-i")


def test_the_join_lists_each_piece_from_its_first_frame_for_its_exact_length():
    pieces = plan_pieces(_frames(600, step=40, gop=100), Fraction(0), every=8)

    listed = concat_list(pieces, ["a.nut", "b.nut", "c.nut"], TB)

    assert listed.splitlines() == [
        "ffconcat version 1.0",
        "file 'a.nut'",
        f"inpoint {OFFSET:.6f}",
        "duration 8.000000",
        "file 'b.nut'",
        f"inpoint {OFFSET + 8:.6f}",
        "duration 8.000000",
        "file 'c.nut'",
        f"inpoint {OFFSET + 16:.6f}",
        "duration 8.000000",
    ]


def _mux(container: str, *streams: dict[str, Any], **changes: Any) -> list[str]:
    found = media(container, *streams, **changes)
    return mux_command(
        FFMPEG,
        PurePath("pieces.txt"),
        PurePath(f"Concert 2018.{container}"),
        found,
        ENCODERS["hevc_nvenc"],
        PurePath(f"copy.{container}"),
        first=Fraction(0),
        tag="Tatami 1.0.0",
    )


def test_the_mux_takes_every_track_in_order_and_its_tags():
    command = _mux(
        "mkv",
        video(),
        audio(1),
        audio(2, "pcm_s24le"),
        subtitle(3),
        subtitle(4, "ass"),
        attachment(5),
    )

    maps = [command[n + 1] for n, part in enumerate(command) if part == "-map"]
    assert maps == ["0:0", "1:1", "1:2", "1:3", "1:4", "1:5"]
    for place in range(6):
        assert f"-map_metadata:s:{place}" in command
    assert command[command.index("-c:2") + 1] == "flac"
    assert "-map_chapters" in command
    assert command[command.index("-metadata") + 1] == "TATAMI=Tatami 1.0.0"
    assert command[-2:] == ["matroska", "copy.mkv"]


def test_a_trial_reads_only_the_end_of_the_original():
    """The same command, but for where it starts to read the original's own tracks."""
    film = media("mkv", video(), audio(1), subtitle(2))

    def command(ending: float | None) -> list[str]:
        return mux_command(
            FFMPEG, PurePath("pieces.txt"), PurePath("Concert 2018.mkv"), film,
            ENCODERS["hevc_nvenc"], PurePath("copy.mkv"), first=Fraction(0), tag="Tatami 1.0.0",
            ending=ending,
        )  # fmt: skip

    whole, end = command(None), command(1.0)

    at = end.index("-sseof")
    assert end[at : at + 4] == ["-sseof", "-1", "-i", "Concert 2018.mkv"]
    assert end[:at] + end[at + 2 :] == whole


def test_dolby_truehd_goes_into_an_mp4_only_when_ffmpeg_is_pressed():
    pressed = _mux("mp4", video(), audio(1, "truehd"))

    at = pressed.index("-strict")
    assert pressed[at + 1] == "experimental"
    assert "-strict" not in _mux("mkv", video(), audio(1, "truehd"))
    assert "-strict" not in _mux("mp4", video(), audio(1, "eac3"))


def test_mp4s_get_hvc1_flac_their_time_scale_and_their_tag_as_the_encoding_tool():
    command = _mux("mp4", video(time_base="1/30000"), audio(1, "pcm_s16le"))

    assert command[command.index("-tag:0") + 1] == "hvc1"
    assert command[command.index("-c:1") + 1] == "flac"
    assert command[command.index("-video_track_timescale") + 1] == "30000"
    assert "encoding_tool=Tatami 1.0.0" in command
    assert "+use_metadata_tags" not in command  # it would drop an MP4's cover


def test_a_mov_keeps_pcm_and_its_tag_in_its_own_keys():
    command = _mux("mov", video(), audio(1, "pcm_s24le"))

    assert "-c:1" not in command
    assert "+use_metadata_tags" in command
    assert "TATAMI=Tatami 1.0.0" in command


@pytest.mark.parametrize("container", ["ts", "m2ts"])
def test_transport_streams_keep_their_times_and_have_no_tag(container: str):
    command = _mux(container, video(), audio(1, "mp2"), format_name="mpegts")

    assert command[command.index("-muxdelay") + 1] == "0"
    assert ("-mpegts_m2ts_mode" in command) == (container == "m2ts")
    assert not any(part.startswith("TATAMI=") for part in command)


def test_a_turned_picture_is_turned_the_same_way_without_rotating_it():
    matrix = {"side_data_type": "Display Matrix", "rotation": 90}

    command = _mux("mp4", video(side_data_list=[matrix]), audio(1))

    turn = command.index("-display_rotation:v:0")
    assert command[turn + 1] == "90"
    assert turn < command.index("-f")  # an input option, set on the joined picture


def test_an_mp4s_chapter_track_is_written_again_not_copied_but_its_other_data_is():
    chapters: dict[str, Any] = {
        "index": 2, "codec_type": "data", "codec_name": "bin_data", "codec_tag_string": "text",
        "disposition": {},
    }  # fmt: skip
    telemetry = {**chapters, "index": 3, "codec_tag_string": "gpmd"}  # a camera's GPS and such

    command = _mux("mp4", video(), audio(1), chapters, telemetry)

    maps = [command[n + 1] for n, part in enumerate(command) if part == "-map"]
    assert maps == ["0:0", "1:1", "1:3"]


def test_stale_statistics_are_taken_off_the_new_picture():
    tagged = video(tags={"BPS-eng": "8000000", "ENCODER": "Lavc", "title": "Main"})

    command = _mux("mkv", tagged, audio(1))

    assert "BPS-eng=" in command
    assert "ENCODER=" in command
    assert "title=" not in command


def test_only_these_languages_maps_the_tracks_kept_and_moves_the_default():
    film = media(
        "mkv",
        video(),
        audio(1, disposition={}, tags={"language": "eng"}),
        audio(2, disposition={"default": 1}, tags={"language": "spa"}),
        audio(3, disposition={}, tags={}),
        subtitle(4, tags={"language": "fre"}),
    )
    kept = keeping(film, ["eng", "jpn"], {3: "jpn"})

    command = mux_command(
        FFMPEG, PurePath("pieces.txt"), PurePath("Concert 2018.mkv"), film,
        ENCODERS["hevc_nvenc"], PurePath("copy.mkv"), first=Fraction(0), tag="Tatami 1.0.0",
        keeping=kept,
    )  # fmt: skip

    maps = [command[n + 1] for n, part in enumerate(command) if part == "-map"]
    assert maps == ["0:0", "1:1", "1:3"]
    assert command[command.index("-map_metadata:s:2") + 1] == "1:s:3"  # its own tags, by index
    assert command[command.index("-disposition:1") + 1] == "default"  # English, the default now
    assert command[command.index("-metadata:s:2") + 1] == "language=jpn"  # as Whisper named it


def test_a_named_language_is_written_as_the_container_writes_it():
    film = media("mkv", video(), audio(1, tags={}), audio(2, tags={"language": "eng"}))

    command = mux_command(
        FFMPEG, PurePath("pieces.txt"), PurePath("Concert 2018.mkv"), film,
        ENCODERS["hevc_nvenc"], PurePath("copy.mkv"), first=Fraction(0), tag="Tatami 1.0.0",
        keeping=keeping(film, ["fra", "eng"], {1: "fra"}),
    )  # fmt: skip

    assert command[command.index("-metadata:s:1") + 1] == "language=fre"  # MKV's own form
