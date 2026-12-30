"""The quality search, run (tatami/core/search.py decides each step): short windows of the video
are encoded at a setting and scored with VMAF against the same frames of the original, till the
most compressed setting that keeps the look is found. What's found is kept with the video (the
`searches` table), so the plan's numbers and the job reuse it. So is how making the copy from it
ended, when the video was left alone after all of that work (`keep_try`): the tree says so, and
no job makes the same copy again.
"""

import json
import logging
import os
import shutil
import sqlite3
import time
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from tatami import __version__
from tatami.core import search
from tatami.core.choices import TARGETS, Quality
from tatami.core.decide import FLAC_CONTAINERS, LeftAlone, Tried, best_fails, not_worth
from tatami.core.encode import Encoder, decoding, picture_options, recipe
from tatami.core.media import Media
from tatami.core.progress import Progress, Tick
from tatami.core.search import Probe
from tatami.core.sizes import predict_size
from tatami.core.speeds import EXPECTED_PROBES
from tatami.ffmpeg import FfmpegError, Programs, run_decoding

log = logging.getLogger(__name__)

# The tries that stand whatever Tatami made them: the same search makes a copy of the same size.
# One a check refused (its look too) stands only for the Tatami that tried, as a newer one may
# check better, or have put right what refused it.
_LASTING = ("bigger",)


@dataclass(frozen=True)
class Found:
    """What a search found: the setting and what it scored, the copy's predicted size, every
    probe, and why the video isn't worth shrinking when it isn't; and how making the copy from
    it ended, when that left the video alone (`tried`)."""

    setting: float | None
    predicted: int | None
    mean: float | None
    worst: float | None
    probes: tuple[Probe, ...]
    left_alone: LeftAlone | None
    seconds: float  # how long it took
    tried: Tried | None = None


def find(
    programs: Programs,
    path: Path,
    media: Media,
    encoder: Encoder,
    quality: Quality,
    work: Path,
    *,
    least: float,
    report: Callable[[Progress], None] = lambda _: None,
    stop: Callable[[], bool] = lambda: False,
    start: float | None = None,
) -> Found:
    """Searches for the setting: probes in `work` (emptied after), each reported as frames
    encoded and scored. `start` is a first guess (from similar videos), else the encoder's."""
    video = media.video
    if video is None:
        raise FfmpegError("It has no picture to measure.")
    began = time.monotonic()
    target = TARGETS[quality]
    chosen = search.windows(media.duration, video.rate)
    frames = sum(each.frames or 0 for each in chosen) or _all_frames(media)
    seconds = search.window_seconds(chosen, media.duration, video.rate)
    work.mkdir(parents=True, exist_ok=True)
    probes: list[Probe] = []
    first = start if start is not None else encoder.starts[quality]
    try:
        while (setting := search.next_setting(encoder, target, probes, first)) is not None:
            probes.append(
                _probe(programs, path, media, encoder, setting, chosen, frames, seconds, work,
                       progress=_progress(report, len(probes), frames), stop=stop)
            )  # fmt: skip
            log.info("Measuring %s: %s", path.name, search.tried_words(encoder, probes))
    finally:
        shutil.rmtree(work, ignore_errors=True)
    answer = search.found(probes, target)
    took = time.monotonic() - began
    if answer is None:
        return Found(None, None, None, None, tuple(probes), best_fails(target), took)
    flac = media.container in FLAC_CONTAINERS
    predicted = predict_size(media, search.predicted_bits(answer), flac=flac)
    worth = not_worth(media.size or 0, predicted, least)
    return Found(answer.setting, predicted, answer.mean, answer.worst, tuple(probes), worth, took)


def _probe(
    programs: Programs,
    path: Path,
    media: Media,
    encoder: Encoder,
    setting: float,
    chosen: tuple[search.Window, ...],
    frames: int,
    seconds: float,
    work: Path,
    *,
    progress: Callable[[int, Tick], None],
    stop: Callable[[], bool],
) -> Probe:
    video = media.video
    assert video is not None  # noqa: S101 - find() checked
    out = work / "probe.mkv"
    picture = picture_options(encoder, setting)

    def encoding(decode: Sequence[str]) -> list[str]:
        return search.encode_command(
            programs.ffmpeg, path, video.index, chosen, picture, out, decode=decode
        )

    run_decoding(programs, encoding, "Encoding a sample",
                 decoding(len(chosen), video.width, video.height, video.codec),
                 progress=lambda tick: progress(0, tick), stop=stop)  # fmt: skip
    log_path = work / search.VMAF_LOG
    log_path.unlink(missing_ok=True)

    def scoring(decode: Sequence[str]) -> list[str]:
        return search.vmaf_command(
            programs.ffmpeg, out, 0, path, video.index, chosen,
            model=search.model_for(video), step=search.subsample(video.rate),
            threads=os.cpu_count() or 4, windowed=False, decode=decode,
        )  # fmt: skip

    run_decoding(programs, scoring, "Scoring a sample",
                 decoding(len(chosen) + 1, video.width, video.height, video.codec),
                 progress=lambda tick: progress(frames, tick), stop=stop, cwd=work)  # fmt: skip
    scores = search.scores_from(json.loads(log_path.read_text(encoding="utf-8")))
    score = search.score(scores, video.rate, search.window_sizes(chosen))
    return Probe(setting, score.mean, score.worst, out.stat().st_size, seconds)


