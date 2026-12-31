"""The command line's shrinking commands (tatami/cli.py registers them): reading a video, measuring
it, shrinking it, putting its original back and checking this PC, each as the app's jobs do,
with the same records. Ctrl+C stops a shrink as a pause does: the pieces made are kept, and the
same command again carries on.
"""

import signal
import sqlite3
import threading
import time
from collections.abc import Callable
from contextlib import closing
from datetime import datetime
from pathlib import Path
from types import FrameType
from typing import Annotated, NoReturn

import typer

from tatami import db, drives, hardware, jobs, pc_check, preferences, probe, search, speeds, swap
from tatami.config import DataPaths
from tatami.core import timeline
from tatami.core.choices import TARGETS, Format, Quality
from tatami.core.decide import left_alone
from tatami.core.encode import ENCODERS, Encoder, setting_words
from tatami.core.hardware import (
    Checked,
    best_card,
    chosen,
    encoder_for,
    hour_of_1080p,
    keeps_hdr10,
)
from tatami.core.media import Media
from tatami.core.pieces import Frames
from tatami.core.progress import Progress
from tatami.ffmpeg import FfmpegError, Programs, Stopped
from tatami.places import Places
from tatami.shrink import Choice, ShrinkError, shrink
from tatami.swap import Keep, SwapError
from tatami.system import end_programs_with_engine
from tatami.tools import Tools

_EVERY = 1.0  # seconds between progress lines
_CHANNELS = {1: "mono", 2: "stereo", 6: "5.1", 8: "7.1"}
_HDR = {"hdr10": "HDR10", "hdr10plus": "HDR10+", "hlg": "HLG", "dolby_vision": "Dolby Vision"}

QualityOption = Annotated[
    Quality | None,
    typer.Option(
        help="same, closer, or smaller (Settings' choice unless given).", case_sensitive=False
    ),
]
FormatOption = Annotated[
    Format | None,
    typer.Option(
        "--format", help="hevc or av1 (Settings' choice unless given).", case_sensitive=False
    ),
]
FileArgument = Annotated[
    Path, typer.Argument(help="The video.", exists=True, dir_okay=False, resolve_path=True)
]


def register(app: typer.Typer) -> None:
    app.command(name="probe")(probe_command)
    app.command(name="search")(search_command)
    app.command(name="shrink")(shrink_command)
    app.command(name="put-back")(put_back_command)
    app.command(name="pc-check")(pc_check_command)
    app.command(name="jobs")(jobs_command)


def probe_command(file: FileArgument) -> None:
    """Say what a video holds, and whether Tatami would leave it alone."""
    programs = _programs()
    with _database() as conn:
        _, media = probe.remembered(conn, programs, file, _now())
        format_ = preferences.format_made(conn)
    try:
        frames = probe.frames(programs, file, media) if media.video is not None else None
    except FfmpegError:
        frames = None
    for line in describe(media, frames):
        typer.echo(line)
    reason = left_alone(media, format_)
    typer.echo(f"Left alone: {reason.words}" if reason else "Tatami can shrink it.")


def search_command(
    file: FileArgument, quality: QualityOption = None, format_: FormatOption = None
) -> None:
    """Measure the setting that keeps a video's look, and the size it would come to."""
    programs = _programs()
    with _database() as conn:
        quality = quality or preferences.quality(conn)
        encoder, _ = _encoder(conn, programs, format_ or preferences.chosen_format(conn))
        least = preferences.least_saving(conn)
        video_id, media = probe.remembered(conn, programs, file, _now())
        reason = left_alone(media, encoder.format)
        if reason is not None:
            typer.echo(f"Left alone: {reason.words}")
            raise typer.Exit(0)
        work = Places().work_folder(file, file) / "search"
        printer = _Printer()
        try:
            found = search.find(
                programs, file, media, encoder, quality, work,
                least=least, report=printer, stop=_stopper(),
            )  # fmt: skip
        except Stopped:
            typer.echo("Stopped.")
            raise typer.Exit(130) from None
        except FfmpegError as error:
            _fail(str(error), error.said)
        search.keep(conn, video_id, encoder, quality, found, _now())
    if found.probes:
        tried = ", ".join(
            f"{setting_words(each.setting)} (worst {each.worst:.1f})" for each in found.probes
        )
        typer.echo(f"Tried {encoder.knob} {tried}")
    if found.setting is not None and found.predicted is not None:
        before = media.size or file.stat().st_size
        saving = 1 - found.predicted / before
        typer.echo(
            f"{encoder.knob} {setting_words(found.setting)}: worst moment {found.worst:.1f}, "
            f"mean {found.mean:.1f} (target {TARGETS[quality]:g}); about "
            f"{_size(found.predicted)} from {_size(before)}, "
            + (f"{saving:.0%} smaller" if saving > 0 else "no smaller")
        )
    if found.left_alone is not None:
        typer.echo(f"Left alone: {found.left_alone.words}")
    typer.echo(f"Measured in {found.seconds:.1f} s.")


