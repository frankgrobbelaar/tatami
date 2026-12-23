"""Dolby Vision and HDR10+: the extra layer some HDR videos carry beside their picture, metadata for
every frame that tells a TV how to show each scene. A re-encode alone would lose it, so Tatami
carries it over (docs/stack/dolby-vision.md): it takes the layer out of the original once, with
quietvoid's tools (dovi_tool for Dolby Vision's RPUs, hdr10plus_tool for HDR10+'s metadata), and
once the new picture is made, puts it into every frame of it. The tools work on a picture without
times (raw HEVC), so Tatami then writes the picture with each frame's own time and the container's
Dolby Vision record (tatami/core/matroska.py), and the copy is put together from that.

What each video's layers are, the record its copy carries, the tools' commands and what they say
back are here. Pure: tatami/layers.py runs them.
"""

import json
import re
from collections.abc import Sequence
from dataclasses import dataclass, replace
from pathlib import PurePath
from typing import cast

from tatami.core.media import Dovi, Media

RPU = "rpu.bin"  # the original's Dolby Vision metadata, frame by frame, in its work folder
HDR10PLUS = "hdr10plus.json"  # the original's HDR10+ metadata, frame by frame
TO_81 = 2  # dovi_tool's mode that makes a profile 7 RPU profile 8.1's
# The profiles Tatami carries over: 5 (a picture in Dolby's own colour), 7 (a disc's, whose
# enhancement layer is dropped when it's the minimal kind) and 8 (on HDR10, SDR or HLG).
PROFILES = frozenset({5, 7, 8})
HDR10_BASE = 1  # a profile 8 record's compatibility when its base layer is HDR10
# Containers whose copy can't hold Dolby Vision's record: ffmpeg writes none in a transport
# stream, nor in a MOV (its dvcC and dvvC boxes only in the MP4 family's own files).
NO_RECORD = frozenset({"ts", "m2ts", "mts", "mov"})
# What says the record's kind to a container: profiles to 7 (dvcC), 8 to 10 (dvvC).
RECORD_KINDS = ((7, b"dvcC"), (10, b"dvvC"))
# HDR10+'s metadata for one frame, as hdr10plus_tool writes it: what a copy must carry the same.
# (Its scenes are worked out again from the metadata whenever it's read, so aren't compared.)
_FRAME_KEYS = (
    "BezierCurveData",
    "LuminanceParameters",
    "NumberOfWindows",
    "TargetedSystemDisplayMaximumLuminance",
)


@dataclass(frozen=True)
class Layers:
    """The extra layers a video's copy carries over."""

    dovi: Dovi | None  # the record the copy holds: the original's, or profile 8.1's from 7
    mode: int | None  # dovi_tool's mode for the RPU: TO_81 from profile 7, else None (as it is)
    hdr10plus: bool

    @property
    def words(self) -> str:
        """ "Dolby Vision", "HDR10+" or "Dolby Vision and HDR10+"."""
        names = [
            name
            for name, held in (("Dolby Vision", self.dovi is not None), ("HDR10+", self.hdr10plus))
            if held
        ]
        return " and ".join(names)


def layers_of(media: Media) -> Layers | None:
    """The layers a video's copy must carry, or None for a video with neither. A profile 7
    video's copy is profile 8.1: the disc's base layer is HDR10, and its enhancement layer can't
    be made again."""
    video = media.video
    if video is None or not (video.dolby_vision or video.hdr10plus):
        return None
    dovi = video.dovi if video.dolby_vision else None
    mode = None
    if dovi is not None and dovi.profile == 7:
        dovi = replace(dovi, profile=8, el=False, compatibility=HDR10_BASE)
        mode = TO_81
    return Layers(dovi, mode, video.hdr10plus)


