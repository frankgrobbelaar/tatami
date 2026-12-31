"""Putting a checked copy in its original's place, and the original back, journaled so a crash at
any step is finished or undone at the next start."""

import json
import sqlite3
import subprocess
import sys
from datetime import datetime, timedelta
from pathlib import Path

import pytest

from tatami import quarantine, swap
from tatami.places import QUARANTINE, Places
from tatami.swap import InUseError, SwapError
from tatami.system import HIDDEN, Times, attributes, file_times, set_attributes, set_file_times

NOW = datetime(2026, 12, 22, 23, 30).astimezone()
CREATED, ACCESSED, MODIFIED = (
    131_723_568_000_000_000,
    132_065_820_000_000_000,
    132_409_368_000_000_000,
)
ORIGINAL = b"the original, bigger" * 50
COPY = b"the copy" * 20


@pytest.fixture
def drive(tmp_path: Path) -> Path:
    return tmp_path / "drive"


@pytest.fixture
def places(drive: Path) -> Places:
    return Places(root_of=lambda _: drive)


def _video(drive: Path, *, hidden: bool = False) -> tuple[Path, Path]:
    """An original with its times, and a smaller copy in a work folder."""
    original = drive / "Videos" / "Holidays" / "Concert 2018.mkv"
    original.parent.mkdir(parents=True)
    original.write_bytes(ORIGINAL)
    set_file_times(original, Times(CREATED, ACCESSED, MODIFIED))
    if hidden:
        set_attributes(original, HIDDEN)
    copy = drive / ".tatami-work" / "f00d" / "copy.mkv"
    copy.parent.mkdir(parents=True)
    copy.write_bytes(COPY)
    return original, copy


def test_the_copy_takes_the_originals_place_name_times_and_attributes(
    conn: sqlite3.Connection, drive: Path, places: Places
):
    original, copy = _video(drive, hidden=sys.platform == "win32")

    done = swap.replace(conn, original, copy, keep="week", now=NOW, places=places)

    if sys.platform == "win32":  # before reading it, which marks it accessed
        assert file_times(original) == Times(CREATED, ACCESSED, MODIFIED)
        assert attributes(original) & HIDDEN
        assert attributes(drive / QUARANTINE) & HIDDEN
    assert original.read_bytes() == COPY
    assert not copy.exists()
    assert done.state == "done"
    kept = drive / QUARANTINE / "2026-12-22" / "Videos" / "Holidays" / "Concert 2018.mkv"
    assert done.quarantine == kept
    assert kept.read_bytes() == ORIGINAL


@pytest.mark.skipif(sys.platform != "win32", reason="Windows keeps when a file was last opened")
def test_the_copy_and_the_original_take_its_last_opening_from_before_tatami_read_it(
    conn: sqlite3.Connection, drive: Path, places: Places
):
    original, copy = _video(drive)
    read = ACCESSED + 3_600 * 10**7  # an hour later: Tatami reading it, as a shrink does
    set_file_times(original, Times(CREATED, read, MODIFIED))

    done = swap.replace(
        conn, original, copy, keep="week", now=NOW, places=places, accessed=ACCESSED
    )

    assert file_times(original) == Times(CREATED, ACCESSED, MODIFIED)
    assert done.quarantine is not None
    assert file_times(done.quarantine) == Times(CREATED, ACCESSED, MODIFIED)


def test_the_original_deleted_once_the_copy_is_in_place_when_chosen(
    conn: sqlite3.Connection, drive: Path, places: Places
):
    original, copy = _video(drive)

    done = swap.replace(conn, original, copy, keep="delete", now=NOW, places=places)

    assert original.read_bytes() == COPY
    assert done.state == "cleared"
    assert done.quarantine is not None
    assert not done.quarantine.exists()
    assert not (drive / QUARANTINE / "2026-12-22").exists()  # emptied folders go too
    with pytest.raises(SwapError, match="isn't kept any more"):
        swap.put_back(conn, done.id, NOW)


