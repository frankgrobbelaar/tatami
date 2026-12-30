"""The checks a copy passes before anything moves (tatami/core/checks.py says what each asks):
ffprobe reads it and it's compared with the original, track by track; it's decoded whole, on the
graphics card where it can be (`-hwaccel auto`), with no errors and every frame; a Dolby Vision or
HDR10+ copy keeps that layer on every frame, as the tools read it back (tatami/layers.py); VMAF
scores it on fresh windows, not the search's; and it must be smaller by the least saving.
"""

import json
import logging
import os
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import Path

from tatami import layers, probe
from tatami.core import checks, search
from tatami.core.encode import CARD_DECODING, decoding
from tatami.core.layers import Layers
from tatami.core.media import Media
from tatami.core.pieces import Keeping
from tatami.core.progress import Progress, Tick
from tatami.ffmpeg import Programs, run, run_decoding

log = logging.getLogger(__name__)


@dataclass(frozen=True)
class Verdict:
    """What checking a copy found: what's wrong with it (nothing when it may take the
    original's place), and the look on fresh windows."""

    problems: tuple[str, ...]
    mean: float | None
    worst: float | None
    look_kept: bool  # False: the worst moment fell more than a point under the target
    smaller: bool  # it saves at least the least saving
    worst_at: float | None = None  # where the worst second is, in seconds after the start

    @property
    def passed(self) -> bool:
        return not self.problems and self.look_kept and self.smaller


def verify(
    programs: Programs,
    original: Path,
    media: Media,
    copy: Path,
    new_codec: str,
    *,
    target: float,
    frames: int,
    least: float,
    work: Path,
    report: Callable[[Progress], None] = lambda _: None,
    stop: Callable[[], bool] = lambda: False,
    keeping: Keeping | None = None,
    layered: Layers | None = None,
    kept_in: Path | None = None,
) -> Verdict:
    """Checks `copy` against `original` (`media`, with `frames` frames in its picture): with
    "Only these languages", it holds the tracks `keeping` says; with `layered`, it kept its
    Dolby Vision or HDR10+ as taken out into `kept_in`."""
    video = media.video
    assert video is not None  # noqa: S101 - nothing without a picture is shrunk
    made = probe.read(programs, copy)
    problems = list(checks.differences(media, made, new_codec, keeping))
    chosen = search.windows(media.duration, video.rate, shift=search.CHECK_SHIFT)
    scored = sum(each.frames or 0 for each in chosen) or frames
    total = frames + scored

    def decoded(tick: Tick) -> None:
        report(Progress("checking", min(tick.frame or 0, frames), total, tick.speed))

    picture = made.video.index if made.video is not None else 0
    problem = _decoded(programs, copy, picture, frames, CARD_DECODING, decoded, stop)
    if problem is not None:  # the card's decoder may be what failed: the processor decides
        problem = _decoded(programs, copy, picture, frames, (), decoded, stop)
    if problem is not None:
        problems.append(problem)
    if not problems and layered is not None and kept_in is not None:
        problems += layers.kept(programs, copy, picture, layered, kept_in, stop)
    if problems:
        return Verdict(tuple(problems), None, None, True, True)

    def scoring(tick: Tick) -> None:
        report(Progress("checking", frames + min(tick.frame or 0, scored), total))

    work.mkdir(parents=True, exist_ok=True)
    log_path = work / search.VMAF_LOG
    log_path.unlink(missing_ok=True)

    def command(decode: Sequence[str]) -> list[str]:
        return search.vmaf_command(
            programs.ffmpeg, copy, picture, original, video.index, chosen,
            model=search.model_for(video), step=search.subsample(video.rate),
            threads=os.cpu_count() or 4, windowed=True, decode=decode,
        )  # fmt: skip

    # The copy's windows on the card, where they fit; the original's on the processor always.
    run_decoding(programs, command, "Scoring the copy",
                 decoding(len(chosen), video.width, video.height, new_codec),
                 progress=scoring, stop=stop, cwd=work)  # fmt: skip
    scores = search.scores_from(json.loads(log_path.read_text(encoding="utf-8")))
    log_path.unlink(missing_ok=True)
    score = search.score(scores, video.rate, search.window_sizes(chosen))
    look = checks.kept_look(score.worst, target)
    size, before = copy.stat().st_size, media.size or original.stat().st_size
    smaller = size <= before * (1 - least)
    log.info(
        "Checked %s: worst %.2f, mean %.2f (target %.0f); %s bytes, was %s",
        original.name,
        score.worst,
        score.mean,
        target,
        size,
        before,
    )
    worst_at = None
    if score.worst_frame is not None:
        worst_at = search.seconds_at(score.worst_frame, chosen, video.rate)
    return Verdict((), score.mean, score.worst, look, smaller, worst_at)


def _decoded(
    programs: Programs,
    copy: Path,
    picture: int,
    frames: int,
    decode: Sequence[str],
    told: Callable[[Tick], None],
    stop: Callable[[], bool],
) -> str | None:
    """What's wrong with decoding the copy's picture whole (`decode` says where), or None.
    Every frame goes on at its own time (`-fps_mode passthrough`, in the file's time base):
    at a rate ffmpeg rounds (a video 30.02 a second read at 30), two frames 33 ms apart could
    fall on one tick, which ffmpeg reports as a fault the file doesn't have."""
    command = [
        *programs.ffmpeg,
        *("-nostdin", "-v", "error", *decode, "-i", str(copy), "-map", f"0:{picture}"),
        *("-fps_mode", "passthrough", "-enc_time_base:v", "demux"),
        *("-progress", "pipe:1", "-nostats", "-f", "null", "-"),
    ]
    ran = run(programs, command, progress=told, stop=stop)
    decoded = ran.last.frame if ran.last is not None else None
    said = "\n".join(ran.said) or (f"it stopped with code {ran.code}" if ran.code else "")
    return checks.decoded(decoded, frames, said)
