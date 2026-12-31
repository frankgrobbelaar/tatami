"""What the engine asks of Windows: programs it starts never outlive it; and what tells one drive
from another, whatever letter it has."""

import ctypes
import re
import subprocess
import sys
from pathlib import Path

import pytest

from tatami.system import on_drive, same_drive, volumes

# A stand-in engine: ends its programs with it, starts one that would run a minute, and says
# whether that's so and which program it started.
ENGINE = """
import subprocess, sys, time
from tatami.system import end_programs_with_engine
print(end_programs_with_engine(), flush=True)
child = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)"])
print(child.pid, flush=True)
time.sleep(60)
"""
_SYNCHRONIZE = 0x0010_0000


@pytest.mark.skipif(sys.platform != "win32", reason="a Windows job object")
def test_programs_the_engine_starts_end_with_it():
    engine = subprocess.Popen([sys.executable, "-c", ENGINE], stdout=subprocess.PIPE, text=True)
    assert engine.stdout is not None
    assert engine.stdout.readline().strip() == "True"
    child = int(engine.stdout.readline())

    engine.kill()  # as the app ends an engine that won't stop, or a crash
    engine.wait()

    assert _ends(child, within=10)


@pytest.mark.skipif(sys.platform != "win32", reason="Windows' drive letters")
def test_a_disk_is_known_by_its_volumes_serial_number(tmp_path: Path):
    found = volumes()

    assert re.fullmatch(r"[0-9A-F]{4}-[0-9A-F]{4}", found[tmp_path.anchor.upper()])
    assert volumes() == found


DISK, SHARE = "1A2B-3C4D", r"\\server\films"
NOW = {"C:\\": DISK, "M:\\": SHARE, "S:\\": ""}  # a disk, a network drive, a folder's letter


@pytest.mark.parametrize(
    ("path", "volume", "same"),
    [
        (r"C:\Videos", DISK, True),
        (r"c:\Videos", DISK, True),
        (r"C:\Videos", "5E6F-7A8B", False),
        (r"C:\Videos", None, True),  # not known yet: nothing says it isn't
        (r"E:\Videos", DISK, False),  # it isn't connected
        (r"M:\Videos", SHARE, True),
        (r"M:\Videos", r"\\server\series", False),
        (r"M:\Videos", r"\\192.0.2.10\films", False),  # it may be: its videos say (drives.learn)
        (r"M:\Videos", DISK, False),
        (r"C:\Videos", SHARE, False),
        (r"S:\Videos", "", True),
        (r"\\server\films\Videos", "", True),  # a share named in its path
    ],
)
def test_a_letter_is_a_drives_while_its_volume_is_there(path: str, volume: str | None, same: bool):
    assert same_drive(path, volume, NOW) is same


def test_where_a_file_is_on_its_drive_doesnt_change_with_the_letter():
    assert on_drive(r"E:\Videos\Beach.mkv") == on_drive(r"m:\videos\beach.MKV")
    assert on_drive(r"E:\Videos\Beach.mkv") != on_drive(r"E:\Trips\Beach.mkv")


def _ends(pid: int, *, within: float) -> bool:
    """Whether the program `pid` ends within that many seconds (or has ended)."""
    if sys.platform != "win32":
        return False
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel.OpenProcess.restype = ctypes.c_void_p
    kernel.OpenProcess.argtypes = (ctypes.c_uint32, ctypes.c_int, ctypes.c_uint32)
    kernel.WaitForSingleObject.argtypes = (ctypes.c_void_p, ctypes.c_uint32)
    kernel.CloseHandle.argtypes = (ctypes.c_void_p,)
    handle = kernel.OpenProcess(_SYNCHRONIZE, 0, pid)
    if not handle:
        return True  # gone already
    try:
        return kernel.WaitForSingleObject(handle, int(within * 1000)) == 0  # it ended
    finally:
        kernel.CloseHandle(handle)
