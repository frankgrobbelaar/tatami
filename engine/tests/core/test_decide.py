"""Whether a video is worth shrinking, and why not, from what it holds."""

import pytest

from tatami.core.choices import Format
from tatami.core.decide import (
    copy_differs,
    in_use,
    left_alone,
    no_room,
    no_smaller,
    not_worth,
    offline,
)
from tests.core.reports import LIGHT, MASTERING_HEVC, attachment, audio, media, subtitle, video


def test_an_ordinary_video_is_shrunk():
    assert left_alone(media("mkv", video(), audio(1)), "hevc") is None


def test_one_tatami_made_is_left_alone():
    found = left_alone(media("mkv", video(), audio(1), tags={"TATAMI": "Tatami 1.0.0"}), "hevc")

    assert found is not None
    assert found.why == "shrunk"
    assert found.words == "Already shrunk by Tatami."


def test_an_mp4_tatami_made_is_known_by_its_encoding_tool():
    tags = {"encoder": "Tatami 1.0.0; hevc_nvenc cq 27; same: worst 93.4, mean 94.9; 2026-12-22"}

    found = left_alone(media("mp4", video(), audio(1), tags=tags), "hevc")

    assert found is not None
    assert found.why == "shrunk"


def test_another_programs_encoding_tool_isnt_tatamis():
    assert left_alone(media("mp4", video(), audio(1), tags={"encoder": "Lavf62"}), "hevc") is None


@pytest.mark.parametrize("container", ["avi", "wmv", "flv", "mpg", "vob", "3gp", ""])
def test_containers_that_cant_hold_the_format_under_their_name(container: str):
    found = left_alone(media(container, video(), audio(1)), "hevc")

    assert found is not None
    assert found.why == "container"
    assert "keeps names and extensions" in found.words


@pytest.mark.parametrize(
    ("container", "format_", "words"),
    [
        ("webm", "hevc", "A .webm holds AV1 only"),
        ("ts", "av1", "A .ts holds HEVC only"),
        ("m2ts", "av1", "A .m2ts holds HEVC only"),
    ],
)
def test_a_container_that_holds_the_other_format_only(container: str, format_: Format, words: str):
    found = left_alone(media(container, video(), audio(1)), format_)

    assert found is not None
    assert found.why == "container"
    assert found.words.startswith(words)


@pytest.mark.parametrize("container", ["mkv", "mp4", "m4v", "mov", "ts", "m2ts", "mts"])
def test_hevc_goes_in_each_supported_container(container: str):
    assert left_alone(media(container, video(), audio(1)), "hevc") is None


def test_two_pictures_are_left_alone():
    found = left_alone(media("mkv", video(0), video(1), audio(2)), "hevc")

    assert found is not None
    assert found.why == "pictures"


def test_a_cover_isnt_a_second_picture():
    cover = video(2, codec_name="mjpeg", disposition={"attached_pic": 1})

    assert left_alone(media("mp4", video(), audio(1), cover), "hevc") is None


def test_dolby_vision_is_left_alone():
    dovi = video(side_data_list=[{"side_data_type": "DOVI configuration record"}])

    found = left_alone(media("mkv", dovi, audio(1)), "hevc")

    assert found is not None
    assert found.why == "dolby_vision"
    assert "would lose its extra layer" in found.words


def test_hdr10_plus_is_left_alone():
    hdr = video(codec_name="hevc", pix_fmt="yuv420p10le", color_transfer="smpte2084")
    first = [{"side_data_list": [{"side_data_type": "HDR Dynamic Metadata SMPTE2094-40 (HDR10+)"}]}]

    found = left_alone(media("mkv", hdr, audio(1), frames=first), "hevc")

    assert found is not None
    assert found.why == "hdr10plus"


def test_hdr10_is_shrunk_by_an_encoder_that_keeps_it_and_left_alone_otherwise():
    hdr = video(
        pix_fmt="yuv420p10le",
        color_primaries="bt2020",
        color_transfer="smpte2084",
        color_space="bt2020nc",
        side_data_list=[MASTERING_HEVC, LIGHT],
    )
    found = media("mkv", hdr, audio(1))

    assert left_alone(found, "hevc", keeps_hdr10=True) is None
    lost = left_alone(found, "hevc", keeps_hdr10=False)
    assert lost is not None
    assert lost.why == "hdr10"


def test_interlaced_as_the_file_says_or_as_idet_finds():
    said = left_alone(media("mkv", video(field_order="tt"), audio(1)), "hevc")
    unsure = media("mkv", video(field_order="unknown"), audio(1))

    assert said is not None
    assert said.why == "interlaced"
    assert left_alone(unsure, "hevc", interlaced=False) is None
    found = left_alone(unsure, "hevc", interlaced=True)
    assert found is not None
    assert found.why == "interlaced"


@pytest.mark.parametrize("pixels", ["yuv422p10le", "yuv444p", "gbrp", "yuv420p12le"])
def test_colour_finer_than_tatamis_formats_is_left_alone(pixels: str):
    found = left_alone(media("mkv", video(pix_fmt=pixels), audio(1)), "hevc")

    assert found is not None
    assert found.why == "colour"


def test_a_data_track_its_container_wont_take_back():
    found = left_alone(media("mov", video(), audio(1)), "hevc", data_refused="tmcd")

    assert found is not None
    assert found.why == "data"
    assert "(tmcd)" in found.words


def test_already_small_hevc():
    small = video(codec_name="hevc", pix_fmt="yuv420p10le", bit_rate="3000000")
    big = video(codec_name="hevc", pix_fmt="yuv420p10le", bit_rate="9000000")

    found = left_alone(media("mkv", small, audio(1)), "hevc")

    assert found is not None
    assert found.why == "small"
    assert found.words == "Already small: it's HEVC."
    assert left_alone(media("mkv", big, audio(1)), "hevc") is None


def test_a_fast_picture_may_carry_more_before_its_small():
    fast = video(codec_name="av1", pix_fmt="yuv420p10le", bit_rate="5000000", avg_frame_rate="60/1")

    assert left_alone(media("mkv", fast, audio(1)), "hevc") is not None  # 6 Mbps at 60


def test_a_shade_over_30_a_second_isnt_fast():
    shade = video(codec_name="av1", pix_fmt="yuv420p10le", bit_rate="5000000",
                  avg_frame_rate="3002/100")  # fmt: skip

    assert left_alone(media("mkv", shade, audio(1)), "hevc") is None  # 4 Mbps at 30


def test_not_worth_under_the_least_saving():
    assert not_worth(1000, 850, 0.10) is None
    found = not_worth(1000, 950, 0.10)
    assert found is not None
    assert found.words == "It wouldn't save enough: about 5%, under 10%."
    bigger = not_worth(1000, 1200, 0.10)
    assert bigger is not None
    assert bigger.words == "It wouldn't save anything: a copy would be no smaller."


def test_copies_that_came_out_wrong():
    assert no_smaller(-0.1, 0.1).words == "The copy came out no smaller, so the original stays."
    assert "saved only 4%, under 10%" in no_smaller(0.04, 0.1).words
    assert copy_differs("Track 2 is aac").why == "differs"


def test_retried_later_rather_than_final():
    for reason in (in_use(), offline(), no_room("D:\\", 3_000_000_000)):
        assert not reason.final
    assert "about 3.0 GB" in no_room("D:\\", 3_000_000_000).words


def test_subtitles_and_fonts_dont_stop_a_shrink():
    found = media("mkv", video(), audio(1), subtitle(2), subtitle(3, "ass"), attachment(4))

    assert left_alone(found, "hevc") is None
