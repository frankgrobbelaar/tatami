"""Carrying a Dolby Vision or HDR10+ video's extra layer into its copy, as tatami/core/layers.py
says: taking it out of the original once, into the video's work folder, where it stays till the
copy is in place (so a stop carries on without taking it out again); putting it into the new
picture once the pieces are made, and writing that picture with each frame's time
(tatami/core/matroska.py) for the copy to be put together from; and checking that the copy kept
it on every frame. The tools run as ffmpeg does (tatami/ffmpeg.py): without a window, at the
priority the owner chose, stopped at once when asked.
"""

import contextlib
import logging
import subprocess
import threading
from collections import deque
from collections.abc import Callable, Sequence
from fractions import Fraction
from pathlib import Path
from typing import IO

from tatami.core import layers as carried
from tatami.core import matroska
from tatami.core.layers import HDR10PLUS, RPU, Layers
from tatami.core.media import Media
from tatami.ffmpeg import FfmpegError, Programs, Stopped, last_words, run

log = logging.getLogger(__name__)

PICTURE = "picture.mkv"  # the new picture with its layer in, timed, in the work folder
_RAW = "picture.hevc"  # the joined pieces as a raw picture, before the layers go in
_FIRST = "first.bin"  # the first frame's RPU, to tell a profile 7 video's kind
_COPY_RPU = "copy-rpu.bin"  # what the checks find in the copy
_COPY_HDR10PLUS = "copy-hdr10plus.json"
_CHUNK = 1 << 20
_SAID = 40  # lines of a tool's error output kept, for its last words
_POLL = 0.2  # seconds between looks at whether to stop
_EVERY_FRAMES = 500  # frames written between looks at whether to stop


class LayerError(FfmpegError):
    """A tool couldn't do its part: the message in plain words, `said` its own last lines."""


def missing(programs: Programs, layers: Layers) -> str | None:
    """The tool a video's layers need that isn't here yet, by name, or None."""
    if layers.dovi is not None and programs.dovi is None:
        return "dovi_tool"
    if layers.hdr10plus and programs.hdr10plus is None:
        return "hdr10plus_tool"
    return None


def full_enhancement(
    programs: Programs, path: Path, media: Media, work: Path, stop: Callable[[], bool]
) -> bool | None:
    """Whether a profile 7 original's enhancement layer is the full kind (FEL), which a copy
    would lose, from its first frame's RPU; None when dovi_tool couldn't tell."""
    video = media.video
    if video is None or programs.dovi is None:
        return None
    work.mkdir(parents=True, exist_ok=True)
    first = work / _FIRST
    try:
        _pipe(
            programs,
            carried.first_frame_feed(programs.ffmpeg, path, video.index),
            [carried.take_rpu(programs.dovi, first, None)],
            "Reading its Dolby Vision",
            stop,
        )
        ran = run(programs, carried.summary(programs.dovi, first), stop=stop)
    except LayerError as error:
        log.warning("Couldn't tell %s's Dolby Vision kind: %s", path.name, error)
        return None
    finally:
        first.unlink(missing_ok=True)
    found = carried.summary_of(ran.out)
    return found.full if found is not None else None


def take_out(
    programs: Programs,
    path: Path,
    media: Media,
    layers: Layers,
    work: Path,
    stop: Callable[[], bool],
) -> None:
    """The original's layers, into its work folder, unless they're there already: its RPUs (a
    profile 7 video's made profile 8.1's) and its HDR10+ metadata, in one reading of it."""
    video = media.video
    assert video is not None  # noqa: S101 - nothing without a picture has layers
    readers: list[list[str]] = []
    made: list[tuple[Path, Path]] = []  # each tool's file as it writes it, and its name once whole
    if layers.dovi is not None and not (work / RPU).is_file():
        assert programs.dovi is not None  # noqa: S101 - missing() said it's here
        part = work / f"{RPU}.part"
        readers.append(carried.take_rpu(programs.dovi, part, layers.mode))
        made.append((part, work / RPU))
    if layers.hdr10plus and not (work / HDR10PLUS).is_file():
        assert programs.hdr10plus is not None  # noqa: S101 - as above
        part = work / f"{HDR10PLUS}.part"
        readers.append(carried.take_hdr10plus(programs.hdr10plus, part))
        made.append((part, work / HDR10PLUS))
    if not readers:
        return
    work.mkdir(parents=True, exist_ok=True)
    try:
        _pipe(
            programs,
            carried.feed(programs.ffmpeg, path, video.index),
            readers,
            f"Taking out its {layers.words}",
            stop,
        )
        for part, whole in made:
            part.replace(whole)
    finally:
        for part, _ in made:
            part.unlink(missing_ok=True)


