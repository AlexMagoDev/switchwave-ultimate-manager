"""The program's icon on the Windows taskbar. Windows asks a new window for its icon at once and gives up when the
program is busy (it is, while it opens): a blank icon stays there. So the window carries, written on it before it is
shown, where its icon is: Windows reads that by itself, however busy the program is."""

from __future__ import annotations

import ctypes
import os
import sys

APP_ID = "AlexMagoDev.SwitchWave"


class _Guid(ctypes.Structure):
    _fields_ = [("a", ctypes.c_uint32), ("b", ctypes.c_uint16), ("c", ctypes.c_uint16), ("d", ctypes.c_ubyte * 8)]


class _Key(ctypes.Structure):
    _fields_ = [("fmt", _Guid), ("pid", ctypes.c_uint32)]


class _Text(ctypes.Structure):  # PROPVARIANT holding a VT_LPWSTR
    _fields_ = [("vt", ctypes.c_uint16), ("r", ctypes.c_uint16 * 3), ("s", ctypes.c_wchar_p), ("x", ctypes.c_void_p)]


def _guid(text: str) -> _Guid:
    g = _Guid()
    ctypes.oledll.ole32.CLSIDFromString(text, ctypes.byref(g))
    return g


def set_window_icon(hwnd: int, icon: str) -> bool:
    """Call it before the window is shown. False: not Windows, or it refused (only the icon is at stake)."""
    if os.name != "nt":
        return False
    try:
        open_store = ctypes.windll.shell32.SHGetPropertyStoreForWindow
        open_store.argtypes, open_store.restype = [ctypes.c_void_p] * 3, ctypes.c_long
        store = ctypes.c_void_p()
        if open_store(hwnd, ctypes.byref(_guid("{886D8EEB-8CF2-4446-8D02-CDBA1DBDCF99}")), ctypes.byref(store)):
            return False
        table = ctypes.cast(ctypes.cast(store, ctypes.POINTER(ctypes.c_void_p))[0], ctypes.POINTER(ctypes.c_void_p))
        call = ctypes.WINFUNCTYPE(ctypes.c_long, ctypes.c_void_p)
        put = ctypes.WINFUNCTYPE(ctypes.c_long, *[ctypes.c_void_p] * 3)(table[6])  # IPropertyStore::SetValue
        fmt = _guid("{9F4C2855-9F79-4B39-A8D0-E1D42DE1D5F3}")  # System.AppUserModel.*
        start = f'"{sys.executable}"' + ("" if getattr(sys, "frozen", False) else " -m shum")
        # RelaunchCommand, RelaunchDisplayNameResource, RelaunchIconResource and, last, the ID that applies them
        values = ((2, start), (4, "SwitchWave"), (3, f"{os.path.abspath(icon)},0"), (5, APP_ID))
        ok = [put(store, ctypes.byref(_Key(fmt, pid)), ctypes.byref(_Text(31, (0, 0, 0), text))) for pid, text in values]
        ok.append(call(table[7])(store))  # Commit
        call(table[2])(store)  # Release
        return not any(ok)
    except Exception:  # noqa: BLE001 - purely cosmetic
        return False
