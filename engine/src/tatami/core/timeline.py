"""The bar, the time left, the finish and the nights' timeline (docs/stack/jobs.md). The owner:
"Accurate progression, ETA, timeline etc is really important". Pure.

- **The bar** counts work, never videos: each video's steps weigh their estimated seconds, as
  reckoned when its job was made, so the bar never moves back when the estimates are corrected.
- **The time left**: the video running, its frames left at its pace now (smoothed over about ten
  seconds, `Pace`), then its later steps; the videos not started, their estimates. Each estimate
  is moved by how this job's finished steps went against theirs (`correction`, damped while
  there's little to go on: the estimates weigh as one video of the job's).
- **The finish** lays the seconds left over the hours the job may run: straight through, or the
  night's hours only (`lay`), with give or take from the spread, rounded (`give_or_take`).
- **The nights**: a row a night for a job for tonight, each video a block along the night's hours:
  done ones at their real times, the one now, and the rest planned by their estimates (`nights`).
"""

import math
from collections.abc import Iterable, Iterator, Sequence
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from typing import Literal

from tatami.core.progress import Step

type Starts = Literal["now", "tonight"]
type BlockKind = Literal["done", "now", "planned"]

DAMPING = 300.0  # at most, the seconds of estimated work the correction weighs as if as estimated
PACE_SECONDS = 10.0  # how long the pace now is smoothed over, about
SPREAD_GUESS = 0.25  # give or take, as a share of the time left, while it's a guess
SPREAD_MEASURED = 0.1  # and once this PC's speeds are its own
_ROUNDINGS = (300.0, 600.0, 1200.0, 1800.0)  # give or take is rounded up to these, then half hours
_DAY = timedelta(days=1)


@dataclass(frozen=True)
class Hours:
    """The night's hours (Settings > Shrinking): 23:00 till 07:00 unless chosen."""

    start: time
    end: time

    @property
    def length(self) -> timedelta:
        begin = timedelta(hours=self.start.hour, minutes=self.start.minute)
        end = timedelta(hours=self.end.hour, minutes=self.end.minute)
        return (end - begin) % _DAY or _DAY


def clock(text: str, default: time) -> time:
    """A time of day as Settings keeps it ("23:00")."""
    try:
        hour, minute = (int(part) for part in text.split(":"))
        return time(hour, minute)
    except ValueError:
        return default


def night_begin(moment: datetime, hours: Hours) -> datetime:
    """When the night `moment` is in began, or by day the night before it."""
    begin = moment.replace(
        hour=hours.start.hour, minute=hours.start.minute, second=0, microsecond=0
    )
    return begin - _DAY if begin > moment else begin


def at_night(moment: datetime, hours: Hours) -> bool:
    return moment < night_begin(moment, hours) + hours.length


def windows(moment: datetime, hours: Hours) -> Iterator[tuple[datetime, datetime]]:
    """The night's hours from `moment` on: the rest of tonight when it's night, then each night."""
    begin = night_begin(moment, hours)
    if moment >= begin + hours.length:
        begin += _DAY
    while True:
        yield max(begin, moment), begin + hours.length
        begin += _DAY


def lay(seconds: float, moment: datetime, starts: Starts, hours: Hours) -> datetime:
    """When `seconds` of work from `moment` are done: straight through, or in the night's hours."""
    if starts == "now":
        return moment + timedelta(seconds=seconds)
    left = timedelta(seconds=max(seconds, 0.0))
    for begin, end in windows(moment, hours):
        if left <= end - begin:
            return begin + left
        left -= end - begin
    raise AssertionError("unreachable")  # pragma: no cover - windows never ends


def give_or_take(seconds_left: float, guess: bool) -> float | None:
    """Give or take, in seconds: the spread of the time left, rounded up to 5, 10, 20 or 30
    minutes, then to half hours. None with nothing left."""
    if seconds_left <= 0:
        return None
    spread = seconds_left * (SPREAD_GUESS if guess else SPREAD_MEASURED)
    for each in _ROUNDINGS:
        if spread <= each:
            return each
    return math.ceil(spread / 1800.0) * 1800.0


@dataclass(frozen=True)
class StepWork:
    step: Step
    estimate: float  # seconds, as reckoned when the job was made
    took: float | None = None  # seconds, once done


@dataclass(frozen=True)
class FileWork:
    """A video's work in a job: its steps in order, whether it's over (done, left alone or
    failed: nothing more to do), and, while it runs, its step and how far into it."""

    id: int
    steps: tuple[StepWork, ...]
    over: bool = False
    step: Step | None = None
    within: float = 0.0  # 0 to 1, frames done of the step's frames

    @property
    def work(self) -> float:
        return sum(each.estimate for each in self.steps)

    def done(self) -> float:
        """The work done, by the steps' estimates."""
        if self.over:
            return self.work
        if self.step is None:
            return sum(each.estimate for each in self.steps if each.took is not None)
        total = 0.0
        for each in self.steps:
            if each.step == self.step:
                return total + each.estimate * min(max(self.within, 0.0), 1.0)
            total += each.estimate
        return total


def progress(files: Sequence[FileWork]) -> float:
    """The job's bar, 0 to 1: work done over work, each video's steps by their estimates."""
    whole = sum(each.work for each in files)
    if whole <= 0:
        return 1.0 if files and all(each.over for each in files) else 0.0
    return min(sum(each.done() for each in files) / whole, 1.0)


