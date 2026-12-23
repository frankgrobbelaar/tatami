"""The estimates against recorded runs (CLAUDE.md: "tests check the estimates against recorded
runs"): what Tatami reckons for a job it has run, set beside what the job's videos took. Each
recorded job is a JSON file in tests/recorded/: the PC check's timings on the PC it ran on, and
each video's picture, length and step times, in the order they ran, names left out.

- Before this PC has measured a video like them, a job's time is the PC check's guess: within a
  quarter of what the job took.
- Each step's guess against what the step took, video by video: the middle of them within half
  again either way.
- The time left as the job runs (the guesses, corrected by what its finished videos took) within
  a third of what was left, till its last fifth, when too few videos are left to even out.
"""

import json
from dataclasses import dataclass
from fractions import Fraction
from pathlib import Path
from statistics import median

import pytest

from tatami.core import timeline
from tatami.core.hardware import Checked, Tried, guesses_for
from tatami.core.progress import Step
from tatami.core.speeds import work_of
from tatami.core.timeline import FileWork, StepWork

RECORDED = sorted((Path(__file__).parent / "recorded").glob("*.json"))
STEPS: tuple[Step, ...] = ("measuring", "shrinking", "checking")


@dataclass(frozen=True)
class Video:
    guess: dict[Step, float]  # each step's seconds, as the PC check's timings reckon them
    took: dict[Step, float]


def _videos(path: Path) -> list[Video]:
    """A recorded job's videos that have their times, each with its guess beside them."""
    data = json.loads(path.read_text(encoding="utf-8"))
    pc = data["pc"]
    encoder = pc["encoder"]
    tried = Tried(encoder, works=True, problem=None, hdr10=True, fps=pc["fps"])
    checked = Checked("recorded", (tried,), pc["decode_fps"], pc["vmaf_fps"])
    found: list[Video] = []
    for each in data["videos"]:
        if each["took"] is None:
            continue
        rate, seconds = Fraction(each["rate"]), Fraction(str(each["seconds"]))
        guesses = guesses_for(checked, encoder, each["width"], each["height"], rate, seconds)
        guess: dict[Step, float] = {}
        for step in STEPS:
            speed = guesses.of(step)
            assert speed, f"the PC check has no speed for {step}"
            guess[step] = work_of(step, seconds, rate) / speed
        found.append(Video(guess, {step: float(each["took"][step]) for step in STEPS}))
    assert found, f"{path.name} has no video with its times"
    return found


def _ids(path: Path) -> str:
    return path.stem


@pytest.fixture(params=RECORDED, ids=_ids)
def videos(request: pytest.FixtureRequest) -> list[Video]:
    return _videos(request.param)


def test_a_jobs_guess_is_near_what_it_took(videos: list[Video]):
    guessed = sum(sum(video.guess.values()) for video in videos)
    took = sum(sum(video.took.values()) for video in videos)

    assert 0.75 <= guessed / took <= 1.25, f"guessed {guessed:.0f} s, took {took:.0f} s"


@pytest.mark.parametrize("step", STEPS)
def test_each_steps_guess_is_near_what_it_took(videos: list[Video], step: Step):
    ratio = median(video.took[step] / video.guess[step] for video in videos)

    assert 2 / 3 <= ratio <= 3 / 2, f"{step} took {ratio:.2f} times its guess"


def test_the_time_left_stays_near_what_was_left(videos: list[Video]):
    for done in range(round(len(videos) * 0.8)):
        files = [
            FileWork(
                number,
                tuple(
                    StepWork(step, video.guess[step], video.took[step] if number < done else None)
                    for step in STEPS
                ),
                over=number < done,
            )
            for number, video in enumerate(videos)
        ]
        factor = timeline.correction(files)
        reckoned = sum(timeline.file_left(file, factor) for file in files)
        left = sum(sum(video.took.values()) for video in videos[done:])

        assert 0.75 <= reckoned / left <= 4 / 3, (
            f"{done} videos done: reckoned {reckoned:.0f} s left, {left:.0f} s were"
        )
