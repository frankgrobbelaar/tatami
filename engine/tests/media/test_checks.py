"""The checks refuse a copy that isn't right, so it never takes its original's place: one a track
short, cut short, without its chapters, with a label changed, damaged, worse to look at, or no
smaller. A copy that falls short on the check's fresh windows is made once more, as much better
as they need, then the video is left alone."""

import shutil
import sqlite3
import subprocess
from collections.abc import Callable
from pathlib import Path

import pytest

from tatami import probe, verify
from tatami.core.choices import TARGETS
from tatami.core.encode import Encoder, on_grid, picture_options
from tatami.core.media import Media
from tatami.core.pieces import Keeping
from tatami.core.progress import Progress
from tatami.core.search import setting_again
from tatami.ffmpeg import Programs
from tatami.places import WORK, Places
from tatami.shrink import Choice
from tatami.verify import Verdict
from tests.media.clips import Clips
from tests.media.helpers import ANY_SAVING, ignore, never, on_drive, shrunk

pytestmark = pytest.mark.slow


@pytest.fixture
def made(
    conn: sqlite3.Connection,
    programs: Programs,
    encoder: Encoder,
    clips: Clips,
    drive: Path,
    places: Places,
    tmp_path: Path,
) -> Path:
    """A good copy of the concert, saved beside it."""
    video = on_drive(clips.concert(), drive)
    saved = tmp_path / "Smaller"
    outcome = shrunk(
        conn, programs, video, encoder, places, choice=Choice(folder=saved, least=ANY_SAVING)
    )
    assert outcome.done, outcome.left_alone
    return saved / video.name


def _remux(programs: Programs, copy: Path, out: Path, *options: str) -> Path:
    """The copy changed as `options` say, and in nothing else. A track's marks set by hand (the
    first sound's, as it was) keep ffmpeg from marking the first of two subtitles default, as it
    does when none of a kind is (Tatami's own mux sets every track's)."""
    command = [*programs.ffmpeg, "-nostdin", "-v", "error", "-y", "-i", str(copy), *options]
    kept = ("-disposition:a:0", "default", str(out))
    subprocess.run([*command, *kept], check=True, timeout=120, capture_output=True)
    return out


def _verdict(
    programs: Programs,
    clips: Clips,
    copy: Path,
    encoder: Encoder,
    tmp_path: Path,
    *,
    least: float = ANY_SAVING,
) -> Verdict:
    original = clips.concert()
    media = probe.read(programs, original)
    frames = probe.frames(programs, original, media).count
    return verify.verify(
        programs, original, media, copy, encoder.format,
        target=93.0, frames=frames, least=least, work=tmp_path / "check",
    )  # fmt: skip


def test_a_good_copy_passes(
    programs: Programs, clips: Clips, made: Path, encoder: Encoder, tmp_path: Path
):
    verdict = _verdict(programs, clips, made, encoder, tmp_path)

    assert verdict.passed, verdict
    assert verdict.worst is not None
    assert verdict.worst >= 92.0


def test_a_copy_timed_to_the_millisecond_plays_cleanly(
    conn: sqlite3.Connection,
    programs: Programs,
    encoder: Encoder,
    clips: Clips,
    drive: Path,
    places: Places,
):
    """Frames 33 and 34 ms apart in a video that says 30 a second: decoding the copy whole at
    30 a second put two frames on one tick ("non monotonically increasing dts"), which left
    a sixth of the owner's 480p episodes alone. Each frame is decoded at its own time."""
    video = on_drive(clips.by_the_millisecond(), drive)

    outcome = shrunk(conn, programs, video, encoder, places)

    assert outcome.done, outcome.left_alone


@pytest.mark.parametrize(
    ("options", "said"),
    [
        (("-map", "0", "-map", "-0:a:1", "-c", "copy"), "tracks, not"),
        (("-map", "0", "-c", "copy", "-t", "4"), "lasts"),
        (("-map", "0", "-c", "copy", "-map_chapters", "-1"), "chapters"),
        (("-map", "0", "-c", "copy", "-metadata:s:a:0", "language=fre"), "language"),
        (("-map", "0", "-c", "copy", "-disposition:s:0", "0"), "forced"),
    ],
)
def test_a_copy_that_differs_is_refused(
    programs: Programs,
    clips: Clips,
    made: Path,
    encoder: Encoder,
    tmp_path: Path,
    options: tuple[str, ...],
    said: str,
):
    wrong = _remux(programs, made, tmp_path / "wrong.mkv", *options)

    verdict = _verdict(programs, clips, wrong, encoder, tmp_path)

    assert not verdict.passed
    assert any(said in problem for problem in verdict.problems), verdict.problems


