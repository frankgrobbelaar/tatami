# ffmpeg (reading, shrinking and checking videos)

[ffmpeg](https://ffmpeg.org) 9.1 does all of Tatami's work on videos: ffprobe reads what a file
holds, an encoder makes its smaller copy, libvmaf measures how the copy looks against the original,
and the muxer puts every track back together. Tatami doesn't ship it: Setup downloads one pinned
build, from the list in [engine/src/tatami/downloads.json](../../engine/src/tatami/downloads.json),
the same list the installer shows (see [releasing.md](../releasing.md)). Nothing in Tatami runs it
yet; the shrinking says how here as it's built.

## Which build, and why

- **BtbN's LGPL shared build for Windows** (`ffmpeg-n9.1-…-win64-lgpl-shared-9.1.zip`, 83 MB,
  179 MB unpacked): the release branch with nothing under the GPL, so Tatami's MIT code may drive
  it. The shared build keeps ffmpeg's libraries as separate DLLs.
- **Pinned to a month's last build.** BtbN keeps the last build of each month for two years, while
  "latest" changes daily. `downloads.json` names one such build (autobuild-2026-11-30-12-45) with
  its size and SHA-256, and Tatami uses the download only when both match.
- **Downloaded from BtbN, not from Tatami.** The PC fetches it from where it's published, with its
  licence and source there.

## What Tatami uses in it

Listed from the build itself (`ffmpeg -encoders`, `ffmpeg -filters`) on 2026-12-22:

| Job | In the build |
| --- | --- |
| HEVC 10-bit on the graphics card | `hevc_nvenc` (NVIDIA), `hevc_amf` (AMD), `hevc_qsv` (Intel) |
| AV1 on the graphics card | `av1_nvenc` (RTX 40 and 50), `av1_amf` (RX 7000 on), `av1_qsv` (Arc) |
| AV1 on the processor | `libsvtav1` (SVT-AV1 4.3, BSD) |
| Measuring how a copy looks | `libvmaf` (VMAF, BSD-2-Clause-Patent, its models built in) |
| Uncompressed sound, losslessly | `flac` |
| Interlaced sources and scene changes | `idet`, `scdet` |

There's no x265 or x264: both are GPL, so an LGPL build leaves them out. That's why the
processor's route is AV1 (SVT-AV1), not HEVC; `libkvazaar` is there too, but it makes bigger HEVC
than SVT-AV1 makes AV1.

Checked on the owner's PC (GTX 1660 Super, Turing) on 2026-12-22: `hevc_nvenc` made a 10-bit HEVC
copy of a test source, SVT-AV1 a 10-bit AV1 one, and `libvmaf` scored a copy against its source.
Speeds and sizes come when the shrinking is built and measured on real videos.

## Where it lives

`%LOCALAPPDATA%\Tatami\tools\ffmpeg\` holds the build's `bin` folder (ffmpeg.exe, ffprobe.exe and
their DLLs) and `tatami-download.json`, which names the build and every file unpacked from it. When
`downloads.json` moves to a new build, the next start sees the difference and offers the download
again; the new build replaces the old one. A file that goes missing (an antivirus, say) makes
ffmpeg "missing" again, and Setup offers the download.
[tatami/tools.py](../../engine/src/tatami/tools.py) does the downloading, checking and unpacking,
and finds the programs.

In development, set `TATAMI_FFMPEG_DIR` to a folder holding `ffprobe.exe` and `ffmpeg.exe` to skip
the download.

## Running it

What Kura learnt running ffmpeg under its window holds for Tatami: run it as a child process with
`CREATE_NO_WINDOW`, so no console window flashes, and give it nothing on standard input
(`stdin=DEVNULL`). Under the window the engine's standard input is a pipe from the app, and an
ffmpeg looking at it for key presses can stop for good part way through a file. Progress comes from
`-progress` (frames and time done), never from guessing.

More that the siblings learnt, which holds for Tatami's checks:

- **A test play keeps the file's own times.** By default ffmpeg rounds the frames' times to the
  frame rate for its output, and an MKV's millisecond times can round two frames to one: then it
  complains ("non monotonically increasing dts to muxer") at points of files that play well,
  originals too. That threw 42 of Kura's good results away on 2026-10-14. So a decode that checks
  a copy keeps the times as the file has them (`-enc_time_base:v demux`), and what fails it is
  what ffmpeg says at `-v error` with that in place.
- **A run that fails says ffmpeg's last line** ("Invalid data found when processing input"), kept
  with the video, so Jobs can say why in a sentence.
- **A stand-in in the tests.** As Kura's and Mado's `tests/fake_ffmpeg.py`, a script answers the
  commands Tatami builds, reports progress as `-progress` does, and fails or goes slowly when a
  test asks; the real ffmpeg runs on videos made by code (see [testing.md](testing.md)).

## Moving to a newer build

1. Pick the last build of a month on [BtbN's releases](https://github.com/BtbN/FFmpeg-Builds/releases)
   (`autobuild-YYYY-MM-<last day>-…`) and its `win64-lgpl-shared` zip for the newest release branch.
2. Put its address, size and SHA-256 (the release lists each asset's digest) in `downloads.json`.
3. Check the encoders and filters above are still in it, run the engine tests, and check the
   download in Setup before releasing. Its VMAF must score the same copies as the build before
   it did, or "looks the same" would mean something else from one version to the next.

A new pin means every copy of Tatami downloads ffmpeg again (83 MB), so it moves for a new release
or a month's last build, not for each day's.
