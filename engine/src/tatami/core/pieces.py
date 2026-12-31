"""Shrinking in pieces: a video's new picture is made a few minutes at a time, each piece a file of
its own, so a stop, a crash or the night's end loses one piece at most, and the next run carries
on from the next. Then the pieces are joined and muxed with everything else the original holds.
The ffmpeg commands are built here; tatami/shrink.py runs them. Pure.

Every frame keeps its exact time, constant frame rate or variable:
- A piece begins at one of the original's keyframes, about every 3 minutes, and holds the frames
  whose times fall between it and the next piece's keyframe (`plan_pieces`), counted from the
  packet list by presentation time, so open GOPs (frames shown before the keyframe they follow)
  land in the piece they're shown in.
- ffmpeg seeks to halfway between the piece's first frame and the frame shown before it and reads
  to halfway past its last, keeping the file's own times (`-copyts`), its time base
  (`-enc_time_base demux`) and every frame as it comes (`-fps_mode passthrough`).
- Pieces are NUT files, which keep any time base exactly (MKV would round to a millisecond), and
  every time in them is moved 10 seconds on, so an encoder's B-frames never need a time before
  zero (a muxer would shift such a piece).
- The concat demuxer joins them, each with its own first time (`inpoint`) and its exact length
  (`duration`), and the final mux puts the joined picture back at the original's first time.
"""

from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from fractions import Fraction
from pathlib import PurePath

from tatami.core.decide import FLAC_CONTAINERS
from tatami.core.encode import Encoder
from tatami.core.languages import written
from tatami.core.layers import Layers, picture_tag
from tatami.core.media import TATAMI_TAG, Media, Stream, Video

PIECE_SECONDS = 180  # about how long a piece lasts
LAST_SHARE = Fraction(1, 3)  # a last piece shorter than this share of one joins the one before
OFFSET = 10  # seconds every piece's times are moved on, so no B-frame's needs to be negative
QUIET_INPUT = ("-nostdin",)  # ffmpeg never reads the engine's own input (docs/stack/ffmpeg.md)
# Muxers by container, as ffmpeg names them.
MUXERS: dict[str, str] = {
    "mkv": "matroska",
    "mp4": "mp4",
    "m4v": "mp4",
    "mov": "mov",
    "ts": "mpegts",
    "m2ts": "mpegts",
    "mts": "mpegts",
    "webm": "webm",
}
MP4_FAMILY = frozenset({"mp4", "m4v", "mov"})
_TRANSPORT = frozenset({"ts", "m2ts", "mts"})
UNTAGGED = _TRANSPORT  # containers with nowhere for Tatami's tag
# Tags of a track that describe its bytes as they were (mkvmerge's statistics, an encoder's
# name), not true of a new picture or of PCM made FLAC.
_STALE = frozenset(
    {
        "bps",
        "duration",
        "number_of_frames",
        "number_of_bytes",
        "_statistics_writing_app",
        "_statistics_writing_date_utc",
        "_statistics_tags",
        "encoder",
    }
)


