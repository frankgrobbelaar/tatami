"""Whether a video is worth shrinking, and when it isn't, why, in plain words. Every reason is kept
with the video and shown beside it, so the owner never wonders why one was left as it is. Pure.

Some reasons are known from what the file holds (`left_alone`), some only once its quality has
been measured (`not_worth`), and some once the copy is made and checked (shrink.py); a video in
use or on a drive that isn't connected is tried again later, so those aren't final.
"""

from dataclasses import dataclass
from fractions import Fraction
from typing import Literal

from tatami.core import choices
from tatami.core.choices import FORMAT_NAMES, Format
from tatami.core.media import Media, Video
from tatami.core.sizes import video_bit_rate

type Why = Literal[
    "no_picture",
    "shrunk",
    "container",
    "pictures",
    "dolby_vision",
    "hdr10plus",
    "interlaced",
    "colour",
    "data",
    "hdr10",
    "small",
    "best_fails",
    "saving",
    "look",
    "bigger",
    "differs",
    "in_use",
    "offline",
    "room",
]

LEAST_SAVING = choices.LEAST_SAVING / 100  # the least share a copy must save (a setting)
# The containers Tatami shrinks in, by extension, and the formats each holds under its own name.
CONTAINERS: dict[str, frozenset[Format]] = {
    "mkv": frozenset({"hevc", "av1"}),
    "mp4": frozenset({"hevc", "av1"}),
    "m4v": frozenset({"hevc", "av1"}),
    "mov": frozenset({"hevc", "av1"}),
    # ffmpeg writes AV1 into a transport stream but can't read it back (it comes back as
    # bin_data), so these take HEVC only.
    "ts": frozenset({"hevc"}),
    "m2ts": frozenset({"hevc"}),
    "mts": frozenset({"hevc"}),
    "webm": frozenset({"av1"}),
}
# Containers that hold FLAC: integer PCM becomes FLAC only in these.
FLAC_CONTAINERS = frozenset({"mkv", "mp4", "m4v"})
_CODEC_FORMAT: dict[str, Format] = {"hevc": "hevc", "av1": "av1"}
# A bit rate that's already small for a picture of each height (bits a second, at up to 30
# frames a second): an HEVC or AV1 video at or under it is left as it is.
SMALL_RATES: tuple[tuple[int, int], ...] = (
    (576, 1_000_000),
    (720, 2_000_000),
    (1080, 4_000_000),
    (1440, 7_000_000),
    (2160, 14_000_000),
)
_SMALL_ABOVE_4K = 25_000_000
_FAST_RATE = 30  # frames a second above which a small rate is half as big again
_FAST_SHARE = Fraction(3, 2)


@dataclass(frozen=True)
class LeftAlone:
    """Why a video is left as it is: a short kind for the records, and the words shown."""

    why: Why
    words: str
    final: bool = True  # False: tried again later (in use, its drive not connected)


def left_alone(
    media: Media,
    format_: Format,
    *,
    interlaced: bool | None = None,
    data_refused: str | None = None,
    keeps_hdr10: bool = True,
) -> LeftAlone | None:
    """Whether a video is left alone before its quality is measured, from what it holds.

    `interlaced` is idet's answer when ffprobe couldn't tell; `data_refused` names a data track
    its own container won't take back ("tmcd"), as a trial mux found; `keeps_hdr10` says whether
    the encoder that would make it keeps HDR10's details (the PC check tries each)."""
    video = media.video
    if video is None:
        return LeftAlone("no_picture", "It has no picture to shrink.")
    if media.tatami is not None:
        return LeftAlone("shrunk", "Already shrunk by Tatami.")
    held = CONTAINERS.get(media.container)
    if held is None or format_ not in held:
        return LeftAlone("container", _container_words(media.container, format_, held))
    if media.pictures > 1:
        return LeftAlone(
            "pictures",
            f"It has {media.pictures} pictures (angles or views), and Tatami shrinks videos "
            "with one.",
        )
    if video.dolby_vision:
        return LeftAlone(
            "dolby_vision", "It's Dolby Vision: a re-encode would lose its extra layer."
        )
    if video.hdr10plus:
        return LeftAlone("hdr10plus", "It's HDR10+: a re-encode would lose its extra layer.")
    if video.interlaced or (video.interlaced is None and interlaced):
        return LeftAlone("interlaced", "It's interlaced: shrinking it would change the picture.")
    if (colour := _finer_colour(video)) is not None:
        return LeftAlone("colour", colour)
    if data_refused is not None:
        return LeftAlone(
            "data",
            f"It has a data track ({data_refused}) that a .{media.container} copy can't keep.",
        )
    if video.hdr == "hdr10" and not keeps_hdr10:
        return LeftAlone(
            "hdr10",
            "This PC's encoder can't keep its HDR10 details, so a copy would lose them.",
        )
    if (small := already_small(media)) is not None:
        return small
    return None


