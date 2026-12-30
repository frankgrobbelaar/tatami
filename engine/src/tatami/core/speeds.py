"""How fast this PC does each step of a shrink, kept per kind of video so the time left is this PC's
own: the encoder, the format, the picture's height class, its frame-rate class, HDR or not, and
the step. A step's time is its work over its speed (`seconds_for`), the work as `work` counts it:

- measuring (the quality search): the seconds of samples it encodes and scores, the windows'
  length times the probes (`EXPECTED_PROBES` before a search has run);
- shrinking: the video's seconds (its speed a realtime factor);
- checking: the video's seconds, decoded whole, and its fresh windows' seconds scored with VMAF,
  each counted `CHECK_WEIGHT` times (VMAF is that much slower than a decode);
- swapping: megabytes copied, when the copy goes to another drive (a move on one drive is
  instant).

Before a kind has been measured its speed comes from the PC check, which times each encoder,
VMAF and a decode at 1080p (tatami/core/hardware.py's `guesses`, scaled by the picture's pixels
a second; making and decoding a smaller picture gain only the square root of the pixels it
saves, `MAKING`). Each finished video blends its own speed in, so the speeds follow the PC. A
video's speed for shrinking or checking is one copy's work over all the time the step took it: a
copy made again after its check counts whole, as the next video like it may need the same. What's
averaged is the time a unit of work takes, not the speed (`blend`), since times are what a job
adds up: a slow video counts by the time it took. Pure: tatami/speeds.py keeps them in the
settings.
"""

from collections.abc import Mapping
from dataclasses import dataclass
from fractions import Fraction

from tatami.core import fields
from tatami.core.fields import Json
from tatami.core.media import Media
from tatami.core.progress import Step
from tatami.core.search import CHECK_SHIFT, window_seconds, windows

HEIGHTS = (576, 720, 1080, 1440, 2160)  # height classes: a picture counts as the first it fits
BLEND = 0.3  # how much a new measurement moves a kept speed
TEST_PIXELS = 1920 * 1080  # the PC check's picture
TEST_RATE = 24  # and the frame rate its realtime factors are for
COPY_SPEED = 100.0  # MB a second a copy to another drive is guessed at before one is timed
EXPECTED_PROBES = 3  # the probes a search takes, about, before it has run
CHECK_WEIGHT = 3  # a second scored with VMAF is worth this many decoded, about
# How a smaller picture speeds up making and decoding (`prior`): by the square root of the pixels
# it saves. The owner's 480p episodes shrank 2.7 times as fast as the 1080p check on a GTX 1660
# Super, and checked 2.4 times as fast, not 6.75 (2026-12-22). VMAF's scoring goes by pixels.
MAKING = 0.5
# Frames a second above which a video is fast (50 or 60 a second): a 30-a-second video can
# average a shade over 30 (some of the owner's episodes, 30.02).
FAST_RATE = 31


@dataclass(frozen=True)
class Kind:
    encoder: str
    format: str
    height: int  # the class: 576, 720, 1080, 1440 or 2160
    fast: bool  # more than FAST_RATE frames a second
    hdr: bool
    step: Step

    @property
    def key(self) -> str:
        """How the kind is kept: "hevc_nvenc/hevc/1080/30/sdr/shrinking"."""
        return "/".join(
            (
                self.encoder,
                self.format,
                str(self.height),
                "60" if self.fast else "30",
                "hdr" if self.hdr else "sdr",
                self.step,
            )
        )


@dataclass(frozen=True)
class Speed:
    value: float  # realtime factor, or MB a second for swapping
    measured: int  # files it has been measured on: 0 means a guess from the PC check


def height_class(width: int, height: int) -> int:
    """The class a picture's height falls in, by its shorter side (a portrait phone video is
    its width tall)."""
    short = min(width, height) if width and height else height
    return next((each for each in HEIGHTS if short <= each), HEIGHTS[-1])


def kind_of(
    encoder: str, format_: str, width: int, height: int, rate: float, hdr: bool, step: Step
) -> Kind:
    return Kind(encoder, format_, height_class(width, height), rate > FAST_RATE, hdr, step)


def prior(fps_1080: float, width: int, height: int, rate: float, *, smaller: float = 1.0) -> float:
    """A realtime factor from frames a second at 1080p (the PC check's), for a picture of
    this size and frame rate: the same pixels a second. A picture smaller than the check's goes
    faster by its pixels to the power `smaller`: making and decoding one (`MAKING`) costs more
    than its pixels, so a 480p picture, 6.75 times fewer, goes about 2.6 times as fast."""
    pixels = max(width * height, 1)
    ratio = TEST_PIXELS / pixels
    frames = fps_1080 * (ratio**smaller if ratio > 1 else ratio)
    return frames / max(rate, 1.0)


def blend(kept: Speed | None, measured: float) -> Speed:
    """A kept speed with a new measurement blended in; the first replaces the guess. The time a
    unit of work takes is what's averaged (an exponential moving average of it), so that what a
    job is reckoned at is the average of what its videos take."""
    if kept is None or kept.measured == 0:
        return Speed(measured, 1)
    return Speed(1 / ((1 - BLEND) / kept.value + BLEND / measured), kept.measured + 1)


def speeds_from(data: Json) -> dict[str, Speed]:
    """Speeds as the settings keep them: {key: {"value": 2.5, "measured": 3}}."""
    found: dict[str, Speed] = {}
    for key in data:
        each = fields.mapping(data, key)
        value = fields.decimal(each, "value")
        measured = fields.whole(each, "measured")
        if value is not None and value > 0 and measured is not None:
            found[key] = Speed(value, measured)
    return found


def speeds_to(speeds: Mapping[str, Speed]) -> dict[str, dict[str, float | int]]:
    return {
        key: {"value": speed.value, "measured": speed.measured} for key, speed in speeds.items()
    }


def work(step: Step, media: Media, *, probes: int = EXPECTED_PROBES, copied: bool = False) -> float:
    """How much of a step a video has, in its speed's units (above): `probes` a search made (or
    is expected to), and whether the copy goes to another drive."""
    video = media.video
    if video is None:
        return 0.0
    if step == "swapping":
        return (media.size or 0) / 1e6 if copied else 0.0
    return work_of(step, media.duration, video.rate, probes=probes)


def work_of(
    step: Step, duration: Fraction | None, rate: Fraction, *, probes: int = EXPECTED_PROBES
) -> float:
    """How much of a step a video `duration` seconds long at `rate` frames a second has (`work`,
    the copy not going to another drive)."""
    match step:
        case "measuring":
            chosen = windows(duration, rate)
            return window_seconds(chosen, duration, rate) * probes
        case "shrinking":
            return float(duration or 0)
        case "checking":
            fresh = windows(duration, rate, shift=CHECK_SHIFT)
            return float(duration or 0) + window_seconds(fresh, duration, rate) * CHECK_WEIGHT
        case "swapping":
            return 0.0


def seconds_for(
    step: Step, media: Media, speed: float, *, probes: int = EXPECTED_PROBES, copied: bool = False
) -> float:
    """A step's seconds for a video at `speed`."""
    amount = work(step, media, probes=probes, copied=copied)
    return amount / speed if amount and speed > 0 else 0.0
