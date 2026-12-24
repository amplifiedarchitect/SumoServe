# SumoServe

SumoServe runs Qwen4-35B-A3B on your own PC, with up to 1M tokens of context, and serves it to Sumo and any
OpenAI- or Anthropic-compatible app on `http://127.0.0.1:8790/v1`. It compresses the context with TurboQuant.
License: PolyForm Shield 1.0.0 for SumoServe's own parts (`../LICENSE.md`); SumoServe is source-available, not open source.

## Directory structure

| Folder | Contents |
|---|---|
| `app/sumorun/` | The host the app runs: first-start setup, settings, run config, server supervisor, tray, single instance |
| `app/sumorun_main.py` | What `SumoServe.exe` runs |
| `launcher/` | `SumoServe.exe`: a small C program that starts the bundled Python with no console window |
| `assets/` | `make_icons.py` makes the icon set from `logo-source.png` |
| `scripts/` | `engine_build.bat` (the engine), `stage.py` (the install folder), `engine_pack.py` (the engine downloads), `release_*.py` (publishing) |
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
8. Release: `release_files.py` writes the notes, `release_publish.py` publishes, `release_check.py` checks it is online.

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
