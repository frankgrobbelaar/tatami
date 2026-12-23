"""Languages as files name them, as Tatami keeps them and shows them, and what Only these
languages keeps."""

import pytest

from tatami.core.languages import NO_LANGUAGE, canonical, chosen, from_whisper, name_of, written


@pytest.mark.parametrize(
    ("given", "kept"),
    [
        ("eng", "eng"),
        ("en", "eng"),
        ("en-US", "eng"),
        ("EN_gb", "eng"),
        ("English", "eng"),
        ("fre", "fra"),  # MKV's bibliographic form
        ("fra", "fra"),  # MP4's terminology form
        ("fr-CA", "fra"),
        ("ger", "deu"),
        ("chi", "zho"),
        ("zh-Hans", "zho"),
        ("pt-BR", "por"),
        ("no", "nor"),
        ("nob", "nob"),
        ("jw", "jav"),
        ("qaa", "qaa"),  # one Tatami doesn't know is kept as it's written
        ("und", None),
        ("", None),
        (None, None),
    ],
)
def test_every_way_a_file_names_a_language_comes_to_one(given: str | None, kept: str | None):
    assert canonical(given) == kept


def test_languages_are_shown_by_name():
    assert name_of("jpn") == "Japanese"
    assert name_of("fre") == "French"
    assert name_of("mul") == "Several languages"
    assert name_of("zxx") == "No speech"
    assert name_of("qaa") == "QAA"
    assert name_of(None) == NO_LANGUAGE
    assert name_of("und") == "No language"


def test_whispers_codes_come_to_tatamis():
    assert from_whisper("ja") == "jpn"
    assert from_whisper("en") == "eng"
    assert from_whisper("haw") == "haw"
    assert from_whisper("jw") == "jav"
    assert from_whisper("xx") is None


@pytest.mark.parametrize(
    ("container", "french"),
    [("mkv", "fre"), ("webm", "fre"), ("m2ts", "fre"), ("mp4", "fra"), ("mov", "fra")],
)
def test_a_copy_names_a_language_as_its_container_does(container: str, french: str):
    assert written("fra", container) == french
    assert written("jpn", container) == "jpn"  # one form only


def test_the_chosen_languages_are_kept_in_one_form_each_once():
    assert chosen(["en", "fre", "eng", "und", 3, "French"]) == ("eng", "fra")
    assert chosen([]) is None  # none at all keeps every track
    assert chosen(None) is None
    assert chosen("eng") is None  # not a list
