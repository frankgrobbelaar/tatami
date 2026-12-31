"""Paths on a drive that has another letter now (tatami/core/letters.py)."""

import time

import pytest

from tatami.core.letters import Move, moved, none_under_another, title_moved

VIDEOS = Move("E:\\Videos", "M:\\Videos")


@pytest.mark.parametrize(
    ("path", "now"),
    [
        ("E:\\Videos", "M:\\Videos"),
        ("E:\\Videos\\Holidays\\Beach.mkv", "M:\\Videos\\Holidays\\Beach.mkv"),
        ("e:\\videos\\Garden.mp4", "M:\\Videos\\Garden.mp4"),  # Windows' paths in any case
        ("E:\\Videos 2018\\Garden.mp4", "E:\\Videos 2018\\Garden.mp4"),  # another folder
        ("F:\\Videos\\Garden.mp4", "F:\\Videos\\Garden.mp4"),
    ],
)
def test_what_was_in_a_folder_is_where_the_folder_is(path: str, now: str):
    assert moved(path, [VIDEOS]) == now


def test_a_whole_drive_moves_with_all_thats_on_it():
    drive = Move("E:\\", "M:\\")

    assert moved("E:\\", [drive]) == "M:\\"
    assert moved("E:\\Videos\\Garden.mp4", [drive]) == "M:\\Videos\\Garden.mp4"
    assert title_moved("E:\\, F:\\Phone", [drive]) == "M:\\, F:\\Phone"
    assert title_moved("E:\\Videos", [drive]) == "M:\\Videos"


def test_drives_that_swapped_letters_dont_follow_each_other():
    swapped = [Move("E:\\Videos", "M:\\Videos"), Move("M:\\Videos", "E:\\Videos")]

    assert moved("E:\\Videos\\Beach.mkv", swapped) == "M:\\Videos\\Beach.mkv"
    assert moved("M:\\Videos\\Beach.mkv", swapped) == "E:\\Videos\\Beach.mkv"
    assert title_moved("E:\\Videos, M:\\Videos", swapped) == "M:\\Videos, E:\\Videos"


@pytest.mark.parametrize(
    ("title", "now"),
    [
        ("E:\\Videos", "M:\\Videos"),
        ("D:\\Films, E:\\Videos", "D:\\Films, M:\\Videos"),
        ("E:\\Videos\\Holidays, F:\\Phone", "M:\\Videos\\Holidays, F:\\Phone"),
        ("E:\\Videos 2018", "E:\\Videos 2018"),
    ],
)
def test_a_jobs_title_names_its_folders_where_they_are(title: str, now: str):
    assert title_moved(title, [VIDEOS]) == now
    assert title_moved(title, []) == title


@pytest.mark.parametrize("name", ["Straße", "F\u0131lm", "\u0130zmir"])
def test_a_folder_whose_name_changes_length_with_its_case_is_named_too(name: str):
    move = Move(f"E:\\{name}", f"M:\\{name}")

    assert title_moved(f"E:\\{name}, F:\\Phone", [move]) == f"M:\\{name}, F:\\Phone"
    assert title_moved("E:\\Film", [move]) == "E:\\Film"


def test_a_folder_with_a_comma_in_its_name_is_named_whole():
    move = Move("E:\\Beach, 2018", "M:\\Beach, 2018")

    assert title_moved("E:\\Beach, 2018, F:\\Phone", [move]) == "M:\\Beach, 2018, F:\\Phone"


def test_thousands_of_ticks_come_together_in_a_moment():
    """The records are held for it, and a start waits."""
    ticks = [f"M:\\Videos\\Trip {number // 24}\\{number}.mkv" for number in range(5000)]
    began = time.perf_counter()

    assert len(none_under_another([*ticks, *ticks, "M:\\Videos\\Trip 7"])) == 5000 - 24 + 1

    assert time.perf_counter() - began < 1


def test_ticks_from_two_places_are_each_kept_once_and_none_under_another():
    ticks = ["M:\\Videos\\Holidays", "m:\\videos", "M:\\Videos", "F:\\Phone\\Garden.mp4"]

    assert none_under_another(ticks) == ["m:\\videos", "F:\\Phone\\Garden.mp4"]
