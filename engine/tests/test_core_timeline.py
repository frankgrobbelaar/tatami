"""The bar by work, the time left, the finish straight through or by nights, give or take, and
the nights' blocks."""

from datetime import datetime, time, timedelta

import pytest

from tatami.core import timeline
from tatami.core.progress import Step
from tatami.core.timeline import FileWork, Hours, Pace, StepWork

ZONE = datetime(2026, 12, 21).astimezone().tzinfo
NIGHT = Hours(time(23, 0), time(7, 0))


def at(day: int, hour: int, minute: int = 0) -> datetime:
    return datetime(2026, 12, day, hour, minute, tzinfo=ZONE)  # 21 December 2026 is a Monday


def video(
    file_id: int,
    measuring: float,
    shrinking: float,
    checking: float,
    *,
    over: bool = False,
    step: Step | None = None,
    within: float = 0.0,
    took: tuple[float | None, float | None, float | None] = (None, None, None),
) -> FileWork:
    steps = (
        StepWork("measuring", measuring, took[0]),
        StepWork("shrinking", shrinking, took[1]),
        StepWork("checking", checking, took[2]),
        StepWork("swapping", 0.0),
    )
    return FileWork(file_id, steps, over, step, within)


def test_the_bar_counts_work_not_videos():
    small = video(1, 10, 80, 10, over=True)  # 100 s of work, done
    big = video(2, 100, 800, 100)  # 1000 s, not started

    assert timeline.progress([small, big]) == pytest.approx(100 / 1100)


def test_the_bar_moves_within_a_step():
    running = video(1, 100, 800, 100, took=(90.0, None, None), step="shrinking", within=0.5)

    assert timeline.progress([running]) == pytest.approx((100 + 400) / 1000)


def test_a_job_slower_than_estimated_moves_the_time_left_up():
    done = video(1, 600, 3000, 600, over=True, took=(900.0, 4500.0, 900.0))
    waiting = video(2, 600, 3000, 600)
    factor = timeline.correction([done, waiting])

    assert factor == pytest.approx((6300 + 300) / (4200 + 300))
    assert timeline.file_left(waiting, factor) == pytest.approx(4200 * factor)


def test_short_videos_trust_what_they_took_sooner():
    # The owner's 22-minute episodes were reckoned at 38 s each and took about 95 s: three done,
    # the time left should be most of the way there, not held back by 5 minutes of guesswork.
    done = [video(n, 10, 15, 13, over=True, took=(10.0, 50.0, 35.0)) for n in range(1, 4)]
    waiting = [video(n, 10, 15, 13) for n in range(4, 40)]

    factor = timeline.correction([*done, *waiting])

    assert factor == pytest.approx((3 * 95 + 38) / (3 * 38 + 38))
    assert factor > 2.0


def test_the_running_step_is_timed_by_its_pace_now():
    running = video(1, 100, 800, 100, took=(100.0, None, None), step="shrinking", within=0.25)

    left = timeline.file_left(running, 1.0, frames_left=3000, pace=100.0)

    assert left == pytest.approx(30 + 100)  # the shrink's frames at their pace, then the check


def test_the_pace_is_smoothed():
    pace = Pace()
    pace.feed(0.0, 0)
    pace.feed(1.0, 100)
    pace.feed(2.0, 300)

    assert pace.value is not None
    assert 100 < pace.value < 200  # moved toward 200 a second, not jumped there


def test_straight_through_finishes_after_the_work():
    assert timeline.lay(3600, at(21, 14), "now", NIGHT) == at(21, 15)


def test_nights_only_lays_the_work_over_the_nights():
    # 10 hours of work from Monday afternoon: Monday night's 8 hours, then 2 on Tuesday night.
    finish = timeline.lay(10 * 3600, at(21, 14), "tonight", NIGHT)

    assert finish == at(23, 1)  # Wednesday 01:00, which is Tuesday night


def test_nights_only_starting_in_the_night_uses_what_is_left_of_it():
    assert timeline.lay(3600, at(22, 2), "tonight", NIGHT) == at(22, 3)
    assert timeline.lay(6 * 3600, at(22, 2), "tonight", NIGHT) == at(22, 23, 0) + timedelta(hours=1)


def test_give_or_take_is_rounded():
    assert timeline.give_or_take(3600, guess=False) == 600  # 6 min, up to 10
    assert timeline.give_or_take(3600, guess=True) == 1200  # 15 min, up to 20
    assert timeline.give_or_take(18.6 * 3600, guess=False) == 3600 * 2  # 1 h 52, up to 2 h
    assert timeline.give_or_take(0, guess=True) is None


def test_the_nights_show_done_now_and_planned():
    runs = [
        timeline.Run(1, at(21, 23, 0), at(21, 23, 30)),
        timeline.Run(2, at(21, 23, 30), at(22, 1)),
    ]
    running = timeline.Running(3, at(22, 1), left=1800)
    planned = [(4, 6 * 3600.0), (5, 4 * 3600.0)]  # 10 h: the rest of tonight, then Tuesday
    finish = at(23, 3, 45)

    found = timeline.nights(
        runs=runs, running=running, planned=planned, ended=[at(21, 23, 30), at(22, 1)],
        moment=at(22, 1, 15), hours=NIGHT, finish=finish,
    )  # fmt: skip

    assert [night.label for night in found] == ["Mon night", "Tue night"]
    monday, tuesday = found
    assert monday.now
    assert monday.note == "01:15 · 2 done"
    assert [block.kind for block in monday.blocks] == ["done", "done", "now", "planned"]
    assert monday.blocks[0].start == 0
    assert monday.blocks[0].length == 1800
    now = monday.blocks[2]
    assert now.start == 2 * 3600
    assert now.length == 2700
    assert now.done == pytest.approx(900 / 2700)
    # Video 4 runs from 01:45 to 07:00 (5 h 15), then its last 45 min on Tuesday night.
    assert monday.blocks[3].length == 5.25 * 3600
    assert tuesday.blocks[0].start == 0
    assert tuesday.blocks[0].length == 0.75 * 3600
    assert [block.file_id for block in tuesday.blocks] == [4, 5]
    assert tuesday.blocks[1].start == 0.75 * 3600
    assert tuesday.blocks[1].length == 4 * 3600
    assert tuesday.note == "ends Wed 03:45"
