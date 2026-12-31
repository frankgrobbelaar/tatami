"""The checks a copy must pass before anything moves: it holds everything the original held, as the
original held it, with the picture in the new format (or, with "Only these languages", the tracks
kept, the languages Whisper named and the default moved). Pure: tatami/verify.py reads both files
with ffprobe, decodes the copy whole and scores it with VMAF on fresh windows, and asks these.

`unkept` asks the same of a trial copy, before any of the work (tatami/trial.py): of all but the
picture, which is a made-up one there.

Each check answers with a problem in plain words, or None.
"""

from fractions import Fraction

from tatami.core.decide import FLAC_CONTAINERS
from tatami.core.languages import canonical
from tatami.core.layers import layers_of
from tatami.core.media import Kind, Media, Stream, Video
from tatami.core.pieces import MP4_FAMILY, UNTAGGED, Keeping, carried_tracks

DURATION_FRAMES = 2  # the copy may differ in length by this many frames…
DURATION_SECONDS = Fraction(1, 10)  # …or this, whichever is more
CHAPTER_SLACK = Fraction(1, 1000)  # seconds
LOOK_SLACK = 1.0  # VMAF points a fresh window's worst moment may fall under the target
MASTERING_POINT = 0.0001  # how far a mastering display's primary or white point may move
MASTERING_SHARE = 0.001  # its brightest, as a share
MASTERING_DARKEST = 0.0002  # its darkest, in cd/m²
_LASTING = ("video", "audio", "subtitle")  # the tracks that last (a font and a cover don't)


def differences(
    original: Media, copy: Media, new_codec: str, keeping: Keeping | None = None
) -> list[str]:
    """What the copy doesn't keep of the original, or is wrong in: an empty list when nothing.
    `keeping` says which tracks it carries when not every one as it is."""
    return [
        *_kind(original, copy),
        *_one_picture(copy),
        *_picture(original, copy, new_codec),
        *_layers(original, copy),
        *_tracks(original, copy, keeping),
        *_chapters(original, copy),
        *_duration(original, copy, keeping),
        *_tag(original, copy),
    ]


def unkept(original: Media, trial: Media, keeping: Keeping | None = None) -> list[str]:
    """What a trial copy doesn't keep of the original, or is wrong in, its picture and its
    length aside: they're a made-up picture's."""
    return [
        *_kind(original, trial),
        *_one_picture(trial),
        *_tracks(original, trial, keeping),
        *_chapters(original, trial),
        *_tag(original, trial),
    ]


def turned_on(original: Media, copy: Media, keeping: Keeping) -> Kind | None:
    """The kind of the first track that's on in an MP4 copy and off in the original (nothing
    plays it unless it's chosen), or None. ffmpeg turns on the first track of a kind when the
    original has every one of them off."""
    tracks = carried_tracks(copy)
    if original.container not in MP4_FAMILY or len(tracks) != len(keeping.tracks):
        return None
    return next(
        (
            was.kind
            for was, now in zip(keeping.tracks, tracks, strict=True)
            if now.dispositions - keeping.marks_of(was) == frozenset({"default"})
        ),
        None,
    )


def _kind(original: Media, copy: Media) -> list[str]:
    if copy.format_name == original.format_name:
        return []
    return [f"The copy is a {copy.format_name} file, not {original.format_name} like the original."]


def _tag(original: Media, copy: Media) -> list[str]:
    if copy.tatami is not None or original.container in UNTAGGED:
        return []
    return ["The copy doesn't carry Tatami's tag."]


def _one_picture(copy: Media) -> list[str]:
    if copy.video is None:
        return ["The copy has no picture."]
    return [f"The copy has {copy.pictures} pictures, not one."] if copy.pictures != 1 else []


def _picture(original: Media, copy: Media, new_codec: str) -> list[str]:
    old, new = original.video, copy.video
    if old is None or new is None:
        return []
    problems: list[str] = []
    if new.codec != new_codec:
        problems.append(f"The copy's picture is {new.codec}, not {new_codec}.")
    if new.bit_depth != 10:
        problems.append(f"The copy's picture is {new.bit_depth}-bit, not 10-bit.")
    if (new.width, new.height) != (old.width, old.height):
        problems.append(
            f"The copy's picture is {new.width} by {new.height}, not {old.width} by {old.height}."
        )
    problems += _colour(old, new)
    if (new.rotation, new.flipped) != (old.rotation, old.flipped):
        problems.append("The copy doesn't turn the picture as the original does.")
    return problems


def _colour(old: Video, new: Video) -> list[str]:
    problems: list[str] = []
    for name, before, after in (
        ("colour primaries", old.primaries, new.primaries),
        ("transfer", old.transfer, new.transfer),
        ("colour matrix", old.matrix, new.matrix),
        ("colour range", old.colour_range, new.colour_range),
    ):
        if before is not None and after != before:
            problems.append(f"The copy's {name} is {after or 'unknown'}, not {before}.")
    if old.mastering is not None and not same_mastering(old.mastering, new.mastering):
        problems.append("The copy doesn't keep the HDR10 mastering display.")
    if old.light is not None and new.light != old.light:
        problems.append("The copy doesn't keep the HDR10 light levels.")
    return problems


def _layers(original: Media, copy: Media) -> list[str]:
    """A Dolby Vision copy holds the record it was given (the original's, or profile 8.1's from
    7), and an HDR10+ copy shows it on its first frames. Whether every frame kept its metadata
    is the tools' to tell (tatami/layers.py)."""
    layered, new = layers_of(original), copy.video
    if layered is None or new is None:
        return []
    problems: list[str] = []
    if layered.dovi is not None and new.dovi != layered.dovi:
        problems.append("The copy doesn't hold the original's Dolby Vision record.")
    if layered.hdr10plus and not new.hdr10plus:
        problems.append("The copy doesn't show HDR10+ on its first frames.")
    return problems


