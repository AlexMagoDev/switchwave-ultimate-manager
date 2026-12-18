"""Secrets (e.g. the Spotify login token) are never stored in plain text.

On Windows they are encrypted with DPAPI (CryptProtectData), tied to the user's Windows
account: another user or another computer cannot read the file.
"""

from __future__ import annotations

import ctypes
import os
import sys
from ctypes import wintypes
from pathlib import Path

from .config import app_data_dir


class _Blob(ctypes.Structure):
    _fields_ = [("cbData", wintypes.DWORD), ("pbData", ctypes.POINTER(ctypes.c_char))]


def _blob(data: bytes) -> _Blob:
    buf = ctypes.create_string_buffer(data, len(data))
    return _Blob(len(data), ctypes.cast(buf, ctypes.POINTER(ctypes.c_char)))


def _call(fn, data: bytes) -> bytes:
    src, out = _blob(data), _Blob()
    if not fn(ctypes.byref(src), None, None, None, None, 0x1, ctypes.byref(out)):  # 0x1: no UI
        raise OSError("Falha na criptografia do Windows (DPAPI)")
    try:
        return ctypes.string_at(out.pbData, out.cbData)
    finally:
        ctypes.windll.kernel32.LocalFree(out.pbData)


def protect(data: bytes) -> bytes:
    if sys.platform != "win32":
        raise OSError("Armazenamento seguro disponível só no Windows")
    return _call(ctypes.windll.crypt32.CryptProtectData, data)


def unprotect(data: bytes) -> bytes:
    if sys.platform != "win32":
        raise OSError("Armazenamento seguro disponível só no Windows")
    return _call(ctypes.windll.crypt32.CryptUnprotectData, data)


def _path(name: str) -> Path:
    return app_data_dir() / f"{name}.secret"


def save_secret(name: str, value: str) -> None:
    p = _path(name)
    tmp = p.with_suffix(".tmp")
    tmp.write_bytes(protect(value.encode("utf-8")))
    os.replace(tmp, p)


def load_secret(name: str) -> str:
    try:
        return unprotect(_path(name).read_bytes()).decode("utf-8")
    except (OSError, UnicodeDecodeError):
        return ""


def delete_secret(name: str) -> None:
    _path(name).unlink(missing_ok=True)
