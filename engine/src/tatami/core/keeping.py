"""Which of a video's tracks its copy keeps, with "Only these languages" chosen: sound and subtitles
in the languages ticked, and everything else as it is. Pure.

- The picture, chapters, fonts and other attachments, cover images and data tracks are always
  kept.
- A sound track is kept when its language is ticked, or when it has none, unless Whisper named it
  a language that isn't ticked. A copy is never silent: when none of a video's sound would be
  kept, every sound track is.
- Subtitles are kept when their language is ticked, or when they have none.
- When the default sound or subtitle track goes, the first kept one of its kind becomes the
  default. Forced flags stay as they are.
- A track Whisper named carries its language in the copy.

"Keep all" (`chosen` None) keeps every track as it is, exactly as before there was a choice.
"""

from collections.abc import Collection, Mapping, Sequence
from dataclasses import dataclass
from typing import Protocol, cast

from tatami.core.languages import canonical
from tatami.core.media import Media, Stream
from tatami.core.pieces import Keeping, carried_tracks

_DEFAULT = "default"


class Talking(Protocol):
    """A sound or subtitle track, as the rule needs it: its place in the file, its kind ("audio"
    or "subtitle") and its language as Tatami keeps it (None: it doesn't say)."""

    @property
    def index(self) -> int: ...

    @property
    def kind(self) -> str: ...

    @property
    def language(self) -> str | None: ...


@dataclass(frozen=True)
class Spoken:
    """A track of a Media, as the rule needs it."""

    index: int
    kind: str
    language: str | None


def kept(
    tracks: Sequence[Talking], chosen: Collection[str], named: Mapping[int, str | None]
) -> tuple[frozenset[int], bool]:
    """The sound and subtitle tracks kept (by index) with the languages `chosen`, Whisper's names
    for tracks that don't say their own in `named` (None: it couldn't tell); and whether every
    sound track is kept as none was in a chosen language."""
    wanted = {canonical(each) for each in chosen} - {None}
    found: set[int] = set()
    for track in tracks:
        language = track.language
        if track.kind == "audio" and language is None:
            language = named.get(track.index)
        if language is None or language in wanted:
            found.add(track.index)
    sound = [track.index for track in tracks if track.kind == "audio"]
    every_sound = bool(sound) and not any(index in found for index in sound)
    if every_sound:
        found.update(sound)
    return frozenset(found), every_sound


def spoken(media: Media) -> list[Spoken]:
    """A video's sound and subtitle tracks, as the rule needs them."""
    return [
        Spoken(stream.index, stream.kind, canonical(stream.language))
        for stream in media.streams
        if stream.kind in ("audio", "subtitle") and not stream.cover
    ]


def keeping(
    media: Media, chosen: Collection[str] | None, named: Mapping[int, str | None]
) -> Keeping:
    """What a copy of `media` keeps with the languages `chosen` (None: "Keep all"), and Whisper's
    names for its sound tracks that don't say their own (`named`, by track)."""
    carried = carried_tracks(media)
    if chosen is None:
        return Keeping(tuple(carried))
    held, every_sound = kept(spoken(media), chosen, named)
    talking = frozenset(each.index for each in spoken(media))
    tracks = tuple(each for each in carried if each.index not in talking or each.index in held)
    gone = tuple(each for each in carried if each.index in talking and each.index not in held)
    return Keeping(
        tracks,
        named={
            each.index: language
            for each in tracks
            if each.kind == "audio"
            and canonical(each.language) is None
            and (language := named.get(each.index)) is not None
        },
        marks=_defaults(tracks, gone),
        left_out=gone,
        every_sound=every_sound,
        heard={index: language for index, language in named.items() if language is not None},
    )


def _defaults(tracks: Sequence[Stream], gone: Sequence[Stream]) -> dict[int, frozenset[str]]:
    """The default moved to the first kept track of a kind whose default went."""
    marks: dict[int, frozenset[str]] = {}
    for kind in ("audio", "subtitle"):
        lost = any(each.kind == kind and _DEFAULT in each.dispositions for each in gone)
        left = [each for each in tracks if each.kind == kind and not each.cover]
        if lost and left and not any(_DEFAULT in each.dispositions for each in left):
            first = left[0]
            marks[first.index] = first.dispositions | {_DEFAULT}
    return marks


@dataclass(frozen=True)
class LeftOut:
    """What a copy left out, as a finished video's card tells it: how many sound tracks and
    subtitles, their languages (each once, as Tatami keeps them; None for none), and whether all
    of its sound was kept as none of it was in a chosen language."""

    sound: int
    subtitles: int
    languages: tuple[str | None, ...]
    every_sound: bool = False


def left_out(keeping: Keeping) -> LeftOut | None:
    """What `keeping` leaves out; None when it keeps every track, as "Keep all" does."""
    gone = keeping.left_out
    if not gone and not keeping.every_sound:
        return None
    languages = tuple(
        dict.fromkeys(keeping.heard.get(each.index) or canonical(each.language) for each in gone)
    )
    return LeftOut(
        sum(1 for each in gone if each.kind == "audio"),
        sum(1 for each in gone if each.kind == "subtitle"),
        languages,
        keeping.every_sound,
    )


def left_out_to_json(found: LeftOut) -> dict[str, object]:
    return {
        "sound": found.sound,
        "subtitles": found.subtitles,
        "languages": list(found.languages),
        "everySound": found.every_sound,
    }


def left_out_from_json(data: object) -> LeftOut | None:
    """What a copy left out, as `left_out_to_json` kept it; None for anything else."""
    if not isinstance(data, dict):
        return None
    found = cast("dict[str, object]", data)
    sound, subtitles = found.get("sound"), found.get("subtitles")
    languages = found.get("languages")
    if not isinstance(sound, int) or not isinstance(subtitles, int):
        return None
    codes: list[str | None] = []
    if isinstance(languages, list):
        for each in cast("list[object]", languages):
            if each is None or isinstance(each, str):
                codes.append(each)
    return LeftOut(sound, subtitles, tuple(codes), found.get("everySound") is True)
