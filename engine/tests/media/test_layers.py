"""Dolby Vision and HDR10+ carried into the copy (docs/stack/dolby-vision.md): the extra layer of
each frame taken out of the original and put into the new picture, which keeps every frame's
time, its B-frames and all; the container's Dolby Vision record kept; and a stop carrying on.
Made-up videos (tests/media/layered.py), shrunk on this PC's card with the real tools: set
TATAMI_DOVI_TOOL_DIR and TATAMI_HDR10PLUS_TOOL_DIR to folders holding them."""

import json
import os
import sqlite3
import subprocess
from pathlib import Path

import pytest

from tatami import probe
from tatami.core.encode import Encoder
from tatami.core.layers import HDR10PLUS, RPU, hdr10plus_frames
from tatami.ffmpeg import Programs
from tatami.places import WORK, Places
from tatami.shrink import Choice
from tests.media.helpers import ANY_SAVING, on_drive, same_frames, shrunk, stop_when
from tests.media.layered import Layered

pytestmark = pytest.mark.slow

_EXE = ".exe" if os.name == "nt" else ""
# Read as the tests are collected, as TATAMI_FFMPEG_DIR is (tests/media/conftest.py).
_DOVI = os.environ.get("TATAMI_DOVI_TOOL_DIR")
_HDR10PLUS = os.environ.get("TATAMI_HDR10PLUS_TOOL_DIR")


@pytest.fixture(scope="session")
def tools(programs: Programs) -> Programs:
    """ffmpeg with dovi_tool and hdr10plus_tool beside it."""
    dovi = Path(_DOVI or "") / f"dovi_tool{_EXE}"
    hdr10plus = Path(_HDR10PLUS or "") / f"hdr10plus_tool{_EXE}"
    if not (_DOVI and _HDR10PLUS and dovi.is_file() and hdr10plus.is_file()):
        pytest.skip("needs dovi_tool and hdr10plus_tool: set TATAMI_DOVI_TOOL_DIR and its friend")
    return Programs(programs.ffmpeg, programs.ffprobe, True, (str(dovi),), (str(hdr10plus),))


@pytest.fixture(scope="session")
def layered(tools: Programs, encoder: Encoder, tmp_path_factory: pytest.TempPathFactory) -> Layered:
    if encoder.format != "hevc":
        pytest.skip("needs a graphics card that makes HEVC, which the layers go into")
    return Layered(tools, encoder, tmp_path_factory.mktemp("layered"))


def saved_beside(drive: Path) -> Choice:
    """Copies saved to a folder of their own, so each original stays to compare with."""
    return Choice(least=ANY_SAVING, folder=drive / "Smaller")


def rpus(tools: Programs, path: Path) -> bytes:
    """Every frame's Dolby Vision metadata in a file, as dovi_tool reads it."""
    return _taken(tools, path, [*(tools.dovi or ()), "extract-rpu", "-", "-o"], "rpu.bin")


def hdr10plus(tools: Programs, path: Path) -> list[dict[str, object]]:
    """Every frame's HDR10+ metadata in a file, as hdr10plus_tool reads it."""
    text = _taken(tools, path, [*(tools.hdr10plus or ()), "extract", "-", "-o"], "meta.json")
    found = hdr10plus_frames(text.decode("utf-8"))
    assert found is not None
    return found


def _taken(tools: Programs, path: Path, tool: list[str], name: str) -> bytes:
    out = path.with_name(f"{path.stem}-{name}")
    feed = subprocess.Popen(
        [
            *tools.ffmpeg,
            *("-nostdin", "-v", "error", "-i", str(path), "-map", "0:v:0", "-c:v", "copy"),
            *("-bsf:v", "hevc_mp4toannexb", "-f", "hevc", "-"),
        ],
        stdout=subprocess.PIPE,
    )
    subprocess.run([*tool, str(out)], stdin=feed.stdout, capture_output=True, check=True)
    feed.wait()
    try:
        return out.read_bytes()
    finally:
        out.unlink()


def test_dolby_vision_goes_into_every_frame_of_the_copy(
    conn: sqlite3.Connection, tools: Programs, encoder: Encoder, layered: Layered, drive: Path,
    places: Places,
):  # fmt: skip
    path = on_drive(layered.make("Aurora 2024.mkv"), drive)

    outcome = shrunk(conn, tools, path, encoder, places, choice=saved_beside(drive))

    assert outcome.done, outcome.left_alone
    copy = drive / "Smaller" / path.name
    before, after = same_frames(tools, path, copy)  # every frame at its time, in pieces of a second
    assert before.video is not None
    assert after.video is not None
    assert after.video.dovi == before.video.dovi  # profile 8.1, its level and all
    assert rpus(tools, copy) == rpus(tools, path)
    assert after.video.codec == "hevc"
    assert not any((drive / WORK).rglob("*.*"))  # the layer's files went with the work folder


def test_hdr10_plus_goes_into_every_frame_of_the_copy(
    conn: sqlite3.Connection, tools: Programs, encoder: Encoder, layered: Layered, drive: Path,
    places: Places,
):  # fmt: skip
    path = on_drive(layered.make("Canyon 2023.mkv", profile=None, hdr10plus=True), drive)

    outcome = shrunk(conn, tools, path, encoder, places, choice=saved_beside(drive))

    assert outcome.done, outcome.left_alone
    copy = drive / "Smaller" / path.name
    _, after = same_frames(tools, path, copy)
    assert after.video is not None
    assert after.video.hdr10plus
    assert after.video.dovi is None
    assert hdr10plus(tools, copy) == hdr10plus(tools, path)


