"""The checks a copy passes before it takes its original's place."""

from typing import Any

from tatami.core.checks import decoded, differences, kept_look
from tatami.core.keeping import keeping
from tatami.core.media import Media
from tests.core.reports import (
    LIGHT,
    MASTERING_AV1,
    MASTERING_HEVC,
    attachment,
    audio,
    media,
    subtitle,
    video,
)
from tests.core.test_layers import HDR10_PLUS, dovi_record

NEW: dict[str, Any] = {"codec_name": "hevc", "pix_fmt": "yuv420p10le", "profile": "Main 10"}
TAG = {"TATAMI": "Tatami 1.0.0"}


def _original(**changes: Any) -> Media:
    return media(
        "mkv",
        video(),
        audio(1, tags={"language": "eng", "title": "Stereo"}),
        audio(2, "pcm_s24le", tags={"language": "jpn"}, disposition={}),
        subtitle(3, disposition={"forced": 1}),
        attachment(4),
        chapters=[{"start_time": "0.0", "end_time": "600.0", "tags": {"title": "One"}}],
        **changes,
    )


def _copy(*, picture: dict[str, Any] | None = None, **changes: Any) -> Media:
    streams: list[dict[str, Any]] = changes.pop(
        "streams",
        [
            video(**{**NEW, **(picture or {})}),
            audio(1, tags={"language": "eng", "title": "Stereo"}),
            audio(2, "flac", bits_per_raw_sample=24, tags={"language": "jpn"}, disposition={}),
            subtitle(3, disposition={"forced": 1}),
            attachment(4),
        ],
    )
    return media(
        "mkv",
        *streams,
        chapters=changes.pop(
            "chapters", [{"start_time": "0.0", "end_time": "600.0", "tags": {"title": "One"}}]
        ),
        tags=changes.pop("tags", TAG),
        **changes,
    )


def test_a_copy_that_keeps_everything_passes():
    assert differences(_original(), _copy(), "hevc") == []


def test_the_picture_must_be_new_and_ten_bit():
    problems = differences(_original(), _copy(picture={"codec_name": "h264"}), "hevc")
    assert problems == ["The copy's picture is h264, not hevc."]
    eight = differences(_original(), _copy(picture={"pix_fmt": "yuv420p"}), "hevc")
    assert eight == ["The copy's picture is 8-bit, not 10-bit."]


def test_the_size_colour_and_turn_must_be_kept():
    assert differences(_original(), _copy(picture={"width": 1280}), "hevc")
    assert differences(_original(), _copy(picture={"color_primaries": "bt2020"}), "hevc")
    matrix = {"side_data_type": "Display Matrix", "rotation": 90}
    assert differences(_original(), _copy(picture={"side_data_list": [matrix]}), "hevc") == [
        "The copy doesn't turn the picture as the original does."
    ]


def test_hdr10_details_compare_across_their_units():
    hdr: dict[str, Any] = {
        "pix_fmt": "yuv420p10le", "color_primaries": "bt2020", "color_transfer": "smpte2084"
    }  # fmt: skip
    original = media("mkv", video(**hdr, side_data_list=[MASTERING_AV1, LIGHT]), tags={})
    sides: dict[str, Any] = {"side_data_list": [MASTERING_HEVC, LIGHT]}
    kept = media("mkv", video(**{**NEW, **hdr, **sides}), tags=TAG)
    lost = media("mkv", video(**{**NEW, **hdr}), tags=TAG)

    assert differences(original, kept, "hevc") == []
    assert differences(original, lost, "hevc")


def test_a_layered_copy_keeps_its_dolby_vision_record_and_shows_hdr10_plus():
    hdr: dict[str, Any] = {"color_transfer": "smpte2084"}
    dolby: dict[str, Any] = {"side_data_list": [dovi_record()]}
    original = media("mkv", video(**{**NEW, **hdr, **dolby}), frames=HDR10_PLUS, tags={})
    kept = media("mkv", video(**{**NEW, **hdr, **dolby}), frames=HDR10_PLUS, tags=TAG)
    other: dict[str, Any] = {"side_data_list": [dovi_record(dv_level=9)]}
    moved = media("mkv", video(**{**NEW, **hdr, **other}), frames=HDR10_PLUS, tags=TAG)
    lost = media("mkv", video(**{**NEW, **hdr}), tags=TAG)

    assert differences(original, kept, "hevc") == []
    assert differences(original, moved, "hevc") == [
        "The copy doesn't hold the original's Dolby Vision record."
    ]
    assert differences(original, lost, "hevc") == [
        "The copy doesn't hold the original's Dolby Vision record.",
        "The copy doesn't show HDR10+ on its first frames.",
    ]


