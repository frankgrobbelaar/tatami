# Engine: guide for coding agents

The engine is everything Tatami does except draw the window: reading videos, measuring them,
shrinking them and checking every copy, the jobs and the drives they're on, the local API the UI
calls, the database, its backups, the tools Tatami downloads and the export. Python 3.14, run with
uv. Start with [../AGENTS.md](../AGENTS.md) and [../CLAUDE.md](../CLAUDE.md).

## Where things go

| What | Where |
| --- | --- |
| Rules about videos: what's worth shrinking, plans, quality targets, checks, estimates and times | `src/tatami/core/`, pure functions only: `media` (what a video holds), `decide` (left alone, and why), `encode` (each encoder's options), `search` (the quality search's steps), `pieces` and `manifest` (shrinking in pieces), `layers` and `matroska` (Dolby Vision and HDR10+ carried over), `checks`, `speeds`, `sizes`, `progress`, `hardware`, `languages` (languages as files name them) and `keeping` (which tracks Only these languages keeps), `letters` (paths on a drive that has another letter now), `whisper` (where Whisper listens and what its answers come to) |
| Reaching the world: files, ffmpeg, the graphics card | modules beside `core/`, one per outside thing, each small and replaceable: `ffmpeg` (running it), `probe`, `trial` (a copy tried before the work), `search`, `shrink` (one video, start to end), `layers` (dovi_tool and hdr10plus_tool), `verify`, `swap` (the journaled swap and put back), `places` (work and quarantine folders), `quarantine` (the clear-out), `drives` (each drive known by its volume, on `system.volumes`), `speeds`, `hardware` and `pc_check` (this PC), `preferences` (the settings the engine reads), `whisper` (the model, on ONNX Runtime) and `naming` (naming sound tracks' languages, in the background and in a job) |
| The API the UI calls | `src/tatami/api/<feature>.py`, one `APIRouter` per feature, included in `api/__init__.py` |
| Shared API pieces | `src/tatami/api/common.py` (`ApiModel`, `Paths`, `Database`, `Toolbox`) |
| The schema | `src/tatami/migrations.py`, append-only |
| What Tatami downloads (ffmpeg with dovi_tool and hdr10plus_tool, AI models fetched on first use) | `src/tatami/downloads.json`, the list the installer shows; `src/tatami/tools.py` fetches and checks it |
| Background care (tonight's backup) | `src/tatami/care.py` |
| Commands | `src/tatami/cli.py` |
| Build tools that run on the engine's Python (the third-party notices) | `tools/`, tested in `tests/` |
| Tests | `tests/test_<module>.py`, and `tests/core/test_<module>.py` for the core; fixtures in `tests/conftest.py` |

## Building a feature

1. **Core first, test first.** Write the pure function with tests built from real examples in
   `docs/design/` (made-up videos only: names like `Concert 2018.mkv`, made by code with ffmpeg's
   test sources).
2. **Wrap it in I/O.** Read what the core needs, call it, store the result. Keep that code thin.
3. **Expose it.** An `ApiModel` response and a route; test through the `client` fixture.
4. **Update the contract.** `uv run tatami openapi openapi.json`, then mirror the types in
   `app/src/lib/engine.tsx`, in the same commit.
5. **Schema change?** Append a migration (never edit a shipped one), test it, and add the new data
   to `export.py`.

## Rules

- `core/` imports nothing that does I/O: no `sqlite3`, `subprocess`, `httpx2`, file reads or
  writes, and nothing from `api/`. It takes values and returns values.
- A video changes only as the owner chose: its smaller copy goes to a new folder, or takes the
  original's place once it has passed every check, the original going to quarantine (or deleted,
  if the owner chose that). Every change is logged so it can be put back while the original is kept.
- Never print to stdout while serving: the shell reads the one ready line and the events after it
  (`tatami/events.py`). Log with `logging`.
- Pyright strict passes without ignores. Data inside the engine is frozen dataclasses; Pydantic
  models live only at the API edge.
- Errors carry a sentence a person can act on, and say what Tatami already did.
- Long jobs (every shrink) report their stage, percentage and time left (from this PC's own
  speeds, as a time on the clock), can pause, and pick up where they stopped after a restart or a
  crash.
- Tatami runs on other people's PCs too: work on the graphics card uses what this PC has, never one
  card by name, and a heavier AI model comes as a choice beside a lighter one, never in its place.
- Tatami downloads nothing that isn't in `downloads.json`, and uses a download only when its size
  and SHA-256 match the list.
- Every new package must survive PyInstaller: after adding one, build the engine and run the
  handshake test against the bundle (see [docs/stack/pyinstaller.md](../docs/stack/pyinstaller.md)).
- Add a dependency only for a clear need, at its latest stable version (`uv add`), with a licence
  on the allowed list in `tools/third_party_notices.py`, and give it a page or a section in
  `docs/stack/`. An AI model, too, starts at its newest release that runs well enough on the
  owner's PC, and moves up as newer ones measure as well (see "Updating dependencies" in
  [docs/development.md](../docs/development.md)).

## Jobs, copies and quarantine

The family's rules for long work on the owner's files, learnt in Kura's queue and Mado's checked
changes, in Tatami's terms. Build Jobs to them.

- **One video at a time**, by one worker. It takes a job in one statement
  (`UPDATE … WHERE id = ? AND state = 'queued'`), so one cancelled as it's chosen never starts.
- **Progress is ffmpeg's**: the frames `-progress` reports, never a timer, with each video's step
  (measuring, shrinking, checking, putting in place) and the job's share weighed by work. The time
  left comes from this PC's speeds for that kind of video. Every video over teaches its speed
  once for each step, from all the time the step took (every stretch, and a copy made again
  after its check), and moves the speed kept part of the way toward it, so the estimates become
  this PC's own; until then they say they're a guess. Each estimate is kept beside what happened.
- **A job follows its folders** till each video's turn (`following.py`): a video found since
  under a folder ticked whole joins, one that's gone or no longer worth shrinking leaves, and one
  read since the job was made gets its estimates. A video waits in one job at a time.
- **Pieces.** A video is shrunk a few minutes at a time, each piece kept as it's done. Pausing,
  stopping and Tatami closing stop ffmpeg at once and lose one piece at most; at the night's end
  the piece being made finishes first. Either way the video carries on from the next piece, first
  in line, and none of them counts as a try. Only a crash does, and a video a crash cut short
  twice is marked as not working, with a sentence, rather than tried for ever.
- **Nights.** A job for tonight starts work only in its hours. While a video is worked on, Windows
  doesn't sleep (`SetThreadExecutionState`), and ffmpeg runs at low priority.
- **Tatami's own files only.** A copy being made is named after its whole original with an ending
  of Tatami's (as Kura names `Ep01.avi.kura-converting`), so two originals sharing a stem never
  share a copy and nothing takes it for a video. Whatever its records say, Tatami deletes only such
  copies of its own, what's in a day's folder of its own quarantine, and, when the owner chose
  "Delete once checked", an original once its copy is checked and in place.
- **Checked, then put in place.** A copy takes its original's place only after every check (its
  length, every stream, a full decode, VMAF), and only when it's smaller. It keeps the original's
  name, extension and dates, and a tag inside marks it done. Just before, the original is checked
  to be as it was read (its size and time): one changed meanwhile is left as it is now, and its
  copy goes.
