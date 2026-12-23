"""Which tracks a copy keeps with Only these languages, and what it leaves out."""

from tatami.core.keeping import (
    LeftOut,
    keeping,
    kept,
    left_out,
    left_out_from_json,
    left_out_to_json,
    spoken,
)
from tatami.core.media import Media
from tests.core.reports import attachment, audio, media, subtitle, video


def _film() -> Media:
    """A made-up film: English and Spanish sound (Spanish the default), Japanese commentary with
    no language, English, Spanish and French subtitles (Spanish forced), and a font."""
    return media(
        "mkv",
        video(),
        audio(1, disposition={}, tags={"language": "eng"}),
        audio(2, disposition={"default": 1}, tags={"language": "spa"}),
        audio(3, disposition={}, tags={"title": "Commentary"}),
        subtitle(4, tags={"language": "eng"}),
        subtitle(5, disposition={"forced": 1, "default": 1}, tags={"language": "spa"}),
        subtitle(6, tags={"language": "fre"}),
        attachment(7),
    )


def test_keep_all_keeps_every_track_as_it_is():
    found = keeping(_film(), None, {})

    assert [each.index for each in found.tracks] == [0, 1, 2, 3, 4, 5, 6, 7]
    assert not found.changed
    assert found.signature is None
    assert left_out(found) is None


def test_only_the_chosen_languages_and_those_that_dont_say_are_kept():
    found = keeping(_film(), ["en"], {})

    assert [each.index for each in found.tracks] == [0, 1, 3, 4, 7]  # picture and font too
    assert [each.index for each in found.left_out] == [2, 5, 6]
    assert left_out(found) == LeftOut(1, 2, ("spa", "fra"))


def test_the_default_moves_to_the_first_kept_track_of_its_kind():
    found = keeping(_film(), ["eng"], {})

    assert found.marks == {1: frozenset({"default"}), 4: frozenset({"default"})}
    sound = next(each for each in found.tracks if each.index == 1)
    assert found.marks_of(sound) == frozenset({"default"})


def test_a_kept_default_stays_where_it_is():
    found = keeping(_film(), ["spa", "eng"], {})

    assert found.marks == {}
    assert [each.index for each in found.left_out] == [6]


def test_whispers_name_decides_for_a_track_that_doesnt_say():
    dropped = keeping(_film(), ["eng"], {3: "jpn"})
    named = keeping(_film(), ["eng", "jpn"], {3: "jpn"})
    unsure = keeping(_film(), ["eng"], {3: None})

    assert 3 not in [each.index for each in dropped.tracks]
    assert left_out(dropped) == LeftOut(2, 2, ("spa", "jpn", "fra"))  # by Whisper's name
    assert named.named == {3: "jpn"}  # the copy carries Whisper's name for it
    assert 3 in [each.index for each in unsure.tracks]  # couldn't tell: kept
    assert unsure.named == {}


def test_a_copy_is_never_silent():
    found = keeping(_film(), ["kor"], {3: "jpn"})

    assert [each.index for each in found.tracks if each.kind == "audio"] == [1, 2, 3]
    assert found.every_sound
    assert found.marks == {}  # the sound's default stayed
    assert left_out(found) == LeftOut(0, 3, ("eng", "spa", "fra"), every_sound=True)


def test_subtitles_that_dont_say_are_kept():
    found = keeping(media("mkv", video(), audio(1), subtitle(2, tags={})), ["jpn"], {})

    assert [each.index for each in found.tracks] == [0, 1, 2]  # English sound: every sound kept
    assert found.every_sound


def test_a_cover_image_is_kept_and_isnt_counted_as_sound():
    cover = video(3, codec_name="mjpeg", disposition={"attached_pic": 1})
    film = media("mkv", video(), audio(1), audio(2, tags={"language": "fre"}), cover)

    found = keeping(film, ["eng"], {})

    assert [each.index for each in found.tracks] == [0, 1, 3]
    assert [each.index for each in spoken(film)] == [1, 2]


def test_the_rule_reads_any_way_a_file_names_a_language():
    held, every = kept(spoken(media("mp4", video(), audio(1, tags={"language": "fra"}))),
                       ["fre"], {})  # fmt: skip

    assert held == frozenset({1})
    assert not every


def test_the_signature_tells_one_copys_tracks_from_anothers():
    english = keeping(_film(), ["eng"], {})
    both = keeping(_film(), ["eng", "spa"], {})

    assert english.signature != both.signature
    assert english.signature == keeping(_film(), ["en"], {}).signature


def test_what_was_left_out_is_kept_and_read_back():
    found = LeftOut(2, 3, ("spa", None), every_sound=False)

    assert left_out_from_json(left_out_to_json(found)) == found
    assert left_out_from_json({"sound": "two"}) is None
    assert left_out_from_json(None) is None
