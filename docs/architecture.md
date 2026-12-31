# Architecture

Tatami is three programs that work as one: a thin **shell** that owns the window, a **UI** inside it,
and an **engine** that does the real work. Everything runs on this PC; the only network traffic is
fetching what the installer lists (ffmpeg) and checking for updates.

```mermaid
flowchart LR
    subgraph shell["tatami.exe · Tauri shell (Rust)"]
        ui["UI · React in WebView2"]
    end
    engine["tatami-engine.exe · Python<br/>local API and CLI"]
    data[("%LOCALAPPDATA%\Tatami<br/>tatami.db · backups · logs · tools")]
    videos[["Video folders"]]
    releases[("GitHub releases")]

    shell -- "starts with a token, stops on exit" --> engine
    ui -- "HTTP on 127.0.0.1 + token" --> engine
    engine --> data
    engine -- "reads; shrinks; puts copies in place" --> videos
    shell -- "latest.json, signed installer" --> releases
```

| Part | Where | Does |
| --- | --- | --- |
| Shell | `app/src-tauri` | The window and its title bar, one instance at a time, the engine's lifetime, updates, the tray |
| UI | `app/src` | Every screen. Reads and changes things only through the engine's API |
| Engine | `engine/src/tatami` | Setup's downloads, settings, backups, the export, the database, checking this PC, and shrinking videos |

The shell stays small on purpose: logic that isn't about the window or the process belongs in the
engine, where it is easy to test.

## Start, run, stop

1. The shell starts `tatami serve --watch-stdin` with a fresh random token in `TATAMI_TOKEN`
   (in development: `uv run tatami …` from `engine/`; installed: the bundled `tatami-engine.exe`).
2. The engine listens on `127.0.0.1` on a free port and prints one line:
   `{"event": "ready", "port": 51234}`.
3. The shell sends the UI an `engine-status` event with the address and token.
4. The UI calls the API with `Authorization: Bearer <token>`.
5. On exit the shell closes the engine's stdin and the engine shuts down (the shell ends it after
   3 seconds if it hasn't). If Tatami crashes, Windows closes the pipe anyway, so the engine never
   outlives the window. The engine puts itself in a Windows job that ends every program it starts
   (ffmpeg) when it ends, however it ends.
6. With "Start with Windows" on (Settings › General), Windows starts Tatami at sign-in in the tray.
   With "Keep running when the window closes" on (beside it), closing the window keeps Tatami
   there, so its work and the nightly backup carry on; Quit Tatami in the tray's menu ends it. Off,
   closing the window quits Tatami. After the ready line the engine may print
   `{"event": "notify", "title": …, "body": …, "link": …}` lines, which the shell shows as Windows
   notifications while the window is away, and passes to the window while it's open (the `notice`
   event), where they show as a note at its foot.

If the engine is silent for a minute before its ready line, exits first, or stops on its own later,
the status becomes `failed` with the engine's last error lines, and the UI says so with "Try again"
and "Copy details". While the window is away (Tatami waiting in the tray), a Windows notification
says so once, and the shell tries again by itself after 30 seconds, a minute, 5 minutes, then every
15. Both sides of this handshake are tested: `engine/tests/test_cli.py` and
`app/src-tauri/src/engine.rs`.

## Contracts

| Between | How | Kept honest by |
| --- | --- | --- |
| Shell and engine | `serve` arguments, `TATAMI_TOKEN`, the ready line, stdin | Tests on both sides |
| Shell and UI | Commands `engine_status`, `restart_engine`, `prepare_update`, `install_update`; event `engine-status` | Types mirrored in `app/src/lib/engine.tsx` and `updates.ts` |
| UI and engine | JSON over HTTP, camelCase | `engine/openapi.json` snapshot + test; types in `app/src/lib/engine.tsx` |

Change a contract on both sides in the same commit.

## The engine's API

