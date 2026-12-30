"""Checking what this PC can do for Tatami, and timing it (tatami/hardware.py keeps what's found,
tatami/core/hardware.py decides from it). From Kura's (kura/pc_check.py).

Every encoder Tatami knows (NVENC, AMF and Quick Sync for HEVC and AV1, and SVT-AV1 on the
processor) is tried on a made-up picture for a moment, the best card's own maker's first, and
each that starts is kept; then each that started makes a second of an HDR10 picture, to see
whether it keeps HDR10's details (an encoder that doesn't leaves HDR10 videos alone). Testing the
PC, Setup's last step or Settings > This PC, times them too: each encoder making 1080p, a 1080p
HEVC decode as the checks decode, and VMAF scoring 1080p as the search scores, each for at most
half a minute (a slow PC's speed is what it managed by then), unless a job has the card (then it
only checks).

As the engine starts it checks again when this PC hasn't been checked or its cards or their
drivers have changed; new cards are timed anew, and the speeds measured on the old ones are
forgotten.
"""

import logging
import os
import subprocess
import tempfile
import threading
import time
from collections.abc import Callable, Sequence
from contextlib import closing
from dataclasses import dataclass, replace
from datetime import datetime
from pathlib import Path
from typing import Literal

from tatami import db, hardware, speeds
from tatami.config import DataPaths
from tatami.core.encode import ENCODERS, picture_options
from tatami.core.hardware import Card, Checked, Tried, best_card, trying_order
from tatami.ffmpeg import Programs
from tatami.hardware import UNKNOWN, Facts

log = logging.getLogger(__name__)

type Step = Literal["encoders", "timing"]

_TIMEOUT = 30  # seconds a try gets, and a timing at most
_TRY = 24  # frames a try of an encoder makes
_TIMED = 480  # frames a timing makes, when it has the time: twenty seconds of video
_CLIP = 240  # frames of the 1080p clip the decode and VMAF are timed on
_HDR10_FRAMES = 12
# HDR10's details, as a made-up HDR10 picture carries them (SVT-AV1's own notation).
_MASTERING = "G(0.265,0.69)B(0.15,0.06)R(0.68,0.32)WP(0.3127,0.329)L(1000,0.0001)"
_LIGHT = "1000,400"
# HDR10's colour, stamped on the frames: ffmpeg's encoders take a picture's colour from its frames,
# and a made-up picture's have none.
HDR10_FRAMES = (
    "format=yuv420p10le,"
    "setparams=color_primaries=bt2020:color_trc=smpte2084:colorspace=bt2020nc:range=tv"
)
# ffmpeg's lines that say only that something stopped, not why.
_PLUMBING = (
    "Error while opening encoder",
    "Error initializing output stream",
    "Could not open encoder",
    "Error sending frames",
    "Task finished",
    "Terminating thread",
    "Nothing was written",
    "Conversion failed",
)


@dataclass(frozen=True)
class Checking:
    """A check of this PC under way: its step, how many of the step's parts are done, of how
    many, and whether it times them."""

    step: Step
    done: int
    total: int
    timing: bool


def check(
    programs: Programs,
    card: Card | None,
    now: datetime,
    *,
    timing: bool,
    told: Callable[[Checking], None] = lambda _: None,
) -> Checked:
    """What this PC can do: each encoder that starts and whether it keeps HDR10's details; with
    `timing`, how fast each goes, and how fast a decode and VMAF go."""
    order = trying_order(card)
    tried: list[Tried] = []
    with tempfile.TemporaryDirectory(prefix="tatami-pc-") as folder:
        work = Path(folder)
        sample = _hdr10_sample(programs, work)
        for number, name in enumerate(order):
            told(Checking("encoders", number, len(order), timing))
            problem = _try(programs, _try_command(programs, name))
            hdr10 = None
            if problem is None and sample is not None:
                hdr10 = _keeps_hdr10(programs, name, sample, work)
            tried.append(Tried(name, problem is None, problem, hdr10, None))
        if not timing:
            found = Checked(now.isoformat(), tuple(tried))
        else:
            found = _timed(programs, now, tried, work, told)
    log.info(
        "Checked this PC: %s",
        ", ".join(
            f"{each.name} {'works' if each.works else 'no'}"
            + (f" ({each.fps:.0f} fps)" if each.fps else "")
            for each in found.tried
        ),
    )
    return found