def frames_problem(
    programs: Programs, layers: Layers, work: Path, frames: int, stop: Callable[[], bool]
) -> str | None:
    """What's wrong with the layers taken out, in plain words: Dolby Vision's or HDR10+'s
    metadata for another number of frames than the picture has. None when they match."""
    if layers.dovi is not None and programs.dovi is not None:
        ran = run(programs, carried.summary(programs.dovi, work / RPU), stop=stop)
        found = carried.summary_of(ran.out)
        if found is None:
            raise LayerError(
                f"dovi_tool couldn't read its Dolby Vision metadata: {_words(ran.said, ran.code)}"
            )
        if found.frames != frames:
            return (
                f"Its Dolby Vision metadata is for {found.frames:,} frames, not the picture's "
                f"{frames:,}, so a copy couldn't keep it frame by frame."
            )
    if layers.hdr10plus:
        metadata = carried.hdr10plus_frames((work / HDR10PLUS).read_text(encoding="utf-8"))
        if metadata is None:
            raise LayerError("hdr10plus_tool's HDR10+ metadata couldn't be read.")
        if len(metadata) != frames:
            return (
                f"Its HDR10+ metadata is for {len(metadata):,} frames, not the picture's "
                f"{frames:,}, so a copy couldn't keep it frame by frame."
            )
    return None


def put_in(
    programs: Programs,
    layers: Layers,
    media: Media,
    work: Path,
    joined: Path,
    frames: int,
    stop: Callable[[], bool],
) -> Path:
    """The new picture with the layers in every frame, timed as the pieces (the concat list
    `joined`) time them: the work folder's PICTURE, which the copy is put together from."""
    video = media.video
    assert video is not None  # noqa: S101 - as above
    raw = work / _RAW
    try:
        _ran(programs, carried.joined_picture(programs.ffmpeg, joined, raw), "Joining it", stop)
        ran = run(programs, carried.joined_times(programs.ffprobe, joined), stop=stop)
        stored = carried.stored_of(ran.out)
        if stored is None or len(stored.times) != frames:
            raise LayerError(
                f"The joined picture's frames couldn't be read: {_words(ran.said, ran.code)}"
            )
        if layers.dovi is not None:
            assert programs.dovi is not None  # noqa: S101 - missing() said it's here
            raw = _turn(
                programs, raw, work / "picture-dovi.hevc", "Putting its Dolby Vision in", stop,
                lambda into: carried.put_rpu(programs.dovi or (), raw, work / RPU, into),
            )  # fmt: skip
        if layers.hdr10plus:
            assert programs.hdr10plus is not None  # noqa: S101 - as above
            raw = _turn(
                programs, raw, work / "picture-hdr10plus.hevc", "Putting its HDR10+ in", stop,
                lambda into: carried.put_hdr10plus(
                    programs.hdr10plus or (), raw, work / HDR10PLUS, into
                ),
            )  # fmt: skip
        ran = run(programs, carried.frames_of(programs.ffprobe, raw), stop=stop)
        spans = carried.spans_of(ran.out)
        if spans is None or len(spans) != frames:
            raise LayerError(
                "The picture with its layer in came out with "
                f"{len(spans) if spans is not None else 'unreadable'} frames, not {frames:,}."
            )
        picture = work / PICTURE
        _write(raw, spans, stored, video.width, video.height, layers, picture, stop)
        return picture
    finally:
        for each in work.glob("picture*.hevc"):
            each.unlink(missing_ok=True)


def kept(
    programs: Programs,
    copy: Path,
    picture: int,
    layers: Layers,
    work: Path,
    stop: Callable[[], bool],
) -> list[str]:
    """What the copy didn't keep of the layers, in plain words: each frame's Dolby Vision
    metadata as it went in, and the original's HDR10+ metadata. Empty when it kept them."""
    if (tool := missing(programs, layers)) is not None:
        return [f"{tool} isn't here to check the copy's {layers.words}."]
    readers: list[list[str]] = []
    if layers.dovi is not None and programs.dovi is not None:
        readers.append(carried.take_rpu(programs.dovi, work / _COPY_RPU, None))
    if layers.hdr10plus and programs.hdr10plus is not None:
        readers.append(carried.take_hdr10plus(programs.hdr10plus, work / _COPY_HDR10PLUS))
    problems: list[str] = []
    try:
        _pipe(
            programs,
            carried.feed(programs.ffmpeg, copy, picture),
            readers,
            "Reading the copy's layer",
            stop,
        )
        if layers.dovi is not None and not _same_file(work / _COPY_RPU, work / RPU):
            problems.append("The copy doesn't keep its Dolby Vision on every frame.")
        if layers.hdr10plus:
            before = carried.hdr10plus_frames((work / HDR10PLUS).read_text(encoding="utf-8"))
            after = carried.hdr10plus_frames((work / _COPY_HDR10PLUS).read_text(encoding="utf-8"))
            if before is None or after != before:
                problems.append("The copy doesn't keep its HDR10+ on every frame.")
    except LayerError as error:
        problems.append(f"The copy's {layers.words} couldn't be read: {error}")
    finally:
        (work / _COPY_RPU).unlink(missing_ok=True)
        (work / _COPY_HDR10PLUS).unlink(missing_ok=True)
    return problems