| Route | For |
| --- | --- |
| `GET /health` | Is the engine up, its version, the data folder, the schema version (0 while the records are damaged) |
| `GET /settings`, `PUT /settings` | The owner's choices: whether Setup is done, and Settings › Shrinking's (card or processor, the night's hours, keeping the PC awake, low priority, the least saving, the originals, the default quality and format), notifications, and how long the jobs' records are kept |
| `GET /pc`, `POST /pc/test` | This PC: its card and processor, each encoder with whether it works, keeps HDR10, its speed and an hour of 1080p's time, which encoder each format uses; testing it again in the background |
| `GET /tools`, `POST /tools/{id}/download` | What Tatami downloads (ffmpeg), its state, and fetching it |
| `GET /backups`, `POST /backups`, `POST /backups/import`, `POST /backups/{name}/restore` | The backups, one made by hand, importing an export, restoring one as the engine starts again |
| `GET /data`, `POST /export` | What the data folder holds, by part, and the export zip |
| `GET /records`, `POST /records/restore`, `POST /records/new` | Records damaged past use, and the two ways back |
| `GET /choices`, `PUT /choices` | Shrink's choices for the next job (replace or a folder, the originals, quality, format, the languages kept), from Settings' defaults; only the choices sent change |
| `GET /sources`, `POST /sources`, `DELETE /sources?path=` | Shrink's From: the folders and files added, with their videos, ticks and what's left alone |
| `GET /tree?path=` | A folder's folders and videos, each with its tick and state |
| `POST /ticks`, `POST /ticks/all`, `POST /ticks/none`, `POST /ticks/worth` | Ticking a folder or video, All, None and Worth it |
| `GET /plan` | The numbers under Shrink, of the ticked videos no job in line holds: size now and after, the work, each drive's room, the finish now or by nights (behind the jobs in line), how many are still being read, how many wait in a job already, and which of the folders aren't there now (`away`) |
| `POST /jobs`, `GET /jobs`, `GET /jobs/{id}` | Making a job of the ticks, the Jobs screen (the job now with its bar, time left and nights, what's next, what's done by day, how many of each job's videos are still being read), a job's videos |
| `POST /jobs/look` | Looking at the folders of the jobs in line again (Jobs asks while it's open): the sources are read again, and each job follows what's found |
| `POST /jobs/{id}/pause`, `/resume`, `/cancel`, `/again` | The actions on a job |
| `POST /jobs/{id}/end-after`, `/keep-going` | Ending the job once the video it's on is done (the video's id, as Jobs shows it), and taking that back |
| `POST /jobs/{id}/move`, `/run-now`, `POST /jobs/swap-back` | A waiting job's place in line, running it in place of the job running (or the job now itself, waiting for its night, started now), and undoing that |
| `GET /jobs/{id}/files/{fid}`, `…/frame?at=&which=`, `POST …/put-back` | A finished video's card, a moment of it before or after, and putting it back |
| `POST /jobs/clear` | Forgetting old jobs' records (the setting `historyDays` does it daily) |

## Shrinking a video

One video at a time goes through `tatami/shrink.py`: read (`probe.py`), its copy tried
(`trial.py`), measured (`search.py`), made in pieces, checked (`verify.py`) and swapped (`swap.py`). The pure parts are in `tatami/core`:
`media.py` (ffprobe's report), `decide.py` (what's left alone), `search.py` (the quality search),
`pieces.py` (the pieces, the join, the mux), `checks.py`, `sizes.py` (the size a copy comes to),
`encode.py` (each encoder's options), `manifest.py` (a shrink's work, written after each piece),
`hardware.py` (the encoder each format uses), `speeds.py` and `progress.py`. `pc_check.py` and
`hardware.py` find what this PC can do; `speeds.py` keeps how fast it does each step;
`preferences.py` reads Settings for the engine; `places.py` says where Tatami's folders go on each
drive; `quarantine.py` clears out originals whose days are up, and `leftovers.py` the work
nothing will carry on from. See [stack/shrinking.md](stack/shrinking.md).

Shrink and Jobs sit around it (`library.py` reads the sources in the background and keeps the
ticks, `drives.py` knows each drive by its volume, so what's recorded of it goes along when it has
another letter, `naming.py` has Whisper name sound tracks that don't say their language when that's
on, `planning.py` measures for the plan, `jobs.py` is the worker, `following.py` keeps the jobs in
line up with their folders; the pure parts are `core/ticks.py`, `core/facts.py`, `core/letters.py`,
`core/keeping.py`, `core/plan.py` and `core/timeline.py`). See [stack/jobs.md](stack/jobs.md).

| Table | Holds |
| --- | --- |
| `videos` | Each video read: path, size, modified time, ffprobe's report, whether `idet` found it interlaced, and why a trial of its copy refused it, with the Tatami that tried (`refused…`) |
| `searches` | Each quality search: video, encoder, quality, the encoder's options, the setting, the size predicted, the worst moment and mean, every probe; and how making the copy from it ended when that left the video alone (`tried…`: why, its words, the size it came to, the Tatami that tried, and when) |
| `swaps` | The journal of every copy put in place, saved elsewhere or put back: its state (moving, deleting, done, cleared, putting back, put back, failed), the paths and the volume of the drive they're on, sizes, keep or delete, and when |
| `sources` | Shrink's From: each folder or file added, in the order added, with the volume of its drive (`volume`: a disk's serial number or a network drive's share; not set till it's known) |
| `read_before` | The videos read before Tatami 0.6.0, till the drive of every folder added is known by them |
| `ticks` | The paths ticked, none under another: a video is ticked when it or a folder above it is |
| `files` | Each video found under the sources: path, folder, size, modified time, its `videos` row, what the tree and the plan need of it (`core/facts.py`, its sound and subtitle tracks with their languages and sizes too) or why it couldn't be read |
| `named` | The language Whisper named for each sound track that doesn't say its own (or that it couldn't tell), with how sure it was, by its `videos` row and track |
| `jobs` | Each job: its title, now or tonight (and when one for tonight was told to run now), its choices, the ticks it was made from and the folders they're under with the volumes of their drives (`sources`), its state and place in line, what it waits for (and last waited for), how long it was paused, the video it's to end after when asked, and when |
| `job_files` | Each job's videos: state, reason, sizes, codecs, the look and where the check found its worst second, length, each step's estimate and what it took, tries, a video held open's times, each stretch of work, its swap, what Only these languages left out of its copy, and when it joined a job already made (`added_at`) |

