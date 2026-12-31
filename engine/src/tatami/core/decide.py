"""Whether a video is worth shrinking, and when it isn't, why, in plain words. Every reason is kept
with the video and shown beside it, so the owner never wonders why one was left as it is. Pure.

Some reasons are known from what the file holds (`left_alone`), some from a trial of its copy
(tatami/trial.py), some only once its quality has been measured (`not_worth`), and some once the
copy is made and checked (shrink.py); a video in use or on a drive that isn't connected is tried
again later, so those aren't final. One that took all of the work to find is kept (`Tried`), and
stands till something it came from changes (`stands`), so the same copy isn't made twice.
"""

from dataclasses import dataclass
from fractions import Fraction
from itertools import pairwise
from typing import Literal

from tatami.core import choices
from tatami.core.choices import FORMAT_NAMES, Format
from tatami.core.layers import NO_RECORD, PROFILES
from tatami.core.media import Kind, Media, Video
from tatami.core.sizes import video_bit_rate
from tatami.core.speeds import FAST_RATE

type Why = Literal[
    "no_picture",
    "shrunk",
    "container",
    "kind",
    "pictures",
    "cover",
    "dolby_vision",
    "hdr10plus",
    "interlaced",
    "colour",
    "data",
    "hdr10",
    "small",
    "chapters",
    "trial",
    "best_fails",
    "saving",
    "look",
    "bigger",
    "differs",
    "in_use",
    "offline",
    "gone",
    "changed",
    "room",
    "fetching",
]

LEAST_SAVING = choices.LEAST_SAVING / 100  # the least share a copy must save (a setting)
# The containers Tatami shrinks in, by extension, and the formats each holds under its own name.
CONTAINERS: dict[str, frozenset[Format]] = {
    "mkv": frozenset({"hevc", "av1"}),
    "mp4": frozenset({"hevc", "av1"}),
    "m4v": frozenset({"hevc", "av1"}),
    "mov": frozenset({"hevc"}),  # ffmpeg writes AV1 into an MP4, never into a MOV
    # ffmpeg writes AV1 into a transport stream but can't read it back (it comes back as
    # bin_data), so these take HEVC only.
    "ts": frozenset({"hevc"}),
    "m2ts": frozenset({"hevc"}),
    "mts": frozenset({"hevc"}),
    "webm": frozenset({"av1"}),
}
_MATROSKA, _MP4, _TRANSPORT = "matroska,webm", "mov,mp4,m4a,3gp,3g2,mj2", "mpegts"
# The kind of file each extension says, as ffprobe names it (its format_name): a copy is written
# as that kind, whatever the original is inside.
READ_AS: dict[str, str] = {
    **dict.fromkeys(("mkv", "webm"), _MATROSKA),
    **dict.fromkeys(("mp4", "m4v", "mov"), _MP4),
    **dict.fromkeys(("ts", "m2ts", "mts"), _TRANSPORT),
}
# What each kind is called, and an extension that says it.
_KINDS = {
    _MATROSKA: ("an MKV", "mkv"),
    _MP4: ("an MP4", "mp4"),
    _TRANSPORT: ("a transport stream", "ts"),
}
# Containers whose covers ffmpeg reads as pictures but can't write back as covers.
_COVERS_LOST = frozenset({"mkv", "webm"})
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
PQ = "smpte2084"  # HDR10's transfer, under Dolby Vision's profile 8.1 and HDR10+ too
_CODECS = {"h264": "H.264", "av1": "AV1", "vp9": "VP9"}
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
    if media.format_name != READ_AS[media.container]:
        return LeftAlone("kind", _kind_words(media.container, media.format_name))
    if media.pictures > 1:
        return LeftAlone(
            "pictures",
            f"It has {media.pictures} pictures (angles or views), and Tatami shrinks videos "
            "with one.",
        )
    if media.covers and media.container in _COVERS_LOST:
        return LeftAlone(
            "cover",
            f"It has a cover picture inside, which a .{media.container} copy couldn't keep as a "
            "cover.",
        )
    if (layer := _layer_kept(media, format_)) is not None:
        return layer
    if video.interlaced or (video.interlaced is None and interlaced):
        return LeftAlone("interlaced", "It's interlaced: shrinking it would change the picture.")
    if (colour := _finer_colour(video)) is not None:
        return LeftAlone("colour", colour)
    if data_refused is not None:
        return LeftAlone(
            "data",
            f"It has a data track ({data_refused}) that a .{media.container} copy can't keep.",
        )
    if video.transfer == PQ and not keeps_hdr10:  # HDR10, or the HDR10 under Dolby Vision, HDR10+
        return LeftAlone(
            "hdr10",
            "This PC's encoder can't keep its HDR10 details, so a copy would lose them.",
        )
    if (small := already_small(media)) is not None:
        return small
    if any(later.start < earlier.start for earlier, later in pairwise(media.chapters)):
        # ffmpeg lists a Matroska file's chapters so when two share an ID in the file (it writes
        # the later over the earlier), and reads a copy made from that list a chapter short.
        return LeftAlone(
            "chapters",
            "Its chapters aren't in the order they play, and a copy wouldn't keep them all.",
        )
    return None


