"""Shrinking one video, start to end (docs/stack/shrinking.md): read it and decide whether it's
worth it; try whether a copy could keep all it holds; measure the setting that keeps its look;
make the new picture a few minutes at a time, each piece a file of its own; join the pieces and
mux in everything else the original holds; check the copy; and only then put it in the
original's place (or in the folder chosen). A Dolby Vision or HDR10+ video's extra layer is taken
out of the original first and put into the joined picture before the copy is put together
(tatami/layers.py, docs/stack/dolby-vision.md).

A stop (pause, cancel, the night's end, the engine closing) kills ffmpeg and drops only the piece
it was making: the next run finds the work folder's manifest and carries on from the next piece.
"""

import contextlib
import functools
import json
import logging
import shutil
import sqlite3
import time
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field, replace
from datetime import datetime
from fractions import Fraction
from pathlib import Path, PurePath
from typing import Literal, cast

from tatami import __version__, layers, library, probe, search, swap, trial, verify
from tatami.core import manifest as manifests
from tatami.core import pieces as cut
from tatami.core import speeds
from tatami.core.choices import TARGETS, Format, Quality
from tatami.core.decide import (
    FLAC_CONTAINERS,
    LEAST_SAVING,
    LeftAlone,
    Tried,
    changed,
    copy_differs,
    fetching,
    full_enhancement_layer,
    gone,
    in_use,
    layer_frames,
    left_alone,
    look_lost,
    no_room,
    no_smaller,
    not_worth,
    offline,
    stands,
)
from tatami.core.encode import (
    Encoder,
    decoding,
    on_grid,
    picture_options,
    setting_words,
)
from tatami.core.fields import Json
from tatami.core.keeping import LeftOut, keeping, left_out
from tatami.core.layers import Layers, layers_of
from tatami.core.manifest import Manifest, Source
from tatami.core.media import Media
from tatami.core.pieces import Keeping, Piece
from tatami.core.plan import LAYERED_SHARE, ROOM_SHARE, ROOM_SPARE
from tatami.core.progress import Progress, Step, Tick
from tatami.core.search import setting_again
from tatami.core.sizes import in_copy, track_bytes
from tatami.ffmpeg import FfmpegError, Programs, Stopped, run_checked, run_decoding
from tatami.naming import Naming
from tatami.places import Places
from tatami.speeds import learn
from tatami.swap import InUseError, Keep, Swap
from tatami.system import file_times, on_drive
from tatami.system import in_use as open_elsewhere

log = logging.getLogger(__name__)

MANIFEST = "manifest.json"
JOINED = "pieces.txt"
_PART = ".part"


class ShrinkError(Exception):
    """Something went wrong that isn't the video's: the message is in plain words, `said` holds
    ffmpeg's own last lines for the log."""

    def __init__(self, message: str, said: list[str] | None = None) -> None:
        super().__init__(message)
        self.said = said or []


@dataclass(frozen=True)
class Choice:
    """How the owner wants a video shrunk."""

    quality: Quality = "same"
    format: Format = "hevc"
    keep: Keep = "week"  # the original kept its days, or deleted once the copy is checked
    folder: Path | None = None  # save the copy to this folder instead of replacing
    inside: PurePath | None = None  # the copy's path under `folder`: its name, by default
    least: float = LEAST_SAVING
    # Sound and subtitles: the languages "Only these languages" keeps ("eng"); None keeps all.
    languages: frozenset[str] | None = None


@dataclass(frozen=True)
class Outcome:
    """How a shrink ended: done, or left alone with why."""

    path: Path
    left_alone: LeftAlone | None
    before: int
    after: int | None = None
    setting: float | None = None
    mean: float | None = None  # VMAF on the check's fresh windows
    worst: float | None = None
    swap: Swap | None = None
    seconds: dict[Step, float] = field(default_factory=dict[Step, float])  # each step's, as it went
    worst_at: float | None = None  # where the check's worst second is, in seconds after the start
    left_out: LeftOut | None = None  # what the copy left out, with "Only these languages"
    # Once the copy has been made and checked: what one copy is worth in each of those steps,
    # by the kind of video it is. The worker, which knows all the time each step took (a copy
    # made again, and every stretch of work), learns this PC's speeds from it.
    work: tuple[tuple[speeds.Kind, float], ...] = ()

    @property
    def done(self) -> bool:
        return self.left_alone is None


