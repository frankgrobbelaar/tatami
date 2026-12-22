"""Reading ffmpeg's progress (`-progress pipe:1`): blocks of key=value lines, each ending with
`progress=continue` or `progress=end`, about twice a second. Frames are counted as ffmpeg reports
them, never by a timer. Pure: tatami/ffmpeg.py feeds it what ffmpeg writes.
"""

from dataclasses import dataclass
from typing import Literal

type Step = Literal["measuring", "shrinking", "checking", "swapping"]

STEPS: tuple[Step, ...] = ("measuring", "shrinking", "checking", "swapping")


@dataclass(frozen=True)
class Progress:
    """How far a shrink is: its step, the frames done of those the step has in all (as ffmpeg
    counts them), ffmpeg's speed (times real time), and the piece being made of how many."""

    step: Step
    done: int
    total: int
    speed: float | None = None
    piece: int | None = None  # from 1
    pieces: int | None = None


@dataclass(frozen=True)
class Tick:
    """One of ffmpeg's progress reports."""

    frame: int | None  # frames out so far
    seconds: float | None  # how far into the output, in seconds of video
    speed: float | None  # times real time, as ffmpeg measures it
    end: bool  # ffmpeg's last report


class Ticks:
    """Turns ffmpeg's progress lines into Ticks, one at the end of each block."""

    def __init__(self) -> None:
        self._block: dict[str, str] = {}

    def feed(self, line: str) -> Tick | None:
        key, _, value = line.strip().partition("=")
        if key != "progress":
            self._block[key] = value.strip()
            return None
        block, self._block = self._block, {}
        return Tick(
            frame=_whole(block.get("frame")),
            seconds=_seconds(block.get("out_time_us")),
            speed=_speed(block.get("speed")),
            end=value.strip() == "end",
        )


def _whole(value: str | None) -> int | None:
    return int(value) if value and value.isdigit() else None


def _seconds(value: str | None) -> float | None:
    """out_time_us, microseconds ("N/A" before the first frame)."""
    if not value or not value.lstrip("-").isdigit():
        return None
    return max(int(value), 0) / 1_000_000


def _speed(value: str | None) -> float | None:
    """ "2.51x"; "N/A" at first."""
    if not value:
        return None
    try:
        return float(value.removesuffix("x"))
    except ValueError:
        return None
