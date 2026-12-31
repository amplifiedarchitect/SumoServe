# Copyright Efficiency Solutions LLC. Licensed under the PolyForm Shield License 1.0.0 (see LICENSE.md).
"""Where SumoServe's files are.

Install folder (APP_DIR), read-only after install, on Windows (macOS: SumoServe.app/Contents/Resources, with the app in
Contents/MacOS; macOS and Linux: runtime/bin/, no .exe, and one engine folder):
    SumoServe.exe        the app (starts or opens SumoServe; hosts the tray icon)
    runtime\\           Python (python.exe, sumoserve-server.exe = the server's copy of python.exe)
    app\\sumorun\\      this package
    server\\            the server and its tools (serve\\server.py, families\\, sumoserve_control\\, tools\\, data\\)
    engine\\            sumoserve-engine.exe, sumoserve-vision.exe, the CUDA runtime files
    engine-cuda12\\     the engine for older cards (GTX 10 series, Volta; CUDA 12.9) and its CUDA 12 files
    engine-intel\\      the engine for Intel Arc B-series cards and Intel's runtime files
    engine-amd\\        the engine for AMD Radeon RX 6000, 7000 and 9000 cards and AMD's runtime files
    assets\\            icons
Data folder (DATA_DIR), the user's: settings.json, run\\ (the generated run config), logs\\, and by default models\\
and prepared\\ (the installer can put those elsewhere). SUMORUN_APP_DIR / SUMORUN_DATA_DIR override both (tests).
"""
import json
import os
import sys
import tempfile
import time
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
    if sys.platform == "darwin":
        return Path.home() / "Library" / "Application Support" / "SumoServe"
    if os.name != "nt":
        return Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local" / "share") / "SumoServe"
    base = Path(os.environ.get("LOCALAPPDATA") or str(Path.home() / "AppData" / "Local"))
    new, old = base / "SumoServe", base / "Sumo Run"
    # an install under the old name keeps its folder: its settings hold absolute model paths inside it
    if not new.exists() and old.is_dir():
        return old
    return new


EXE = ".exe" if os.name == "nt" else ""
APP_DIR = _app_dir()
DATA_DIR = _data_dir()
LAUNCHER = APP_DIR.parent / "MacOS" / "SumoServe" if sys.platform == "darwin" else APP_DIR / f"SumoServe{EXE}"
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

PYTHON = RUNTIME / "python.exe" if os.name == "nt" else RUNTIME / "bin" / "python3"
SERVER_EXE = PYTHON.with_name(f"sumoserve-server{EXE}")     # a copy of Python, so Task Manager names the server
ENGINE_EXE = ENGINE_DIR / f"sumoserve-engine{EXE}"
ENGINE12_DIR = APP_DIR / "engine-cuda12"          # older cards (hardware.engine_for)
ENGINE12_EXE = ENGINE12_DIR / f"sumoserve-engine{EXE}"
ENGINE_INTEL_DIR = APP_DIR / "engine-intel"        # Intel Arc B-series cards
ENGINE_INTEL_EXE = ENGINE_INTEL_DIR / f"sumoserve-engine{EXE}"
ENGINE_AMD_DIR = APP_DIR / "engine-amd"            # AMD Radeon RX 6000, 7000 and 9000 cards
ENGINE_AMD_EXE = ENGINE_AMD_DIR / f"sumoserve-engine{EXE}"
VISION_EXE = ENGINE_DIR / f"sumoserve-vision{EXE}"
ICON_ICO = ASSETS / "sumo-run.ico"
TRAY_PNG = ASSETS / "sumo-run-tray.png"


def stopping() -> bool:
    """The SumoServe that runs is on its way out, by its own word."""
    try:
        return json.loads(STATE.read_text(encoding="utf-8")).get("phase") in ("stopping", "stopped")
    except (OSError, ValueError):
        return False


def server_python() -> Path:
    return SERVER_EXE if SERVER_EXE.is_file() else (PYTHON if PYTHON.is_file() else Path(sys.executable))


def ensure_data_dirs() -> None:
    for d in (DATA_DIR, RUN_DIR, LOGS):
        d.mkdir(parents=True, exist_ok=True)


def steady(act, seconds: float = 5.0):
    """act(), tried again for a few seconds: Windows refuses a file that another program has open at that moment."""
    end = time.monotonic() + seconds
    while True:
        try:
            return act()
        except PermissionError:
            if time.monotonic() >= end:
                raise
            time.sleep(0.05)


def put(dest: Path, data: str | bytes) -> None:
    """Write a file whole: a reader sees the old one or the new one, and a write that fails leaves the old one."""
    dest.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=dest.parent, prefix=dest.name + ".", suffix=".tmp")
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(data.encode("utf-8") if isinstance(data, str) else data)
        steady(lambda: os.replace(tmp, dest))
    except BaseException:
        Path(tmp).unlink(missing_ok=True)
        raise
