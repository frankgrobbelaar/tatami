"""The quality search: its windows, its scores, and how it moves the setting."""

from fractions import Fraction
from pathlib import PurePath
from typing import Any

import pytest

from tatami.core.encode import ENCODERS
from tatami.core.media import media_from_ffprobe
from tatami.core.search import (
    MOST_PROBES,
    Probe,
    Window,
    encode_command,
    found,
    model_for,
    next_setting,
    probes_from_json,
    probes_to_json,
    score,
    scores_from,
    seconds_at,
    setting_again,
    subsample,
    vmaf_command,
    window_seconds,
    windows,
)
from tests.core.reports import report, video

NVENC = ENCODERS["hevc_nvenc"]
FILM = Fraction(24000, 1001)


def test_a_short_video_is_measured_whole():
    assert windows(Fraction(30), FILM) == (Window(Fraction(0), None),)
    assert window_seconds(windows(Fraction(30), FILM), Fraction(30), FILM) == 30


@pytest.mark.parametrize(
    ("minutes", "count"), [(2, 4), (24, 4), (48, 4), (60, 5), (120, 10), (240, 10)]
)
def test_four_to_ten_windows_of_eight_seconds_by_length(minutes: int, count: int):
    duration = Fraction(minutes * 60)

    chosen = windows(duration, FILM)

    assert len(chosen) == count
    assert all(each.frames == 191 for each in chosen)  # 8 s at 23.976
    assert chosen[0].start >= duration * Fraction(3, 100) - 4
    assert chosen[-1].start + 8 <= duration * Fraction(97, 100) + 4


def test_the_checks_windows_are_fresh():
    duration = Fraction(1440)
    searched = {each.start for each in windows(duration, FILM)}
    fresh = {each.start for each in windows(duration, FILM, shift=Fraction(1, 4))}

    assert not searched & fresh


def test_vmaf_scores_about_five_frames_a_second_on_an_odd_step():
    assert subsample(FILM) == 5
    assert subsample(Fraction(25)) == 5
    assert subsample(Fraction(30)) == 5
    assert subsample(Fraction(60)) == 11
    assert subsample(Fraction(10)) == 1


def test_the_4k_model_above_1080p():
    def model(width: int, height: int) -> str:
        found_media = media_from_ffprobe(report(video(width=width, height=height)), "mkv")
        assert found_media.video is not None
        return model_for(found_media.video)

    assert model(1920, 1080) == "vmaf_v0.6.1"
    assert model(1080, 1920) == "vmaf_v0.6.1"  # a phone's, upright
    assert model(3840, 2160) == "vmaf_4k_v0.6.1"


def test_libvmafs_log_becomes_frame_scores():
    log: dict[str, Any] = {
        "frames": [
            {"frameNum": 0, "metrics": {"vmaf": 95.5}},
            {"frameNum": 5, "metrics": {"vmaf": 90.25}},
            {"frameNum": 10, "metrics": {}},
        ]
    }

    assert scores_from(log) == [(0, 95.5), (5, 90.25)]


def test_the_worst_moment_is_the_lowest_one_second_mean_within_a_window():
    # two windows of 48 frames at 24 a second, scored every frame; a dip in the second
    scores = [(n, 96.0) for n in range(48)] + [
        (48 + n, 80.0 if n < 24 else 96.0) for n in range(48)
    ]

    found_score = score(scores, Fraction(24), [48, 48])

    assert found_score.worst == pytest.approx(80.0)
    assert found_score.mean == pytest.approx(92.0)
    assert found_score.scored == 96


def test_the_worst_moment_is_found_where_it_is():
    # the dip is the second window's first second: frames 48 to 71, its middle at frame 59.5
    scores = [(n, 96.0) for n in range(48)] + [
        (48 + n, 80.0 if n < 24 else 96.0) for n in range(48)
    ]

    found_score = score(scores, Fraction(24), [48, 48])

    assert found_score.worst_frame == pytest.approx(59.5)


def test_where_a_scored_frame_is_in_the_video():
    chosen = (Window(Fraction(100), 48), Window(Fraction(700), 48))
    rate = Fraction(24)

    assert seconds_at(12, chosen, rate) == pytest.approx(100.5)  # in the first window
    assert seconds_at(59.5, chosen, rate) == pytest.approx(700 + 11.5 / 24)  # in the second
    assert seconds_at(200, chosen, rate) == pytest.approx(702.0)  # past the last: its end
    assert seconds_at(30, (Window(Fraction(0), None),), rate) == pytest.approx(1.25)  # whole


def test_a_second_never_spans_two_windows():
    # the first window ends low and the second starts low: across the join they'd read as one
    first = [(n, 96.0 if n < 36 else 88.0) for n in range(48)]
    second = [(48 + n, 88.0 if n < 12 else 96.0) for n in range(48)]

    joined = score(first + second, Fraction(24))
    apart = score(first + second, Fraction(24), [48, 48])

    assert joined.worst == pytest.approx(88.0)
    assert apart.worst == pytest.approx(92.0)


def _probe(setting: float, worst: float, size: int = 10_000_000) -> Probe:
    return Probe(setting, worst + 1, worst, size, 32.0)


def test_the_answer_is_the_most_compressed_pass_below_every_failure():
    probes = [_probe(26, 94.0), _probe(30, 92.0), _probe(32, 93.5)]  # 32 passed by luck

    answer = found(probes, 93.0)

    assert answer is not None
    assert answer.setting == 26


def test_the_first_try_is_the_guess_or_the_encoders_start():
    assert next_setting(NVENC, 93.0, []) == NVENC.starts["same"]
    assert next_setting(NVENC, 93.0, [], start=24.4) == 24


