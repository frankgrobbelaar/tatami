"""This PC: its cards, the encoders that work on it, which each format uses, and its speeds."""

from fractions import Fraction

import pytest

from tatami.core.hardware import (
    GIB,
    Card,
    Checked,
    Tried,
    best_card,
    cards_from,
    chosen,
    driver_name,
    encoder_for,
    guesses,
    hour_of_1080p,
    keeps_hdr10,
    maker_of,
    processor_name,
    trying_order,
)
from tatami.core.speeds import (
    CHECK_WEIGHT,
    Speed,
    blend,
    height_class,
    kind_of,
    prior,
    seconds_for,
    speeds_from,
    speeds_to,
    work,
)
from tests.core.reports import media, video

NVIDIA = Card("NVIDIA GeForce GTX 1660 SUPER", "nvidia", 6 * GIB, False, "617.42")


def _checked(*working: str, hdr10: bool = True, fps: float | None = 300.0) -> Checked:
    names = trying_order(NVIDIA)
    return Checked(
        "2026-12-22T18:00:00+02:00",
        tuple(
            Tried(name, name in working, None if name in working else "No.", hdr10, fps)
            for name in names
        ),
        decode_fps=480.0,
        vmaf_fps=135.0,
    )


def test_cards_as_windows_lists_them():
    listed: list[dict[str, object]] = [
        {
            "Name": "NVIDIA GeForce GTX 1660 SUPER",
            "PNPDeviceID": "PCI\\VEN_10DE&DEV_21C4",
            "DriverVersion": "32.0.16.1742",
            "AdapterRAM": 0xFFF00000,
        },
        {"Name": "Microsoft Basic Display Adapter", "PNPDeviceID": "ROOT\\BASICDISPLAY"},
        {"Name": "Intel(R) UHD Graphics 630", "PNPDeviceID": "PCI\\VEN_8086&DEV_3E92"},
    ]

    cards = cards_from(listed, {"NVIDIA GeForce GTX 1660 SUPER": 6 * GIB})

    assert [card.name for card in cards] == [
        "NVIDIA GeForce GTX 1660 SUPER",
        "Intel(R) UHD Graphics 630",
    ]
    assert cards[0].driver == "617.42"
    assert cards[0].memory == 6 * GIB
    assert cards[1].integrated
    assert best_card(cards) == cards[0]


def test_makers_names_and_drivers():
    assert maker_of("Radeon RX 7800 XT") == "amd"
    assert maker_of("Something", "8086") == "intel"
    assert driver_name("31.0.101.5186", "intel") == "31.0.101.5186"
    assert processor_name("Intel(R) Core(TM) i5-9600K CPU @ 3.70GHz") == "Intel Core i5-9600K"


def test_the_cards_own_makers_encoders_are_tried_first_the_processor_last():
    order = trying_order(Card("Radeon RX 7800 XT", "amd", 16 * GIB, False, None))

    assert order[:2] == ["hevc_amf", "av1_amf"]
    assert order[-1] == "libsvtav1"


def test_each_format_uses_the_first_encoder_that_works():
    found = chosen(_checked("hevc_nvenc", "libsvtav1"), NVIDIA)

    assert found == {"hevc": "hevc_nvenc", "av1": "libsvtav1"}


def test_av1_on_the_cards_own_av1_encoder_where_it_has_one():
    working = _checked("hevc_nvenc", "av1_nvenc", "libsvtav1")

    assert chosen(working, NVIDIA) == {"hevc": "hevc_nvenc", "av1": "av1_nvenc"}


def test_with_the_processor_chosen_it_does_everything_in_av1():
    working = _checked("hevc_nvenc", "av1_nvenc", "libsvtav1")

    uses = chosen(working, NVIDIA, "processor")

    assert uses == {"hevc": None, "av1": "libsvtav1"}
    assert encoder_for(uses, "hevc", "processor") == "libsvtav1"  # whatever the format
    assert encoder_for(uses, "av1", "processor") == "libsvtav1"