def test_saved_to_a_folder_the_original_is_untouched(
    conn: sqlite3.Connection, drive: Path, tmp_path: Path
):
    original, copy = _video(drive)
    target = tmp_path / "Smaller" / "Holidays" / "Concert 2018.mkv"

    done = swap.save_to(conn, original, copy, target, NOW)

    assert original.read_bytes() == ORIGINAL
    assert target.read_bytes() == COPY
    assert done.state == "done"
    if sys.platform == "win32":
        assert file_times(target).modified == MODIFIED
    with pytest.raises(SwapError, match="there already"):
        swap.save_to(conn, original, target, target, NOW)


def test_put_back_returns_the_original_and_deletes_tatamis_copy(
    conn: sqlite3.Connection, drive: Path, places: Places
):
    original, copy = _video(drive)
    done = swap.replace(conn, original, copy, keep="week", now=NOW, places=places)

    back = swap.put_back(conn, done.id, NOW)

    if sys.platform == "win32":
        assert file_times(original) == Times(CREATED, ACCESSED, MODIFIED)
    assert back.state == "put_back"
    assert original.read_bytes() == ORIGINAL
    assert done.quarantine is not None
    assert not done.quarantine.exists()
    assert not (drive / QUARANTINE / "2026-12-22").exists()  # emptied folders go too
    assert swap.put_back(conn, done.id, NOW).state == "put_back"  # asked twice: nothing more


def test_put_back_leaves_the_days_other_originals_where_they_are(
    conn: sqlite3.Connection, drive: Path, places: Places
):
    original, copy = _video(drive)
    done = swap.replace(conn, original, copy, keep="week", now=NOW, places=places)
    assert done.quarantine is not None
    other = done.quarantine.with_name("Garden 2020.mkv")
    other.write_bytes(b"another original")

    swap.put_back(conn, done.id, NOW)

    assert other.read_bytes() == b"another original"
    assert not (drive / ".tatami-work" / "f00d" / "copy.mkv").exists()


def test_tatami_knows_its_copies_by_the_journal(
    conn: sqlite3.Connection, drive: Path, places: Places
):
    original, copy = _video(drive)
    swap.replace(conn, original, copy, keep="week", now=NOW, places=places)

    assert swap.made_by_tatami(conn, original, len(COPY))
    assert not swap.made_by_tatami(conn, original, len(ORIGINAL))
    latest = swap.latest(conn, original)
    assert latest is not None
    assert latest.kind == "replace"


@pytest.mark.skipif(sys.platform != "win32", reason="Windows' file sharing")
def test_an_original_open_in_another_program_isnt_moved(
    conn: sqlite3.Connection, drive: Path, places: Places
):
    original, copy = _video(drive)
    holder = subprocess.Popen(
        [sys.executable, "-c", _HOLD, str(original)], stdout=subprocess.PIPE, text=True
    )
    try:
        assert holder.stdout is not None
        holder.stdout.readline()
        with pytest.raises(InUseError):
            swap.replace(conn, original, copy, keep="week", now=NOW, places=places)
    finally:
        holder.kill()
        holder.wait()
    assert original.read_bytes() == ORIGINAL
    assert conn.execute("SELECT COUNT(*) FROM swaps").fetchone()[0] == 0


_HOLD = """
import ctypes, sys, time
kernel = ctypes.WinDLL("kernel32", use_last_error=True)
kernel.CreateFileW.restype = ctypes.c_void_p
kernel.CreateFileW(sys.argv[1], 0x80000000, 1, None, 3, 0, None)
print("open", flush=True)
time.sleep(60)
"""

