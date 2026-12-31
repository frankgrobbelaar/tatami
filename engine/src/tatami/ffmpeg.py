"""Running ffmpeg and ffprobe: without a console window, with nothing on their input (the engine's
own input is the app's), at below-normal priority unless the owner turns that off (so the PC stays
quick while Tatami works), reading their progress and their error output as they go so neither
ever blocks, and stopping them when asked: a stop kills the program at once.
"""

import logging
import sqlite3
import subprocess
import threading
from collections import deque
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import IO

from tatami import preferences
from tatami.core.progress import Tick, Ticks
from tatami.tools import Tools

log = logging.getLogger(__name__)

NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)
BELOW_NORMAL = getattr(subprocess, "BELOW_NORMAL_PRIORITY_CLASS", 0)
# Asked for by name when low priority is off: Windows would otherwise give ffmpeg Tatami's
# own class whenever that is below normal.
NORMAL = getattr(subprocess, "NORMAL_PRIORITY_CLASS", 0)
_SAID_LINES = 200  # of what a program writes to its error output, the last kept
# ffmpeg's lines that say only that something stopped, not why.
_PLUMBING = (
    "Error while opening encoder",
    "Error initializing output stream",
    "Error opening output file",
    "Could not open encoder",
    "Could not write header",
    "Error sending frames",
    "Task finished",
    "Terminating thread",
    "Error submitting a packet",
    "Error muxing a packet",
    "Nothing was written",
    "Conversion failed",
    "read_timestamp failed",  # the NUT reader's, as it opens a piece: nothing's wrong
)
_POLL = 0.2  # seconds between looks at whether to stop


class Stopped(Exception):  # noqa: N818 - not an error: asked to stop
    """Asked to stop: the program was ended, and whatever it was making is unfinished."""


class FfmpegError(Exception):
    """ffmpeg or ffprobe couldn't do it. The message is in plain words; `said` is its own."""

    def __init__(self, message: str, said: Sequence[str] = ()) -> None:
        super().__init__(message)
        self.said = list(said)


@dataclass(frozen=True)
class Programs:
    """ffmpeg and ffprobe, as commands (tests stand in for them), whether they run at
    below-normal priority, and the tools that carry an HDR video's extra layer over, once
    they're here: dovi_tool (Dolby Vision's) and hdr10plus_tool (HDR10+'s)."""

    ffmpeg: Sequence[str]
    ffprobe: Sequence[str]
    low: bool = True
    dovi: Sequence[str] | None = None
    hdr10plus: Sequence[str] | None = None

    @classmethod
    def found(cls, toolbox: Tools, *, low: bool = True) -> Programs | None:
        """Tatami's own ffmpeg and ffprobe, once downloaded (or TATAMI_FFMPEG_DIR's), with
        dovi_tool and hdr10plus_tool when they're here too."""
        ffmpeg, ffprobe = toolbox.path("ffmpeg"), toolbox.path("ffprobe")
        if ffmpeg is None or ffprobe is None:
            return None
        dovi, hdr10plus = toolbox.path("dovi_tool"), toolbox.path("hdr10plus_tool")
        return cls(
            (str(ffmpeg),),
            (str(ffprobe),),
            low,
            (str(dovi),) if dovi is not None else None,
            (str(hdr10plus),) if hdr10plus is not None else None,
        )

    @classmethod
    def as_chosen(cls, toolbox: Tools, conn: sqlite3.Connection) -> Programs | None:
        """`found`, at the priority Settings > Shrinking chose: below normal unless turned off."""
        return cls.found(toolbox, low=preferences.low_priority(conn))

    @property
    def flags(self) -> int:
        return NO_WINDOW | (BELOW_NORMAL if self.low else NORMAL)


@dataclass(frozen=True)
class Ran:
    """A program that ran to its end: its code, its last progress, and its error output."""

    code: int
    last: Tick | None
    said: list[str]
    out: str  # its standard output, when progress wasn't read from it
    data: bytes = b""  # and as it came: a sound's samples, say


