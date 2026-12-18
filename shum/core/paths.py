"""Path safety helpers. Every future write goes through ensure_inside()."""

from __future__ import annotations

import os
import re
import unicodedata
from pathlib import Path

_INVALID = set('<>:"/\\|?*')
_RESERVED = {"CON", "PRN", "AUX", "NUL"} | {f"COM{i}" for i in range(1, 10)} | {f"LPT{i}" for i in range(1, 10)}


class UnsafePathError(ValueError):
    """Raised when a path would leave an authorised folder."""


def _norm(p: str | os.PathLike) -> str:
    return os.path.normcase(os.path.abspath(os.path.realpath(os.fspath(p))))


def is_inside(root: str | os.PathLike, target: str | os.PathLike, allow_equal: bool = False) -> bool:
    """True when target is strictly inside root (symlinks resolved, case-insensitive on Windows)."""
    r, t = _norm(root), _norm(target)
    if r == t:
        return allow_equal
    try:
        return os.path.commonpath([r, t]) == r
    except ValueError:  # different drives
        return False


def ensure_inside(root: str | os.PathLike, target: str | os.PathLike, allow_equal: bool = False) -> Path:
    if not is_inside(root, target, allow_equal):
        raise UnsafePathError(f"Caminho fora da pasta autorizada: {target}")
    return Path(target)


def safe_relative_member(name: str) -> bool:
    """For archive members: relative, no drive, no '..'."""
    n = name.replace("\\", "/")
    if not n or n.startswith("/") or re.match(r"^[A-Za-z]:", n):
        return False
    return ".." not in n.split("/")


def safe_folder_name(text: str, max_bytes: int = 96) -> str:
    """Folder name valid on Windows and FAT32, same rules as Switch Hero's enchor::folderName.

    Limit is in UTF-8 bytes (as the game does) and never splits a character.
    """
    text = unicodedata.normalize("NFC", text or "")
    out = "".join(" " if (ord(c) < 32 or c in _INVALID) else c for c in text)
    out = re.sub(r" {2,}", " ", out).strip()
    data = out.encode("utf-8")
    if len(data) > max_bytes:
        out = data[:max_bytes].decode("utf-8", errors="ignore")
    out = out.rstrip(" .").lstrip(" ")
    if out.split(".")[0].upper() in _RESERVED:
        out = "_" + out
    return out or "Musica"


def format_size(n: int | float) -> str:
    n = float(n or 0)
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if abs(n) < 1024 or unit == "TB":
            return f"{n:.0f} {unit}" if unit == "B" else f"{n:.1f} {unit}".replace(".", ",")
        n /= 1024
    return f"{n:.1f} TB"
