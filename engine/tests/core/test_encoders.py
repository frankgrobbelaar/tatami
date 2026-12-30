"""Each encoder's options, ffmpeg's progress, the manifest and the size a copy comes to."""

from dataclasses import replace
from fractions import Fraction
from typing import Any

import pytest

from tatami.core.encode import (
    CARD_DECODING,
    ENCODERS,
    ORDER,
    decoding,
    on_grid,
    picture_options,
    recipe,
)
from tatami.core.manifest import Manifest, Source, from_json, piece_name, to_json
from tatami.core.pieces import Piece
from tatami.core.progress import Ticks
from tatami.core.sizes import predict_size
from tests.core.reports import audio, media, subtitle, video


def test_nvenc_makes_hevc_main10_led_by_quality_alone():
    options = picture_options(ENCODERS["hevc_nvenc"], 27)

    assert options[options.index("-cq") + 1] == "27"
    assert options[options.index("-rc") + 1] == "vbr"
    assert options[options.index("-b:v") + 1] == "0"
    assert options[options.index("-maxrate") + 1] == "400M"  # NVENC's own ceiling out of the way
    assert options[options.index("-profile:v") + 1] == "main10"
    assert options[-1] == "p010le"


def test_nvencs_av1_has_no_hevc_profile():
    assert "-profile:v" not in picture_options(ENCODERS["av1_nvenc"], 34)


@pytest.mark.parametrize(
    ("name", "setting", "i", "p"), [("hevc_amf", 26, "24", "26"), ("av1_amf", 136, "128", "136")]
)
def test_amf_takes_constant_quantisers_whose_direction_is_certain(
    name: str, setting: float, i: str, p: str
):
    # AMD's QVBR level couldn't be proven to run the same way as a quantiser (no AMD card here),
    # and the search needs higher to mean smaller: constant QPs always do, as Kura's AMF had.
    options = picture_options(ENCODERS[name], setting)

    assert options[options.index("-rc") + 1] == "cqp"
    assert options[options.index("-qp_i") + 1] == i
    assert options[options.index("-qp_p") + 1] == p
    assert "-qvbr_quality_level" not in options
    assert options[options.index("-usage") + 1] == "transcoding"
    assert ("-profile:v" in options) == name.startswith("hevc")


def test_amfs_av1_quantisers_run_on_av1s_own_scale():
    # AV1's quantiser runs from 0 to 255, four steps for each of HEVC's.
    encoder = ENCODERS["av1_amf"]

    assert (encoder.lowest, encoder.highest, encoder.notch) == (48, 220, 4)
    assert encoder.starts == {"same": 136, "closer": 124, "smaller": 152}


@pytest.mark.parametrize("name", ["hevc_qsv", "av1_qsv"])
def test_quick_sync_takes_its_global_quality(name: str):
    options = picture_options(ENCODERS[name], 25)

    assert options[options.index("-global_quality") + 1] == "25"
    assert options[options.index("-preset") + 1] == "slower"
    assert options[-1] == "p010le"


def test_svt_av1_on_the_processor():
    options = picture_options(ENCODERS["libsvtav1"], 34)

    assert options[options.index("-crf") + 1] == "34"
    assert options[options.index("-preset") + 1] == "8"
    assert options[-1] == "yuv420p10le"


def test_the_cards_encoders_come_first_and_the_processor_last():
    assert ORDER["hevc"] == ("hevc_nvenc", "hevc_amf", "hevc_qsv")
    assert ORDER["av1"][-1] == "libsvtav1"


def test_settings_snap_to_the_encoders_notches_and_range():
    nvenc = ENCODERS["hevc_nvenc"]

    assert on_grid(nvenc, 26.4) == 26
    assert on_grid(nvenc, 5) == nvenc.lowest
    assert on_grid(nvenc, 99) == nvenc.highest


def test_a_recipe_changes_when_the_options_do():
    assert recipe(ENCODERS["hevc_nvenc"]) != recipe(ENCODERS["av1_nvenc"])
    assert recipe(ENCODERS["hevc_nvenc"]) == recipe(ENCODERS["hevc_nvenc"])


