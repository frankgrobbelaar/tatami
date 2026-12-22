# PyInstaller (bundling the engine)

The installed Tatami can't assume Python is on the PC, so [PyInstaller](https://pyinstaller.org)
bundles the engine with its own Python into a folder: `tatami-engine.exe` plus `_internal/` (the
interpreter, the packages, about 35 MB, 60 files). The installer copies that folder next to
Tatami's window as `engine\`.

A folder ("onedir") rather than a single exe because a single exe unpacks itself into a temporary
folder on every start: slower, and it upsets antivirus tools.

## Files

| File | What it holds |
| --- | --- |
| `engine/tatami-engine.spec` | The recipe: entry point, package metadata, console program, no UPX |
| `engine/src/tatami/__main__.py` | The entry point (also `python -m tatami`) |
| `engine/dist/tatami-engine/` | The output (ignored by git) |

## Building

```powershell
cd engine; uv run pyinstaller tatami-engine.spec --noconfirm
dist\tatami-engine\tatami-engine.exe version
```

`pnpm build:installer` does this first, through `tauri.bundle.conf.json`.

## How the spec works

- `Analysis` starts at `__main__.py` and follows imports; `pathex=["src"]` finds the package.
- `copy_metadata("tatami")` includes the package's metadata, which `tatami.__version__` reads.
- Packages that load modules by name (Uvicorn) are covered by the hooks in
  `pyinstaller-hooks-contrib`, which comes with PyInstaller.
- `console=True`: the engine is a console program (the uninstaller and the CLI read its output);
  the shell starts it with no console window.
- UPX compression is off: it saves little and causes antivirus false alarms.
- `excludes` drops packages that only optional imports reach: setuptools (through `distutils`)
  and pytest (anyio's test runner). The filter after `Analysis` drops the Universal C Runtime
  DLLs, which Windows 10 and 11 have built in; otherwise PyInstaller copies whichever ones it
  finds on PATH (a JDK's, on the owner's PC), and builds would differ between PCs.
- Microsoft's Visual C++ runtime (`vcruntime140.dll` and its kin), which Python needs (and ONNX
  Runtime will) and not every PC has, ships with the engine from Windows' own copy in `System32`,
  which Microsoft's Visual C++ Redistributable installs. Left alone, PyInstaller takes the first copy on PATH (ImageMagick's
  on GitHub's runners, a JDK's on the owner's PC), which could be any version, and the notices
  couldn't say what it is. A PC that builds the engine needs the Redistributable; GitHub's runners
  have it.
- PyInstaller's records of what it bundled (`build/tatami-engine/*.toc`) feed the third-party
  notices (see [../releasing.md](../releasing.md#third-party-notices)).

## When something is missing

If the bundled engine fails with `ModuleNotFoundError` while `uv run tatami` works, PyInstaller
didn't see an import made by name. Add it to `hiddenimports=[...]` in `Analysis`, or collect a
whole package with `collect_submodules("name")`, then rebuild and run
`dist\tatami-engine\tatami-engine.exe serve` with `TATAMI_TOKEN` set to check. Data files a package
reads at run time go in `datas`.

ffmpeg won't go in this bundle: Tatami downloads it on first setup (the "Tools" step in the setup
screen), which keeps the installer and every update smaller. Tatami does its video work through ffmpeg,
so the engine itself stays small.

## Upgrading

`uv lock --upgrade` updates PyInstaller and its hooks. Rebuild, then run the engine's handshake test
against the bundle, as the release workflow does before publishing:

```powershell
cd engine; $env:TATAMI_ENGINE_EXE = "dist\tatami-engine\tatami-engine.exe"; uv run pytest tests/test_cli.py -k announces
```
