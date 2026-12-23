"""Made-up Dolby Vision and HDR10+ videos, for the tests that carry the extra layer into a copy:
an HEVC 10-bit picture from lavfi's test source made on this PC's card, its RPUs from dovi_tool's
generator and its HDR10+ metadata made up here, each put in by its tool; then written with its
times by Tatami's own Matroska writer (ffmpeg can't time a raw picture), and given a sound and
its container by ffmpeg. Nothing in them is anyone's film."""

import json
import subprocess
from collections.abc import Sequence
from fractions import Fraction
from pathlib import Path

from tatami.core import matroska
from tatami.core.encode import Encoder, picture_options
from tatami.core.media import Dovi
from tatami.ffmpeg import Programs

SECONDS = 4
FILM = Fraction(24000, 1001)
PQ = "color_primaries=bt2020:color_trc=smpte2084:colorspace=bt2020nc:range=tv"
HLG = "color_primaries=bt2020:color_trc=arib-std-b67:colorspace=bt2020nc:range=tv"
# dovi_tool's generator's name for each kind, the base layer's colour and the record's
# compatibility: 8 is 8.1 (on HDR10), 84 is 8.4 (on HLG, as a phone films), 5 its own colour.
KINDS: dict[int, tuple[str, str | None, int]] = {
    8: ("8.1", PQ, 1),
    84: ("8.4", HLG, 4),
    5: ("5", None, 0),
}
# HDR10+'s made-up metadata for one frame, as hdr10plus_tool writes it.
_ANCHORS = [143, 298, 447, 592, 731, 864, 891, 917, 938]
_DISTRIBUTION = {
    "DistributionIndex": [1, 5, 10, 25, 50, 75, 90, 95, 99],
    "DistributionValues": [0, 6080, 92, 1, 4, 107, 726, 1784, 5843],
}
_TIMEOUT = 120


