# Copyright Efficiency Solutions LLC. Licensed under the PolyForm Shield License 1.0.0 (see LICENSE.md).
"""Start at login: a launch agent of the person's own starts SumoServe in the background (no page opens).

macOS shows it under System Settings > General > Login Items, where the person can turn it off as well: the page reads the
state from macOS every time.
"""
import plistlib
from pathlib import Path

from .. import PRODUCT, paths

LABEL = "com.amplifiedarchitect.sumoserve"
FILE = Path.home() / "Library" / "LaunchAgents" / f"{LABEL}.plist"
ENABLED = 1                      # SMAppServiceStatusEnabled


def _agent() -> dict:
    return {"Label": LABEL, "ProgramArguments": [str(paths.LAUNCHER), "--background"], "RunAtLoad": True,
            "LimitLoadToSessionType": "Aqua", "ProcessType": "Interactive", "AssociatedBundleIdentifiers": LABEL}


def apply(on: bool) -> None:
    if paths.TEST:                                   # a test copy never starts at login
        return
    if on:
        FILE.parent.mkdir(parents=True, exist_ok=True)
        FILE.write_bytes(plistlib.dumps(_agent()))
    else:
        FILE.unlink(missing_ok=True)


def state() -> dict:
    """On, and if not, why (so 'off' is never a guess)."""
    try:
        agent = plistlib.loads(FILE.read_bytes())
    except (OSError, plistlib.InvalidFileException):
        return {"on": False, "reason": "off"}
    if agent.get("ProgramArguments") != _agent()["ProgramArguments"]:
        return {"on": False, "reason": "points at another copy", "command": " ".join(agent.get("ProgramArguments") or [])}
    from Foundation import NSURL
    from ServiceManagement import SMAppService
    if SMAppService.statusForLegacyURL_(NSURL.fileURLWithPath_(str(FILE))) != ENABLED:
        return {"on": False, "reason": "turned off in System Settings, General, Login Items", "fix": f"Turn {PRODUCT} on there."}
    return {"on": True, "reason": "on"}
