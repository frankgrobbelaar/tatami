"""Running ffmpeg: its progress read as it goes, a stop that kills it at once, below-normal
priority, and what it says when it fails. A small Python program stands in for ffmpeg."""

import ctypes
import sys
import time
from collections.abc import Sequence
from ctypes import wintypes
from pathlib import Path

import pytest

from tatami.core.encode import CARD_DECODING
from tatami.core.hardware import Checked, Tried
from tatami.ffmpeg import (
    FfmpegError,
    Programs,
    Stopped,
    first_words,
    last_words,
    run,
    run_checked,
    run_decoding,
)
from tatami.pc_check import pace, with_times

# A stand-in for ffmpeg: progress blocks on its output, a line on its error output, then what
# its first argument says: "end", "fail", "hang" or "priority" (prints its priority class).
_FAKE = r"""
import ctypes, sys, time
what = sys.argv[1]
for frame in (24, 48):
    print(f"frame={frame}", f"out_time_us={frame * 41708}", "speed=2.0x", "progress=continue",
          sep="\n", flush=True)
print("[hevc_nvenc @ 0x1f] Starting the encoder", file=sys.stderr, flush=True)
if what == "priority":
    kernel = ctypes.WinDLL("kernel32")
    kernel.GetCurrentProcess.restype = ctypes.c_void_p
    kernel.GetPriorityClass.argtypes = (ctypes.c_void_p,)
    print(f"class={kernel.GetPriorityClass(kernel.GetCurrentProcess())}", flush=True)
if what == "fail":
    print("[hevc_nvenc @ 0x1f] No capable devices found", file=sys.stderr, flush=True)
    sys.exit(1)
if what == "hang":
    time.sleep(60)
print("frame=72", "progress=end", sep="\n", flush=True)
"""


@pytest.fixture
def fake(tmp_path: Path) -> Programs:
    script = tmp_path / "fake_ffmpeg.py"
    script.write_text(_FAKE, encoding="utf-8")
    return Programs((sys.executable, str(script)), (sys.executable, str(script)))


def test_progress_is_passed_on_as_it_comes(fake: Programs):
    frames: list[int | None] = []

    ran = run(fake, [*fake.ffmpeg, "end"], progress=lambda tick: frames.append(tick.frame))

    assert ran.code == 0
    assert frames == [24, 48, 72]
    assert ran.last is not None
    assert ran.last.end
    assert ran.said == ["[hevc_nvenc @ 0x1f] Starting the encoder"]


def test_without_a_progress_listener_the_output_is_kept(fake: Programs):
    ran = run(fake, [*fake.ffmpeg, "end"])

    assert "frame=72" in ran.out


def test_a_stop_kills_it_at_once(fake: Programs):
    started = time.monotonic()
    asked = [False]

    def told(_tick: object) -> None:
        asked[0] = True  # once it has started making frames

    with pytest.raises(Stopped):
        run(fake, [*fake.ffmpeg, "hang"], progress=told, stop=lambda: asked[0])

    assert time.monotonic() - started < 10  # not the minute it would have taken


def test_a_stop_asked_before_it_starts_starts_nothing(fake: Programs, tmp_path: Path):
    started = tmp_path / "started"
    program = [sys.executable, "-c", f"open({str(started)!r}, 'w').close()"]

    with pytest.raises(Stopped):
        run(fake, program, stop=lambda: True)

    assert not started.exists()


def test_a_failure_says_why_in_ffmpegs_own_words(fake: Programs):
    with pytest.raises(FfmpegError) as raised:
        run_checked(fake, [*fake.ffmpeg, "fail"], "Making the copy")

    assert str(raised.value) == "Making the copy failed: No capable devices found."
    assert raised.value.said[-1] == "[hevc_nvenc @ 0x1f] No capable devices found"
    assert last_words([], 3) == "it stopped with code 3."


def test_where_the_card_cant_decode_the_processor_does(fake: Programs):
    asked: list[list[str]] = []

    def command(decode: Sequence[str]) -> list[str]:
        asked.append(list(decode))
        return [*fake.ffmpeg, "fail" if decode else "end"]

    ran = run_decoding(fake, command, "Making piece 1", CARD_DECODING)

    assert ran.code == 0
    assert asked == [list(CARD_DECODING), []]


def test_a_failure_decoding_on_the_processor_is_a_failure(fake: Programs):
    with pytest.raises(FfmpegError, match="Making piece 1 failed"):
        run_decoding(fake, lambda _decode: [*fake.ffmpeg, "fail"], "Making piece 1", ())


