"""A shrink's manifest: what its work folder is making, so a stop, a crash or the night's end loses
one piece at most. It names the original (path, size, modified time, so a changed one starts
again) and when it was last opened before Tatami read it (which the copy takes), the encoder and
setting, the quality found, every piece planned with its exact times, the pieces done, and which
tracks a checked copy carries. Kept as JSON in the work folder (tatami/shrink.py writes it after
each piece). Pure.
"""

from collections.abc import Mapping
from dataclasses import dataclass, field, replace
from fractions import Fraction

from tatami.core import fields
from tatami.core.fields import Json
from tatami.core.pieces import Piece

VERSION = 1


@dataclass(frozen=True)
class Source:
    path: str
    size: int
    modified: int  # nanoseconds


@dataclass(frozen=True)
class Manifest:
    source: Source
    encoder: str
    setting: float
    quality: str
    target: float
    time_base: Fraction
    first: int  # the picture's first frame's time, in its time base
    frames: int  # in all
    pieces: tuple[Piece, ...]
    done: Mapping[int, int] = field(default_factory=dict[int, int])  # piece: bytes
    retried: bool = False  # made again one notch better, after the check's look failed
    checked: bool = False  # the copy passed every check and waits to be put in place
    accessed: int | None = None  # the original's last access before Tatami read it (Windows')
    mean: float | None = None  # VMAF's on the check's fresh windows, once it passed
    worst: float | None = None
    worst_at: float | None = None  # where that worst second is, in seconds after the start
    # The tracks the checked copy carries when not every one as it is (Keeping.signature): a copy
    # checked with others is put together and checked again.
    tracks: str | None = None

    def todo(self) -> list[Piece]:
        return [piece for piece in self.pieces if piece.number not in self.done]

    def frames_done(self) -> int:
        return sum(piece.frames for piece in self.pieces if piece.number in self.done)

    def with_done(self, number: int, size: int) -> Manifest:
        return replace(self, done={**self.done, number: size})


def piece_name(piece: Piece) -> str:
    return f"piece{piece.number:04d}.nut"


def to_json(manifest: Manifest) -> dict[str, object]:
    return {
        "version": VERSION,
        "source": {
            "path": manifest.source.path,
            "size": manifest.source.size,
            "modified": manifest.source.modified,
        },
        "encoder": manifest.encoder,
        "setting": manifest.setting,
        "quality": manifest.quality,
        "target": manifest.target,
        "timeBase": str(manifest.time_base),
        "first": manifest.first,
        "frames": manifest.frames,
        "pieces": [
            {
                "number": piece.number,
                "first": piece.first,
                "frames": piece.frames,
                "seek": str(piece.seek),
                "span": str(piece.span) if piece.span is not None else None,
                "duration": str(piece.duration),
            }
            for piece in manifest.pieces
        ],
        "done": {str(number): size for number, size in manifest.done.items()},
        "retried": manifest.retried,
        "checked": manifest.checked,
        "accessed": manifest.accessed,
        "mean": manifest.mean,
        "worst": manifest.worst,
        "worstAt": manifest.worst_at,
        "tracks": manifest.tracks,
    }


def from_json(data: Json) -> Manifest | None:
    """A manifest as `to_json` wrote it, or None for anything else (another version, a
    damaged file): the work then starts again."""
    if fields.whole(data, "version") != VERSION:
        return None
    source = fields.mapping(data, "source")
    path, size = fields.text(source, "path"), fields.whole(source, "size")
    modified = fields.whole(source, "modified")
    encoder, quality = fields.text(data, "encoder"), fields.text(data, "quality")
    setting, target = fields.decimal(data, "setting"), fields.decimal(data, "target")
    time_base, first = fields.exact(data, "timeBase"), fields.whole(data, "first")
    frames = fields.whole(data, "frames")
    if (
        path is None
        or size is None
        or modified is None
        or encoder is None
        or quality is None
        or setting is None
        or target is None
        or time_base is None
        or first is None
        or frames is None
    ):
        return None
    pieces = [_piece(each) for each in fields.mappings(data, "pieces")]
    if not pieces or any(piece is None for piece in pieces):
        return None
    done: dict[int, int] = {}
    for key, value in fields.mapping(data, "done").items():
        if key.isdigit() and isinstance(value, int):
            done[int(key)] = value
    return Manifest(
        Source(path, size, modified),
        encoder,
        setting,
        quality,
        target,
        time_base,
        first,
        frames,
        tuple(piece for piece in pieces if piece is not None),
        done,
        data.get("retried") is True,
        data.get("checked") is True,
        fields.whole(data, "accessed"),
        fields.decimal(data, "mean"),
        fields.decimal(data, "worst"),
        fields.decimal(data, "worstAt"),
        fields.text(data, "tracks"),
    )


def _piece(data: Json) -> Piece | None:
    number, first = fields.whole(data, "number"), fields.whole(data, "first")
    frames = fields.whole(data, "frames")
    seek, duration = fields.exact(data, "seek"), fields.exact(data, "duration")
    span = fields.exact(data, "span")
    if number is None or first is None or frames is None or seek is None or duration is None:
        return None
    return Piece(number, first, frames, seek, span, duration)