The settings table holds the owner's choices (`/settings`), and the engine's own: `pc` (what this
PC has and what checking it found) and `speeds` (this PC's measured speeds). Each drive a video is
on gets two hidden folders at its top (or in the video's folder where the top can't be written):
`.tatami-work` (a folder for each video being shrunk) and `.tatami-quarantine\<date>\…`
(originals kept for 7 days). As it starts, the engine finds the drives that have another letter and
settles any swap a crash cut short, before anything else, and `tatami/care.py` runs the daily
clear-out.

## Data

- **The data folder**, `%LOCALAPPDATA%\Tatami`: `tatami.db` (everything Tatami knows), `logs/`
  (`engine.log`, kept 30 days), `tools/` (ffmpeg, and Whisper once naming sound tracks' languages
  is on), `cache/`, and `backups/` (the last 7 nights,
  each checked as it's made, and apart from them the last 7 made by hand, before a restore and
  from an export; none is ever written over). `tatami/care.py` makes tonight's backup from 03:00 (or
  the first chance after). A backup chosen in Settings is restored as the engine starts again,
  before anything opens the database, once it checks out; what Tatami knew till then is backed up
  first, and kept even when it doesn't check out. Development uses `engine/.dev-data`, so it never
  touches the real folder.
- **The database** is SQLite, upgraded in place by migrations (see [stack/sqlite.md](stack/sqlite.md)).
  A database written by a newer Tatami is refused, not damaged. Records damaged past use (a disk
  fault, a power cut mid-write: `tatami/rescue.py`) are found as the engine starts, before anything
  else opens them; the engine then answers only `/records` and `/health`, and the app's window
  shows the way back in place of every page: the newest backup that opens, restored over them, or,
  with none, new records as on Tatami's first day (when the disk couldn't read them, Try again comes
  first). Either way the damaged file is set aside as it is, never deleted, and the app starts the
  engine again.
- **Export**: one zip, readable without Tatami, written to a folder the owner picks in Settings (or
  with `tatami export`). It grows with the schema. Settings imports one too: the database it holds
  is restored like a backup as the engine starts again, and what Tatami knew till then is backed up
  first. An export from a newer Tatami waits for an update.

## Safety on a shared PC

- The engine listens only on `127.0.0.1`, on a port chosen at random.
- Every request needs the launch's token; anything else gets 401.
- Only the app's own pages may call it (CORS), and only when addressed to this PC (Host check).
- The window's content security policy allows the app itself, Tauri's IPC and the local engine.
- The window may call only the core APIs, its title bar buttons and Tatami's own commands
  (`app/src-tauri/capabilities/default.json`).
- An update runs only if its signature matches the public key built into Tatami.

## On an installed PC

| What | Where |
| --- | --- |
| Program | `%LOCALAPPDATA%\Programs\Tatami` (`tatami.exe`, `engine\`, `uninstall.exe`) |
| Data | `%LOCALAPPDATA%\Tatami` |
| WebView2 cache | `%LOCALAPPDATA%\io.github.frankgrobbelaar.tatami` |
| Uninstaller's export | `Documents\Tatami export <date>.zip` |