def record(dovi: Dovi) -> bytes:
    """The record as a container holds it (MP4's dvcC or dvvC box, Matroska's block addition
    mapping): Dolby's 24 bytes."""
    flags = (dovi.profile & 0x7F) << 9 | (dovi.level & 0x3F) << 3
    flags |= dovi.rpu << 2 | dovi.el << 1 | dovi.bl
    compatibility = (dovi.compatibility & 0x0F) << 4 | (dovi.compression & 0x03) << 2
    head = bytes([dovi.major, dovi.minor]) + flags.to_bytes(2, "big") + bytes([compatibility])
    return head + bytes(19)  # the rest reserved


def record_kind(dovi: Dovi) -> bytes:
    """Which record a container names it: dvcC for profiles to 7, dvvC for 8 to 10."""
    return next((kind for most, kind in RECORD_KINDS if dovi.profile <= most), b"dvvC")


def picture_tag(layers: Layers | None) -> str:
    """The MP4 family's name for the copy's HEVC: hvc1 (what Apple's players and TVs expect), or
    dvh1 for a profile 5 picture, which plays only as Dolby Vision."""
    if layers is not None and layers.dovi is not None and layers.dovi.profile == 5:
        return "dvh1"
    return "hvc1"


# The tools' commands. Each takes the program as Programs holds it, a command.


def feed(ffmpeg: Sequence[str], source: PurePath, picture: int) -> list[str]:
    """ffmpeg passing the original's picture to the tools as it is (nothing decoded): its HEVC
    stream with start codes (Annex B, which is what they read), on standard output."""
    return [
        *ffmpeg,
        *("-nostdin", "-v", "error", "-i", str(source), "-map", f"0:{picture}"),
        *("-c:v", "copy", "-bsf:v", "hevc_mp4toannexb", "-f", "hevc", "-"),
    ]


def first_frame_feed(ffmpeg: Sequence[str], source: PurePath, picture: int) -> list[str]:
    """`feed`, for the first frame only: enough to say what kind of Dolby Vision it is."""
    command = feed(ffmpeg, source, picture)
    return [*command[:-3], "-frames:v", "1", *command[-3:]]


def take_rpu(dovi: Sequence[str], out: PurePath, mode: int | None) -> list[str]:
    """dovi_tool reading the picture from standard input, writing its RPUs to `out`."""
    converting = ["-m", str(mode)] if mode is not None else []
    return [*dovi, *converting, "extract-rpu", "-", "-o", str(out)]


def take_hdr10plus(tool: Sequence[str], out: PurePath) -> list[str]:
    """hdr10plus_tool reading the picture from standard input, writing its metadata to `out`."""
    return [*tool, "extract", "-", "-o", str(out)]


def summary(dovi: Sequence[str], rpu: PurePath) -> list[str]:
    return [*dovi, "info", "--summary", "-i", str(rpu)]


def joined_picture(ffmpeg: Sequence[str], joined: PurePath, out: PurePath) -> list[str]:
    """ffmpeg joining the pieces (the concat list `joined`) into one raw HEVC picture, its
    parameter sets before every keyframe: the encoders keep them apart in a piece (its codec
    data), and the tools need them in the picture."""
    return [
        *ffmpeg,
        *("-nostdin", "-v", "error", "-y", "-f", "concat", "-safe", "0", "-i", str(joined)),
        *("-map", "0:v:0", "-c", "copy"),
        *("-bsf:v", "hevc_mp4toannexb,dump_extra=freq=keyframe", "-f", "hevc", str(out)),
    ]


def joined_times(ffprobe: Sequence[str], joined: PurePath) -> list[str]:
    """ffprobe listing the joined pieces' frames as they're stored (decode order): each one's
    time and whether it's a keyframe, after the picture's time base."""
    return [
        *ffprobe,
        *("-v", "error", "-f", "concat", "-safe", "0", "-i", str(joined)),
        *("-select_streams", "v:0", "-show_entries", "stream=time_base:packet=pts,flags"),
        *("-of", "json"),
    ]


def put_rpu(dovi: Sequence[str], picture: PurePath, rpu: PurePath, out: PurePath) -> list[str]:
    return [*dovi, "inject-rpu", "-i", str(picture), "--rpu-in", str(rpu), "-o", str(out)]


