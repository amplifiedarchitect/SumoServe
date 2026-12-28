# Copyright Efficiency Solutions LLC. Licensed under the PolyForm Shield License 1.0.0 (see LICENSE.md).
"""macOS' side of system."""
import subprocess
from pathlib import Path

from .. import paths
from . import mac_autostart as autostart
from .posix import CHILD, Instance, end_tree, folder_window, nearest_folder, server_env, start_script, store_build

__all__ = ["CHILD", "COMPUTER", "NAME", "TRAY", "Instance", "autostart", "end_tree", "open_url", "pick_folder", "server_env", "start_update", "store_build"]

NAME, COMPUTER, TRAY = "macOS", "Mac", "the menu bar"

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


def open_url(url: str) -> None:
    subprocess.run(["open", url], check=True)


def pick_folder(title: str = "Choose a folder", start: str = "") -> str | None:
    return folder_window(["osascript", "-e", CHOOSE_FOLDER, title, nearest_folder(start)], cancelled=0)


def start_update(setup: Path) -> subprocess.Popen:
    """The downloaded disk image, over this app: it stops SumoServe, replaces it and starts it again."""
    return start_script(UPDATE, setup, paths.APP_DIR.parents[1], SIGNER)
