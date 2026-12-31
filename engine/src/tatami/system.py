"""What the engine asks of Windows: that the programs it starts end with it; whether a file is in
use; the drive a path is on (its volume's top folder), and what stands behind each drive's letter
now; and a file's times and attributes, which a copy takes from its original."""

import ctypes
import os
import string
import sys
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path, PureWindowsPath

_KILL_ON_JOB_CLOSE = 0x2000  # JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
_EXTENDED_LIMITS = 9  # JobObjectExtendedLimitInformation
_DELETE = 0x00010000  # the right to move or delete a file
_WRITE_ATTRIBUTES = 0x0100  # FILE_WRITE_ATTRIBUTES
_READ_ATTRIBUTES = 0x0080  # FILE_READ_ATTRIBUTES
_SHARE_ALL = 0x1 | 0x2 | 0x4  # FILE_SHARE_READ | FILE_SHARE_WRITE | FILE_SHARE_DELETE
_SHARE_READ_WRITE = 0x1 | 0x2
_OPEN_EXISTING = 3
_BACKUP_SEMANTICS = 0x02000000  # FILE_FLAG_BACKUP_SEMANTICS: lets a folder be opened too
_SHARING_VIOLATION = 32  # ERROR_SHARING_VIOLATION
_INVALID_ATTRIBUTES = 0xFFFFFFFF
_REMOVABLE, _FIXED, _REMOTE = 2, 3, 4  # DRIVE_REMOVABLE, DRIVE_FIXED, DRIVE_REMOTE
_QUIET = 0x0001  # SEM_FAILCRITICALERRORS: an empty card reader doesn't ask for a card
_SHARE = "\\\\"  # how a network drive's share begins
_NOT_A_SHARE = 2250  # ERROR_NOT_CONNECTED: the letter stands for no share
HIDDEN = 0x2  # FILE_ATTRIBUTE_HIDDEN
READ_ONLY = 0x1  # FILE_ATTRIBUTE_READONLY
# The attributes a copy takes from its original: read-only, hidden, system, archive, not
# indexed. Compressed, encrypted and sparse belong to how a file is stored, not to the file.
_KEPT_ATTRIBUTES = 0x1 | 0x2 | 0x4 | 0x20 | 0x2000


class _BasicLimits(ctypes.Structure):  # JOBOBJECT_BASIC_LIMIT_INFORMATION
    _fields_ = (
        ("PerProcessUserTimeLimit", ctypes.c_int64),
        ("PerJobUserTimeLimit", ctypes.c_int64),
        ("LimitFlags", ctypes.c_uint32),
        ("MinimumWorkingSetSize", ctypes.c_size_t),
        ("MaximumWorkingSetSize", ctypes.c_size_t),
        ("ActiveProcessLimit", ctypes.c_uint32),
        ("Affinity", ctypes.c_size_t),
        ("PriorityClass", ctypes.c_uint32),
        ("SchedulingClass", ctypes.c_uint32),
    )


class _ExtendedLimits(ctypes.Structure):  # JOBOBJECT_EXTENDED_LIMIT_INFORMATION
    _fields_ = (
        ("BasicLimitInformation", _BasicLimits),
        ("IoInfo", ctypes.c_uint64 * 6),  # IO_COUNTERS
        ("ProcessMemoryLimit", ctypes.c_size_t),
        ("JobMemoryLimit", ctypes.c_size_t),
        ("PeakProcessMemoryUsed", ctypes.c_size_t),
        ("PeakJobMemoryUsed", ctypes.c_size_t),
    )