def already_small(media: Media) -> LeftAlone | None:
    """An HEVC or AV1 video whose picture's bit rate is already small for its size."""
    video = media.video
    if video is None or (form := _CODEC_FORMAT.get(video.codec)) is None:
        return None
    rate = video_bit_rate(media)
    if rate is None or rate > small_rate(video):
        return None
    return LeftAlone("small", f"Already small: it's {FORMAT_NAMES[form]}.")


def small_rate(video: Video) -> int:
    """The bit rate that's small for a picture of this size and frame rate."""
    tall = min(video.width, video.height) if video.width and video.height else video.height
    rate = next((bits for height, bits in SMALL_RATES if tall <= height), _SMALL_ABOVE_4K)
    if video.rate > _FAST_RATE:
        rate = round(rate * _FAST_SHARE)
    return rate


def not_worth(size: int, predicted: int, least: float = LEAST_SAVING) -> LeftAlone | None:
    """A copy predicted at `predicted` bytes of a `size`-byte video that saves under `least`."""
    if size <= 0:
        return None
    saving = 1 - predicted / size
    if saving >= least:
        return None
    if saving <= 0:
        return LeftAlone("saving", "It wouldn't save anything: a copy would be no smaller.")
    return LeftAlone(
        "saving", f"It wouldn't save enough: about {_percent(saving)}, under {_percent(least)}."
    )


def best_fails(target: float) -> LeftAlone:
    return LeftAlone(
        "best_fails",
        f"Even the encoder's best setting didn't keep the look (a worst moment of {target:g}).",
    )


def look_lost() -> LeftAlone:
    return LeftAlone("look", "The copy didn't keep the look, so the original stays.")


def no_smaller(saving: float, least: float) -> LeftAlone:
    """A copy that came out no smaller, or not by the least saving."""
    if saving <= 0:
        return LeftAlone("bigger", "The copy came out no smaller, so the original stays.")
    return LeftAlone(
        "bigger",
        f"The copy saved only {_percent(saving)}, under {_percent(least)}, so the original stays.",
    )


def copy_differs(problem: str) -> LeftAlone:
    """A copy that doesn't hold what its original does (the checks' first problem)."""
    return LeftAlone("differs", f"The copy didn't match the original, so it stays: {problem}")


def no_room(drive: str, need: int) -> LeftAlone:
    gigabytes = need / 1e9
    return LeftAlone(
        "room",
        f"There isn't room on {drive} for the copy: it needs about {gigabytes:.1f} GB free. "
        "Tatami tries again later.",
        final=False,
    )


def in_use() -> LeftAlone:
    return LeftAlone(
        "in_use", "It's open in another program. Tatami tries again later.", final=False
    )


def offline() -> LeftAlone:
    return LeftAlone(
        "offline", "Its drive isn't connected. Tatami tries again when it is.", final=False
    )


def _container_words(container: str, format_: Format, held: frozenset[Format] | None) -> str:
    name = f".{container}" if container else "a file without an extension"
    if held is None:
        return (
            f"Tatami keeps names and extensions, and {name} can't hold "
            f"{FORMAT_NAMES[format_]} under the same name."
        )
    others = " or ".join(FORMAT_NAMES[each] for each in sorted(held))
    return f"A {name} holds {others} only: choose that format for it."


def _finer_colour(video: Video) -> str | None:
    """Colour finer than 4:2:0 at 10 bits, which a copy in Tatami's formats would thin. A grey
    picture is fine: its copy adds only neutral colour."""
    if video.chroma not in ("4:2:0", "gray"):
        kept = "RGB" if video.chroma == "rgb" else video.chroma
        return (
            f"Its colour ({kept}) is finer than Tatami's formats keep, so a copy would lose some."
        )
    if video.bit_depth > 10:
        return (
            f"It's {video.bit_depth}-bit, finer than Tatami's 10-bit formats keep, so a copy "
            "would lose some."
        )
    return None


def _percent(share: float) -> str:
    return f"{round(share * 100)}%"
