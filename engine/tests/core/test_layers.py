"""Dolby Vision and HDR10+ (docs/stack/dolby-vision.md): which layers a video's copy carries and
the record it holds, the tools' commands and what they say back, and the Matroska file Tatami
writes the picture with its layer in to. Made-up values throughout."""

import json
from fractions import Fraction
from pathlib import PurePath
from typing import Any

from tatami.core import layers, matroska
from tatami.core.layers import TO_81, Layers, layers_of, picture_tag, record, record_kind
from tatami.core.media import Dovi
from tests.core.reports import audio, media, video

PQ: dict[str, Any] = {"pix_fmt": "yuv420p10le", "color_transfer": "smpte2084", "codec_name": "hevc"}
HDR10_PLUS = [
    {"side_data_list": [{"side_data_type": "HDR Dynamic Metadata SMPTE2094-40 (HDR10+)"}]}
]


def dovi_record(profile: int = 8, **changes: Any) -> dict[str, Any]:
    """A Dolby Vision record as ffprobe gives it."""
    found: dict[str, Any] = {
        "side_data_type": "DOVI configuration record",
        "dv_version_major": 1,
        "dv_version_minor": 0,
        "dv_profile": profile,
        "dv_level": 6,
        "rpu_present_flag": 1,
        "el_present_flag": 1 if profile == 7 else 0,
        "bl_present_flag": 1,
        "dv_bl_signal_compatibility_id": {8: 1, 7: 6, 5: 0}.get(profile, 0),
        "dv_md_compression": "none",
    }
    found.update(changes)
    return found


def test_a_video_without_either_has_no_layers():
    assert layers_of(media("mkv", video(**PQ), audio(1))) is None


def test_dolby_vision_is_read_from_its_record_and_carried_as_it_is():
    found = media("mkv", video(**PQ, side_data_list=[dovi_record()]), audio(1))

    assert found.video is not None
    assert found.video.dovi == Dovi(1, 0, 8, 6, True, False, True, 1, 0)
    assert layers_of(found) == Layers(found.video.dovi, None, False)


def test_profile_7_becomes_8_1_its_minimal_enhancement_layer_dropped():
    found = layers_of(media("mkv", video(**PQ, side_data_list=[dovi_record(7)]), audio(1)))

    assert found == Layers(Dovi(1, 0, 8, 6, True, False, True, 1, 0), TO_81, False)


def test_hdr10_plus_and_both_together():
    plus = layers_of(media("mkv", video(**PQ), audio(1), frames=HDR10_PLUS))
    both = layers_of(
        media("mkv", video(**PQ, side_data_list=[dovi_record()]), audio(1), frames=HDR10_PLUS)
    )

    assert plus == Layers(None, None, True)
    assert plus is not None
    assert plus.words == "HDR10+"
    assert both is not None
    assert both.words == "Dolby Vision and HDR10+"


def test_the_record_is_dolbys_24_bytes():
    made = record(Dovi(1, 0, 8, 6, True, False, True, 1, 0))

    assert len(made) == 24
    # profile 8 (7 bits), level 6 (6 bits), the RPU and base layer there, no enhancement layer
    assert made[:5] == bytes([1, 0, 0x10, 0x35, 0x10])
    assert made[5:] == bytes(19)
    assert record(Dovi(1, 0, 5, 4, True, False, True, 0, 0))[2:5] == bytes([0x0A, 0x25, 0x00])


def test_the_record_is_named_by_its_profile_and_an_mp4_names_profile_5_apart():
    eight, five = Dovi(1, 0, 8, 6, True, False, True, 1), Dovi(1, 0, 5, 6, True, False, True, 0)

    assert record_kind(eight) == b"dvvC"
    assert record_kind(five) == b"dvcC"
    assert picture_tag(None) == "hvc1"
    assert picture_tag(Layers(eight, None, True)) == "hvc1"
    assert picture_tag(Layers(five, None, False)) == "dvh1"
    assert picture_tag(Layers(None, None, True)) == "hvc1"


def test_the_tools_read_the_picture_as_it_is_and_profile_7_is_converted():
    feed = layers.feed(["ffmpeg"], PurePath("D:/Films/Aurora.mkv"), 0)
    taken = layers.take_rpu(["dovi_tool"], PurePath("rpu.bin"), TO_81)

    assert feed[feed.index("-c:v") + 1] == "copy"
    assert feed[-3:] == ["-f", "hevc", "-"]
    assert "hevc_mp4toannexb" in feed
    assert taken == ["dovi_tool", "-m", "2", "extract-rpu", "-", "-o", "rpu.bin"]
    assert layers.take_rpu(["dovi_tool"], PurePath("rpu.bin"), None)[1] == "extract-rpu"
    first = layers.first_frame_feed(["ffmpeg"], PurePath("Aurora.mkv"), 0)
    assert first[-5:] == ["-frames:v", "1", "-f", "hevc", "-"]


