# Testing (pytest, Vitest, Testing Library, cargo test)

Each part is tested with its own language's standard tool. All of them run in CI on every push,
and all of them run locally with the commands in [../development.md](../development.md).

| Part | Tool | Where | Run |
| --- | --- | --- | --- |
| Engine | [pytest](https://docs.pytest.org) 9 | `engine/tests/` | `cd engine; uv run pytest` |
| UI | [Vitest](https://vitest.dev) 5 + [Testing Library](https://testing-library.com) | next to the code, `*.test.ts(x)` | `cd app; pnpm test` (or `pnpm test:watch`) |
| Shell | `cargo test` | `#[cfg(test)]` modules in the Rust files | `cd app/src-tauri; cargo test` |

## Engine (pytest)

- Settings live in `pyproject.toml` (`[tool.pytest]`, strict mode).
- `conftest.py` gives each test a fresh data folder (`paths`) and a `client` that calls the API
  the way the app does: on `127.0.0.1`, with the token. Use `with TestClient(...)` so start-up
  (migrations) runs.
- The engine's handshake with the shell (`test_cli.py`) starts a real `tatami serve` process. Point
  `TATAMI_ENGINE_EXE` at a PyInstaller build to run the same test against the bundle.
- `test_openapi.py` compares the API with `engine/openapi.json`. When it fails on purpose, rewrite
  the snapshot (`uv run tatami openapi openapi.json`) and update the UI's types.
- For the core: plain functions in, plain values out, with examples from the designs (made-up
  videos, file names and folders).
- **The real ffmpeg** runs in `tests/media/`, on clips made with ffmpeg's lavfi sources and named
  as made-up videos, through hevc_nvenc and SVT-AV1 where the PC has them. It needs
  `TATAMI_FFMPEG_DIR` set to a folder holding ffmpeg 9.1, and the Dolby Vision and HDR10+ ones
  `TATAMI_DOVI_TOOL_DIR` and `TATAMI_HDR10PLUS_TOOL_DIR` too; without them those tests skip, as on
  CI. No two of its files share anything, so run them side by side, a few to a run: in four runs
  they take about 3 minutes on the owner's PC, for the 8 they'd take one after another. Each is
  also marked `slow` (`-m "not slow"` leaves them out). An autouse fixture in `conftest.py` hides
  every `TATAMI_*_DIR` from the other tests, so setting one never changes what the tools tests see.

### Videos, ffmpeg and the queue in tests

The family's patterns, from Kura's and Mado's tests:

- **No real film or recording, anywhere.** A video a test needs is made by code, with ffmpeg's own
  test sources (`testsrc2` for the picture, `sine` for the sound), a few seconds long.
- **A stand-in ffmpeg** for most tests, as Kura's `tests/fake_ffmpeg.py`: a script that answers
  the commands Tatami's core builds, writes the file asked for, tells its progress the way
  `-progress` does, and, when a test sets an environment variable, fails a step or goes slowly. The
  queue, pausing, cancelling, a drive gone and every small thing are tested with it, in moments.
  The real ffmpeg, on made-up video, tests the commands themselves.
- **The quarantine stays in the test's folder**: a fixture keeps it there, never on a drive's real
  one.
- **Drives are made up**: no test sees this PC's (`no_real_drives`). The `letters` fixture
  (`tests/working.py`'s `Letters`) makes a letter a folder of the test's own, with a volume to know
  it by, so a drive is unplugged, or plugged in under another letter, by renaming a folder.
- **The worker is driven, not waited on**: a test runs it until nothing more can be done now, then
  looks.
- **Another program's hold** is a file the test opens with Python's `open()`: Windows then won't
  let it be moved, as with a player that has it open.
- **Estimates against what happened**: `tests/test_estimates.py` sets what Tatami reckons for a
  recorded run beside what its videos took: the PC check's guess for the job within a quarter, each
  step's within half again, and the time left as the job runs within a third till its last fifth.
  A run is a JSON file in `tests/recorded/` (the PC check's timings, and each video's picture,
  length and step times, names left out); the owner's first real job (2026-12-22) is the first.
  A run added there is checked too.

## UI (Vitest and Testing Library)

- Vitest reuses `vite.config.ts` (the `test` section): jsdom as the browser, `src/test/setup.ts`
  for the jest-dom matchers and cleanup.
- Find things the way a person does: `getByRole("button", { name: "Try again" })`,
  `findByText(...)` for what appears later. Avoid test IDs and implementation details.
- Mock Tauri at the module edge: `vi.mock("@tauri-apps/api/core", ...)` and
  `vi.mock("@tauri-apps/api/event", ...)`; stub `fetch` with `vi.stubGlobal` for engine answers.
  `shrink-page.test.tsx` shows both, with made-up data from `src/test/shrinking.ts`.
- Render with a fresh `QueryClient` (retries off) per test.
- `utils.test.ts` reads `tokens.css` to check `cn()` knows every size and radius; Vitest is told
  to load that one CSS file (`test.css.include`).
- jsdom has no `matchMedia`: a test of motion run from code stubs it (`vi.stubGlobal`) both ways,
  `prefers-reduced-motion` on and off, and checks that nothing moves when it's on.
- A progress bar's test hands it the engine's figures one after another and checks it shows each
  as it comes (`aria-valuenow`), never more than the latest.
- jsdom is held at 31.2.0: see "Updating dependencies" in
  [../development.md](../development.md#updating-dependencies).

## Shell (cargo test)

Test the parts that don't need a window: parsing the engine's ready line, keeping its error lines,
the token. Pass `std::io::Cursor` where the code reads a pipe.

## What to test

- Behaviour a person relies on, and every "small thing" a screen promises (empty, error, recovery).
- Every contract between the parts, from both sides.
- Every bug, with a test that fails before the fix.
- Every small thing a job can meet: a stop, a crash, the night's end, a drive gone, no room, a
  video open in another program, a copy that fails its checks or comes out no smaller.

Not worth testing: styling, and code that only passes values through. Each screen's look in all
six combinations, its keyboard path and its motion are checked by eye in the running app (see
[../development.md](../development.md#common-changes)).