def end_programs_with_engine() -> bool:
    """Puts the engine in a Windows job that ends every program it starts (ffmpeg, say) when the
    engine ends, however it ends: the app stopping it, a crash, or Task Manager. Nothing then
    writes to a file or holds the graphics card after Tatami is gone. True once that's so."""
    if sys.platform != "win32":
        return False
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel.CreateJobObjectW.restype = ctypes.c_void_p
    kernel.CreateJobObjectW.argtypes = (ctypes.c_void_p, ctypes.c_wchar_p)
    kernel.SetInformationJobObject.argtypes = (
        ctypes.c_void_p,
        ctypes.c_int,
        ctypes.c_void_p,
        ctypes.c_uint32,
    )
    kernel.AssignProcessToJobObject.argtypes = (ctypes.c_void_p, ctypes.c_void_p)
    kernel.GetCurrentProcess.restype = ctypes.c_void_p
    kernel.CloseHandle.argtypes = (ctypes.c_void_p,)
    job = kernel.CreateJobObjectW(None, None)
    if not job:
        return False
    limits = _ExtendedLimits(BasicLimitInformation=_BasicLimits(LimitFlags=_KILL_ON_JOB_CLOSE))
    size = ctypes.sizeof(limits)
    if not kernel.SetInformationJobObject(job, _EXTENDED_LIMITS, ctypes.byref(limits), size) or (
        not kernel.AssignProcessToJobObject(job, kernel.GetCurrentProcess())
    ):
        kernel.CloseHandle(job)
        return False
    return True  # the job stays open till the engine ends: Windows closes it, ending the rest


@dataclass(frozen=True)
class Times:
    """A file's times as Windows keeps them: 100-nanosecond steps since 1601."""

    created: int
    accessed: int
    modified: int


class _FileTime(ctypes.Structure):  # FILETIME
    _fields_ = (("low", ctypes.c_uint32), ("high", ctypes.c_uint32))


def _kernel() -> ctypes.WinDLL:
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel.CreateFileW.restype = ctypes.c_void_p
    kernel.CreateFileW.argtypes = (
        ctypes.c_wchar_p,
        ctypes.c_uint32,
        ctypes.c_uint32,
        ctypes.c_void_p,
        ctypes.c_uint32,
        ctypes.c_uint32,
        ctypes.c_void_p,
    )
    kernel.CloseHandle.argtypes = (ctypes.c_void_p,)
    file_times = ctypes.POINTER(_FileTime)
    kernel.GetFileTime.argtypes = (ctypes.c_void_p, file_times, file_times, file_times)
    kernel.SetFileTime.argtypes = (ctypes.c_void_p, file_times, file_times, file_times)
    kernel.GetFileAttributesW.argtypes = (ctypes.c_wchar_p,)
    kernel.GetFileAttributesW.restype = ctypes.c_uint32
    kernel.SetFileAttributesW.argtypes = (ctypes.c_wchar_p, ctypes.c_uint32)
    kernel.GetVolumePathNameW.argtypes = (ctypes.c_wchar_p, ctypes.c_wchar_p, ctypes.c_uint32)
    return kernel


def _open(kernel: ctypes.WinDLL, path: Path, access: int) -> int:
    handle = kernel.CreateFileW(
        str(path), access, _SHARE_ALL, None, _OPEN_EXISTING, _BACKUP_SEMANTICS, None
    )
    if handle is None or handle == ctypes.c_void_p(-1).value:  # INVALID_HANDLE_VALUE
        raise ctypes.WinError(ctypes.get_last_error())
    return handle


def file_times(path: Path) -> Times:
    """A file's creation, last access and last write times."""
    if sys.platform != "win32":
        stat = path.stat()
        to_windows = 116_444_736_000_000_000  # 1601 to 1970, in 100 ns
        return Times(
            stat.st_mtime_ns // 100 + to_windows,
            stat.st_atime_ns // 100 + to_windows,
            stat.st_mtime_ns // 100 + to_windows,
        )
    kernel = _kernel()
    handle = _open(kernel, path, _READ_ATTRIBUTES)
    try:
        created, accessed, written = _FileTime(), _FileTime(), _FileTime()
        if not kernel.GetFileTime(
            handle, ctypes.byref(created), ctypes.byref(accessed), ctypes.byref(written)
        ):
            raise ctypes.WinError(ctypes.get_last_error())
    finally:
        kernel.CloseHandle(handle)
    return Times(_ticks(created), _ticks(accessed), _ticks(written))


