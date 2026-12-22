# Shell: guide for coding agents

The shell is Tatami's Rust side (Tauri 2): the window, the engine process, single-instance,
updates, and the installer. It is thin on purpose. Anything that isn't about the window, the
process or updating belongs in the engine. Start with [../../AGENTS.md](../../AGENTS.md) and
[../../CLAUDE.md](../../CLAUDE.md).

## Where things go

| What | Where |
| --- | --- |
| App setup: plugins, state, commands, exit | `src/main.rs` |
| Starting, watching and stopping the engine | `src/engine.rs` |
| Updates from the GitHub releases | `src/updater.rs` |
| The tray icon, starting with Windows, notifications | `src/tray.rs` |
| Making the window in its theme, light or dark, and keeping both | `src/look.rs` |
| Waiting for a Tatami only just starting, before single-instance | `src/single.rs` |
| The shell's own choices (`window.json`) | `src/choices.rs` |
| Pages opened in the browser (the downloads page), and the third-party notices in the text editor | `src/links.rs` |
| Windows' dialogs (the folder picker, an export to import) | `src/dialogs.rs` |
| Showing a folder or file in Explorer | `src/explorer.rs` |
| Running console programs without a window | `src/process.rs` |
| Window, security policy, bundle, updater key | `tauri.conf.json` (installer-only extras: `tauri.bundle.conf.json`) |
| What the window may call | `capabilities/default.json` |
| Installer additions | `windows/hooks.nsh` |

## Rules

- **A new command** is a `#[tauri::command]` returning `Result<T, String>` (the string is a sentence
  for the person), registered in `generate_handler!`, with its types mirrored in `app/src/lib/`.
  Unit-test the parts that don't need a window.
- **Least privilege.** Add a permission to `capabilities/default.json` only for a feature that needs
  it. Loosen the content security policy only with a reason in the commit.
- **Never block the main thread.** Waiting and process work go on their own threads or async tasks.
- **Start programs with `process::hidden()`** so no console window flashes.
- **One Tatami at a time.** Two copies would share one database, and two workers the same videos.
  The single-instance plugin hands a second start to the open window, but it has a gap Mado found
  and closed: `main.rs` waits for the first copy's message window (`single::wait_for_first`, see
  [tauri.md](../../docs/stack/tauri.md#plugins)) before the plugin starts. Keep it first in
  `main`.
- **The registry: only Tatami's own keys, under HKCU**, if Tatami ever writes there (a File
  Explorer menu entry, say), as Mado's "Open in Mado" does. Never a file type's default value,
  never `UserChoice`, never another app's key or value: which app opens a video stays the owner's
  choice. Take away only what Tatami wrote, then the keys it left empty. Only an installed Tatami
  writes them (its uninstaller beside it), so a development build never points File Explorer at
  itself. Test the registry code against a root of the test's own, and the uninstaller's half with
  `windows/hooks-test.ps1`.
- **The theme reaches the page before its first frame**: `look.rs` embeds
  `app/src/lib/theme-script.js` in the window's initialization script, so change the two, and
  `Theme` in `look.rs` and `app/src/lib/theme.ts`, together.
- **The engine handshake is a contract**: the ready line, `TATAMI_TOKEN`, stdin closing. Change
  `engine.rs` and `engine/tests/test_cli.py` together.
- **No secrets in the binary.** Updates need no login (the releases are public); the signing key
  never leaves `%USERPROFILE%\.tauri` and the GitHub secret; only the public key is in the config.
- **Installer changes** (`hooks.nsh`, bundle settings): build an installer, then test a fresh
  install, an update over it, and an uninstall, keeping the owner's real data folder out of it
  (launch the test install with `TATAMI_DATA_DIR` set).
- Keep the Rust crates (`tauri`, `tauri-build`, plugins) and the npm packages (`@tauri-apps/*`) on
  the same minor version.

## Commands

```powershell
cargo fmt; cargo clippy --all-targets -- -D warnings; cargo test
cd ..; pnpm tauri dev           # run Tatami
cd ..; pnpm build:installer     # build the installer (signing key in the environment)
```

## Done means

`cargo fmt --check`, Clippy (no warnings) and `cargo test` are green; the app runs; for installer or
updater changes, install, update and uninstall were tried. Guides:
[tauri.md](../../docs/stack/tauri.md), [releasing.md](../../docs/releasing.md).
