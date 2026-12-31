"""A whole shrink, as a job runs one: measured, made in pieces, checked and put in place, its
progress told step by step from ffmpeg's frames; the copy takes the original's name and times,
the original kept hidden on its own drive, or deleted once the copy is checked when that's
chosen; and put back on asking."""

import itertools
import sqlite3
import sys
import time
from pathlib import Path
from typing import Any

import pytest

from tatami import library, probe, shrink, swap, verify
from tatami.core.encode import Encoder
from tatami.core.media import Media
from tatami.core.pieces import Frames
from tatami.core.progress import STEPS, Progress
from tatami.ffmpeg import Programs, Ran
from tatami.places import QUARANTINE, WORK, Places
from tatami.shrink import Choice
from tatami.system import HIDDEN, Times, attributes, file_times, set_file_times
from tests.media.clips import Clips
from tests.media.helpers import ANY_SAVING, NOW, frame_scores, on_drive, shrunk

pytestmark = pytest.mark.slow

CREATED, ACCESSED, MODIFIED = (
    131_723_568_000_000_000,
    132_065_820_000_000_000,
    132_409_368_000_000_000,
)


def test_a_shrink_replaces_the_original_and_puts_it_back_on_asking(
    conn: sqlite3.Connection,
    programs: Programs,
    encoder: Encoder,
    clips: Clips,
    drive: Path,
    places: Places,
):
    clip = clips.holiday()
    video = on_drive(clip, drive)
    set_file_times(video, Times(CREATED, ACCESSED, MODIFIED))
    told: list[Progress] = []

    outcome = shrunk(conn, programs, video, encoder, places, report=told.append)

    assert outcome.done, outcome.left_alone
    if sys.platform == "win32":  # before anything reads it
        assert file_times(video) == Times(CREATED, ACCESSED, MODIFIED)
    assert outcome.after is not None
    assert outcome.after < outcome.before
    assert outcome.swap is not None
    kept = outcome.swap.quarantine
    assert kept is not None
    assert kept.is_relative_to(drive / QUARANTINE)
    assert kept.read_bytes() == clip.read_bytes()
    if sys.platform == "win32":
        assert attributes(drive / QUARANTINE) & HIDDEN
    assert probe.read(programs, video).tatami is not None
    assert not list((drive / WORK).iterdir())  # its work folder gone

    back = swap.put_back(conn, outcome.swap.id, NOW)

    assert back.state == "put_back"
    assert video.read_bytes() == clip.read_bytes()


def test_progress_is_told_step_by_step_from_the_frames_made(
    conn: sqlite3.Connection,
    programs: Programs,
    encoder: Encoder,
    clips: Clips,
    drive: Path,
    places: Places,
):
    video = on_drive(clips.phone(), drive)
    frames = probe.frames(programs, video, probe.read(programs, video)).count
    told: list[Progress] = []

    shrunk(conn, programs, video, encoder, places, report=told.append)

    steps = [each.step for each in told]
    assert [step for step in STEPS if step in steps] == list(dict.fromkeys(steps))  # in order
    shrinking = [each for each in told if each.step == "shrinking"]
    assert shrinking[-1].done == shrinking[-1].total == frames
    assert all(a.done <= b.done for a, b in itertools.pairwise(shrinking))
    assert shrinking[-1].pieces is not None
    assert shrinking[-1].pieces > 1
    assert shrinking[-1].piece == shrinking[-1].pieces
    assert told[-1] == Progress("swapping", 1, 1)


def test_listing_the_frames_counts_as_shrinking(
    conn: sqlite3.Connection,
    programs: Programs,
    encoder: Encoder,
    clips: Clips,
    drive: Path,
    places: Places,
    monkeypatch: pytest.MonkeyPatch,
):
    """Listing the picture's frames reads the whole file, about 6 s of each of the owner's
    22-minute episodes, and was counted in no step: the time left came out that much short."""
    video = on_drive(clips.holiday(), drive)
    listed, run = probe.frames, shrink.run_decoding
    spent: list[float] = []

    def slow(programs: Programs, path: Path, media: Media) -> Frames:
        began = time.monotonic()
        time.sleep(1.5)
        found = listed(programs, path, media)
        spent.append(time.monotonic() - began)
        return found

    def timed(*args: Any, **kwargs: Any) -> Ran:  # each piece's ffmpeg
        began = time.monotonic()
        ran = run(*args, **kwargs)
        spent.append(time.monotonic() - began)
        return ran

    monkeypatch.setattr(probe, "frames", slow)
    monkeypatch.setattr(shrink, "run_decoding", timed)

    outcome = shrunk(conn, programs, video, encoder, places)

    assert outcome.done, outcome.left_alone
    assert outcome.seconds["shrinking"] >= sum(spent)  # the listing and the pieces, and the join


def test_the_original_is_deleted_once_the_copy_is_checked_when_chosen(
    conn: sqlite3.Connection,
    programs: Programs,
    encoder: Encoder,
    clips: Clips,
    drive: Path,
    places: Places,
):
    video = on_drive(clips.garden(), drive)

    outcome = shrunk(
        conn, programs, video, encoder, places, choice=Choice(keep="delete", least=ANY_SAVING)
    )

    assert outcome.done, outcome.left_alone
    assert outcome.swap is not None
    assert outcome.swap.state == "cleared"
    assert outcome.swap.quarantine is not None
    assert not outcome.swap.quarantine.exists()
    assert probe.read(programs, video).tatami is not None


