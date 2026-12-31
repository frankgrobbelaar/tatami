# Tatami

Tatami (畳) is a personal Windows app that makes one person's videos smaller without changing what
they see and hear, to save space on their drives. It's named after the mats Japanese rooms are
measured in; 畳む (tatamu) means to fold away neatly. It is the owner's own tool: one user, one PC,
never commercial, no sign-in. The code is shared under the MIT licence: anyone may fork it, but
the repo takes no contributions. It's the sibling of Kura (an anime library), Maku (TV series and
films) and Mado (pictures), and stands on their foundations.

**Where it stands (2026-12-31):** Tatami 0.1.0, the first release, went out on 2026-12-22,
built in a day from Mado's first commit, with Mado's worker and Kura's queue ported. It has Setup
fetching ffmpeg and testing this PC; Shrink (sources ticked at any depth on drives known by their
volume, where the copies go, the choices, only the languages wanted, and the plan measured on this
PC in the background); shrinking (each copy tried first, the VMAF quality search, the copy made in
pieces with Dolby Vision and HDR10+ kept, every check, and the journaled swap with quarantine and
Put back); Jobs (now or tonight, moved in line, run or started now, paused, ended after a video,
cancelled and run again, each following its folders; the bar by work, the time left and the finish,
the nights' timeline, and waits for drives, room and files held open, with recovery); a finished
video's card with before and after; Settings (General with the three themes, Shrinking, This PC,
Your data, About); and the tray, the taskbar's progress and notifications. 0.1.0 was tested end to
end in the real app on made-up videos. CHANGELOG.md has every release since. Next:
[What's next](#whats-next).

## Ground rules

- **One branch.** Work on `main` in `C:\GitHub\tatami`, the repo's only branch on GitHub (the
  owner, 2026-12-22: "Make sure to only have the main branch for the repo"). No PRs, and no branch
  ever pushed. Commit and push to `main` once every check passes. If another session is working at
  the same time, stage only your own files (never `git add -A`).
- **Worktrees to share the work** (the owner, 2026-12-22: "If you want use another worktree to help
  with the workload"), as Mado does: a piece built beside another gets a worktree next to the repo
  (`C:\GitHub\tatami-<piece>`) on a local branch, rebases onto `origin/main` and lands with
  `git push origin HEAD:main`, never pushing its branch. Remove the worktree and its branch once
  it has landed.
- **Never change the look unasked.** Tatami's three themes (Sumi, Igusa and Heri, under Design)
  come from its design canvas: their colours, type, shapes and motion live in
  [app/src/styles/tokens.css](app/src/styles/tokens.css) and change only with the owner.
- **The family's guidelines.** Tatami follows the development and design guidelines that Kura,
  Maku and Mado follow. The owner, 2026-12-22: "follow the development and design guidelines from
  the other projects in here as well". They're in [AGENTS.md](AGENTS.md), each area's AGENTS.md,
  [docs/development.md](docs/development.md), [docs/conventions.md](docs/conventions.md) and
  [docs/design.md](docs/design.md), kept up with what the siblings learn.
- **Nothing changes unasked.** Tatami shrinks only the videos the owner ticked, to the place they
  chose. A copy replaces its original only after it has passed every check; the original then
  goes to quarantine for 7 days (or is deleted, if the owner chose that), and Jobs puts it back
  while it's kept. Every change is logged. Videos are never touched by uninstalling.
- **Tatami is personal.** No email address, no company name (no employer, no organisation behind
  Tatami) and no personal details beyond the owner's name (LICENSE, commit author), anywhere in the
  project: files, test data, commit messages, publisher, accounts, signing. The publisher name is
  "Tatami". Commits carry only the owner's GitHub no-reply address (the clone's `user.email`), and
  Claude's co-author line has no address.