def test_the_card_decodes_while_its_decoders_fit():
    assert decoding(1, 3840, 2160, "hevc") == CARD_DECODING  # a piece
    assert decoding(11, 3840, 2160, "hevc") == CARD_DECODING  # a probe of ten windows, scored
    assert decoding(20, 3840, 2160, "hevc") == ()  # twenty of them: the processor
    assert decoding(20, 1920, 1080, "h264") == CARD_DECODING


def test_the_card_decodes_only_what_it_reads_as_the_processor_does():
    """A graphics card can read MPEG-4 with B-frames wrongly, and a copy made from its reading
    and checked against it would pass: the processor reads everything the card isn't known to
    read right."""
    for codec in ("h264", "hevc", "vp9", "av1"):
        assert decoding(1, 1920, 1080, codec) == CARD_DECODING
    for codec in ("mpeg4", "msmpeg4v3", "mpeg2video", "vc1", "wmv3", "vp8", "mjpeg", "theora"):
        assert decoding(1, 720, 480, codec) == ()


def test_ffmpegs_progress_blocks_become_ticks():
    ticks = Ticks()
    lines = ["frame=120", "out_time_us=5005000", "speed=2.51x", "progress=continue"]
    lines += ["frame=240", "out_time_us=N/A", "speed=N/A", "progress=end"]

    found = [tick for line in lines if (tick := ticks.feed(line)) is not None]

    assert [(tick.frame, tick.seconds, tick.speed, tick.end) for tick in found] == [
        (120, 5.005, 2.51, False),
        (240, None, None, True),
    ]


def _manifest(**changes: Any) -> Manifest:
    pieces = (
        Piece(0, 0, 4320, Fraction(0), Fraction(18019, 100), Fraction(180180, 1000)),
        Piece(1, 180180, 2000, Fraction(36031, 200), None, Fraction(83417, 1000)),
    )
    found = Manifest(
        Source("D:\\Videos\\Holidays\\Concert 2018.mkv", 2_400_000_000, 1_700_000_000_000_000_000),
        "hevc_nvenc", 27.0, "same", 93.0, Fraction(1, 1000), 0, 6320, pieces,
    )  # fmt: skip
    return replace(found, **changes)


def test_a_manifest_is_written_and_read_back_exactly():
    plan = _manifest(accessed=132_065_820_000_000_000).with_done(0, 123_456)

    again = from_json(to_json(plan))

    assert again == plan
    assert again is not None
    assert [piece.number for piece in again.todo()] == [1]
    assert again.frames_done() == 4320
    assert piece_name(again.pieces[1]) == "piece0001.nut"


def test_a_manifest_from_before_the_last_access_was_kept_still_carries_on():
    written = to_json(_manifest())
    del written["accessed"]

    again = from_json(written)

    assert again == _manifest()
    assert again is not None
    assert again.accessed is None


def test_a_checked_manifest_keeps_where_its_worst_second_is():
    plan = _manifest(checked=True, mean=95.0, worst=92.5, worst_at=611.25)

    assert from_json(to_json(plan)) == plan
    written = to_json(plan)
    del written["worstAt"]  # written before Tatami kept it
    again = from_json(written)
    assert again is not None
    assert (again.worst, again.worst_at) == (92.5, None)


def test_a_manifest_from_another_version_or_damaged_isnt_used():
    written = to_json(_manifest())

    assert from_json({**written, "version": 99}) is None
    assert from_json({**written, "pieces": [{"number": "x"}]}) is None
    assert from_json({}) is None


def test_the_copys_size_is_the_picture_at_its_rate_and_everything_else_as_it_is():
    found = media(
        "mkv",
        video(),
        audio(1, bit_rate="640000"),
        audio(2, "pcm_s24le", channels=2, sample_rate="48000", bit_rate="2304000"),
        subtitle(3),
        duration="1000.0",
    )

    flac = predict_size(found, 4_000_000, flac=True)
    pcm = predict_size(found, 4_000_000, flac=False)

    picture, ac3, lpcm = 500_000_000, 80_000_000, 288_000_000
    assert flac == pytest.approx((picture + ac3 + lpcm * 0.6 + 25_000) / 0.996, rel=1e-6)
    assert pcm == pytest.approx((picture + ac3 + lpcm + 25_000) / 0.996, rel=1e-6)
