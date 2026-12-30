# Copyright Efficiency Solutions LLC. Licensed under the PolyForm Shield License 1.0.0 (see LICENSE.md).
"""What macOS and Linux share."""
import fcntl
import os
import signal
import subprocess
import threading
import time

from .. import paths

CHILD = {"start_new_session": True}
_folder_window = threading.Lock()


class Instance:
    """run/app.lock is locked while SumoServe runs and names its process; SIGTERM asks it to stop."""
    ASKS = (signal.SIGTERM,)

    def __init__(self):
        self.file = None
        self.signals = -1

    def _lock(self) -> bool:
        paths.ensure_data_dirs()
        self.file = open(paths.RUN_DIR / "app.lock", "a+", encoding="ascii")
        try:
            fcntl.flock(self.file, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            return False
        return True

    def take(self) -> bool:
        """False when another SumoServe has it."""
        if not self._lock():
            return False
        self.file.truncate(0)
        # the main thread belongs to the tray and may not run Python for a long time: the signal comes through a pipe
        self.signals, wake = os.pipe()
        os.set_blocking(wake, False)
        for asked in self.ASKS:
            signal.signal(asked, lambda *_: None)
        signal.set_wakeup_fd(wake)
        # a script's background start ignores SIGINT, and so would the server, whose own clean stop is one
        signal.signal(signal.SIGINT, signal.default_int_handler)
        self.file.write(str(os.getpid()))
        self.file.flush()                                        # named last: from here on it can be asked
        return True

    def ask_page(self, quiet: bool = False) -> bool:
        """Not on Linux: there a second start opens the page itself."""
        return False

    def wait_page(self) -> bool:
        return False

    def wait_stop(self) -> None:
        while os.read(self.signals, 1)[0] != signal.SIGTERM:
            pass

    def release(self) -> None:
        self.file.close()

    def stop_running(self) -> bool:
        """Ask the one that runs to stop and wait until it is gone."""
        asked = False
        for _ in range(120):
            if self._lock():
                self.release()
                return True
            if not asked:
                self.file.seek(0)
                os.kill(int(self.file.read()), signal.SIGTERM)
                asked = True
            self.release()
            time.sleep(0.5)
        return False


def end_tree(process: subprocess.Popen) -> None:
    try:
        os.killpg(process.pid, signal.SIGKILL)
    except ProcessLookupError:
        pass


def server_env() -> dict:
    return {}


def store_build() -> bool:
    return False


def folder_window(command: list, cancelled: int = 1) -> str | None:
    """The folder a chooser program prints, None when the person cancels it (it ends with `cancelled`)."""
    if not _folder_window.acquire(blocking=False):
        raise RuntimeError("busy")
    try:
        got = subprocess.run(command, capture_output=True, text=True, stdin=subprocess.DEVNULL)
        if got.returncode not in (0, cancelled):
            raise OSError(got.stderr.strip() or f"the folder window ended with {got.returncode}")
        return got.stdout.rstrip("\n") or None
    finally:
        _folder_window.release()


def nearest_folder(start: str) -> str:
    """The folder a chooser opens in: start, or the closest folder above it that is there."""
    at = os.path.abspath(os.path.expanduser(start.strip() or "~"))
    while not os.path.isdir(at):
        at = os.path.dirname(at)
    return at


def start_script(script: str, *args) -> subprocess.Popen:
    """A shell script that goes on after this app ends; its words go to the update log."""
    with open(paths.LOGS / "update.log", "ab") as log:
        return subprocess.Popen(["/bin/sh", "-c", script, "sumoserve-update", *map(str, args)], cwd="/", stdin=subprocess.DEVNULL,
                                stdout=log, stderr=log, start_new_session=True)