def correction(files: Sequence[FileWork]) -> float:
    """How this job's finished steps went against their estimates (taken over estimated), damped
    toward 1 while there's little to go on: the estimates weigh as one of the job's videos (its
    median, at most `DAMPING`), so a job of short videos trusts what they took after a few."""
    took = estimated = 0.0
    for file in files:
        for each in file.steps:
            if each.took is not None and each.estimate > 0:
                took += each.took
                estimated += each.estimate
    damping = min(DAMPING, _median(file.work for file in files) or DAMPING)
    return (took + damping) / (estimated + damping)


def _median(values: Iterable[float]) -> float:
    ordered = sorted(value for value in values if value > 0)
    if not ordered:
        return 0.0
    middle = len(ordered) // 2
    return ordered[middle] if len(ordered) % 2 else (ordered[middle - 1] + ordered[middle]) / 2


class Pace:
    """Frames a second now, from ffmpeg's frames as they're reported, smoothed over about
    PACE_SECONDS: each report moves it by how long since the last."""

    def __init__(self) -> None:
        self._last: tuple[float, int] | None = None
        self.value: float | None = None

    def feed(self, moment: float, done: int) -> None:
        if self._last is None or done < self._last[1]:
            self._last = (moment, done)
            return
        gap = moment - self._last[0]
        if gap <= 0:
            return
        rate = (done - self._last[1]) / gap
        weight = 1 - math.exp(-gap / PACE_SECONDS)
        self.value = rate if self.value is None else self.value + (rate - self.value) * weight
        self._last = (moment, done)


def file_left(
    file: FileWork, factor: float, *, frames_left: int | None = None, pace: float | None = None
) -> float:
    """Seconds left for a video: the step running at its pace now (`frames_left` at `pace`
    frames a second), else by its estimate; its later steps by theirs; each estimate times
    `factor` (the job's correction)."""
    if file.over:
        return 0.0
    left = 0.0
    seen = file.step is None
    for each in file.steps:
        if each.took is not None:
            continue
        if not seen and each.step == file.step:
            seen = True
            if frames_left is not None and pace and pace > 0:
                left += frames_left / pace
            else:
                left += each.estimate * (1 - min(max(file.within, 0.0), 1.0)) * factor
            continue
        if seen:
            left += each.estimate * factor
    return left


@dataclass(frozen=True)
class Block:
    start: float  # seconds after the night's start
    length: float
    kind: BlockKind
    done: float | None  # with now: 0 to 1
    file_id: int | None


@dataclass(frozen=True)
class Night:
    date: date  # the evening it starts
    label: str  # "Mon night"
    note: str  # "96 videos done", "01:34 · 32 done", "84 planned", "ends Fri 04:10"
    now: bool
    blocks: tuple[Block, ...]


@dataclass(frozen=True)
class Run:
    """A stretch of work on a video, done."""

    file_id: int
    start: datetime
    end: datetime


@dataclass(frozen=True)
class Running:
    """The stretch of work going on now."""

    file_id: int
    start: datetime
    left: float  # seconds


def nights(
    *,
    runs: Sequence[Run],
    running: Running | None,
    planned: Sequence[tuple[int, float]],
    ended: Sequence[datetime],
    moment: datetime,
    hours: Hours,
    finish: datetime | None,
) -> list[Night]:
    """A job for tonight's nights: its done stretches at their times (`runs`), the one now, and
    the videos not started (`planned`, each with its seconds) laid over the night's hours from
    when the one now ends. `ended` are when its videos ended, for the notes."""
    blocks: dict[datetime, list[Block]] = {}

    def place(begin: datetime, start: datetime, end: datetime, kind: BlockKind,
              file_id: int, done: float | None = None) -> None:  # fmt: skip
        length = max((end - start).total_seconds(), 0.0)
        offset = (start - begin).total_seconds()
        blocks.setdefault(begin, []).append(Block(offset, length, kind, done, file_id))

    for run in runs:
        place(night_begin(run.start, hours), run.start, run.end, "done", run.file_id)
    cursor = moment
    if running is not None:
        elapsed = max((moment - running.start).total_seconds(), 0.0)
        whole = elapsed + max(running.left, 0.0)
        end = running.start + timedelta(seconds=whole)
        done = elapsed / whole if whole > 0 else 0.0
        place(night_begin(running.start, hours), running.start, end, "now", running.file_id, done)
        cursor = max(end, moment)
    for file_id, seconds in planned:
        left = timedelta(seconds=max(seconds, 0.0))
        for begin, end in windows(cursor, hours):
            take = min(left, end - begin)
            if take > timedelta(0):
                place(night_begin(begin, hours), begin, begin + take, "planned", file_id)
            left -= take
            cursor = begin + take
            if left <= timedelta(0):
                break
    if not blocks:
        return []
    now_begin = night_begin(moment, hours) if at_night(moment, hours) else None
    last = night_begin(finish, hours) if finish is not None else None
    found: list[Night] = []
    begin, final = min(blocks), max(blocks)
    while begin <= final:
        here = sorted(blocks.get(begin, []), key=lambda block: block.start)
        end = begin + hours.length
        if begin == now_begin:
            count = sum(1 for each in ended if begin <= each < end)
            note = f"{moment:%H:%M} · {count} done"
        elif begin == last and begin > moment:
            note = f"ends {finish:%a %H:%M}" if finish is not None else ""
        elif end <= moment:
            count = sum(1 for each in ended if begin <= each < end)
            note = f"{count} video{'' if count == 1 else 's'} done" if count else "nothing done"
        else:
            count = len({block.file_id for block in here if block.kind == "planned"})
            note = f"{count} planned"
        found.append(
            Night(begin.date(), f"{begin:%a} night", note, begin == now_begin, tuple(here))
        )
        begin += _DAY
    return found