def _timed(
    programs: Programs,
    now: datetime,
    tried: list[Tried],
    work: Path,
    told: Callable[[Checking], None],
) -> Checked:
    """Times each encoder that started, then a decode and VMAF on a clip the first made."""
    working = [each for each in tried if each.works]
    total = len(working) + 2
    timed: dict[str, float | None] = {}
    for number, each in enumerate(working):
        told(Checking("timing", number, total, True))
        timed[each.name] = _fps(programs, _time_command(programs, each.name))
    told(Checking("timing", len(working), total, True))
    clip = _clip(programs, working, work)
    decode = vmaf = None
    if clip is not None:
        decode = _fps(
            programs,
            [
                *programs.ffmpeg,
                *("-nostdin", "-v", "error", "-stats_period", "0.1", "-hwaccel", "auto"),
                *("-i", str(clip), "-map", "0:v:0"),
                *("-progress", "pipe:1", "-nostats", "-f", "null", "-"),
            ],
        )
        told(Checking("timing", len(working) + 1, total, True))
        vmaf = _fps(programs, _vmaf_command(programs, clip))
    return Checked(
        now.isoformat(),
        tuple(replace(each, fps=timed.get(each.name)) for each in tried),
        decode,
        vmaf,
        now.isoformat(),
    )


class PcCheck:
    """The engine's look at this PC: checked as the engine starts when it needs to be, and tested
    on asking, one at a time, in the background."""

    def __init__(
        self,
        paths: DataPaths,
        programs: Callable[[], Programs | None],
        *,
        now: Callable[[], datetime],
        busy: Callable[[], bool] = lambda: False,
        after: Callable[[], None] = lambda: None,
        looking: Callable[[], Facts | None] = hardware.look,
    ) -> None:
        """`busy` says whether a job has the card (a test then only checks, as timings would
        be off); `after` hears that a check is over; `looking` asks Windows what the PC has
        (None when it doesn't answer)."""
        self._paths = paths
        self._programs = programs
        self._now = now
        self._busy = busy
        self._after = after
        self._look = looking
        self._lock = threading.Lock()
        self._thread: threading.Thread | None = None
        self._running = False  # a look, check or test under way, from asking to its end
        self._checking: Checking | None = None
        self._facts: Facts | None = None
        self._again = False  # a test asked for while something ran: it follows

    def facts(self) -> Facts:
        """What this PC has: as last looked at, or as kept from the last check."""
        with self._lock:
            if self._facts is not None:
                return self._facts
        with closing(db.connect(self._paths.database)) as conn:
            kept, _ = hardware.stored(conn)
        return kept or self._looked()

    def checking(self) -> Checking | None:
        """The check under way, from the moment it's asked for, or None."""
        with self._lock:
            return self._checking

    def refresh(self) -> None:
        """In the background: looks at this PC, and checks it when it hasn't been checked or its
        cards or their drivers have changed (timing it too when the cards did)."""
        programs = self._programs()
        if programs is None:
            return  # checked once Tatami has ffmpeg: Setup's last step
        with self._lock:
            if not self._running:
                self._launch(lambda: self._refresh(programs), timing=False)

    def test(self) -> bool:
        """Checks and times this PC in the background; asked while a check is under way, right
        after it. False when Tatami has no ffmpeg yet."""
        programs = self._programs()
        if programs is None:
            return False
        with self._lock:
            if self._running:
                self._again = True
            else:
                self._launch(lambda: self._run(programs, None, timing=True), timing=True)
        return True

    def wait(self, timeout: float | None = None) -> None:
        """Till the check under way is over (tests)."""
        thread = self._thread
        if thread is not None:
            thread.join(timeout)

    def _launch(self, work: Callable[[], None], *, timing: bool) -> None:
        """Starts `work` on its own thread. Call with the lock held."""
        self._running = True
        self._checking = Checking("encoders", 0, len(ENCODERS), timing)
        self._thread = threading.Thread(target=work, name="pc-check", daemon=True)
        self._thread.start()

    def _ended(self) -> bool:
        """Whether the work is over, unless a test was asked for meanwhile: then it's next."""
        with self._lock:
            if self._again:
                self._again = False
                self._checking = Checking("encoders", 0, len(ENCODERS), True)
                return False
            self._running = False
            self._checking = None
        return True

    def _looked(self) -> Facts:
        """What this PC has, as Windows says now; as last known when Windows doesn't answer."""
        found = self._look()
        with self._lock:
            if found is not None:
                self._facts = found
            known = self._facts
        if known is not None:
            return known
        with closing(db.connect(self._paths.database)) as conn:
            kept, _ = hardware.stored(conn)
        return kept or UNKNOWN

    def _refresh(self, programs: Programs) -> None:
        try:
            facts = self._looked()
            with closing(db.connect(self._paths.database)) as conn:
                kept, checked = hardware.stored(conn)
                moved = kept is not None and _worked_on(kept.cards) != _worked_on(facts.cards)
                fresh = checked is not None and kept is not None and kept.cards == facts.cards
                if moved:
                    speeds.forget(conn)
        except Exception:
            log.exception("Looking at this PC hit a problem")
            facts, fresh, moved = UNKNOWN, True, False
        if not fresh:
            self._run(programs, facts, timing=moved)
        elif self._ended():
            self._after()
        else:
            self._run(programs, None, timing=True)  # a test asked for while it looked

    def _run(self, programs: Programs, facts: Facts | None, *, timing: bool) -> None:
        while True:
            try:
                facts = facts or self._looked()
                timed = timing and not self._busy()
                found = check(
                    programs, best_card(facts.cards), self._now(), timing=timed, told=self._told
                )
                with closing(db.connect(self._paths.database)) as conn:
                    kept_facts, kept = hardware.stored(conn)
                    same = kept_facts is not None and _worked_on(kept_facts.cards) == (
                        _worked_on(facts.cards)
                    )
                    if not timed and kept is not None and same:
                        found = with_times(found, kept)  # a check keeps the last test's times
                    hardware.keep(conn, facts, found)
            except Exception:
                log.exception("Checking this PC hit a problem")
            if self._ended():
                self._after()
                return
            facts, timing = None, True  # the test asked for meanwhile, looking afresh

    def _told(self, checking: Checking) -> None:
        with self._lock:
            self._checking = checking