def shrink(
    conn: sqlite3.Connection,
    programs: Programs,
    path: Path,
    choice: Choice,
    encoder: Encoder,
    *,
    keeps_hdr10: bool = True,
    places: Places,
    now: Callable[[], datetime],
    report: Callable[[Progress], None] = lambda _: None,
    stop: Callable[[], bool] = lambda: False,
    rest: Callable[[], bool] = lambda: False,
    every: float = cut.PIECE_SECONDS,
    naming: Naming | None = None,
) -> Outcome:
    """Shrinks the video at `path` as `choice` says, with `encoder` (the PC check's for the
    format: `keeps_hdr10` says whether it keeps HDR10's details), in pieces of about `every`
    seconds. Raises Stopped when asked to stop (`stop`: at once, losing the piece being made;
    `rest`: once that piece is made, as at the night's end; the work so far is kept),
    ShrinkError when something isn't the video's fault. With "Only these languages", `naming`
    names the sound tracks that don't say their language first (when the owner has it on)."""
    if not path.exists():
        if not library.connected(str(path)):
            return Outcome(path, offline(), 0)
        return Outcome(path, gone(), 0)  # moved, renamed or deleted since: nothing went wrong
    seconds: dict[Step, float] = {}
    before = path.stat().st_size
    accessed = _last_opened(path)  # before Tatami reads it: the copy takes it
    began = time.monotonic()
    try:
        video_id, media = probe.remembered(conn, programs, path, now())
        work = places.work_folder(path, _target(path, choice))
        reason = _left_alone(conn, programs, path, media, choice, video_id, keeps_hdr10, work)
        if reason is not None:  # before any of the work: all of it is left undone
            _tidy(work)
            return Outcome(path, reason, before)
        named: dict[int, str | None] = {}
        if choice.languages is not None and naming is not None:
            named = naming.names(conn, programs, video_id, path, media, stop)
        keep = keeping(media, choice.languages, named)
        found = search.remembered(
            conn, video_id, encoder, choice.quality, size=before, least=choice.least
        )
        if found is not None:
            found = _as_chosen(found, media, keep, before, choice.least)
        if found is None or found.left_alone is None:  # nothing says yet to leave it alone
            reason = trial.remembered(
                conn, programs, video_id, path, media, encoder, keep, work / "trial", stop
            )
            if reason is not None:
                _tidy(work)
                return Outcome(path, reason, before)
        if found is None:
            found = search.find(
                programs, path, media, encoder, choice.quality, work / "search",
                least=choice.least, report=report, stop=stop,
            )  # fmt: skip
            search.keep(conn, video_id, encoder, choice.quality, found, now())
            measured = speeds.work("measuring", media, probes=len(found.probes))
            if found.seconds > 0:
                _learn(conn, encoder, media, "measuring", measured / found.seconds, choice)
            found = _as_chosen(found, media, keep, before, choice.least)
        seconds["measuring"] = time.monotonic() - began
        if found.left_alone is not None:
            _tidy(work)
            return Outcome(path, found.left_alone, before, seconds=seconds)
        outcome = _make(
            conn, programs, path, media, choice, encoder, found,
            places=places, now=now, report=report, stop=stop, rest=rest, seconds=seconds,
            before=before, every=every, accessed=accessed, keep=keep,
        )  # fmt: skip
        if outcome.left_alone is not None and not (
            library.connected(str(path)) and library.connected(str(work))
        ):  # its drive went, or its copy's: what couldn't be read says nothing of the copy
            return Outcome(path, offline(), before, seconds=outcome.seconds)
        _remember(conn, video_id, encoder, choice, media, keep, outcome, now())
        return outcome
    except FfmpegError as error:
        raise ShrinkError(str(error), error.said) from error


# How a copy ends when the video is left alone after the work of making it: the look fell short,
# it came out no smaller, a check refused it, or its extra layer isn't on each of its frames.
_TRIED = ("look", "bigger", "differs", "dolby_vision", "hdr10plus")


def _remember(
    conn: sqlite3.Connection,
    video_id: int,
    encoder: Encoder,
    choice: Choice,
    media: Media,
    keep: Keeping,
    outcome: Outcome,
    at: datetime,
) -> None:
    """Keeps how the copy ended with the search it was made from, when that left the video
    alone: the tree says so, and no job makes the same copy again (tatami/search.py)."""
    reason = outcome.left_alone
    if reason is None or not reason.final or reason.why not in _TRIED:
        return
    size = None
    if reason.why == "bigger" and outcome.after is not None:
        size = outcome.after + _left_out(media, keep)  # as it would be with every track
    search.keep_try(
        conn, video_id, encoder, choice.quality, Tried(reason.why, reason.words, size), at
    )