def put_hdr10plus(
    tool: Sequence[str], picture: PurePath, metadata: PurePath, out: PurePath
) -> list[str]:
    return [*tool, "inject", "-i", str(picture), "-j", str(metadata), "-o", str(out)]


def frames_of(ffprobe: Sequence[str], picture: PurePath) -> list[str]:
    """ffprobe splitting a raw HEVC picture into its frames: each one's size and place."""
    return [
        *ffprobe,
        *("-v", "error", "-f", "hevc", "-i", str(picture)),
        *("-show_entries", "packet=size,pos", "-of", "csv=p=0"),
    ]


# What they say back.


@dataclass(frozen=True)
class Summary:
    """dovi_tool's summary of an RPU file."""

    frames: int
    profile: int
    full: bool  # a profile 7 enhancement layer that's full (FEL), not minimal (MEL)


def summary_of(text: str) -> Summary | None:
    """dovi_tool's summary ("Frames: 144", "Profile: 7 (FEL)"), or None when it isn't one."""
    frames = re.search(r"Frames:\s*(\d+)", text)
    profile = re.search(r"Profile:\s*(\d+)([^\n]*)", text)
    if frames is None or profile is None:
        return None
    return Summary(int(frames.group(1)), int(profile.group(1)), "FEL" in profile.group(2))


@dataclass(frozen=True)
class Stored:
    """The joined pieces' frames, as stored: their time base, and each one's time and whether
    it's a keyframe."""

    numerator: int
    denominator: int
    times: tuple[int, ...]
    keys: tuple[bool, ...]


def stored_of(text: str) -> Stored | None:
    """ffprobe's JSON from `joined_times`, or None when it can't be read."""
    try:
        found: object = json.loads(text)
    except ValueError:
        return None
    if not isinstance(found, dict):
        return None
    report = cast("dict[str, object]", found)
    streams = report.get("streams")
    packets = report.get("packets")
    if not isinstance(streams, list) or not streams or not isinstance(packets, list):
        return None
    base = cast("dict[str, object]", cast("list[object]", streams)[0]).get("time_base")
    if not isinstance(base, str) or "/" not in base:
        return None
    top, _, bottom = base.partition("/")
    times: list[int] = []
    keys: list[bool] = []
    for packet in cast("list[object]", packets):
        if not isinstance(packet, dict):
            return None
        entry = cast("dict[str, object]", packet)
        pts, flags = entry.get("pts"), entry.get("flags")
        if not isinstance(pts, int) or not isinstance(flags, str):
            return None
        times.append(pts)
        keys.append(flags.startswith("K"))
    if not top.isdigit() or not bottom.isdigit() or int(bottom) == 0:
        return None
    return Stored(int(top), int(bottom), tuple(times), tuple(keys))


def spans_of(text: str) -> list[tuple[int, int]] | None:
    """Each frame's place and size from `frames_of`'s lines ("size,pos"), checked to follow one
    another from the file's start; None when they don't."""
    spans: list[tuple[int, int]] = []
    end = 0
    for line in text.splitlines():
        parts = line.strip().split(",")
        if len(parts) < 2 or not parts[0].isdigit() or not parts[1].isdigit():
            continue
        size, place = int(parts[0]), int(parts[1])
        if place != end:
            return None
        spans.append((place, size))
        end = place + size
    return spans


def hdr10plus_frames(text: str) -> list[dict[str, object]] | None:
    """HDR10+'s metadata for each frame, from hdr10plus_tool's JSON, or None."""
    try:
        found: object = json.loads(text)
    except ValueError:
        return None
    if not isinstance(found, dict):
        return None
    scenes = cast("dict[str, object]", found).get("SceneInfo")
    if not isinstance(scenes, list):
        return None
    frames: list[dict[str, object]] = []
    for scene in cast("list[object]", scenes):
        if not isinstance(scene, dict):
            return None
        each = cast("dict[str, object]", scene)
        frames.append({key: each.get(key) for key in _FRAME_KEYS})
    return frames
