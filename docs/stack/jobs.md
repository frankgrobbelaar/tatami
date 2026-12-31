# Shrink and Jobs

How Tatami goes from folders to a night's work: the sources and their tree, the ticks, the plan,
the jobs worker, and the bar, the time left, the finish and the nights. The routes are in
[architecture.md](../architecture.md#the-engines-api); one video's shrink is in
[shrinking.md](shrinking.md).

The worker is Mado's queue (`mado/jobs.py`, itself Kura's) for videos: one thread, one video at a
time, a job taken in one statement, a stop that loses one piece at most, and a crash that counts
as a try only twice. What's Tatami's own is the step (`shrink.shrink`), the nights, and the time
left, which the owner asked to be right: "Accurate progression, ETA, timeline etc is really
important".

## The sources and the tree

`tatami/library.py`. The owner adds folders or single files (`sources`); one inside a source isn't
added again, and a folder holding sources takes them in. Taking one away takes its ticks and its
videos with it.

The reader, a thread of its own, walks each source (`os.scandir`, a video by its extension,
skipping Tatami's `.tatami-work` and `.tatami-quarantine` and Windows' recycle bin), keeps each
video's path, size and modified time in `files`, and reads each new or changed one with ffprobe at
low priority, one at a time. `probe.py` keeps ffprobe's report by path, size and modified time, so a
video read before isn't read again. From the report it keeps what the tree and the plan need
(`core/facts.py`): the picture's label ("H.264 · 1080p"), size, rate, HDR and length, whether
Tatami made it, and why it's left alone in each format (`core/decide.py`), so the tree never
reads a report again. A drive that isn't connected keeps its videos, and so does a folder the
owner added that's missing whole from its drive (moved or renamed: `library.Reach`). The tree says
"Drive not connected" or "Folder not found", a video still to be read waits for its place, and
nothing read or ticked is forgotten; a folder added that's really gone is the owner's to remove.
Shrink reads every source again when asked and the last reading is a minute old. A video a job
shrinks in its place, or puts back, is read again at once (`library.read_again`): the tree shows
it shrunk straight away, then its copy's label once read, and an original put back with its own
size.

A video moved or renamed is the same video (`probe._moved`): a path nothing was read for, whose
size and modified time are those of exactly one video that's no longer where it was, takes that
video's row, so its report, its quality search and what was tried on it come with it, and nothing
is read or measured twice. A copy beside its original is read as its own.

Each time the reader has walked a source or read a video, it tells the jobs worker (`on_change`,
at most every 2 s), so the jobs in line follow what it found (below).

A video's state comes from its facts with the choices as they are now: Tatami's own copy is
"shrunk", one `decide.left_alone` leaves (already small, unreadable, a picture to keep) is "small"
or "left", HDR10 the encoder can't keep is "left", and once its quality search has run, one not
worth it is "left" with the search's reason. The rest are "worth", or "unknown" till read.

## A drive's letter

`tatami/drives.py`, with `core/letters.py` (pure). Windows gives a drive whichever letter is free,
so the library's E: can be M: tomorrow, and E: another disk. So Tatami knows a drive by its volume
(the owner, 2026-12-31: "Do the 3", this among them):

- **What tells a drive from another** (`system.volumes`, asked of Windows in about a millisecond,
  and of no network server): a disk's volume serial number ("1A2B-3C4D"), its own till it's
  formatted; a network drive's share ("\\server\films"); and nothing for a letter that stands for a
  folder, or a share named in the path itself, which is its own name. It's kept with each folder
  added (`sources`), the folders each job was made of (`jobs.sources`), each copy put in place
  (`swaps`: the original's quarantine is on that drive too), and the folder copies go to, in
  Shrink's choices and each job's.
- **Another letter** (`drives.follow`): all that's recorded of the drive goes along with it, in one
  transaction: the folders added, the videos known with what was read and measured of them, the
  ticks, the jobs (their videos, their ticks and their names), the journal, and the folder copies
  go to. A film part done carries on, as its work folder is named by where the video is on its
  drive; Run again finds its videos; and an original kept is put back, or cleared out on its day,
  where it is now. A folder that's on the list under two letters (added again after a change, as
  0.5.2 asked for) comes together as one, with what was read of it last. After a problem in any of
  it nothing goes along: it's logged, and the drive waits as it was.
