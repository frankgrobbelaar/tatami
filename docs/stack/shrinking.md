# Shrinking (one video made smaller, nothing lost)

How Tatami makes one video smaller: it tries whether a copy could keep all the video holds, measures
the setting that keeps its look, makes the copy in pieces on the graphics card, checks it four ways,
and only then puts it in the original's place. Everything the original holds but the picture is
copied as it is. The queue, the plan and the screens drive this; this page is the per-file pipeline
under them.

| Step | Where | Does |
| --- | --- | --- |
| Reading | `tatami/probe.py` | ffprobe's report, kept in `videos` by path, size and modified time |
| Leaving alone | `tatami/core/decide.py` | The videos Tatami doesn't touch, each with its reason |
| Trying | `tatami/trial.py` | A moment's copy, with everything the original holds but its picture, before any of the work |
| Measuring | `tatami/search.py`, `tatami/core/search.py` | The quality search: the setting, and the size it comes to |
| Making | `tatami/shrink.py`, `tatami/core/pieces.py` | The pieces, the join and the final mux |
| Keeping Dolby Vision, HDR10+ | `tatami/layers.py`, `tatami/core/layers.py`, `tatami/core/matroska.py` | The extra layer out of the original and into the copy ([dolby-vision.md](dolby-vision.md)) |
| Checking | `tatami/verify.py`, `tatami/core/checks.py` | The copy against the original, before anything moves |
| Swapping | `tatami/swap.py`, `tatami/places.py` | The copy in the original's place, journaled, and putting back |
| Clearing out | `tatami/quarantine.py` | Originals deleted once their 7 days are up |

`tatami/shrink.py`'s `shrink()` runs them in order for one video and reports progress as it goes:
the step (measuring, shrinking, checking, swapping), frames done of frames in all, read from
ffmpeg's `-progress pipe:1` (never a timer), the speed as ffmpeg says it ("2.1x"), and the piece.
The command line runs the same code: `tatami probe`, `tatami search`, `tatami shrink`,
`tatami put-back` and `tatami pc-check` (Ctrl+C stops a shrink; the same command carries on).

## Reading it

ffprobe's JSON (`-show_format -show_streams -show_chapters`) becomes a `Media`
(`tatami/core/media.py`): every track in the file's order with its codec, language, title,
dispositions and tags, the picture's size, frame rate, bit depth, colour, rotation and HDR kind,
the chapters, and the file's own tags. For a PQ picture the first frames' side data is read too
(`-show_frames`), as that's where HDR10's mastering display and light levels, and HDR10+ and Dolby
Vision's marks, are. The report is kept in `videos`, so a video that hasn't changed isn't read
again.

## Left alone

Each reason is a short kind for the records and the words shown (`LeftAlone`):

- no picture; Tatami's own copy (its tag inside, or the swap journal for a TS, which has nowhere
  for a tag);
- a container that can't hold the format (`.mpg`, `.avi`, `.wmv`…; a TS or a MOV takes HEVC only,
  as AV1 in MPEG-TS doesn't read back and ffmpeg writes none into a MOV);
- a file that isn't the kind its name says (an MP4 named `.mkv`): its copy is written as the kind
  the name says, so it couldn't be the same. The words say what to rename it to;
