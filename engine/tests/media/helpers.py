"""Small things the tests that run ffmpeg use: a video put on the test's drive, a stop asked at a
chosen moment, and the comparison that says a copy kept every frame where it was."""

import json
import shutil
import sqlite3
import subprocess
from collections.abc import Callable
from datetime import datetime
from fractions import Fraction
from pathlib import Path

from tatami import probe
from tatami.core.encode import Encoder
from tatami.core.media import Media
from tatami.core.pieces import carried_tracks
from tatami.core.progress import Progress
from tatami.ffmpeg import Programs
from tatami.places import Places
from tatami.shrink import Choice, Outcome, shrink

NOW = datetime(2026, 12, 22, 23, 30).astimezone()
MS = Fraction(1, 1000)
# Small clips' copies save little next to their tracks, and a test picture may save less: any
# saving does.
ANY_SAVING = 0.0


def on_drive(clip: Path, drive: Path) -> Path:
    """A copy of a clip in the drive's Videos folder, for a shrink to replace."""
    path = drive / "Videos" / clip.name
    shutil.copy2(clip, path)
    return path


def ignore(_progress: Progress) -> None:
    pass


def never() -> bool:
    return False


def stop_when(
    wanted: Callable[[Progress], bool],
) -> tuple[Callable[[Progress], None], Callable[[], bool]]:
    """A report and a stop: the stop says yes from the first progress `wanted` likes on."""
    asked = [False]

    def report(progress: Progress) -> None:
        if wanted(progress):
            asked[0] = True

    return report, lambda: asked[0]


def shrunk(
    conn: sqlite3.Connection,
    programs: Programs,
    path: Path,
    encoder: Encoder,
    places: Places,
    *,
    choice: Choice | None = None,
    report: Callable[[Progress], None] = ignore,
    stop: Callable[[], bool] = never,
    keeps_hdr10: bool = True,
    every: float = 1.0,
) -> Outcome:
    """`shrink` as the tests want it: pieces of about a second, any saving worth it."""
    return shrink(
        conn, programs, path, choice or Choice(least=ANY_SAVING), encoder,
        keeps_hdr10=keeps_hdr10, places=places, now=lambda: NOW, report=report, stop=stop,
        every=every,
    )  # fmt: skip


def same_frames(programs: Programs, original: Path, copy: Path) -> tuple[Media, Media]:
    """Asserts the copy has every frame of the original's picture, each within a millisecond of
    its time, and each track starting where it did (the sound in step with the picture)."""
    before, after = probe.read(programs, original), probe.read(programs, copy)
    assert before.video is not None
    assert after.video is not None
    old, new = probe.frames(programs, original, before), probe.frames(programs, copy, after)
    assert new.count == old.count
    gaps = [
        abs(a * old.time_base - b * new.time_base)
        for a, b in zip(old.times, new.times, strict=True)
    ]
    assert max(gaps) <= MS
    for was, now in zip(carried_tracks(before), carried_tracks(after), strict=True):
        if was.start is not None and was.kind in ("video", "audio"):
            assert now.start is not None
            assert abs(was.start - now.start) <= MS, f"track {was.index} moved"
    return before, after


def frame_scores(programs: Programs, original: Path, copy: Path, work: Path) -> list[float]:
    """VMAF of each frame of the copy's picture against the original's, both read on the
    processor: how a copy is told from one made from frames a graphics card misread."""
    work.mkdir(parents=True, exist_ok=True)
    lined_up = "setpts=N/TB,format=yuv420p10le"
    graph = (
        f"[0:v:0]{lined_up}[d];[1:v:0]{lined_up}[r];"
        "[d][r]libvmaf=model=version=vmaf_v0.6.1:log_fmt=json:log_path=frames.json[scored]"
    )
    subprocess.run(
        [
            *programs.ffmpeg, "-nostdin", "-v", "error", "-i", str(copy), "-i", str(original),
            "-filter_complex", graph, "-map", "[scored]", "-f", "null", "-",
        ],
        cwd=work, check=True, capture_output=True,
    )  # fmt: skip
    found = json.loads((work / "frames.json").read_text(encoding="utf-8"))
    return [float(frame["metrics"]["vmaf"]) for frame in found["frames"]]
