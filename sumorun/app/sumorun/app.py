# Copyright Efficiency Solutions LLC. Licensed under the PolyForm Shield License 1.0.0 (see LICENSE.md).
"""Opening SumoServe (Start menu, desktop icon): the server not running = start it in the background (no window)
and open the page in the default browser when it answers; already running = open the page. One instance only.

    SumoServe.exe               start or open
    SumoServe.exe --background  start without opening the page (Start with Windows)
    SumoServe.exe --stop        stop a running SumoServe (the uninstaller uses it)
    SumoServe.exe --install-choice download|folder|ask FOLDER PREPARED   the installer's model page (before setup)
    SumoServe.exe --autostart on|off   start with Windows (the installer's task; also in Advanced settings)
"""
import ctypes
import hashlib
import json
import os
import sys
import threading
import time

from . import SERVICE, paths, settings
from .host import Host, health, log

# a test with its own data folder (SUMORUN_DATA_DIR) gets its own names, so it never blocks or stops a real install
_SUFFIX = ("." + hashlib.sha1(str(paths.DATA_DIR).lower().encode()).hexdigest()[:10]
           if paths.TEST else "")
MUTEX = "Local\\SumoServe.Host" + _SUFFIX
STOP_EVENT = "Local\\SumoServe.Stop" + _SUFFIX
ERROR_ALREADY_EXISTS = 183


def _known_port() -> int:
    try:
        st = json.loads(paths.STATE.read_text(encoding="utf-8"))
        if st.get("port") and st.get("phase") not in ("stopped", None):
            return int(st["port"])
    except (OSError, ValueError):
        pass
    return int(settings.load()["values"]["port"])


def _open(port: int) -> None:
    h = Host.__new__(Host)                       # just the page opener, no host state
    h.port, h.opened = port, []
    h.write_state = lambda: None
    Host.open_page(h)


def main(argv=None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    background = "--background" in argv
    k32 = ctypes.windll.kernel32 if os.name == "nt" else None
    try:                                                          # an old-name install's sign-in start, moved to SumoServe
        from . import autostart
        autostart.migrate_legacy()
    except Exception as e:                                        # never keep the app from starting
        log("autostart migration:", e)

    if "--install-choice" in argv:                                # the installer's model page: where the model comes from
        i = argv.index("--install-choice")
        src, folder, prep = (argv[i + 1:i + 4] + ["", "", ""])[:3]
        # a first install only: an update over an unfinished model switch keeps that switch's model source and
        # prepared folder
        info = settings.setup_info()
        if not info.get("done") and not info.get("model") and src in ("download", "folder", "ask"):
            save = {"model_source": None if src == "ask" else src}
            if src == "download" and folder:
                save["model_dir"] = folder
            if src == "folder" and folder:
                save["model_folder"] = folder
            if prep:
                save["prep_dir"] = prep
            settings.save_setup(**save)
            log("installer choice:", src, folder, prep)
        return 0

    if "--autostart" in argv:                                     # the installer's "Start when I sign in" task
        on = (argv[argv.index("--autostart") + 1:] + ["on"])[0] != "off"
        from . import autostart
        settings.save({"start_with_windows": on})
        autostart.apply(on)
        return 0

    if "--stop" in argv:
        ev = k32.OpenEventW(0x0002, False, STOP_EVENT)          # EVENT_MODIFY_STATE
        if ev:
            k32.SetEvent(ev)
            k32.CloseHandle(ev)
            for _ in range(120):                                  # wait until the host is gone
                m = k32.OpenMutexW(0x00100000, False, MUTEX)      # SYNCHRONIZE
                if not m:
                    return 0
                k32.CloseHandle(m)
                time.sleep(0.5)
            return 1
        return 0

    port = _known_port()
    h = health(port)
    if h and h.get("service") == SERVICE:                        # running: open the page
        if not background:
            _open(port)
        return 0

    mutex = k32.CreateMutexW(None, False, MUTEX)
    if k32.GetLastError() == ERROR_ALREADY_EXISTS:              # another start is under way: wait for its page
        for _ in range(360):
            port = _known_port()
            if health(port):
                if not background:
                    _open(port)
                return 0
            time.sleep(0.5)
        return 0

    log("SumoServe starting", "(background)" if background else "")
    stop_event = k32.CreateEventW(None, True, False, STOP_EVENT)
    from .tray import Tray
    host = Host()
    tray = Tray(host)
    host.on_change = tray.refresh

    def watch_stop():
        k32.WaitForSingleObject(stop_event, 0xFFFFFFFF)
        log("stop asked (--stop)")
        tray.stop()

    def started():
        threading.Thread(target=host.run, args=(not background,), daemon=True, name="sumorun-host").start()
        threading.Thread(target=watch_stop, daemon=True, name="sumorun-stop-watch").start()

    try:
        tray.run(started)
    finally:
        if host.phase != "stopped":
            host.stop()
        k32.CloseHandle(stop_event)
        k32.CloseHandle(mutex)
    log("SumoServe ended")
    return 0
