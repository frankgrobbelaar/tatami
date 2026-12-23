"""A Matroska file holding one HEVC picture, written by Tatami itself: the new picture of a Dolby
Vision or HDR10+ video once its extra layer is in it (tatami/core/layers.py). The tools that put
the layer in work on a raw picture, which has no times, and ffmpeg can't time a raw picture whose
frames are stored out of order (its B-frames), so Tatami writes the frames with the times they
had in the pieces, and ffmpeg puts the copy together from this as from the pieces.

The file is as small as Matroska allows, and exact:
- its clock counts nanoseconds (a TimestampScale of 1), so every frame's time is the piece's to
  within half a nanosecond, whatever the original's time base (1/24000, 1/600, 1/90000), and comes
  back exact in the copy;
- each frame is a cluster of its own, as a block's time is only 16 bits from its cluster's;
- the picture's parameter sets (VPS, SPS, PPS, from its first frame) are its codec data, so ffmpeg
  knows at once how far its frames are reordered and works out their decode times right;
- the frames stay as the tools wrote them, with start codes, which ffmpeg reads as they are;
- a Dolby Vision picture carries its record, as Matroska's block addition mapping.
See https://www.matroska.org/technical/elements.html. Pure: tatami/layers.py writes the file.
"""

import re
from fractions import Fraction

from tatami.core.layers import record, record_kind
from tatami.core.media import Dovi

_UNKNOWN_SIZE = bytes([0x01, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF])
_START_CODE = re.compile(b"\x00\x00\x01")
_PARAMETER_SETS = frozenset({32, 33, 34})  # HEVC's VPS, SPS and PPS
_KEYFRAME = 0x80


def header(width: int, height: int, codec_data: bytes, dovi: Dovi | None) -> bytes:
    """The file up to its first frame: the EBML header, the segment's start (its size left
    open, as the frames follow), its clock, and the one track."""
    ebml = _element(
        0x1A45DFA3,
        _uint(0x4286, 1)  # EBMLVersion
        + _uint(0x42F7, 1)  # EBMLReadVersion
        + _uint(0x42F2, 4)  # EBMLMaxIDLength
        + _uint(0x42F3, 8)  # EBMLMaxSizeLength
        + _text(0x4282, "matroska")  # DocType
        + _uint(0x4287, 4)  # DocTypeVersion
        + _uint(0x4285, 2),  # DocTypeReadVersion
    )
    info = _element(
        0x1549A966,
        _uint(0x2AD7B1, 1)  # TimestampScale: a nanosecond
        + _text(0x4D80, "Tatami")  # MuxingApp
        + _text(0x5741, "Tatami"),  # WritingApp
    )
    entry = (
        _uint(0xD7, 1)  # TrackNumber
        + _uint(0x73C5, 1)  # TrackUID
        + _uint(0x83, 1)  # TrackType: video
        + _uint(0x9C, 0)  # FlagLacing
        + _text(0x86, "V_MPEGH/ISO/HEVC")  # CodecID
        + _element(0x63A2, codec_data)  # CodecPrivate
        + _element(0xE0, _uint(0xB0, width) + _uint(0xBA, height))  # Video
    )
    if dovi is not None:
        kind = int.from_bytes(record_kind(dovi), "big")
        mapping = _uint(0x41E7, kind) + _element(0x41ED, record(dovi))  # type, its data
        entry += _element(0x41E4, mapping)  # BlockAdditionMapping
    tracks = _element(0x1654AE6B, _element(0xAE, entry))
    return ebml + (0x18538067).to_bytes(4, "big") + _UNKNOWN_SIZE + info + tracks


def frame(nanoseconds: int, data: bytes, *, key: bool) -> bytes:
    """One frame, in a cluster of its own at its time."""
    block = bytes([0x81, 0x00, 0x00, _KEYFRAME if key else 0x00]) + data  # track 1, at +0
    return _element(0x1F43B675, _uint(0xE7, nanoseconds) + _element(0xA3, block))


def nanoseconds(time: int, time_base: Fraction) -> int:
    """A time in a time base's units, in nanoseconds, to the nearest."""
    return round(time * time_base * 1_000_000_000)


def parameter_sets(first: bytes) -> bytes:
    """The VPS, SPS and PPS of a raw HEVC picture's first frame, with start codes: what ffmpeg
    reads as its codec data."""
    return b"".join(
        b"\x00\x00\x00\x01" + unit for unit in units(first) if _kind(unit) in _PARAMETER_SETS
    )


def units(data: bytes) -> list[bytes]:
    """The NAL units of raw HEVC with start codes, without them (or the zeros before them)."""
    starts = [found.end() for found in _START_CODE.finditer(data)]
    found: list[bytes] = []
    for number, start in enumerate(starts):
        end = starts[number + 1] - 3 if number + 1 < len(starts) else len(data)
        unit = data[start:end]
        if number + 1 < len(starts):
            unit = unit.rstrip(b"\x00")  # the next start code's leading zero
        if unit:
            found.append(unit)
    return found


def _kind(unit: bytes) -> int:
    return (unit[0] >> 1) & 0x3F


def _element(element: int, data: bytes) -> bytes:
    """An element: its ID, its size (always 8 bytes), and its data."""
    size = bytes([0x01]) + len(data).to_bytes(7, "big")
    return element.to_bytes((element.bit_length() + 7) // 8, "big") + size + data


def _uint(element: int, value: int) -> bytes:
    return _element(element, value.to_bytes(max(1, (value.bit_length() + 7) // 8), "big"))


def _text(element: int, value: str) -> bytes:
    return _element(element, value.encode("ascii"))