def with_times(found: Checked, kept: Checked) -> Checked:
    """A check without timings, with the times the last test found for what still works."""
    tried = tuple(
        replace(each, fps=old.fps) if each.works and (old := kept.get(each.name)) else each
        for each in found.tried
    )
    return replace(
        found,
        tried=tried,
        decode_fps=kept.decode_fps,
        vmaf_fps=kept.vmaf_fps,
        timed_at=kept.timed_at,
    )


def _worked_on(cards: Sequence[Card]) -> tuple[str, int | None] | None:
    """The card Tatami works on, without its driver: while it's the same one, a new driver or
    another card beside it keeps its times and the speeds learnt on it."""
    card = best_card(cards)
    return (card.name, card.memory) if card is not None else None


def _picture(size: str) -> tuple[str, ...]:
    """A made-up moving picture of `size` ("1280x720"), so no video is needed."""
    return ("-f", "lavfi", "-i", f"testsrc2=size={size}:rate=24")


def _options(name: str) -> list[str]:
    encoder = ENCODERS[name]
    return picture_options(encoder, encoder.starts["same"])


def _try_command(programs: Programs, name: str) -> list[str]:
    return [
        *programs.ffmpeg,
        *("-nostdin", "-v", "error", *_picture("1280x720"), "-frames:v", str(_TRY)),
        *_options(name),
        *("-f", "null", "-"),
    ]


def _time_command(programs: Programs, name: str) -> list[str]:
    return [
        *programs.ffmpeg,
        *("-nostdin", "-v", "error", "-stats_period", "0.1", *_picture("1920x1080")),
        *("-frames:v", str(_TIMED), *_options(name)),
        *("-progress", "pipe:1", "-nostats", "-f", "null", "-"),
    ]


def _vmaf_command(programs: Programs, clip: Path) -> list[str]:
    """VMAF scoring the clip against itself, as the search scores: the cost is the same."""
    threads = os.cpu_count() or 4
    graph = (
        "[0:v]format=yuv420p10le,setpts=N/TB[a];[1:v]format=yuv420p10le,setpts=N/TB[b];"
        f"[a][b]libvmaf=model=version=vmaf_v0.6.1:n_subsample=5:n_threads={threads}"
    )
    return [
        *programs.ffmpeg,
        *("-nostdin", "-v", "error", "-stats_period", "0.1", "-i", str(clip), "-i", str(clip)),
        *("-filter_complex", graph, "-progress", "pipe:1", "-nostats", "-f", "null", "-"),
    ]


def _clip(programs: Programs, working: Sequence[Tried], work: Path) -> Path | None:
    """A 1080p clip made by the first HEVC encoder that works (else the first that does), for
    timing a decode and VMAF."""
    if not working:
        return None
    first = next((each for each in working if ENCODERS[each.name].format == "hevc"), working[0])
    clip = work / "clip.mkv"
    command = [
        *programs.ffmpeg,
        *("-nostdin", "-v", "error", "-y", *_picture("1920x1080"), "-frames:v", str(_CLIP)),
        *_options(first.name),
        str(clip),
    ]
    return clip if _try(programs, command) is None and clip.exists() else None


def _hdr10_sample(programs: Programs, work: Path) -> Path | None:
    """A second of a made-up HDR10 picture, its mastering display and light levels in it, made
    with SVT-AV1 (None when that can't be done here: HDR10 videos are then left alone)."""
    sample = work / "hdr10.mkv"
    command = [
        *programs.ffmpeg,
        *("-nostdin", "-v", "error", "-y", *_picture("640x360"), "-frames:v", str(_HDR10_FRAMES)),
        *("-vf", HDR10_FRAMES, "-c:v", "libsvtav1", "-preset", "12", "-crf", "40"),
        *("-svtav1-params", f"mastering-display={_MASTERING}:content-light={_LIGHT}"),
        str(sample),
    ]
    said = _try(programs, command)
    if said is not None:
        log.info("Couldn't make an HDR10 picture to try the encoders on: %s", said)
        return None
    return sample if _has_hdr10(programs, sample) else None


