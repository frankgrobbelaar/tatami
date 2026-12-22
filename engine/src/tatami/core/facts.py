"""What Shrink's tree and plan need of a video, read once from its probe and kept with it in the
file index (the `files` table): its picture's label, size, rate, HDR and length, whether Tatami
made it, and why it's left alone in each format (tatami/core/decide.py), so the tree's states
come without reading a probe again. And a video's state on the tree. Pure.
"""

from collections.abc import Mapping
from dataclasses import dataclass
from fractions import Fraction
from typing import Literal, cast

from tatami.core import fields
from tatami.core.choices import FORMATS, Format
from tatami.core.decide import left_alone
from tatami.core.fields import Json
from tatami.core.media import Media
from tatami.core.speeds import height_class

type State = Literal["worth", "small", "left", "shrunk", "unknown"]

_CODECS = {
    "h264": "H.264",
    "hevc": "HEVC",
    "av1": "AV1",
    "vp9": "VP9",
    "vp8": "VP8",
    "mpeg4": "MPEG-4",
    "mpeg2video": "MPEG-2",
    "mpeg1video": "MPEG-1",
    "vc1": "VC-1",
    "wmv3": "WMV",
    "prores": "ProRes",
    "mjpeg": "Motion JPEG",
    "dvvideo": "DV",
}
HDR10_WORDS = "This PC's encoder can't keep its HDR10 details, so a copy would lose them."
SHRUNK_WORDS = "Already shrunk by Tatami."


@dataclass(frozen=True)
class Facts:
    label: str  # "H.264 · 1080p"
    codec: str
    width: int
    height: int
    rate: float
    hdr: str
    duration: float
    tatami: bool  # Tatami made it
    left: Mapping[str, tuple[str, str] | None]  # by format: why it's left alone (kind, words)

    @property
    def height_class(self) -> int:
        return height_class(self.width, self.height)


def label(codec: str, width: int, height: int) -> str:
    """ "H.264 · 1080p", "HEVC · 4K"."""
    short = min(width, height) if width and height else height
    size = "4K" if short >= 2000 else f"{short}p"
    return f"{_CODECS.get(codec, codec.upper())} · {size}"


def facts_of(media: Media) -> Facts:
    video = media.video
    left: dict[str, tuple[str, str] | None] = {}
    for format_ in FORMATS:
        reason = left_alone(media, format_)
        left[format_] = (reason.why, reason.words) if reason is not None else None
    if video is None:
        return Facts("No picture", "", 0, 0, 0.0, "none", float(media.duration or 0), False, left)
    return Facts(
        label(video.codec, video.width, video.height),
        video.codec,
        video.width,
        video.height,
        float(video.rate),
        video.hdr,
        float(media.duration or 0),
        media.tatami is not None,
        left,
    )


def facts_to_json(facts: Facts) -> dict[str, object]:
    return {
        "label": facts.label,
        "codec": facts.codec,
        "width": facts.width,
        "height": facts.height,
        "rate": facts.rate,
        "hdr": facts.hdr,
        "duration": facts.duration,
        "tatami": facts.tatami,
        "left": {key: list(value) if value else None for key, value in facts.left.items()},
    }


def facts_from_json(data: Json) -> Facts | None:
    found = fields.text(data, "label")
    if found is None:
        return None
    left: dict[str, tuple[str, str] | None] = {}
    for key, value in fields.mapping(data, "left").items():
        if isinstance(value, list) and len(cast("list[object]", value)) == 2:
            why, words = cast("list[object]", value)
            left[key] = (str(why), str(words))
        else:
            left[key] = None
    return Facts(
        found,
        fields.text(data, "codec") or "",
        fields.whole(data, "width") or 0,
        fields.whole(data, "height") or 0,
        fields.decimal(data, "rate") or 0.0,
        fields.text(data, "hdr") or "none",
        fields.decimal(data, "duration") or 0.0,
        data.get("tatami") is True,
        left,
    )


def state_of(
    facts: Facts | None,
    format_: Format,
    *,
    keeps_hdr10: bool,
    problem: str | None = None,
    searched: tuple[str, str] | None = None,
    made_here: bool = False,
) -> tuple[State, str | None]:
    """A video's state on the tree, and why when it isn't worth shrinking: from its facts first,
    then from its quality search once one has run (`searched`: why it's left alone after it)."""
    if made_here:  # shrunk here: so before the reader has read the copy, too
        return "shrunk", SHRUNK_WORDS
    if facts is None:
        if problem is not None:
            return "left", f"Tatami couldn't read it: {problem}"
        return "unknown", None
    if facts.tatami:
        return "shrunk", SHRUNK_WORDS
    reason = facts.left.get(format_)
    if reason is not None:
        return ("small" if reason[0] == "small" else "left"), reason[1]
    if facts.hdr == "hdr10" and not keeps_hdr10:
        return "left", HDR10_WORDS
    if searched is not None:
        return "left", searched[1]
    return "worth", None


def seconds(value: float) -> Fraction:
    return Fraction(value).limit_denominator(1_000_000)