- more than one real picture (angles; a cover isn't one);
- a cover picture in an MKV or a WebM: ffmpeg reads the attachment as a picture, and writes it back
  as another video track (an MP4's cover it keeps as one);
- Dolby Vision or HDR10+ whose extra layer a copy couldn't carry ([dolby-vision.md](dolby-vision.md)):
  into AV1, from a picture that isn't HEVC, Dolby Vision in a MOV or a transport stream or of a
  profile other than 5, 7 or 8, or profile 7's full enhancement layer;
- colour finer than Tatami's formats keep (4:2:2, 4:4:4, RGB, or more than 10 bits);
- interlaced, by the file's field order or, when it doesn't say, `idet` on three stretches;
- a data track the container won't take again (a trial mux of it, an MP4's chapter track aside);
- anything else a copy couldn't keep, as a trial of it finds ("Trying the copy first", below);
- HDR10 on an encoder the PC check didn't see keep it;
- already small: HEVC or AV1 at or under 1, 2, 4, 7 or 14 Mbps for 576p, 720p, 1080p, 1440p or
  2160p (half again above 31 frames a second: 50 or 60, not a 30-a-second video that averages a
  shade over 30);
- chapters that aren't in the order they play: ffmpeg lists a Matroska file's chapters that way
  when two share an ID in the file, and reads a copy made from that list a chapter short, which
  the check would refuse only after the whole shrink;
- after measuring: even the best setting fails the target, or the copy would save less than the
  least saving (10% unless Settings says otherwise);
- after checking: the copy differs, its look fell short twice, or it came out no smaller;
- as its turn comes: it isn't there any more (moved, renamed or deleted, its drive connected);
- as its copy is about to take its place: it changed while the copy was made (its size or its
  modified time isn't as it was read), so the copy, which is of what it was, goes, and the video
  stays as it is now; or it's gone (when it's its drive that went, the checked copy waits for it);
- for now: open in another program, on a drive that isn't connected, or no room on the drive for
  the work (the copy, about twice over, and 200 MB).

## Trying the copy first

Most of what a container won't take back can't be read off the file: it's up to ffmpeg's muxer.
An MP4 with its only subtitle track off comes back with it on, say, and the check would refuse the
copy for that after hours of work. So the copy is tried first (`tatami/trial.py`), before the
quality search, in about half a second whatever the video's length:

1. The PC's encoder makes half a second of a made-up picture, as a piece is made.
2. It's put together with everything else the original holds by the real copy's own command
   (`mux_command`, with the tracks Only these languages keeps), reading only the original's last
   second (`-sseof -1`).
3. ffprobe reads the result, and the check's own rules compare it with the original
   (`checks.unkept`): the kind of file, one picture, every track and its labels, the chapters and
   Tatami's tag; not the picture or the length, which are the made-up one's.

The end alone can be wrong about a video: a sound track that ended sooner has nothing in it, and an
MP4 leaves an empty track out. So it only ever lets a video by. One it finds fault with is tried
again with the whole of the original, exactly as its copy would be put together, and only what's
wrong then leaves it alone. (`-t` instead of `-sseof` would read on through the whole file looking
for a sparse track's next packet: 445 MB of 494 for one late subtitle.) A trial that can't be made
or read says nothing of the video, which goes on as before the trial was there: its picture can't
be made or won't go in even by itself (the card is busy), the drive went, or there's no room to
try the whole of it.

What refused a video is kept with it (`videos.refused`, and the Tatami that tried in `refused_by`),
so Shrink's tree says so and unticks it, and a job leaves it alone at once. It stands till a newer
Tatami tries again, and only while every track is kept, as Only these languages may leave out the
one refused. The plan's background measuring tries a video first too. Fonts, covers, chapters
and tracks of any kind all go through it; trouble in the middle of a track is still the check's to
find.

## Measuring: the quality search

The search finds the most compressed setting whose copy still looks like the original at the
video's worst moment, not its average. It follows [ab-av1](https://github.com/alexheretic/ab-av1)'s
`crf-search` (MIT): encode short samples at a setting, score them against the original with VMAF,
move the setting, and predict the whole copy's size from the samples. Tatami's own parts are the
worst-moment score, the windows a check uses afresh, and the search's steps.

- **Samples.** Windows of 8 seconds, one for each 12 minutes of video: 4 for anything up to 48
  minutes, 10 from two hours, spread evenly through the video without its first and last 3%
  (titles and credits). A video of 40 seconds or less is measured whole.
- **A probe** reads each window from the keyframe before it (`-noaccurate_seek`: the same keyframe
  however often it's read, so the encode and its scoring see the same frames and no frames are
  decoded only to be dropped), joins them, encodes them at the setting, and scores them with
  libvmaf against the same windows of the original, lined up frame by frame (`setpts=N/TB`) in
  10-bit. Scoring takes every fifth frame or so (`n_subsample`, odd, about the frame rate over 5)
  on every core.
- **The score.** VMAF's `vmaf_v0.6.1` model, or `vmaf_4k_v0.6.1` when the picture's shorter side
  is over 1080. Within each window the frame scores become 1-second moving means; the worst moment
  is the lowest of them, and the mean is reported beside it.
- **The targets** for the worst moment: 93 for "Looks the same" (the default), 95 for "Even
  closer", 90 for "Smaller".
- **The steps.** The first probe is at the encoder's start for the quality (NVENC's cq 26, 24 or
  29; SVT-AV1's CRF 34, 31 or 38), or nearer when this PC has measured similar videos. Then a line
  through the two nearest probes either side of the target, in `log(100 - VMAF + 0.5)`, which is
  close to straight against the setting, picks the next, never more than 8 notches from a tried
  one. It stops at a pass next to a failure, when the next notch is predicted to miss by more than
  0.3, or after 6 probes. The answer is the most compressed pass below every failure (a pass above
  a failure is luck).
- **The size** is the picture at the answer's bit rate for the whole length, plus every other track
  as it is (integer PCM as FLAC at about 60%), plus 0.4% for the container (5% for a TS).
- **Remembered** in `searches`, one per video, encoder and quality, with the encoder's options
  (`recipe`): a video asked again doesn't measure again, and options that change measure afresh.
  Whether it's worth shrinking is decided again each time with the least saving as it is then.
- **What was tried is remembered too** (`searches.tried…`, `search.keep_try`): when the whole
  shrink ended with the video left alone after its check (the copy differed, its look fell
  short twice, it came out no smaller, its extra layer wasn't kept), that's kept with the search
  it was made from. The tree then says so and unticks it, and a job leaves it alone at once
  rather than spend the same hours to learn the same thing each time it's asked (Run again, or
  a new job). A copy that came out no smaller stands whatever Tatami made it,
  decided again with the size it came to and the least saving as it is now; what a check refused
  stands only for the Tatami that tried, as a newer one may check better or have put right what
  refused it. A new search (other options, the video changed) forgets it.

## Making it, in pieces

The copy's picture is made in pieces of about 3 minutes, each from a keyframe (a last piece under a
third of one joins the one before), so a stop, a crash or the night's end loses one piece at most.
The work folder (`<drive>\.tatami-work\<digest>\`, hidden, the digest that of the video's path on
its drive, without the letter) holds the pieces and `manifest.json`: the original (path, size,
modified time), the encoder and setting, every piece's frames and times, and the pieces done with
their sizes. A shrink started again carries on from it when it's for the same original (the same
place on its drive, whatever letter the drive has by then: [jobs.md](jobs.md#a-drives-letter)) made
the same way (the encoder, its setting and the quality asked for); a piece whose file is gone or
another size is made again. Tatami deletes only its own files: its work folders, pieces and copies.

Work nothing will carry on from is cleared out daily (`tatami/leftovers.py`, with the clear-out):
a video moved or renamed part way, one that failed for good, or one whose job is over, leaves its
pieces behind, on the drives Tatami is there to make room on. A work folder goes once nothing in
it was written for 7 days and no job in line holds its video (so a job paused for a month keeps
its pieces, and Run again within the week carries on from them). Only a folder in a
`.tatami-work` that holds a manifest of Tatami's is touched, at the top of the drives Tatami has
videos on and beside the videos themselves; a drive that isn't connected waits.

Each piece is one ffmpeg:

```
ffmpeg -nostdin -v error -y -copyts -noautorotate [-hwaccel auto]
       -ss <halfway from the frame before> -t <halfway past its last> -i <original>
       -map 0:<picture> -an -sn -dn -frames:v <its frames>
       -fps_mode passthrough -enc_time_base:v demux -output_ts_offset 10
       <the encoder's options> -map_metadata -1 -progress pipe:1 -nostats -f nut pieceNNNN.nut.part
```

`-copyts` and `passthrough` keep every frame's own time, `-frames:v` makes exactly the piece's
frames, and the 10 seconds added keep a B-frame's time from going below zero. `-hwaccel auto` is
there only for a picture the card may decode ("Graphics card or processor", below). It's written to a
`.part` file and renamed once whole; a piece that comes out with another number of frames stops
the shrink rather than lose one. A stop kills ffmpeg, deletes that `.part`, and keeps the rest.

The join is ffmpeg's concat demuxer over a list giving each piece from its first frame's time
(`inpoint`) for its exact length (`duration`), so the times run on without a gap or an overlap.
The final mux takes the joined picture (`-itsoffset` back to the original's start) and every other
track from the original, in the original's order, copied. A Dolby Vision or HDR10+ video's joined
picture gets its extra layer first, and comes as a Matroska file Tatami writes with each frame's
time ([dolby-vision.md](dolby-vision.md)):

- each track's language, title and tags (`-map_metadata:s:N`), the dispositions, the chapters and
  the file's own tags; the picture's stale statistics (`BPS`, `ENCODER`…) are dropped;
- integer PCM up to 24 bits becomes FLAC, bit for bit with its depth, in MKV, MP4 and M4V; float
  PCM and every other container keep PCM as it is;
- Dolby TrueHD in an MP4 is copied with `-strict experimental`, as ffmpeg writes it there only so;
- HEVC in MP4, M4V and MOV is tagged `hvc1`, as Apple's players want (Dolby Vision profile 5,
  which plays only as Dolby Vision, `dvh1`);
- a picture turned by a display matrix is turned the same way (`-display_rotation`, and
  `-display_hflip` for a mirrored one), never rotated: `-noautorotate` throughout;
- the container's own: an MP4's time scale as the original's (`-video_track_timescale`), a TS's
  times as they were (`-muxdelay 0`, and M2TS mode for `.m2ts`), MKV's default flags as they were;
- Tatami's tag: `TATAMI` in an MKV's or MOV's tags, the encoding tool in an MP4 or M4V (which
  `+use_metadata_tags` would cost its cover), none in a TS. It reads
  `Tatami 1.0.0; hevc_nvenc cq 27; same: worst 93.5, mean 94.8; 2026-12-22`.

### Only these languages

Shrink's Sound and subtitles keeps every track (Keep all, the default: the mux above, nothing
changed) or **Only these languages**, ticked from those the ticked videos have. A job keeps the
choice it started with (`choices.languages`, ISO 639-2 codes as `core/languages.py` keeps them:
"fra" however a file names French, "fre", "fr" or "fr-CA"). What a copy keeps is decided by
`core/keeping.py`, a pure rule:

- the picture, chapters, fonts and other attachments, cover images and data tracks, always;
- a sound track in a ticked language, or one that doesn't say its language, unless Whisper named
  it a language that isn't ticked ([whisper.md](whisper.md)); a copy is never silent: when none
  of a video's sound would be kept, every sound track is, and its card says so;
- subtitles in a ticked language, or that don't say theirs;
- when the default sound or subtitle track goes, the first kept one of its kind becomes the default
  (`-disposition:N default`); forced flags stay as they are;
- a sound track Whisper named carries its language in the copy, as the container writes it
  (`-metadata:s:N language=fre` in an MKV, `fra` in an MP4).

The mux maps only the kept tracks, each still with its own tags. The search's prediction (kept
with every track, as it's the same whatever is chosen) has what's left out taken off, so a video
whose picture alone wouldn't save enough can be worth it for the sound it leaves out, and the plan's
"after" follows (`Facts.tracks` holds each sound and subtitle track's language and size in a copy,
for the tree and the plan). The check expects exactly the kept tracks, in order, with the
default moved and Whisper's languages; the manifest keeps which tracks a checked copy carries, so a
copy checked with others is put together and checked again. A finished video's card says what was
left out ("2 sound tracks and 3 subtitles left out: Spanish, French"). Left alone stays as it was:
an already-small HEVC isn't remuxed just to drop tracks.

## Checking it

Before anything moves (`verify.py`; each check in `core/checks.py`):

1. ffprobe reads the copy, and it's compared with the original: the same length (within 2 frames
   or 0.1 s; with tracks left out, no shorter than the longest track kept when each of them says
   its length, as a file lasts as long as its longest track and that one may have been left out),
   the same tracks in the same order with the same codecs (the picture new, PCM as
   FLAC), languages, titles and dispositions (with Only these languages, the tracks kept, the
   default moved and Whisper's languages), the same chapters (an MP4 says only where each starts:
   ffprobe gives the next one's start for its end, so there the starts and titles count), the same
   turn, and HDR10's mastering display and light levels, as near as their units tell (HEVC's
   50000ths, AV1's 65536ths).
2. It's decoded whole, on the graphics card where it can be, with no errors and every frame (where
   the card complains, the processor decodes it again and decides), each frame at its own time
   (docs/stack/ffmpeg.md says why).
3. VMAF scores it on fresh windows, a quarter of the way into each share of the video where the
   search's sat halfway, so the check isn't the search marking its own work. The original's
   windows are always read on the processor, whatever read them to make the copy: a card that
   read a frame wrongly would read it wrongly here too, and the copy of its mistake would pass.
   The worst moment must stay within 1 point of the target. If it doesn't, the copy is made once more, as many notches
   better as the encoder's usual slope says those windows need to come within half a point of the
   target (one at least, eight at most), and checked again; then the video is left alone. One
   notch, as it was, left 6 of the owner's 66 episodes short again (2026-12-22): they were 2 to 7
   points short, and a notch gained them 1 to 2.
4. It's smaller by at least the least saving; otherwise the original stays ("came out no smaller").
5. The original is looked at once more, just before anything moves: its size and modified time
   must be as they were read when the copy was begun. A video saved over or still being written
   meanwhile stays as it is now, and the copy goes ("It changed while its copy was being made").

## Swapping

Journaled in `swaps`, as Kura journals its changes, so a crash at any step is finished or undone
when the engine next starts (`swap.recover`, before anything else):

- **Replace, keep 7 days** (the default): the original is renamed into its drive's quarantine
  (`<drive>\.tatami-quarantine\<date>\<its path on the drive>`, hidden), and the copy takes its
  exact path and name, its creation, modified and accessed times (`SetFileTime`) and its
  attributes (read-only aside, so it can be put back). The accessed time is the one from before
  Tatami first read the video (kept in the manifest, as reading it moves that time on), and the
  original in quarantine gets it back too, so a put back returns it exactly as it was. Both moves
  are renames on one drive: instant and whole. Where the drive's top folder can't be written, the
  video's own folder holds Tatami's folders instead.
- **Replace, delete once checked**: the same, then the original is deleted.
- **Save to a new folder**: the copy goes there with the same name and times; the original isn't
  touched.
- **Put back**, while the original is kept: the copy steps aside (`.tatami-copy`), the original
  returns with its own times, and the copy, Tatami's own file, is deleted. It's refused, with
  nothing moved, while the copy or the kept original is open in another program, and while the
  drive they're on isn't connected (another may have its letter); if Windows refuses a move part
  way, the copy goes back where it was and the swap stays as it stood, to be asked again.
- A swap or a put back cut short whose drive isn't connected waits for it, and is settled once
  it's there: the jobs worker looks between videos too (`swap.cut_short`), so it takes no new
  start, and the video shows as done, or put back, in its job.
- An original open in another program isn't moved: the video waits ("open in another program").
- The daily clear-out deletes originals 7 days after their copies took their places, and only
  from a quarantine's day folder, whatever the records say. An original whose drive isn't
  connected waits for it: its swap stays as it is (and can still be put back) till the drive is
  there, rather than be written off as cleared while the file is still on it. Each swap keeps its
  drive's volume, so the drive is known under another letter, and another drive with its letter
  isn't taken for it. (Up to 0.4.0 an original on a drive that wasn't connected was written off; a
  swap marked cleared whose original is still in quarantine is set right as the clear-out runs.)

## Graphics card or processor

`tatami/core/hardware.py` picks the encoder each format uses from what the PC check found working
(`tatami/pc_check.py`, Setup's last step and Settings › This PC):

| Encoder | Format | Its setting | Starts (same, closer, smaller) |
| --- | --- | --- | --- |
| `hevc_nvenc` (NVIDIA) | HEVC Main10 | cq, 12 to 40 | 26, 24, 29 |
| `hevc_amf` (AMD) | HEVC Main10 | constant P-frame QP, 12 to 40 (I-frames 2 finer) | 26, 24, 29 |
| `hevc_qsv` (Intel) | HEVC Main10 | global quality, 12 to 40 | 26, 24, 29 |
| `av1_nvenc` (RTX 40 on) | AV1 10-bit | cq, 16 to 50 | 34, 31, 38 |
| `av1_amf` (RX 7000 on) | AV1 10-bit | constant P-frame QP, 48 to 220 in steps of 4 (I-frames 8 finer) | 136, 124, 152 |
| `av1_qsv` (Arc) | AV1 10-bit | global quality, 12 to 45 | 28, 26, 32 |
| `libsvtav1` (the processor) | AV1 10-bit | CRF, 16 to 55, preset 8 | 34, 31, 38 |

With the graphics card doing the work (Settings › Shrinking, the default), HEVC is made on the
card's encoder, its own maker's first, and AV1 on its AV1 encoder if it has one, else SVT-AV1.
With the processor doing it all, SVT-AV1 makes AV1 whatever the format chosen: there's no HEVC
encoder for the processor in an LGPL ffmpeg (x265 is GPL). Every picture is made 10-bit, 8-bit
sources too. NVENC is given a ceiling of its own (`-maxrate 400M -bufsize 800M`): without one, its
constant quality stops at about 12 Mbps at 1080p, and a grainy video never reached its look (cq 12
and cq 18 made the same bytes). AMF runs on constant quantisers, as Kura's AMF did: the search
needs a higher setting to mean a smaller copy, which a quantiser always does, and AMD's QVBR
level couldn't be proven to run that way without an AMD card. AV1's quantisers run from 0 to 255,
four steps for each of HEVC's, so `av1_amf` moves in steps of 4. AMF and Quick Sync couldn't be
tried on the PC Tatami was built on: their options are as Kura's and the makers' documents give
them, and the PC check is what proves them on a PC that has them.

The original is decoded on the graphics card too where it can be (`-hwaccel auto`; a command
that fails with the card decoding runs again on the processor). At 4K the processor's decoding is
what holds the encoder back. A command reading many windows decodes on the card only while its
decoders fit 2 GB of the card's memory (about 20 bytes a pixel each: ten windows of 4K do, the
check's twenty don't).

The card decodes only H.264, HEVC, VP9 and AV1 (`core/encode.py`'s `CARD_DECODES`); the processor
reads every other picture. Measured on the owner's GTX 1660 Super with ffmpeg 9.1 (2026-12-31):
MPEG-4 Part 2 with B-frames (Xvid and DivX's kind) came out of the card with some frames wrong
and no error (22 of 480 in one made-up clip, VMAF 8.6 against the
processor's reading of them), while H.264, HEVC, VP9, VP8, MPEG-2 and MJPEG matched frame for
frame. A copy made from the card's reading held those frames, and the check, reading the original
the same way, passed it. So the old formats, which cards decode by older and less exercised
paths, are read on the processor (they're small pictures, and it's fast at them), and the check
reads its reference on the processor always (above). `tests/media/test_shrink.py` holds a copy to
the processor's reading of every frame.

The PC check tries each encoder Tatami knows on 24 frames of a made-up 720p picture, the card's
maker's first, and keeps what each said when it didn't start. Each that starts re-encodes a made-up
HDR10 sample as a piece is made, and keeps HDR10 only if its mastering display and light levels
come out. Timing it makes 480 frames of 1080p with each working encoder (30 seconds at most), and
times a 1080p HEVC decode and VMAF at 1080p, from ffmpeg's own progress, so starting ffmpeg doesn't
count.

## This PC's speeds

`tatami/speeds.py` keeps a speed for each kind of video and step: the encoder, the format, the
height class (576, 720, 1080, 1440, 2160, by the shorter side), up to or over 31 frames a second
(some 30-a-second videos average 30.02), SDR or HDR, and the step. A step's time is its work over
its speed: measuring's work is the windows' seconds times the probes (3 before a search has run),
shrinking's the video's seconds (listing its frames, which reads the whole file, counts in it),
checking's the video's seconds plus its fresh windows' seconds three times over (VMAF is about that
much slower than a decode), and swapping's the megabytes copied when the copy goes to another drive.
Before a kind is measured, its speed comes from the PC check's timings scaled by the picture's
pixels a second, except that a picture smaller than the check's 1080p is made and decoded on the
card faster only by the square root of the pixels it saves (the owner's 480p episodes shrank 2.7
times as fast as the check, not 6.75; VMAF's scoring and the processor's encoder do go by
pixels).

Each video over teaches its own, once for each step, from all the time the step took over the
work of one copy (`Outcome.work`, learnt by the worker as it writes the video's times): every
stretch across pauses and nights, and a copy made again after its check counted in the one figure,
as that's what the video cost. (Up to 0.4.0 each pass taught its own speed, and a copy made twice
taught two fast ones: on the owner's jobs the estimates came to 0.64 to 0.76 of what shrinking
and checking took.) A step that failed teaches nothing. The speed kept is blended as time for a
unit of work (30% the new video's; the first replaces the guess), not as speed, so one slow video
weighs as the time it took. Measuring is learnt as each search ends, as planning measures too.
A new graphics driver, or another card beside the one that does the work, keeps the timings and
what was learnt; a different card doing the work (its name or its memory) starts again from the
check.

Settings › This PC shows each working encoder's time for an hour of 1080p at 24 frames a second
(measuring, shrinking and checking it), from this PC's own speeds once a video has measured them.

## Measured on the owner's PC

GTX 1660 Super (Turing NVENC, no AV1 encoder), i5-9600K (6 cores), ffmpeg 9.1 (BtbN's LGPL build),
2026-12-22.

PC check (18 seconds): `hevc_nvenc` 333 frames a second at 1080p and keeps HDR10; `av1_nvenc` "No
capable devices found"; AMF "DLL amfrt64.dll failed to open"; Quick Sync "Error creating a MFX
session: -9"; SVT-AV1 64 frames a second at 1080p, keeps HDR10. A 1080p HEVC decode runs at 494
frames a second, VMAF at 1080p at 135. An hour of 1080p with NVENC: about 8 minutes by the check
(30 s measuring, 4 min 19 s shrinking, 3 min checking).

| Video | Measuring | Shrinking | Checking | Result |
| --- | --- | --- | --- | --- |
| 2 min of 1080p at 23.976, 310 MB of H.264 with grain | 35 s (3 probes: cq 26, 27, 28) | 10 to 12 s (about 11 times real time) | 16 to 18 s | 94.2 MB at cq 27 (predicted 94.8); worst 93.4, mean 94.9 on fresh windows |
| 1 min of 4K at 23.976, 1.2 GB of HEVC 10-bit with grain | 122 s (3 probes) | 21 s (2.9 times) | 52 s | 248 MB at cq 27 (predicted 246); worst 92.9, mean 94.8 |
| the same 4K, the processor decoding | 213 s | 54 s (1.1 times) | 64 s | the same copy |

The card's decoding changes nothing in the copy (the same probes' scores and sizes to the byte), and
makes 4K about twice as fast: a probe's encode of ten 4-second windows took 51 s with the processor
decoding and 24 s with the card (1.3 GB more of the card's memory), its scoring 79 s and 34 s, and
the check's twenty-window scoring 119 s and 44 s (2.7 GB more, which is why a command needing more
than 2 GB of decoders leaves them to the processor). At 1080p H.264 it's a smaller gain: 14.2 s to
10.6 s for the whole 2-minute picture.

How much of a shrink the search is: a probe costs about the same whatever the video's length, so
it's most of a short clip's time and little of a film's. Each probe is about a third encoding and
two thirds scoring, and VMAF runs on the processor (BtbN's LGPL ffmpeg has no `libvmaf_cuda`), so
the card's decoding sped shrinking up more than measuring. From the times above:

| Video | Measuring | Shrinking | Share |
| --- | --- | --- | --- |
| 24-minute episode, 1080p | 35 s (4 windows) | about 130 s | 27% (13% of the whole, with the check) |
| 2-hour film, 1080p | about 90 s (10 windows) | about 650 s | 14% |
| 24-minute episode, 4K | 122 s (4 windows) | about 500 s | 24% |
| 2-hour film, 4K | about 300 s (10 windows) | about 2,500 s | 12% |

A video's search is remembered, so asking again (another night, the plan's estimate) costs
nothing. Tuning that got it there, on a 1-minute 1080p source with four 8-second windows (764
frames): reading windows from the keyframe before (no frames decoded to be dropped); VMAF on every
fifth frame or so; VMAF on 6 threads (3 took 8.2 s, 6 took 7.5, 12 took 7.8); the 4K model only
above 1080p; and 3 probes instead of ab-av1's usual 4 to 6, from the log-scale line and the early
stop. A probe there took 3.5 s to encode and 7.5 s to score, of which about 5 s is decoding both
pictures, which no VMAF setting changes.

## Decisions and why

- **The worst moment, not the mean.** A copy averaging 95 can fall apart in a dark, grainy scene;
  the owner sees that scene. 1-second moving means smooth out a single odd frame.
- **Fresh windows for the check.** The search chose the setting on its windows; the check scores
  others, so a setting that only just passed there is caught.
- **Pieces, not one long ffmpeg.** A stop costs one piece; a power cut mid-film doesn't start the
  film again. NUT holds a piece's frames with their exact times; the concat demuxer's `inpoint` and
  `duration` join them exactly. Proved by tests that stop a shrink at random moments and compare
  every frame's time to a millisecond, for 29.97 in an MP4 with B-frames and a varying frame rate
  in an MKV.
- **Times kept as the file has them** (`-copyts`, `-enc_time_base:v demux`): ffmpeg otherwise
  rounds them to the frame rate, and an MKV's milliseconds can round two frames to one.
- **Only the picture is made again.** Sound and subtitles are copied, PCM becomes FLAC losslessly,
  and nothing is downmixed or re-encoded. Only these languages leaves tracks out, when asked; it
  never changes one it keeps.
- **Nothing moves till every check passes**, and the swap is renames on one drive, journaled.

## Credit

The search follows [ab-av1](https://github.com/alexheretic/ab-av1) by Alex Butler (MIT licence):
sampling a video, encoding the samples at a setting, scoring them with VMAF, interpolating the
setting, and predicting the size. Tatami's code is its own, written for its pieces, its checks and
its worst-moment target.
