"""The tick rules: a decision holds for everything under it, the deepest wins, a folder fully
ticked takes in what's added later and one part ticked keeps exactly what was ticked."""

from tatami.core import ticks

ROOT = r"D:\Videos"
HOLIDAYS = r"D:\Videos\Holidays"
GARDEN = r"D:\Videos\Garden"
VIDEOS = {
    ROOT: [HOLIDAYS, GARDEN, r"D:\Videos\Concert 2018.mkv"],
    HOLIDAYS: [r"D:\Videos\Holidays\Beach.mkv", r"D:\Videos\Holidays\Hike.mp4"],
    GARDEN: [r"D:\Videos\Garden\Spring.mov"],
}


def videos_under(folder: str) -> list[str]:
    found: list[str] = []
    for child in VIDEOS.get(folder, []):
        found.extend(videos_under(child) if child in VIDEOS else [child])
    return found


def children(folder: str) -> list[str]:
    return VIDEOS.get(folder, [])


def ancestors(path: str) -> list[str]:
    found: list[str] = []
    for folder in (HOLIDAYS, GARDEN, ROOT):
        if ticks.inside(path, folder):
            found.append(folder)
    return found


def ticked_videos(found: frozenset[str]) -> set[str]:
    return {video for video in videos_under(ROOT) if ticks.ticked(video, found)}


def test_ticking_a_folder_ticks_everything_under_it():
    found = ticks.tick(frozenset(), HOLIDAYS, ancestors(HOLIDAYS), videos_under)

    assert found == {HOLIDAYS}
    assert ticked_videos(found) == set(videos_under(HOLIDAYS))


def test_a_folder_whose_every_video_is_ticked_is_ticked_whole():
    found: frozenset[str] = frozenset()
    for video in videos_under(ROOT):
        found = ticks.tick(found, video, ancestors(video), videos_under)

    assert found == {ROOT}  # so videos added under it later are ticked too


def test_unticking_under_a_ticked_folder_keeps_the_rest_ticked():
    found = ticks.untick(frozenset({ROOT}), r"D:\Videos\Holidays\Beach.mkv", children)

    assert ticked_videos(found) == set(videos_under(ROOT)) - {r"D:\Videos\Holidays\Beach.mkv"}
    # Nothing above Holidays is in the set now: it's part ticked, and keeps exactly that.
    assert ROOT not in found
    assert HOLIDAYS not in found


def test_unticking_a_folder_unticks_everything_under_it():
    found = ticks.untick(frozenset({ROOT}), HOLIDAYS, children)

    assert ticked_videos(found) == set(videos_under(ROOT)) - set(videos_under(HOLIDAYS))


def test_paths_compare_in_any_case_and_with_either_slash():
    assert ticks.ticked("d:/videos/holidays/beach.mkv", frozenset({HOLIDAYS}))
    assert not ticks.ticked(r"D:\Videos\Holidays 2", frozenset({HOLIDAYS}))


def test_a_folder_says_all_some_or_none():
    assert ticks.state(3, 3) == "all"
    assert ticks.state(1, 3) == "some"
    assert ticks.state(0, 3) == "none"
    assert ticks.state(0, 0) == "none"
