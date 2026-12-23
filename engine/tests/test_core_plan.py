"""The plan's numbers: the size after from what's measured, each drive's room, and the samples
spread across kinds."""

from tatami.core import plan
from tatami.core.plan import Item

GB = 1_000_000_000
H264 = ("h264", 1080, False)
HEVC4K = ("hevc", 2160, True)


def item(name: str, size: int, kind: plan.Kind = H264, after: int | None = None) -> Item:
    return Item(
        rf"D:\Videos\{name}", size, "D:", kind, 600.0, guess=False, after=after,
        measured=after is not None,
    )  # fmt: skip


def test_nothing_after_till_something_is_measured():
    found = plan.numbers(
        [item("Beach.mkv", 4 * GB)], to="replace", originals="keep", into=None,
        disks={"D:": (4000 * GB, 210 * GB)},
    )  # fmt: skip

    assert found.after is None
    assert found.saves is None
    assert found.bytes == 4 * GB
    assert found.work == 600


def test_unmeasured_videos_shrink_as_the_measured_ones_of_their_kind():
    found = plan.numbers(
        [item("Beach.mkv", 4 * GB, after=1 * GB), item("Hike.mkv", 2 * GB)],
        to="replace", originals="delete", into=None, disks={"D:": (4000 * GB, 210 * GB)},
    )  # fmt: skip

    assert found.after == 1 * GB + GB // 2
    assert found.saves_percent == 75
    (room,) = found.rooms
    assert room.comes_back == 6 * GB - found.after
    assert room.needs == round(1 * GB * plan.ROOM_SHARE) + plan.ROOM_SPARE  # one at a time
    assert room.fits


def test_a_dolby_vision_or_hdr10_plus_videos_work_needs_more_room():
    layered = Item(
        r"D:\Videos\Aurora.mkv", 4 * GB, "D:", HEVC4K, 600.0, guess=False, after=1 * GB,
        measured=True, layered=True,
    )  # fmt: skip

    found = plan.numbers(
        [layered, item("Hike.mkv", 4 * GB, after=1 * GB)], to="replace", originals="delete",
        into=None, disks={"D:": (4000 * GB, 210 * GB)},
    )  # fmt: skip
    kept = plan.numbers(
        [layered], to="replace", originals="keep", into=None, disks={"D:": (4000 * GB, 210 * GB)},
    )  # fmt: skip

    (room,) = found.rooms
    assert room.needs == round(1 * GB * plan.LAYERED_SHARE) + plan.ROOM_SPARE
    (beside,) = kept.rooms
    assert beside.needs == 1 * GB + round(1 * GB * (plan.LAYERED_SHARE - 1)) + plan.ROOM_SPARE


def test_keeping_originals_needs_room_for_every_copy():
    found = plan.numbers(
        [item("Beach.mkv", 4 * GB, after=1 * GB), item("Hike.mkv", 4 * GB, after=1 * GB)],
        to="replace", originals="keep", into=None, disks={"D:": (4000 * GB, 2 * GB)},
    )  # fmt: skip

    (room,) = found.rooms
    assert room.needs > 2 * GB
    assert not room.fits
    assert not found.fits


def test_a_new_folder_takes_the_copies_on_its_drive():
    found = plan.numbers(
        [item("Beach.mkv", 4 * GB, after=1 * GB)], to="folder", originals="keep", into="F:",
        disks={"D:": (4000 * GB, 210 * GB), "F:": (1000 * GB, 500 * GB)},
    )  # fmt: skip

    d, f = found.rooms
    assert (d.drive, d.comes_back, d.needs) == ("D:", 0, 0)
    assert f.drive == "F:"
    assert f.needs > 1 * GB


def test_samples_go_across_kinds_biggest_first():
    items = [
        item("a.mkv", 1 * GB), item("b.mkv", 3 * GB), item("c.mkv", 2 * GB),
        item("d.mkv", 5 * GB, kind=HEVC4K), item("e.mkv", 1 * GB, after=GB // 2),
    ]  # fmt: skip

    assert plan.samples(items, limit=3) == [
        r"D:\Videos\b.mkv",
        r"D:\Videos\d.mkv",
        r"D:\Videos\c.mkv",
    ]
