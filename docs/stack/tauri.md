# Tauri (the shell)

[Tauri 2](https://v2.tauri.app) turns the web UI into a Windows app: a native window drawn by
WebView2, a small Rust program around it, and the installer and updater. Tatami uses Tauri 2.13
with Rust stable (edition 2024).

## Files

| File | What it holds |
| --- | --- |
| `app/src-tauri/src/main.rs` | The app: plugins, state, commands, start and exit |
| `app/src-tauri/src/engine.rs` | Starting, watching and stopping the engine |
| `app/src-tauri/src/updater.rs` | Updates from the GitHub releases |
| `app/src-tauri/src/tray.rs` | The tray icon, starting with Windows, and notifications |
| `app/src-tauri/src/process.rs` | Running console programs without a console window |
| `app/src-tauri/src/look.rs` | The window in the theme and light or dark chosen, and keeping both |
| `app/src-tauri/src/single.rs` | Waiting for a Tatami only just starting (single-instance, below) |
| `app/src-tauri/tauri.conf.json` | Name, version source, window, security policy, bundle, updater address and key |
| `app/src-tauri/tauri.bundle.conf.json` | Extra settings for building the installer (see below) |
| `app/src-tauri/capabilities/default.json` | What the window may ask of the shell |
| `app/src-tauri/windows/hooks.nsh` | Tatami's additions to the installer |
| `app/src-tauri/icons/` | App icons, generated from `tatami.svg` |

## The window

One window, `main`, 1280 × 832 (at least 720 × 560), with `decorations: false`: Tatami draws its own
title bar (`app/src/components/shell/title-bar.tsx`) as the design shows. Elements marked
`data-tauri-drag-region` move the window and maximise it on double-click; the buttons call
`getCurrentWindow().minimize()`, `.toggleMaximize()` and `.close()`. Windows' snap layouts menu
doesn't appear when hovering our maximise button; Win+Z and dragging to the screen's edges still
work.

`dragDropEnabled: false`: Tauri otherwise takes over the web view's dropping (to tell the page of
files dropped on the window, which Tatami doesn't use), and on Windows that stops HTML5 drag and
drop inside the page altogether, as Tauri's own configuration reference says. Jobs' handles move
a job in line by exactly that, so 0.4.0's dragging worked in the tests and never in the window.
Anything dragged inside the page needs this left off.

The theme, and light or dark (`look.rs`): the shell makes the window itself at start
(`"create": false` in the config, then `WebviewWindowBuilder::from_config`), in what the owner
chose in Settings > General.

- **Light or dark**: none of its own to follow Windows, or always light or always dark. WebView2
  takes the window's theme as the page's `prefers-color-scheme`, so the page is light or dark from
  its first frame, and its colours change with it (`light-dark()` in `tokens.css`).
- **The theme** (Sumi, Igusa or Heri): the window's `initialization_script`, which runs before
  the page in every load, is the theme kept (`window.__TATAMI_THEME__ = "igusa";`) and the page's
  own script, `app/src/lib/theme-script.js`, which `look.rs` embeds as it is. The script puts the
  theme on `<html>` as `data-theme` before the first frame, waiting for `<html>` when it runs before
  there is one; on a reload it takes the newest theme chosen in the session instead. Its tests run
  it in `theme.test.ts`.
- **The window's own colour** under the page, seen before it draws, is the theme's ground, light or
  dark: set as the window is made, when the theme changes, and when light or dark does
  (`ThemeChanged`). `tauri.conf.json`'s `backgroundColor` is Sumi's dark ground.

A choice is shown first and kept after (`show_then_keep`): one the window doesn't take isn't
kept, and one that can't be kept comes off the window again. The UI reads and sets them with the
`look` and `set_look` commands (`app/src/lib/look.ts`) and `theme` and `set_theme`
(`app/src/lib/theme.ts`, which puts a new theme on the page itself, fading in as one).

## Commands and events

The UI calls the shell through these commands and listens to two events:

| Name | Kind | Does |
| --- | --- | --- |
| `engine_status` | command | The engine's status now: `starting`, `ready` (with address and token) or `failed` |
| `restart_engine` | command | Start again after a failure |
| `prepare_update` | command | Check for an update and download it; returns its version or nothing |
| `install_update` | command | Stop the engine, run the installer, let it reopen Tatami |
| `open_downloads_page` | command | Open the downloads page in the browser |
| `pick_folder`, `pick_export` | command | Windows' folder picker, or its file picker for an export; nothing when cancelled |
| `open_folder`, `show_in_folder` | command | Open a folder in Explorer, or show a file there, selected |
| `start_with_windows`, `set_start_with_windows` | command | Whether Tatami starts with Windows, in the tray |
| `keep_in_tray`, `set_keep_in_tray` | command | Whether closing the window keeps Tatami running in the tray |
| `look`, `set_look` | command | Light or dark: `windows` (as Windows is), `light` or `dark` |
| `theme`, `set_theme` | command | The theme: `sumi` (the default), `igusa` or `heri` |
| `engine-status` | event | Sent whenever the engine's status changes |
| `notice` | event | What the engine tells of, while the window is open |

A new command is a `#[tauri::command]` function, listed in `generate_handler!` in `main.rs`, with
its types mirrored in `app/src/lib/`. Commands return `Result<T, String>`; the string is shown to
the person, so write it as a sentence.

## Security

- **Capabilities** (`capabilities/default.json`): the window gets `core:default` plus the title bar
  permissions (minimise, maximise, close, dragging). Add a permission only for a feature that needs
  it, and say why in the description.
- **Content security policy** (`app.security.csp`): scripts and styles from the app only,
  connections to the app, Tauri's IPC and the engine on `http://127.0.0.1:*`, images also from the
  engine (for the frames to come).
- The installed window's origin is `http://tauri.localhost`; in development it is
  `http://localhost:1420`. The engine allows exactly these two (see [fastapi.md](fastapi.md)).

## Plugins

- **single-instance**: opening Tatami again focuses the open window, because two copies would share
  one database. The plugin has a gap, found in Mado: a second start that finds the first's lock
  (`<identifier>-sim`) before the first has made its message window (`<identifier>-sic`) carries
  on as a second copy. So `main.rs` first waits for that window whenever the lock is taken,
  looking every 10 ms for two seconds at most (`single::wait_for_first`, as Mado's
  `opened::wait_for_first`), then lets the plugin hand over to it. The plugin (2.5.5) waits a
  second of its own; the wait before it covers a first Tatami slower to start than that.
- **updater**: downloads and verifies updates. Configured under `plugins.updater`: the address of
  the newest release's `latest.json`, the public key, and passive install mode. Tatami drives it
  from Rust (`updater.rs`), so the window needs no updater permission and the downloaded
  installer waits in the shell until "Restart and update". See [../releasing.md](../releasing.md).
- **dialog**: Windows' folder and file pickers, for "Add folders or files", the folder to save
  to and an export to import. Tatami opens them from Rust too (`dialogs.rs`), so the window needs
  no dialog permission. Each is given Tatami's window as its parent (`set_parent`): it stays in
  front of the window, which waits for its answer, so a picker can't fall behind it or be opened
  twice.
- **opener**: opens web pages in the default browser. Tatami drives it from Rust too (`links.rs`):
  the window asks for a page by name (`open_downloads_page`), so it needs no opener permission and
  can't be steered to any other address. It opens `THIRD-PARTY-NOTICES.txt` from Tatami's own
  folder the same way (`open_notices`, Settings › About), in the PC's text editor; a development
  build has none, and says so.
- **The tray** (Tauri's `tray-icon` feature, `tray.rs`): an icon in the notification area while
  Tatami runs, with Open Tatami and Quit Tatami; a click opens the window.
- **autostart**: "Start with Windows" in Settings > General, which Windows keeps in its own list
  of startup apps (the shell asks it, so the switch is always true to it). Windows starts Tatami
  with `--in-tray`: the window stays hidden (it's created hidden and shown at start otherwise).
  Don't turn it on from a development build: Windows would start that build at sign-in. An update
  opens Tatami again with the arguments the one before had, `--in-tray` too, so "Restart and
  update" leaves a mark beside the shell's choices (`showAfterUpdate` in `window.json`,
  `tray::show_after_update`) and the Tatami that reads it shows its window and takes the mark off.
- **Closing the window** quits Tatami, unless "Keep running when the window closes" is on
  (Settings > General, `keep_in_tray` in `tray.rs`): then it hides the window and Tatami carries on
  in the tray. The shell keeps that choice, the theme, and light or dark, in `window.json` in its
  own folder (`choices.rs`; `%LOCALAPPDATA%\io.github.frankgrobbelaar.tatami`, which uninstalling
  removes with "Delete the application data"). Until the owner chooses, it's whatever "Start with
  Windows" is, as closing was before it had a setting of its own.
- **notification**: Windows notifications for what the engine tells of on its stdout after the
  ready line (`{"event":"notify",...}`: a job done, a job waiting for room), and for an engine
  that can't run (it's then tried again by itself); a click on one opens the window. What the
  engine tells of goes to the window as the `notice` event while it's shown, and to Windows too
  unless the window is the one the owner is working in (`is_focused`): a window left open behind
  others, or on a PC nobody is at, would else keep a night's news to a note gone in seconds. An
  engine that can't run is said by the window itself while it's shown. All from Rust, so the
  window needs no permission for either.

## The engine process

In development the shell runs `uv run --project engine tatami serve --watch-stdin` and points
`TATAMI_DATA_DIR` at `engine/.dev-data`. Installed, it runs `engine\tatami-engine.exe` from the
resource folder. Either way it hides the console window, reads the ready line (waiting on while
the engine says it's still working, giving up on one silent for a minute), keeps the last 40
error lines for the failure screen, notices if the engine stops on its own, and closes its
stdin on exit. See
[../architecture.md](../architecture.md#start-run-stop).

## Installer

`bundle.targets` is `nsis`: one `Tatami_<version>_x64-setup.exe`, installed per user without admin
rights (`installMode: currentUser`). Publisher: Tatami. WebView2 is downloaded by the installer if a
PC lacks it (Windows 11 always has it).

`tauri.bundle.conf.json` is merged in only by `pnpm build:installer`. It builds the engine, the UI
and the third-party notices first; adds `engine/dist/tatami-engine/` as the `engine/` resource
folder, with `LICENSE.txt` and `THIRD-PARTY-NOTICES.txt` beside Tatami; and turns on
`createUpdaterArtifacts` (the `.sig` file). Keeping these out of the main config means
`pnpm tauri dev` and `cargo clippy` work without a PyInstaller build or the signing key.

`windows/hooks.nsh` is included by Tauri's NSIS template:

- `TatamiUseProgramsFolder` (run as the installer's window opens) changes the default folder from
  `%LOCALAPPDATA%\Tatami`, which is the data folder, to `%LOCALAPPDATA%\Programs\Tatami`.
- `NSIS_HOOK_PREUNINSTALL` offers the export and stops if it fails.
- `NSIS_HOOK_POSTUNINSTALL` deletes the data folder (`%LOCALAPPDATA%\Tatami`) only if "Delete the
  application data" was ticked.
- `NSIS_HOOK_PREINSTALL` and `NSIS_HOOK_POSTINSTALL` replace the engine whole. NSIS copies a new
  version's files over the old ones and leaves the ones it doesn't have, so Python found both
  versions of whatever changed (updated to 0.2.0, the engine still said 0.1.0, from the old
  version's `tatami-0.1.0.dist-info` beside the new one's). Before copying, the old `engine` folder
  becomes `engine-old`; after, `engine-old` goes, with a few tries while an engine that's only
  just stopped lets go of its files. `.onInstFailed` puts it back if the install stops between.
  Windows lets a running program's folder be renamed, so a running engine is set aside too; the
  files it holds stay in `engine-old` until the next install or the uninstall.

Hooks can use the template's variables (`$UpdateMode`, `$PassiveMode`,
`$DeleteAppDataCheckboxState`). After a Tauri upgrade, build an installer and test an install, an
update and an uninstall. The pre-install hook runs before the template checks whether Tatami is
open, and nothing runs between that check and the copying. `windows/hooks-test.ps1` checks the
engine's replacement on a scratch folder in `target/` (an update, a first install, a stopped
install, a running engine), with the NSIS that `pnpm build:installer` downloads: run it after
changing `hooks.nsh` or upgrading Tauri.

## Commands you'll use

```powershell
cd app
pnpm tauri dev                      # run Tatami
pnpm tauri icon src-tauri/icons/tatami.svg   # regenerate icons (then delete the non-Windows ones)
pnpm build:installer                # build the installer (needs the signing key)
cd src-tauri; cargo clippy --all-targets -- -D warnings; cargo test
```

## Upgrading

Keep `@tauri-apps/cli` and `@tauri-apps/api` (npm) and `tauri`, `tauri-build` and the plugins
(Cargo) on the same minor version. Read the [release notes](https://v2.tauri.app/release/) for
config changes, rebuild the installer, and test install, update and uninstall.