def _left_alone(
    conn: sqlite3.Connection,
    programs: Programs,
    path: Path,
    media: Media,
    choice: Choice,
    video_id: int,
    keeps_hdr10: bool,
    work: Path,
) -> LeftAlone | None:
    """Why the video is left as it is, from what it holds, or None."""
    video = media.video
    if media.tatami is None and swap.made_by_tatami(conn, path, media.size or 0):
        media = replace(media, tatami="Tatami's own copy")
    first = left_alone(media, choice.format, keeps_hdr10=keeps_hdr10)
    if first is not None or video is None:
        return first
    interlaced = None
    if video.interlaced is None:
        interlaced = probe.remembered_interlaced(conn, programs, video_id, path, media)
    carried_data = [each for each in media.data if not cut.chapter_track(media, each)]
    refused = None
    if carried_data:
        trial = work / "trial"
        refused = probe.data_refused(
            programs, path, replace(media, streams=tuple(carried_data)), trial
        )
        shutil.rmtree(trial, ignore_errors=True)
    found = left_alone(
        media, choice.format, interlaced=interlaced, data_refused=refused, keeps_hdr10=keeps_hdr10
    )
    if found is not None or (layered := layers_of(media)) is None:
        return found
    if (tool := layers.missing(programs, layered)) is not None:
        return fetching(tool)
    if video.dovi is not None and video.dovi.profile == 7:
        full = layers.full_enhancement(programs, path, media, work, lambda: False)
        if full is not False:  # the full kind, or dovi_tool couldn't tell
            return full_enhancement_layer()
    return None


def _as_chosen(
    found: search.Found, media: Media, keep: Keeping, before: int, least: float
) -> search.Found:
    """A search as the tracks kept and the least saving have it: what the copy leaves out taken
    off its size, and whether to leave the video alone decided again. Dropping tracks can make a
    video worth it; a copy made before from this search that left it alone still does (`tried`)."""
    if found.setting is None or found.predicted is None:
        return found
    left_out = _left_out(media, keep)
    predicted = max(found.predicted - left_out, 1)
    reason = not_worth(before, predicted, least)
    if reason is None and found.tried is not None:
        reason = stands(found.tried, size=before, left_out=left_out, least=least)
    return replace(found, predicted=predicted, left_alone=reason)


def _left_out(media: Media, keep: Keeping) -> int:
    """The bytes the tracks a copy leaves out would take in it."""
    flac = media.container in FLAC_CONTAINERS
    gone = sum(track_bytes(media, each, flac=flac) for each in keep.left_out)
    return in_copy(gone, media.container) if gone else 0