def test_a_profile_7_copy_holds_profile_8_1s_record():
    def picture(record: dict[str, Any]) -> dict[str, Any]:
        sides: dict[str, Any] = {"color_transfer": "smpte2084", "side_data_list": [record]}
        return video(**{**NEW, **sides})

    original = media("mkv", picture(dovi_record(7)), tags={})
    copy = media("mkv", picture(dovi_record(8, dv_bl_signal_compatibility_id=1)), tags=TAG)
    as_it_was = media("mkv", picture(dovi_record(7)), tags=TAG)

    assert differences(original, copy, "hevc") == []
    assert differences(original, as_it_was, "hevc")


def test_a_missing_or_moved_track_fails():
    streams = [video(**NEW), audio(1, tags={"language": "eng", "title": "Stereo"})]
    assert differences(_original(), _copy(streams=streams), "hevc") == [
        "The copy has 2 tracks, not 5."
    ]
    swapped = [
        video(**NEW),
        audio(1, "flac", bits_per_raw_sample=24, tags={"language": "jpn"}, disposition={}),
        audio(2, tags={"language": "eng", "title": "Stereo"}),
        subtitle(3, disposition={"forced": 1}),
        attachment(4),
    ]
    assert differences(_original(), _copy(streams=swapped), "hevc")


def test_pcm_must_become_flac_with_its_bit_depth_in_an_mkv():
    sixteen = [
        video(**NEW),
        audio(1, tags={"language": "eng", "title": "Stereo"}),
        audio(2, "flac", bits_per_raw_sample=16, tags={"language": "jpn"}, disposition={}),
        subtitle(3, disposition={"forced": 1}),
        attachment(4),
    ]
    assert differences(_original(), _copy(streams=sixteen), "hevc") == [
        "Track 3 is 16-bit in the copy, not 24-bit."
    ]


def test_pcm_stays_pcm_in_a_mov():
    original = media("mov", video(), audio(1, "pcm_s24le"), tags={})
    copy = media("mov", video(**NEW), audio(1, "pcm_s24le"), tags={"tatami": "Tatami 1.0.0"})
    flac = media("mov", video(**NEW), audio(1, "flac"), tags={"tatami": "Tatami 1.0.0"})

    assert differences(original, copy, "hevc") == []
    assert differences(original, flac, "hevc") == ["Track 2 is flac in the copy, not pcm_s24le."]


def test_labels_must_be_kept():
    retitled = [
        video(**NEW),
        audio(1, tags={"language": "eng", "title": "Stereo"}),
        audio(2, "flac", bits_per_raw_sample=24, tags={"language": "fre"}, disposition={}),
        subtitle(3, disposition={}),
        attachment(4, "Other.ttf"),
    ]
    problems = differences(_original(), _copy(streams=retitled), "hevc")

    assert "Track 3's language is fre in the copy, not jpn." in problems
    assert "Track 4's marks differ in the copy (lost: forced; added: none)." in problems
    assert "Track 5's file name is 'Other.ttf', not 'Made Up Sans.ttf'." in problems


def test_chapters_and_length_must_be_kept():
    assert differences(_original(), _copy(chapters=[]), "hevc") == [
        "The copy has 0 chapters, not 1."
    ]
    longer = differences(_original(), _copy(duration="1200.5"), "hevc")
    assert longer == ["The copy lasts 1200.500 s, not 1200.000 s."]
    assert differences(_original(), _copy(duration="1200.05"), "hevc") == []


def test_the_copy_carries_tatamis_tag_where_its_container_can():
    assert differences(_original(), _copy(tags={}), "hevc") == [
        "The copy doesn't carry Tatami's tag."
    ]
    ts = media("ts", video(), audio(1), format_name="mpegts")
    assert differences(ts, media("ts", video(**NEW), audio(1), format_name="mpegts"), "hevc") == []


def test_another_container_fails():
    assert differences(_original(), _copy(format_name="mov,mp4,m4a,3gp,3g2,mj2"), "hevc")


def test_the_full_decode():
    assert decoded(28800, 28800, "") is None
    assert decoded(28790, 28800, "") == "The copy plays 28790 frames, not the original's 28800."
    said = "[hevc @ 0x1] Error constructing the frame RPS.\n"
    assert decoded(28800, 28800, said) == (
        "The copy doesn't play cleanly: ffmpeg said “[hevc @ 0x1] Error constructing the frame "
        "RPS.”."
    )


