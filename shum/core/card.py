"""The console's microSD card in the PC: found by its folders, never by its name or drive letter."""

from __future__ import annotations

import os
import string
from pathlib import Path

GAME = Path("switch") / "switch-hero"  # sd:/switch/switch-hero/songs (the game's README)
SYSTEM = ("Nintendo", "atmosphere", "bootloader")  # folders of the console itself, at the card's root


def card_songs(root: str | os.PathLike) -> str:
    """The charts folder of the card at this root, or "" when the game is not on it. Reads only."""
    root = Path(root)
    try:
        if (root / GAME).is_dir():
            return str(root / GAME / "songs")
        if (root / "switch").is_dir():  # the game in a folder with another name (a fork, an older version)
            for d in sorted((root / "switch").iterdir()):
                if (d / "songs").is_dir():
                    return str(d / "songs")
    except OSError:  # an empty reader, a card just pulled out
        pass
    return ""


def is_card_root(root: str | os.PathLike) -> bool:
    root = Path(root)
    try:
        return (root / "switch").is_dir() and any((root / n).is_dir() for n in SYSTEM)
    except OSError:
        return False


def find_card() -> str:
    """The charts folder of the first card connected, or "". A few checks of folders, nothing is written."""
    if os.name != "nt":
        return ""
    import ctypes

    k32 = ctypes.windll.kernel32
    k32.SetThreadErrorMode(1, None)  # an empty card reader: no "insert a disk" window from Windows
    mask, system = k32.GetLogicalDrives(), os.environ.get("SystemDrive", "C:")[:1].upper()
    for i, letter in enumerate(string.ascii_uppercase):
        if not mask & (1 << i) or letter in "AB" or letter == system:
            continue
        root = f"{letter}:\\"
        kind = k32.GetDriveTypeW(root)
        # 2 removable, 3 fixed (some readers say so, and so does a second disk of the PC, which may only hold a copy:
        # there the console's own folders are asked for too)
        if kind == 2 or (kind == 3 and is_card_root(root)):
            songs = card_songs(root)
            if songs:
                return songs
    return ""


def songs_of_pick(path: str | os.PathLike) -> str:
    """A folder picked by hand: the card's charts folder when it is the card or a folder on it, else ""."""
    p = Path(path)
    root = Path(p.anchor)
    return card_songs(root) if p.anchor and is_card_root(root) else ""


def clear_archive_bit(path: str | os.PathLike) -> None:
    """A folder with this FAT bit is seen by the console as a file and its chart disappears (`src/song.cpp`,
    archiveBitError)."""
    if os.name != "nt":
        return
    import ctypes

    k32 = ctypes.windll.kernel32
    attrs = k32.GetFileAttributesW(str(path))
    if attrs not in (-1, 0xFFFFFFFF) and attrs & 0x20:
        k32.SetFileAttributesW(str(path), attrs & ~0x20)
