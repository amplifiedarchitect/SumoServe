# Copyright Efficiency Solutions LLC. Licensed under the PolyForm Shield License 1.0.0 (see LICENSE.md).
"""The browser tab a page is open in comes to the front. A page cannot do that itself, and a browser that is given an address
always adds a tab. A window's title is its open tab's; the other tabs are found the way a screen reader reads them (UI
Automation), in browser windows only and never inside a web page.

    show(mark) -> True when a tab with this mark in its title is in front now
"""
import ctypes
from collections import deque
from ctypes import POINTER, byref, c_int, c_void_p, c_wchar_p, wintypes
from pathlib import Path

from .windows_folder_dialog import GUID, _method, _ole32, _release

BROWSERS = {"sumo.exe", "firefox.exe", "chrome.exe", "msedge.exe", "brave.exe", "opera.exe", "vivaldi.exe", "librewolf.exe",
            "waterfox.exe", "zen.exe", "chromium.exe", "thorium.exe", "duckduckgo.exe", "arc.exe"}
CLSID_CUIAutomation, IID_IUIAutomation = "{FF48DBA4-60EF-4201-AA87-54103EEF594E}", "{30CBE57D-D9D0-452A-AB13-7AC5AC4825EE}"
# places in the interfaces' vtables
ELEMENT_FROM_HANDLE, CONTROL_VIEW_WALKER = 6, 14               # IUIAutomation
FIRST_CHILD, NEXT_SIBLING = 4, 6                               # IUIAutomationTreeWalker
GET_PATTERN, CONTROL_TYPE, NAME = 16, 21, 23                   # IUIAutomationElement
SELECT, DO_DEFAULT = 3, 4                                      # SelectionItemPattern, LegacyIAccessiblePattern
SELECTION_ITEM, LEGACY = 10010, 10018
TAB_ITEM, DOCUMENT = 50019, 50030
MOST = 3000                                                    # parts of one window looked at
SW_RESTORE = 9

_user32, _k32 = ctypes.WinDLL("user32"), ctypes.WinDLL("kernel32")
_user32.GetWindowTextW.argtypes = [wintypes.HWND, c_wchar_p, c_int]
_user32.GetWindowThreadProcessId.argtypes = [wintypes.HWND, POINTER(wintypes.DWORD)]
for _name in ("IsWindowVisible", "IsIconic", "SetForegroundWindow"):
    getattr(_user32, _name).argtypes = [wintypes.HWND]
_user32.ShowWindow.argtypes = [wintypes.HWND, c_int]
_k32.OpenProcess.restype = wintypes.HANDLE
_k32.CloseHandle.argtypes = [wintypes.HANDLE]
_k32.QueryFullProcessImageNameW.argtypes = [wintypes.HANDLE, wintypes.DWORD, c_wchar_p, POINTER(wintypes.DWORD)]
_oleaut32 = ctypes.WinDLL("oleaut32")
_oleaut32.SysFreeString.argtypes = [c_void_p]


def _program(hwnd: int) -> str:
    pid, size, name = wintypes.DWORD(), wintypes.DWORD(1024), ctypes.create_unicode_buffer(1024)
    _user32.GetWindowThreadProcessId(hwnd, byref(pid))
    process = _k32.OpenProcess(0x1000, False, pid.value)       # PROCESS_QUERY_LIMITED_INFORMATION
    if not process:
        return ""
    try:
        return Path(name.value).name.lower() if _k32.QueryFullProcessImageNameW(process, 0, name, byref(size)) else ""
    finally:
        _k32.CloseHandle(process)


def _windows() -> list[tuple[int, str]]:
    """The browsers' windows and their titles, the front one first."""
    found = []

    @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    def each(hwnd, _):
        title = ctypes.create_unicode_buffer(1024)
        if _user32.IsWindowVisible(hwnd) and _user32.GetWindowTextW(hwnd, title, 1024) and _program(hwnd) in BROWSERS:
            found.append((hwnd, title.value))
        return True
    _user32.EnumWindows(each, 0)
    return found


def _front(hwnd: int) -> None:
    if _user32.IsIconic(hwnd):
        _user32.ShowWindow(hwnd, SW_RESTORE)
    _user32.SetForegroundWindow(hwnd)


def _name(element: c_void_p) -> str:
    text = c_void_p()
    if _method(element, NAME, POINTER(c_void_p))(element, byref(text)) < 0 or not text:
        return ""
    try:
        return ctypes.wstring_at(text)
    finally:
        _oleaut32.SysFreeString(text)


def _press(tab: c_void_p) -> bool:
    for pattern, method, args in ((SELECTION_ITEM, SELECT, ()), (LEGACY, DO_DEFAULT, ())):
        way = c_void_p()
        if _method(tab, GET_PATTERN, c_int, POINTER(c_void_p))(tab, pattern, byref(way)) >= 0 and way:
            try:
                if _method(way, method)(way, *args) >= 0:
                    return True
            finally:
                _release(way)
    return False


def _select(uia: c_void_p, walker: c_void_p, hwnd: int, mark: str) -> bool:
    """The window's tab with the mark becomes its open one."""
    top = c_void_p()
    if _method(uia, ELEMENT_FROM_HANDLE, wintypes.HWND, POINTER(c_void_p))(uia, hwnd, byref(top)) < 0 or not top:
        return False
    waiting, looked = deque([top]), 0

    def step(way: int, element: c_void_p) -> c_void_p:
        got = c_void_p()
        _method(walker, way, c_void_p, POINTER(c_void_p))(walker, element, byref(got))
        return got
    try:
        while waiting and looked < MOST:
            parent = waiting.popleft()
            child = step(FIRST_CHILD, parent)
            _release(parent)
            while child:
                looked += 1
                kind = c_int()
                _method(child, CONTROL_TYPE, POINTER(c_int))(child, byref(kind))
                if kind.value == TAB_ITEM and mark in _name(child):
                    done = _press(child)
                    _release(child)
                    return done
                after = step(NEXT_SIBLING, child)
                if kind.value in (TAB_ITEM, DOCUMENT):         # a tab holds none, and a web page is not ours to read
                    _release(child)
                else:
                    waiting.append(child)
                child = after
        return False
    finally:
        for element in waiting:
            _release(element)


def show(mark: str) -> bool:
    windows = _windows()
    for hwnd, title in windows:
        if mark in title:
            _front(hwnd)
            return True
    if not windows:
        return False
    began = _ole32.CoInitializeEx(None, 0) >= 0
    uia, walker = c_void_p(), c_void_p()
    try:
        if _ole32.CoCreateInstance(byref(GUID(CLSID_CUIAutomation)), None, 1, byref(GUID(IID_IUIAutomation)), byref(uia)) < 0:
            return False
        if _method(uia, CONTROL_VIEW_WALKER, POINTER(c_void_p))(uia, byref(walker)) < 0:
            return False
        for hwnd, _ in windows:
            if _select(uia, walker, hwnd, mark):
                _front(hwnd)
                return True
        return False
    except OSError:                                            # a window that closed meanwhile
        return False
    finally:
        _release(walker)
        _release(uia)
        if began:
            _ole32.CoUninitialize()
