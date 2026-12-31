"""Why a job's finish moved (paused, stopped, slower or faster than measured, videos left alone),
the seconds a job may work in, and how last night's estimate went."""

from datetime import datetime, time

import pytest

from tatami.core import moved, timeline
from tatami.core.moved import Moved
from tatami.core.timeline import FileWork, Hours, StepWork

ZONE = datetime(2026, 12, 21).astimezone().tzinfo
NIGHT = Hours(time(23, 0), time(7, 0))
MINUTE = 60.0


def at(day: int, hour: int, minute: int = 0) -> datetime:
    return datetime(2026, 12, day, hour, minute, tzinfo=ZONE)  # 21 December 2026 is a Monday


def video(
    file_id: int,
    estimates: tuple[float, float, float],
    took: tuple[float | None, float | None, float | None] = (None, None, None),
    *,
    over: bool = False,
) -> FileWork:
    steps = (
        StepWork("measuring", estimates[0], took[0]),
        StepWork("shrinking", estimates[1], took[1]),
        StepWork("checking", estimates[2], took[2]),
        StepWork("swapping", 0.0, 0.0 if took[2] is not None else None),
    )
    return FileWork(file_id, steps, over)


def test_night_seconds_are_the_part_inside_the_nights_hours():
    assert moved.night_seconds(at(22, 10), at(22, 15), NIGHT) == 0.0  # all by day
    assert moved.night_seconds(at(22, 22, 30), at(22, 23, 30), NIGHT) == 30 * MINUTE
    assert moved.night_seconds(at(22, 23, 10), at(23, 1, 10), NIGHT) == 120 * MINUTE
    assert moved.night_seconds(at(22, 22), at(23, 22), NIGHT) == 8 * 60 * MINUTE  # a whole night
    assert moved.night_seconds(at(23, 1), at(22, 1), NIGHT) == 0.0  # the wrong way round


def test_a_job_for_now_may_work_every_second_and_one_for_tonight_only_at_night():
    assert moved.job_seconds(at(22, 10), at(22, 15), "now", NIGHT) == 5 * 60 * MINUTE
    assert moved.job_seconds(at(22, 10), at(22, 15), "tonight", NIGHT) == 0.0


def test_a_job_for_tonight_told_to_run_now_could_work_only_at_night_till_then():
    began, told = at(21, 23), at(23, 14)  # Monday 23:00; told to run now on Wednesday at 14:00
    two_nights = 16 * 60 * MINUTE

    assert moved.job_seconds(began, at(23, 15), "now", NIGHT, told) == two_nights + 60 * MINUTE
    assert moved.job_seconds(began, at(22, 3), "now", NIGHT, told) == 4 * 60 * MINUTE  # before
    assert moved.job_seconds(at(23, 14, 30), at(23, 15), "now", NIGHT, told) == 30 * MINUTE
    assert moved.job_seconds(began, at(23, 15), "tonight", NIGHT, told) == two_nights  # put back


def test_nothing_much_moved_says_nothing():
    assert moved.why(Moved(paused=9 * MINUTE, slower=-5 * MINUTE, work=60 * MINUTE)) is None


@pytest.mark.parametrize(
    ("what", "said"),
    [
        (Moved(paused=20 * MINUTE), "Paused for 20 min"),
        (Moved(paused=65 * MINUTE), "Paused for 1 h 5 min"),
        (Moved(paused=120 * MINUTE), "Paused for 2 h"),
        (Moved(stopped=35 * MINUTE, waited_on="room on D:"), "Waited 35 min for room on D:"),
        (Moved(stopped=35 * MINUTE), "Stopped for 35 min"),
        (Moved(slower=15 * MINUTE), "Videos are taking longer than measured"),
        (Moved(slower=-15 * MINUTE), "Videos are going faster than measured"),
        (
            Moved(skipped=20 * MINUTE, left_alone=3),
            "3 videos were left alone, so there's less to do",
        ),
        (Moved(skipped=20 * MINUTE, left_alone=1), "1 video was left alone, so there's less to do"),
        (Moved(added=45 * MINUTE, joined=3), "3 videos were added, so there's more to do"),
        (Moved(added=45 * MINUTE, joined=1), "1 video was added, so there's more to do"),
    ],
)
def test_the_finish_moved_says_why(what: Moved, said: str):
    assert moved.why(what) == said


def test_the_biggest_reason_is_the_one_said():
    assert (
        moved.why(Moved(paused=12 * MINUTE, slower=30 * MINUTE))
        == "Videos are taking longer than measured"
    )


def test_a_long_job_needs_a_bigger_move_to_say_so():
    # 5% of 10 hours is 30 minutes: a 20-minute pause doesn't move its finish by much.
    assert moved.why(Moved(paused=20 * MINUTE, work=600 * MINUTE)) is None
    assert moved.why(Moved(paused=40 * MINUTE, work=600 * MINUTE)) == "Paused for 40 min"


def test_slower_counts_finished_steps_over_their_estimates_and_the_rest_corrected():
    done = video(1, (10, 100, 20), (12, 160, 30))  # took 72 s longer
    running = video(2, (10, 100, 20), (11, None, None))  # 1 s longer, and 120 s to do
    waiting = video(3, (10, 100, 20))  # 130 s to do
    factor = 1.5
    expected = 72 + 1 + (120 + 130) * (factor - 1)
    assert moved.slower([done, running, waiting], factor) == pytest.approx(expected)


def test_slower_leaves_out_the_work_of_videos_left_alone():
    left = video(1, (10, 100, 20), (9, None, None), over=True)
    assert moved.slower([left], 2.0) == pytest.approx(-1.0)
    assert moved.skipped([left]) == pytest.approx(120.0)


def test_last_night_says_what_its_videos_were_estimated_at_and_what_they_took():
    before = video(1, (10, 100, 20), (10, 200, 30))  # Sunday night: it took 110 s more
    finished = [
        (before, at(21, 2)),
        (video(2, (10, 100, 20), (12, 180, 28)), at(22, 1)),  # in Monday night
        (video(3, (10, 100, 20), (9, 150, 25)), at(22, 6)),
        (video(4, (10, 100, 20), (10, 170, 22)), at(22, 7, 5)),  # its last piece ran past 07:00
        (video(5, (10, 100, 20)), None),  # still to do
    ]
    factor = timeline.correction([before])
    said, took = moved.last_night(finished, at(22, 14), NIGHT) or (0.0, 0.0)
    assert said == pytest.approx(3 * 130 * factor)
    assert took == pytest.approx(220 + 184 + 202)


def test_last_night_inside_tonight_is_the_night_before():
    finished = [(video(2, (10, 100, 20), (12, 180, 28)), at(22, 1))]
    assert moved.last_night(finished, at(22, 23, 30), NIGHT) is not None
    assert moved.last_night(finished, at(23, 14), NIGHT) is None  # two nights ago


def test_last_night_with_nothing_finished_in_it_says_nothing():
    assert moved.last_night([(video(1, (10, 100, 20)), None)], at(22, 14), NIGHT) is None
