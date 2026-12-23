"""What a video file holds, read from ffprobe's report (tatami/probe.py asks for it): the container,
the picture with its frame rate, bit depth, colour and HDR, every other track with its language,
title and dispositions, the chapters, the file's own tags, and Tatami's tag when it shrank the
file before. Everything here is a plain function of that report.

The report is ffprobe's JSON (`-show_format -show_streams -show_chapters`), with the first frames
of the picture (`-show_frames`) added for an HDR video, where HDR10+ shows itself.
"""

from collections.abc import Mapping
from dataclasses import dataclass, field
from fractions import Fraction
from pathlib import PurePath
from typing import Literal

from tatami.core import fields
from tatami.core.fields import Json

TATAMI_TAG = "TATAMI"  # the tag Tatami writes into every copy it makes (an MKV's, a MOV's)
TATAMI_TOOL = "Tatami "  # how an MP4's encoding tool starts when Tatami made it

type Kind = Literal["video", "audio", "subtitle", "attachment", "data"]
type Hdr = Literal["none", "hdr10", "hlg", "dolby_vision", "hdr10plus"]

_KINDS: dict[str, Kind] = {
    "video": "video",
    "audio": "audio",
    "subtitle": "subtitle",
    "attachment": "attachment",
}
_INTERLACED_FIELDS = frozenset({"tt", "bb", "tb", "bt"})
_DOLBY_VISION = "DOVI configuration record"
_HDR10_PLUS = "HDR Dynamic Metadata SMPTE2094-40 (HDR10+)"
_MASTERING = "Mastering display metadata"
_LIGHT = "Content light level metadata"
_MATRIX = "Display Matrix"
_MASTERING_KEYS = (
    "red_x",
    "red_y",
    "green_x",
    "green_y",
    "blue_x",
    "blue_y",
    "white_point_x",
    "white_point_y",
    "min_luminance",
    "max_luminance",
)
# How ffprobe names a Dolby Vision record's metadata compression, by its number.
_COMPRESSIONS = {"none": 0, "limited": 1, "reserved": 2, "extended": 3}
# Integer PCM that FLAC holds losslessly with its bit depth kept; 8-bit and 32-bit stay PCM.
_FLAC_BITS = frozenset({16, 24})
_NOT_INTEGER_PCM = ("pcm_f", "pcm_alaw", "pcm_mulaw", "pcm_vidc", "pcm_dvd", "pcm_bluray")


@dataclass(frozen=True)
class Stream:
    """One track of a video file, in the file's order: its picture, a sound, subtitles, a font
    or a cover image, or data."""

    index: int
    kind: Kind
    codec: str
    language: str | None
    title: str | None
    dispositions: frozenset[str]  # those set: "default", "forced", "attached_pic"…
    start: Fraction | None = None  # seconds
    duration: Fraction | None = None  # seconds
    channels: int | None = None
    sample_rate: int | None = None
    bits: int | None = None  # bits a sound sample holds: 24 for 24-bit PCM
    bit_rate: int | None = None  # bits a second, when the file says
    size: int | None = None  # bytes, when the file says (MKV's statistics tags)
    filename: str | None = None  # an attachment's
    tags: Mapping[str, str] = field(default_factory=dict[str, str])
    codec_tag: str | None = None  # the container's name for its codec: "text", "gpmd", "tmcd"

    @property
    def cover(self) -> bool:
        """A picture attached to the file (an album's cover), not its video."""
        return "attached_pic" in self.dispositions

    @property
    def integer_pcm(self) -> bool:
        """Uncompressed sound FLAC holds as it is (16 or 24 bits)."""
        return (
            self.kind == "audio"
            and self.codec.startswith("pcm_")
            and not self.codec.startswith(_NOT_INTEGER_PCM)
            and self.bits in _FLAC_BITS
        )

    @property
    def float_pcm(self) -> bool:
        return self.kind == "audio" and self.codec.startswith("pcm_f")


@dataclass(frozen=True)
class Dovi:
    """A Dolby Vision configuration record, as the container holds it beside the picture: the
    profile and level, whether the picture carries its per-frame metadata (the RPU), an
    enhancement layer and a base layer, what else the base layer plays as (its compatibility:
    1 HDR10, 2 SDR, 4 HLG, 0 nothing else, as profile 5's), and how the metadata is
    compressed (0 none)."""

    major: int
    minor: int
    profile: int
    level: int
    rpu: bool
    el: bool
    bl: bool
    compatibility: int
    compression: int = 0


