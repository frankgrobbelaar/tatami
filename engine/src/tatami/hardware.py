"""What Tatami knows about this PC: what Windows says it has (its graphics cards, each with its own
memory as the registry has it, its processor and its memory) and what checking it found
(tatami/pc_check.py checks and times it; tatami/core/hardware.py decides from both). From Kura's
(kura/hardware.py).

Both are kept in the settings, as "pc". The speeds each finished file measures are kept apart
(tatami/speeds.py), so a test's timings are a guess only till a video of that kind is shrunk.
"""

import ctypes
import json
import sqlite3
import subprocess
import sys
from dataclasses import asdict, dataclass
from typing import cast

from tatami.core.hardware import Card, Checked, Tried, cards_from, processor_name

_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)
# Windows' display adapters and the processor's cores, as one JSON object.
_ASK = (
    "$cards = @(Get-CimInstance Win32_VideoController | "
    "Select-Object Name, PNPDeviceID, DriverVersion, AdapterRAM); "
    "$cores = (Get-CimInstance Win32_Processor | Measure-Object NumberOfCores -Sum).Sum; "
    "@{cards = $cards; cores = $cores} | ConvertTo-Json -Compress -Depth 3"
)
_DISPLAY = r"SYSTEM\CurrentControlSet\Control\Class\{4d36e968-e325-11ce-bfc1-08002be10318}"
_PROCESSOR = r"HARDWARE\DESCRIPTION\System\CentralProcessor\0"
_PC = "pc"


@dataclass(frozen=True)
class Facts:
    """What this PC has, as Windows says."""

    cards: tuple[Card, ...]
    processor: str | None  # "Intel Core i5-9600K"
    cores: int | None
    memory: int | None  # bytes installed


UNKNOWN = Facts((), None, None, None)


def look() -> Facts | None:
    """This PC's graphics cards, processor and memory, as Windows has them, or None when Windows
    didn't answer (what was known before stays). Nothing off Windows."""
    if sys.platform != "win32":
        return UNKNOWN
    asked = _asked()
    if asked is None:
        return None
    listed, cores = asked
    return Facts(cards_from(listed, _memories()), processor_name(_processor()), cores, _memory())


def stored(conn: sqlite3.Connection) -> tuple[Facts | None, Checked | None]:
    """What Tatami found when it last looked at this PC, and what checking it found."""
    kept = _setting(conn)
    facts, checked = kept.get("facts"), kept.get("checked")
    if not isinstance(facts, dict) or not isinstance(checked, dict):
        return None, None
    try:
        return _facts(cast("dict[str, object]", facts)), _checked(
            cast("dict[str, object]", checked)
        )
    except TypeError, ValueError:  # not as Tatami wrote it
        return None, None


def keep(conn: sqlite3.Connection, facts: Facts, checked: Checked) -> None:
    with conn:
        conn.execute(
            "INSERT INTO settings (key, value) VALUES (?, ?) "
            "ON CONFLICT (key) DO UPDATE SET value = excluded.value",
            (_PC, json.dumps({"facts": asdict(facts), "checked": asdict(checked)})),
        )


def _setting(conn: sqlite3.Connection) -> dict[str, object]:
    row = conn.execute("SELECT value FROM settings WHERE key = ?", (_PC,)).fetchone()
    try:
        found: object = json.loads(row["value"]) if row else None
    except ValueError:
        return {}
    return cast("dict[str, object]", found) if isinstance(found, dict) else {}


def _facts(kept: dict[str, object]) -> Facts:
    cards = tuple(_card(cast("dict[str, object]", card)) for card in _list(kept.get("cards")))
    processor, cores, memory = kept.get("processor"), kept.get("cores"), kept.get("memory")
    return Facts(
        cards,
        processor if isinstance(processor, str) else None,
        cores if isinstance(cores, int) else None,
        memory if isinstance(memory, int) else None,
    )


