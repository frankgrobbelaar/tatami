"""What the tests that run ffmpeg share: ffmpeg itself, found through TATAMI_FFMPEG_DIR (CI has
none, so every test here is skipped there), the encoder this PC makes copies with, the made-up
clips, and a drive of the test's own."""

import os
import subprocess
from pathlib import Path

import pytest

from tatami.core.encode import ENCODERS, Encoder, picture_options
from tatami.ffmpeg import Programs
from tatami.places import Places
from tests.media.clips import Clips

_EXE = ".exe" if os.name == "nt" else ""
# Read as the tests are collected: each test then runs without it (tests/conftest.py), so the
# engine's own tool handling never sees it.
_FOLDER = os.environ.get("TATAMI_FFMPEG_DIR")


def _programs() -> Programs | None:
    folder = _FOLDER
    if not folder:
        return None
    ffmpeg, ffprobe = Path(folder) / f"ffmpeg{_EXE}", Path(folder) / f"ffprobe{_EXE}"
    if not ffmpeg.is_file() or not ffprobe.is_file():
        return None
    return Programs((str(ffmpeg),), (str(ffprobe),))


def _starts(programs: Programs, encoder: Encoder) -> bool:
    command = [
        *programs.ffmpeg,
        *("-nostdin", "-v", "error", "-f", "lavfi", "-i"),
        "testsrc2=size=256x144:rate=24:duration=0.25",
        *picture_options(encoder, encoder.starts["same"]),
        *("-f", "null", "-"),
    ]
    return subprocess.run(command, capture_output=True, timeout=60, check=False).returncode == 0


@pytest.fixture(scope="session")
def programs() -> Programs:
    found = _programs()
    if found is None:
        pytest.skip("needs ffmpeg: set TATAMI_FFMPEG_DIR to a folder holding it")
    return found


@pytest.fixture(scope="session")
def encoder(programs: Programs) -> Encoder:
    """The card's HEVC encoder where one works, else SVT-AV1 on the processor."""
    for name in ("hevc_nvenc", "hevc_amf", "hevc_qsv", "libsvtav1"):
        if _starts(programs, ENCODERS[name]):
            return ENCODERS[name]
    pytest.skip("no encoder Tatami knows works on this PC")


@pytest.fixture(scope="session")
def svt(programs: Programs) -> Encoder:
    if not _starts(programs, ENCODERS["libsvtav1"]):
        pytest.skip("SVT-AV1 doesn't work here")
    return ENCODERS["libsvtav1"]


@pytest.fixture(scope="session")
def clips(programs: Programs, tmp_path_factory: pytest.TempPathFactory) -> Clips:
    return Clips(programs, tmp_path_factory.mktemp("clips"))


@pytest.fixture
def drive(tmp_path: Path) -> Path:
    """A drive of the test's own: its videos under Videos, Tatami's folders at its top."""
    (tmp_path / "drive" / "Videos").mkdir(parents=True)
    return tmp_path / "drive"


@pytest.fixture
def places(drive: Path) -> Places:
    return Places(root_of=lambda _: drive)
