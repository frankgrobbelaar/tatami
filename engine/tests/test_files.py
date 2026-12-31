"""A file's times and attributes, and where Tatami keeps its work and the originals it keeps."""

import hashlib
import subprocess
import sys
import time
from collections.abc import Callable
from datetime import date
from pathlib import Path

import pytest

from tatami.places import QUARANTINE, WORK, PlaceError, Places
from tatami.system import (
    HIDDEN,
    READ_ONLY,
    Times,
    attributes,
    file_times,
    in_use,
    set_attributes,
    set_file_times,
    volume_of,
    writable,
)
from tests.working import Letters

windows = pytest.mark.skipif(sys.platform != "win32", reason="Windows' own file times")

# 2018-06-01 12:00, 2019-07-02 13:00 and 2020-08-03 14:00, in 100 ns steps since 1601
CREATED, ACCESSED, MODIFIED = (
    131_723_568_000_000_000,
    132_065_820_000_000_000,
    132_409_368_000_000_000,
)
_GENERIC_READ = 0x80000000
_SHARE_READ = 0x1
_OPEN_EXISTING = 3


@windows
def test_a_files_three_times_can_be_given_to_another(tmp_path: Path):
    original = tmp_path / "Concert 2018.mkv"
    original.write_bytes(b"original")
    set_file_times(original, Times(CREATED, ACCESSED, MODIFIED))
    copy = tmp_path / "copy.mkv"
    copy.write_bytes(b"copy")

    set_file_times(copy, file_times(original))

    assert file_times(copy) == Times(CREATED, ACCESSED, MODIFIED)


@windows
def test_attributes_are_read_and_given_and_read_only_comes_off_to_move(tmp_path: Path):
    path = tmp_path / "Concert 2018.mkv"
    path.write_bytes(b"x")

    set_attributes(path, HIDDEN | READ_ONLY)

    assert attributes(path) & (HIDDEN | READ_ONLY) == HIDDEN | READ_ONLY
    writable(path)
    assert attributes(path) & READ_ONLY == 0
    assert attributes(path) & HIDDEN == HIDDEN


@windows
def test_a_file_open_in_another_program_is_in_use(tmp_path: Path):
    path = tmp_path / "Concert 2018.mkv"
    path.write_bytes(b"x")
    holder = subprocess.Popen(
        [sys.executable, "-c", _HOLD, str(path)], stdout=subprocess.PIPE, text=True
    )
    try:
        assert holder.stdout is not None
        assert holder.stdout.readline().strip() == "open"
        assert in_use(path)
    finally:
        holder.kill()
        holder.wait()
    assert _soon(lambda: not in_use(path))  # once Windows has closed what the program held


def _soon(check: Callable[[], bool], within: float = 5.0) -> bool:
    ends = time.monotonic() + within
    while not check():
        if time.monotonic() > ends:
            return False
        time.sleep(0.05)
    return True


# A player holding a file open, letting others read it but not move it.
_HOLD = f"""
import ctypes, sys, time
kernel = ctypes.WinDLL("kernel32", use_last_error=True)
kernel.CreateFileW.restype = ctypes.c_void_p
handle = kernel.CreateFileW(
    sys.argv[1], {_GENERIC_READ}, {_SHARE_READ}, None, {_OPEN_EXISTING}, 0, None
)
print("open", flush=True)
time.sleep(60)
"""


@windows
def test_the_volume_a_path_is_on(tmp_path: Path):
    assert volume_of(tmp_path / "Concert 2018.mkv") == Path(tmp_path.anchor)


def test_work_goes_in_the_drives_top_folder_hidden(tmp_path: Path):
    drive = tmp_path / "drive"
    video = drive / "Videos" / "Holidays" / "Concert 2018.mkv"
    places = Places(root_of=lambda _: drive)

    work = places.work_folder(video, video)

    assert work.parent == drive / WORK
    assert work == places.work_folder(video, video)  # found again after a stop
    assert work != places.work_folder(video.with_name("Garden 2020.mkv"), video)
    if sys.platform == "win32":
        assert attributes(drive / WORK) & HIDDEN


def test_an_original_is_kept_by_day_at_its_path_on_the_drive(tmp_path: Path):
    drive = tmp_path / "drive"
    video = drive / "Videos" / "Holidays" / "Concert 2018.mkv"

    kept = Places(root_of=lambda _: drive).quarantine_path(video, date(2026, 12, 22))

    assert kept == drive / QUARANTINE / "2026-12-22" / "Videos" / "Holidays" / "Concert 2018.mkv"


def test_where_the_top_folder_cant_be_written_the_videos_own_folder_holds_it(tmp_path: Path):
    blocked = tmp_path / "blocked"
    blocked.write_bytes(b"a file, not a folder: nothing can go in it")
    video = tmp_path / "Videos" / "Concert 2018.mkv"
    video.parent.mkdir()

    places = Places(root_of=lambda _: blocked)

    assert places.work_folder(video, video).parent == video.parent / WORK
    kept = places.quarantine_path(video, date(2026, 12, 22))
    assert kept == video.parent / QUARANTINE / "2026-12-22" / "Concert 2018.mkv"


def test_work_is_found_again_when_its_drive_has_another_letter(letters: Letters):
    """A film part done when its disk was unplugged carries on, whatever letter it has next."""
    top = letters.plug("E", "1A2B-3C4D")
    work = letters.places().work_folder(*[top / "Videos" / "Concert 2018.mkv"] * 2)
    work.mkdir()
    (work / "piece0000.nut").write_bytes(b"\0")
    letters.unplug("E")
    now = letters.plug("M", "1A2B-3C4D")

    found = letters.places().work_folder(*[now / "Videos" / "Concert 2018.mkv"] * 2)

    assert found.parent == now / WORK
    assert (found / "piece0000.nut").is_file()


def test_work_named_by_its_drives_letter_too_is_found(tmp_path: Path):
    """As Tatami 0.5.3 and before named it."""
    video = tmp_path / "Videos" / "Concert 2018.mkv"
    before = hashlib.sha256(str(video).casefold().encode()).hexdigest()[:16]
    (tmp_path / WORK / before).mkdir(parents=True)
    (tmp_path / WORK / before / "piece0000.nut").write_bytes(b"\0")

    work = Places(root_of=lambda _: tmp_path).work_folder(video, video)

    assert (work / "piece0000.nut").is_file()
    assert [each.name for each in (tmp_path / WORK).iterdir()] == [work.name]


def test_nowhere_to_write_says_so(tmp_path: Path):
    blocked = tmp_path / "blocked"
    blocked.write_bytes(b"x")

    with pytest.raises(PlaceError):
        Places(root_of=lambda _: blocked).work_folder(blocked / "a.mkv", blocked / "a.mkv")


def test_writable_leaves_a_path_as_it_is_when_it_isnt_read_only(tmp_path: Path):
    path = tmp_path / "a.mkv"
    path.write_bytes(b"x")

    assert writable(path) == path
    path.unlink()
