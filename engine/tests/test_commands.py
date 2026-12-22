"""The command line's shrinking commands, where they need no ffmpeg: saying so without it, and
putting back a video Tatami hasn't shrunk."""

from pathlib import Path

import pytest
from typer.testing import CliRunner

from tatami.cli import app
from tatami.commands import describe
from tests.core.reports import audio, media, subtitle, video

runner = CliRunner()


@pytest.fixture
def data(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    monkeypatch.setenv("TATAMI_DATA_DIR", str(tmp_path / "Tatami"))
    monkeypatch.delenv("TATAMI_FFMPEG_DIR", raising=False)
    clip = tmp_path / "Concert 2018.mkv"
    clip.write_bytes(b"not really a video")
    return clip


@pytest.mark.parametrize("command", ["probe", "search", "shrink"])
def test_without_ffmpeg_it_says_how_to_get_it(data: Path, command: str):
    result = runner.invoke(app, [command, str(data)])

    assert result.exit_code == 2
    assert "TATAMI_FFMPEG_DIR" in result.output


def test_putting_back_a_video_tatami_hasnt_shrunk_says_so(data: Path):
    result = runner.invoke(app, ["put-back", str(data)])

    assert result.exit_code == 1
    assert "hasn't shrunk Concert 2018.mkv" in result.output


def test_a_video_is_described_a_line_a_part():
    found = media(
        "mkv",
        video(width=3840, height=2160, color_transfer="smpte2084", pix_fmt="yuv420p10le"),
        audio(1, channels=6),
        subtitle(2),
    )

    lines = describe(found)

    assert any("3840x2160" in line for line in lines)
    assert any("5.1" in line for line in lines)
