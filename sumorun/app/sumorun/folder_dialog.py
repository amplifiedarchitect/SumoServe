# Copyright Efficiency Solutions LLC. Licensed under the PolyForm Shield License 1.0.0 (see LICENSE.md).
"""Windows' own "Select Folder" dialog (IFileOpenDialog, FOS_PICKFOLDERS), for the setup page's Browse buttons: a web
page cannot read a full folder path, so the page asks this process, which runs on the person's PC, to show it.

    pick(title, start) -> the chosen folder, or None when the person cancels (or this is not Windows)

The dialog is owned by a hidden topmost window of this process, so it opens in front of the browser that asked (the
browser has the foreground; this process cannot take it). One dialog at a time: BUSY while one is open.
Plain ctypes and COM (no tkinter, no pywin32: the runtime ships neither)."""
from __future__ import annotations

import ctypes
import os
import threading
from ctypes import POINTER, byref, c_long, c_uint, c_void_p, c_wchar_p

BUSY = threading.Lock()

if os.name == "nt":
    from ctypes import wintypes

    _ole32, _shell32, _user32 = ctypes.windll.ole32, ctypes.windll.shell32, ctypes.windll.user32

    class GUID(ctypes.Structure):
        _fields_ = [("a", ctypes.c_uint32), ("b", ctypes.c_uint16), ("c", ctypes.c_uint16), ("d", ctypes.c_ubyte * 8)]

        def __init__(self, text: str):
            super().__init__()
            _ole32.CLSIDFromString(c_wchar_p(text), byref(self))

    CLSID_FileOpenDialog = "{DC1C5A9C-E88A-4DDE-A5A1-60F82A20AEF7}"
    IID_IFileOpenDialog = "{D57C7288-D4AD-4768-BE02-9D969532D960}"
    IID_IShellItem = "{43826D1E-E718-42EE-BC55-A1E261C37BFE}"
    FOS_NOCHANGEDIR, FOS_PICKFOLDERS, FOS_FORCEFILESYSTEM, FOS_PATHMUSTEXIST = 0x8, 0x20, 0x40, 0x800
    SIGDN_FILESYSPATH = ctypes.c_int(0x80058000 - (1 << 32))      # 0x80058000 as the signed enum COM takes
    ERROR_CANCELLED = ctypes.c_long(0x800704C7 - (1 << 32)).value
    # IFileDialog's methods in vtable order (IUnknown 0-2, IModalWindow::Show 3)
    SHOW, SET_OPTIONS, GET_OPTIONS, SET_FOLDER, SET_TITLE, SET_OK_LABEL, GET_RESULT = 3, 9, 10, 12, 17, 18, 20
    RELEASE, SI_GET_DISPLAY_NAME = 2, 5

    def _method(obj: c_void_p, index: int, *argtypes):
        vtbl = ctypes.cast(obj, POINTER(POINTER(c_void_p))).contents
        return ctypes.WINFUNCTYPE(c_long, c_void_p, *argtypes)(vtbl[index])

    def _release(obj: c_void_p) -> None:
        if obj:
            vtbl = ctypes.cast(obj, POINTER(POINTER(c_void_p))).contents
            ctypes.WINFUNCTYPE(c_uint, c_void_p)(vtbl[RELEASE])(obj)

    def _owner() -> int:
        """A hidden topmost window: the dialog it owns is topmost too, so it shows in front of the browser."""
        _user32.CreateWindowExW.restype = wintypes.HWND
        _user32.CreateWindowExW.argtypes = [wintypes.DWORD, c_wchar_p, c_wchar_p, wintypes.DWORD, ctypes.c_int,
                                            ctypes.c_int, ctypes.c_int, ctypes.c_int, wintypes.HWND, wintypes.HMENU,
                                            wintypes.HINSTANCE, c_void_p]
        sw, sh = _user32.GetSystemMetrics(0), _user32.GetSystemMetrics(1)
        WS_EX_TOPMOST, WS_EX_TOOLWINDOW, WS_POPUP = 0x8, 0x80, 0x80000000
        return _user32.CreateWindowExW(WS_EX_TOPMOST | WS_EX_TOOLWINDOW, "STATIC", "SumoServe", WS_POPUP,
                                       sw // 2, sh // 3, 0, 0, None, None, None, None) or 0


def pick(title: str = "Choose a folder", start: str = "", ok_label: str = "Select folder") -> str | None:
    """The folder the person chose, or None (cancelled, or not Windows). Raises RuntimeError("busy") when a dialog is
    already open and OSError when Windows refuses the dialog."""
    if os.name != "nt":
        return None
    if not BUSY.acquire(blocking=False):
        raise RuntimeError("busy")
    owner, dlg, item, folder = 0, c_void_p(), c_void_p(), c_void_p()
    inited = _ole32.CoInitializeEx(None, 0x2 | 0x4) >= 0          # apartment-threaded, no OLE1 DDE
    try:
        try:                                                     # crisp on a scaled screen (the launcher is not
            _user32.SetThreadDpiAwarenessContext(c_void_p(-4))   # DPI-aware): per-monitor v2 for this thread
        except (AttributeError, OSError):
            pass
        hr = _ole32.CoCreateInstance(byref(GUID(CLSID_FileOpenDialog)), None, 1, byref(GUID(IID_IFileOpenDialog)),
                                     byref(dlg))
        if hr < 0:
            raise OSError(f"the folder dialog could not open (0x{hr & 0xFFFFFFFF:08X})")
        opts = c_uint()
        _method(dlg, GET_OPTIONS, POINTER(c_uint))(dlg, byref(opts))
        _method(dlg, SET_OPTIONS, c_uint)(dlg, opts.value | FOS_PICKFOLDERS | FOS_FORCEFILESYSTEM | FOS_PATHMUSTEXIST
                                          | FOS_NOCHANGEDIR)
        _method(dlg, SET_TITLE, c_wchar_p)(dlg, title)
        _method(dlg, SET_OK_LABEL, c_wchar_p)(dlg, ok_label)
        start = (start or "").strip().strip('"')
        while start and not os.path.isdir(start):                # the nearest folder that exists
            parent = os.path.dirname(start.rstrip("\\/"))
            start = "" if parent == start else parent
        if start:
            _shell32.SHCreateItemFromParsingName.argtypes = [c_wchar_p, c_void_p, c_void_p, POINTER(c_void_p)]
            if _shell32.SHCreateItemFromParsingName(start, None, byref(GUID(IID_IShellItem)), byref(folder)) >= 0:
                _method(dlg, SET_FOLDER, c_void_p)(dlg, folder)
        owner = _owner()
        hr = _method(dlg, SHOW, wintypes.HWND)(dlg, owner or None)
        if hr == ERROR_CANCELLED:
            return None
        if hr < 0:
            raise OSError(f"the folder dialog failed (0x{hr & 0xFFFFFFFF:08X})")
        if _method(dlg, GET_RESULT, POINTER(c_void_p))(dlg, byref(item)) < 0 or not item:
            return None
        name = c_void_p()
        if _method(item, SI_GET_DISPLAY_NAME, ctypes.c_int, POINTER(c_void_p))(item, SIGDN_FILESYSPATH, byref(name)) < 0:
            return None
        try:
            return ctypes.wstring_at(name)
        finally:
            _ole32.CoTaskMemFree(name)
    finally:
        for obj in (folder, item, dlg):
            _release(obj)
        if owner:
            _user32.DestroyWindow(owner)
        if inited:
            _ole32.CoUninitialize()
        BUSY.release()