def run(
    programs: Programs,
    command: Sequence[str],
    *,
    progress: Callable[[Tick], None] | None = None,
    stop: Callable[[], bool] = lambda: False,
    cwd: Path | None = None,
    timeout: float | None = None,
) -> Ran:
    """Runs `command` to its end. With `progress`, its standard output is read as ffmpeg's
    progress (`-progress pipe:1`) and each report passed on; without, it's kept as text. Raises
    Stopped when `stop` says so (before it starts, then a few times a second; the program is
    killed), and FfmpegError when it can't start or runs past `timeout` seconds."""
    if stop():
        raise Stopped  # asked while the last program ended: this one doesn't start
    try:
        process = subprocess.Popen(  # noqa: S603 - Tatami's own ffmpeg, never a shell
            list(command),
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            cwd=cwd,
            creationflags=programs.flags,
        )
    except OSError as error:
        raise FfmpegError(f"ffmpeg couldn't start: {error}") from error
    said = _Lines(process.stderr)
    out = _Output(process.stdout, progress)
    waited = 0.0
    try:
        while True:
            try:
                process.wait(timeout=_POLL)
                break
            except subprocess.TimeoutExpired:
                waited += _POLL
            if stop():
                raise Stopped
            if timeout is not None and waited > timeout:
                raise FfmpegError("ffmpeg took too long, so Tatami stopped it.", said.lines())
    finally:
        if process.poll() is None:
            process.kill()
            process.wait()
    out.join()
    return Ran(process.returncode, out.last, said.lines(), out.text(), out.data())


def run_checked(
    programs: Programs,
    command: Sequence[str],
    what: str,
    *,
    progress: Callable[[Tick], None] | None = None,
    stop: Callable[[], bool] = lambda: False,
    cwd: Path | None = None,
    timeout: float | None = None,
) -> Ran:
    """`run`, raising FfmpegError when the program ends with an error: "`what` failed: …"."""
    ran = run(programs, command, progress=progress, stop=stop, cwd=cwd, timeout=timeout)
    if ran.code != 0:
        raise FfmpegError(f"{what} failed: {last_words(ran.said, ran.code)}", ran.said)
    return ran


def run_decoding(
    programs: Programs,
    command: Callable[[Sequence[str]], Sequence[str]],
    what: str,
    decode: Sequence[str],
    *,
    progress: Callable[[Tick], None] | None = None,
    stop: Callable[[], bool] = lambda: False,
    cwd: Path | None = None,
) -> Ran:
    """`run_checked` with `command` built to decode as `decode` says (the graphics card), and
    once more decoding on the processor should that fail: a card that can't decode the original,
    or runs out of memory, doesn't stop the work."""
    try:
        return run_checked(programs, command(decode), what, progress=progress, stop=stop, cwd=cwd)
    except FfmpegError as error:
        if not decode:
            raise
        log.warning("%s failed with the card decoding, so again on the processor: %s", what, error)
    return run_checked(programs, command(()), what, progress=progress, stop=stop, cwd=cwd)


def last_words(said: Sequence[str], code: int) -> str:
    """What ffmpeg said last that tells why, or that it stopped when that's all it said, or its
    code."""
    lines = _plain(said)
    if not lines:
        return f"it stopped with code {code}."
    return _sentence((_telling(lines) or lines)[-1])


def first_words(said: Sequence[str]) -> str | None:
    """What ffmpeg said first that tells why, as an encoder that doesn't start does."""
    telling = _telling(_plain(said))
    return _sentence(telling[0]) if telling else None


def _plain(said: Sequence[str]) -> list[str]:
    """ffmpeg's lines without their "[hevc_nvenc @ 0x…]" in front."""
    lines = [
        line.split("] ", 1)[1] if line.startswith("[") and "] " in line else line for line in said
    ]
    return [line.strip() for line in lines if line.strip()]


def _telling(lines: Sequence[str]) -> list[str]:
    return [line for line in lines if not line.startswith(_PLUMBING)]


def _sentence(line: str) -> str:
    return line if line.endswith("!") else line.rstrip(".") + "."


class _Lines:
    """A program's error output, read as it goes: its last lines."""

    def __init__(self, stream: IO[bytes] | None) -> None:
        self._lines: deque[str] = deque(maxlen=_SAID_LINES)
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


class _Output:
    """A program's standard output: ffmpeg's progress, passed on as it comes, or text."""

    def __init__(self, stream: IO[bytes] | None, progress: Callable[[Tick], None] | None) -> None:
        self._progress = progress
        self._ticks = Ticks()
        self.last: Tick | None = None
        self._chunks: list[bytes] = []
        self._thread = threading.Thread(target=self._read, args=(stream,), daemon=True)
        self._thread.start()

    def _read(self, stream: IO[bytes] | None) -> None:
        if stream is None:
            return
        if self._progress is None:
            for chunk in iter(lambda: stream.read(65536), b""):
                self._chunks.append(chunk)
            return
        for raw in stream:
            tick = self._ticks.feed(raw.decode("ascii", "replace"))
            if tick is None:
                continue
            self.last = tick
            try:
                self._progress(tick)
            except Exception:  # a listener's fault must not stop the reading
                log.exception("A progress listener failed")

    def join(self) -> None:
        self._thread.join(timeout=10)

    def text(self) -> str:
        return self.data().decode("utf-8", "replace")

    def data(self) -> bytes:
        return b"".join(self._chunks)