def _make(
    conn: sqlite3.Connection,
    programs: Programs,
    path: Path,
    media: Media,
    choice: Choice,
    encoder: Encoder,
    found: search.Found,
    *,
    places: Places,
    now: Callable[[], datetime],
    report: Callable[[Progress], None],
    stop: Callable[[], bool],
    rest: Callable[[], bool],
    seconds: dict[Step, float],
    before: int,
    every: float,
    accessed: int | None,
    keep: Keeping,
) -> Outcome:
    """The pieces, the copy, its checks and the swap."""
    video = media.video
    assert video is not None  # noqa: S101 - left alone otherwise
    assert found.setting is not None  # noqa: S101 - as above
    assert found.predicted is not None  # noqa: S101 - as above
    target = _target(path, choice)
    if choice.folder is None and open_elsewhere(path):
        return Outcome(path, in_use(), before, seconds=seconds)
    layered = layers_of(media)
    work = places.work_folder(path, target)
    stat = path.stat()
    source = Source(str(path), stat.st_size, stat.st_mtime_ns)
    copy = work / f"copy.{media.container}"
    plan = _manifest(work, source, encoder, found.setting, choice.quality)
    if plan is not None:
        plan = _as_made(work, plan, copy)
    if plan is not None and plan.checked and plan.tracks != keep.signature:
        plan = replace(plan, checked=False)  # checked with other tracks: put together anew
    if plan is None or not (plan.checked and copy.exists()):
        share = LAYERED_SHARE if layered is not None else ROOM_SHARE
        need = round(found.predicted * share) + ROOM_SPARE
        if shutil.disk_usage(work.parent).free < need:
            return Outcome(
                path, no_room(target.anchor or str(target.parent), need), before, seconds=seconds
            )
    target_quality = TARGETS[choice.quality]
    worth = _worth(encoder, media, choice)
    listed = 0.0  # listing the frames reads the whole file: it's part of making the copy
    if plan is None:
        began = time.monotonic()
        shutil.rmtree(work, ignore_errors=True)
        work.mkdir(parents=True, exist_ok=True)
        frames = probe.frames(programs, path, media)
        planned = cut.plan_pieces(frames, media.start or Fraction(0), every)
        if not planned:
            raise ShrinkError(f"ffprobe found no frames in {path.name}'s picture.")
        plan = Manifest(
            source, encoder.name, found.setting, choice.quality, target_quality,
            frames.time_base, frames.times[0], frames.count, planned, accessed=accessed,
        )  # fmt: skip
        _write(work, plan)
        listed = time.monotonic() - began
    if layered is not None and not plan.checked:
        began = time.monotonic()
        report(Progress("shrinking", plan.frames_done(), plan.frames))
        layers.take_out(programs, path, media, layered, work, stop)
        problem = layers.frames_problem(programs, layered, work, plan.frames, stop)
        seconds["shrinking"] = seconds.get("shrinking", 0) + time.monotonic() - began
        if problem is not None:
            _clear(work)
            return Outcome(path, layer_frames(problem), before, seconds=seconds)
    while True:
        if not plan.checked:
            began = time.monotonic() - listed
            listed = 0.0
            plan = _pieces(
                programs, path, media, encoder, plan, work, report=report, stop=stop, rest=rest
            )
            if rest():
                raise Stopped  # the pieces are kept: the join and the check come next time
            _join(
                programs, path, media, encoder, plan, work, copy, found, now(), keep,
                layered=layered, stop=stop,
            )  # fmt: skip
            seconds["shrinking"] = seconds.get("shrinking", 0) + time.monotonic() - began
            began = time.monotonic()
            check = verify.verify  # and with a layer, that the copy kept it, every frame
            if layered is not None:
                check = functools.partial(verify.verify, layered=layered, kept_in=work)
            verdict = check(
                programs, path, media, copy, encoder.format,
                target=target_quality, frames=plan.frames, least=choice.least,
                work=work / "check", report=report, stop=stop, keeping=keep,
            )  # fmt: skip
            seconds["checking"] = seconds.get("checking", 0) + time.monotonic() - began
            if verdict.problems:
                _clear(work)
                return Outcome(
                    path, copy_differs(verdict.problems[0]), before, seconds=seconds, work=worth
                )
            if not verdict.look_kept:
                # as much better as its fresh windows need, by the encoder's usual slope
                better = (
                    setting_again(encoder, plan.setting, verdict.worst, target_quality)
                    if verdict.worst is not None
                    else on_grid(encoder, plan.setting - encoder.notch)
                )
                if plan.retried or better >= plan.setting:
                    _clear(work)
                    return Outcome(
                        path, look_lost(), before, worst=verdict.worst, seconds=seconds,
                        worst_at=verdict.worst_at, work=worth,
                    )  # fmt: skip
                log.info(
                    "%s's copy fell short on fresh windows (worst %.1f): making it at %s %s",
                    path.name, verdict.worst or 0, encoder.knob, setting_words(better),
                )  # fmt: skip
                plan = _again(work, plan, better)
                continue
            if not verdict.smaller:
                after = copy.stat().st_size
                _clear(work)
                saving = 1 - after / before
                return Outcome(
                    path, no_smaller(saving, choice.least), before, after, seconds=seconds,
                    work=worth,
                )  # fmt: skip
            plan = replace(
                plan, checked=True, mean=verdict.mean, worst=verdict.worst,
                worst_at=verdict.worst_at, tracks=keep.signature,
            )  # fmt: skip
            _write(work, plan)
        break
    mean, worst = plan.mean, plan.worst
    began = time.monotonic()
    report(Progress("swapping", 0, 1))
    after = copy.stat().st_size
    # The copy is of the original as it was read. One changed since (a tagger rewrote it, or
    # another was put in its place) stays as it is now, and one that's gone isn't brought back.
    try:
        as_it_is = path.stat()
    except FileNotFoundError:
        if not library.connected(str(path)):  # the checked copy is kept for when it's back
            return Outcome(path, offline(), before, seconds=seconds)
        _clear(work)
        return Outcome(path, gone(), before, seconds=seconds, work=worth)
    if (as_it_is.st_size, as_it_is.st_mtime_ns) != (source.size, source.modified):
        _clear(work)
        return Outcome(path, changed(), before, seconds=seconds, work=worth)
    try:
        if choice.folder is None:
            done = swap.replace(
                conn, path, copy, keep=choice.keep, now=now(), places=places,
                accessed=plan.accessed,
            )  # fmt: skip
        else:
            done = swap.save_to(conn, path, copy, target, now(), accessed=plan.accessed)
    except InUseError:
        return Outcome(path, in_use(), before, seconds=seconds)
    report(Progress("swapping", 1, 1))
    seconds["swapping"] = time.monotonic() - began
    _clear(work)
    return Outcome(
        path, None, before, after, plan.setting, mean, worst, done, seconds, plan.worst_at,
        left_out(keep), worth,
    )  # fmt: skip