def shrink_command(
    file: FileArgument,
    to: Annotated[
        Path | None,
        typer.Option(help="Save the copy in this folder instead, leaving the original as it is."),
    ] = None,
    keep: Annotated[
        Keep | None,
        typer.Option(
            help="week: keep the original 7 days; delete: once the copy is checked "
            "(Settings' choice unless given)."
        ),
    ] = None,
    quality: QualityOption = None,
    format_: FormatOption = None,
) -> None:
    """Shrink a video: measure, make it in pieces, check it, and put it in the original's place.
    Ctrl+C stops it; the same command carries on from the pieces made."""
    programs = _programs()
    end_programs_with_engine()
    with _database() as conn:
        drives.follow(conn)
        swap.recover(conn, _now())
        encoder, checked = _encoder(conn, programs, format_ or preferences.chosen_format(conn))
        if keep is None:
            keep = "delete" if preferences.originals(conn) == "delete" else "week"
        choice = Choice(
            quality=quality or preferences.quality(conn),
            format=encoder.format,
            keep=keep,
            folder=to,
            least=preferences.least_saving(conn),
        )
        started = time.monotonic()
        try:
            outcome = shrink(
                conn, programs, file, choice, encoder,
                keeps_hdr10=keeps_hdr10(checked, encoder.name), places=Places(), now=_now,
                report=_Printer(), stop=_stopper(),
            )  # fmt: skip
        except Stopped:
            typer.echo("Stopped: the pieces made are kept. Run the same command to carry on.")
            raise typer.Exit(130) from None
        except ShrinkError as error:
            _fail(str(error), error.said)
    took = time.monotonic() - started
    if outcome.left_alone is not None:
        typer.echo(f"Left alone: {outcome.left_alone.words}")
        raise typer.Exit(0 if outcome.left_alone.final else 75)
    after = outcome.after or 0
    where = outcome.swap.target if outcome.swap else file
    typer.echo(
        f"Shrunk {file.name} from {_size(outcome.before)} to {_size(after)} "
        f"({1 - after / outcome.before:.0%} smaller) in {_minutes(took)}: {where}"
    )
    if outcome.worst is not None and outcome.mean is not None:
        typer.echo(f"Checked: worst moment {outcome.worst:.1f}, mean {outcome.mean:.1f}.")
    if outcome.swap is not None and outcome.swap.quarantine is not None:
        if outcome.swap.state == "done":
            typer.echo(f"The original is kept at {outcome.swap.quarantine}.")
        else:
            typer.echo("The original is deleted, as chosen.")


def put_back_command(file: FileArgument) -> None:
    """Put a shrunk video's original back in its place, deleting Tatami's copy."""
    with _database() as conn:
        drives.follow(conn)  # the journal by the letter the drive has now
        swap.recover(conn, _now())
        found = swap.latest(conn, file)
        if found is None:
            typer.echo(f"Tatami hasn't shrunk {file.name}.", err=True)
            raise typer.Exit(1)
        try:
            done = swap.put_back(conn, found.id, _now())
        except SwapError as error:
            typer.echo(str(error), err=True)
            raise typer.Exit(1) from error
    typer.echo(f"Put back {done.target.name}'s original.")


