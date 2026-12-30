"""What's kept of a video between jobs. A try that left it alone after all of the work (its look
fell short, it came out no smaller, a check refused it) stays with its quality search, so the
tree says so and no job makes the copy again as it is. And a video that was moved or renamed
keeps what was read and measured of it."""

import json
import os
import sqlite3
from fractions import Fraction
from pathlib import Path

import pytest

from tatami import __version__, hardware, library, probe, search, shrink
from tatami.core.decide import Tried, copy_differs, look_lost, no_smaller
from tatami.core.encode import ENCODERS
from tatami.core.facts import facts_of, facts_to_json
from tatami.core.manifest import Manifest, Source
from tatami.core.media import media_from_ffprobe
from tatami.core.pieces import Piece
from tatami.ffmpeg import FfmpegError, Programs
from tatami.hardware import Facts as PcFacts
from tatami.places import Places
from tests.core.reports import audio, report, video
from tests.working import CHECKED, DAY, FOUND, NVIDIA

NVENC = ENCODERS["hevc_nvenc"]
NEVER = Programs(("no-ffmpeg",), ("no-ffprobe",))  # nothing here may ask ffmpeg or ffprobe
SIZE = 1_000_000
PROBE = report(video(), audio(1), size=SIZE)


@pytest.fixture
def film(tmp_path: Path, conn: sqlite3.Connection) -> Path:
    """A made-up film under a source, read and ticked, with its quality search kept: a copy of
    half its size."""
    folder = tmp_path / "Films"
    folder.mkdir()
    path = folder / "Aurora 2024.mkv"
    path.write_bytes(b"\0" * SIZE)
    hardware.keep(conn, PcFacts((NVIDIA,), "Intel Core i5-9600K", 6, 24 * 2**30), CHECKED)
    library.add_sources(conn, [str(folder)], FOUND)
    library.index(conn, str(folder), lambda: FOUND)
    remember(conn, path)
    measured(conn, path)
    library.tick_all(conn)
    return path


def remember(conn: sqlite3.Connection, path: Path) -> int:
    """What ffprobe read of a video, kept as the reader keeps it. Returns its row."""
    stat = path.stat()
    with conn:
        conn.execute(
            "INSERT INTO videos (path, size, modified, probe, read_at) VALUES (?, ?, ?, ?, ?)",
            (str(path), stat.st_size, stat.st_mtime_ns, json.dumps(PROBE), FOUND.isoformat()),
        )
        (video_id,) = conn.execute("SELECT id FROM videos WHERE path = ?", (str(path),)).fetchone()
        facts = facts_of(media_from_ffprobe(PROBE, "mkv"))
        conn.execute(
            "UPDATE files SET video_id = ?, facts = ? WHERE path = ?",
            (video_id, json.dumps(facts_to_json(facts)), str(path)),
        )
    return int(video_id)


