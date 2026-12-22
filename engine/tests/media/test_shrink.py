"""A whole shrink, as a job runs one: measured, made in pieces, checked and put in place, its
progress told step by step from ffmpeg's frames; the copy takes the original's name and times,
the original kept hidden on its own drive, or deleted once the copy is checked when that's
chosen; and put back on asking."""

import itertools
import sqlite3
import sys
from pathlib import Path

import pytest

from tatami import probe, swap
from tatami.core.encode import Encoder
from tatami.core.progress import STEPS, Progress
from tatami.ffmpeg import Programs
from tatami.places import QUARANTINE, WORK, Places
from tatami.shrink import Choice
from tatami.system import HIDDEN, Times, attributes, file_times, set_file_times
from tests.media.clips import Clips
from tests.media.helpers import ANY_SAVING, NOW, on_drive, shrunk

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