def pc_check_command() -> None:
    """Check which encoders work on this PC, and time them."""
    programs = _programs()
    facts = hardware.look() or hardware.UNKNOWN
    card = best_card(facts.cards)
    typer.echo(f"Graphics card: {card.name if card else 'none found'}")
    typer.echo(f"Processor: {facts.processor or 'not known'}")
    checked = pc_check.check(programs, card, _now(), timing=True)
    with _database() as conn:
        hardware.keep(conn, facts, checked)
        worker = preferences.worker(conn)
        measured = speeds.kept(conn)
    for each in checked.tried:
        encoder = ENCODERS[each.name]
        if not each.works:
            typer.echo(f"{each.name}: doesn't work here ({each.problem})")
            continue
        speed = f"{each.fps:.0f} frames a second at 1080p" if each.fps else "not timed"
        hdr = {True: "keeps HDR10", False: "loses HDR10", None: "HDR10 not tried"}[each.hdr10]
        hour = hour_of_1080p(checked, each.name, measured)
        if hour.seconds is not None:
            how = f"measured on {hour.measured_on} videos" if hour.measured_on else "a guess"
            speed += f", an hour of 1080p in about {_minutes(hour.seconds)} ({how})"
        typer.echo(f"{each.name} ({encoder.label}): works, {speed}, {hdr}")
    if checked.decode_fps:
        typer.echo(f"Decoding 1080p HEVC: {checked.decode_fps:.0f} frames a second")
    if checked.vmaf_fps:
        typer.echo(f"VMAF at 1080p: {checked.vmaf_fps:.0f} frames a second")
    uses = chosen(checked, card, worker)
    if worker == "processor":
        typer.echo(f"The processor does the work, as chosen: AV1 uses {uses['av1']}")
        return
    typer.echo(
        f"HEVC uses {uses['hevc'] or 'nothing: AV1 is the format here'}; AV1 uses {uses['av1']}"
    )


def jobs_command() -> None:
    """List the jobs waiting and running, with the time left and when each will be done."""
    with _database() as conn:
        rows = conn.execute(
            "SELECT * FROM jobs WHERE state IN ('waiting', 'running', 'paused') "
            "ORDER BY position, id"
        ).fetchall()
        if not rows:
            typer.echo("No jobs are waiting.")
            return
        hours = jobs.night_hours(conn)
        cursor: datetime | None = _now()
        for row in rows:
            files = conn.execute(
                "SELECT * FROM job_files WHERE job_id = ? ORDER BY position", (row["id"],)
            ).fetchall()
            works = [jobs.file_work(each, None) for each in files]
            factor = timeline.correction(works)
            left = sum(timeline.file_left(work, factor) for work in works)
            done = sum(1 for each in files if each["state"] in jobs.OVER)
            when = "now" if row["starts"] == "now" else "tonight"
            if row["state"] == "paused" or cursor is None:
                cursor, finish = None, "paused"
            else:
                cursor = timeline.lay(left, cursor, row["starts"], hours)
                finish = f"done {cursor:%a %H:%M}"
            waiting = f", waiting for {row['waiting_for']}" if row["waiting_for"] else ""
            typer.echo(
                f"{row['id']}. {row['title']} ({when}): {done} of {len(files)} videos, "
                f"{_minutes(left)} of work left, {finish}{waiting}"
            )


def describe(media: Media, frames: Frames | None = None) -> list[str]:
    """What a video holds, a line a part (its frames counted, and whether their rate varies,
    when its packets were read)."""
    lines = [
        f"Container: {media.container} ({media.format_name}), {_size(media.size or 0)}, "
        f"{_minutes(float(media.duration or 0))}"
    ]
    video = media.video
    if video is not None:
        rate = f"{float(video.rate):.3f}".rstrip("0").rstrip(".")
        extras = [
            f"{video.bit_depth}-bit",
            f"{frames.count} frames" if frames is not None else "",
            "variable frame rate" if frames is not None and frames.variable else "",
            _HDR.get(video.hdr, ""),
            "interlaced" if video.interlaced else "",
            f"turned {video.rotation} degrees" if video.rotation else "",
        ]
        lines.append(
            f"Picture: {video.codec} {video.width}x{video.height} at {rate} frames a second"
            + "".join(f", {each}" for each in extras if each)
        )
    for stream in media.audio:
        channels = _CHANNELS.get(stream.channels or 0, f"{stream.channels or '?'} channels")
        lines.append(f"Sound: {stream.codec}, {channels}" + _labels(stream))
    for stream in media.subtitles:
        lines.append(f"Subtitles: {stream.codec}" + _labels(stream))
    for stream in media.attachments:
        lines.append(f"Attachment: {stream.filename or stream.codec}")
    if media.chapters:
        lines.append(f"Chapters: {len(media.chapters)}")
    if media.tatami:
        lines.append(f"Shrunk by Tatami: {media.tatami}")
    return lines


