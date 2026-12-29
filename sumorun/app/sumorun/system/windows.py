# Copyright Efficiency Solutions LLC. Licensed under the PolyForm Shield License 1.0.0 (see LICENSE.md).
"""Windows' side of system."""
import ctypes
import hashlib
import json
import os
import subprocess
import time
from pathlib import Path

from .. import paths
from . import windows_autostart as autostart
from .windows_folder_dialog import pick as pick_folder
from .windows_tabs import show as show_tab

__all__ = ["CHILD", "COMPUTER", "NAME", "TRAY", "Instance", "autostart", "end_tree", "open_url", "pick_folder", "server_env", "show_tab", "start_update", "store_build"]

NAME, COMPUTER, TRAY = "Windows", "PC", "the notification area"
NO_WINDOW, NEW_GROUP, DETACHED = 0x08000000, 0x00000200, 0x00000008
CHILD = {"creationflags": NO_WINDOW | NEW_GROUP}
ERROR_ALREADY_EXISTS = 183


class Instance:
    """A named mutex is there while SumoServe runs; one named event asks it to stop, another to show its page."""

    def __init__(self):
        # a test with its own data folder (SUMORUN_DATA_DIR) gets its own names, so it never blocks or stops a real install
        suffix = "." + hashlib.sha1(str(paths.DATA_DIR).lower().encode()).hexdigest()[:10] if paths.TEST else ""
        self.mutex_name, self.event_name = "Local\\SumoServe.Host" + suffix, "Local\\SumoServe.Stop" + suffix
        self.page_name = "Local\\SumoServe.Page" + suffix
        self.k32 = ctypes.windll.kernel32
        self.mutex = self.event = self.page = None

    def take(self) -> bool:
        """False when another SumoServe has it."""
        self.mutex = self.k32.CreateMutexW(None, False, self.mutex_name)
        if self.k32.GetLastError() == ERROR_ALREADY_EXISTS:
            self.k32.CloseHandle(self.mutex)                   # kept open, it would look as if that one still ran
            return False
        self.event = self.k32.CreateEventW(None, True, False, self.event_name)
        self.page = self.k32.CreateEventW(None, False, False, self.page_name)
        return True

    def ask_page(self, quiet: bool = False) -> bool:
        """True when the SumoServe that runs, or is starting, was asked to show its page (quiet: it only runs). One that
        is stopping is waited for; False when none runs."""
        for _ in range(240):
            mutex = self.k32.OpenMutexW(0x00100000, False, self.mutex_name)      # SYNCHRONIZE
            if not mutex:
                return False
            self.k32.CloseHandle(mutex)
            event = None if _stopping() else self.k32.OpenEventW(0x0002, False, self.page_name)      # EVENT_MODIFY_STATE
            if event:
                if not quiet:
                    ctypes.windll.user32.AllowSetForegroundWindow(-1)      # the click was ours: that one may come to the front
                    self.k32.SetEvent(event)
                self.k32.CloseHandle(event)
                return True
            time.sleep(0.25)
        return False

    def wait_page(self) -> bool:
        return self.k32.WaitForSingleObject(self.page, 0xFFFFFFFF) == 0

    def wait_stop(self) -> None:
        self.k32.WaitForSingleObject(self.event, 0xFFFFFFFF)

    def release(self) -> None:
        for handle in (self.page, self.event, self.mutex):
            self.k32.CloseHandle(handle)

    def stop_running(self) -> bool:
        """Ask the one that runs to stop and wait until it is gone."""
        event = self.k32.OpenEventW(0x0002, False, self.event_name)          # EVENT_MODIFY_STATE
        if not event:
            return True
        self.k32.SetEvent(event)
        self.k32.CloseHandle(event)
        for _ in range(120):
            mutex = self.k32.OpenMutexW(0x00100000, False, self.mutex_name)  # SYNCHRONIZE
            if not mutex:
                return True
            self.k32.CloseHandle(mutex)
            time.sleep(0.5)
        return False


def _stopping() -> bool:
    try:
        return json.loads(paths.STATE.read_text(encoding="utf-8")).get("phase") in ("stopping", "stopped")
    except (OSError, ValueError):
        return False


def sumo() -> Path | None:
    """The Sumo browser, where its setup and its updates put it."""
    exe = Path(os.environ.get("LOCALAPPDATA") or Path.home() / "AppData" / "Local") / "Sumo" / "Application" / "sumo.exe"
    return exe if exe.is_file() else None


def open_url(url: str) -> None:
    browser = sumo()
    if browser:
        try:
            return os.startfile(browser, "open", url)
        except OSError:                                        # a damaged Sumo: the default browser does it
            pass
    os.startfile(url)


def end_tree(process: subprocess.Popen) -> None:
    subprocess.run(["taskkill", "/T", "/F", "/PID", str(process.pid)], capture_output=True, creationflags=NO_WINDOW)


def server_env() -> dict:
    return {}


def store_build() -> bool:
    """Installed by the Microsoft Store (the process has a package identity)."""
    n = ctypes.c_uint32(0)
    return ctypes.windll.kernel32.GetCurrentPackageFullName(ctypes.byref(n), None) != 15700     # APPMODEL_ERROR_NO_PACKAGE


def start_update(setup: Path) -> subprocess.Popen:
    """The setup, silent, over this install: it stops SumoServe, replaces it and starts it again."""
    return subprocess.Popen(
        [str(setup), "/VERYSILENT", "/SUPPRESSMSGBOXES", "/NORESTART", "/UPDATE=1", f"/DIR={paths.APP_DIR}",
         f"/LOG={paths.LOGS / 'update.log'}"], cwd=setup.parent, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL, creationflags=DETACHED | NEW_GROUP)
