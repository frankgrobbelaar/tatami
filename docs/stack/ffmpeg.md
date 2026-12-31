# ffmpeg (reading, shrinking and checking videos)

[ffmpeg](https://ffmpeg.org) 9.1 does all of Tatami's work on videos: ffprobe reads what a file
holds, an encoder makes its smaller copy, libvmaf measures how the copy looks against the original,
and the muxer puts every track back together. Tatami doesn't ship it: Setup downloads one pinned
build, from the list in [engine/src/tatami/downloads.json](../../engine/src/tatami/downloads.json),
the same list the installer shows (see [releasing.md](../releasing.md)). How Tatami shrinks a video
with it is [shrinking.md](shrinking.md); the commands it runs are below.

## Which build, and why

- **BtbN's LGPL shared build for Windows** (`ffmpeg-n9.1-…-win64-lgpl-shared-9.1.zip`, 83 MB,
  179 MB unpacked): the release branch with nothing under the GPL, so Tatami's MIT code may drive
  it. The shared build keeps ffmpeg's libraries as separate DLLs. BtbN makes its LGPL builds with
  `--enable-version3`, so this one is LGPL 3.0 or later (`ffmpeg -L` says so), and the LGPL's
  text comes at the archive's top as `LICENSE.txt`.
- **Pinned to a month's last build.** BtbN keeps the last build of each month for two years, while
  "latest" changes daily. `downloads.json` names one such build (autobuild-2026-11-30-12-45) with
  its size and SHA-256, and Tatami uses the download only when both match.