def _layer_kept(media: Media, format_: Format) -> LeftAlone | None:
    """Why a Dolby Vision or HDR10+ video's extra layer couldn't be carried into its copy
    (tatami/core/layers.py), or None when it can: in an HEVC copy of an HEVC picture, and for
    Dolby Vision, a profile Tatami carries in a container that holds its record."""
    video = media.video
    if video is None:
        return None
    kinds: list[tuple[Why, str]] = []
    if video.dolby_vision:
        kinds.append(("dolby_vision", "Dolby Vision"))
    if video.hdr10plus:
        kinds.append(("hdr10plus", "HDR10+"))
    for why, name in kinds:
        if format_ != "hevc":
            return LeftAlone(
                why, f"It's {name}, which Tatami keeps in HEVC copies: choose HEVC for it."
            )
        if video.codec != "hevc":
            codec = _codec_name(video.codec)
            return LeftAlone(why, f"Its {name} is on {codec} video, which Tatami can't carry over.")
    if not video.dolby_vision:
        return None
    dovi = video.dovi
    if media.container in NO_RECORD:
        return LeftAlone(
            "dolby_vision",
            f"A .{media.container} copy can't hold Dolby Vision's record, so it stays as it is.",
        )
    if (
        dovi is None
        or dovi.profile not in PROFILES
        or not (dovi.rpu and dovi.bl)
        or (dovi.el and dovi.profile != 7)
    ):
        profile = f" (profile {dovi.profile})" if dovi is not None and dovi.profile else ""
        return LeftAlone(
            "dolby_vision", f"Its Dolby Vision{profile} isn't a kind Tatami can carry over."
        )
    return None


def full_enhancement_layer() -> LeftAlone:
    """A profile 7 video whose enhancement layer is the full kind, which no copy keeps."""
    return LeftAlone(
        "dolby_vision",
        "Its Dolby Vision has a full enhancement layer, which a copy would lose.",
    )


def layer_frames(words: str) -> LeftAlone:
    """A video whose Dolby Vision or HDR10+ metadata isn't for each of its frames."""
    return LeftAlone("dolby_vision" if "Dolby" in words else "hdr10plus", words)


def fetching(tool: str) -> LeftAlone:
    """A tool a video's extra layer needs that hasn't come yet: tried again in a moment."""
    return LeftAlone(
        "fetching",
        f"Tatami is still fetching {tool}, which keeps its extra layer. It tries again in a "
        "moment.",
        final=False,
    )


def unheld(container: str, said: str) -> LeftAlone:
    """A video whose own container wouldn't take back what it holds, as a trial of its copy
    found (tatami/trial.py), with ffmpeg's words."""
    return LeftAlone(
        "trial", f"A .{container} copy couldn't hold all that it does: ffmpeg said “{said}”"
    )


def unkept(container: str, problem: str) -> LeftAlone:
    """A video whose trial copy didn't keep all it holds, with what the check said first."""
    return LeftAlone("trial", f"A .{container} copy couldn't keep all it holds: {problem}")


def turned_on(container: str, kind: Kind) -> LeftAlone:
    """A video with a track that's off unless it's chosen, which its trial copy had on."""
    off = {
        "audio": "sound, which is off unless it's chosen",
        "subtitle": "subtitles, which are off unless they're chosen",
    }.get(kind, "picture, which is off unless it's chosen")
    return LeftAlone("trial", f"A .{container} copy would turn on its {off}.")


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
    if video.rate > FAST_RATE:  # 50 or 60 a second: half as big again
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


@dataclass(frozen=True)
class Tried:
    """How making a video's copy ended when it was left alone after the work: kept with its
    quality search (tatami/search.py), which the copy was made from."""

    why: Why  # look, bigger or differs, or its layer's (dolby_vision, hdr10plus)
    words: str
    size: int | None = None  # bigger: the copy's bytes, had it kept every track


def stands(
    tried: Tried, *, size: int, left_out: int = 0, least: float = LEAST_SAVING
) -> LeftAlone | None:
    """A try as the reason to leave the video alone still, or None when it's worth another. A
    copy that came out no smaller is decided again from its size, with the tracks left out now
    (`left_out`, their bytes in a copy) and the least saving as it is now; any other stands
    while its search does, as the same search makes the same copy."""
    if tried.why != "bigger" or tried.size is None or size <= 0:
        return LeftAlone(tried.why, tried.words)
    saving = 1 - max(tried.size - left_out, 1) / size
    return no_smaller(saving, least) if saving < least else None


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


def gone() -> LeftAlone:
    """It isn't where it was as its turn came, while its drive is there."""
    return LeftAlone("gone", "It isn't there any more: it was moved, renamed or deleted.")


def changed() -> LeftAlone:
    """It isn't as it was read (its size or its time) once its copy is checked: the copy is of
    what it was, so it goes, and the video stays as it is now."""
    return LeftAlone(
        "changed", "It changed while its copy was being made, so it's left as it is now."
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


def _kind_words(container: str, format_name: str) -> str:
    """A file that isn't the kind its extension says, and what to do about it."""
    if format_name not in _KINDS:
        return (
            f"It isn't the .{container} its name says (inside it's {format_name}), so its copy "
            "would be another kind of file."
        )
    kind, extension = _KINDS[format_name]
    return (
        f"It's {kind} inside, though it's named .{container}: rename it to .{extension} for "
        "Tatami to shrink it."
    )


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


def _codec_name(codec: str) -> str:
    return _CODECS.get(codec, codec.upper())


def _percent(share: float) -> str:
    return f"{round(share * 100)}%"
