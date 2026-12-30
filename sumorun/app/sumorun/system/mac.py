# Copyright Efficiency Solutions LLC. Licensed under the PolyForm Shield License 1.0.0 (see LICENSE.md).
"""macOS' side of system."""
import ctypes
import os
import signal
import subprocess
import threading
import time
from pathlib import Path

from .. import paths
from . import mac_autostart as autostart
from . import posix
from .posix import CHILD, end_tree, folder_window, nearest_folder, server_env, start_script, store_build

__all__ = ["CHILD", "COMPUTER", "NAME", "TRAY", "Instance", "autostart", "end_tree", "open_url", "pick_folder", "server_env", "show_tab", "start_update",
           "store_build"]

NAME, COMPUTER, TRAY = "macOS", "Mac", "the menu bar"
SUMO = "com.amplifiedarchitect.Sumo"
PAGE = threading.Event()         # the person asked for the page: a second start, or a click on the icon (mac_tray.py)

# A page cannot bring its own tab to the front, and a browser that is given an address always adds one. macOS asks the person
# once whether SumoServe may control that browser; after a no, each click opens a tab. Firefox names only its windows.
SHOW_TAB = """function run([id, mark, url]) {
  const browser = Application(id), get = (read) => { try { return read() } catch { return null } }
  if (!browser.running()) return false
  for (const w of browser.windows()) {
    const titles = get(() => w.tabs.title()) || get(() => w.tabs.name()) || [w.name()]
    const at = titles.findIndex((title) => title && title.includes(mark))
    if (at < 0) continue
    if (url) get(() => { w.tabs[at].url = url })
    get(() => { w.activeTabIndex = at + 1 })                   // Sumo, Chrome and the like
    get(() => { w.currentTab = w.tabs[at] })                   // Safari
    get(() => { w.minimized = false })
    get(() => { w.miniaturized = false })
    get(() => { w.index = 1 })
    browser.activate()
    return true
  }
  return false
}"""

CHOOSE_FOLDER = """on run {heading, startPath}
    activate
    try
        return POSIX path of (choose folder with prompt heading default location (POSIX file startPath))
    on error number -128 -- cancelled
        return ""
    end try
end run"""

# The new app is checked (whole, and signed by us) before the one that runs stops; until then nothing of it changes.
UPDATE = """set -eu
image=$1 app=$2 signer=$3
mount=$(mktemp -d) new=$(dirname "$app")/.SumoServe.new.app old=$(dirname "$app")/.SumoServe.old.app
trap 'hdiutil detach -quiet "$mount" || true; rm -rf "$new"; rmdir "$mount"' EXIT
hdiutil attach -quiet -nobrowse -readonly -mountpoint "$mount" "$image"
rm -rf "$new" "$old"
ditto "$mount/SumoServe.app" "$new"
codesign --verify --deep --strict -R="$signer" "$new"
"$app/Contents/MacOS/SumoServe" --stop
mv "$app" "$old"
mv "$new" "$app" || { mv "$old" "$app"; exit 1; }
rm -rf "$old"
open "$app" --args --background
"""
SIGNER = 'anchor apple generic and certificate leaf[subject.OU] = "8QZN5SCN59" and identifier "com.amplifiedarchitect.sumoserve"'


class Instance(posix.Instance):
    """A second start asks the one that runs for its page (SIGUSR1) and opens nothing itself."""
    ASKS = (signal.SIGTERM, signal.SIGUSR1)

    def ask_page(self, quiet: bool = False) -> bool:
        """True when the SumoServe that runs, or is starting, was asked to show its page (quiet: it only runs). One that is
        stopping is waited for; False when none runs."""
        for _ in range(240):
            if self._lock():
                self.release()
                return False
            self.file.seek(0)
            pid = self.file.read()
            self.release()
            if pid and not paths.stopping():
                if not quiet:
                    os.kill(int(pid), signal.SIGUSR1)
                return True
            time.sleep(0.25)
        return False

    def wait_page(self) -> bool:
        PAGE.wait()
        PAGE.clear()
        return True

    def wait_stop(self) -> None:
        while (asked := os.read(self.signals, 1)[0]) != signal.SIGTERM:
            if asked == signal.SIGUSR1:
                PAGE.set()


def _browser() -> str | None:
    """Sumo when it is installed, else the default browser: the page opens there, and its tab is looked for there."""
    from AppKit import NSBundle, NSURL, NSWorkspace
    apps, installed = NSWorkspace.sharedWorkspace(), {Path("/Applications"), Path.home() / "Applications"}
    if any(Path(at.path()).parent in installed for at in apps.URLsForApplicationsWithBundleIdentifier_(SUMO)):     # not one in an open disk image
        return SUMO
    app = apps.URLForApplicationToOpenURL_(NSURL.URLWithString_("http://127.0.0.1/"))
    return NSBundle.bundleWithURL_(app).bundleIdentifier() if app else None


def _may_look(browser: str) -> bool:
    """macOS lets SumoServe control this browser: the person allowed it before. Asks nothing."""
    class Desc(ctypes.Structure):
        _pack_ = 2
        _fields_ = [("kind", ctypes.c_uint32), ("data", ctypes.c_void_p)]

    events, at, name = ctypes.CDLL("/System/Library/Frameworks/CoreServices.framework/CoreServices"), Desc(), browser.encode()
    code = lambda four: ctypes.c_uint32(int.from_bytes(four, "big"))      # noqa: E731
    if events.AECreateDesc(code(b"bund"), name, ctypes.c_long(len(name)), ctypes.byref(at)):
        return False
    try:
        return events.AEDeterminePermissionToAutomateTarget(ctypes.byref(at), code(b"****"), code(b"****"), ctypes.c_bool(False)) == 0
    finally:
        events.AEDisposeDesc(ctypes.byref(at))


def open_url(url: str) -> None:
    """In the tab that is still open from the last run, else in a new one."""
    from ..front import MARK
    browser = _browser()
    if browser and _may_look(browser) and show_tab(MARK, url):
        return
    if browser and subprocess.run(["open", "-b", browser, url]).returncode == 0:
        return
    subprocess.run(["open", url], check=True)                  # a damaged Sumo: the default browser does it


def show_tab(mark: str, url: str = "") -> bool:
    browser = _browser()
    if not browser:
        return False
    got = subprocess.run(["osascript", "-l", "JavaScript", "-e", SHOW_TAB, browser, mark, url], capture_output=True, text=True, stdin=subprocess.DEVNULL)
    return got.stdout.strip() == "true"


def pick_folder(title: str = "Choose a folder", start: str = "") -> str | None:
    return folder_window(["osascript", "-e", CHOOSE_FOLDER, title, nearest_folder(start)], cancelled=0)


def start_update(setup: Path) -> subprocess.Popen:
    """The downloaded disk image, over this app: it stops SumoServe, replaces it and starts it again."""
    return start_script(UPDATE, setup, paths.APP_DIR.parents[1], SIGNER)