def _keeps_hdr10(programs: Programs, name: str, sample: Path, work: Path) -> bool:
    """Whether an encoder keeps HDR10's details: it makes the sample again, as Tatami makes a
    piece, and its first frame is read for them."""
    made = work / f"hdr10-{name}.mkv"
    command = [
        *programs.ffmpeg,
        *("-nostdin", "-v", "error", "-y", "-i", str(sample), "-map", "0:v:0"),
        *_options(name),
        str(made),
    ]
    if _try(programs, command) is not None:
        return False
    return _has_hdr10(programs, made)


def _has_hdr10(programs: Programs, path: Path) -> bool:
    """Whether a video's first frame is HDR10: BT.2020's colours and PQ, with a mastering
    display and light levels."""
    command = [
        *programs.ffprobe,
        *("-v", "error", "-select_streams", "v:0", "-read_intervals", "%+#1", "-show_frames"),
        *("-show_entries", "frame=color_primaries,color_transfer,side_data_list"),
        *("-of", "json", str(path)),
    ]
    try:
        result = subprocess.run(  # noqa: S603 - Tatami's own ffprobe, no shell
            command,
            stdin=subprocess.DEVNULL,
            capture_output=True,
            timeout=_TIMEOUT,
            creationflags=programs.flags,
            check=False,
        )
    except OSError, subprocess.TimeoutExpired:
        return False
    said = result.stdout.decode("utf-8", "replace")
    return all(
        words in said
        for words in (
            '"color_primaries": "bt2020"',
            '"color_transfer": "smpte2084"',
            "Mastering display metadata",
            "Content light level metadata",
        )
    )


def _try(programs: Programs, command: Sequence[str]) -> str | None:
    """Runs a short ffmpeg: None when it worked, else what it said that tells why."""
    try:
        process = subprocess.Popen(  # noqa: S603 - Tatami's own ffmpeg, no shell
            command,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.PIPE,
            creationflags=programs.flags,
        )
    except OSError as error:
        return f"It couldn't start: {error}."
    try:
        _, err = process.communicate(timeout=_TIMEOUT)
    except subprocess.TimeoutExpired:
        process.kill()
        process.communicate()
        return "It took too long to start."
    if process.returncode == 0:
        return None
    return why(err.decode("utf-8", "replace")) or f"It stopped with code {process.returncode}."


def why(said: str) -> str | None:
    """ffmpeg's line that says why, without its "[hevc_nvenc @ 0x…]" in front."""
    for line in said.splitlines():
        text = line.split("] ", 1)[1] if line.startswith("[") and "] " in line else line
        text = text.strip()
        if text and not any(text.startswith(each) for each in _PLUMBING):
            return text.rstrip(".") + "."
    return None


def _fps(programs: Programs, command: Sequence[str]) -> float | None:
    """Frames a second, from ffmpeg's own progress, so starting it doesn't count, for at most
    _TIMEOUT seconds (a slow PC's is what it managed by then). None when it couldn't be timed."""
    try:
        process = subprocess.Popen(  # noqa: S603 - Tatami's own ffmpeg, no shell
            command,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            creationflags=programs.flags,
        )
    except OSError:
        return None
    seen: list[tuple[float, int]] = []

    def read() -> None:
        assert process.stdout is not None  # noqa: S101 - asked for above
        for raw in process.stdout:
            line = raw.decode("ascii", "replace").strip()
            if line.startswith("frame="):
                try:
                    seen.append((time.monotonic(), int(line[6:])))
                except ValueError:
                    continue

    reader = threading.Thread(target=read, name="pc-check-progress", daemon=True)
    reader.start()
    try:
        process.wait(timeout=_TIMEOUT)
    except subprocess.TimeoutExpired:
        process.kill()  # a slow PC: its speed so far
        process.wait()
    reader.join(5)
    return pace(seen)


def pace(seen: Sequence[tuple[float, int]]) -> float | None:
    """Frames a second from ffmpeg's progress (when, frames done), from the first frames made
    on: so starting ffmpeg and its encoder doesn't count. None without two reports apart."""
    started = [(moment, frames) for moment, frames in seen if frames > 0]
    if len(started) < 2:
        return None
    (began, first), (ended, last) = started[0], started[-1]
    if ended <= began or last <= first:
        return None
    return (last - first) / (ended - began)