@dataclass(frozen=True)
class Video:
    """The picture: the first video track that isn't a cover image."""

    index: int
    codec: str
    profile: str | None
    width: int
    height: int
    frame_rate: Fraction | None  # the stream's own rate (r_frame_rate)
    average_rate: Fraction | None  # frames a second on average (avg_frame_rate)
    pixel_format: str | None
    bit_depth: int
    chroma: str  # "4:2:0", "4:2:2", "4:4:4", "gray" or "rgb"
    field_order: str | None
    interlaced: bool | None  # None: ffprobe couldn't tell; idet decides
    primaries: str | None
    transfer: str | None
    matrix: str | None
    colour_range: str | None
    dolby_vision: bool
    hdr10plus: bool
    mastering: tuple[tuple[str, float], ...] | None  # the mastering display, as ffprobe gives it
    light: tuple[int, int] | None  # content light level: its brightest, its brightest on average
    rotation: int  # degrees the display matrix turns it, as ffprobe says (0 without one)
    flipped: bool  # the display matrix mirrors it
    start: Fraction | None
    frames: int | None  # as the file says (MP4's count, MKV's statistics), or None
    time_base: Fraction | None
    bit_rate: int | None  # its own, when the file says
    dovi: Dovi | None = None  # its Dolby Vision record, when it's Dolby Vision

    @property
    def hdr(self) -> Hdr:
        if self.dolby_vision:
            return "dolby_vision"
        if self.hdr10plus:
            return "hdr10plus"
        if self.transfer == "smpte2084":
            return "hdr10"
        if self.transfer == "arib-std-b67":
            return "hlg"
        return "none"

    @property
    def rate(self) -> Fraction:
        """Frames a second, for counting: the average, else the stream's own, else film's."""
        return self.average_rate or self.frame_rate or Fraction(24000, 1001)


@dataclass(frozen=True)
class Chapter:
    start: Fraction  # seconds
    end: Fraction
    title: str | None


@dataclass(frozen=True)
class Media:
    container: str  # the file's extension, lowercase without its dot: "mkv", "mp4"…
    format_name: str  # what ffmpeg read it as: "matroska,webm"
    duration: Fraction | None  # seconds
    size: int | None  # bytes
    start: Fraction | None  # seconds: where its earliest track starts
    bit_rate: int | None
    streams: tuple[Stream, ...]  # every track, in the file's order
    video: Video | None
    pictures: int  # video tracks that aren't cover images (two: angles, or a second view)
    chapters: tuple[Chapter, ...] = ()
    tags: Mapping[str, str] = field(default_factory=dict[str, str])
    tatami: str | None = None  # Tatami's tag, when it made this file

    def of(self, kind: Kind) -> tuple[Stream, ...]:
        return tuple(stream for stream in self.streams if stream.kind == kind)

    @property
    def audio(self) -> tuple[Stream, ...]:
        return self.of("audio")

    @property
    def subtitles(self) -> tuple[Stream, ...]:
        return self.of("subtitle")

    @property
    def attachments(self) -> tuple[Stream, ...]:
        return self.of("attachment")

    @property
    def data(self) -> tuple[Stream, ...]:
        return self.of("data")

    @property
    def covers(self) -> tuple[Stream, ...]:
        return tuple(stream for stream in self.streams if stream.cover)


def container_of(path: PurePath) -> str:
    """A file's container as Tatami names it: its extension, lowercase, without the dot."""
    return path.suffix.lower().removeprefix(".")


def media_from_ffprobe(report: Json, container: str) -> Media:
    """What ffprobe's report says a file holds; `container` is its extension ("mkv")."""
    format_ = fields.mapping(report, "format")
    raw = fields.mappings(report, "streams")
    streams = tuple(_stream(each) for each in raw)
    pictures = [
        (stream, each)
        for stream, each in zip(streams, raw, strict=True)
        if stream.kind == "video" and not stream.cover
    ]
    frames = fields.mappings(report, "frames")
    return Media(
        container=container,
        format_name=fields.text(format_, "format_name") or "unknown",
        duration=fields.exact(format_, "duration"),
        size=fields.whole(format_, "size"),
        start=fields.exact(format_, "start_time"),
        bit_rate=fields.whole(format_, "bit_rate"),
        streams=streams,
        video=_video(pictures[0][1], frames) if pictures else None,
        pictures=len(pictures),
        chapters=tuple(_chapter(each) for each in fields.mappings(report, "chapters")),
        tags=_tags(format_),
        tatami=_tatami(format_),
    )


