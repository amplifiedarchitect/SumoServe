# Copyright Efficiency Solutions LLC. Licensed under the PolyForm Shield License 1.0.0 (see LICENSE.md).
"""Opening SumoServe (Start menu, desktop icon): the server not running = start it in the background (no window)
and open the page; already running = show the page. One instance only, and on Windows and macOS one page: a second start
asks the first one to show it (Host.show_page) and opens nothing itself.

    SumoServe.exe               start or open
    SumoServe.exe --background  start without opening the page (Start with Windows)
    SumoServe.exe --stop        stop a running SumoServe (the uninstaller uses it)
    SumoServe.exe --install-choice download|folder|ask FOLDER PREPARED MODEL   the installer's model page (before setup;
                                "" = SumoServe's own folder, the default model)
    SumoServe.exe --autostart on|off   start with Windows (the installer's task; also in Advanced settings)
"""
import json
import os
import sys
import threading
import time

from . import SERVICE, paths, settings, system
from .host import Host, health, log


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
    h.port, h.opened, h.front = port, [], None
    h.write_state = lambda: None
    Host.open_page(h)


def main(argv=None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    background = "--background" in argv
    if os.name == "nt":
        try:                                                      # an old-name install's sign-in start, moved to SumoServe
            system.autostart.migrate_legacy()
        except Exception as e:                                    # never keep the app from starting
            log("autostart migration:", e)

    if "--install-choice" in argv:                                # the installer's model page: where the model comes from
        i = argv.index("--install-choice")
        src, folder, prep, model = (argv[i + 1:i + 5] + [""] * 4)[:4]
        from . import switch
        if src in ("download", "folder", "ask") and switch.choose(src, folder, model, prep, first=True):
            log("installer choice:", src, folder, prep, model)
        return 0

    if "--autostart" in argv:                                     # the installer's "Start when I sign in" task
        on = (argv[argv.index("--autostart") + 1:] + ["on"])[0] != "off"
        settings.save({"start_with_windows": on})
        system.autostart.apply(on)
        return 0

    if "--stop" in argv:
        return 0 if system.Instance().stop_running() else 1

    instance = system.Instance()
    for _ in range(360):
        if instance.ask_page(background):                        # the one that runs, or is starting, shows its page
            return 0
        port = _known_port()
        if (health(port) or {}).get("service") == SERVICE:       # running, and not to be asked: open the page
            if not background:
                _open(port)
            return 0
        if instance.take():
            break
        time.sleep(0.5)                                          # another start is under way
    else:
        return 0

    log("SumoServe starting", "(background)" if background else "")
    from .tray import Tray
    host = Host()
    tray = Tray(host)
    host.on_change = tray.refresh

    def watch_stop():
        instance.wait_stop()
        log("stop asked (--stop)")
        tray.stop()

    def watch_page():
        while instance.wait_page():
            host.show_page()

    def started():
        host.open_front()
        threading.Thread(target=host.run, args=(not background,), daemon=True, name="sumorun-host").start()
        threading.Thread(target=watch_stop, daemon=True, name="sumorun-stop-watch").start()
        threading.Thread(target=watch_page, daemon=True, name="sumorun-page-watch").start()

    try:
        tray.run(started)
    finally:
        if host.phase != "stopped":
            host.stop()
        instance.release()
    log("SumoServe ended")
    return 0