def _last_opened(path: Path) -> int | None:
    """When the video was last opened, in Windows' 100-nanosecond steps, or None."""
    try:
        return file_times(path).accessed
    except OSError:
        return None


def _pieces(
    programs: Programs,
    path: Path,
    media: Media,
    encoder: Encoder,
    plan: Manifest,
    work: Path,
    *,
    report: Callable[[Progress], None],
    stop: Callable[[], bool],
    rest: Callable[[], bool] = lambda: False,
) -> Manifest:
    """Makes every piece not yet made, each to a .part file renamed once it's whole; asked to
    `rest`, it stops before the next."""
    video = media.video
    assert video is not None  # noqa: S101 - left alone otherwise
    picture = picture_options(encoder, plan.setting)
    count, total = len(plan.pieces), plan.frames
    for piece in plan.todo():
        if rest():
            raise Stopped
        done = plan.frames_done()

        def told(
            tick: Tick, done: int = done, number: int = piece.number, size: int = piece.frames
        ) -> None:
            frames = done + min(tick.frame or 0, size)
            report(Progress("shrinking", frames, total, tick.speed, number + 1, count))

        name = manifests.piece_name(piece)
        part = work / (name + _PART)

        def command(decode: Sequence[str], piece: Piece = piece, part: Path = part) -> list[str]:
            return cut.piece_command(
                programs.ffmpeg, path, video.index, piece, picture, part, decode=decode
            )

        try:
            ran = run_decoding(programs, command, f"Making piece {piece.number + 1}",
                               decoding(1, video.width, video.height, video.codec),
                               progress=told, stop=stop)  # fmt: skip
        except Stopped, FfmpegError:
            part.unlink(missing_ok=True)
            raise
        made = ran.last.frame if ran.last is not None else None
        if made != piece.frames:
            part.unlink(missing_ok=True)
            raise ShrinkError(
                f"Piece {piece.number + 1} came out with {made} frames, not {piece.frames}, "
                "so Tatami stopped rather than lose a frame."
            )
        part.replace(work / name)
        plan = plan.with_done(piece.number, (work / name).stat().st_size)
        _write(work, plan)
    return plan


def _join(
    programs: Programs,
    path: Path,
    media: Media,
    encoder: Encoder,
    plan: Manifest,
    work: Path,
    copy: Path,
    found: search.Found,
    at: datetime,
    keep: Keeping,
    *,
    layered: Layers | None = None,
    stop: Callable[[], bool],
) -> None:
    """Joins the pieces and muxes the copy, everything else the original holds with them (the
    tracks `keep` says, with "Only these languages"). With `layered`, the joined picture gets the
    original's Dolby Vision or HDR10+ first."""
    names = [manifests.piece_name(piece) for piece in plan.pieces]
    (work / JOINED).write_text(
        cut.concat_list(plan.pieces, names, plan.time_base), encoding="utf-8", newline="\n"
    )
    joined = work / JOINED
    if layered is not None:
        joined = layers.put_in(programs, layered, media, work, joined, plan.frames, stop)
    first = Fraction(plan.first) * plan.time_base
    tag = _tag(encoder, plan, found, at)
    command = cut.mux_command(
        programs.ffmpeg, joined, path, media, encoder, copy, first=first, tag=tag,
        keeping=keep if keep.changed else None, layers=layered,
    )  # fmt: skip
    try:
        run_checked(programs, command, "Putting the copy together", stop=stop)
    except Stopped, FfmpegError:
        copy.unlink(missing_ok=True)
        raise
    finally:
        if layered is not None:
            joined.unlink(missing_ok=True)  # the timed picture, now in the copy


