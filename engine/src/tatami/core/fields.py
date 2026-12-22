"""Reading values out of JSON that may not be shaped as promised: ffprobe's reports. Each helper
returns None, an empty mapping or an empty list for anything missing or of the wrong type, so a
parser never crashes on an odd answer. From Kura's core/fields.py.
"""

from collections.abc import Mapping, Sequence
from fractions import Fraction
from typing import cast

type Json = Mapping[str, object]


def text(data: Json, key: str) -> str | None:
    value = data.get(key)
    return value if isinstance(value, str) else None


def whole(data: Json, key: str) -> int | None:
    value = data.get(key)
    if isinstance(value, bool):
        return None
    if isinstance(value, int):
        return value
    if isinstance(value, str) and value.lstrip("-").isdigit():
        return int(value)
    return None


def decimal(data: Json, key: str) -> float | None:
    value = data.get(key)
    if isinstance(value, bool):
        return None
    try:
        return float(value) if isinstance(value, (str, int, float)) else None
    except ValueError:
        return None


def exact(data: Json, key: str) -> Fraction | None:
    """A number ffprobe writes as text ("12.345000", "1/30000"), exactly, or None."""
    value = data.get(key)
    if isinstance(value, bool):
        return None
    if isinstance(value, int):
        return Fraction(value)
    if not isinstance(value, str) or value in ("", "N/A"):
        return None
    try:
        return Fraction(value)
    except ValueError, ZeroDivisionError:
        return None


def mapping(data: Json, key: str) -> Json:
    value = data.get(key)
    return cast("Json", value) if isinstance(value, Mapping) else {}


def mappings(data: Json, key: str) -> list[Json]:
    """The objects in a list, skipping anything that isn't one."""
    return [cast("Json", item) for item in _sequence(data, key) if isinstance(item, Mapping)]


def _sequence(data: Json, key: str) -> Sequence[object]:
    value = data.get(key)
    if not isinstance(value, Sequence) or isinstance(value, str):
        return []
    return cast("Sequence[object]", value)
