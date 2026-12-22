# Engine: guide for coding agents

The engine is everything Tatami does except draw the window: the local API the UI calls, the
database, its backups, the tools Tatami downloads and the export, and, as Tatami grows, reading
videos, measuring them, shrinking them and checking every copy. Python 3.14, run with uv. Start with
[../AGENTS.md](../AGENTS.md) and [../CLAUDE.md](../CLAUDE.md).

## Where things go

| What | Where |
| --- | --- |
| Rules about videos: what's worth shrinking, plans, quality targets, checks, estimates and times | `src/tatami/core/`, pure functions only (it starts with the first such rule) |
| Reaching the world: files, ffmpeg, the graphics card | modules beside `core/`, one per outside thing, each small and replaceable |
| The API the UI calls | `src/tatami/api/<feature>.py`, one `APIRouter` per feature, included in `api/__init__.py` |
| Shared API pieces | `src/tatami/api/common.py` (`ApiModel`, `Paths`, `Database`, `Toolbox`) |
| The schema | `src/tatami/migrations.py`, append-only |
| What Tatami downloads (ffmpeg, AI models fetched on first use) | `src/tatami/downloads.json`, the list the installer shows; `src/tatami/tools.py` fetches and checks it |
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
- Tatami downloads nothing that isn't in `downloads.json`, and uses a download only when its size and
  SHA-256 match the list.
- Every new package must survive PyInstaller: after adding one, build the engine and run the
  handshake test against the bundle (see [docs/stack/pyinstaller.md](../docs/stack/pyinstaller.md)).
- Add a dependency only for a clear need, at its latest stable version (`uv add`), with a licence
  on the allowed list in `tools/third_party_notices.py`, and give it a page or a section in
  `docs/stack/`. An AI model, too, starts at its newest release that runs well enough on the
  owner's PC, and moves up as newer ones measure as well (see "Updating dependencies" in
  [docs/development.md](../docs/development.md)).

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

Ruff, Pyright and pytest are green; new behaviour has tests; `openapi.json` and the UI's types
match; the export includes any new data; docs are updated. Guides:
[python.md](../docs/stack/python.md), [fastapi.md](../docs/stack/fastapi.md),
[sqlite.md](../docs/stack/sqlite.md), [testing.md](../docs/stack/testing.md).