def set_file_times(path: Path, times: Times) -> None:
    """Gives a file these creation, last access and last write times (SetFileTime)."""
    if sys.platform != "win32":
        to_unix = 116_444_736_000_000_000
        os.utime(path, ns=((times.accessed - to_unix) * 100, (times.modified - to_unix) * 100))
        return
    kernel = _kernel()
    handle = _open(kernel, path, _WRITE_ATTRIBUTES)
    try:
        created, accessed, written = (
            _file_time(times.created),
            _file_time(times.accessed),
            _file_time(times.modified),
        )
        if not kernel.SetFileTime(
            handle, ctypes.byref(created), ctypes.byref(accessed), ctypes.byref(written)
        ):
            raise ctypes.WinError(ctypes.get_last_error())
    finally:
        kernel.CloseHandle(handle)


def attributes(path: Path) -> int:
    """A file's attributes (read-only, hidden…), those a copy takes from its original."""
    if sys.platform != "win32":
        return 0
    found = _kernel().GetFileAttributesW(str(path))
    if found == _INVALID_ATTRIBUTES:
        raise ctypes.WinError(ctypes.get_last_error())
    return found & _KEPT_ATTRIBUTES


def set_attributes(path: Path, wanted: int) -> None:
    """Gives a file these of the attributes a copy takes (`attributes`), keeping its others."""
    if sys.platform != "win32":
        return
    kernel = _kernel()
    now = kernel.GetFileAttributesW(str(path))
    if now == _INVALID_ATTRIBUTES:
        raise ctypes.WinError(ctypes.get_last_error())
    value = (now & ~_KEPT_ATTRIBUTES) | (wanted & _KEPT_ATTRIBUTES)
    if not kernel.SetFileAttributesW(str(path), value or 0x80):  # FILE_ATTRIBUTE_NORMAL
        raise ctypes.WinError(ctypes.get_last_error())


def hide(path: Path) -> None:
    """Marks a file or folder hidden, so File Explorer doesn't show it unless asked."""
    if sys.platform != "win32":
        return
    kernel = _kernel()
    now = kernel.GetFileAttributesW(str(path))
    if now != _INVALID_ATTRIBUTES and not now & HIDDEN:
        kernel.SetFileAttributesW(str(path), now | HIDDEN)


def writable(path: Path) -> Path:
    """A file made writable to be moved or deleted: read-only taken off. The path, for chaining."""
    if sys.platform == "win32":
        kernel = _kernel()
        now = kernel.GetFileAttributesW(str(path))
        if now != _INVALID_ATTRIBUTES and now & READ_ONLY:
            kernel.SetFileAttributesW(str(path), (now & ~READ_ONLY) or 0x80)
    return path


def volume_of(path: Path) -> Path:
    """The top folder of the volume a path is on: "D:\\" for D:\\Videos\\Concert 2018.mkv,
    or a folder a drive is mounted in."""
    if sys.platform != "win32":
        return Path(path.anchor or "/")
    buffer = ctypes.create_unicode_buffer(1024)
    if not _kernel().GetVolumePathNameW(str(path), buffer, len(buffer)):
        return Path(path.anchor)
    return Path(buffer.value)


def top_of(path: str) -> str:
    """The top folder of a path's drive, by its letter ("D:\\"), or a share's."""
    anchor = PureWindowsPath(path).anchor or Path(path).anchor
    return anchor.upper() if anchor[1:2] == ":" else anchor


def on_drive(path: str) -> str:
    """Where a path is on its drive, to compare and name by: the same whatever letter the drive
    has, in any case."""
    return path[len(top_of(path)) :].casefold()


def volumes() -> dict[str, str]:
    """The drives that have a letter now: each one's top folder ("E:\\"), with what tells the
    drive from every other whatever its letter. A disk has its volume's serial number
    ("1A2B-3C4D"), its own till it's formatted; a network drive its share
    ("\\\\server\\films"); and "" is one with neither to go by (a letter that stands for a
    folder). One that can't be asked now (locked, or a card reader with no card) isn't in it.
    No network drive is asked anything, so one whose server is off holds nothing up."""
    if sys.platform != "win32":
        return {}
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel.GetDriveTypeW.argtypes = (ctypes.c_wchar_p,)
    kernel.QueryDosDeviceW.argtypes = (ctypes.c_wchar_p, ctypes.c_wchar_p, ctypes.c_uint32)
    before = ctypes.c_uint32()
    kernel.SetThreadErrorMode(_QUIET, ctypes.byref(before))
    found: dict[str, str] = {}
    try:
        there = kernel.GetLogicalDrives()
        for place, letter in enumerate(string.ascii_uppercase):
            if not there >> place & 1:
                continue
            top = f"{letter}:\\"
            kind = kernel.GetDriveTypeW(top)
            if kind == _REMOTE:
                if (share := _share_of(f"{letter}:")) is not None:
                    found[top] = share
            elif kind in (_FIXED, _REMOVABLE):
                target = ctypes.create_unicode_buffer(1024)
                kernel.QueryDosDeviceW(f"{letter}:", target, len(target))
                if target.value.startswith("\\??\\"):  # a folder given a letter (subst)
                    found[top] = ""
                elif (serial := _serial(kernel, top)) is not None:
                    found[top] = serial
    finally:
        kernel.SetThreadErrorMode(before.value, None)
    return found