def _tag(encoder: Encoder, plan: Manifest, found: search.Found, at: datetime) -> str:
    """What Tatami writes inside its copy: its version, how and how well, and the day."""
    scores = ""
    if found.worst is not None and found.mean is not None:
        scores = f": worst {found.worst:.1f}, mean {found.mean:.1f}"
    return (
        f"Tatami {__version__}; {encoder.name} {encoder.knob} {setting_words(plan.setting)}; "
        f"{plan.quality}{scores}; {at.date().isoformat()}"
    )


def _again(work: Path, plan: Manifest, setting: float) -> Manifest:
    """The pieces to be made again at a better setting, once."""
    for piece in plan.pieces:
        (work / manifests.piece_name(piece)).unlink(missing_ok=True)
    again = replace(plan, setting=setting, done={}, retried=True, checked=False)
    _write(work, again)
    return again


def _manifest(
    work: Path, source: Source, encoder: Encoder, setting: float, quality: Quality
) -> Manifest | None:
    """The work folder's manifest when it's for this original as it is, made this way and for
    this look."""
    try:
        data: object = json.loads((work / MANIFEST).read_text(encoding="utf-8"))
    except OSError, ValueError:
        return None
    if not isinstance(data, dict):
        return None
    found = manifests.from_json(cast("Json", data))
    if found is None or found.encoder != encoder.name or found.quality != quality:
        return None
    if (found.source.size, found.source.modified) != (source.size, source.modified):
        return None
    if on_drive(found.source.path) != on_drive(source.path):
        return None
    if found.setting != setting and not found.retried:
        return None
    return replace(found, source=source)  # its drive may have another letter since


def _as_made(work: Path, plan: Manifest, copy: Path) -> Manifest:
    """A stopped shrink's manifest without what isn't as it was made: a piece whose file is gone
    or another size is made again, and a checked copy that's gone is made and checked again."""
    numbered = {piece.number: piece for piece in plan.pieces}
    kept: dict[int, int] = {}
    for number, size in plan.done.items():
        piece = numbered.get(number)
        file = work / manifests.piece_name(piece) if piece is not None else None
        if file is not None and file.is_file() and file.stat().st_size == size:
            kept[number] = size
    checked = plan.checked and copy.is_file()
    if kept == dict(plan.done) and checked == plan.checked:
        return plan
    log.info("%s's work folder had pieces that weren't as made: making them again", work.name)
    return replace(plan, done=kept, checked=checked)


def _write(work: Path, plan: Manifest) -> None:
    """The manifest, written whole: to a file beside it, then renamed over it."""
    fresh = work / (MANIFEST + _PART)
    fresh.write_text(json.dumps(manifests.to_json(plan), indent=1), encoding="utf-8")
    fresh.replace(work / MANIFEST)


def _tidy(work: Path) -> None:
    """The work folder gone when nothing was left in it (not a stopped shrink's pieces)."""
    with contextlib.suppress(OSError):
        work.rmdir()


def _clear(work: Path) -> None:
    """The work folder gone: Tatami's own files only (its pieces, its copy, its manifest)."""
    shutil.rmtree(work, ignore_errors=True)


def _target(path: Path, choice: Choice) -> Path:
    if choice.folder is None:
        return path
    return choice.folder / (choice.inside or PurePath(path.name))


def _kind(encoder: Encoder, media: Media, choice: Choice, step: Step) -> speeds.Kind | None:
    video = media.video
    if video is None:
        return None
    return speeds.kind_of(
        encoder.name, choice.format, video.width, video.height, float(video.rate),
        video.hdr != "none", step,
    )  # fmt: skip


def _worth(encoder: Encoder, media: Media, choice: Choice) -> tuple[tuple[speeds.Kind, float], ...]:
    """What one copy of this video is worth in shrinking and in checking (`Outcome.work`)."""
    found: list[tuple[speeds.Kind, float]] = []
    for step in ("shrinking", "checking"):
        kind = _kind(encoder, media, choice, step)
        amount = speeds.work(step, media)
        if kind is not None and amount > 0:
            found.append((kind, amount))
    return tuple(found)


def _learn(
    conn: sqlite3.Connection,
    encoder: Encoder,
    media: Media,
    step: Literal["measuring"],
    measured: float,
    choice: Choice,
) -> None:
    """A search's speed, blended into this PC's: the samples it made and scored over the time
    it took. (Shrinking and checking are learnt by the worker, from `Outcome.work`.)"""
    kind = _kind(encoder, media, choice, step)
    if kind is not None and measured > 0:
        learn(conn, kind, measured)
