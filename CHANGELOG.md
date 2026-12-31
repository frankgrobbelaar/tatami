# Changelog

Every change to Tatami you'd notice, newest first. Versions follow
[semantic versioning](https://semver.org): a new major number means something you have to act on,
a new minor number brings features, a new patch number fixes things. Every version can be
downloaded from the [downloads page](https://frankgrobbelaar.github.io/tatami/), and an installed
Tatami shows these notes when it offers the update.

## Unreleased

## 0.6.0 - 2026-12-31

### Added
- **End after this video.** The job now's menu ends the job once the video it's working on is
  done: that video is finished, checked and put in place, no other starts, and the rest stay as
  they are for Run again. Jobs says it's ending and when, with Keep going to take it back, and
  tells you when it has ended. Done lists such a job as "ended early".
- **Start now**, on a job waiting for its night: it starts there and then and runs straight
  through, rather than wait for the night.
- **Each copy is tried before the work.** Tatami puts half a second of a made-up picture together
  with everything else the video holds, and reads it back. A video whose copy couldn't keep it
  all is left alone within a second, with why, where it took the whole shrink to find out: an MP4
  whose subtitles are off unless they're chosen, say, which a copy would turn on.
- Shrink says as soon as a video is read, and unticks it, when it has a cover picture inside an
  MKV, which a copy couldn't keep as one, and when it isn't the kind of file its name says (an MP4
  named .mkv), with what to rename it to.
- **A drive is known whatever its letter.** When Windows gives a drive another letter, everything
  Tatami knows of it goes along: the folders you added, what was read and measured of their
  videos, your ticks, the jobs waiting (a film part done carries on), and the originals kept
  there, which can still be put back and are cleared out on their day. It's known by its volume
  (a network drive by its share). Folders added before this version find their drive the first
  time it's connected, by the videos on it.
- Another drive that has the letter now is never taken for it. Shrink says "Drive not connected"
  and jobs wait for the right one; before, a folder of the same name on it, a backup's say, would
  have been shrunk in its place. Adding a folder there where the other drive's was says to take
  that one off the list first.
- A drive plugged in while Shrink is open is found within seconds. Before, Shrink went on saying it
  wasn't connected till you left the page, or came back to Tatami from another window.

### Fixed
- An MP4 with Dolby TrueHD sound failed once all of its shrinking was done. It's shrunk, its
  sound as it was.
- An MP4 with chapters that start together, or one past its end, was left alone once all of its
  shrinking was done, over where each chapter ends, which an MP4 doesn't say. It's shrunk, its
  chapters as they were.
- "Smallest" (AV1) for a .mov failed once all of its shrinking was done, as ffmpeg writes no AV1
  into one. Shrink says a .mov holds HEVC only.
- A video that failed often said only that nothing was written. It says what went wrong.
- A job cancelled or paused in the moment Tatami was looking through its folders for the next
  video was taken up again, and that video shrunk. It stays cancelled, or paused.
- A job made for tonight and then run now said its finish had moved because it was "Stopped
  for" all the daytime hours it had only been waiting for its nights.
- The night's hours changed in Settings while a video was being worked on counted only from the
  next video, though Jobs already showed them. They count at once.
- A drive unplugged while a video on it was being worked on marked the video as failed. It goes
  back in line, and carries on once the drive is there.
- A job saving to a new folder on a drive that wasn't connected failed its videos one after
  another. It waits for the drive.
- Shrink said a drive that wasn't connected had "0 KB free" and not enough room. It says the
  drive isn't connected, and what to do.
- Shrink counted every video it leaves alone as "already small". It says so only when they are.
- On Shrink, a longer reason for leaving a video alone pushed the video's name out of sight. It has
  a line of its own under the name.
- A drive unplugged while a finished copy was being checked could have the video left alone, as if
  its copy hadn't been good enough. It goes back in line, and carries on once the drive is there.
- A video being put in place, or put back, as the PC stopped or its drive was unplugged was written
  off when the drive wasn't connected at Tatami's next start. It's settled as soon as the drive is
  there.
- A folder taken off Shrink while Tatami was still looking through it left its videos behind,
  counted but nowhere to be seen.
- Videos on a drive that wasn't connected as Tatami came to measure them, or to name their sound
  tracks' languages, weren't tried again till Tatami next started.

## 0.5.3 - 2026-12-31

### Fixed
- A finished video's card said its original had been deleted while it was still kept, on a
  drive that wasn't connected. It says the original is still kept, and Put back is there again
  once the drive is.

## 0.5.2 - 2026-12-31

### Fixed
- After an update that reads more of each video (0.5.0 was one), the videos on a drive that
  wasn't connected left Shrink one by one, each taken for deleted as its turn to be read came,
  to be found again as new once the drive was back. They wait for their drive now, as they are.
- A drive's letter that came to hold another disk (drives swapped, or given new letters by
  Windows) had every video in the folders added from it taken for deleted: they left Shrink, and
  the jobs in line dropped them without a word. A folder you added that's missing from its drive
  is now waited for, as a drive that isn't connected is: Shrink says "Folder not found", a job
  says which folder it waits for, and nothing read or ticked is lost. A folder you moved or
  renamed yourself shows the same way: remove it from Shrink and add it where it is now.

## 0.5.1 - 2026-12-30

### Fixed
- The pieces of a video that was moved, renamed or deleted part way through its shrink, or that
  failed, stayed on its drive for good, in Tatami's hidden work folder. Tatami clears out such
  work each day once it's a week old and no job in line holds its video: a paused job keeps its
  pieces however long it waits, and Run again within the week carries on from them.
- A size just under a round thousand read "1000 GB" where it meant "1 TB".

## 0.5.0 - 2026-12-30

### Added
- A job waiting in line follows its folders. Videos added to a folder you ticked whole join the
  job, and Jobs counts them in its time and its finish (and says the finish moved because of
  them). Videos moved, renamed or deleted since leave it, and so do videos that turned out not
  worth shrinking once Tatami had read or measured them. Tatami looks within a minute while Jobs
  or Shrink is open, every minute while the job works, and before each video; a job waiting for
  its night wakes no drive to look, and catches up as it starts. A folder you ticked only partly
  keeps exactly what you ticked.
- A video you move or rename is known as the same video: Tatami doesn't read or measure it again,
  and what it learnt of it comes along.
- Tatami remembers how a shrink ended. A video whose copy came out no smaller, lost its look or
  was refused by a check is left alone straight away the next time, with the reason on Shrink,
  where it's no longer ticked, in place of hours spent finding the same thing out again. A copy
  that came out no smaller is decided again if you change the least saving, and a newer Tatami
  tries again what a check refused.

### Changed
- A video waits in one job at a time. Shrink's numbers count only the ticked videos that aren't
  waiting in a job already and say how many are, and a job of videos that all wait in one isn't
  started, with why.
- While some of a job's videos are still being read, Jobs says "reading 12 of them" in place of a
  time and a finish that would be wrong, and shows them once they're read. Shrink does the same
  for the ticked videos.
- Shrink's finish for Start tonight comes after the jobs already in line.
- A job in Next that runs nights only says the night it starts when the job before it ends by day
  ("starts today at 23:00"), and every start is said as near as the finish above it.
- Windows notifications show whenever Tatami's window isn't the one you're working in, not only
  when it's hidden or minimized: a job done behind other windows no longer passes unsaid.

### Fixed
- A job started while its folder was still being read showed no time for the videos not read yet,
  so its time left and its finish were far too short until each video's turn came.
- Times came out short, at about three quarters of what shrinking and checking took. Tatami learnt
  a video's speed from each pass over it, so a copy made twice taught two fast speeds and never
  the time it cost, and one slow video hardly counted. It learns from all the time each video
  took now. The speeds already learnt right themselves over the next videos.
- On an NVIDIA card, old MPEG-4 videos (Xvid and DivX's kind) could be shrunk with some frames
  wrong: the graphics card read those frames wrongly without saying so, and the check, reading
  the original the same way, passed the copy. The processor reads these formats now (and every
  format but H.264, HEVC, VP9 and AV1), and the check always reads the original on the processor.
- A video that changed while its copy was being made (saved again, or still being written) was
  replaced by a copy of what it had been. It's left as it is now, with why.
- A video whose chapters aren't in the order they play was shrunk whole and then refused by the
  check. It's left alone before any work, with why.
- With Only these languages, a copy was refused after the whole shrink ("The copy lasts…") when a
  track left out had been the video's longest, as a file lasts as long as its longest track. The
  copy may end with what it keeps now.
- An original kept 7 days whose drive wasn't connected when its days were up was marked as cleared
  out though it was still on the drive: it was never deleted and couldn't be put back. Tatami
  waits for the drive now, and sets right the ones it marked so.
- Put back, with the copy or its original open in another program, could stop part way with
  Windows' own error. It's refused first in plain words with nothing moved; if Windows stops a
  move anyway, the copy goes back where it was; and one cut short whose drive isn't connected
  waits for the drive and no longer stops Tatami's engine from starting.
- A new graphics driver, or another card turned on beside the one that does the work, threw away
  this PC's measured speeds. They're kept unless the card that does the work changes.
- Dragging a job by its handle did nothing in Tatami's window (the arrow keys and the menu
  worked). It moves the job now.
- A job's list of videos stood still while the job ran, and a job that had just started could
  show "Starting" at 0% for ten seconds. Both keep up now.
- Swap back pressed twice said there was nothing to swap back, and went on saying so.
- A video's card said "Close to the original" beside a worst moment shown as 93, and said an
  original kept 7 days and since deleted was "deleted once this copy passed every check".
- A job moved in line could show the order you asked for after the line had changed under it.
- After "Restart and update", Tatami stayed hidden in the tray when Windows had started it at
  sign-in. It opens its window.
- Tatami checks for an update each day while it waits in the tray too.
- The folder and file pickers stay in front of Tatami's window, and can't be opened twice.
- Restoring a backup, or importing an export, made by a newer Tatami is refused in plain words
  before anything is touched. A stray file in the backups folder no longer hides the backups, and
  a backup that can't be started says why.
- Closing Tatami stops the job before anything else, so the video being worked on is given back
  in time and keeps its finished pieces.
- A video that failed part way counted the step it failed in as done, which pulled the time left
  off.

## 0.4.0 - 2026-12-25

### Added
- Jobs' waiting jobs can be put in any order: drag one by its handle, press the up and down
  arrows on its handle, or use its menu (move to the top, up or down). The time each starts and
  ends follows at once.
- Run now puts a waiting job in place of the job running. The job running stops at once (losing
  one piece at most, as a pause does) and waits first in line, carrying on where it stopped when
  its turn comes; a job for tonight runs now when asked to. Jobs says what was swapped, with Swap
  back to undo it.

### Changed
- Jobs lists what's next across the page, each job with its place in line, and what's done under
  it, left-aligned, with how many videos each had.

### Fixed
- A job cancelled before any of its videos was done showed the size its plan predicted ("453 GB
  → 51 GB") as if it had saved it. It says "none shrunk" now, and a job over counts each video it
  didn't shrink as it was.

## 0.3.0 - 2026-12-23

### Added
- Shrink's Sound and subtitles can keep only the languages you tick, from those the ticked videos
  have, Windows' own language first: sound and subtitles in other languages are left out of each
  copy, which saves more, and the size it comes to follows. A copy is never silent (when none of a
  video's sound is in a language you ticked, all of it is kept), tracks that don't say their
  language are kept, and when the default sound or subtitles go, the first kept ones become the
  default. A finished video's card says what was left out, and Keep all is still the default.
- Settings › Shrinking can have Whisper, OpenAI's speech model, name the sound tracks that don't
  say their language: it listens to a little of each such track on your PC, in the background,
  and a track it names is kept or left out like the rest, its language written in the copy. It's
  off unless you turn it on, which downloads it once (486 MB), and it runs on any graphics card or
  the processor.
- Dolby Vision and HDR10+ videos are shrunk now, their extra layer kept: Tatami takes it out of
  the original and puts it back into every frame of the smaller copy, each frame at its time, and
  checks the copy kept it before it takes the original's place. A finished video's card says so.
  Profile 5, 8 and minimal profile 7 Dolby Vision is kept (profile 7 becomes 8.1) in MKV and MP4
  copies made in HEVC, and HDR10+ in any; what can't be kept (into AV1, a MOV's or a transport
  stream's Dolby Vision, a full enhancement layer) is left alone, with why.
- Two small tools come with ffmpeg to do it: dovi_tool and hdr10plus_tool (MIT). Setup fetches
  them in the same click, a PC that's already set up fetches them by itself, and the installer's
  first page, the third-party notices and Settings › About list them.

### Changed
- A copy that falls short on its check is made again as much better as the check says it needs,
  not just a notch better: in Tatami's first real job, 6 of 66 episodes fell short twice and were
  left as they were.

### Fixed
- A copy whose frames come a shade over 30 a second, timed to the millisecond, is no longer
  refused as not playing cleanly. The check decoded it at a rounded 30 a second, which put two
  frames on one tick, and left about one in six of some 480p episodes as they were ("The copy
  didn't match the original"). Shrink them again to have them done.
- The time left counts the seconds a video's frames take to list before it's made, a few seconds
  a video that went uncounted, so the time left came out short.
- A video that averages a shade over 30 frames a second is timed with the others at 30, not with
  the 50s and 60s, and judged already small as they are.
- A finished video's card now and then showed an error where its before picture should be, when
  it asked for the same picture twice as it opened.
- A tool Setup fetches that went missing later, or whose newer build an update lists, is fetched
  again as Tatami starts, rather than waiting for a Setup that doesn't come again.

## 0.2.0 - 2026-12-22

### Added
- Jobs says why the finish moved, when it moved by much: a pause, a wait for room or a drive,
  videos taking longer or shorter than measured, or videos left alone. A job for tonight also says
  how last night went: what its videos were estimated at, and what they took.
- Settings › Your data keeps finished jobs forever, or for 90, 30 or 7 days, and clears them when
  you ask, keeping the last day's, week's or month's if you like. Only records are forgotten: your
  videos never change, a job whose originals are still kept stays so they can be put back, and
  what every job saved still counts in Saved so far.

### Changed
- A finished video's before and after open at its worst moment, where the check scored it lowest,
  rather than its middle.
- The time left counts all the time spent on videos that were paused or carried over to the next
  night (not just their last stretch), left alone or failed, and no longer reads nought while a
  video is made again after its check.
- Times are reckoned closer to the truth. A video smaller than 1080p was guessed to go as much
  faster as it has fewer pixels, so a 480p episode was given about a third of the time it takes;
  and a job's time left now learns from its first few videos rather than holding on to the guess.
- Jobs' Next and Done sit side by side at the same width.
- The third-party notices now list ffmpeg, which Tatami downloads the first time it runs and never
  ships, and ffmpeg's own licence file is kept beside it once downloaded. Setup and Settings › About
  give its licence as its build has it: LGPL 3.0 or later, not 2.1.

### Fixed
- Shrink shows a video a job shrank as it is now: its new format, not the original's ("H.264"
  for a video that's HEVC now). A video put back shows its own size again at once.

## 0.1.0 - 2026-12-22

### Added
- Shrink, Tatami's first page. Add folders from any drive, or single videos, and tick what to
  shrink: all, none, or only what's worth it. A video that's already small is left alone and says
  why. Choose where the smaller copies go, in place of the originals (kept 7 days, or deleted once
  checked) or in a new folder, and the quality and format.
- Before anything starts, Shrink says what it comes to, measured on this PC: the size now and after,
  the hours of work, the room on each drive, and when Start tonight or Start now would be done.
  While it's still measuring it says so, and shows no figure it hasn't measured.
- Shrinking without losing anything you'd see. Tatami measures the smallest copy that still looks
  the same at the video's worst moment, makes it on your graphics card (or the processor) a few
  minutes at a time, and checks it before it takes the original's place: its length, every track
  and chapter, a full play-through, and its look on moments it hadn't measured. The copy keeps the
  original's name, dates and attributes.
- Everything but the picture stays as it was: every sound track, subtitle, font and chapter, with
  their languages, titles and default or forced marks. A turned picture stays turned, HDR10's
  brightness details are kept, and 24-bit sound is stored losslessly as FLAC where the file can
  hold it.
- Videos that can't be shrunk without losing something are left as they are, each with its reason:
  Dolby Vision and HDR10+, interlaced video, files that can't hold the new format, more than one
  picture, Tatami's own copies, videos already small, and copies that wouldn't save enough.
- A stop, or a crash, costs a few minutes of work at most: the job carries on where it stopped, and
  a swap cut short is finished or undone the next time Tatami starts.
- Jobs: the job running now, when it'll be done and give or take how long, how far it has got by
  work (never by videos), and the video it's on, step by step, with Pause, Resume and Cancel. A job
  for tonight works only in the night's hours and shows its nights, a block for each video. What's
  next and what's done are listed with what's been saved so far, and any job opens its videos.
- A finished video's card: the same moment before and after with a line to drag, what the copy
  scored, the sizes, the checks it passed, Show in folder, and Put back the original while it's
  kept.
- The running job's progress shows on the rail, on Tatami's taskbar button and in the tray's
  tooltip, and a notification says when a job ends or needs you.
- Setup fetches ffmpeg, the one tool Tatami downloads, from the list the installer shows, then
  tests what this PC can do: which of NVIDIA's, AMD's and Intel's encoders and the processor's AV1
  encoder work here, and how long an hour of 1080p takes. A PC without a graphics card works too,
  on the processor.
- Settings: three themes (Sumi, Igusa and Heri, each dark and light), Start with Windows, keeping
  Tatami running when its window closes and notifications; the graphics card or the processor, the
  night's hours, keeping the PC awake, low priority, the least saving worth it, what becomes of
  replaced originals, and the quality and format every job starts with; what this PC can do and
  how fast; nightly backups to restore and an export; updates; and what's inside Tatami, with
  their licences.
- Tatami's own mark: a four-and-a-half-mat room seen from above, its half mat stamped in vermilion
  like a seal. Calm, even motion everywhere, and none at all when Windows' animation effects are
  off.

