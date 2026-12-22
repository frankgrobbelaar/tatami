# Changelog

Every change to Tatami you'd notice, newest first. Versions follow
[semantic versioning](https://semver.org): a new major number means something you have to act on,
a new minor number brings features, a new patch number fixes things. Every version can be
downloaded from the [downloads page](https://frankgrobbelaar.github.io/tatami/), and an installed
Tatami shows these notes when it offers the update.

## Unreleased

### Added
- Shrink, Tatami's first page. Add folders from any drive, or single videos, and tick what to
  shrink: all, none, or only what's worth it. A video that's already small is left alone and says
  why. Then choose where the smaller copies go: in place of the originals (kept 7 days, or deleted
  once checked) or in a new folder. Quality, format, and sound and subtitles are a click away.
- Before anything starts, Shrink says what it comes to, measured on this PC: the size now and after,
  the hours of work, the room on each drive, and when Start tonight or Start now would be done.
  While it's still measuring it says so, and shows no figure it hasn't measured. A drive without
  the room says so.
- Jobs shows the job running now, when it'll be done and how sure that is, and how far it has got
  by work, never by videos. It shows the video it's on, step by step, with Pause, Resume and
  Cancel, which asks first. A job for tonight shows its nights, a block for each video. What's
  next and what's done are listed with what's been saved so far, and any job opens its videos.
- A finished video's card shows the same moment before and after, with a line to drag or move with
  the arrow keys. It also has what the copy scored, the sizes, the checks it passed, Show in folder,
  and Put back the original, which asks first.
- The running job's progress shows on Jobs in the rail, on Tatami's taskbar button and in the
  tray's tooltip.
- Shrinking, the heart of Tatami: a video made smaller on your graphics card, or the processor,
  without losing anything you'd see. Tatami measures the smallest copy that still looks the same at
  the video's worst moment, makes it a few minutes at a time, and checks it before it takes the
  original's place: its length, every track and chapter, a full play-through, and its look on
  moments it hadn't measured. The copy keeps the original's name, dates and attributes, and the
  original waits 7 days, hidden on its own drive, to be put back.
- Everything but the picture stays as it was: every sound track, subtitle, font and chapter, with
  their languages, titles and default or forced marks. A turned picture stays turned, HDR10's
  brightness details are kept, and 24-bit sound is stored losslessly as FLAC where the file can
  hold it.
- A shrink that's stopped, or cut off by a crash, carries on where it stopped, losing a few minutes
  of work at most, and the copy comes out exactly the same.
- Videos that can't be shrunk without losing something are left as they are, each with its reason:
  Dolby Vision and HDR10+, interlaced video, files that can't hold the new format, more than one
  picture, Tatami's own copies, videos already small, and copies that wouldn't save the least
  saving you chose.
- Tatami tests what your PC can do: which of NVIDIA's, AMD's and Intel's encoders and the
  processor's AV1 encoder work here, which keep HDR10, how fast each is, and how long an hour of
  1080p takes, measured on your own videos once some are shrunk.
- Tatami's first window, on the foundations Kura, Maku and Mado share: Setup fetches ffmpeg, the
  one tool Tatami downloads, from the list the installer shows; Settings has light or dark, Start
  with Windows, keeping Tatami running when its window closes, updates, nightly backups you can
  restore, and an export of your data; and records damaged past use are offered the newest backup
  that opens.
- Tatami's own mark: a four-and-a-half-mat room seen from above, with its half mat stamped in
  vermilion like a seal. It's Tatami's icon, it's in the window, and it's on the downloads page,
  which now wears Sumi, Tatami's default look: warm ink with a vermilion seal.
- Three themes, chosen in Settings › General beside light or dark: Sumi, the default, warm ink
  with a vermilion seal; Igusa, the rush, green, its progress woven like a mat; and Heri, the
  border, wisteria with a thin band along every panel. Each comes dark and light, with its own
  type and corners, and Tatami opens in it from its first moment. A theme you pick fades in across
  the whole window at once.
- Calm, even motion everywhere: one curve, a few set times, and none at all when Windows'
  animation effects are off. Setup's download bar glides to each figure, never ahead of it.
- A problem is marked by its shape, a hatched square, so it reads the same in every theme.
- Opening Tatami again while it's still starting brings up the Tatami that's starting, never a
  second copy.
- Settings as the boards draw them: General, Shrinking, This PC, Your data and About, each titled
  above its panels. Updates are part of About: where they stand, Check now and Every version.
- Settings › Shrinking holds what every job starts with: the graphics card or the processor, the
  night's hours, keeping the PC awake, low priority, the least saving worth it, what becomes of
  replaced originals, the quality and the format. It follows the PC: where no graphics card here
  makes HEVC 10-bit, the processor does the work and makes AV1, and the row says why.
- Settings › This PC shows each way this PC can shrink a video, whether it works here, and how long
  an hour of 1080p takes: a guess until a first video is done, then measured on your own videos.
  Test again tries it all afresh.
- Setup's last step tests this PC once ffmpeg is here. A PC without a graphics card that makes HEVC
  10-bit carries on too, told plainly that the processor will do the work, more slowly.
- Notifications in Settings › General, for when a job ends or stops and needs you.
- Settings › About lists what's inside Tatami (ffmpeg, VMAF and SVT-AV1) with their licences, and
  opens the third-party notices. Your data's Restore… opens a card with the backups, an export to
  bring back instead, and Back up now.