# A swap that dies at a chosen step, as a crash or a power cut would end it: the engine's
# process ends there and then (os._exit), with nothing tidied.
_DIES = """
import json, os, pathlib, sys
from contextlib import closing
from datetime import datetime
from tatami import db, swap, system
from tatami.places import Places

system.volumes = dict  # no real drive's, as in the test
where, step, keep = json.loads(sys.argv[1]), sys.argv[2], sys.argv[3]
real_rename, real_unlink = pathlib.Path.rename, pathlib.Path.unlink
renamed = 0

def rename(self, target):
    global renamed
    if (step, renamed) in (("before_aside", 0), ("before_in_place", 1)):
        os._exit(3)
    renamed += 1
    return real_rename(self, target)

def unlink(self, missing_ok=False):
    if step == "before_delete" and ".tatami-quarantine" in self.parts and self.suffix == ".mkv":
        os._exit(3)
    return real_unlink(self, missing_ok=missing_ok)

pathlib.Path.rename, pathlib.Path.unlink = rename, unlink
if step == "before_dressed":
    swap._finish = lambda *_args, **_kwargs: os._exit(3)
drive = pathlib.Path(where["drive"])
with closing(db.connect(pathlib.Path(where["db"]))) as conn:
    swap.replace(
        conn, pathlib.Path(where["original"]), pathlib.Path(where["copy"]), keep=keep,
        now=datetime.fromisoformat(where["now"]), places=Places(root_of=lambda _: drive),
    )
"""


@pytest.mark.parametrize(
    ("step", "keep", "state", "in_place"),
    [
        ("before_aside", "week", "failed", ORIGINAL),
        ("before_in_place", "week", "done", COPY),
        ("before_dressed", "week", "done", COPY),
        ("before_delete", "delete", "cleared", COPY),
    ],
)
def test_a_swap_killed_at_any_step_is_finished_or_undone_at_the_next_start(
    conn: sqlite3.Connection,
    drive: Path,
    tmp_path: Path,
    step: str,
    keep: str,
    state: str,
    in_place: bytes,
):
    original, copy = _video(drive)
    where = {
        "drive": str(drive),
        "db": str(tmp_path / "Tatami" / "tatami.db"),
        "original": str(original),
        "copy": str(copy),
        "now": NOW.isoformat(),
    }
    died = subprocess.run(
        [sys.executable, "-c", _DIES, json.dumps(where), step, keep], check=False, timeout=60
    )
    assert died.returncode == 3

    settled = swap.recover(conn, NOW)

    assert [each.state for each in settled] == [state]
    if sys.platform == "win32":
        assert file_times(original) == Times(CREATED, ACCESSED, MODIFIED)
    assert original.read_bytes() == in_place
    kept = settled[0].quarantine
    assert kept is not None
    if state == "done":
        assert kept.read_bytes() == ORIGINAL
    else:
        assert not kept.exists()
    assert swap.recover(conn, NOW) == []  # settled once


def test_a_put_back_cut_short_is_finished(conn: sqlite3.Connection, drive: Path, places: Places):
    original, copy = _video(drive)
    done = swap.replace(conn, original, copy, keep="week", now=NOW, places=places)
    assert done.quarantine is not None
    aside = done.quarantine.with_name(done.quarantine.name + swap.ASIDE)
    original.rename(aside)  # the copy stepped aside, then the power went
    conn.execute("UPDATE swaps SET state = 'putting_back' WHERE id = ?", (done.id,))
    conn.commit()

    settled = swap.recover(conn, NOW)

    assert [each.state for each in settled] == ["put_back"]
    assert original.read_bytes() == ORIGINAL
    assert not aside.exists()


def test_the_clear_out_deletes_originals_once_their_days_are_up(
    conn: sqlite3.Connection, drive: Path, places: Places
):
    original, copy = _video(drive)
    done = swap.replace(conn, original, copy, keep="week", now=NOW, places=places)
    assert done.quarantine is not None

    assert quarantine.clear_out(conn, NOW + timedelta(days=6)) == 0
    assert done.quarantine.exists()
    assert quarantine.clear_out(conn, NOW + timedelta(days=7)) == 1

    assert not done.quarantine.exists()
    assert not (drive / QUARANTINE / "2026-12-22").exists()  # emptied folders go too
    assert (drive / QUARANTINE).exists()
    assert original.read_bytes() == COPY
    row = conn.execute("SELECT state, cleared_at FROM swaps").fetchone()
    assert row["state"] == "cleared"
    assert row["cleared_at"] is not None


