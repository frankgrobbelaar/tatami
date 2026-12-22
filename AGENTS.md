# Tatami: guide for coding agents

Tatami is a personal, single-user Windows app that makes one person's videos smaller without
changing what they see and hear: a Tauri shell, a React UI and a Python engine. The code is public
under the MIT licence; the repo takes no contributions.
This file and the `AGENTS.md` in each area tell any coding agent how to work here.

**Read [CLAUDE.md](CLAUDE.md) first.** It holds the ground rules and every decision made so far,
and it is written for every agent, not only Claude.

## Area guides

Read the guide for the area you are about to change. It says what belongs there, the patterns to
copy, and what "done" means.

| Working in | Guide |
| --- | --- |
| `engine/` (Python: core logic, API, CLI, database) | [engine/AGENTS.md](engine/AGENTS.md) |
| `app/src/` (React UI) | [app/AGENTS.md](app/AGENTS.md) |
| `app/src-tauri/` (Rust shell, installer, updates) | [app/src-tauri/AGENTS.md](app/src-tauri/AGENTS.md) |
| `docs/` | [docs/AGENTS.md](docs/AGENTS.md) |

## The rules that matter most

1. **One branch.** Work on `main`; commit and push once every check passes. No PRs, and no branch
   ever pushed: a piece built beside another may use a worktree on a local branch, landing on
   `main` by rebase and `git push origin HEAD:main` (CLAUDE.md, Ground rules). Tagging a release
   is the owner's call, except while Tatami 1.0 is built: then Claude releases each tested piece
   as a minor version (CLAUDE.md, Delivery).
2. **The look is the owner's.** Build screens to their boards in `docs/design/` with the tokens in
   `app/src/styles/tokens.css`: three themes, Sumi the default, each in dark and light, so every
   screen is checked in all six. Never add or change a colour, size or font unasked.
3. **Motion is smooth and clean** (the owner, 2026-12-22: "Remember nice clean smooth motions is
   important as well"): the times and the one curve in [docs/design.md](docs/design.md#motion),
   only transform and opacity, progress that glides to each figure and never runs ahead, and no
   motion with Windows' animation effects off.
4. **No video changes without the owner's say.** Tatami shrinks only the videos the owner ticked,
   to the place they chose: a new folder leaves the originals as they are, and an original is
   replaced only once its copy has passed every check, going to quarantine (or deleted, if the
   owner chose that). Every change is logged, and put back while the original is kept.
5. **Small things are designed.** Every screen has loading, empty and error states, and every
   message names the problem, says what Tatami did and offers the next step.
6. **The core stays pure, the shell stays thin.** Video logic (plans, estimates, checks) is pure
   Python in `engine/src/tatami/core`; the Rust shell only handles the window, the engine process
   and updates.
7. **Contracts change on both sides at once.** The engine API (`engine/openapi.json` ↔
   `app/src/lib/engine.tsx`) and the shell handshake (`engine.rs` ↔ `test_cli.py`).
8. **Test first.** New behaviour and every bug fix start with a failing test.
9. **Latest stable versions** of every package, tool and AI model, wherever possible. Look for a
   newer release whenever you add or touch one, and run the update routine in
   [docs/development.md](docs/development.md) every couple of weeks. A model or a downloaded tool
   moves to its newest release once it measures at least as good, and fast enough, on the owner's
   PC; if it doesn't, the one in use stays and its page in `docs/stack/` says why. It never raises
   what a PC needs to run Tatami: a heavier model comes as a choice beside the lighter one (as Best
   beside Fast), and every part says what it needs on the PC it runs on. A page in `docs/stack/`
   for every tool and model.
10. **Docs move with code**, in the same commit. Decisions go in CLAUDE.md.
11. **No personal details.** No email addresses, no employer or company behind Tatami, and no
    personal details beyond the owner's name, anywhere: files, test data, commit messages. The
    publisher is "Tatami"; commits carry only the owner's GitHub no-reply address, and Claude's
    co-author line has no address.
12. **Only ship what Tatami may share.** A new dependency's licence must be on the allowed list in
    `engine/tools/third_party_notices.py`; adapted code keeps its notice; no films, recordings,
    artwork or other media in the repo: test videos are made by code (ffmpeg's test sources).
    Tests, examples and pictures use made-up names only (`Concert 2018.mkv`, `D:\Videos\Holidays`),
    never a real film, series or person.
13. **Changelog and versions.** A change the owner would notice adds one plain sentence under
    "Unreleased" in `CHANGELOG.md`, in the same commit. Versions are semantic and only
    `scripts/release.mjs` changes them; every release must be newer than the last, so installed
    copies update. See [docs/releasing.md](docs/releasing.md).

When the owner is scoping ("is it possible…"), answer in the conversation; don't build.

## Checks

Every change passes these before it is committed (each line from the repo root):

```powershell
cd engine; uv run ruff format --check; uv run ruff check; uv run pyright; uv run pytest
cd app; pnpm check; pnpm build
cd app/src-tauri; cargo fmt --check; cargo clippy --all-targets -- -D warnings; cargo test
node --test "scripts/*.test.mjs"
```

Run the app with `cd app; pnpm tauri dev` and look at what you changed. Setup and troubleshooting
are in [docs/development.md](docs/development.md).

## Done means

- The change works in the running app, and its states (loading, empty, error) are there, in all
  six combinations (each theme, dark and light), from the keyboard, and with Windows' animation
  effects on and off.
- Tests cover the new behaviour; all checks above are green; CI is green after the push.
- Contracts, docs and CLAUDE.md are updated in the same commit.
- Nothing was left as a known fault: fix what you find, or say clearly why it can't be fixed now.