- **A checked change.** Replacing writes its line first, saying it's `moving`; then the original
  goes into its own drive's quarantine and the copy takes its name, as one; then the records
  follow in one transaction. As the engine starts, a line still `moving` is settled by what's on
  the disk: finished, or the original put back. A clean stop leaves none, so finding one is how
  Tatami knows it was cut short, and it says so.
- **Putting back** checks each file first (its drive there, the original waiting in quarantine, its
  place free) and never goes over a file that has taken that place since. All or none. The records
  are how Tatami finds what's in quarantine, so a video's record is never cleared while its
  original waits there.
- **Deleting for good** happens only by the daily clear-out (after 7 days) and by "Delete once
  checked". Tatami has no emptying of a quarantine by hand; if it gets one, it's asked twice, and
  the ask carries the count it showed, so more waiting there by then deletes nothing (as Kura does
  for a full drive). The clear-out takes only lines that are `done`, so never one still `moving`
  or being put back, deletes only inside a quarantine's day folder, and waits for a drive that
  isn't connected rather than write its originals off.
- **Work left behind** (`leftovers.py`) goes with the day's clear-out once it's a week old and no
  job in line holds its video: only folders in a `.tatami-work` that hold Tatami's manifest. A
  test never looks at a real drive's top (`conftest.py` gives it a folder of its own).