def test_the_clear_out_never_deletes_outside_a_quarantine(
    conn: sqlite3.Connection, drive: Path, places: Places
):
    original, copy = _video(drive)
    done = swap.replace(conn, original, copy, keep="week", now=NOW, places=places)
    elsewhere = drive / "Videos" / "Garden 2020.mkv"
    elsewhere.write_bytes(b"not Tatami's")
    conn.execute("UPDATE swaps SET quarantine = ? WHERE id = ?", (str(elsewhere), done.id))
    conn.commit()

    assert quarantine.clear_out(conn, NOW + timedelta(days=30)) == 0
    assert elsewhere.exists()


def test_the_clear_out_waits_for_a_drive_that_isnt_connected(
    conn: sqlite3.Connection, drive: Path, places: Places
):
    """An original whose days are up while its drive is unplugged is deleted once the drive is
    back: it's never written off as cleared while it's still there, out of sight."""
    original, copy = _video(drive)
    done = swap.replace(conn, original, copy, keep="week", now=NOW, places=places)
    assert done.quarantine is not None
    away = drive.with_name("unplugged")
    drive.rename(away)

    cleared = quarantine.clear_out(conn, NOW + timedelta(days=8), connected=lambda _path: False)

    assert cleared == 0
    assert conn.execute("SELECT state FROM swaps").fetchone()["state"] == "done"
    away.rename(drive)
    assert quarantine.clear_out(conn, NOW + timedelta(days=9)) == 1
    assert not done.quarantine.exists()
    assert conn.execute("SELECT state FROM swaps").fetchone()["state"] == "cleared"


def test_the_clear_out_deletes_an_original_once_written_off_while_its_drive_was_away(
    conn: sqlite3.Connection, drive: Path, places: Places
):
    """Up to 0.4.0 such an original was marked cleared and stayed on its drive for good."""
    original, copy = _video(drive)
    done = swap.replace(conn, original, copy, keep="week", now=NOW, places=places)
    assert done.quarantine is not None
    conn.execute(
        "UPDATE swaps SET state = 'cleared', cleared_at = ? WHERE id = ?",
        ((NOW + timedelta(days=7)).isoformat(), done.id),
    )
    conn.commit()

    assert quarantine.clear_out(conn, NOW + timedelta(days=30)) == 1

    assert not done.quarantine.exists()
    assert original.read_bytes() == COPY
    row = conn.execute("SELECT state, cleared_at FROM swaps").fetchone()
    assert row["state"] == "cleared"
    assert row["cleared_at"] == (NOW + timedelta(days=30)).isoformat()


@pytest.mark.skipif(sys.platform != "win32", reason="Windows' file sharing")
def test_put_back_waits_while_the_original_is_open_in_another_program(
    conn: sqlite3.Connection, drive: Path, places: Places
):
    """The copy never steps aside for an original that can't be moved in: the video stays at
    its path, and Put back can be asked again."""
    original, copy = _video(drive)
    done = swap.replace(conn, original, copy, keep="week", now=NOW, places=places)
    assert done.quarantine is not None
    holder = subprocess.Popen(
        [sys.executable, "-c", _HOLD, str(done.quarantine)], stdout=subprocess.PIPE, text=True
    )
    try:
        assert holder.stdout is not None
        holder.stdout.readline()
        with pytest.raises(InUseError, match="original is open in another program"):
            swap.put_back(conn, done.id, NOW)
        assert original.read_bytes() == COPY
        assert conn.execute("SELECT state FROM swaps").fetchone()["state"] == "done"
    finally:
        holder.kill()
        holder.wait()

    assert swap.put_back(conn, done.id, NOW).state == "put_back"
    assert original.read_bytes() == ORIGINAL