@pytest.mark.parametrize("clip", ["holiday", "concert"])
def test_a_copy_has_the_originals_frames_as_the_processor_reads_them(
    conn: sqlite3.Connection,
    programs: Programs,
    encoder: Encoder,
    clips: Clips,
    drive: Path,
    places: Places,
    tmp_path: Path,
    clip: str,
):
    """These clips are MPEG-4 with B-frames, which the owner's graphics card reads wrongly
    (moving parts drawn where the frame before had them, in 14 frames of 180): a copy made from
    the card's reading, and checked against it, passed with those frames in it."""
    original = getattr(clips, clip)()
    video = on_drive(original, drive)

    outcome = shrunk(conn, programs, video, encoder, places)

    assert outcome.done, outcome.left_alone
    scores = frame_scores(programs, original, video, tmp_path / "scores")
    wrong = [number for number, score in enumerate(scores) if score < 70]
    assert not wrong, f"frames {wrong} aren't the original's: {[round(scores[n]) for n in wrong]}"


@pytest.mark.parametrize("keep", ["week", "delete"])
def test_an_original_changed_while_its_copy_was_made_stays_as_it_is_now(
    conn: sqlite3.Connection,
    programs: Programs,
    encoder: Encoder,
    clips: Clips,
    drive: Path,
    places: Places,
    keep: swap.Keep,
):
    """A tagger rewrites it, or a better one is put in its place under the same name, while the
    hours of a shrink go by: the copy is of what it was, so it never takes its place."""
    video = on_drive(clips.holiday(), drive)
    newer = b"what the owner put there meanwhile " * 4000

    def report(progress: Progress) -> None:
        if progress.step == "swapping" and progress.done == 0:
            video.write_bytes(newer)  # just as the checked copy is about to go in

    choice = Choice(keep=keep, least=ANY_SAVING)
    outcome = shrunk(conn, programs, video, encoder, places, choice=choice, report=report)

    assert outcome.left_alone is not None
    assert outcome.left_alone.why == "changed"
    assert video.read_bytes() == newer
    assert conn.execute("SELECT COUNT(*) FROM swaps").fetchone()[0] == 0
    assert not (drive / QUARANTINE).exists()
    assert not list((drive / WORK).rglob("copy.*"))  # the copy of what it was is gone


def test_a_checked_copy_waits_for_a_drive_that_went_just_as_it_was_ready(
    conn: sqlite3.Connection,
    programs: Programs,
    encoder: Encoder,
    clips: Clips,
    drive: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
):
    """Its copy is made on another drive, so only the original's goes: the hours of work done are
    kept, and the copy is put in place once the drive is back."""
    video = on_drive(clips.holiday(), drive)
    places = Places(root_of=lambda _: tmp_path / "Copies")
    choice = Choice(folder=tmp_path / "Copies" / "Small", least=ANY_SAVING)
    away = tmp_path / "away.mkv"
    steps: list[str] = []

    def connected(_path: str) -> bool:
        return not away.exists()

    def goes(progress: Progress) -> None:
        if progress.step == "swapping" and progress.done == 0:
            video.rename(away)

    monkeypatch.setattr(library, "connected", connected)
    first = shrunk(conn, programs, video, encoder, places, choice=choice, report=goes)
    assert first.left_alone is not None
    assert (first.left_alone.why, first.left_alone.final) == ("offline", False)

    away.rename(video)
    second = shrunk(
        conn, programs, video, encoder, places, choice=choice,
        report=lambda progress: steps.append(progress.step),
    )  # fmt: skip

    assert second.done, second.left_alone
    assert set(steps) == {"swapping"}  # neither made nor checked again
    assert (tmp_path / "Copies" / "Small" / video.name).is_file()


def test_a_copy_whose_drive_goes_as_its_checked_isnt_judged(
    conn: sqlite3.Connection,
    programs: Programs,
    encoder: Encoder,
    clips: Clips,
    drive: Path,
    places: Places,
    monkeypatch: pytest.MonkeyPatch,
):
    """What can't be read as the cable comes loose isn't a copy that differs, nor kept as one: the
    video waits for its drive, and its copy is checked again once it's back."""
    video = on_drive(clips.holiday(), drive)
    away = drive.with_name("away")
    steps: list[str] = []
    run = verify.run

    def connected(_path: str) -> bool:
        return drive.exists()

    def goes(*command: Any, **named: Any) -> Ran:
        if not steps:
            drive.rename(away)
            steps.append("unplugged")
        return run(*command, **named)

    monkeypatch.setattr(library, "connected", connected)
    monkeypatch.setattr(verify, "run", goes)
    first = shrunk(conn, programs, video, encoder, places)
    assert first.left_alone is not None
    assert (first.left_alone.why, first.left_alone.final) == ("offline", False)
    assert conn.execute("SELECT tried FROM searches").fetchone()["tried"] is None

    away.rename(drive)
    second = shrunk(
        conn, programs, video, encoder, places,
        report=lambda progress: steps.append(progress.step),
    )  # fmt: skip

    assert second.done, second.left_alone
    assert "measuring" not in steps


def test_an_original_gone_while_its_copy_was_made_is_left_alone_as_gone(
    conn: sqlite3.Connection,
    programs: Programs,
    encoder: Encoder,
    clips: Clips,
    drive: Path,
    places: Places,
):
    video = on_drive(clips.holiday(), drive)

    def report(progress: Progress) -> None:
        if progress.step == "swapping" and progress.done == 0:
            video.unlink()

    outcome = shrunk(conn, programs, video, encoder, places, report=report)

    assert outcome.left_alone is not None
    assert outcome.left_alone.why == "gone"
    assert not video.exists()  # the copy doesn't take the name of a video the owner removed
    assert not list((drive / WORK).rglob("copy.*"))
