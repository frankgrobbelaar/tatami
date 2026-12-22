"""A shrink stopped at any moment carries on where it stopped and comes out exact: the same frames
at the same times, the sound in step, whether the picture's rate is constant (29.97 in an MP4,
with B-frames) or varies (an MKV). A stop kills ffmpeg and drops only the piece unfinished."""

import json
import random
import sqlite3
from pathlib import Path
from typing import NoReturn

import pytest

from tatami import swap
from tatami.core.encode import Encoder
from tatami.core.manifest import Manifest, from_json
from tatami.core.progress import Progress
from tatami.ffmpeg import Programs, Stopped
from tatami.places import WORK, Places
from tatami.shrink import Choice
from tests.media.clips import Clips
from tests.media.helpers import ANY_SAVING, on_drive, same_frames, shrunk, stop_when

pytestmark = pytest.mark.slow


def _work(drive: Path) -> Path:
    (folder,) = (drive / WORK).iterdir()
    return folder


def _manifest(drive: Path) -> Manifest:
    found = from_json(json.loads((_work(drive) / "manifest.json").read_text(encoding="utf-8")))
    assert found is not None
    return found


@pytest.mark.parametrize("seed", [1, 2, 3])
@pytest.mark.parametrize("which", ["holiday", "phone"])
def test_stopped_between_pieces_it_carries_on_exactly(
    conn: sqlite3.Connection,
    programs: Programs,
    encoder: Encoder,
    clips: Clips,
    drive: Path,
    places: Places,
    tmp_path: Path,
    which: str,
    seed: int,
):
    clip = clips.holiday() if which == "holiday" else clips.phone()
    video = on_drive(clip, drive)
    after = random.Random(seed).randint(1, 4)  # noqa: S311 - a moment to stop at, not a secret
    report, stop = stop_when(lambda each: each.step == "shrinking" and (each.piece or 0) > after)
    saved = tmp_path / "Smaller"
    choice = Choice(folder=saved, least=ANY_SAVING)

    with pytest.raises(Stopped):
        shrunk(conn, programs, video, encoder, places, choice=choice, report=report, stop=stop)

    manifest = _manifest(drive)
    assert 0 < len(manifest.done) < len(manifest.pieces)  # those made kept, the rest to make
    assert not list(_work(drive).glob("*.part"))  # nothing unfinished left behind
    outcome = shrunk(conn, programs, video, encoder, places, choice=choice)

    assert outcome.done, outcome.left_alone
    same_frames(programs, clip, saved / clip.name)
    assert not (drive / WORK).exists() or not list((drive / WORK).iterdir())


def test_a_piece_cut_short_or_damaged_is_made_again(
    conn: sqlite3.Connection,
    programs: Programs,
    encoder: Encoder,
    clips: Clips,
    drive: Path,
    places: Places,
    tmp_path: Path,
):
    clip = clips.holiday()
    video = on_drive(clip, drive)
    report, stop = stop_when(lambda each: each.step == "shrinking" and (each.piece or 0) > 2)
    choice = Choice(folder=tmp_path / "Smaller", least=ANY_SAVING)
    with pytest.raises(Stopped):
        shrunk(conn, programs, video, encoder, places, choice=choice, report=report, stop=stop)
    work = _work(drive)
    # what a kill mid-piece leaves (an unfinished .part), and a finished piece damaged since
    (work / "piece0002.nut.part").write_bytes(b"half a piece")
    with (work / "piece0001.nut").open("r+b") as made:
        made.truncate(1000)

    outcome = shrunk(conn, programs, video, encoder, places, choice=choice)

    assert outcome.done, outcome.left_alone
    same_frames(programs, clip, tmp_path / "Smaller" / clip.name)


def test_a_stop_during_the_check_keeps_the_pieces_and_checks_again(
    conn: sqlite3.Connection,
    programs: Programs,
    encoder: Encoder,
    clips: Clips,
    drive: Path,
    places: Places,
):
    clip = clips.phone()
    video = on_drive(clip, drive)
    shrinking: list[Progress] = []
    report, stop = stop_when(lambda each: each.step == "checking")

    def told(progress: Progress) -> None:
        if progress.step == "shrinking":
            shrinking.append(progress)
        report(progress)

    with pytest.raises(Stopped):
        shrunk(conn, programs, video, encoder, places, report=told, stop=stop)
    made = len(shrinking)
    shrinking.clear()

    outcome = shrunk(conn, programs, video, encoder, places, report=told)

    assert made > 0
    assert outcome.done, outcome.left_alone
    assert outcome.swap is not None
    assert shrinking == []  # no piece made twice: they were all kept
    assert outcome.swap.quarantine is not None
    same_frames(programs, outcome.swap.quarantine, video)


def test_a_shrink_resumed_after_its_check_passed_still_says_how_it_looks(
    conn: sqlite3.Connection,
    programs: Programs,
    encoder: Encoder,
    clips: Clips,
    drive: Path,
    places: Places,
    monkeypatch: pytest.MonkeyPatch,
):
    video = on_drive(clips.phone(), drive)

    class CrashError(Exception):
        """Tatami stopping between the check and the swap."""

    real = swap.replace

    def crash(*_args: object, **_kwargs: object) -> NoReturn:
        raise CrashError

    monkeypatch.setattr(swap, "replace", crash)
    with pytest.raises(CrashError):
        shrunk(conn, programs, video, encoder, places)
    monkeypatch.setattr(swap, "replace", real)

    outcome = shrunk(conn, programs, video, encoder, places)

    assert outcome.done, outcome.left_alone
    assert outcome.mean is not None  # kept in the manifest when the check passed
    assert outcome.worst is not None
