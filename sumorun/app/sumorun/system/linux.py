# Copyright Efficiency Solutions LLC. Licensed under the PolyForm Shield License 1.0.0 (see LICENSE.md).
"""Linux' side of system."""
import os
import shutil
import subprocess
from pathlib import Path

from .. import paths
from . import linux_autostart as autostart
from .posix import CHILD, Instance, end_tree, folder_window, nearest_folder, start_script

__all__ = ["CHILD", "COMPUTER", "NAME", "TRAY", "Instance", "autostart", "end_tree", "open_url", "pick_folder", "server_env", "start_update", "store_build"]

NAME, COMPUTER, TRAY = "Linux", "PC", "the notification area"
APT_DIR = Path("/opt/sumoserve")               # where the .deb puts the app
WSL_DRIVERS = Path("/usr/lib/wsl/drivers")

# The new folder is whole before the one that runs stops; until then nothing of it changes.
UPDATE = """set -eu
archive=$1 app=$2
new=$app.new old=$app.old
trap 'rm -rf "$new"' EXIT
rm -rf "$new" "$old"
mkdir "$new"
tar -xf "$archive" -C "$new" --strip-components=1
"$app/SumoServe" --stop
mv "$app" "$old"
mv "$new" "$app" || { mv "$old" "$app"; exit 1; }
rm -rf "$old"
setsid "$app/SumoServe" --background &
"""


def store_build() -> bool:
    return paths.APP_DIR == APT_DIR


def server_env() -> dict:
    """In WSL the Windows driver's own libraries come first: a Linux NVIDIA package beside them has another version's compiler, and the engine crashes in it."""
    found = sorted(WSL_DRIVERS.glob("nv*/libnvidia-ptxjitcompiler.so.1"), key=lambda p: p.stat().st_mtime)
    if not found:
        return {}
    return {"LD_LIBRARY_PATH": os.pathsep.join(filter(None, [str(found[-1].parent), os.environ.get("LD_LIBRARY_PATH")]))}


def open_url(url: str) -> None:
    if not (os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY")):
        raise OSError("this session has no desktop")
    subprocess.run(["xdg-open", url], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def pick_folder(title: str = "Choose a folder", start: str = "") -> str | None:
    at = nearest_folder(start)
    if shutil.which("zenity"):
        return folder_window(["zenity", "--file-selection", "--directory", f"--title={title}", f"--filename={at}{os.sep}"])
    if shutil.which("kdialog"):
        return folder_window(["kdialog", "--title", title, "--getexistingdirectory", at])
    raise OSError("This PC has no folder window (zenity or kdialog). Type the folder's path instead.")


def start_update(setup: Path) -> subprocess.Popen:
    """The downloaded archive, over this folder: it stops SumoServe, replaces it and starts it again."""
    return start_script(UPDATE, setup, paths.APP_DIR)