def test_with_the_card_chosen_each_format_has_its_own_encoder():
    uses = chosen(_checked("hevc_nvenc", "libsvtav1"), NVIDIA, "card")

    assert encoder_for(uses, "hevc", "card") == "hevc_nvenc"
    assert encoder_for(uses, "av1", "card") == "libsvtav1"
    assert encoder_for({"hevc": None, "av1": "libsvtav1"}, "hevc", "card") is None


def test_no_hevc_without_a_card_encoder():
    found = chosen(_checked("libsvtav1"), None)

    assert found == {"hevc": None, "av1": "libsvtav1"}
    assert chosen(None, None) == {"hevc": None, "av1": None}


def test_hdr10_kept_only_where_it_was_seen_kept():
    assert keeps_hdr10(_checked("hevc_nvenc"), "hevc_nvenc")
    assert not keeps_hdr10(_checked("hevc_nvenc", hdr10=False), "hevc_nvenc")
    assert not keeps_hdr10(None, "hevc_nvenc")


def test_kinds_by_the_shorter_side_and_frame_rate():
    assert height_class(1920, 1080) == 1080
    assert height_class(1080, 1920) == 1080  # a phone's, upright
    assert height_class(3840, 1600) == 2160
    assert height_class(720, 480) == 576
    kind = kind_of("hevc_nvenc", "hevc", 1920, 1080, 59.94, False, "shrinking")
    assert kind.key == "hevc_nvenc/hevc/1080/60/sdr/shrinking"


def test_a_video_a_shade_over_30_a_second_is_timed_with_those_at_30():
    # Some of the owner's 30-a-second episodes average 30.02 frames a second: they were kept
    # apart as fast (50 or 60 a second), with a few videos of their own to learn from.
    kind = kind_of("hevc_nvenc", "hevc", 640, 480, 30.02, False, "shrinking")

    assert kind.key == "hevc_nvenc/hevc/576/30/sdr/shrinking"
    assert kind_of("hevc_nvenc", "hevc", 640, 480, 50.0, False, "shrinking").fast


def test_a_prior_scales_the_pc_checks_speed_by_pixels_a_second():
    assert prior(240.0, 1920, 1080, 24.0) == pytest.approx(10.0)
    assert prior(240.0, 3840, 2160, 24.0) == pytest.approx(2.5)
    assert prior(240.0, 1920, 1080, 48.0) == pytest.approx(5.0)


def test_a_smaller_picture_is_made_faster_by_the_square_root_of_its_pixels():
    # The owner's 480p episodes shrank 2.7 times as fast as the PC check's 1080p, not 6.75 times:
    # making and decoding a picture costs more than its pixels. VMAF's scoring does go by pixels.
    assert prior(240.0, 640, 480, 24.0, smaller=0.5) == pytest.approx(10.0 * 6.75**0.5)
    assert prior(240.0, 640, 480, 24.0) == pytest.approx(10.0 * 6.75)
    assert prior(240.0, 3840, 2160, 24.0, smaller=0.5) == pytest.approx(2.5)  # bigger: every pixel


def test_each_file_blends_its_speed_in():
    first = blend(None, 8.0)
    assert first == Speed(8.0, 1)
    assert blend(Speed(3.0, 0), 8.0) == Speed(8.0, 1)  # a guess gives way at once
    second = blend(first, 10.0)
    assert second.value == pytest.approx(1 / (0.7 / 8.0 + 0.3 / 10.0))
    assert second.measured == 2


def test_a_slow_video_counts_by_the_time_it_took():
    """What's averaged is the time a second of video takes, since times are what a job adds up:
    after nine videos at 10 times real time and one at a tenth of that, an hour of video is
    reckoned at the average of what theirs took, not at the average of their speeds."""
    kept = None
    for _ in range(9):
        kept = blend(kept, 10.0)
    assert kept is not None

    slow = blend(kept, 1.0)

    hour = 3600.0
    assert hour / slow.value == pytest.approx(0.7 * hour / 10.0 + 0.3 * hour / 1.0)
    assert hour / slow.value > hour / (0.7 * 10.0 + 0.3 * 1.0) * 2  # the speeds' average: half