def test_a_program_that_runs_too_long_is_stopped(fake: Programs):
    with pytest.raises(FfmpegError, match="took too long"):
        run(fake, [*fake.ffmpeg, "hang"], timeout=1)


def test_a_program_that_cant_start_says_so(tmp_path: Path):
    missing = Programs((str(tmp_path / "nothing.exe"),), (str(tmp_path / "nothing.exe"),))

    with pytest.raises(FfmpegError, match="couldn't start"):
        run(missing, [*missing.ffmpeg, "-version"])


@pytest.mark.skipif(sys.platform != "win32", reason="Windows' priority classes")
@pytest.mark.parametrize(("low", "wanted"), [(True, 0x4000), (False, 0x20)])
def test_ffmpeg_runs_below_normal_priority_unless_turned_off(
    fake: Programs, low: bool, wanted: int
):
    programs = Programs(fake.ffmpeg, fake.ffprobe, low)

    ran = run(programs, [*programs.ffmpeg, "priority"])

    assert f"class={wanted}" in ran.out  # BELOW_NORMAL_PRIORITY_CLASS, or NORMAL


@pytest.mark.skipif(sys.platform != "win32", reason="Windows' priority classes")
def test_turned_off_ffmpeg_runs_at_normal_priority_even_when_tatami_runs_lower(fake: Programs):
    # Windows gives a child its parent's class when that's below normal, unless it's asked for
    # another: so it was on CI, whose runner starts everything below normal.
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)  # its own, typed here
    kernel32.GetCurrentProcess.restype = wintypes.HANDLE
    kernel32.GetPriorityClass.argtypes = (wintypes.HANDLE,)
    kernel32.GetPriorityClass.restype = wintypes.DWORD
    kernel32.SetPriorityClass.argtypes = (wintypes.HANDLE, wintypes.DWORD)
    kernel32.SetPriorityClass.restype = wintypes.BOOL
    process = kernel32.GetCurrentProcess()
    before = kernel32.GetPriorityClass(process)
    assert kernel32.SetPriorityClass(process, 0x4000)
    try:
        assert kernel32.GetPriorityClass(process) == 0x4000
        ran = run(Programs(fake.ffmpeg, fake.ffprobe, False), [*fake.ffmpeg, "priority"])
    finally:
        kernel32.SetPriorityClass(process, before)

    assert "class=32" in ran.out


def test_a_pace_counts_from_the_first_frames_made():
    assert pace([(0.0, 0), (1.0, 0), (2.0, 100), (4.0, 700)]) == 300.0
    assert pace([(0.0, 0), (1.0, 50)]) is None  # one report after starting: no pace
    assert pace([]) is None


def test_why_an_encoder_didnt_start_without_ffmpegs_plumbing():
    said = ["[hevc_amf @ 0000020c] DLL amfrt64.dll failed to open", "Error while opening encoder"]

    assert first_words(said) == "DLL amfrt64.dll failed to open."
    assert first_words([]) is None


def test_a_failure_says_what_went_wrong_not_only_that_it_stopped():
    said = [
        "[nut @ 0000017a24ba6a00] read_timestamp failed.",
        "[mov @ 000002889f85d340] av1 only supported in MP4 and AVIF.",
        "[out#0/mov @ 000002889f85e340] Could not write header (incorrect codec parameters ?): "
        "Invalid argument",
        "[vf#0:0 @ 000002889f86bf80] Task finished with error: Invalid argument",
        "[out#0/mov @ 000002889f85e340] Nothing was written into output file, because at least "
        "one of its streams received no packets.",
    ]

    assert last_words(said, 1) == "av1 only supported in MP4 and AVIF."
    assert last_words(["Conversion failed!"], 1) == "Conversion failed!"


def test_a_check_without_timings_keeps_the_last_tests_times():
    kept = Checked(
        "2026-12-20T18:00:00+02:00",
        (Tried("hevc_nvenc", True, None, True, 333.0), Tried("libsvtav1", True, None, True, 64.0)),
        decode_fps=494.0,
        vmaf_fps=135.0,
        timed_at="2026-12-20T18:00:00+02:00",
    )
    found = Checked(
        "2026-12-22T18:00:00+02:00",
        (Tried("hevc_nvenc", True, None, True, None), Tried("libsvtav1", False, "No.", None, None)),
    )

    merged = with_times(found, kept)

    assert merged.at == "2026-12-22T18:00:00+02:00"
    assert [each.fps for each in merged.tried] == [333.0, None]  # what stopped working, untimed
    assert (merged.decode_fps, merged.vmaf_fps) == (494.0, 135.0)
    assert merged.timed_at == "2026-12-20T18:00:00+02:00"
