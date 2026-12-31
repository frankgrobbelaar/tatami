# Tatami docs

Short pages, one subject each. Start with the architecture, then the page for what you're touching.
Coding agents start at [AGENTS.md](../AGENTS.md); each area (`engine/`, `app/`, `app/src-tauri/`,
`docs/`) has its own `AGENTS.md` with the direction for working there.

| Page | What it covers |
| --- | --- |
| [architecture.md](architecture.md) | The three parts (shell, UI, engine), how they talk, where data lives |
| [development.md](development.md) | Setting up this PC, running Tatami, checks, updating dependencies |
| [conventions.md](conventions.md) | How we write code: Python, TypeScript, Rust, tests, commits |
| [design.md](design.md) | UI and UX rules, Tatami's look and its tokens, patterns |
| [stack/shrinking.md](stack/shrinking.md) | How one video is shrunk: the copy tried first, the quality search, the pieces, the checks, the swap, and what was measured |
| [stack/jobs.md](stack/jobs.md) | Shrink and Jobs in the engine: the folders added, a drive known by its volume, the ticks, the plan, the queue and what can be asked of it, and the times and how they're learnt |
| [stack/whisper.md](stack/whisper.md) | Whisper naming sound tracks that don't say their language, for Only these languages |
| [stack/dolby-vision.md](stack/dolby-vision.md) | Keeping a Dolby Vision or HDR10+ video's extra layer in its copy, frame by frame |
| [releasing.md](releasing.md) | Versions, the installer, updates, third-party notices, the signing key |
| [design/](design/) | Every screen from the design canvas, as pages you can open |
| [readme/](readme/) | The README's pictures: Tatami's own screens, in Sumi, with made-up videos, taken by `scripts/readme-pictures.mjs` |

## The stack

Every tool Tatami uses, its version on 2026-12-22, and the page that explains how Tatami uses it.

| Tool | Version | Job | Page |
| --- | --- | --- | --- |
| Tauri | 2.13 | Desktop shell, window, installer, updater | [tauri.md](stack/tauri.md) |
| Rust | stable 1.99, edition 2024 | The shell's language | [tauri.md](stack/tauri.md) |
| React | 19.3 | UI components | [react.md](stack/react.md) |
| TypeScript | 7.1 | Typed UI code (the native compiler) | [react.md](stack/react.md) |
| Vite | 8.4 | Dev server and bundler for the UI | [react.md](stack/react.md) |
| React Router | 8.5 | Navigation between sections | [react.md](stack/react.md) |
| TanStack Query | 5.108 | Fetching and caching engine data | [react.md](stack/react.md) |
| Biome | 2.6 | Lint and format for the UI | [react.md](stack/react.md) |
| Tailwind CSS | 4.3 | Styling, fed by the design tokens | [tailwind.md](stack/tailwind.md) |
| shadcn/ui, Radix | shadcn 4.21, radix-ui 1.9 | Accessible component starting points | [tailwind.md](stack/tailwind.md) |
| Lucide | 1.94 | Icons | [tailwind.md](stack/tailwind.md) |
| Fontsource | 5.3 | The themes' fonts (Hanken Grotesk, Fragment Mono, DM Sans, DM Mono, Red Hat), bundled for offline use | [tailwind.md](stack/tailwind.md) |
| Python | 3.14 | The engine's language | [python.md](stack/python.md) |
| uv | 0.13 | Python, packages, lockfile, running tools | [python.md](stack/python.md) |
| Ruff, Pyright | 0.17, 1.1.414 | Python lint, format and strict types | [python.md](stack/python.md) |
| FastAPI, Uvicorn, Pydantic | 0.168, 0.58, 2.14 | The engine's local API | [fastapi.md](stack/fastapi.md) |
| Typer | 0.29 | The engine's command line | [fastapi.md](stack/fastapi.md) |
| SQLite | bundled with Python | Tatami's one database file | [sqlite.md](stack/sqlite.md) |
| ffmpeg | 9.1 (downloaded on first run) | Reads, shrinks and checks the videos (with SVT-AV1 and VMAF inside) | [ffmpeg.md](stack/ffmpeg.md) |
| VMAF | inside ffmpeg (libvmaf) | Measures how close a copy looks to its original: the quality search and the check | [shrinking.md](stack/shrinking.md) |
| Whisper small | onnx-community fp16 36050c4 (downloaded when asked) | Names the language of sound tracks that don't say theirs, for Only these languages | [whisper.md](stack/whisper.md) |
| ONNX Runtime, NumPy | 1.24 (DirectML), 2.5 | Run Whisper on the graphics card or the processor | [whisper.md](stack/whisper.md) |
| dovi_tool, hdr10plus_tool | 2.3.4, 1.7.2 (downloaded with ffmpeg) | Carry a Dolby Vision or HDR10+ video's extra layer into its copy | [dolby-vision.md](stack/dolby-vision.md) |
| PyInstaller | 6.22 | Bundles the engine with its own Python | [pyinstaller.md](stack/pyinstaller.md) |
| Vitest, Testing Library, pytest | 5.1, 16.3, 9.2 | Tests | [testing.md](stack/testing.md) |
| GitHub Actions | | CI and releases | [github-actions.md](stack/github-actions.md) |
| NSIS | via Tauri | The Windows installer | [tauri.md](stack/tauri.md#installer) |

Tools still to come get a page when they're first used.