- **When Tatami looks**: as the engine starts (before it settles a swap a stop cut short), before
  it reads every source again, while a job waits for a drive, and before the day's clear-out. While
  Shrink is open it looks as soon as a drive comes or goes: the plan is asked every few seconds,
  and Windows then says which drives there are, so none is woken (`Reader.drives_changed`). The
  plan names what isn't there (`away`), and when that changes Shrink asks for its folders again.
- **Another drive with its letter** is never taken for it, be it a backup of the same videos or
  another share. The tree says "Drive not connected", the plan that E: isn't connected, a job waits
  ("E:\Videos to be there"), and nothing of what's recorded is forgotten, or read, shrunk, put back
  or cleared out on the wrong drive. A folder can't be added there where one of the other drive's
  was, as its videos would be taken for the other's: Shrink says so, and to take that one off the
  list first. A job keeps to the drives of its own folders, off the list or on it. When a drive
  comes back under a letter where another known drive's folder of the same name is recorded, it
  stays as recorded, and waits: a path is one place, never two.
- **A drive that goes** while one of its videos is worked on puts the video back in line, and what
  couldn't be read as it went is never held against it, by the check least of all. A swap or a put
  back it cut short is settled once the drive is back, whether Tatami has run on or not.
- **What 0.5.3 and before recorded**, by letter alone, finds its drive once (`drives.learn`), by
  the videos read there: up to 40 of them, spread over the folder, by path, size and modified time,
  a quarter of which must be there (some may have been moved or changed since). They're looked for
  on what has the letter now, and on each other disk with a folder of Tatami's own at its top
  (`.tatami-work` or `.tatami-quarantine`), which a backup of the videos hasn't; where Tatami has
  put copies in place, only a disk with its quarantine will do. What has the letter is the drive
  when no other disk has them, or when Tatami has worked on it; else it's the other, when there's
  only one. Till it's found, the letter is all there is to go by, as it was. What was read by then
  is put by for this (`read_before`), till every folder's drive is known.
- **Network drives aren't looked through** for that: a folder on one whose letter changed before
  0.6.0 is to be added again. One share under two names of its server's (its address, say) looks
  like two, so when a letter's share differs by the server's name alone, the videos on it say
  whether it's the same one.
- Two disks with one serial number (one a clone of the other) can't be told apart: while both are
  there, each goes by its letter. A drive that has a new number each time (one made in memory) is
  a new drive each time.

## The ticks

`core/ticks.py`, pure. The ticks are a set of paths, none under another. A video is ticked when it
or a folder above it is in the set and it may be ticked (worth it, or not read yet). So:

- Ticking a path drops the ticks under it and adds it; a folder whose every video that may be
  ticked now is, is ticked whole in their place, and so on up.
- Unticking under a ticked folder splits it: what's beside the path, at each level down to it, is
  ticked on its own instead.

A folder ticked whole takes in videos added later, as its job's Run again does; a folder part
ticked keeps exactly what was ticked, as nothing above its videos is in the set. All ticks every
source; Worth it ticks exactly the videos that are "worth", folders collapsing as above.

## The plan

`core/plan.py`, pure, with `GET /plan`. The ticked videos' size now; after, from what's measured:
a video measured by its own search, the rest by how the measured ones of their kind shrank (codec,
height and HDR), else all the measured ones; nothing before any is measured. The work is each
video's steps at this PC's speeds for its kind (`speeds.py`), the PC check's guess till measured.
A video waits in one job at a time, so the plan counts only the ticked videos no job in line
holds, and says how many it left out (`inJobs`); with every one of them in a job, there's nothing
to start. While some of the ticked videos aren't read yet (`reading`), the plan gives no time and
no finish: reckoned without them they'd be short, so it says it's reading them. Start now's
finish is laid as if the job ran alone (it goes ahead of the line), Start tonight's behind every
job in line (`api/jobs.py`'s `line_ends`).
Each drive: what comes back, and the most it needs free at a time: one copy's work (2.1 times the
copy, and 200 MB) when the originals are deleted once checked; every copy too when they're kept 7
days, as they stay till the clear-out (CLAUDE.md: "the drive needs room for the copies too"); a
new folder's drive takes every copy, and the originals' drives give nothing back.