def test_the_look_on_fresh_windows_may_fall_a_point():
    assert kept_look(92.0, 93.0)
    assert not kept_look(91.9, 93.0)


def _talking() -> Media:
    """A made-up original with English and Spanish sound (Spanish the default), a sound track
    that doesn't say its language, and English subtitles."""
    return media(
        "mkv",
        video(),
        audio(1, disposition={}, tags={"language": "eng"}),
        audio(2, disposition={"default": 1}, tags={"language": "spa"}),
        audio(3, disposition={}, tags={}),
        subtitle(4, tags={"language": "eng"}),
        tags=TAG,
    )


def test_a_copy_with_only_some_languages_holds_exactly_the_tracks_kept():
    kept = keeping(_talking(), ["eng", "jpn"], {3: "jpn"})
    copy = media(
        "mkv",
        video(**NEW),
        audio(1, disposition={"default": 1}, tags={"language": "eng"}),  # the default now
        audio(2, disposition={}, tags={"language": "jpn"}),  # Whisper's name for it
        subtitle(3, tags={"language": "eng"}),
        tags=TAG,
    )

    assert differences(_talking(), copy, "hevc", kept) == []
    assert differences(_talking(), copy, "hevc") == ["The copy has 4 tracks, not 5."]


def _running_on(*, copy_lasts: str, spanish: str | None = "1203.5") -> tuple[Media, Media]:
    """A made-up original whose Spanish sound runs on past its picture (so the file lasts as long
    as it does), and a copy that keeps only the English."""
    known = {"duration": spanish} if spanish is not None else {}
    original = media(
        "mkv",
        video(duration="1200.0"),
        audio(1, disposition={}, tags={"language": "eng"}, duration="1200.0"),
        audio(2, disposition={"default": 1}, tags={"language": "spa"}, **known),
        subtitle(3, tags={"language": "eng"}, duration="1190.0"),
        tags=TAG,
        duration="1203.5",
    )
    copy = media(
        "mkv",
        video(**NEW),
        audio(1, disposition={"default": 1}, tags={"language": "eng"}),
        subtitle(2, tags={"language": "eng"}),
        tags=TAG,
        duration=copy_lasts,
    )
    return original, copy


def test_a_copy_may_end_with_what_it_keeps_when_a_longer_track_was_left_out():
    original, copy = _running_on(copy_lasts="1200.0")
    kept = keeping(original, ["eng"], {})

    assert differences(original, copy, "hevc", kept) == []


def test_a_copy_must_still_last_as_long_as_what_it_keeps():
    original, short = _running_on(copy_lasts="1150.0")
    kept = keeping(original, ["eng"], {})
    assert differences(original, short, "hevc", kept) == [
        "The copy lasts 1150.000 s, not 1200.000 s."
    ]

    _, long = _running_on(copy_lasts="1210.0")  # nor longer than the original was
    assert differences(original, long, "hevc", kept) == [
        "The copy lasts 1210.000 s, not 1203.500 s."
    ]


def test_a_copys_length_is_the_originals_when_what_it_keeps_doesnt_say_its_own():
    # The picture and the English say how long they last, but it's only known what the copy
    # may drop when every track it keeps says so: here the Spanish does, and that's not enough
    # to know less; with a kept track silent on its length, the original's stands.
    original = media(
        "mkv",
        video(),
        audio(1, disposition={}, tags={"language": "eng"}),
        audio(2, disposition={"default": 1}, tags={"language": "spa"}, duration="1203.5"),
        tags=TAG,
        duration="1203.5",
    )
    copy = media(
        "mkv",
        video(**NEW),
        audio(1, disposition={"default": 1}, tags={"language": "eng"}),
        tags=TAG,
        duration="1200.0",
    )
    kept = keeping(original, ["eng"], {})

    assert differences(original, copy, "hevc", kept) == [
        "The copy lasts 1200.000 s, not 1203.500 s."
    ]


def test_a_copy_must_carry_the_default_moved_and_whispers_name():
    kept = keeping(_talking(), ["eng", "jpn"], {3: "jpn"})
    copy = media(
        "mkv",
        video(**NEW),
        audio(1, disposition={}, tags={"language": "eng"}),
        audio(2, disposition={}, tags={}),
        subtitle(3, tags={"language": "eng"}),
        tags=TAG,
    )

    problems = differences(_talking(), copy, "hevc", kept)

    assert "Track 2's marks differ in the copy (lost: default; added: none)." in problems
    assert "Track 3's language is None in the copy, not jpn." in problems
