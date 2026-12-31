<div align="center">

<img src="app/src-tauri/icons/tatami.svg" width="96" height="96" alt="Tatami's mark: a four-and-a-half-mat room seen from above, its half mat stamped in vermilion like a seal">

# Tatami

**Your videos, folded small.**

Tatami (畳, the mats a room is measured in) makes your videos smaller without changing what you
see and hear. It shrinks them on your graphics card, or on the processor when there isn't one. It
checks every copy against its original before the copy takes its place, and it can work through
the night so your PC is yours by day. Nothing is uploaded, and nothing changes until you say.

</div>

<p align="center">
  <br>
  <a href="https://frankgrobbelaar.github.io/tatami/"><img src="docs/readme/download.svg" alt="Download for Windows" height="52"></a>
  <br>
  <sub>Free and open source · No account · Windows 10 and 11</sub>
  <br>
  <sub><b>Early days.</b> Tatami shrinks videos on your graphics card or processor, checks every copy before it takes its original's place, and can work through the night.</sub>
  <br>
  <br>
</p>

![Shrink: the folders and videos to shrink on the left, where they go on the right, and what it saves and takes underneath](docs/readme/shrink.png)

<p align="center"><sub>Tatami's own screens, in Sumi, its default theme, with made-up videos.</sub></p>

## Space back, nothing lost

Videos fill drives. A film copied from a disc takes 20 to 40 GB, and a phone's 4K video takes
hundreds of megabytes a minute. Much of that space buys nothing you can see: a newer format often
fits the same picture in half or a third of it.

Shrinking by hand, though, means guessing settings, watching a command line and hoping nothing was
lost. Tatami does the work for you. It proves each copy looks the same, keeps every sound track,
subtitle and chapter, and tells you honestly how long it will take.

## How it works

### 1. Pick what to shrink

Add your video folders, or single videos, and tick what to shrink, all the way down from a drive to
a single video. All, None and Worth it do it in one go; Worth it ticks only the videos that will
save enough. Each folder shows how many videos it holds and how big they are. A video that's
already small, or that a copy couldn't keep whole, is greyed out and says why.

A drive is known whatever letter Windows gives it: your folders, your ticks and the jobs waiting go
along with it. While it isn't connected, everything on it waits.

### 2. Choose where it goes

You have two choices:
- **Replace the originals.** Each original goes only once its copy has passed every check. It's
  kept for 7 days, or deleted straight away if you'd rather have the room.
- **Save to a new folder.** The copies get the same sub-folders and names, and the originals stay
  where they are.

Underneath are the job's choices: the quality ("Looks the same"), the format (HEVC, or AV1 for the
smallest files), and the sound and subtitles (all of them, or only the languages you tick). They're
followed by what you'd get:
- the size now and after;
- the hours of work it takes on this PC;
- how much room each drive needs while it works.

Then start now, or tonight.

