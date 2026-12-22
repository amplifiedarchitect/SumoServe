# Copyright Efficiency Solutions LLC. Licensed under the PolyForm Shield License 1.0.0 (see LICENSE.md).
"""'Start with Windows': the per-user Run key starts SumoServe in the background at sign-in (no page opens).

On only when Windows will really start it: the Run value names this install's exe, and the
Startup apps switch (Settings > Apps > Startup, or Task Manager's Startup tab) has not turned it off. That switch
lives in Explorer's StartupApproved\\Run: first byte 2 (or no value) is on, 3 is off. Turning the setting on clears an
off there, so the toggle does what it says; the page reads the state from Windows every time, never from a file.
"""
import os

from . import LEGACY_PRODUCT, PRODUCT, paths

_TEST = paths.TEST
# a test with its own data folder writes keys Windows never reads at sign-in, so a test never starts at sign-in
KEY = r"Software\SumoServe Test\Run" if _TEST else r"Software\Microsoft\Windows\CurrentVersion\Run"
APPROVED = (r"Software\SumoServe Test\StartupApproved\Run" if _TEST
            else r"Software\Microsoft\Windows\CurrentVersion\Explorer\StartupApproved\Run")
_ENABLED = bytes([2]) + bytes(11)          # what Windows writes for an app turned on


def command() -> str:
    return f'"{paths.APP_DIR / (PRODUCT + ".exe")}" --background'


def _winreg():
    if os.name != "nt":
        return None
    import winreg
    return winreg


def _read(reg, key: str, name: str):
    try:
        with reg.OpenKey(reg.HKEY_CURRENT_USER, key) as k:
            return reg.QueryValueEx(k, name)[0]
    except OSError:
        return None


def _delete(reg, key: str, name: str) -> None:
    try:
        with reg.OpenKey(reg.HKEY_CURRENT_USER, key, 0, reg.KEY_SET_VALUE) as k:
            reg.DeleteValue(k, name)
    except OSError:
        pass


def apply(on: bool) -> None:
    reg = _winreg()
    if reg is None:
        return
    if on:
        with reg.CreateKeyEx(reg.HKEY_CURRENT_USER, KEY, 0, reg.KEY_SET_VALUE) as k:
            reg.SetValueEx(k, PRODUCT, 0, reg.REG_SZ, command())
        # an earlier "off" in Startup apps would keep Windows from starting it: the user just asked for on
        with reg.CreateKeyEx(reg.HKEY_CURRENT_USER, APPROVED, 0, reg.KEY_SET_VALUE) as k:
            reg.SetValueEx(k, PRODUCT, 0, reg.REG_BINARY, _ENABLED)
    else:
        _delete(reg, KEY, PRODUCT)
        _delete(reg, APPROVED, PRODUCT)


def _same_command(value) -> bool:
    return isinstance(value, str) and value.strip().lower() == command().lower()


def is_on() -> bool:
    """True only when Windows will start this install at sign-in."""
    reg = _winreg()
    if reg is None:
        return False
    if not _same_command(_read(reg, KEY, PRODUCT)):
        return False
    approved = _read(reg, APPROVED, PRODUCT)
    return not (isinstance(approved, bytes) and approved[:1] and approved[0] & 1)


def state() -> dict:
    """What the page shows: on, and if not, why (so 'off' is never a guess)."""
    reg = _winreg()
    if reg is None:
        return {"on": False, "reason": "not Windows"}
    value = _read(reg, KEY, PRODUCT)
    if value is None:
        return {"on": False, "reason": "off"}
    if not _same_command(value):
        return {"on": False, "reason": "points at another copy", "command": value}
    if not is_on():
        return {"on": False, "reason": "turned off in Windows Startup apps"}
    return {"on": True, "reason": "on"}


def migrate_legacy() -> None:
    """An install under the old name (LEGACY_PRODUCT) started at sign-in under that name: keep the choice under PRODUCT."""
    reg = _winreg()
    if reg is None:
        return
    old = _read(reg, KEY, LEGACY_PRODUCT)
    if old is None:
        return
    old_approved = _read(reg, APPROVED, LEGACY_PRODUCT)
    was_off = isinstance(old_approved, bytes) and old_approved[:1] and old_approved[0] & 1
    _delete(reg, KEY, LEGACY_PRODUCT)
    _delete(reg, APPROVED, LEGACY_PRODUCT)
    if not was_off and _read(reg, KEY, PRODUCT) is None:
        apply(True)