- **Only ship what Tatami may share.** Tatami is MIT. A dependency's or model's licence must be on
  the allowed list in [engine/tools/third_party_notices.py](engine/tools/third_party_notices.py)
  (the installer build stops otherwise); code adapted from elsewhere keeps its notice (shadcn/ui:
  `app/src/components/ui/LICENSE-shadcn.txt`). No films, recordings, artwork or other media in the
  repo or the installer: test videos are made by code (ffmpeg's test sources). Pictures of Tatami
  that go public (the README's, the design boards and their snapshots in `docs/design/`) show
  made-up names only, never a real film, series or person.
- **Every change you'd notice goes in CHANGELOG.md**, in the same commit, under "Unreleased"
  (see [docs/releasing.md](docs/releasing.md)). Versions are semantic, and every release must be
  newer than the last so installed copies see it as an update.
- **Latest versions.** Use the newest stable release of every package, tool and model, and keep
  them current wherever possible (see "Updating dependencies" in
  [docs/development.md](docs/development.md)). A downloaded tool moves up once the newer one
  measures at least as good and fast enough on the owner's PC, and never raises what a PC needs.
- **Fix what you find.** A real fault found while working is fixed in the same piece of work, test
  first. Ask only about what is genuinely the owner's call: scope, money, anything irreversible or
  public.
- **Scoping means talking.** When the owner asks "is it possible…" or is scoping, answer in the
  conversation: no code, scripts or long checks.
- **Simple beats clever.** The bar is Revolut or Linear: few elements, one clear primary action,
  plain language, motion that explains. Code follows the same bar: small modules, obvious names.

## Layout

```
AGENTS.md       the guide for coding agents; each area below has its own AGENTS.md
CHANGELOG.md    every change you'd notice, by version
LICENSE         MIT
app/            the desktop app
  src/            React UI (TypeScript): components/, features/, lib/, styles/
  src-tauri/      Tauri shell (Rust): window, engine process, updates, installer config
engine/         the engine (Python): src/tatami/, tests/, tools/ (build tools), tatami-engine.spec,
                openapi.json
docs/           how it all works; docs/design/ holds the screens
scripts/        release.mjs (versions, notes, the downloads page), design-snapshot.mjs,
                readme-pictures.mjs (each screen in every theme, light and dark), cut-off.mjs
.github/        CI and release workflows
```

## Commands

Run the app (Vite, the Rust shell, and the engine from source):

```powershell
cd app; pnpm tauri dev
```

Check everything CI checks (each line from the repo root):

```powershell
cd engine; uv run ruff format --check; uv run ruff check; uv run pyright; uv run pytest
cd app; pnpm check; pnpm build
cd app/src-tauri; cargo fmt --check; cargo clippy --all-targets -- -D warnings; cargo test
node --test "scripts/*.test.mjs"
cd app; pnpm build:engine; pnpm build:notices
```

Fix formatting: `uv run ruff format` (engine), `pnpm fix` (app), `cargo fmt` (shell).
Build the installer locally: `cd app; pnpm build:installer` (needs the signing key, see
[docs/releasing.md](docs/releasing.md)). Release: on GitHub, Actions › Release › Run workflow on
`main` (patch, minor, major or an exact version); from a PC,
`node scripts/release.mjs patch|minor|major` (commits and tags), then
`git push --atomic origin main v1.2.3`. A release reaches every installed copy, so releasing is
the owner's call.

## How it fits together

- **Shell** (`app/src-tauri`, Tauri 2, Rust): the window with its own title bar, one instance only.
  It starts the engine with a fresh token, tells the UI where it is, stops it on exit, and installs
  updates. Keep it thin.
- **UI** (`app/src`, React 19, Tailwind 4): talks to the engine over HTTP on 127.0.0.1 with the
  token. Server data goes through TanStack Query; screens live in `features/`.
- **Engine** (`engine/`, Python 3.14): everything else. A FastAPI app (`tatami serve`) and a CLI
  (`tatami export`, …), bundled by PyInstaller as a folder with its own Python. Video logic (plans,
  estimates, quality targets, checks) goes in `tatami/core` as pure functions with no I/O; the code
  around it does files, ffmpeg, network and database.
- **Data**: one SQLite file, `%LOCALAPPDATA%\Tatami\tatami.db`, upgraded by append-only migrations
  in `tatami/migrations.py`. Development uses `engine/.dev-data` instead, never the real folder.
- **Contracts**: the engine's API is snapshotted in `engine/openapi.json` (a test fails when it
  drifts); the UI's types in `app/src/lib/engine.tsx` mirror it by hand. Change both together.

Details: [docs/architecture.md](docs/architecture.md).

## Decisions

Everything decided so far. Don't ask again; change only with the owner.

**The product** (scoped with the owner on 2026-12-22)
- The ask: "be able to compress the size of video files, without losing quality of video, audio,
  subtitles etc." for "a bunch of video files I want to save some HDD space on"; "a simple app",
  like Kura, Maku and Mado "in terms of the repo setup, technologies used, UI design etc", with
  "any local AI models to assist with this", and "a few critical things for apps like this, like
  using the GPU if its available".
- What "without losing quality" means, as scoped: everything but the picture is copied as it is
  (every audio track, subtitle, chapter, font and tag; the resolution, frame rate, bit depth and
  HDR10). Uncompressed audio (PCM, common in Blu-ray rips) becomes FLAC, which loses nothing; lossy
  audio is never re-encoded. The picture is re-encoded at the smallest setting that VMAF scores as
  looking identical to the original, judged on its worst moments, not its average.
- Those worst moments are the measured windows' (about 30 seconds of a 22-minute episode), not
  the whole video's. On three of the owner's episodes the whole video's worst second scored 85
  to 88 against the 93 aimed at: the busiest seconds, which evenly spread windows seldom meet.
  Measuring each video's busiest seconds too would hold 93 throughout, but its settings came out 3
  to 5 notches finer, copies 40 to 80% bigger. Offered on 2026-12-23, the owner: "No leave it like
  this for now".
- A video that wouldn't save enough (about 10%; a setting) is left alone, with the reason; so is a
  file another program has open. A copy that comes out no smaller never replaces anything.
- Dolby Vision and HDR10+ (the owner, 2026-12-23: "Do all of this now"; left alone at first, as a
  re-encode alone would lose their extra layer): the layer is taken out of the original and put
  back into every frame of the copy, each frame at its time, and checked frame by frame
  ([docs/stack/dolby-vision.md](docs/stack/dolby-vision.md)). HEVC copies only; Dolby Vision of
  profiles 5, 8 and minimal 7 (made 8.1), in MKV, MP4 or M4V (ffmpeg writes its record in no MOV
  or TS). What can't be kept (into AV1, a full enhancement layer, a MOV's Dolby Vision) is left
  alone, with why.