![Jobs: the video being shrunk and its steps, the nights it takes, and what's next and done](docs/readme/jobs.png)

### 3. Watch it work

Jobs shows the video being shrunk, step by step: measured, shrunk, checked, swapped. The progress
counts frames as ffmpeg reports them, never a timer. The time left comes from this PC's own speed
for that kind of video, and the finish is a time on the clock ("Done Friday about 04:10"), worked
out over the hours the job may run.

The nights' timeline draws each video as a block: done, now, or planned. Tatami keeps score too:
last night it said 8 h 00, and it took 7 h 52. Each video is shrunk a few minutes at a time, so if
the PC stops or the night ends, the next night carries on from the same piece.

Jobs wait in line. Drag one to change the order, or Run now to put it in place of the job
running. The job running can be paused, cancelled, or told to end after the video it's on: that
video is finished and put in place, and the rest wait for Run again. A job waiting for its night
can be started now instead.

![A finished video: the same moment before and after, its quality score, what it saved, the checks it passed, and Put back](docs/readme/card.png)

### 4. See what each video kept

Every finished video opens as a card:
- the same moment before and after, with a line to drag between them;
- its quality score, and the score of its worst moment;
- what it saved;
- the checks it passed: the same length, every track, plays to the end, the same name and dates.

While the original is kept, Put back brings it back.

### 5. Three themes, light and dark

Each theme changes the whole look: colours, type and shapes.
- **Sumi**, the default: warm ink with the vermilion of a name seal. A finished video gets a small
  stamped square.
- **Igusa**: green-black like a new mat at night. Its bars fill as woven rush.
- **Heri**: ink and wisteria, with a band along each panel like the cloth edge of a mat.

Each comes in light and dark, following Windows or as you choose. Motion is smooth and quick, and
stops altogether when Windows' animation effects are off.

![The Shrink screen in all three themes, dark above and light below](docs/readme/themes.png)

### 6. Settings for the whole PC

Settings is for choices that hold for every job:
- what does the work: the graphics card or the processor;
- the hours of the night Tatami may run;
- the smallest saving worth having;
- how long replaced originals are kept.

This PC lists each way of shrinking that Tatami found here, tested and timed on this PC.

![Settings: the theme, light or dark, and how Tatami starts](docs/readme/settings.png)

## Nothing lost

- **Every track kept.** Every sound track, subtitle, chapter, font and tag is copied as it is. So
  are the resolution, frame rate, bit depth and HDR10. Uncompressed sound (PCM, common in copies
  of discs) becomes FLAC, which loses nothing. Sound that's already compressed is never touched.
- **Only the languages you want, if you ask.** Keep only some languages, and the sound and
  subtitles in the others are left out of each copy. A copy is never silent, and a track that
  doesn't say its language is kept, unless Whisper names it (when you turn that on).
- **Dolby Vision and HDR10+ kept.** Their extra layer, which tells a TV how to show each scene,
  is taken out of the original and put back into every frame of the smaller copy, and the copy is
  checked frame by frame before it takes the original's place.
- **The picture, checked.** The picture is made again at the smallest setting that VMAF scores as
  looking the same as the original. It's judged on its worst moments, not its average, and every
  finished copy is scored again.
- **Tried before the work.** Each video's copy is tried first, with a moment's made-up picture and
  everything else the video holds. One that couldn't keep it all is left alone within a second,
  with the reason, not after hours of work.
- **Left alone when it doesn't pay.** A video that wouldn't save at least 10% is left as it is,
  with the reason.
- **Shrunk once.** A tag inside each copy marks it as done, so Tatami never shrinks it twice.

## Safe by design

<table>
  <tr>
    <td nowrap><b>Stays local</b></td>
    <td>Everything happens on your PC. Nothing is uploaded, and there's no account.</td>
  </tr>
  <tr>
    <td nowrap><b>Asks first</b></td>
    <td>Tatami shrinks only what you ticked, to where you chose, and shows what it will save and take before it starts.</td>
  </tr>
  <tr>
    <td nowrap><b>Checks every copy</b></td>
    <td>A copy takes its original's place only once it's the same length, has every track, plays to the end and scores as looking the same. Names, extensions and dates stay as they were, so media server apps keep their place.</td>
  </tr>
  <tr>
    <td nowrap><b>Keeps originals</b></td>
    <td>A replaced original waits 7 days, unless you chose to delete it once its copy was checked, and Put back brings it back.</td>
  </tr>
  <tr>
    <td nowrap><b>Your own videos</b></td>
    <td>Tatami works on videos already on your PC. It never searches for, downloads or shares video.</td>
  </tr>
  <tr>
    <td nowrap><b>Backs up</b></td>
    <td>Tatami's records are backed up every night and export as one zip. Uninstalling never touches your videos.</td>
  </tr>
</table>

Tatami contains no videos, artwork or other media. Every picture in these screens is drawn by code,
and every name in them is made up.

## The AI inside

Every AI model Tatami uses is named here, with its licence. It runs on your PC.

| Model | What it does in Tatami | Licence |
| --- | --- | --- |
| VMAF, Netflix's model of how people see video quality (inside ffmpeg) | Picks each video's setting from short samples, judged on its worst moments, then scores the finished copy against its original | BSD-2-Clause-Patent |
| Whisper small, OpenAI's speech model (downloaded only if you turn it on, 486 MB) | Names the language of sound tracks that don't say theirs, from three short windows of each, so Only these languages can keep or leave them out | MIT |

- **Nothing invented.** Tatami won't use AI "compression" that nothing can play, or AI denoising,
  which changes the picture. The video you get back is the one you had, made smaller.
- **Measured, not guessed.** The settings and the time left come from your own videos and your own
  PC, never from someone else's.

## Download

Every version is on the [downloads page](https://frankgrobbelaar.github.io/tatami/), newest first,
with what changed ([CHANGELOG.md](CHANGELOG.md)).
- Tatami installs just for you, without asking for an administrator, and updates itself.
- It isn't code-signed, so SmartScreen warns the first time: More info › Run anyway.
- The installer's first page lists everything Tatami downloads: ffmpeg, about 83 MB, on the first
  run, from where it's published and under its own licence (LGPL), and with it two small tools
  that keep Dolby Vision and HDR10+ (dovi_tool and hdr10plus_tool, 2 MB, MIT); and Whisper small,
  486 MB, only if you turn on naming sound tracks' languages. None of them ships inside Tatami,
  and nothing is installed by hand.

### What your PC needs

- **Windows 10 or 11**, 64-bit.
- **8 GB of memory.**
- **A graphics card** isn't needed, but one that makes HEVC 10-bit makes shrinking much quicker:
  - NVIDIA GTX 10 series or newer;
  - AMD Radeon RX 5000 or newer;
  - Intel graphics from 7th-generation Core on, Arc included.
- **For the smallest files (AV1)**, a card that makes AV1: NVIDIA RTX 40 or 50, AMD Radeon RX 7000
  or newer, or Intel Arc and Core Ultra graphics.
- **Without a card**, the processor does the work: slower (a film can take hours), but every copy
  is checked the same way, so it looks the same.
- **Room on each drive** for the copies while they're made.

Tatami tests your PC when it's set up, times each way of shrinking on it, and says what each does
there in Settings › This PC. On the PC it was built on, with a GTX 1660 Super and a six-core
processor, a 22-minute 480p episode took about a minute and a half: measured, shrunk and checked.

## Its siblings

Tatami is built on the same foundations as [Kura](https://github.com/frankgrobbelaar/kura), for an
anime library, [Maku](https://github.com/frankgrobbelaar/maku), for TV series and films, and
[Mado](https://github.com/frankgrobbelaar/mado), for pictures. It takes their care with your
files. How Tatami itself is built is in [docs](docs/README.md), and its designs are in
[docs/design](docs/design/README.md).

## Licence

Free software under the [MIT licence](LICENSE), with no warranty. What it's built on is listed,
each part with its licence, in `THIRD-PARTY-NOTICES.txt` with every release. The repo takes no
contributions; forks are welcome.