def same_mastering(
    old: tuple[tuple[str, float], ...], new: tuple[tuple[str, float], ...] | None
) -> bool:
    """Whether two mastering displays are the same, as near as their units tell: HEVC's
    50000ths and 10000ths, AV1's 65536ths and 16384ths."""
    if new is None or [key for key, _ in old] != [key for key, _ in new]:
        return False
    for (key, before), (_, after) in zip(old, new, strict=True):
        if key == "max_luminance":
            close = abs(after - before) <= max(before * MASTERING_SHARE, 1.0)
        elif key == "min_luminance":
            close = abs(after - before) <= MASTERING_DARKEST
        else:
            close = abs(after - before) <= MASTERING_POINT
        if not close:
            return False
    return True


def _tracks(original: Media, copy: Media, keeping: Keeping | None) -> list[str]:
    """Every track the copy carries (an MP4's chapter track aside: its chapters are checked
    as chapters) is the original's, in order, as it was: only the picture new, and PCM FLAC
    where the container holds FLAC; the tracks `keeping` says, when it says."""
    old_tracks = list(keeping.tracks) if keeping is not None else carried_tracks(original)
    new_tracks = carried_tracks(copy)
    if len(old_tracks) != len(new_tracks):
        return [f"The copy has {len(new_tracks)} tracks, not {len(old_tracks)}."]
    flac = original.container in FLAC_CONTAINERS
    video = original.video.index if original.video is not None else None
    problems: list[str] = []
    for place, (before, after) in enumerate(zip(old_tracks, new_tracks, strict=True), start=1):
        where = f"Track {place}"
        if after.kind != before.kind:
            problems.append(f"{where} is {after.kind} in the copy, not {before.kind}.")
            continue
        if before.index != video:
            wanted = "flac" if flac and before.integer_pcm else before.codec
            if after.codec != wanted:
                problems.append(f"{where} is {after.codec} in the copy, not {wanted}.")
            if wanted == "flac" and after.bits != before.bits:
                problems.append(f"{where} is {after.bits}-bit in the copy, not {before.bits}-bit.")
        problems += _labels(where, before, after, keeping)
    return problems


def _labels(place: str, before: Stream, after: Stream, keeping: Keeping | None) -> list[str]:
    problems: list[str] = []
    named = keeping.named.get(before.index) if keeping is not None else None
    if named is not None:  # Whisper's name for it, as the copy's container writes it
        if canonical(after.language) != named:
            problems.append(f"{place}'s language is {after.language} in the copy, not {named}.")
    elif after.language != before.language:
        problems.append(
            f"{place}'s language is {after.language} in the copy, not {before.language}."
        )
    if after.title != before.title:
        problems.append(f"{place}'s title is {after.title!r} in the copy, not {before.title!r}.")
    marks = keeping.marks_of(before) if keeping is not None else before.dispositions
    if after.dispositions != marks:
        lost = ", ".join(sorted(marks - after.dispositions)) or "none"
        added = ", ".join(sorted(after.dispositions - marks)) or "none"
        problems.append(f"{place}'s marks differ in the copy (lost: {lost}; added: {added}).")
    if after.filename != before.filename:
        problems.append(f"{place}'s file name is {after.filename!r}, not {before.filename!r}.")
    return problems


def _chapters(original: Media, copy: Media) -> list[str]:
    """Every chapter, where it was. An MP4 doesn't say where one ends (ffprobe gives the next
    one's start, or the file's end), so there only their starts and titles count."""
    old, new = original.chapters, copy.chapters
    if len(old) != len(new):
        return [f"The copy has {len(new)} chapters, not {len(old)}."]
    ends = original.container not in MP4_FAMILY
    for number, (before, after) in enumerate(zip(old, new, strict=True), start=1):
        if (
            abs(after.start - before.start) > CHAPTER_SLACK
            or (ends and abs(after.end - before.end) > CHAPTER_SLACK)
            or after.title != before.title
        ):
            return [f"Chapter {number} isn't the same in the copy."]
    return []


def _duration(original: Media, copy: Media, keeping: Keeping | None) -> list[str]:
    """The copy lasts as long as the original. A file lasts as long as its longest track, so with
    tracks left out the copy may end with what it keeps: no shorter than the longest track kept,
    when every one of them says how long it lasts (else the original's length stands)."""
    if original.duration is None or copy.duration is None:
        return [] if original.duration is None else ["The copy's length can't be read."]
    rate = original.video.rate if original.video is not None else Fraction(25)
    slack = max(DURATION_FRAMES / rate, DURATION_SECONDS)
    least = original.duration
    if keeping is not None and keeping.left_out:
        lasting = [
            each.duration for each in keeping.tracks if each.kind in _LASTING and not each.cover
        ]
        known = [length for length in lasting if length is not None]
        if known and len(known) == len(lasting):
            least = min(least, max(known))
    wanted = least if copy.duration < least else original.duration
    if copy.duration < least - slack or copy.duration > original.duration + slack:
        return [f"The copy lasts {float(copy.duration):.3f} s, not {float(wanted):.3f} s."]
    return []


def decoded(frames: int | None, expected: int, said: str) -> str | None:
    """Whether the copy's full decode went cleanly: every frame, and nothing said wrong."""
    if said.strip():
        line = said.strip().splitlines()[-1]
        return f"The copy doesn't play cleanly: ffmpeg said “{line}”."
    if frames != expected:
        return f"The copy plays {frames or 0} frames, not the original's {expected}."
    return None


def kept_look(worst: float, target: float) -> bool:
    """Whether a fresh window's worst moment is within a point of the target."""
    return worst >= target - LOOK_SLACK