- The format: HEVC 10-bit on the graphics card by default (NVIDIA's NVENC, AMD's AMF or Intel's
  Quick Sync, whichever the PC check finds), which TVs and media server apps play and the owner's
  card decodes. AV1 is the choice for "Smallest": the card's own AV1 encoder where it has one
  (RTX 40 and 50, Arc, RX 7000), else SVT-AV1 on the processor, which takes hours a film. The
  processor's route is AV1 because x265 is GPL and isn't in Tatami's ffmpeg.
- AI on the PC: VMAF (Netflix's machine-learned model of how people see quality,
  BSD-2-Clause-Patent, inside ffmpeg) picks each video's setting from short samples and checks the
  finished copy. Whisper (as in Kura) names sound tracks that have no language, for "Only these
  languages", off by default (built in 0.3.0: below). Not wanted: AI "compression" formats nothing
  plays, and AI denoising, which changes the picture.
- **Only these languages** (the owner, 2026-12-23: "Do all of this now", for the two features left
  for later; decided for the owner, as below):
  - Shrink's Sound and subtitles keeps every track ("Keep all", the default, exactly as before) or
    "Only these languages": the languages the ticked videos' sound and subtitles have, by name,
    each with how many of them have it, ticked to keep; Windows' display language ticked the first
    time, and the last one ticked can't be taken away. The pill says the ones kept ("English,
    Japanese", "English + 2"). It's a Shrink choice like Quality and Format, and a job keeps the
    one it started with (a resume and Run again too).
  - What's kept (`core/keeping.py`): the picture, chapters, fonts and other attachments, cover
    images and data tracks always; sound in a ticked language, or with none unless Whisper named
    it one that isn't ticked; subtitles in a ticked language, or with none. A copy is never
    silent: when none of its sound would be kept, all of it is, and its card says so. When the
    default sound or subtitle track goes, the first kept one of its kind becomes the default;
    forced flags stay. A track Whisper named carries its language in the copy.
  - The sizes follow (what's left out comes off the plan's "after" and the least saving's
    decision), the check expects exactly the tracks kept, and a finished video's card says what
    was left out ("2 sound tracks and 3 subtitles left out: Spanish, French"). Left alone stays as
    it was: an already-small HEVC isn't remuxed only to drop tracks.
  - Whisper: "Name sound tracks that have no language" in Settings › Shrinking, off by default;
    turning it on downloads Whisper small once (Kura's pinned onnx-community files, 486 MB). It
    hears three 30-second windows of each such track (a quarter, half and three quarters in),
    averages its language shares and names the track when one holds 0.7 of them, else it's kept
    as it is; in the background (ticked videos first, never while a job has the card), and in a
    job before it decides what to keep. On the card through DirectML, else the processor
    ([docs/stack/whisper.md](docs/stack/whisper.md)).
- The layout (the owner's): "a source section on the left, destination on the right", and "the
  settings, required size, drive size etc, like all that info and settings under it with the start
  buttons"; then "in another section we have the jobs section (history) to see what has been done,
  what is being done". So two places, **Shrink** and **Jobs**, with Settings at the foot of the
  rail.
- From (the owner: "choose files/folders that are nested as well, or do a select all, or none, etc
  from the root folder down"): a tree of the folders and files added, ticks running down it (a
  folder partly ticked shows so), All, None and Worth it (only the videos that would save enough),
  each folder's count and size, already-small videos greyed and unticked with why. A fully ticked
  folder takes in videos added later when its job runs again; a part-ticked one keeps exactly what
  was ticked.
- To (the owner: "option to keep or replace"): "Replace the originals", with "Keep them 7 days"
  (the drive needs room for the copies too) or "Delete once checked" (room for one file at a
  time), or "Save to a new folder" (the same sub-folders and names; the originals stay). Under
  both: quality, format, sound and subtitles, the graphics card that will do it, the size now and
  after, the time on this PC, a space bar per drive with what it needs, and Start tonight or Start
  now. A choice that doesn't fit says so before it starts, and offers what fits.
- Accurate progress (the owner: "Accurate progression, ETA, timeline etc is really important"):
  progress counts frames as ffmpeg reports them, never a timer, with each file's steps (measuring,
  shrinking, checking, putting in place) and the job's bar weighed by work, not files. The time left
  comes from this PC's own speeds for each kind of video (format, resolution, frame rate, HDR,
  encoder), corrected live by the file running and smoothed, and says it's a guess until the first
  file is done. The finish is a time on the clock laid over the hours the job may run ("Done
  Thursday about 04:10"), and moves, saying why, when paused or slowed. Videos are shrunk a few
  minutes at a time, so a stop, a crash or the night's end loses one piece at most and the next
  night carries on mid-film. Progress shows on Jobs, the rail's badge, the taskbar button and the
  tray, with a notification when a job ends. Every estimate is kept beside what happened ("said
  3 h 10, took 3 h 02"), and tests check the estimates against recorded runs
  (`engine/tests/test_estimates.py`, each run in `engine/tests/recorded/`, names left out).
- Jobs: now (the file, its steps, speed and time left), the night timeline (a row a night: done
  solid, now pulsing, planned dotted), next and done (before → after, what was left alone and why),
  with "Saved so far". A job opens to its files: before → after, the quality in plain words, a card
  with the same frame before and after, Put back while the original is kept. "Run again" takes
  only new videos.
- Next and Done (the owner, 2026-12-25, on a screenshot of Jobs: "a list full width of the
  upcoming/next jobs", "what is done must be under as a list with a divider above it", "We should
  be able to swop next for the current job, and also arrange the jobs", then "Left align the
  done"; drawn first on the Tatami Looks canvas's Jobs board, "Looks great, build it"): one panel
  across the page, Next as a list (each job's place, what it does, its videos, work, hours and
  when it starts and ends), then under a rule Done as a list, left-aligned (the day, the job, its
  videos, before → after, how it ended; a job cancelled before any video was done says "none
  shrunk"). A job waiting moves by its handle (dragged, or the arrow keys on it) or its menu (to
  the top, up, down), every time after it following at once. Run now puts it in place of the job
  running, which stops at once (one piece lost at most, as a pause loses it) and waits first in
  Next, carrying on where it stopped; a job for tonight runs now when asked to. Jobs says what Run
  now did, with Swap back, while the line stands so.
- The job now's controls (the owner, 2026-12-31: "Also I want to add the ability to end a job
  after the current file", and "Do the 3" to what the night's review left as theirs to ask for,
  a Start now on the job at the head of the line among them; decided for the owner, as below;
  built in 0.6.0, drawn after building in [docs/design/controls.html](docs/design/controls.html)):
  - **End after this video**, in the job now's menu while a video is being worked on. That video
    is finished, checked and put in place; no other starts; and the job ends there, the rest as
    they were for Run again. Jobs says "Ending after Concert 2018.mkv" with Keep going to take it
    back, and "Ends today about 01:40" where it said "Done"; the owner is told when it has ended
    ("Shrinking ended early", "5 of 20 videos shrunk · 12 GB back"), and Done says "ended early ·
    5 of 20 done". A job that ends so on its last video is simply done. It's in the menu, beside
    Cancel…, so Pause stays the one button; it isn't offered while nothing is being worked on
    (paused, waiting for its night), where Cancel… does the same.
  - The ask is for the video the screen showed. If that one is over by the time the engine
    hears, the job ends there and then (a video taken up meanwhile goes back in line); if it
    went back in line itself (a pause, the night's end, a job run in its place), it's finished
    once the job carries on, and no other is.
  - **Start now**, beside "Waiting for the night (23:00)": the job starts there and then and
    runs straight through, as Run now makes a job for tonight further down the line. There's no
    way back to nights only (nothing was put aside to swap back): Pause holds it.
- What a copy couldn't keep is found before the work, not after it (the owner, 2026-12-31: "Do the
  3" again; decided for the owner, as below; built in 0.6.0;
  [docs/stack/shrinking.md](docs/stack/shrinking.md), "Trying the copy first"):
  - Known as soon as a video is read, so Shrink says so and unticks it: a cover picture inside an
    MKV (a copy would hold it as a second video), and a file that isn't the kind its name says,
    with what to rename it to. Tatami renames nothing.
  - Everything else by a trial: half a second of a made-up picture put together with all the
    video holds, by the copy's own command, and read back by the check's own rules. It can only
    say no after trying the whole of the original; one that can't be made says nothing. A
    refusal is remembered till a newer Tatami tries.
  - What only looked wrong is shrunk: an MP4's chapters that start together (it doesn't say where
    they end, so the check no longer asks), and Dolby TrueHD in an MP4.
  - AV1 goes into no MOV: ffmpeg writes none.
- How videos are picked up (the owner, 2026-12-30: "We need to improve how files are picked up in
  this app. For example I added new files to a folder, and a job was in queue, but sees the videos
  if we view the videos list but the esitmations are all wrong"; then, away for the night: "i want
  you you to fix this, and also check ikf there are anyt other bugs or problems with the app. You
  can commit, pusjh amnd release as you need". Decided for the owner, as below; built in 0.5.0):
  - A job in line follows its folders till each video's turn. A video found since under a folder
    ticked whole joins it; one that's gone (moved, renamed, deleted) or turned out not worth
    shrinking leaves it; one not read when the job was made gets its sizes and times once it is,
    and till then the job says it's reading them in place of a time that would be wrong. A folder
    part ticked keeps exactly what was ticked, as before.
  - A video waits in one job at a time. Shrink's plan counts only the ticked videos no job holds,
    and Start tonight's finish comes behind the jobs in line.
  - A video moved or renamed is the same video (same size and modified time, the old path gone):
    what was read and measured of it comes along.
  - How a shrink ended is remembered with its search. A copy that came out no smaller stands
    (decided again with the least saving as it is); what a check refused, its look too, stands
    only for the Tatami that tried, as a newer one may check better.
  - Chapters that aren't in the order they play: the video is left alone up front, with why,
    rather than have its chapters put in order (a copy would lose one, and re-ordering would
    change what the owner has).
  - Times are learnt from all the time a video took, once for each step (every stretch, and a
    copy made again after its check), and averaged as time, not speed: the owner's own jobs had
    been reckoned at about three quarters of what they took.
  - The graphics card decodes only H.264, HEVC, VP9 and AV1, and the check always reads the
    original on the processor: the owner's card read MPEG-4 with B-frames wrongly in places with
    no error, and a check reading it the same way passed such a copy
    ([docs/stack/shrinking.md](docs/stack/shrinking.md), "Graphics card or processor").
  - An original that changed while its copy was made is left as it is now, and the copy goes.
  - The clear-out waits for a drive that isn't connected: an original kept 7 days is deleted on
    the first day its drive is there, and can be put back till then.
  - Work nothing will carry on from (the pieces of a video moved away part way, failed for good,
    or whose job is over) is cleared out daily once it's 7 days old and no job in line holds its
    video (0.5.1): Tatami's own files only, as a cancel clears them.
  - A folder the owner added that's missing whole from its drive (moved or renamed) is waited
    for as a drive that isn't connected is (0.5.2). Shrink says "Folder not found", a job says
    which folder it waits for, and nothing read or ticked is forgotten; removing a folder that's
    really gone is the owner's. A video still to be read on a drive that isn't there waits too.
- A letter isn't a drive (the owner's drives had other letters from one day to the next; the
  owner, 2026-12-31: "Do the 3", knowing a drive by its volume among them; decided for the owner,
  as below; built in 0.6.0; [docs/stack/jobs.md](docs/stack/jobs.md), "A drive's letter"):
  - A disk is known by its volume's serial number, a network drive by its share. When it has
    another letter, all that's recorded of it goes along: the folders added, what was read and
    measured, the ticks, the jobs, work part done, the originals kept there, and the new folder
    copies go to.
  - Another drive with its letter, another share too, is never taken for it: the right one is
    "Drive not connected", and its videos wait. A folder can't be added where the absent drive's
    was; Shrink says to take that one off the list first. A new disk in an old one's place is
    another drive too, though it holds the same videos: a backup plugged in would else be shrunk
    for the library.
  - Folders from 0.5.3 and before find their drive once, by the videos read there, and never take
    a backup for it: another disk is looked on only when Tatami's own hidden folder is at its top.
    Network drives aren't looked through, but one share under another name of its server's is known
    by the videos on it.
  - A drive that goes while its video is worked on, or checked, puts the video back in line, and a
    job waits for the drive its copies go to. A swap cut short as its drive went is settled once
    it's back. An original goes back only on its own drive.
  - A job keeps to its own folders' drives though they leave Shrink's list. While Shrink is open, a
    drive plugged in is found within seconds.
- Kura's care carries over: a copy is checked (its length, every stream, a full decode, VMAF)
  before it takes an original's place; the room on a drive is checked first; a file keeps its name,
  extension and dates (so media server apps keep their watched marks and nothing shows as new); a
  tag inside marks it done, so it's never shrunk twice; nights only with the PC kept awake, at low
  priority, and pause.
- Everything happens on the PC: nothing is uploaded. Tatami works only on videos already on the PC:
  it never searches for, downloads or shares video, and it's for videos the owner has the right to
  keep.
- The name (the owner, 2026-12-22: "Tatami"), the pick of six (Masu, Tatami, Tsubo, Hako, Tana,
  Sensu), Japanese household things like its siblings: Kura the storehouse, Maku the curtain, Mado
  the window, Tansu the chest of drawers.
- Updates and releases (the owner, 2026-12-22: "we are going to update the app the same way we do
  for kura, maku & mado", "Please setup github downloads page as well", "the same release setup"):
  as under Delivery.

**Design**
- **Three themes, Sumi the default.** The owner asked for a "look of its own in the same family"
  (2026-12-22). Three looks were drawn on the
  [Tatami Looks](https://claude.ai/artifact/7fs9VCPKfinLowoh4nPenq) canvas: Shrink, Jobs, a video's
  card and Settings, dark and light, with made-up names. Then the owner asked: "Would it be possible
  to have all 3 as themes, with Sumi as the default?", and answered "Yes".
  - Each theme is whole, as drawn: its colours, type, corner shapes and one signature touch, in dark
    and light. The screens and where everything sits are the same in all three. The signature
    touches live in shared parts (the progress bar, the panel and the done mark).
  - The theme is chosen in Settings › General (Sumi, Igusa, Heri), beside light or dark. The shell
    keeps both, so the window opens in them from its first frame, as Maku's schemes do.
  - Tatami's icon, the downloads page and the README's pictures use Sumi.
  - Every screen is checked in all six combinations: three themes, dark and light.
  - **Sumi** 墨, ink and the seal (the default): warm ink-black ground #121110, panels #1a1816,
    text #f4f1ec, a vermilion accent #ff6b4a; light, a shoji-white ground #f5f5f2, panels #ffffff,
    vermilion #cc3d1d. Hanken Grotesk for words and Fragment Mono for numbers; panels 14 px round.
    What's done is stamped with a small solid square, like a name seal.
  - **Igusa** 藺草, the rush: green-black ground #0d110e, panels #131915, text #edf2e8, a rush green
    accent #a9cc78; light, ground #ecefe4, panels #fafbf6, green #4d7a20. DM Sans and DM Mono;
    panels 18 px, pill buttons, a ribbed rail. Progress fills as woven rush: a strand for each video
    and a row for each night.
  - **Heri** 縁, the border: ink ground #0e0e12, panels #15151b with a #3d3170 band along their top
    and down the rail, a wisteria accent #b9a3ff; light, ground #f2f1f6, panels #ffffff with a
    #cfc4f4 band, wisteria #5a3ec8. Red Hat Display, Text and Mono; panels 10 px, crisp.
  - The other values are on the canvas, and its snapshot is in
    [docs/design/looks.html](docs/design/looks.html). They're built as tokens in
    `app/src/styles/tokens.css`, and their touches as shared parts (docs/design.md).
- **Smooth, clean motion.** The owner, 2026-12-22: "Remember nice clean smooth motions is
  important as well". Motion explains what happened and never makes you wait:
  - 120 ms for hover and press, 200 ms for toggles, 320 ms for panels and cards, 600 to 900 ms for
    charts and bars.
  - One curve throughout: `cubic-bezier(.2,.8,.2,1)`.
  - Only transform and opacity animate, so nothing stutters.
  - Progress glides to each new figure ffmpeg reports, never ahead of it. A changed theme fades in
    as one.
  - No motion at all when Windows' animation effects are off.
- Kura's other rules carry over: status by shape first, light and dark designed together (as
  Windows is, or chosen in Settings › General), everything reachable from the keyboard, only the
  page scrolls, and the app's words name no product ("media server apps").

**Architecture**
- Kura's: a Tauri 2 shell, React + Tailwind + shadcn/ui (restyled to the tokens) UI, and a Python
  engine sidecar built with PyInstaller as a folder (fast start; ships its own Python). A local API
  with a per-launch token, plus a CLI. SQLite for data. A pure core behind small interfaces.
- ffmpeg 9.1 (BtbN's LGPL build, fetched in Setup) does the video work: ffprobe reads, the card's
  HEVC or AV1 encoder or SVT-AV1 shrinks, libvmaf measures, FLAC packs PCM. Checked on the owner's
  PC on 2026-12-22: hevc_nvenc, SVT-AV1 4.3 and libvmaf all run in that build
  ([docs/stack/ffmpeg.md](docs/stack/ffmpeg.md)).
- dovi_tool 2.3.4 and hdr10plus_tool 1.7.2 (quietvoid's, MIT, fetched with ffmpeg) carry a Dolby
  Vision or HDR10+ video's extra layer over, as no encoder in the LGPL ffmpeg writes it: out of the
  original once, into the joined picture, which Tatami then writes as a Matroska file of its own
  with every frame's time and the Dolby Vision record (ffmpeg can't time a raw picture with
  B-frames, and its `dovi_rpu` filter would write every RPU anew). Proven on the owner's PC on
  2026-12-23 with made-up videos: MKV and MP4, profiles 8.1 and 5, HDR10+, a varying frame rate,
  B-frames, a stop part way ([docs/stack/dolby-vision.md](docs/stack/dolby-vision.md)).
- Every PC, with a graphics card or without (the owner, 2026-12-22: "It wont just be for my pc
  with the 1660 super right, it will be ok for other pcs with and without gpus?"), as in Kura on
  any PC: Setup and Settings › About try each encoder ffmpeg has on that PC (NVIDIA's NVENC, AMD's
  AMF, Intel's Quick Sync, the processor graphics in most Intel PCs included) and use what works,
  never a card by name. With none, the processor does it (SVT-AV1): slower, never refused. Times
  are measured on that PC, never the owner's card's. VMAF judges every copy the same way, so the
  look is the same on every PC; only the size saved and the time differ with the encoder. The
  README and the downloads page say what a PC needs once it's measured.

**Data**
- `%LOCALAPPDATA%\Tatami`: tatami.db, nightly backups (keep 7), logs (30 days), and `tools\`
  (ffmpeg, dovi_tool and hdr10plus_tool, downloaded on first run; see docs/stack/ffmpeg.md).
- Quarantine: on the original's own drive, so putting a copy in place is a move, not a copy.
- Export: one zip (the database, settings and a manifest), growing with the schema.
- Records damaged past use: as the engine starts, Tatami says so and offers the newest backup that
  opens (with none, new records, as on its first day), keeping the damaged file beside them as it
  is, never deleting it.
- Uninstall: offer the export first, keep the data folder unless the owner ticks "Delete the
  application data", never touch videos.

**Tooling** (2026-12-22, all latest stable, as Kura, Maku and Mado have them)
- Python 3.14 (uv-managed), uv, Ruff, Pyright (strict), pytest, FastAPI, Typer, PyInstaller.
- Node LTS, pnpm 12, Vite 8, React 19, TypeScript 7, Tailwind 4, Vitest 5 (jsdom held at 31.2.0,
  as in Kura and Mado: 31.3's Blobs fail under Vitest 5.1), Biome 2 (lint and format; it skips
  Markdown and the lockfile).
- Rust stable (edition 2024), Tauri 2.13 with the single-instance, updater, dialog, opener,
  notification and autostart plugins, and its tray icon.
- No Dependabot: it opens branches. Dependencies are updated on `main` with the routine in
  [docs/development.md](docs/development.md).

**Delivery**
- GitHub repo `frankgrobbelaar/tatami`, created 2026-12-22, public under the MIT licence (the
  owner: "we dont want contributions, but people can fork from it. Its public."): anyone may fork;
  issues, projects, wiki and discussions are off; only collaborators can open pull requests;
  secret scanning with push protection is on; the workflow token is read-only; `main` is the only
  branch. The app's identifier is `io.github.frankgrobbelaar.tatami`. CI on every push to `main`
  (Windows runners).
- Semantic versions and a changelog: patch for fixes, minor for features, major for a change to
  act on. `scripts/release.mjs` picks the version, moves CHANGELOG.md's "Unreleased" entries under
  it, commits and tags; it and the release workflow refuse a version that isn't newer than the
  last.
- Releasing while the owner is away (2026-12-22). The owner said: "I will be AFK so you will
  follow the development & designs, develop, review & test to make sure everything works. You can
  commit & push, release as you like to main."
  - While building Tatami 1.0, Claude releases each tested piece as a minor version.
  - Otherwise the owner releases.
- The owner releases from GitHub's site (Actions › Release › Run workflow), as for Kura, Maku and
  Mado: on `main` it checks CI passed, runs `release.mjs`, builds and checks the installer, then
  pushes the release commit and tag together and publishes the release with its notes,
  `latest.json` (which installed copies check daily, no login needed) and
  `THIRD-PARTY-NOTICES.txt`, and refreshes the downloads page.
- Downloads page: https://frankgrobbelaar.github.io/tatami/, the repo's website on GitHub Pages,
  every version newest first with its notes, installer, size and SHA-256; "Tatami is on its way"
  until the first release.
- `THIRD-PARTY-NOTICES.txt` lists everything that ships, with its licence, and goes next to Tatami
  with `LICENSE.txt`; `engine/tools/third_party_notices.py` writes it from what was actually
  bundled and stops the build on a licence that isn't allowed. Apart, after them, it names what
  Tatami downloads (ffmpeg, LGPL 3.0 or later), whose licence file stays beside it.
- **Every download is listed in the installer.** No one installs anything by hand. What isn't
  inside the installer (WebView2 on a PC without it, ffmpeg, dovi_tool and hdr10plus_tool) goes in
  one manifest, `engine/src/tatami/downloads.json`: what it's for, version, size, licence, source
  and checksum (and a licence the archive doesn't hold, fetched beside it from its source). The
  installer's first page lists it (`scripts/installer-notes.mjs`), Setup downloads Tatami's part
  of it in one click (`engine/src/tatami/tools.py`), a PC set up before fetches what an update
  added as the engine starts, and Tatami downloads nothing that isn't on it.
- Per-user install (no admin) into `%LOCALAPPDATA%\Programs\Tatami`, apart from the data.
- The update-signing key is `%USERPROFILE%\.tauri\tatami-updater.key` (no password, made
  2026-12-22) and the `TAURI_SIGNING_PRIVATE_KEY` repo secret. Lose it and installed copies can't
  update.
- Not code-signed (Windows SmartScreen warns once on first install); fine for a personal tool.

**The owner's PC**
- GTX 1660 Super 6 GB (Turing: NVENC HEVC 10-bit, no AV1 encode or decode), i5-9600K (6 cores),
  24 GB RAM, about 1.7 TB free on D: and F: (2026-12-22; on 2026-12-31 its drives were B:, C:, M:
  and N:, so a drive's letter is never to be relied on). Graphics driver 621.47 (fine as it is;
  never install drivers). No ffmpeg installed: Tatami fetches its own. GitHub CLI signed in as
  frankgrobbelaar.
- Its Windows SDK registry entry points at the wrong folder, so the user variable `RC` names
  rc.exe for Rust builds (see docs/development.md, "Troubleshooting").

## What's next

1. The themes: done (Sumi, Igusa and Heri as tokens with their fonts, corners and touches, Sumi
   the default, the Theme choice in Settings › General, the window opening in it; the mark, the
   downloads page in Sumi, the README's tour of the designed screens and the canvas's snapshot in
   `docs/design/`). Every screen from here is built to the canvas in them.
2. Tatami 0.1.0: done (Setup's PC check, Shrink, the VMAF search, the shrink in pieces and every
   check, replacing or saving to a new folder with quarantine and Put back, Jobs with the
   timeline, and Settings for what's PC-wide), released 2026-12-22.
3. Tatami 0.2.0 (the owner, 2026-12-22: "it does not have to be 1.0.0 but a minor release"):
   Settings › Your data's Finished jobs (kept forever, 90, 30 or 7 days, and Clear), with what
   forgotten jobs saved still in Saved so far; ffmpeg in the third-party notices as downloaded,
   its licence (LGPL 3.0 or later: BtbN builds with version 3) kept beside it; the README's
   pictures from the app's own screens; Jobs' Next and Done at the same width; times reckoned
   from the owner's first real job (480p episodes: smaller pictures gain only the square root of
   their pixels on the card, the time left trusts a job's first few videos, and every stretch of
   work on a video counts, a pause's or a night's too); why the finish moved and last night's
   score; a finished video's card opening at its worst moment; Shrink reading a video again once
   a job shrinks it or puts it back.
4. Tatami 0.3.0 (the owner, 2026-12-23: "Do all of this now"), from the owner's first real job:
   the check's whole decode taking each frame at its own time (at a rounded 30 a second it had
   refused 11 of 66 good episodes); a copy that falls short made again as much better as its check
   says, not a notch (6 fell short twice); listing a video's frames counted in shrinking; a video
   a shade over 30 frames a second timed with those at 30; the estimates tested against that job.
   Only these languages: keeping only the languages chosen, with Whisper naming the sound tracks
   that don't say theirs (Decisions › Only these languages; drawn after building in
   [docs/design/languages.html](docs/design/languages.html)). And Dolby Vision and HDR10+ kept
   (Decisions › Dolby Vision and HDR10+): their extra layer taken out of the original and put
   back into every frame of the copy by dovi_tool and hdr10plus_tool, fetched with ffmpeg; the
   picture timed by Tatami's own Matroska writer; checked frame by frame; a MOV's Dolby Vision,
   AV1 copies and a full enhancement layer left alone; and the tools Setup fetches that aren't
   here fetched as the engine starts. Released 2026-12-23.
5. Tatami 0.4.0 (the owner, 2026-12-25): Jobs' Next across the page and Done under it, jobs moved
   in line by their handles, Run now in place of the job running with Swap back, and a cancelled
   job's sizes as they came out (Decisions › Next and Done). Released 2026-12-25.
6. Tatami 0.5.0 (the owner, 2026-12-30, away for the night): how videos are picked up
   (Decisions › How videos are picked up): jobs in line following their folders, a video in one
   job at a time, moved and renamed videos known, how a shrink ended remembered; and what a
   review of the whole app found: times learnt from all the time a video took, the card's
   decoding of old formats, an original changed while its copy was made, the clear-out and
   drives that aren't connected, Put back with a file held open, dragging jobs in the window,
   and the smaller faults in CHANGELOG.md. Released 2026-12-30. What the review found that's
   still open is listed under it.
7. Tatami 0.5.1: the work nothing will carry on from cleared out daily (the pieces of videos
   moved away part way, or that failed), and a size that rounds to a thousand written in the
   unit above. Released 2026-12-30.
8. Tatami 0.5.2: a folder added that's missing from its drive waited for as a drive that isn't
   connected is ("Folder not found"; Decisions › How videos are picked up), and the videos on a
   drive that isn't connected no longer dropped as an update reads them again. Released
   2026-12-31.
9. Tatami 0.5.3: a finished video's card says an original is still kept while its drive isn't
   connected (it had said deleted). Released 2026-12-31.
10. Tatami 0.6.0 (the owner, 2026-12-31: "Do the 3. Also I want to add the ability to end a job
    after the current file", the 3 being what 0.5.0's review left as theirs to ask for): End after
    this video, and Start now on a job waiting for its night (Decisions › The job now's controls);
    each copy tried before the work, so what it couldn't keep is known at once (Decisions › What
    a copy couldn't keep); a drive known by its volume, whatever its letter (Decisions › A letter
    isn't a drive); and Shrink saying why a video is left alone, and that a drive isn't connected,
    on a line of their own. Drawn after building in
    [docs/design/controls.html](docs/design/controls.html) and
    [docs/design/shrink-says.html](docs/design/shrink-says.html). Released 2026-12-31.

**Still open from that review** (each seen in the code or measured, none built yet):
- Transport streams fail the look check after two full encodes (the windows' seeking in a TS).
- A swap that fails comes out as Windows' own words and leaves the checked copy behind (its
  work is cleared out a week on); a "Save to a new folder" target that's already there isn't seen
  up front.
- A video that doesn't start on a keyframe gets past the frame-count guard; a `#` in a path when
  the work folder sits beside the video.
- The check doesn't notice hidden MKV chapters or IETF language tags lost in a copy.
- After a restore from backup, originals quarantined since the backup are never cleared out (the
  restored records don't know of them).
- The nights' rows after the PC's clock changes its offset (a time zone, daylight saving).
- The nights' hours: when the night starts as it ends (the whole day), its row shows 25 labels,
  two the same.
- The shell's commands that wait on Windows are synchronous (a slow one holds the window); the
  window may open off-screen on a small display (`preventOverflow`, unverified).

Build each screen to its board in [docs/design/](docs/design/), with its empty, error and recovery
states.

## Guides and docs

- **Area guides.** [AGENTS.md](AGENTS.md) is the entry for any coding agent, and each area has its
  own: [engine/AGENTS.md](engine/AGENTS.md), [app/AGENTS.md](app/AGENTS.md) (the UI),
  [app/src-tauri/AGENTS.md](app/src-tauri/AGENTS.md) (the shell) and [docs/AGENTS.md](docs/AGENTS.md).
  Read the guide for an area before changing it: it says what belongs there, the patterns to copy,
  and what "done" means.
- **Docs.** [docs/README.md](docs/README.md) is the map: architecture, development, conventions,
  design, releasing, and one page per tool in [docs/stack/](docs/stack/). Read the stack page before
  changing how a tool is used, and update docs in the same commit as the code they describe.
