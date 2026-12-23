# Copyright Efficiency Solutions LLC. Licensed under the PolyForm Shield License 1.0.0 (see LICENSE.md).
"""Where SumoServe's files are.

Install folder (APP_DIR), read-only after install:
    SumoServe.exe        the app (starts or opens SumoServe; hosts the tray icon)
    runtime\\           Python (python.exe, sumoserve-server.exe = the server's copy of python.exe)
    app\\sumorun\\      this package
    server\\            the server and its tools (serve\\server.py, families\\, sumoserve_control\\, tools\\, data\\)
    engine\\            sumoserve-engine.exe, sumoserve-vision.exe, the CUDA runtime files
    engine-cuda12\\     the engine for older cards (GTX 10 series, Volta; CUDA 12.9) and its CUDA 12 files
    assets\\            icons
Data folder (DATA_DIR), the user's: settings.json, run\\ (the generated run config), logs\\, and by default models\\
and prepared\\ (the installer can put those elsewhere). SUMORUN_APP_DIR / SUMORUN_DATA_DIR override both (tests).
"""
import os
import sys
from pathlib import Path


#: A test copy: its test gives the host its own data folder (SUMORUN_DATA_DIR); it writes keys Windows never reads at
#: sign-in and takes its own names. The host hands its data folder to the server as SUMORUN_DATA_DIR on every install,
#: so the server knows a test only from SUMORUN_TEST, which the host passes (runcfg).
TEST = (os.environ.get("SUMORUN_TEST") == "1") if os.environ.get("SUMORUN_HOST") == "1" \
    else bool(os.environ.get("SUMORUN_DATA_DIR"))


def _app_dir() -> Path:
    if os.environ.get("SUMORUN_APP_DIR"):
        return Path(os.environ["SUMORUN_APP_DIR"])
    here = Path(__file__).resolve().parent          # <app>\app\sumorun
    return here.parent.parent


def _data_dir() -> Path:
    if os.environ.get("SUMORUN_DATA_DIR"):
        return Path(os.environ["SUMORUN_DATA_DIR"])
    base = Path(os.environ.get("LOCALAPPDATA") or str(Path.home() / "AppData" / "Local"))
    new, old = base / "SumoServe", base / "Sumo Run"
    # an install under the old name keeps its folder: its settings hold absolute model paths inside it
    if not new.exists() and old.is_dir():
        return old
    return new


APP_DIR = _app_dir()
DATA_DIR = _data_dir()
RUNTIME = APP_DIR / "runtime"
INSTALLED_SERVER = APP_DIR / "server"
# the server folder in use: a component's (components.py) or the installed one; the app sets it, the server is told
SERVER_DIR = Path(os.environ["SUMORUN_SERVER_DIR"]) if os.environ.get("SUMORUN_HOST") == "1" and \
    os.environ.get("SUMORUN_SERVER_DIR") else INSTALLED_SERVER
ENGINE_DIR = APP_DIR / "engine"
ASSETS = APP_DIR / "assets"
SETTINGS = DATA_DIR / "settings.json"
RUN_DIR = DATA_DIR / "run"
LOGS = DATA_DIR / "logs"
RUN_CONFIG = RUN_DIR / "engine.json"
STATE = RUN_DIR / "state.json"              # the host's live state (pid, port, phase) for the tray and the page

PYTHON = RUNTIME / "python.exe"
SERVER_EXE = RUNTIME / "sumoserve-server.exe"     # a copy of python.exe, so Task Manager names the server
ENGINE_EXE = ENGINE_DIR / "sumoserve-engine.exe"
ENGINE12_DIR = APP_DIR / "engine-cuda12"          # older cards (hardware.engine_for)
ENGINE12_EXE = ENGINE12_DIR / "sumoserve-engine.exe"
VISION_EXE = ENGINE_DIR / "sumoserve-vision.exe"
ICON_ICO = ASSETS / "sumo-run.ico"
TRAY_PNG = ASSETS / "sumo-run-tray.png"


def server_python() -> Path:
    return SERVER_EXE if SERVER_EXE.is_file() else (PYTHON if PYTHON.is_file() else Path(sys.executable))


def ensure_data_dirs() -> None:
    for d in (DATA_DIR, RUN_DIR, LOGS):
        d.mkdir(parents=True, exist_ok=True)
