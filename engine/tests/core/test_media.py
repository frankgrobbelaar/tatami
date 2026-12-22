"""Reading what a video holds from ffprobe's report."""

from fractions import Fraction
from pathlib import PurePath

from tatami.core.media import container_of
from tests.core.reports import LIGHT, MASTERING_AV1, attachment, audio, media, subtitle, video


def test_the_container_is_the_extension():
    assert container_of(PurePath("D:/Videos/Holidays/Concert 2018.MKV")) == "mkv"
    assert container_of(PurePath("D:/Videos/no extension")) == ""


def test_the_picture_and_its_rates():
    found = media("mkv", video(r_frame_rate="30000/1001", avg_frame_rate="30000/1001"), audio(1))

    assert found.video is not None
    assert found.video.rate == Fraction(30000, 1001)
    assert found.video.bit_depth == 8
    assert found.video.chroma == "4:2:0"
    assert found.video.interlaced is False
    assert found.pictures == 1


def test_ten_bit_hdr10_with_its_details_from_the_first_frames():
    hdr = video(
        codec_name="av1", pix_fmt="yuv420p10le", color_primaries="bt2020",
        color_transfer="smpte2084", color_space="bt2020nc",
    )  # fmt: skip
    first = [{"side_data_list": [MASTERING_AV1, LIGHT]}]

    found = media("mkv", hdr, audio(1), frames=first)

    assert found.video is not None
    assert found.video.bit_depth == 10
    assert found.video.hdr == "hdr10"
    assert found.video.light == (1000, 400)
    assert found.video.mastering is not None
    assert dict(found.video.mastering)["max_luminance"] == 1000.0


def test_rotation_and_a_mirror_from_the_display_matrix():
    matrix = {
        "side_data_type": "Display Matrix",
        "displaymatrix": "\n00000000:            0       65536           0\n"
        "00000001:        65536           0           0\n"
        "00000002:            0           0  1073741824\n",
        "rotation": -90,
    }

    found = media("mp4", video(side_data_list=[matrix]), audio(1))

    assert found.video is not None
    assert found.video.rotation == -90
    assert found.video.flipped is True


def test_tracks_with_their_labels():
    found = media(
        "mkv",
        video(),
        audio(1, "pcm_s24le", tags={"language": "jpn", "title": "Commentary"}, disposition={}),
        subtitle(2, tags={"language": "eng"}, disposition={"forced": 1}),
        attachment(3),
    )

    commentary = found.audio[0]
    assert commentary.language == "jpn"
    assert commentary.title == "Commentary"
    assert commentary.bits == 24
    assert commentary.integer_pcm
    assert found.subtitles[0].dispositions == frozenset({"forced"})
    assert found.attachments[0].filename == "Made Up Sans.ttf"


def test_float_pcm_isnt_made_flac():
    found = media("mkv", video(), audio(1, "pcm_f32le"))

    assert found.audio[0].float_pcm
    assert not found.audio[0].integer_pcm


def test_the_tatami_tag_in_each_container():
    assert media("mkv", video(), tags={"TATAMI": "Tatami 1.0.0"}).tatami == "Tatami 1.0.0"
    assert media("mov", video(), tags={"tatami": "Tatami 1.0.0"}).tatami == "Tatami 1.0.0"
    assert media("mp4", video(), tags={"encoder": "Tatami 1.0.0; x"}).tatami == "Tatami 1.0.0; x"
    assert media("mp4", video(), tags={"encoder": "Lavf62.3.100"}).tatami is None


def test_mkvs_statistics_tags_give_sizes_and_rates():
    tagged = video(tags={"BPS": "8000000", "NUMBER_OF_FRAMES": "28800", "DURATION": "00:20:00.0"})

    found = media("mkv", tagged)

    assert found.video is not None
    assert found.video.bit_rate == 8_000_000
    assert found.video.frames == 28800