def _turn(
    programs: Programs,
    raw: Path,
    into: Path,
    what: str,
    stop: Callable[[], bool],
    command: Callable[[Path], list[str]],
) -> Path:
    """The raw picture with one layer put in by a tool, as a new file; the old one is let go."""
    _ran(programs, command(into), what, stop)
    raw.unlink(missing_ok=True)
    return into


def _write(
    raw: Path,
    spans: Sequence[tuple[int, int]],
    stored: carried.Stored,
    width: int,
    height: int,
    layers: Layers,
    picture: Path,
    stop: Callable[[], bool],
) -> None:
    """The timed picture: each frame of `raw`, in order, at its time in the pieces."""
    base = Fraction(stored.numerator, stored.denominator)
    part = picture.with_name(f"{picture.name}.part")
    try:
        with raw.open("rb") as source, part.open("wb") as out:
            for number, ((_, size), time, key) in enumerate(
                zip(spans, stored.times, stored.keys, strict=True)
            ):
                data = source.read(size)
                if number == 0:
                    out.write(
                        matroska.header(width, height, matroska.parameter_sets(data), layers.dovi)
                    )
                out.write(matroska.frame(matroska.nanoseconds(time, base), data, key=key))
                if number % _EVERY_FRAMES == 0 and stop():
                    raise Stopped
        part.replace(picture)
    finally:
        part.unlink(missing_ok=True)


def _same_file(one: Path, other: Path) -> bool:
    try:
        if one.stat().st_size != other.stat().st_size:
            return False
        with one.open("rb") as first, other.open("rb") as second:
            while chunk := first.read(_CHUNK):
                if chunk != second.read(len(chunk)):
                    return False
    except OSError:
        return False
    return True


def _ran(programs: Programs, command: Sequence[str], what: str, stop: Callable[[], bool]) -> None:
    ran = run(programs, command, stop=stop)
    if ran.code != 0:
        raise LayerError(f"{what} failed: {_words(ran.said, ran.code)}", ran.said)


def _words(said: Sequence[str], code: int) -> str:
    return last_words(said, code)


def _pipe(
    programs: Programs,
    feeder: Sequence[str],
    readers: Sequence[Sequence[str]],
    what: str,
    stop: Callable[[], bool],
) -> None:
    """ffmpeg's output (`feeder`) passed to each tool in `readers` on its standard input, as it
    comes: one reading of the file for them all. Raises Stopped when asked to stop (every
    program killed), LayerError when one fails."""
    if stop():
        raise Stopped
    started: list[subprocess.Popen[bytes]] = []
    said: list[_Said] = []
    try:
        feed = _start(programs, feeder, reads=False)
        started.append(feed)
        said.append(_Said(feed.stderr))
        tools: list[subprocess.Popen[bytes]] = []
        for reader in readers:
            tool = _start(programs, reader, reads=True)
            started.append(tool)
            tools.append(tool)
            said.append(_Said(tool.stderr))
        assert feed.stdout is not None  # noqa: S101 - asked for above
        open_tools = list(tools)
        while chunk := feed.stdout.read(_CHUNK):
            if stop():
                raise Stopped
            for tool in list(open_tools):
                try:
                    assert tool.stdin is not None  # noqa: S101 - asked for above
                    tool.stdin.write(chunk)
                except OSError:  # it ended early: its code says why
                    open_tools.remove(tool)
        for tool in tools:
            with contextlib.suppress(OSError):
                if tool.stdin is not None:
                    tool.stdin.close()
        for process in started:
            while True:
                try:
                    process.wait(timeout=_POLL)
                    break
                except subprocess.TimeoutExpired:
                    if stop():
                        raise Stopped from None
        for process, lines in zip(started, said, strict=True):
            if process.returncode != 0:
                words = lines.lines()
                raise LayerError(f"{what} failed: {_words(words, process.returncode)}", words)
    except OSError as error:
        raise LayerError(f"{what} failed: {error}") from error
    finally:
        for process in started:
            if process.poll() is None:
                process.kill()
                process.wait()


def _start(programs: Programs, command: Sequence[str], *, reads: bool) -> subprocess.Popen[bytes]:
    """A program of the pipe: the feed (its output read) or a tool (its input written)."""
    return subprocess.Popen(  # noqa: S603 - Tatami's own downloads, never a shell
        list(command),
        stdin=subprocess.PIPE if reads else subprocess.DEVNULL,
        stdout=subprocess.DEVNULL if reads else subprocess.PIPE,
        stderr=subprocess.PIPE,
        creationflags=programs.flags,
    )


class _Said:
    """A program's error output, read as it goes so it never blocks: its last lines."""

    def __init__(self, stream: IO[bytes] | None) -> None:
        self._lines: deque[str] = deque(maxlen=_SAID)
        self._thread = threading.Thread(target=self._read, args=(stream,), daemon=True)
        self._thread.start()

    def _read(self, stream: IO[bytes] | None) -> None:
        if stream is None:
            return
        for raw in stream:
            text = raw.decode("utf-8", "replace").strip()
            if text:
                self._lines.append(text)

    def lines(self) -> list[str]:
        self._thread.join(timeout=5)
        return list(self._lines)