- **Downloaded from BtbN, not from Tatami.** The PC fetches it from where it's published, with its
  licence and source there. `THIRD-PARTY-NOTICES.txt` names it apart from what ships ("Downloaded
  to the PC, never shipped"), and a bundle holding one of its files stops the build
  ([releasing.md](../releasing.md#third-party-notices)).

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
The speeds and sizes measured since are in [shrinking.md](shrinking.md#measured-on-the-owners-pc).

## Where it lives

`%LOCALAPPDATA%\Tatami\tools\ffmpeg\` holds the build's `bin` folder (ffmpeg.exe, ffprobe.exe and
their DLLs), its licence (`LICENSE.txt`, the list's `notices`, kept beside them) and
`tatami-download.json`, which names the build and every file unpacked from it. A copy unpacked
before the licence was kept (Tatami 0.1.0) gets it with the next build. When `downloads.json` moves
to a new build, the next start sees the difference and offers the download again; the new build
replaces the old one. A file that goes missing (an antivirus, say) makes ffmpeg "missing" again, and
Setup offers the download. [tatami/tools.py](../../engine/src/tatami/tools.py) does the downloading,
checking and unpacking, and finds the programs.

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
  originals too. That threw 42 of Kura's good results away on 2026-10-14, and 11 of the owner's
  66 episodes in Tatami's first real job (2026-12-22: 480p at 30.02 frames a second, read at 30,
  two frames 33 ms apart on one tick). So a decode that checks a copy passes every frame on at the
  time the file gives it (`-fps_mode passthrough -enc_time_base:v demux`), and what fails it is
  what ffmpeg says at `-v error` with that in place.
- **A run that fails says ffmpeg's last line that tells why** ("Invalid data found when processing
  input"), kept with the video, so Jobs can say why in a sentence. The lines after it often say
  only that something stopped ("Task finished with error", "Nothing was written into output
  file"): those are passed over (`ffmpeg.last_words`).
- **A stand-in in the tests.** `tests/test_ffmpeg.py` runs a small Python program in ffmpeg's
  place: it reports progress as `-progress` does, and fails, hangs or says its priority when a
  test asks. The real ffmpeg runs in `tests/media/` on videos made by code (lavfi's test pictures
  and tones, with made-up names) when `TATAMI_FFMPEG_DIR` points at it; without it (CI) those
  tests are skipped (see [testing.md](testing.md)).

## What Tatami runs

Every command is built by a pure function in `tatami/core` (tested on its own) and run by
`tatami/ffmpeg.py`, which reads progress and error output as they come, so neither pipe ever
fills, and kills the program the moment it's asked to stop (a few times a second, and before a
program starts).

| For | Command, in short | Built in |
| --- | --- | --- |
| Reading a video | `ffprobe -show_format -show_streams -show_chapters -of json`, and `-show_frames` on a PQ picture's first frames (HDR10's side data) | `tatami/probe.py` |
| Its frames | `ffprobe -show_entries packet=pts,duration,flags -of csv`: every frame's time and the keyframes | `tatami/probe.py` |
| Interlaced or not | `idet` on 3 stretches, when the file doesn't say | `tatami/probe.py` |
| A data track | a trial mux of it into the same container | `tatami/probe.py` |
| A trial of the copy | half a second of `testsrc2` made as a piece, then the copy's own command below with `-sseof -1` before the original; again without it when that finds fault | `tatami/trial.py`, `tatami/core/pieces.py` |
| A probe | its windows (`-noaccurate_seek -ss … -i`, one input each) trimmed, joined and encoded; then `libvmaf` against the original's windows, lined up with `setpts=N/TB` | `tatami/core/search.py` |
| A piece | `-copyts -noautorotate -ss -t -i … -frames:v N -fps_mode passthrough -enc_time_base:v demux -output_ts_offset 10` into NUT | `tatami/core/pieces.py` |
| The copy | the concat demuxer over the pieces (`inpoint`, `duration`), every other track copied from the original | `tatami/core/pieces.py` |
| Dolby Vision, HDR10+ | the original's picture as it is to dovi_tool and hdr10plus_tool (`-c:v copy -bsf:v hevc_mp4toannexb -f hevc -`); the pieces joined raw (`hevc_mp4toannexb,dump_extra=freq=keyframe`); the copy from the timed picture Tatami writes, `-strict unofficial` in an MP4 for its `dvcC`/`dvvC` box ([dolby-vision.md](dolby-vision.md)) | `tatami/core/layers.py` |
| The check | a whole decode (`-f null`), then `libvmaf` on fresh windows of the copy and the original | `tatami/verify.py`, `tatami/core/search.py` |
| The PC check | each encoder on 24 frames of `testsrc2`, its HDR10 kept or not, its speed on 480 frames of 1080p; a 1080p decode and VMAF timed | `tatami/pc_check.py` |

- **Below-normal priority**, unless turned off in Settings › Shrinking: every ffmpeg starts with
  `BELOW_NORMAL_PRIORITY_CLASS`, so the PC stays quick for everything else.
- **The card decodes** where it can (`-hwaccel auto`; ffmpeg falls back to the processor for what
  the card can't decode). A command that fails with the card decoding runs again on the processor,
  and the check's decode, where the card complains, is decided by the processor's.
- **Nothing between frames is guessed.** Progress is frames done from `-progress pipe:1`; a piece
  must make exactly its frames; times are kept as the file has them.
- **Only Tatami's own files are written or deleted**: `.part` files renamed when whole, work
  folders, copies.

## Moving to a newer build

1. Pick the last build of a month on [BtbN's releases](https://github.com/BtbN/FFmpeg-Builds/releases)
   (`autobuild-YYYY-MM-<last day>-…`) and its `win64-lgpl-shared` zip for the newest release branch.
2. Put its address, size and SHA-256 (the release lists each asset's digest) in `downloads.json`.
3. Check the encoders and filters above are still in it, run the engine tests, and check the
   download in Setup before releasing. Its VMAF must score the same copies as the build before
   it did, or "looks the same" would mean something else from one version to the next.

A new pin means every copy of Tatami downloads ffmpeg again (83 MB), so it moves for a new release
or a month's last build, not for each day's.