def test_speeds_are_kept_and_read_back_skipping_nonsense():
    kept = speeds_to({"a": Speed(2.5, 3)})

    assert speeds_from(kept) == {"a": Speed(2.5, 3)}
    assert speeds_from({"b": {"value": -1, "measured": 1}, "c": "junk"}) == {}


def test_each_steps_work_and_time():
    episode = media("mkv", video(), duration="1440.0", size=1_000_000_000)

    measuring = work("measuring", episode, probes=3)
    assert measuring == pytest.approx(3 * 4 * 191 / float(Fraction(24000, 1001)))
    assert work("shrinking", episode) == 1440.0
    assert work("checking", episode) == pytest.approx(1440 + CHECK_WEIGHT * measuring / 3)
    assert work("swapping", episode) == 0.0
    assert work("swapping", episode, copied=True) == 1000.0
    assert seconds_for("shrinking", episode, 9.6) == pytest.approx(150.0)


def test_guesses_from_the_pc_check_before_a_kind_is_measured():
    episode = media("mkv", video(), duration="1440.0")

    found = guesses(_checked("hevc_nvenc", fps=330.0), "hevc_nvenc", episode)

    rate = float(Fraction(24000, 1001))
    assert found.shrinking == pytest.approx(330.0 / rate)
    assert found.measuring is not None
    assert found.measuring < 135.0 / rate  # encoding and scoring, one after the other
    assert found.checking is not None
    assert found.of("swapping") == 100.0
    assert guesses(None, "hevc_nvenc", episode).shrinking is None


def test_guesses_for_a_small_picture_go_by_the_square_root_of_its_pixels():
    episode = media("mkv", video(width=640, height=480), duration="1342.0")

    found = guesses(_checked("hevc_nvenc", fps=325.0), "hevc_nvenc", episode)

    rate = float(Fraction(24000, 1001))
    assert found.shrinking == pytest.approx(325.0 * 6.75**0.5 / rate)  # about 35 times real time
    assert found.of("shrinking") is not None


def _hour_by_hand(making: float, decoding: float, scoring: float) -> float:
    """An hour of 1080p24 shrunk at these frames a second: three probes of five 8-second
    windows, each encoded then scored; the copy made; the copy decoded whole, then five fresh
    windows scored."""
    windows = 5 * 8.0
    measuring = 3 * windows * 24 * (1 / making + 1 / scoring)
    shrinking = 3600 * 24 / making
    checking = 3600 * 24 / decoding + windows * 24 / scoring
    return measuring + shrinking + checking


def test_an_hour_of_1080p_from_the_pc_checks_timings_till_a_video_measures_it():
    checked = Checked(
        "2026-12-22T18:00:00+02:00",
        (Tried("hevc_nvenc", True, None, True, 333.0),),
        decode_fps=494.0,
        vmaf_fps=135.0,
    )

    hour = hour_of_1080p(checked, "hevc_nvenc", {})

    assert hour.seconds == pytest.approx(_hour_by_hand(333.0, 494.0, 135.0))
    assert hour.seconds == pytest.approx(471.4, abs=0.5)  # about 8 minutes
    assert hour.measured_on == 0


def test_an_hour_of_1080p_at_this_pcs_own_speeds_once_videos_measure_them():
    checked = _checked("hevc_nvenc")
    measured = {
        "hevc_nvenc/hevc/1080/30/sdr/measuring": Speed(4.0, 12),
        "hevc_nvenc/hevc/1080/30/sdr/shrinking": Speed(12.0, 12),
        "hevc_nvenc/hevc/1080/30/sdr/checking": Speed(20.0, 12),
        "hevc_nvenc/hevc/2160/30/sdr/shrinking": Speed(3.0, 40),  # 4K: another kind
    }

    hour = hour_of_1080p(checked, "hevc_nvenc", measured)

    assert hour.seconds == pytest.approx(3 * 40 / 4.0 + 3600 / 12.0 + (3600 + 3 * 40) / 20.0)
    assert hour.measured_on == 12


def test_no_hour_of_1080p_before_the_encoder_is_timed():
    assert hour_of_1080p(_checked("hevc_nvenc", fps=None), "hevc_nvenc", {}).seconds is None
    assert hour_of_1080p(None, "hevc_nvenc", {}).seconds is None