def _card(kept: dict[str, object]) -> Card:
    name, maker, memory = kept.get("name"), kept.get("maker"), kept.get("memory")
    driver = kept.get("driver")
    if not isinstance(name, str) or maker not in ("nvidia", "amd", "intel", "other"):
        raise ValueError("not a card")
    return Card(
        name,
        maker,
        memory if isinstance(memory, int) else None,
        kept.get("integrated") is True,
        driver if isinstance(driver, str) else None,
    )


def _checked(kept: dict[str, object]) -> Checked:
    at = kept.get("at")
    if not isinstance(at, str):
        raise ValueError("not a check")
    tried: list[Tried] = []
    for each in _list(kept.get("tried")):
        entry = cast("dict[str, object]", each)
        name, problem, hdr10 = entry.get("name"), entry.get("problem"), entry.get("hdr10")
        if not isinstance(name, str):
            continue
        tried.append(
            Tried(
                name,
                entry.get("works") is True,
                problem if isinstance(problem, str) else None,
                hdr10 if isinstance(hdr10, bool) else None,
                _number(entry.get("fps")),
            )
        )
    timed = kept.get("timed_at")
    return Checked(
        at,
        tuple(tried),
        _number(kept.get("decode_fps")),
        _number(kept.get("vmaf_fps")),
        timed if isinstance(timed, str) else None,
    )


def _list(value: object) -> list[object]:
    if not isinstance(value, list):
        return []
    return [each for each in cast("list[object]", value) if isinstance(each, dict)]


def _number(value: object) -> float | None:
    return float(value) if isinstance(value, int | float) and value > 0 else None


def _asked() -> tuple[list[dict[str, object]], int | None] | None:
    """Windows' display adapters (Win32_VideoController) and the processor's cores, or None when
    PowerShell didn't answer."""
    try:
        result = subprocess.run(  # noqa: S603 - a fixed command, no shell
            ["powershell", "-NoProfile", "-NonInteractive", "-Command", _ASK],  # noqa: S607
            stdin=subprocess.DEVNULL,  # the engine's own input is the app's
            capture_output=True,
            text=True,
            timeout=30,
            creationflags=_NO_WINDOW,
            check=False,
        )
        found: object = json.loads(result.stdout)
    except OSError, subprocess.TimeoutExpired, ValueError:
        return None
    if not isinstance(found, dict):
        return None
    answer = cast("dict[str, object]", found)
    listed = answer.get("cards")
    entries = cast("list[object]", listed) if isinstance(listed, list) else [listed]
    cards = [cast("dict[str, object]", each) for each in entries if isinstance(each, dict)]
    cores = answer.get("cores")
    return cards, cores if isinstance(cores, int) and cores > 0 else None


def _memories() -> dict[str, int]:
    """Each display adapter's own memory, by name, as its driver wrote it in the registry."""
    if sys.platform != "win32":
        return {}
    import winreg

    found: dict[str, int] = {}
    try:
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, _DISPLAY) as adapters:
            index = 0
            while True:
                try:
                    name = winreg.EnumKey(adapters, index)
                except OSError:
                    break
                index += 1
                if not name.isdigit():
                    continue
                try:
                    with winreg.OpenKey(adapters, name) as adapter:
                        desc = str(winreg.QueryValueEx(adapter, "DriverDesc")[0])
                        size = winreg.QueryValueEx(adapter, "HardwareInformation.qwMemorySize")[0]
                except OSError:
                    continue
                if isinstance(size, int) and size > 0:
                    found[desc] = size
    except OSError:
        return {}
    return found


def _processor() -> str | None:
    if sys.platform != "win32":
        return None
    import winreg

    try:
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, _PROCESSOR) as key:
            return str(winreg.QueryValueEx(key, "ProcessorNameString")[0])
    except OSError:
        return None


def _memory() -> int | None:
    """The memory installed, in bytes."""
    if sys.platform != "win32":
        return None
    kilobytes = ctypes.c_ulonglong(0)
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    if not kernel.GetPhysicallyInstalledSystemMemory(ctypes.byref(kilobytes)):
        return None
    return int(kilobytes.value) * 1024