def test_a_put_back_that_cant_move_the_original_in_leaves_the_copy_in_its_place(
    conn: sqlite3.Connection, drive: Path, places: Places, monkeypatch: pytest.MonkeyPatch
):
    original, copy = _video(drive)
    done = swap.replace(conn, original, copy, keep="week", now=NOW, places=places)
    assert done.quarantine is not None
    kept = done.quarantine
    rename = Path.rename

    def held(self: Path, target: Path) -> Path:
        if self == kept:  # opened by another program just then
            raise PermissionError(32, "The process cannot access the file", str(self))
        return rename(self, target)

    monkeypatch.setattr(Path, "rename", held)
    with pytest.raises(SwapError, match="couldn't be put back"):
        swap.put_back(conn, done.id, NOW)
    monkeypatch.undo()

    assert original.read_bytes() == COPY  # never nothing at the video's path
    assert kept.read_bytes() == ORIGINAL
    assert not kept.with_name(kept.name + swap.ASIDE).exists()
    assert conn.execute("SELECT state FROM swaps").fetchone()["state"] == "done"
    assert swap.put_back(conn, done.id, NOW).state == "put_back"  # asked again, it works
    assert original.read_bytes() == ORIGINAL


def test_a_put_back_cut_short_waits_for_its_drive_to_be_connected(
    conn: sqlite3.Connection, drive: Path, places: Places
):
    """Found at the next start with its drive unplugged, it's neither given up nor in the
    engine's way: it's finished at a start that finds the drive."""
    original, copy = _video(drive)
    done = swap.replace(conn, original, copy, keep="week", now=NOW, places=places)
    assert done.quarantine is not None
    original.rename(done.quarantine.with_name(done.quarantine.name + swap.ASIDE))
    conn.execute("UPDATE swaps SET state = 'putting_back' WHERE id = ?", (done.id,))
    conn.commit()
    away = drive.with_name("unplugged")
    drive.rename(away)

    assert swap.recover(conn, NOW) == []

    assert conn.execute("SELECT state FROM swaps").fetchone()["state"] == "putting_back"
    away.rename(drive)
    assert [each.state for each in swap.recover(conn, NOW)] == ["put_back"]
    assert original.read_bytes() == ORIGINAL


def test_a_put_back_that_cant_be_finished_doesnt_stop_the_engine_starting(
    conn: sqlite3.Connection, drive: Path, places: Places
):
    original, copy = _video(drive)
    done = swap.replace(conn, original, copy, keep="week", now=NOW, places=places)
    assert done.quarantine is not None
    done.quarantine.unlink()  # the kept original deleted by hand, mid put back
    conn.execute("UPDATE swaps SET state = 'putting_back' WHERE id = ?", (done.id,))
    conn.commit()

    assert swap.recover(conn, NOW) == []

    row = conn.execute("SELECT state, problem FROM swaps").fetchone()
    assert (row["state"], row["problem"]) == ("done", "The original couldn't be put back.")
    assert original.read_bytes() == COPY


def test_a_put_back_windows_refuses_says_so_and_changes_nothing(
    conn: sqlite3.Connection, drive: Path, places: Places, monkeypatch: pytest.MonkeyPatch
):
    original, copy = _video(drive)
    done = swap.replace(conn, original, copy, keep="week", now=NOW, places=places)
    assert done.quarantine is not None

    def refused(_self: Path, _target: Path) -> Path:
        raise PermissionError(5, "Access is denied")

    monkeypatch.setattr(Path, "rename", refused)
    with pytest.raises(SwapError, match="couldn't be put back"):
        swap.put_back(conn, done.id, NOW)
    monkeypatch.undo()

    assert original.read_bytes() == COPY
    assert done.quarantine.read_bytes() == ORIGINAL
    assert conn.execute("SELECT state FROM swaps").fetchone()["state"] == "done"