def _stream(data: Json) -> Stream:
    kind = _KINDS.get(fields.text(data, "codec_type") or "", "data")
    codec = fields.text(data, "codec_name") or "unknown"
    tags = _tags(data)
    return Stream(
        index=fields.whole(data, "index") or 0,
        kind=kind,
        codec=codec,
        language=language_of(data),
        title=tag(data, "title"),
        dispositions=frozenset(
            name for name, on in fields.mapping(data, "disposition").items() if on == 1
        ),
        start=fields.exact(data, "start_time"),
        duration=fields.exact(data, "duration") or _clock(tag(data, "DURATION")),
        channels=fields.whole(data, "channels"),
        sample_rate=fields.whole(data, "sample_rate"),
        bits=_sample_bits(data, codec) if kind == "audio" else None,
        bit_rate=fields.whole(data, "bit_rate") or _number(tag(data, "BPS")),
        size=_number(tag(data, "NUMBER_OF_BYTES")),
        filename=tag(data, "filename"),
        tags=tags,
        codec_tag=_codec_tag(data),
    )


def _codec_tag(data: Json) -> str | None:
    """ffprobe's codec_tag_string, unless it's only the tag's number ("[0][0][0][0]")."""
    found = fields.text(data, "codec_tag_string")
    return found if found and not found.startswith("[") else None


def _video(data: Json, frames: list[Json]) -> Video:
    width = fields.whole(data, "width") or 0
    height = fields.whole(data, "height") or 0
    pixels = fields.text(data, "pix_fmt")
    side = fields.mappings(data, "side_data_list")
    first = [item for frame in frames for item in fields.mappings(frame, "side_data_list")]
    mastering = _side(side, _MASTERING) or _side(first, _MASTERING)
    light = _side(side, _LIGHT) or _side(first, _LIGHT)
    matrix = _side(side, _MATRIX)
    dovi = _side(side, _DOLBY_VISION)
    return Video(
        index=fields.whole(data, "index") or 0,
        codec=fields.text(data, "codec_name") or "unknown",
        profile=fields.text(data, "profile"),
        width=width,
        height=height,
        frame_rate=_rate(fields.text(data, "r_frame_rate")),
        average_rate=_rate(fields.text(data, "avg_frame_rate")),
        pixel_format=pixels,
        bit_depth=_bit_depth(data, pixels),
        chroma=_chroma(pixels),
        field_order=fields.text(data, "field_order"),
        interlaced=_interlaced(fields.text(data, "field_order")),
        primaries=_known(fields.text(data, "color_primaries")),
        transfer=_known(fields.text(data, "color_transfer")),
        matrix=_known(fields.text(data, "color_space")),
        colour_range=_known(fields.text(data, "color_range")),
        dolby_vision=dovi is not None,
        hdr10plus=_side(first, _HDR10_PLUS) is not None,
        mastering=_mastering(mastering) if mastering is not None else None,
        light=_light(light) if light is not None else None,
        rotation=(fields.whole(matrix, "rotation") or 0) if matrix is not None else 0,
        flipped=_flipped(fields.text(matrix, "displaymatrix")) if matrix is not None else False,
        start=fields.exact(data, "start_time"),
        frames=fields.whole(data, "nb_frames") or _number(tag(data, "NUMBER_OF_FRAMES")),
        time_base=fields.exact(data, "time_base"),
        bit_rate=fields.whole(data, "bit_rate") or _number(tag(data, "BPS")),
        dovi=_dovi(dovi) if dovi is not None else None,
    )


def _dovi(data: Json) -> Dovi:
    """The Dolby Vision record ffprobe reads from the container (a field it doesn't give reads
    as 0)."""
    compression = data.get("dv_md_compression")
    return Dovi(
        major=fields.whole(data, "dv_version_major") or 0,
        minor=fields.whole(data, "dv_version_minor") or 0,
        profile=fields.whole(data, "dv_profile") or 0,
        level=fields.whole(data, "dv_level") or 0,
        rpu=fields.whole(data, "rpu_present_flag") == 1,
        el=fields.whole(data, "el_present_flag") == 1,
        bl=fields.whole(data, "bl_present_flag") == 1,
        compatibility=fields.whole(data, "dv_bl_signal_compatibility_id") or 0,
        compression=(
            _COMPRESSIONS.get(compression, 0)
            if isinstance(compression, str)
            else fields.whole(data, "dv_md_compression") or 0
        ),
    )


def _chapter(data: Json) -> Chapter:
    return Chapter(
        start=fields.exact(data, "start_time") or Fraction(0),
        end=fields.exact(data, "end_time") or Fraction(0),
        title=tag(data, "title"),
    )


def _side(items: list[Json], kind: str) -> Json | None:
    return next((item for item in items if fields.text(item, "side_data_type") == kind), None)


def _mastering(data: Json) -> tuple[tuple[str, float], ...]:
    """The mastering display's primaries, white point and luminance, as numbers: HEVC writes
    them in 50000ths and 10000ths, AV1 in 65536ths, so the same display reads a shade apart."""
    values: list[tuple[str, float]] = []
    for key in _MASTERING_KEYS:
        value = fields.exact(data, key)
        values.append((key, float(value) if value is not None else -1.0))
    return tuple(values)