class Layered:
    """Makes each made-up video the first time it's asked for, in `folder`."""

    def __init__(self, programs: Programs, encoder: Encoder, folder: Path) -> None:
        assert programs.dovi is not None
        assert programs.hdr10plus is not None
        self._programs = programs
        self._encoder = encoder
        self._folder = folder
        folder.mkdir(parents=True, exist_ok=True)

    def make(
        self,
        name: str,
        *,
        profile: int | None = 8,
        hdr10plus: bool = False,
        varying: bool = False,
    ) -> Path:
        """A video called `name` (its container from its extension): Dolby Vision of `profile`
        (8 for 8.1, 84 for 8.4, 5, or None for none), HDR10+ or both. `varying`: its frame rate
        varies, as a phone's does, frames missing in a pattern."""
        out = self._folder / name
        if out.exists():
            return out
        work = self._folder / f"{out.stem}-making"
        work.mkdir(exist_ok=True)
        times = _times(varying)
        made, colour, compatibility = KINDS[profile] if profile is not None else ("", PQ, 0)
        raw = self._picture(work, len(times), colour)
        dovi = None
        if profile is not None:
            raw = self._with_rpu(work, raw, len(times), made)
            dovi = Dovi(1, 0, 8 if profile == 84 else profile, 4, True, False, True, compatibility)
        if hdr10plus:
            raw = self._with_hdr10plus(work, raw, len(times))
        timed = work / "timed.mkv"
        self._write(raw, timed, times, dovi)
        mp4 = out.suffix.lower() in (".mp4", ".m4v", ".mov")
        tag = "dvh1" if profile == 5 else "hvc1"
        named = ["-tag:v", tag, "-strict", "unofficial", "-video_track_timescale", "24000"]
        self._ffmpeg(
            "-i", str(timed),
            "-f", "lavfi", "-i", f"sine=frequency=440:sample_rate=48000:duration={SECONDS}",
            "-map", "0:v", "-map", "1:a", "-c:v", "copy", "-c:a", "aac",
            "-metadata:s:a:0", "language=eng", *(named if mp4 else []), str(out),
        )  # fmt: skip
        return out

    def _picture(self, work: Path, frames: int, colour: str | None) -> Path:
        """The picture, raw, with no B-frames (its times are written as they come)."""
        colour = f",setparams={colour}" if colour else ""
        source = (
            f"testsrc2=size=1280x720:rate=24000/1001:duration={SECONDS},"
            f"noise=alls=12:allf=t,format=yuv420p10le{colour}"
        )
        raw = work / "picture.hevc"
        options = picture_options(self._encoder, self._encoder.lowest + 4)
        self._ffmpeg(
            "-f", "lavfi", "-i", source, "-frames:v", str(frames), *options, "-bf", "0",
            "-f", "hevc", str(raw),
        )  # fmt: skip
        return raw

    def _with_rpu(self, work: Path, raw: Path, frames: int, made: str) -> Path:
        assert self._programs.dovi is not None
        config = work / "rpu.json"
        config.write_text(
            json.dumps(
                {
                    "cm_version": "V40",
                    "length": frames,
                    "level6": {
                        "max_display_mastering_luminance": 1000,
                        "min_display_mastering_luminance": 1,
                        "max_content_light_level": 1000,
                        "max_frame_average_light_level": 400,
                    },
                }
            ),
            encoding="utf-8",
        )
        rpu, out = work / "rpu.bin", work / "picture-dovi.hevc"
        dovi = self._programs.dovi
        _run([*dovi, "generate", "-j", str(config), "-p", made, "-o", str(rpu)])
        _run([*dovi, "inject-rpu", "-i", str(raw), "--rpu-in", str(rpu), "-o", str(out)])
        return out

    def _with_hdr10plus(self, work: Path, raw: Path, frames: int) -> Path:
        assert self._programs.hdr10plus is not None
        metadata, out = work / "hdr10plus.json", work / "picture-hdr10plus.hevc"
        metadata.write_text(json.dumps(hdr10plus_metadata(frames)), encoding="utf-8")
        tool = self._programs.hdr10plus
        _run([*tool, "inject", "-i", str(raw), "-j", str(metadata), "-o", str(out)])
        return out

    def _write(self, raw: Path, out: Path, times: Sequence[Fraction], dovi: Dovi | None) -> None:
        """The raw picture with each frame at its time, by Tatami's own writer."""
        listed = subprocess.run(
            [
                *self._programs.ffprobe,
                *("-v", "error", "-f", "hevc", "-i", str(raw)),
                *("-show_entries", "packet=size,pos,flags", "-of", "csv=p=0"),
            ],
            capture_output=True,
            text=True,
            check=True,
            timeout=_TIMEOUT,
        )
        data = raw.read_bytes()
        frames = [line.split(",") for line in listed.stdout.splitlines() if line.strip()]
        assert len(frames) == len(times)
        with out.open("wb") as file:
            for number, ((size, place, flags, *_), time) in enumerate(
                zip(frames, times, strict=True)
            ):
                picture = data[int(place) : int(place) + int(size)]
                if number == 0:
                    codec_data = matroska.parameter_sets(picture)
                    file.write(matroska.header(1280, 720, codec_data, dovi))
                nanoseconds = round(time * 1_000_000_000)
                file.write(matroska.frame(nanoseconds, picture, key=flags.startswith("K")))

    def _ffmpeg(self, *options: str) -> None:
        _run([*self._programs.ffmpeg, "-nostdin", "-v", "error", "-y", *options])


def hdr10plus_metadata(frames: int) -> dict[str, object]:
    """Made-up HDR10+ metadata for `frames` frames, each a little brighter than the last."""
    scenes = [
        {
            "BezierCurveData": {"Anchors": _ANCHORS, "KneePointX": 164, "KneePointY": 240},
            "LuminanceParameters": {
                "AverageRGB": 200 + number % 50,
                "LuminanceDistributions": _DISTRIBUTION,
                "MaxScl": [7768, 6589, 6912],
            },
            "NumberOfWindows": 1,
            "TargetedSystemDisplayMaximumLuminance": 400,
            "SceneFrameIndex": number,
            "SceneId": 0,
            "SequenceFrameIndex": number,
        }
        for number in range(frames)
    ]
    return {
        "JSONInfo": {"HDR10plusProfile": "B", "Version": "1.0"},
        "SceneInfo": scenes,
        "SceneInfoSummary": {"SceneFirstFrameIndex": [0], "SceneFrameNumbers": [frames]},
        "ToolInfo": {"Tool": "hdr10plus_tool", "Version": "1.7.2"},
    }


def _times(varying: bool) -> list[Fraction]:
    """Each frame's time: film's 23.976 a second, or with every fifth frame missing."""
    every = range(round(SECONDS * FILM))
    return [number / FILM for number in every if not (varying and number % 5 == 3)]


def _run(command: Sequence[str]) -> None:
    subprocess.run(list(command), check=True, capture_output=True, timeout=_TIMEOUT)