- **Another program has it open.** Ask Windows before the work starts whether the original can be
  moved (its sharing rules), so a film isn't shrunk for hours only to stay as it was. One that's
  open waits while the others go and is tried again once they're done; still open then, it's left
  alone with the reason, and Run again tries it. It's never counted as a try. One opened again by
  the time its copy is ready waits beside the checked copy while the next video goes, and is put
  in place once the program lets go, as in Kura's queue.
- **Room on a drive** is reckoned before a job starts and again before each video: the copy's size
  with a margin, against the free space at the video's own folder (another drive may be mounted
  there). Without room the job pauses itself and says what it needs.
- **A drive that isn't connected**: its videos wait while the others go, and one whose drive goes
  mid-way goes back in line, not counted as a try. Each drive is asked once a round, as an
  unplugged network share can take a while to answer. A folder the owner added that's missing whole
  from its drive is waited for the same way (`library.Reach`), never taken for its videos deleted,
  and nothing is dropped from `files` while its place isn't there.
- **A letter isn't a drive** ([docs/stack/jobs.md](../docs/stack/jobs.md#a-drives-letter)). What's
  kept with a path that must outlive its letter keeps the drive's volume beside it
  (`system.volume_at`): a folder added, a job's own folders, a swap, the folder copies go to. A new
  record like these does too, and `drives.follow` brings it along. Before anything is moved or
  deleted at a path from the records, ask `system.same_drive`: another drive may have its letter.
  Compare and name by `system.on_drive`, never the whole path, what's on the drive itself (work
  folders, manifests). For a job ask by its own folders (`library.sources_of`), never Shrink's list:
  the owner may have taken them off it.
- **Paths change under you**: `drives.follow` rewrites them all at once. What reads a path or the
  choices to write them again does both inside `db.writing` (a transaction from its first read),
  and a screen sends only what was changed (`PUT /choices`): what it shows of the rest may be old.
- **A drive can go at any moment**, in the check too. Before a problem is laid at a video's door
  (left alone, or failed for good), ask whether its drive, or the work's, is still there.
- **The PC check** tries each encoder ffmpeg has on a made-up picture (`testsrc2`), keeps what one
  said when it didn't start (a driver too old, say), and times from ffmpeg's own progress, so
  starting doesn't count. It runs in a process of its own, so a driver that fails takes only that
  process with it, never the engine. While a job has the card, a test only checks: its times would
  be the job's too.
- **Tests** never write to a drive's real quarantine: a fixture keeps it in the test's own folder.
  They drive the worker until nothing more can be done now, and they hold a file open with
  Python's `open()` to have it open in another program, as Windows sees it. They see none of this
  PC's drives (`no_real_drives`): the `letters` fixture makes some up, to unplug, plug in under
  another letter, or put another one in place of.

How Tatami runs ffmpeg is in [docs/stack/ffmpeg.md](../docs/stack/ffmpeg.md#running-it).

## Commands

```powershell
uv sync                                   # set up or update the environment
uv run pytest                             # tests (add -k <words> to pick some)
uv run ruff format; uv run ruff check --fix; uv run pyright
uv run tatami serve --port 8765           # run alone (set TATAMI_TOKEN and TATAMI_DATA_DIR first)
uv run tatami openapi openapi.json        # rewrite the API contract after changing the API
uv run pyinstaller tatami-engine.spec --noconfirm   # build the bundled engine
$env:TATAMI_ENGINE_EXE = "dist/tatami-engine/tatami-engine.exe"; uv run pytest tests/test_cli.py -k announces
```

## Done means

Ruff, Pyright and pytest are green; new behaviour has tests, every small thing a job can meet
among them, and a job's estimates are checked against recorded runs; `openapi.json` and the UI's
types match; the export includes any new data; docs are updated. Guides:
[python.md](../docs/stack/python.md), [fastapi.md](../docs/stack/fastapi.md),
[sqlite.md](../docs/stack/sqlite.md), [testing.md](../docs/stack/testing.md).