`tatami/planning.py` measures for it: when the ticks or the choices change (about 2 s after), the
quality search runs on a spread of the ticked videos not measured, kinds in turn, each kind's
biggest first, one at a time at low priority, till 24 are measured. It never runs while a job has
the card, and a job starting stops it at once. What it finds is kept with the video, so its job
doesn't measure it again, and how fast it measured is learnt like any step's speed.

## The jobs worker

`tatami/jobs.py`. A job is a row in `jobs` (its choices, the ticks it was made from, its place in
line) and a row in `job_files` per video, with each step's estimate reckoned from what was read of
it and frozen for the bar once the job begins.

- **Following its folders** (`tatami/following.py`; the owner, 2026-12-30, of a job in line whose
  folder got new videos: it "sees the videos if we view the videos list but the esitmations are
  all wrong"). A job that isn't over keeps up with its ticks: as the reader finds or reads
  something; as the worker takes its next video; while it works, its own folders read again every
  minute (`LOOK_EVERY`) and once more before it ends; and while Jobs is open, which asks each
  minute (`POST /jobs/look`) for every source to be read again once its last reading is a minute
  old. A job waiting for its night reads nothing by itself, so it wakes no drive: it catches up
  when Shrink or Jobs is opened, and as it starts. Each time, of its videos waiting and never
  started:
  - one that wasn't read when the job was made (a job can start while its folder is still being
    read) gets its sizes and each step's estimate once it is; till then it counts in the job's
    `reading`, and the job says "reading N of them" in place of a time and a finish that would be
    wrong. A job that hasn't begun is reckoned whole at this PC's speeds as they are now; once it
    has, its other estimates stay, so its bar holds still;
  - one that's gone (moved, renamed or deleted, its drive connected) leaves the job, and so does
    one that turned out not worth shrinking once it was read or measured (already small, shrunk
    already, a copy that came out no smaller). One the reader couldn't read stays, and its turn
    says what's wrong with it; so does one whose source was taken off Shrink.
  - a video found since the job was made, under a folder ticked whole, joins it, last
    (`job_files.added_at`), unless a job in line holds it already; a folder part ticked keeps
    exactly what was ticked.

  A video being worked on, one that began (its pieces are kept) and one that's over stay as they
  are. Why the finish moved counts what joined ("12 videos added, so there's more to do"), and a
  job whose every video left ends by itself ("nothing left to shrink").
- **One job a video.** A video waits in one job at a time: starting a job leaves out the ticked
  videos a job in line holds already, and refuses when that's all of them ("Every ticked video is
  waiting in a job already."). Starting and following take one lock with the reader's index
  (`library.arriving`), so two jobs never take the same new video.

