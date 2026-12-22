"""What the engine asks of Windows: that the programs it starts end with it; whether a file is in
use; the drive a path is on (its volume's top folder); and a file's times and attributes, which a
copy takes from its original."""

import ctypes
import os
import sys
from dataclasses import dataclass
from pathlib import Path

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