def test_a_damaged_copy_is_refused(
    programs: Programs, clips: Clips, made: Path, encoder: Encoder, tmp_path: Path
):
    damaged = tmp_path / "damaged.mkv"
    shutil.copy2(made, damaged)
    data = bytearray(damaged.read_bytes())
    middle = len(data) // 2
    data[middle : middle + 4096] = bytes(4096)
    damaged.write_bytes(bytes(data))

    verdict = _verdict(programs, clips, damaged, encoder, tmp_path)

    assert not verdict.passed
    assert verdict.problems


def test_a_copy_worse_to_look_at_is_refused(
    programs: Programs, clips: Clips, made: Path, encoder: Encoder, tmp_path: Path
):
    worse = _remux(
        programs, made, tmp_path / "worse.mkv",
        "-map", "0", "-c", "copy", *picture_options(encoder, encoder.highest),
    )  # fmt: skip

    verdict = _verdict(programs, clips, worse, encoder, tmp_path)

    assert not verdict.look_kept
    assert verdict.worst is not None
    assert verdict.worst < 92.0


def test_a_copy_that_saves_too_little_is_refused(
    programs: Programs, clips: Clips, made: Path, encoder: Encoder, tmp_path: Path
):
    verdict = _verdict(programs, clips, made, encoder, tmp_path, least=0.99)

    assert not verdict.smaller
    assert not verdict.passed


class _FallsShort:
    """`verify`, saying the look fell short on the fresh windows the first `times` times."""

    def __init__(self, times: int) -> None:
        self.times = times
        self.asked = 0
        self._real = verify.verify

    def __call__(
        self,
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
        report: Callable[[Progress], None] = ignore,
        stop: Callable[[], bool] = never,
        keeping: Keeping | None = None,
    ) -> Verdict:
        found = self._real(
            programs, original, media, copy, new_codec,
            target=target, frames=frames, least=least, work=work, report=report, stop=stop,
            keeping=keeping,
        )  # fmt: skip
        self.asked += 1
        if self.asked <= self.times:
            return Verdict(found.problems, found.mean, 80.0, look_kept=False, smaller=True)
        return found


def test_a_copy_short_on_fresh_windows_is_made_once_more_as_much_better_as_they_need(
    conn: sqlite3.Connection,
    programs: Programs,
    encoder: Encoder,
    clips: Clips,
    drive: Path,
    places: Places,
    monkeypatch: pytest.MonkeyPatch,
):
    short = _FallsShort(1)
    monkeypatch.setattr(verify, "verify", short)
    video = on_drive(clips.holiday(), drive)

    outcome = shrunk(conn, programs, video, encoder, places)

    (found,) = conn.execute("SELECT setting FROM searches").fetchone()
    assert outcome.done, outcome.left_alone
    better = setting_again(encoder, found, 80.0, TARGETS["same"])
    assert outcome.setting == better
    assert better < on_grid(encoder, found - encoder.notch)  # more than a notch
    assert short.asked == 2


def test_short_again_the_video_is_left_alone(
    conn: sqlite3.Connection,
    programs: Programs,
    encoder: Encoder,
    clips: Clips,
    drive: Path,
    places: Places,
    monkeypatch: pytest.MonkeyPatch,
):
    short = _FallsShort(2)
    monkeypatch.setattr(verify, "verify", short)
    clip = clips.holiday()
    video = on_drive(clip, drive)

    outcome = shrunk(conn, programs, video, encoder, places)

    assert outcome.left_alone is not None
    assert outcome.left_alone.why == "look"
    assert short.asked == 2
    assert video.read_bytes() == clip.read_bytes()
    assert not list((drive / WORK).iterdir())
