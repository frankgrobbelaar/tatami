"""Why a job's finish moved, and how last night's estimate went (docs/stack/jobs.md). Pure.

- **Why the finish moved**: the biggest of what moved it since the job began, each in seconds of
  the hours the job may work in (straight through, or the night's): paused by the owner; stopped
  otherwise (waiting for room, a drive or a file, or Tatami closed); its videos taking longer or
  shorter than measured; the work videos left alone won't need; and the work of videos added to
  its folders since (tatami/following.py). Said only when it's at least 10 minutes, or 5% of the
  job's work, whichever is more.
- **Last night**, for a job for tonight: what the videos finished in the night that ended last
  were estimated at, as the job reckoned them when the night began, and what they took.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta

from tatami.core import timeline
from tatami.core.timeline import FileWork, Hours, Starts, StepWork

MOVED = 600.0  # seconds: a finish moved by less than this isn't worth a word
SHARE = 0.05  # nor by less than this share of the job's work
_DAY = timedelta(days=1)


def night_seconds(begin: datetime, end: datetime, hours: Hours) -> float:
    """The seconds from `begin` to `end` that fall in the night's hours."""
    total = 0.0
    if end <= begin:
        return total
    for start, stop in timeline.windows(begin, hours):
        if start >= end:
            break
        total += (min(stop, end) - start).total_seconds()
    return total


def job_seconds(
    begin: datetime, end: datetime, starts: Starts, hours: Hours, since: datetime | None = None
) -> float:
    """The seconds from `begin` to `end` a job may work in: every one, or the night's. A job
    made for tonight and told to run now at `since` could work only at night till then."""
    if starts == "tonight":
        return night_seconds(begin, end, hours)
    if since is not None and begin < since:
        return night_seconds(begin, min(end, since), hours) + max(
            (end - since).total_seconds(), 0.0
        )
    return max((end - begin).total_seconds(), 0.0)


@dataclass(frozen=True)
class Moved:
    """What moved a job's finish since it began, in seconds of the hours it may work in."""

    paused: float = 0.0  # by the owner
    stopped: float = 0.0  # not working otherwise
    waited_on: str | None = None  # what it last waited for: "room on D:"
    slower: float = 0.0  # its videos took longer than measured; negative: shorter
    skipped: float = 0.0  # the work videos left alone won't need
    left_alone: int = 0  # how many videos were left alone
    added: float = 0.0  # the work of videos that joined the job since it began
    joined: int = 0  # how many joined
    work: float = 0.0  # the job's work, all told, as estimated


def why(moved: Moved) -> str | None:
    """Why the finish moved, in a few words starting with a capital, or None when it moved by
    too little to say."""
    if moved.stopped and moved.waited_on:
        stopped = f"Waited {span(moved.stopped)} for {moved.waited_on}"
    else:
        stopped = f"Stopped for {span(moved.stopped)}"
    causes = [
        (moved.paused, f"Paused for {span(moved.paused)}"),
        (moved.stopped, stopped),
        (moved.slower, "Videos are taking longer than measured"),
        (-moved.slower, "Videos are going faster than measured"),
        (moved.skipped, f"{_videos(moved.left_alone)} left alone, so there's less to do"),
        (moved.added, f"{_videos(moved.joined)} added, so there's more to do"),
    ]
    size, words = max(causes, key=lambda cause: cause[0])
    return words if size >= max(MOVED, SHARE * moved.work) else None


def _videos(count: int) -> str:
    return "1 video was" if count == 1 else f"{count} videos were"


def slower(files: Sequence[FileWork], factor: float) -> float:
    """How much longer than estimated a job's work is going, in seconds: its finished steps'
    time over their estimates, and the steps still to do moved by its correction (`factor`).
    Negative: shorter. The steps videos left alone won't need aren't counted (`skipped`)."""
    extra = 0.0
    for file in files:
        for each in file.steps:
            if each.took is not None:
                extra += each.took - each.estimate
            elif not file.over:
                extra += each.estimate * (factor - 1)
    return extra


def skipped(files: Sequence[FileWork]) -> float:
    """The estimated work of the steps videos that are over won't need: left alone, or failed."""
    return sum(
        each.estimate for file in files if file.over for each in file.steps if each.took is None
    )


def last_night(
    files: Sequence[tuple[FileWork, datetime | None]], moment: datetime, hours: Hours
) -> tuple[float, float] | None:
    """What the videos finished in the night that ended last were estimated at (their finished
    steps' estimates, times the correction from what was finished before that night began) and
    what they took, in seconds; None when none finished in it. `files` are a job's videos, each
    with when it was finished (None while it isn't). A video whose last piece ran past the
    night's end counts in that night."""
    begin = timeline.night_begin(moment, hours)
    if timeline.at_night(moment, hours):
        begin -= _DAY  # it's night: the night before is the one that ended
    that_night = [
        file
        for file, ended in files
        if ended is not None and timeline.night_begin(ended, hours) == begin
    ]
    if not that_night:
        return None
    earlier = [
        file if ended is not None and ended < begin else _unfinished(file) for file, ended in files
    ]
    factor = timeline.correction(earlier)
    steps = [each for file in that_night for each in file.steps if each.took is not None]
    said = sum(each.estimate for each in steps) * factor
    took = sum(each.took or 0.0 for each in steps)
    return said, took


def _unfinished(file: FileWork) -> FileWork:
    """A video as it was before it was finished: none of its steps taken."""
    steps = tuple(StepWork(each.step, each.estimate) for each in file.steps)
    return FileWork(file.id, steps)


def span(seconds: float) -> str:
    """How long, as the app says it: "40 s", "20 min", "1 h 5 min", "2 h"."""
    if seconds < 59.5:
        return f"{max(1, round(seconds))} s"
    minutes = round(seconds / 60)
    if minutes < 60:
        return f"{minutes} min"
    hours, rest = divmod(minutes, 60)
    return f"{hours} h {rest} min" if rest else f"{hours} h"