@dataclass(frozen=True)
class Frames:
    """The picture's frames as its packets list them: each one's presentation time (in order,
    in `time_base` units) and which are keyframes."""

    time_base: Fraction
    times: tuple[int, ...]
    keys: tuple[int, ...]
    end: int  # where the last frame ends

    @property
    def count(self) -> int:
        return len(self.times)

    @property
    def variable(self) -> bool:
        """Whether the frame rate varies: a gap between frames differs from the usual one by
        more than a tick and a half and 5% (a 1/1000 time base rounds 29.97's to 33 and 34)."""
        gaps = sorted(b - a for a, b in zip(self.times, self.times[1:], strict=False))
        if not gaps:
            return False
        usual = gaps[len(gaps) // 2]
        slack = max(1.5, usual * 0.05)
        return gaps[0] < usual - slack or gaps[-1] > usual + slack


@dataclass(frozen=True)
class Keeping:
    """What a copy keeps of its original's tracks (tatami/core/keeping.py decides): the tracks it
    carries, in order; the languages Whisper named that the copy writes, by track; the marks a
    track carries anew (the default moved to it); and what's left out."""

    tracks: tuple[Stream, ...]
    named: Mapping[int, str] = field(default_factory=dict[int, str])
    marks: Mapping[int, frozenset[str]] = field(default_factory=dict[int, frozenset[str]])
    left_out: tuple[Stream, ...] = ()
    every_sound: bool = False  # none of its sound was in a chosen language, so all of it is kept
    heard: Mapping[int, str] = field(default_factory=dict[int, str])  # Whisper's, kept or not

    @property
    def changed(self) -> bool:
        """Whether the copy differs from one keeping every track as it is."""
        return bool(self.left_out or self.named or self.marks)

    def marks_of(self, stream: Stream) -> frozenset[str]:
        """The marks a kept track carries in the copy."""
        return self.marks.get(stream.index, stream.dispositions)

    @property
    def signature(self) -> str | None:
        """What sets this copy's tracks apart, in a line (None: every track as it is): a copy
        checked with other tracks is put together and checked again."""
        if not self.changed:
            return None
        named = ",".join(f"{index}={code}" for index, code in sorted(self.named.items()))
        marks = ",".join(f"{index}={'+'.join(sorted(each))}" for index, each in self.marks.items())
        tracks = ",".join(str(each.index) for each in self.tracks)
        return f"{tracks}|{named}|{marks}"


@dataclass(frozen=True)
class Piece:
    number: int  # from 0
    first: int  # its first frame's time, in the picture's time base
    frames: int
    seek: Fraction  # seconds after the file's start to seek to
    span: Fraction | None  # seconds to read from there; None reads to the end
    duration: Fraction  # seconds it lasts: to the next piece's first frame, or the end


def frames_from_packets(rows: Iterable[str], time_base: Fraction) -> Frames:
    """The frames from ffprobe's packet list (`pts,duration,flags` lines, one a packet). Packets
    marked to be discarded (an MP4's edit list hides them) aren't shown, so aren't frames."""
    found: list[tuple[int, int, bool]] = []
    for row in rows:
        parts = row.strip().split(",")
        if len(parts) < 3 or not parts[0].lstrip("-").isdigit():
            continue
        flags = parts[2]
        if "D" in flags:
            continue
        duration = int(parts[1]) if parts[1].isdigit() else 0
        found.append((int(parts[0]), duration, flags.startswith("K")))
    found.sort()
    times = tuple(time for time, _, _ in found)
    keys = tuple(time for time, _, key in found if key)
    end = found[-1][0] + found[-1][1] if found else 0
    return Frames(time_base, times, keys, end)


def plan_pieces(
    frames: Frames, file_start: Fraction, every: float = PIECE_SECONDS
) -> tuple[Piece, ...]:
    """The pieces a picture is made in: one starting at its first frame, then one at each
    keyframe at least `every` seconds on from the last piece's start; a last piece shorter than
    a third of that joins the one before. `file_start` is the file's own start in seconds
    (ffmpeg seeks from there)."""
    times = frames.times
    if not times:
        return ()
    base = frames.time_base
    starts = [times[0]]
    for key in frames.keys:
        if key > starts[-1] and (key - starts[-1]) * base >= every:
            starts.append(key)
    end = max(frames.end, times[-1])
    if len(starts) > 1 and (end - starts[-1]) * base < every * LAST_SHARE:
        starts.pop()
    pieces: list[Piece] = []
    index = 0  # the first frame of the piece being planned
    for number, first in enumerate(starts):
        following = starts[number + 1] if number + 1 < len(starts) else None
        stop = len(times) if following is None else _index_of(times, following)
        before = times[index - 1] if index > 0 else None
        seek = (Fraction(before + first, 2) * base - file_start) if before is not None else None
        seek = max(seek, Fraction(0)) if seek is not None else Fraction(0)
        span = None
        if following is not None:
            span = Fraction(times[stop - 1] + following, 2) * base - file_start - seek
        duration = ((following if following is not None else end) - first) * base
        pieces.append(Piece(number, first, stop - index, seek, span, duration))
        index = stop
    return tuple(pieces)


def _index_of(times: Sequence[int], time: int) -> int:
    """Where `time` is among the sorted frame times (the first at or after it)."""
    low, high = 0, len(times)
    while low < high:
        middle = (low + high) // 2
        if times[middle] < time:
            low = middle + 1
        else:
            high = middle
    return low


def piece_command(
    ffmpeg: Sequence[str],
    source: PurePath,
    video: int,
    piece: Piece,
    picture: Sequence[str],
    out: PurePath,
    *,
    decode: Sequence[str] = (),
) -> list[str]:
    """ffmpeg making one piece: the frames of `piece` from the original's stream `video`, made
    by `picture` (tatami/core/encode.py's options), with their times kept, into a NUT file.
    `decode` asks for the graphics card's decoder (`-hwaccel cuda`). Progress goes to standard
    output as ffmpeg's key=value lines."""
    span = ["-t", _seconds(piece.span)] if piece.span is not None else []
    return [
        *ffmpeg,
        *QUIET_INPUT,
        *("-v", "error", "-y", "-copyts", "-noautorotate", *decode),
        *("-ss", _seconds(piece.seek), *span, "-i", str(source)),
        *("-map", f"0:{video}", "-an", "-sn", "-dn", "-frames:v", str(piece.frames)),
        *("-fps_mode", "passthrough", "-enc_time_base:v", "demux"),
        *("-output_ts_offset", str(OFFSET), *picture),
        *("-map_metadata", "-1", "-progress", "pipe:1", "-nostats", "-f", "nut", str(out)),
    ]


def concat_list(pieces: Sequence[Piece], names: Sequence[str], time_base: Fraction) -> str:
    """The concat demuxer's list joining the pieces' files (`names`, beside it), each from its
    first frame's time and for its exact length, so the joined picture's times run on from the
    first frame's without a gap or overlap."""
    lines = ["ffconcat version 1.0"]
    for piece, name in zip(pieces, names, strict=True):
        start = piece.first * time_base + OFFSET
        lines += [
            f"file '{name}'",
            f"inpoint {_seconds(start)}",
            f"duration {_seconds(piece.duration)}",
        ]
    return "\n".join(lines) + "\n"


def mux_command(
    ffmpeg: Sequence[str],
    joined: PurePath,
    source: PurePath,
    media: Media,
    encoder: Encoder,
    out: PurePath,
    *,
    first: Fraction,
    tag: str,
    keeping: Keeping | None = None,
    layers: Layers | None = None,
    ending: float | None = None,
) -> list[str]:
    """ffmpeg muxing the copy: the joined picture (`joined`, the concat list, or with `layers`,
    the picture with its Dolby Vision or HDR10+ in, timed: tatami/core/matroska.py), put back at
    the original's first frame's time (`first`, seconds), with every other track of the original
    in its place and order, its tags, dispositions and chapters, all copied, but integer PCM made
    FLAC where the container holds it. The copy is in the original's container, tagged as
    Tatami's. `keeping` says which tracks it carries when not all ("Only these languages"), the
    languages Whisper named that it writes and the default moved. A trial (tatami/trial.py) reads
    only the original's last `ending` seconds."""
    video = media.video
    if video is None:
        raise ValueError("It has no picture to mux.")
    container = media.container
    flac = container in FLAC_CONTAINERS
    carried = list(keeping.tracks) if keeping is not None else carried_tracks(media)
    picture = ["-i", str(joined)] if layers is not None else _joined(joined)
    command = [
        *ffmpeg,
        *QUIET_INPUT,
        *("-v", "error", "-y", "-copyts"),
        *_turn(video.rotation, flipped=video.flipped),
        *("-itsoffset", _seconds(first), *picture),
        *(("-sseof", f"-{ending:g}") if ending is not None else ()),
        *("-i", str(source)),
    ]
    for stream in carried:
        command += ["-map", "0:0" if stream.index == video.index else f"1:{stream.index}"]
    command += ["-c", "copy", "-map_metadata", "1", "-map_chapters", "1"]
    for place, stream in enumerate(carried):
        # every track's tags from the original's track (naming one turns off ffmpeg's own
        # copying for all of them)
        command += [f"-map_metadata:s:{place}", f"1:s:{stream.index}"]
        if stream.index == video.index:
            command += [f"-disposition:{place}", "+".join(sorted(stream.dispositions)) or "0"]
            command += _forget(stream, place)
            if encoder.format == "hevc" and container in MP4_FAMILY:
                command += [f"-tag:{place}", picture_tag(layers)]  # what players expect
        elif flac and stream.integer_pcm:
            command += [f"-c:{place}", "flac", *_forget(stream, place)]
        if keeping is not None and stream.index in keeping.marks:
            command += [f"-disposition:{place}", "+".join(sorted(keeping.marks[stream.index]))]
        if keeping is not None and stream.index in keeping.named:
            spoken = written(keeping.named[stream.index], container)
            command += [f"-metadata:s:{place}", f"language={spoken}"]
    command += [*_tagged(container, tag), *_container_options(container, video)]
    if container in MP4_FAMILY:
        command += _strictness(carried, layers)
    return [*command, "-f", MUXERS[container], str(out)]


def _strictness(carried: Sequence[Stream], layers: Layers | None) -> list[str]:
    """What ffmpeg writes into an MP4 only when asked to go past the standard: Dolby TrueHD,
    which it calls experimental there, and Dolby Vision's record."""
    if any(stream.codec == "truehd" for stream in carried):
        return ["-strict", "experimental"]
    if layers is not None and layers.dovi is not None:
        return ["-strict", "unofficial"]
    return []


def _joined(joined: PurePath) -> list[str]:
    """The concat list joining the pieces, as an input."""
    return ["-f", "concat", "-safe", "0", "-i", str(joined)]


def _tagged(container: str, tag: str) -> list[str]:
    """Tatami's tag, where each container keeps it: MKV's own TATAMI tag; an MP4's encoding
    tool (©too, read back as its encoder: QuickTime's mdta keys would hold a TATAMI tag, but
    ffmpeg then drops the MP4's cover and its iTunes-style title, which Windows reads); a MOV's
    mdta keys (`use_metadata_tags`), its title kept as QuickTime's own. A transport stream has
    nowhere for it: Tatami's journal knows its copies (tatami/swap.py)."""
    if container in ("mp4", "m4v"):
        return ["-metadata", f"encoding_tool={tag}"]
    if container == "mov":
        return ["-movflags", "+use_metadata_tags", "-metadata", f"{TATAMI_TAG}={tag}"]
    if container in _TRANSPORT:
        return []
    return ["-metadata", f"{TATAMI_TAG}={tag}"]


def carried_tracks(media: Media) -> list[Stream]:
    """The original's tracks a copy carries, in order: every one but an MP4's or a MOV's
    chapter track, which ffmpeg lists as a data track (bin_data) and the muxer writes anew
    from the chapters."""
    return [stream for stream in media.streams if not chapter_track(media, stream)]


def chapter_track(media: Media, stream: Stream) -> bool:
    """An MP4's or MOV's chapter track: a text track the muxer writes anew from the chapters
    (ffprobe calls it bin_data, as it does a camera's GPS and other data, which are kept)."""
    return (
        media.container in MP4_FAMILY
        and stream.kind == "data"
        and stream.codec == "bin_data"
        and stream.codec_tag == "text"
    )


def _container_options(container: str, video: Video) -> list[str]:
    options: list[str] = []
    if container in MP4_FAMILY:
        base = video.time_base
        if base is not None and base.numerator == 1:
            options += ["-video_track_timescale", str(base.denominator)]
    if container in _TRANSPORT:
        options += ["-muxdelay", "0"]  # its times as they were: the muxer would add 1.4 s
    if container in ("m2ts", "mts"):
        options += ["-mpegts_m2ts_mode", "1"]
    if container == "mkv":
        options += ["-default_mode", "passthrough"]
    return options


def _turn(rotation: int, *, flipped: bool) -> list[str]:
    """The original's display matrix, set on the joined picture: NUT pieces don't carry it."""
    if not rotation and not flipped:
        return []
    turn = ["-display_rotation:v:0", str(rotation)]
    return [*turn, "-display_hflip:v:0"] if flipped else turn


def _forget(stream: Stream, place: int) -> list[str]:
    """Options taking a track's stale tags away (its old size and bit rate, its encoder)."""
    return [
        option
        for key in stream.tags
        if key.split("-")[0].casefold() in _STALE
        for option in (f"-metadata:s:{place}", f"{key}=")
    ]


def _seconds(value: Fraction | None) -> str:
    """Seconds as ffmpeg takes them, to the microsecond it keeps."""
    return f"{float(value or 0):.6f}"