- **Order.** The worker works on the first job not over, in its order. "Now" goes ahead of what
  waits, and the video being worked on finishes its piece first (`shrink`'s `rest`); "tonight"
  goes behind. A paused job at the head holds the line.
- **Moving and Run now** (the owner, 2026-12-25). A job waiting moves to any place behind the job
  now (`Jobs.move`, `POST /jobs/{id}/move` with its place, 0 being next), the others keeping their
  order. Run now (`Jobs.run_now`, `POST /jobs/{id}/run-now`) puts a job waiting at the head: it
  runs straight through (a job for tonight runs now when asked to) and is resumed if paused. The
  job that was running stops at once, its piece being made dropped as a pause drops it and the
  rest kept, and waits next, to carry on where it stopped when its turn comes. What Run now did is
  kept (the settings' `last_swap`: the job run, the one it stood in for and the hours it had) while
  the two stand so in line, so Jobs says so and Swap back (`POST /jobs/swap-back`) undoes it, each
  job's hours as they were; any other change to the head of the line forgets it.
- **Start now** (the owner, 2026-12-31). The job now, made for tonight and waiting for its night,
  runs straight through from now when asked (the same `run-now`, on the job at the head of the
  line; Jobs' "Start now" beside "Waiting for the night"), resumed if it was paused. No job is
  put aside for it, so there's nothing to swap back. When a job for tonight became one for now is
  kept (`jobs.now_since`, by Start now and Run now alike; Swap back forgets it): the hours before
  it count as a night job's in why the finish moved, which had read "Stopped for 18 h" for a job
  that had only waited for its nights.
- **Nights.** A job for tonight starts only in Settings › Shrinking's hours (23:00 till 07:00
  unless chosen) and waits for "the night (23:00)" by day. At the night's end the piece being made
  finishes, measuring or checking stops at once, and the work carries on the next night. With
  "Keep the PC awake" on, Windows doesn't sleep while a video is worked on or a tonight job waits
  for its night (the screen may still turn off).
- **Pause, resume and cancel.** Pausing stops ffmpeg at once and loses one piece at most; the
  video goes back in line, not counted as a try. Cancelling stops it the same way, clears its
  pieces, and ends the job; the videos done stay done. A video being put in place finishes first:
  nothing is left half moved.
- **Ending after a video** (the owner, 2026-12-31: "I want to add the ability to end a job after
  the current file"). `Jobs.end_after` (`POST /jobs/{id}/end-after` with the video's id, from the
  job now's menu while a video is being worked on) keeps the video the job ends after
  (`jobs.ends_after`). That video is finished as any other, checked and put in place; no other of
  the job's videos starts (`_choose` takes that one or none); and once it's over (done, left
  alone or failed) the job ends, the rest as they were for Run again. A job that ends so on its
  last video is simply done; else it's kept as cancelled with what it ended after, which Jobs
  words as "ended early", and the owner is told ("Shrinking ended early", "5 of 20 videos shrunk ·
  12 GB back"): it may be an hour since they asked. Till then `POST /jobs/{id}/keep-going` takes
  the ask back. The ask names the video the screen showed: when that one is over already, the
  job ends there and then, and a video the worker took up meanwhile goes back in line; when it
  went back in line itself (a pause, the night's end, a job run in its place), it's finished
  once the job carries on, and no other is (in Next, such a job says it "ends after one more
  video"). While a job is ending, its work left, its finish and its nights are that video's
  alone, the jobs behind it follow, and videos of it not yet read hold nothing up.
- **Asks and the worker.** What's asked of a job (pause, cancel, end after a video, a job run in
  its place) is written to the records first and the video being worked on looked at after; the
  worker says which video it's on (`Jobs._live`) before it takes it in the records, and takes it
  only while the job is still the one to work on (`Jobs._take`: at the head of the line, not
  paused or over, not ending after another video). So an ask that lands as the worker moves on
  is seen by one of the two. Before, a job cancelled or paused while the worker looked through
  its folders for the next video was taken up again and that video shrunk. While a video is
  worked on, whether it should rest (the night over, another job ahead) and whether its job was
  cancelled (its pieces cleared) are asked of the records too, as they are at that moment: Start
  now, or the night's hours changed in Settings, hold for the video being worked on.
- **Recovery.** As the engine starts, `swap.recover` settles a swap a stop cut short, then a
  video caught mid-step is done (its swap finished), back in line, or failed once a crash cut it
  short twice.
- **Drives gone, files held open, room.** A video whose drive isn't connected waits ("F: to be
  connected") while the others go, and so does one whose folder, as the owner added it, is
  missing from its drive ("F:\Phone to be there"); one that isn't there though its place is, is
  left alone ("It isn't there any more: it was moved, renamed or deleted."). One whose drive goes
  while it's worked on goes back in line, not failed and not counted as a try, and carries on
  once the drive is there again, whatever its letter. A job whose copies go to a new folder waits
  for that folder's drive too, before it starts on any video. One open in another
  program is tried again after the others, then every 30 s for 10 minutes, then left alone with
  the reason. A drive without room for the copy makes the video wait ("room on D:") and the owner
  is told once; the job carries on by itself when there's room, looked at every 30 s.
- **The end.** The owner is told what it came to ("312 videos shrunk · 1.5 TB back"), unless
  notifications are off. A job over (done, cancelled or ended early) comes to what its videos
  came to: a video it didn't shrink counts as it was, so a job cancelled before any was done
  saved nothing, whatever its plan said. Run again makes a new job from the same ticks and
  choices, of the videos not yet shrunk: a folder ticked whole takes in what's been added.

## The bar, the time left and the finish

`core/timeline.py`, pure.

- **The bar** is work done over work: each video's steps weigh their frozen estimates, a step
  running counts its frames done over its frames, and a video left alone or failed counts as done.
  The engine never shows it lower than it last did.
- **The time left**: the step running at its pace now (ffmpeg's frames, smoothed over about ten
  seconds), then the video's later steps and the videos not started by their estimates. Each
  estimate is moved by how the job's finished steps went against theirs: (took + d) over
  (estimated + d), where d is one of the job's videos (its median estimate, at most 300 s). The
  first video's few minutes don't swing an all-night job of films, and a job of short episodes
  trusts what they took after a few (the owner's 0.1.0 job of 22-minute episodes held on to a
  guess of 38 s an episode for many minutes while each took about 95).
- **The finish** lays the time left over the hours the job may run: straight through for now, the
  night's hours for tonight, each job after the one before it. Give or take is a quarter of the
  time left while it's the PC check's guess, a tenth once a video is done, rounded up to 5, 10, 20
  or 30 minutes, then half hours.
- **The nights**, for a job for tonight: a row a night from the evening it starts, each video a
  block along the night's hours: done ones at their real times (each stretch of work is noted),
  the one now with how far it's got, and the rest planned by their estimates from when the one now
  ends, split across nights where they run over. Notes: "96 videos done", "01:34 · 32 done", "84
  planned", "ends Fri 04:10".

What each step took is kept for a video left alone or failed after some of its work too, as for a
done one, so the time it spent counts in the correction (one left alone before any work, from what
it holds, leaves all of its work undone; one that failed keeps the steps it finished, and the one
it failed in counts as not done); a video made again one notch better after its check has
those steps to do again, so its time left never reads nought while it's being made again. A video
stopped part way (paused, the night over, a drive without room) keeps what its steps spent so far
(`spent`), and what they took when it's over counts every stretch of work on it, not just its last:
a film carried over to the next night would else count as a fraction of its time, and the
correction would make the job's time left come out short.

`core/moved.py`, pure, says why the finish moved and how last night went:

- **The finish moved** (`why`): the biggest of what moved it since the job began, in seconds of
  the hours it may work in (straight through, or the night's; for a job made for tonight and
  told to run now, the night's till then: `job_seconds`' `since`): paused by the owner (`jobs`'
  `paused_for`, counted as it resumes); stopped otherwise, the time it could have worked but
  didn't, less the pauses ("Waited 35 min for room on D:" when it last waited for something but
  the night, `waited_on`, else "Stopped for 35 min"); its videos taking longer or shorter than
  measured (finished steps' time over their estimates, and the rest moved by the correction); the
  work videos left alone won't need; and the work of videos that joined it since it began. It's
  said only when that's at least 10 minutes, or 5% of the job's work, whichever is more.
- **Last night** (`lastNight`, a job for tonight): the videos finished in the night that ended
  last (one whose last piece ran past the night's end counts in it), what their finished steps were
  estimated at times the correction from what was finished before that night began, and what they
  took.

A finished video's card opens its before and after at the check's worst second (`job_files`'
`worst_at`: the middle of that second, from VMAF's frame numbers through the check's windows), or
at the middle of a video shrunk before Tatami kept it.

## Records

A finished video's card (`GET /jobs/{id}/files/{fid}`) reads the job's row and its swap: what it
was and became, the look, the copy's tracks (ffprobe, kept), when its kept original goes, and
whether it can be put back (`swap.put_back`, journaled). An original kept on a drive that isn't
connected now is said to be still kept (`keptAway`), never deleted: it can't be put back till
the drive is there, and the clear-out waits for it too. Its frames are made with ffmpeg at most
1280 wide and kept in the cache. Clearing the jobs' records (`POST /jobs/clear`, and Settings ›
Your data's "Finished jobs", `historyDays`, forgotten daily by `care.py`) forgets records only:
videos never change, and a job with an original still kept stays, so it can be put back. What a
forgotten job saved is added to a settings row (`saved_by_forgotten_jobs`), so Jobs' "Saved so
far" (`jobs.saved_so_far`) never drops when records are cleared.

`tatami jobs` prints the jobs waiting and running, with their work left and when each will be
done.
