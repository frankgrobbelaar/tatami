"""Whether a video is worth shrinking, and why not, from what it holds."""

from typing import Any

import pytest

from tatami.core.choices import Format
from tatami.core.decide import (
    Tried,
    changed,
    copy_differs,
    gone,
    in_use,
    left_alone,
    look_lost,
    no_room,
    no_smaller,
    not_worth,
    offline,
    stands,
)
from tests.core.reports import LIGHT, MASTERING_HEVC, attachment, audio, media, subtitle, video
from tests.core.test_layers import HDR10_PLUS, dovi_record

PQ_HEVC: dict[str, Any] = {
    "codec_name": "hevc",
    "pix_fmt": "yuv420p10le",
    "color_transfer": "smpte2084",
}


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
        ("mov", "av1", "A .mov holds HEVC only"),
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


COVER = video(2, codec_name="mjpeg", disposition={"attached_pic": 1})


def test_a_cover_isnt_a_second_picture():
    assert left_alone(media("mp4", video(), audio(1), COVER), "hevc") is None


@pytest.mark.parametrize(("container", "format_"), [("mkv", "hevc"), ("webm", "av1")])
def test_a_cover_ffmpeg_wouldnt_write_back_as_one_is_known_up_front(
    container: str, format_: Format
):
    """ffmpeg reads a Matroska file's cover as a picture, and writes it back as another video
    track: the check would refuse the copy, after the whole shrink."""
    found = left_alone(media(container, video(), audio(1), COVER), format_)

    assert found is not None
    assert found.why == "cover"
    assert found.words == (
        f"It has a cover picture inside, which a .{container} copy couldn't keep as a cover."
    )


@pytest.mark.parametrize(
    ("container", "format_name", "words"),
    [
        (
            "mkv",
            "mov,mp4,m4a,3gp,3g2,mj2",
            "It's an MP4 inside, though it's named .mkv: rename it to .mp4 for Tatami to shrink "
            "it.",
        ),
        (
            "mp4",
            "matroska,webm",
            "It's an MKV inside, though it's named .mp4: rename it to .mkv for Tatami to shrink "
            "it.",
        ),
        (
            "m4v",
            "mpegts",
            "It's a transport stream inside, though it's named .m4v: rename it to .ts for Tatami "
            "to shrink it.",
        ),
        (
            "mkv",
            "avi",
            "It isn't the .mkv its name says (inside it's avi), so its copy would be another kind "
            "of file.",
        ),
    ],
)
def test_a_file_that_isnt_the_kind_its_name_says(container: str, format_name: str, words: str):
    """Its copy is written as the kind the name says, so the check would refuse it."""
    found = left_alone(media(container, video(), audio(1), format_name=format_name), "hevc")

    assert found is not None
    assert found.why == "kind"
    assert found.words == words


def test_dolby_vision_and_hdr10_plus_are_shrunk_their_layer_carried_over():
    dolby = video(**PQ_HEVC, side_data_list=[dovi_record()])
    plus = video(**PQ_HEVC)

    assert left_alone(media("mkv", dolby, audio(1)), "hevc") is None
    assert left_alone(media("mp4", dolby, audio(1)), "hevc") is None
    assert left_alone(media("mkv", plus, audio(1), frames=HDR10_PLUS), "hevc") is None
    assert left_alone(media("ts", plus, audio(1), frames=HDR10_PLUS), "hevc") is None
    assert (
        left_alone(
            media("mkv", video(**PQ_HEVC, side_data_list=[dovi_record(5)]), audio(1)), "hevc"
        )
        is None
    )
    # profile 7's kind (a full enhancement layer stays) is dovi_tool's to tell, as it's shrunk
    assert (
        left_alone(
            media("mkv", video(**PQ_HEVC, side_data_list=[dovi_record(7)]), audio(1)), "hevc"
        )
        is None
    )


@pytest.mark.parametrize(
    ("dolby", "words"),
    [
        (True, "It's Dolby Vision, which Tatami keeps in HEVC copies: choose HEVC for it."),
        (False, "It's HDR10+, which Tatami keeps in HEVC copies: choose HEVC for it."),
    ],
)
def test_a_layer_goes_into_hevc_copies_only(dolby: bool, words: str):
    side = [dovi_record()] if dolby else []
    found = left_alone(
        media("mkv", video(**PQ_HEVC, side_data_list=side), audio(1), frames=HDR10_PLUS), "av1"
    )

    assert found is not None
    assert found.why == ("dolby_vision" if dolby else "hdr10plus")
    assert found.words == words


def test_a_layer_on_another_codec_stays():
    avc: dict[str, Any] = {**PQ_HEVC, "codec_name": "h264"}
    vp9: dict[str, Any] = {**PQ_HEVC, "codec_name": "vp9"}
    dolby = video(**avc, side_data_list=[dovi_record()])
    plus = video(**vp9)

    found = left_alone(media("mkv", dolby, audio(1)), "hevc")
    other = left_alone(media("mkv", plus, audio(1), frames=HDR10_PLUS), "hevc")

    assert found is not None
    assert found.words == "Its Dolby Vision is on H.264 video, which Tatami can't carry over."
    assert other is not None
    assert other.why == "hdr10plus"


