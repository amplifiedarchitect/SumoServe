# Copyright Efficiency Solutions LLC. Licensed under the PolyForm Shield License 1.0.0 (see LICENSE.md).
"""Start at sign-in: an entry in the desktop's own autostart folder starts SumoServe in the background (no page opens)."""
import os
from pathlib import Path

from .. import PRODUCT, paths

FILE = Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config") / "autostart" / "sumoserve.desktop"


def _entry() -> list:
    return ["[Desktop Entry]", "Type=Application", f"Name={PRODUCT}", f'Exec="{paths.LAUNCHER}" --background', "Terminal=false"]


def apply(on: bool) -> None:
    if paths.TEST:                                   # a test copy never starts at sign-in
        return
    if on:
        FILE.parent.mkdir(parents=True, exist_ok=True)
        FILE.write_text("\n".join(_entry()) + "\n", encoding="utf-8")
    else:
        FILE.unlink(missing_ok=True)


def state() -> dict:
    """On, and if not, why (so 'off' is never a guess)."""
    try:
        lines = FILE.read_text(encoding="utf-8").splitlines()
    except OSError:
        return {"on": False, "reason": "off"}
    if _entry()[3] not in lines:
        return {"on": False, "reason": "points at another copy"}
    if {"Hidden=true", "X-GNOME-Autostart-enabled=false"} & set(lines):
        return {"on": False, "reason": "turned off in the desktop's startup settings"}
    return {"on": True, "reason": "on"}