def test_both_layers_go_into_an_mp4(
    conn: sqlite3.Connection, tools: Programs, encoder: Encoder, layered: Layered, drive: Path,
    places: Places,
):  # fmt: skip
    path = on_drive(layered.make("Harbour 2022.mp4", hdr10plus=True), drive)

    outcome = shrunk(conn, tools, path, encoder, places, choice=saved_beside(drive))

    assert outcome.done, outcome.left_alone
    copy = drive / "Smaller" / path.name
    before, after = same_frames(tools, path, copy)
    assert before.video is not None
    assert after.video is not None
    assert after.video.dovi == before.video.dovi  # an MP4's dvvC box
    assert after.video.hdr10plus
    assert after.streams[after.video.index].codec_tag == "hvc1"
    assert rpus(tools, copy) == rpus(tools, path)
    assert hdr10plus(tools, copy) == hdr10plus(tools, path)


def test_profile_5_keeps_its_record_and_plays_only_as_dolby_vision(
    conn: sqlite3.Connection, tools: Programs, encoder: Encoder, layered: Layered, drive: Path,
    places: Places,
):  # fmt: skip
    path = on_drive(layered.make("Glacier 2021.mp4", profile=5), drive)

    outcome = shrunk(conn, tools, path, encoder, places, choice=saved_beside(drive))

    assert outcome.done, outcome.left_alone
    copy = drive / "Smaller" / path.name
    before, after = same_frames(tools, path, copy)
    assert before.video is not None
    assert after.video is not None
    assert after.video.dovi == before.video.dovi
    assert after.video.dovi is not None
    assert after.video.dovi.profile == 5
    assert after.streams[after.video.index].codec_tag == "dvh1"
    assert rpus(tools, copy) == rpus(tools, path)


def test_a_phones_dolby_vision_on_hlg_keeps_its_record(
    conn: sqlite3.Connection, tools: Programs, encoder: Encoder, layered: Layered, drive: Path,
    places: Places,
):  # fmt: skip
    path = on_drive(layered.make("Beach 2025.mp4", profile=84, varying=True), drive)

    outcome = shrunk(conn, tools, path, encoder, places, choice=saved_beside(drive))

    assert outcome.done, outcome.left_alone
    copy = drive / "Smaller" / path.name
    before, after = same_frames(tools, path, copy)
    assert before.video is not None
    assert after.video is not None
    assert after.video.transfer == "arib-std-b67"
    assert after.video.dovi == before.video.dovi
    assert after.video.dovi is not None
    assert after.video.dovi.compatibility == 4  # 8.4: HLG under it
    assert rpus(tools, copy) == rpus(tools, path)


def test_a_frame_rate_that_varies_keeps_every_frames_time(
    conn: sqlite3.Connection, tools: Programs, encoder: Encoder, layered: Layered, drive: Path,
    places: Places,
):  # fmt: skip
    path = on_drive(layered.make("Kite 2020.mkv", varying=True, hdr10plus=True), drive)
    frames = probe.frames(tools, path, probe.read(tools, path))
    assert frames.variable

    outcome = shrunk(conn, tools, path, encoder, places, choice=saved_beside(drive))

    assert outcome.done, outcome.left_alone
    copy = drive / "Smaller" / path.name
    same_frames(tools, path, copy)
    assert rpus(tools, copy) == rpus(tools, path)
    assert hdr10plus(tools, copy) == hdr10plus(tools, path)


def test_a_stop_carries_on_with_the_layers_it_took_out(
    conn: sqlite3.Connection, tools: Programs, encoder: Encoder, layered: Layered, drive: Path,
    places: Places,
):  # fmt: skip
    from tatami.ffmpeg import Stopped

    path = on_drive(layered.make("Lagoon 2019.mkv", hdr10plus=True), drive)
    report, stop = stop_when(lambda progress: progress.step == "shrinking" and progress.done > 30)

    with pytest.raises(Stopped):
        shrunk(conn, tools, path, encoder, places, choice=saved_beside(drive),
               report=report, stop=stop)  # fmt: skip

    [work] = [each for each in (drive / WORK).iterdir() if each.is_dir()]
    assert (work / RPU).is_file()
    taken = (work / HDR10PLUS).read_text(encoding="utf-8")
    assert json.loads(taken)["SceneInfo"]
    outcome = shrunk(conn, tools, path, encoder, places, choice=saved_beside(drive))
    assert outcome.done, outcome.left_alone
    copy = drive / "Smaller" / path.name
    same_frames(tools, path, copy)
    assert rpus(tools, copy) == rpus(tools, path)
    assert hdr10plus(tools, copy) == hdr10plus(tools, path)


def test_without_its_tools_it_waits_for_them(
    conn: sqlite3.Connection, tools: Programs, encoder: Encoder, layered: Layered, drive: Path,
    places: Places,
):  # fmt: skip
    path = on_drive(layered.make("Aurora 2024.mkv"), drive)
    without = Programs(tools.ffmpeg, tools.ffprobe)

    outcome = shrunk(conn, without, path, encoder, places, choice=saved_beside(drive))

    assert outcome.left_alone is not None
    assert outcome.left_alone.why == "fetching"
    assert not outcome.left_alone.final
    assert "dovi_tool" in outcome.left_alone.words
