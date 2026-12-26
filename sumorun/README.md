# SumoServe

SumoServe runs Qwen4-35B-A3B on your own PC, with up to 1M tokens of context, and serves it to Sumo and any
OpenAI- or Anthropic-compatible app on `http://127.0.0.1:8790/v1`. It compresses the context with TurboQuant.
License: PolyForm Shield 1.0.0 for SumoServe's own parts (`../LICENSE.md`); SumoServe is source-available, not open source.

## Directory structure

| Folder | Contents |
|---|---|
| `app/sumorun/` | The host the app runs: first-start setup, settings, run config, server supervisor, tray, single instance |
| `app/sumorun/system/` | What Windows, macOS and Linux do differently: one instance, start at sign-in, folder window, installing an update |
| `app/sumorun_main.py` | What the launcher runs |
| `launcher/` | The program a person opens: a small C program that starts the bundled Python (`launcher.c` on Windows, `launcher_posix.c` on macOS and Linux) |
| `assets/` | `make_icons.py` makes the icon set from `logo-source.png` |
| `scripts/` | Windows: `engine_build.bat` (the engine), `stage.py` (the install folder), `engine_pack.py` (the engine downloads). macOS: `build_mac.sh`, `sign_mac.sh`. All: `release_*.py` (publishing) |
| `installer/` | The Inno Setup script for the Windows installer |
| `../terminal/serve/sumorun_routes.py` | The server's SumoServe routes: state, settings, restart, stop |
| `../terminal/serve/web/sumorun.*` | The page's Monitor, Advanced settings, restart overlay, About |

## Build (Windows, from the repo root)

1. Engine: `sumorun\scripts\engine_build.bat configure`, then `build`, then `vision` (CUDA 13 at `D:\sumo-serve-tools\cuda13`,
   archs 75/86/89/120). Parity tests: `engine_build.bat parity`.
2. Runtime: copy a Python 3.12 install that has the server's packages (here `D:\sumo-serve-tools\python312`) to `build\runtime`, then
   `build\runtime\python.exe -m pip install pystray`.
3. Icons: `python sumorun\assets\make_icons.py sumorun\assets\logo-source.png sumorun\assets\build`.
4. Launcher: `sumorun\launcher\build_launcher.bat` (Visual Studio Build Tools).
5. Stage: `python3 sumorun/scripts/stage.py` makes `build\dist\SumoServe\` and `build\dist\manifest.json`.
6. Engine archives: `python3 sumorun/scripts/engine_pack.py` packs each engine for download, beside the setup.
7. Installer: `sumorun\installer\build.cmd` makes `build\installer\SumoServe-Setup-<version>.exe`.

## Build (macOS, from the repo root)

1. `sumorun/scripts/build_posix.sh mac-arm64` makes `build/mac-arm64/dist/SumoServe.app`: Python, launcher, Metal engine, staging. It builds
   on a Mac with either processor and needs Xcode's command line tools, uv, cmake, ninja and Apple's metal-cpp headers.
2. `sumorun/scripts/sign_mac.sh arm64` signs it and makes the notarized `build/mac-arm64/SumoServe-<version>-arm64.dmg`.

`x64` in place of `arm64` makes the app for an Intel Mac, where the app can be tested; the engine needs an Apple chip.
Engine tests: `python3 engine/metal/tests/test_kv_cpu.py` runs the context memory's kernels on any processor.
`sumorun/tests/micro/install.py` gives such a test copy a small model that runs on the processor (`engine/tests/micro`).

## Build (Linux, on any x64 Linux, from the repo root)

`SUMOSERVE_LINUX_TOOLS=<folder> sumorun/scripts/linux_root.sh sumorun/scripts/build_posix.sh linux-x64` makes
`build/linux-x64/SumoServe-<version>-linux-x64.tar.xz`, with both engines (CUDA 13, and CUDA 12.9 for the GTX 10 series). The compilers and
the small Ubuntu it is built in are fetched once into that folder.

## Release

`build/installer/` holds every package of the release, all made from one commit: the setup and engine archives, and the Mac's and Linux's
package with the `.json` made beside each. `release_files.py` writes the notes, `release_check.py` checks it is online.

## Runtime behavior

- `SumoServe.exe` takes the single-instance lock. If SumoServe already runs, it opens the page in the default browser.
- First start: a setup page on the same port checks the PC, finds or downloads the model files, checks them
  (SHA-256) and prepares them (about a minute). A model chosen in the installer needs no question here. Skip starts
  the server without a model (`--engine none`). Data lives in `%LOCALAPPDATA%\SumoServe`; the model goes to any folder.
- Then the host starts the server hidden, loads the model, and puts an icon in the tray (click: open the page;
  menu: Open, Stop). A setting that needs a restart is applied with "Save and restart server" (the server exits
  with code 75 and the host starts it again with the new run config).
- `SumoServe.exe --background` starts with no page (sign-in start); `--stop` stops a running SumoServe.

## Tests

`SUMORUN_DATA_DIR` (a scratch data folder), `SUMORUN_ENGINE=mock` (a stand-in engine, no GPU) and
`SUMORUN_NO_BROWSER=1` let the whole app run in a test without touching the real install.