def measured(conn: sqlite3.Connection, path: Path, predicted: int = SIZE // 2) -> int:
    (video_id,) = conn.execute("SELECT id FROM videos WHERE path = ?", (str(path),)).fetchone()
    found = search.Found(26.0, predicted, 96.0, 93.5, (), None, 40.0)
    search.keep(conn, video_id, NVENC, "same", found, FOUND)
    return int(video_id)


def on_the_tree(conn: sqlite3.Connection) -> tuple[str, str | None]:
    (found,) = library.Snapshot(conn).videos
    return found.state, found.reason


def shrunk(
    conn: sqlite3.Connection, path: Path, tmp_path: Path, **choice: object
) -> shrink.Outcome:
    return shrink.shrink(
        conn, NEVER, path, shrink.Choice(**choice), NVENC,  # type: ignore[arg-type]
        places=Places(root_of=lambda _: tmp_path), now=lambda: DAY,
    )  # fmt: skip


def test_a_try_is_kept_with_the_search_and_read_back(conn: sqlite3.Connection, film: Path):
    video_id = measured(conn, film)

    search.keep_try(conn, video_id, NVENC, "same", Tried("look", look_lost().words), DAY)

    found = search.remembered(conn, video_id, NVENC, "same", size=SIZE, least=0.10)
    assert found is not None
    assert found.tried == Tried("look", "The copy didn't keep the look, so the original stays.")
    kept = conn.execute("SELECT tried_by, tried_at FROM searches").fetchone()
    assert tuple(kept) == (__version__, DAY.isoformat())


def test_a_new_search_forgets_the_try(conn: sqlite3.Connection, film: Path):
    video_id = measured(conn, film)
    search.keep_try(conn, video_id, NVENC, "same", Tried("look", look_lost().words), DAY)

    measured(conn, film)  # searched anew: the encoder is driven another way, say

    found = search.remembered(conn, video_id, NVENC, "same", size=SIZE, least=0.10)
    assert found is not None
    assert found.tried is None


def test_a_video_whose_copy_lost_the_look_is_left_alone_on_the_tree_and_in_a_job(
    conn: sqlite3.Connection, film: Path, tmp_path: Path
):
    video_id = measured(conn, film)
    assert on_the_tree(conn) == ("worth", None)

    search.keep_try(conn, video_id, NVENC, "same", Tried("look", look_lost().words), DAY)

    assert on_the_tree(conn) == ("left", "The copy didn't keep the look, so the original stays.")
    assert library.Snapshot(conn).ticked() == []  # greyed: no job takes it
    outcome = shrunk(conn, film, tmp_path)  # and one it waits in leaves it at once
    assert outcome.left_alone is not None
    assert outcome.left_alone.why == "look"
    assert outcome.left_alone.final


def test_a_copy_that_came_out_no_smaller_is_decided_again_as_the_least_saving_is_now(
    conn: sqlite3.Connection, film: Path, tmp_path: Path
):
    video_id = measured(conn, film)
    tried = Tried("bigger", no_smaller(0.04, 0.10).words, size=960_000)
    search.keep_try(conn, video_id, NVENC, "same", tried, DAY)

    words = "The copy saved only 4%, under 10%, so the original stays."
    assert on_the_tree(conn) == ("left", words)
    outcome = shrunk(conn, film, tmp_path)
    assert outcome.left_alone is not None
    assert (outcome.left_alone.why, outcome.left_alone.words) == ("bigger", words)

    with conn:  # the owner lowers the least saving to 3%: now it would be enough
        conn.execute(
            "INSERT INTO settings (key, value) VALUES ('least_saving', '3') "
            "ON CONFLICT (key) DO UPDATE SET value = excluded.value"
        )
    assert on_the_tree(conn) == ("worth", None)


def test_a_copy_a_check_refused_is_tried_again_by_a_newer_tatami(
    conn: sqlite3.Connection, film: Path
):
    video_id = measured(conn, film)
    words = copy_differs("Track 2 is aac in the copy, not flac.").words
    search.keep_try(conn, video_id, NVENC, "same", Tried("differs", words), DAY)
    assert on_the_tree(conn) == ("left", words)

    with conn:  # as an older Tatami left it: this one may have put right what refused it
        conn.execute("UPDATE searches SET tried_by = '0.0.1'")

    assert on_the_tree(conn) == ("worth", None)


def test_a_copy_that_lost_the_look_is_tried_again_by_a_newer_tatami(
    conn: sqlite3.Connection, film: Path
):
    """The check is what said so, and a newer Tatami may check better (or read the video
    better): only a copy's size is a fact whatever made it."""
    video_id = measured(conn, film)
    search.keep_try(conn, video_id, NVENC, "same", Tried("look", look_lost().words), DAY)
    assert on_the_tree(conn) == ("left", look_lost().words)

    with conn:
        conn.execute("UPDATE searches SET tried_by = '0.0.1'")

    assert on_the_tree(conn) == ("worth", None)


def test_a_try_stands_only_for_the_quality_it_was_made_at(conn: sqlite3.Connection, film: Path):
    video_id = measured(conn, film)
    search.keep_try(conn, video_id, NVENC, "same", Tried("look", look_lost().words), DAY)

    library.keep_choices(conn, library.Choices("replace", "keep", None, "closer", "hevc"))

    assert on_the_tree(conn) == ("worth", None)  # "Closer" is another search, and another copy


def test_a_video_that_was_renamed_keeps_what_was_read_and_measured_of_it(
    conn: sqlite3.Connection, film: Path
):
    video_id = measured(conn, film)
    search.keep_try(conn, video_id, NVENC, "same", Tried("look", look_lost().words), DAY)
    renamed = film.with_name("Aurora (2024).mkv")
    film.rename(renamed)
    library.index(conn, str(film.parent), lambda: DAY)

    assert library.read_one(conn, NEVER, DAY)  # ffprobe isn't asked: it's the same video

    (row,) = conn.execute("SELECT id, path FROM videos").fetchall()
    assert (row["id"], row["path"]) == (video_id, str(renamed))
    assert on_the_tree(conn) == ("left", "The copy didn't keep the look, so the original stays.")


def test_a_video_moved_to_another_folder_is_known_there(conn: sqlite3.Connection, film: Path):
    video_id = measured(conn, film)
    season = film.parent / "Season 1"
    season.mkdir()
    moved = film.rename(season / film.name)

    found, media = probe.remembered(conn, NEVER, moved, DAY)

    assert found == video_id
    assert media.video is not None
    assert search.remembered(conn, found, NVENC, "same", size=SIZE, least=0.10) is not None


def test_a_copy_of_a_video_that_is_still_there_is_read_as_its_own(
    conn: sqlite3.Connection, film: Path
):
    """Only a video that's no longer where it was read has moved: one that's still there has a
    copy beside it, which is read for itself."""
    copy = film.with_name("Aurora 2024 (copy).mkv")
    copy.write_bytes(film.read_bytes())
    stat = film.stat()
    os.utime(copy, ns=(stat.st_atime_ns, stat.st_mtime_ns))

    with pytest.raises(FfmpegError, match="couldn't start"):
        probe.remembered(conn, NEVER, copy, DAY)  # it asks ffprobe


def test_another_kind_of_file_of_the_same_size_and_time_isnt_the_video_moved(
    conn: sqlite3.Connection, film: Path
):
    stat = film.stat()
    other = film.with_suffix(".mp4")  # an .mp4 isn't the .mkv renamed: its copy differs
    film.rename(other)
    assert other.stat().st_mtime_ns == stat.st_mtime_ns

    with pytest.raises(FfmpegError, match="couldn't start"):
        probe.remembered(conn, NEVER, other, DAY)


def test_work_left_from_another_quality_isnt_carried_on(tmp_path: Path):
    """A checked copy left waiting by a job at "Same look" (its video was open) mustn't go in
    for a later job at "Closer look": it was checked against the other look."""
    encoder = ENCODERS["hevc_nvenc"]
    source = Source("D:\\Videos\\Aurora 2024.mkv", 1_000_000, 1_700_000_000_000_000_000)
    pieces = (Piece(0, 0, 240, Fraction(0), None, Fraction(10)),)
    left = Manifest(
        source, encoder.name, 24.0, "same", 93.0, Fraction(1, 1000), 0, 240, pieces,
        retried=True, checked=True,
    )  # fmt: skip
    shrink._write(tmp_path, left)  # pyright: ignore[reportPrivateUsage]

    carried = shrink._manifest  # pyright: ignore[reportPrivateUsage]
    assert carried(tmp_path, source, encoder, 26.0, "same") == left
    assert carried(tmp_path, source, encoder, 26.0, "closer") is None