def _labels(stream: object) -> str:
    language = getattr(stream, "language", None)
    title = getattr(stream, "title", None)
    flags: tuple[str, ...] = getattr(stream, "dispositions", ())
    found = [each for each in (language, f'"{title}"' if title else None, *flags) if each]
    return f" ({', '.join(found)})" if found else ""


class _Printer:
    """Progress as lines, one a second at most, and one at each new step."""

    def __init__(self) -> None:
        self._step: str | None = None
        self._last = 0.0

    def __call__(self, progress: Progress) -> None:
        now = time.monotonic()
        if progress.step == self._step and now - self._last < _EVERY:
            return
        self._step, self._last = progress.step, now
        share = progress.done / progress.total if progress.total else 0.0
        parts = [f"{progress.step.capitalize():<10} {share:>4.0%}"]
        parts.append(f"{progress.done}/{progress.total} frames")
        if progress.piece is not None and progress.pieces is not None:
            parts.append(f"piece {progress.piece} of {progress.pieces}")
        if progress.speed:
            parts.append(f"{progress.speed:.1f}x")
        typer.echo("  ".join(parts))


def _stopper() -> Callable[[], bool]:
    """A stop for Ctrl+C: the shrink ends ffmpeg and stops, keeping what's whole."""
    asked = threading.Event()

    def stop(_signal: int, _frame: FrameType | None) -> None:
        asked.set()

    signal.signal(signal.SIGINT, stop)
    return asked.is_set


def _programs() -> Programs:
    with _database() as conn:
        found = Programs.as_chosen(Tools(DataPaths.default()), conn)
    if found is None:
        typer.echo(
            "Tatami has no ffmpeg yet: open Tatami to fetch it, or set TATAMI_FFMPEG_DIR.",
            err=True,
        )
        raise typer.Exit(2)
    return found


def _database() -> closing[sqlite3.Connection]:
    paths = DataPaths.default()
    paths.root.mkdir(parents=True, exist_ok=True)
    conn = db.connect(paths.database)
    db.migrate(conn)
    return closing(conn)


def _encoder(
    conn: sqlite3.Connection, programs: Programs, format_: Format
) -> tuple[Encoder, Checked]:
    """The encoder this PC uses for a format, with the owner's choice of graphics card or
    processor (the processor makes AV1 whatever the format), checking the PC first when it
    hasn't been."""
    facts, checked = hardware.stored(conn)
    if checked is None or facts is None:
        facts = hardware.look() or hardware.UNKNOWN
        checked = pc_check.check(programs, best_card(facts.cards), _now(), timing=False)
        hardware.keep(conn, facts, checked)
    worker = preferences.worker(conn)
    name = encoder_for(chosen(checked, best_card(facts.cards), worker), format_, worker)
    if name is None:
        if worker == "processor":
            typer.echo("SVT-AV1 doesn't work on this PC's processor.", err=True)
        elif format_ == "hevc":
            typer.echo(
                "No HEVC encoder works on this PC's graphics card: try --format av1.", err=True
            )
        else:
            typer.echo("No AV1 encoder works on this PC.", err=True)
        raise typer.Exit(2)
    return ENCODERS[name], checked


def _fail(message: str, said: list[str]) -> NoReturn:
    typer.echo(message, err=True)
    for line in said[-5:]:
        typer.echo(f"  {line}", err=True)
    raise typer.Exit(1)


def _size(size: int) -> str:
    if size >= 1e9:
        return f"{size / 1e9:.2f} GB"
    return f"{size / 1e6:.1f} MB"


def _minutes(seconds: float) -> str:
    if seconds < 60:
        return f"{seconds:.0f} s"
    minutes, rest = divmod(round(seconds), 60)
    if minutes < 60:
        return f"{minutes} min {rest:02d} s"
    hours, minutes = divmod(minutes, 60)
    return f"{hours} h {minutes:02d} min"


def _now() -> datetime:
    return datetime.now().astimezone()