def _progress(
    report: Callable[[Progress], None], probe: int, frames: int
) -> Callable[[int, Tick], None]:
    """Reports a probe's frames: encoded, then scored, after the probes before it."""
    total = max(EXPECTED_PROBES, probe + 1) * frames * 2

    def told(before: int, tick: Tick) -> None:
        done = probe * frames * 2 + before + (tick.frame or 0)
        speed = tick.speed if before == 0 else None  # scoring lines frames up a second apart
        report(Progress("measuring", min(done, total), total, speed))

    return told


def _all_frames(media: Media) -> int:
    video = media.video
    if video is None or media.duration is None:
        return 0
    return round(media.duration * video.rate)


def remembered(
    conn: sqlite3.Connection,
    video_id: int,
    encoder: Encoder,
    quality: Quality,
    *,
    size: int,
    least: float,
) -> Found | None:
    """A search kept with the video, made the way the encoder is driven now, or None. Whether
    it's worth shrinking is decided again, with the least saving as it is now."""
    row = conn.execute(
        "SELECT * FROM searches WHERE video_id = ? AND encoder = ? AND quality = ? AND recipe = ?",
        (video_id, encoder.name, quality, recipe(encoder)),
    ).fetchone()
    if row is None:
        return None
    probes = tuple(search.probes_from_json(json.loads(row["probes"])))
    setting, predicted = row["setting"], row["predicted_size"]
    if setting is None or predicted is None:
        left: LeftAlone | None = best_fails(TARGETS[quality])
    else:
        left = not_worth(size, predicted, least)
    return Found(
        setting, predicted, row["mean"], row["worst"], probes, left, row["seconds"], tried_of(row)
    )


def tried_of(row: sqlite3.Row) -> Tried | None:
    """The try kept with a search's row, while it counts: one a check refused only for the
    Tatami that tried."""
    if row["tried"] is None:
        return None
    if row["tried"] not in _LASTING and row["tried_by"] != __version__:
        return None
    return Tried(row["tried"], row["tried_words"] or "", row["tried_size"])


def keep_try(
    conn: sqlite3.Connection,
    video_id: int,
    encoder: Encoder,
    quality: Quality,
    tried: Tried,
    now: datetime,
) -> None:
    """How making the copy ended, kept with the search it was made from."""
    with conn:
        conn.execute(
            "UPDATE searches SET tried = ?, tried_words = ?, tried_size = ?, tried_by = ?, "
            "tried_at = ? WHERE video_id = ? AND encoder = ? AND quality = ?",
            (
                tried.why,
                tried.words,
                tried.size,
                __version__,
                now.isoformat(),
                video_id,
                encoder.name,
                quality,
            ),
        )


def keep(
    conn: sqlite3.Connection,
    video_id: int,
    encoder: Encoder,
    quality: Quality,
    found: Found,
    now: datetime,
) -> None:
    with conn:
        conn.execute(
            "INSERT INTO searches (video_id, encoder, quality, recipe, setting, predicted_size, "
            "mean, worst, probes, left_alone, why, seconds, searched_at) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?) "
            "ON CONFLICT (video_id, encoder, quality) DO UPDATE SET recipe = excluded.recipe, "
            "setting = excluded.setting, predicted_size = excluded.predicted_size, "
            "mean = excluded.mean, worst = excluded.worst, probes = excluded.probes, "
            "left_alone = excluded.left_alone, why = excluded.why, seconds = excluded.seconds, "
            "searched_at = excluded.searched_at, "
            # a new search makes another copy: what became of the last one says nothing of it
            "tried = NULL, tried_words = NULL, tried_size = NULL, tried_by = NULL, "
            "tried_at = NULL",
            (
                video_id,
                encoder.name,
                quality,
                recipe(encoder),
                found.setting,
                found.predicted,
                found.mean,
                found.worst,
                json.dumps(search.probes_to_json(found.probes)),
                found.left_alone.words if found.left_alone else None,
                found.left_alone.why if found.left_alone else None,
                found.seconds,
                now.isoformat(),
            ),
        )