def test_a_pass_with_room_steps_up_a_failure_steps_down():
    up = next_setting(NVENC, 93.0, [_probe(26, 97.0)])
    down = next_setting(NVENC, 93.0, [_probe(26, 85.0)])

    assert up is not None
    assert up > 26
    assert down is not None
    assert down < 26


def test_the_line_through_a_pass_and_a_failure_finds_the_setting_between():
    probes = [_probe(24, 96.0), _probe(32, 88.0)]

    pick = next_setting(NVENC, 93.0, probes)

    assert pick is not None
    assert 24 < pick < 32


def test_it_ends_with_a_pass_next_to_a_failure():
    assert next_setting(NVENC, 93.0, [_probe(26, 93.4), _probe(27, 92.8)]) is None


def test_it_ends_when_the_next_notch_would_clearly_miss():
    # the line through these says 31 would score about 91.5, well under 93
    assert next_setting(NVENC, 93.0, [_probe(26, 96.0), _probe(30, 93.2)]) is None


def test_it_ends_when_even_the_best_setting_fails_or_the_smallest_passes():
    assert next_setting(NVENC, 93.0, [_probe(26, 80.0), _probe(12, 85.0)]) is None
    assert next_setting(NVENC, 93.0, [_probe(26, 99.0), _probe(40, 97.0)]) is None


def test_it_tries_no_more_than_six_settings():
    probes = [_probe(20 + n, 99.0 - n * 0.1) for n in range(MOST_PROBES)]

    assert next_setting(NVENC, 93.0, probes) is None


@pytest.mark.parametrize(
    ("worst", "setting"),
    [
        (91.96, 24),  # just short: one notch, as before
        (90.86, 23),  # the owner's episodes made again one notch better, then short again:
        (89.7, 22),  # these came 1 to 1.7 points nearer a notch, as the line says
        (87.2, 20),
        (85.86, 19),
        (60.0, 17),  # never more than the search's widest jump at once
    ],
)
def test_a_copy_short_on_the_checks_windows_is_made_again_as_much_better_as_they_need(
    worst: float, setting: float
):
    # its fresh windows scored `worst` at 25; made again, they should come within half a point
    # of 93, not just a notch nearer
    assert setting_again(NVENC, 25, worst, 93.0) == setting


def test_made_again_never_past_the_best_setting():
    assert setting_again(NVENC, NVENC.lowest + 1, 80.0, 93.0) == NVENC.lowest


def test_a_probe_reads_each_window_from_the_keyframe_before_it():
    chosen = windows(Fraction(1440), FILM)

    command = encode_command(
        ("ffmpeg",), PurePath("Concert 2018.mkv"), 0, chosen, ["-c:v", "hevc_nvenc"], PurePath("p")
    )

    assert command.count("-noaccurate_seek") == len(chosen)
    assert command.count("-noautorotate") == len(chosen)
    graph = command[command.index("-filter_complex") + 1]
    assert "trim=end_frame=191" in graph
    assert f"concat=n={len(chosen)}" in graph


def test_the_check_reads_its_windows_exactly_and_lines_frames_up_by_number():
    chosen = windows(Fraction(1440), FILM, shift=Fraction(1, 4))

    command = vmaf_command(
        ("ffmpeg",), PurePath("copy.mkv"), 0, PurePath("Concert 2018.mkv"), 0, chosen,
        model="vmaf_v0.6.1", step=5, threads=6, windowed=True,
    )  # fmt: skip

    assert "-noaccurate_seek" not in command
    assert command.count("-i") == 2 * len(chosen)
    graph = command[command.index("-filter_complex") + 1]
    assert "setpts=N/TB" in graph
    assert "n_subsample=5" in graph
    assert "log_path=vmaf.json" in graph


def test_the_check_reads_the_original_on_the_processor_whatever_reads_the_copy():
    """The check is what stands between a wrong copy and an original: what it compares the copy
    with is the original as the processor reads it, never as a card's decoder might misread it."""
    chosen = windows(Fraction(1440), FILM, shift=Fraction(1, 4))

    command = vmaf_command(
        ("ffmpeg",), PurePath("copy.mkv"), 0, PurePath("Concert 2018.mkv"), 0, chosen,
        model="vmaf_v0.6.1", step=5, threads=6, windowed=True, decode=("-hwaccel", "auto"),
    )  # fmt: skip

    inputs = [place for place, word in enumerate(command) if word == "-i"]
    read_by_card = [
        command[place + 1]
        for before, place in zip([0, *inputs], inputs, strict=False)
        if "-hwaccel" in command[before:place]
    ]
    assert read_by_card == ["copy.mkv"] * len(chosen)


def test_a_probe_is_scored_unturned_against_unturned_windows_and_nothing_else_is_read():
    chosen = windows(Fraction(1440), FILM)

    command = vmaf_command(
        ("ffmpeg",), PurePath("probe.mkv"), 0, PurePath("Upright 2022.mp4"), 0, chosen,
        model="vmaf_v0.6.1", step=5, threads=6, windowed=False,
    )  # fmt: skip

    assert command.count("-i") == len(chosen) + 1
    assert command.count("-noautorotate") == len(chosen) + 1  # a turned video's probe is too
    assert command[command.index("-map") + 1] == "[scored]"  # not its sound as well


def test_probes_are_kept_and_read_back():
    probes = [_probe(26, 94.0), _probe(28, 92.5)]

    assert probes_from_json(probes_to_json(probes)) == probes
    assert probes_from_json([{"setting": 26}, "junk"]) == []