@pytest.mark.parametrize("container", ["m2ts", "ts", "mov"])
def test_dolby_vision_needs_a_container_that_holds_its_record(container: str):
    dolby = video(**PQ_HEVC, side_data_list=[dovi_record()])

    found = left_alone(media(container, dolby, audio(1)), "hevc")

    assert found is not None
    assert found.why == "dolby_vision"
    assert found.words == (
        f"A .{container} copy can't hold Dolby Vision's record, so it stays as it is."
    )
    plus = media(container, video(**PQ_HEVC), audio(1), frames=HDR10_PLUS)
    assert left_alone(plus, "hevc") is None  # HDR10+ is in the picture itself


@pytest.mark.parametrize(
    "record",
    [
        {"side_data_type": "DOVI configuration record"},  # nothing in it
        dovi_record(4),  # an old two-layer profile
        dovi_record(8, el_present_flag=1),  # an enhancement layer where none belongs
        dovi_record(8, rpu_present_flag=0),
    ],
)
def test_dolby_vision_of_a_kind_tatami_cant_carry_stays(record: dict[str, Any]):
    found = left_alone(media("mkv", video(**PQ_HEVC, side_data_list=[record]), audio(1)), "hevc")

    assert found is not None
    assert found.why == "dolby_vision"
    assert found.words.endswith("isn't a kind Tatami can carry over.")


def test_hdr10_under_a_layer_needs_an_encoder_that_keeps_hdr10():
    dolby = media("mkv", video(**PQ_HEVC, side_data_list=[dovi_record()]), audio(1))
    plus = media("mkv", video(**PQ_HEVC), audio(1), frames=HDR10_PLUS)
    unknown: dict[str, Any] = {**PQ_HEVC, "color_transfer": "unknown"}
    five = video(**unknown, side_data_list=[dovi_record(5)])

    for found in (dolby, plus):
        lost = left_alone(found, "hevc", keeps_hdr10=False)
        assert lost is not None
        assert lost.why == "hdr10"
    assert left_alone(media("mkv", five, audio(1)), "hevc", keeps_hdr10=False) is None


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


def test_a_video_that_is_gone_is_left_alone_for_good():
    assert gone().final
    assert gone().words == "It isn't there any more: it was moved, renamed or deleted."


def chapter(start: float, end: float, title: str) -> dict[str, Any]:
    return {"start_time": f"{start:.6f}", "end_time": f"{end:.6f}", "tags": {"title": title}}


def test_chapters_out_of_the_order_they_play_are_left_alone():
    """ffmpeg lists a Matroska file's chapters out of order when two of them share an ID in the
    file: it writes the later one over the earlier. A copy made from that list reads back a
    chapter short, so the video is left as it is before any of the work."""
    listed = [chapter(266, 1536, "Two"), chapter(228.5, 266, "One"), chapter(1536, 2400, "Three")]

    found = left_alone(media("mkv", video(), audio(1), chapters=listed), "hevc")

    assert found is not None
    assert found.why == "chapters"
    assert found.words == (
        "Its chapters aren't in the order they play, and a copy wouldn't keep them all."
    )


def test_chapters_in_order_are_carried_over_even_two_that_start_together():
    listed = [chapter(0, 0, "Start"), chapter(0, 266, "One"), chapter(266, 1536, "Two")]

    assert left_alone(media("mkv", video(), audio(1), chapters=listed), "hevc") is None


def test_a_copy_that_lost_the_look_stays_left_alone():
    tried = Tried("look", look_lost().words)

    still = stands(tried, size=1000, least=0.10)

    assert still is not None
    assert (still.why, still.words, still.final) == ("look", look_lost().words, True)


def test_a_copy_that_came_out_no_smaller_is_decided_again_from_its_size():
    tried = Tried("bigger", no_smaller(0.04, 0.10).words, size=960)

    still = stands(tried, size=1000, least=0.10)
    assert still is not None
    assert still.words == "The copy saved only 4%, under 10%, so the original stays."
    assert stands(tried, size=1000, least=0.03) is None  # the least saving came down: enough now
    assert stands(tried, size=1000, left_out=100, least=0.10) is None  # with tracks left out
    bigger = stands(Tried("bigger", no_smaller(-0.1, 0.10).words, size=1100), size=1000)
    assert bigger is not None
    assert bigger.words == "The copy came out no smaller, so the original stays."


def test_subtitles_and_fonts_dont_stop_a_shrink():
    found = media("mkv", video(), audio(1), subtitle(2), subtitle(3, "ass"), attachment(4))

    assert left_alone(found, "hevc") is None


def test_an_original_changed_while_its_copy_was_made_says_so():
    reason = changed()

    assert reason.why == "changed"
    assert reason.final  # this job is done with it: the next reads it as it is now
    assert "changed while" in reason.words