def _serial(kernel: ctypes.WinDLL, top: str) -> str | None:
    """A volume's serial number as Windows writes it; "" for one that has none, and None when
    the volume can't be asked."""
    serial = ctypes.c_uint32()
    asked = kernel.GetVolumeInformationW(
        ctypes.c_wchar_p(top), None, 0, ctypes.byref(serial), None, None, None, 0
    )
    if not asked:
        return None
    return f"{serial.value >> 16:04X}-{serial.value & 0xFFFF:04X}" if serial.value else ""


def _share_of(letter: str) -> str | None:
    """The share a network drive's letter stands for; "" when it stands for none (another kind
    of network's), and None when Windows can't say now (it isn't signed in to it yet, say)."""
    buffer = ctypes.create_unicode_buffer(1024)
    length = ctypes.c_uint32(len(buffer))
    network = ctypes.WinDLL("mpr")
    code = network.WNetGetConnectionW(ctypes.c_wchar_p(letter), buffer, ctypes.byref(length))
    if buffer.value.startswith(_SHARE):
        return buffer.value.casefold()
    return "" if code in (0, _NOT_A_SHARE) else None


def volume_at(path: str, now: Mapping[str, str]) -> str | None:
    """What tells the drive at a path's letter from every other, by `volumes` as they are `now`;
    "" when it has nothing to go by (a share named in the path too: it's its own name), and
    None when it isn't there or can't be asked."""
    top = top_of(path)
    return "" if top.startswith(_SHARE) else now.get(top)


def same_drive(path: str, volume: str | None, now: Mapping[str, str]) -> bool:
    """Whether the drive at a path's letter is the one known there as `volume` (or could be:
    nothing is known to tell it by)."""
    return not volume or volume_at(path, now) == volume


def same_volume(one: str | None, other: str | None) -> bool:
    """Whether two drives known by these are one, or could be: there's nothing to tell one of
    them by."""
    return not one or not other or one == other


def is_share(volume: str) -> bool:
    return volume.startswith(_SHARE)


def same_but_server(one: str, other: str) -> bool:
    """Whether two shares are the same but for the server's name: it may be one server, by its
    name and by its address."""
    return is_share(one) and is_share(other) and _on_server(one) == _on_server(other)


def _on_server(share: str) -> str:
    """What a share is called on its server: "films" for "\\\\server\\films"."""
    return share.removeprefix(_SHARE).partition("\\")[2]


def in_use(path: Path) -> bool:
    """Whether another program has a file open so that it can't be moved now: a player playing
    it, say. Windows says so when asked for the right to move it, which this asks and gives
    straight back. From Kura."""
    if sys.platform != "win32":
        return False
    kernel = _kernel()
    handle = kernel.CreateFileW(
        str(path), _DELETE, _SHARE_READ_WRITE, None, _OPEN_EXISTING, 0, None
    )
    if handle is None or handle == ctypes.c_void_p(-1).value:  # INVALID_HANDLE_VALUE
        return ctypes.get_last_error() == _SHARING_VIOLATION
    kernel.CloseHandle(handle)
    return False


def _ticks(value: _FileTime) -> int:
    return (value.high << 32) | value.low


def _file_time(ticks: int) -> _FileTime:
    return _FileTime(ticks & 0xFFFFFFFF, ticks >> 32)