def _light(data: Json) -> tuple[int, int]:
    return (fields.whole(data, "max_content") or 0, fields.whole(data, "max_average") or 0)


def _flipped(matrix: str | None) -> bool:
    """Whether a display matrix mirrors the picture: its turn and scale have a negative
    determinant. ffprobe writes the matrix as three rows of numbers after an offset."""
    if not matrix:
        return False
    numbers: list[int] = []
    for line in matrix.strip().splitlines():
        _, _, row = line.partition(":")
        numbers += [int(each) for each in row.split() if each.lstrip("-").isdigit()]
    if len(numbers) < 5:
        return False
    a, b, _, c, d = numbers[:5]
    return a * d - b * c < 0


def _bit_depth(data: Json, pixels: str | None) -> int:
    if pixels:
        for depth in (16, 14, 12, 10, 9):
            if f"p{depth}" in pixels:
                return depth
    raw = fields.whole(data, "bits_per_raw_sample")
    return raw if raw and raw > 0 else 8


def _chroma(pixels: str | None) -> str:
    """How finely a pixel format keeps colour: 4:2:0 (most video), 4:2:2, 4:4:4, grey or RGB."""
    name = pixels or ""
    if name.startswith(("gray", "ya")):
        return "gray"
    if name.startswith(("gbr", "rgb", "bgr", "argb", "abgr", "0rgb", "x2rgb", "x2bgr")):
        return "rgb"
    if name.startswith(("yuv422", "yuvj422", "nv16", "nv20", "p210", "p216", "y210", "uyvy")):
        return "4:2:2"
    if name.startswith(("yuv444", "yuvj444", "yuva444", "nv24", "nv42", "p410", "p416", "vuya")):
        return "4:4:4"
    if name.startswith(("yuv411", "yuvj411", "uyyvyy411")):
        return "4:1:1"
    return "4:2:0"


def _interlaced(field_order: str | None) -> bool | None:
    if field_order == "progressive":
        return False
    if field_order in _INTERLACED_FIELDS:
        return True
    return None


def _sample_bits(data: Json, codec: str) -> int | None:
    """Bits a sound sample holds: PCM's from its name (pcm_s24le is 24, kept in 32), else what
    ffprobe says."""
    if codec.startswith("pcm_"):
        digits = "".join(char for char in codec.removeprefix("pcm_")[:3] if char.isdigit())
        if digits:
            return int(digits)
    raw = fields.whole(data, "bits_per_raw_sample") or fields.whole(data, "bits_per_sample")
    return raw if raw and raw > 0 else None


def _rate(value: str | None) -> Fraction | None:
    """ffprobe's "24000/1001"; None for "0/0" and anything unreadable."""
    if not value:
        return None
    top, _, bottom = value.partition("/")
    try:
        ratio = Fraction(int(top), int(bottom or 1))
    except ValueError, ZeroDivisionError:
        return None
    return ratio if ratio > 0 else None


def _known(value: str | None) -> str | None:
    return None if value in (None, "unknown", "reserved") else value


def _clock(value: str | None) -> Fraction | None:
    """MKV's DURATION tag ("00:23:40.125000000") in seconds."""
    if not value:
        return None
    parts = value.split(":")
    if len(parts) != 3:
        return None
    try:
        hours, minutes = int(parts[0]), int(parts[1])
        seconds = Fraction(parts[2])
    except ValueError, ZeroDivisionError:
        return None
    return hours * 3600 + minutes * 60 + seconds


def _number(value: str | None) -> int | None:
    return int(value) if value and value.isdigit() else None


def _tags(data: Json) -> dict[str, str]:
    return {
        key: value for key, value in fields.mapping(data, "tags").items() if isinstance(value, str)
    }


def tag(data: Json, name: str) -> str | None:
    """One of a stream's or the file's tags, in any case ("language", "title")."""
    for key, value in fields.mapping(data, "tags").items():
        if key.casefold() == name.casefold() and isinstance(value, str):
            return value
    return None


def _tatami(format_: Json) -> str | None:
    """Tatami's tag: its own (MKV, MOV), or an MP4's encoding tool when Tatami wrote it."""
    own = tag(format_, TATAMI_TAG)
    if own is not None:
        return own
    tool = tag(format_, "encoder")
    return tool if tool is not None and tool.startswith(TATAMI_TOOL) else None


def language_of(data: Json) -> str | None:
    """A stream's language as its tag says ("jpn"), or None when it doesn't say."""
    language = tag(data, "language")
    return None if language in (None, "und") else language