def test_the_joined_picture_gets_its_parameter_sets_before_each_keyframe():
    joined = layers.joined_picture(["ffmpeg"], PurePath("pieces.txt"), PurePath("out.hevc"))

    assert "hevc_mp4toannexb,dump_extra=freq=keyframe" in joined


def test_dovi_tools_summary_says_the_frames_profile_and_kind():
    eight = layers.summary_of("Parsing RPU file...\n\nSummary:\n  Frames: 144\n  Profile: 8\n")
    full = layers.summary_of("Summary:\n  Frames: 3000\n  Profile: 7 (FEL)\n  DM version: 2\n")
    minimal = layers.summary_of("Summary:\n  Frames: 3000\n  Profile: 7 (MEL)\n")

    assert eight == layers.Summary(144, 8, False)
    assert full == layers.Summary(3000, 7, True)
    assert minimal == layers.Summary(3000, 7, False)
    assert layers.summary_of("Error: Invalid PPS index") is None


def test_the_joined_frames_times_and_keyframes_are_read_in_their_stored_order():
    report = {
        "streams": [{"time_base": "1/1000"}],
        "packets": [
            {"pts": 0, "flags": "K__"},
            {"pts": 167, "flags": "___"},
            {"pts": 83, "flags": "___"},
        ],
    }

    found = layers.stored_of(json.dumps(report))

    assert found == layers.Stored(1, 1000, (0, 167, 83), (True, False, False))
    assert layers.stored_of("not json") is None
    assert layers.stored_of(json.dumps({"streams": [], "packets": []})) is None


def test_a_raw_pictures_frames_follow_one_another_from_its_start():
    assert layers.spans_of("16467,0\n11150,16467\n7080,27617\n") == [
        (0, 16467),
        (16467, 11150),
        (27617, 7080),
    ]
    assert layers.spans_of("16467,0\n11150,20000\n") is None  # a gap: not this picture's


def test_hdr10_plus_is_compared_frame_by_frame_not_by_its_scenes():
    frame = {
        "BezierCurveData": {"Anchors": [1, 2], "KneePointX": 1, "KneePointY": 2},
        "LuminanceParameters": {"AverageRGB": 263, "MaxScl": [1, 2, 3]},
        "NumberOfWindows": 1,
        "TargetedSystemDisplayMaximumLuminance": 400,
    }
    one = {"SceneInfo": [{**frame, "SceneId": 0, "SceneFrameIndex": 4}]}
    other = {"SceneInfo": [{**frame, "SceneId": 4, "SceneFrameIndex": 0}]}

    assert layers.hdr10plus_frames(json.dumps(one)) == [frame]
    assert layers.hdr10plus_frames(json.dumps(one)) == layers.hdr10plus_frames(json.dumps(other))
    assert layers.hdr10plus_frames("{}") is None


# The Matroska file

VPS = bytes([0x40, 0x01, 0x0C])
SPS = bytes([0x42, 0x01, 0x01])
PPS = bytes([0x44, 0x01, 0xC1])
SEI = bytes([0x4E, 0x01, 0x05])
SLICE = bytes([0x26, 0x01, 0xAF, 0x00, 0x00, 0x03])  # an IDR slice, emulation prevented


def annex_b(*units: bytes) -> bytes:
    return b"".join(b"\x00\x00\x00\x01" + unit for unit in units)


def test_the_codec_data_is_the_first_frames_parameter_sets():
    first = annex_b(bytes([0x46, 0x01, 0x10]), VPS, SPS, PPS, SEI, SLICE)

    assert matroska.units(first)[1:4] == [VPS, SPS, PPS]
    assert matroska.parameter_sets(first) == annex_b(VPS, SPS, PPS)


def test_the_header_names_the_track_and_holds_the_dolby_vision_record():
    dovi = Dovi(1, 0, 8, 6, True, False, True, 1)

    plain = matroska.header(1280, 720, annex_b(VPS, SPS, PPS), None)
    dolby = matroska.header(1280, 720, annex_b(VPS, SPS, PPS), dovi)

    assert plain.startswith(bytes([0x1A, 0x45, 0xDF, 0xA3]))
    assert b"V_MPEGH/ISO/HEVC" in plain
    assert annex_b(VPS, SPS, PPS) in plain
    assert b"dvvC" not in plain
    assert record(dovi) in dolby
    assert b"dvvC" in dolby


def test_each_frame_is_a_cluster_at_its_time_in_nanoseconds():
    made = matroska.frame(matroska.nanoseconds(1001, Fraction(1, 24000)), SLICE, key=True)

    assert matroska.nanoseconds(1001, Fraction(1, 24000)) == 41_708_333
    assert matroska.nanoseconds(1, Fraction(1, 600)) == 1_666_667
    assert made.startswith(bytes([0x1F, 0x43, 0xB6, 0x75]))
    assert (41_708_333).to_bytes(4, "big") in made
    assert made.endswith(bytes([0x81, 0x00, 0x00, 0x80]) + SLICE)  # track 1, at +0, a keyframe
    assert matroska.frame(0, SLICE, key=False).endswith(bytes([0x81, 0x00, 0x00, 0x00]) + SLICE)
