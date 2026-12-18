"""The same loudness for every track the player plays (like music apps' "normalize volume").

The first seconds of a track are measured with FFmpeg's EBU R128 meter (integrated loudness, LUFS); a track louder
than the target is turned down to it. A quieter one is left as it is (turning up could distort it). Stems of one
chart are measured mixed together, as they sound. Each chart is measured once: the answers are kept on disk
(volume.json), and the library is measured in the background after it is read, so a click plays at once."""

from __future__ import annotations

import json
import os
import re
import subprocess
import threading

TARGET = -20.0  # LUFS: low enough that nearly every chart can reach it (the player never goes above 100%)
SECONDS = 15
_cache: dict[tuple, float] = {}
_disk: dict[str, float] | None = None
_lock = threading.Lock()
_warming = {"on": False}


def _disk_file() -> str:
    from ..core.config import app_data_dir

    return str(app_data_dir() / "volume.json")


def _disk_key(sources: list[str], seconds: int) -> str:
    """Files on the PC only (an online preview's link changes every time); a changed file is measured again."""
    if any(s.startswith(("http:", "https:")) for s in sources):
        return ""
    try:
        return "|".join(f"{s}:{os.stat(s).st_mtime_ns}" for s in sources) + f"#{seconds}"
    except OSError:
        return ""


def _load() -> dict[str, float]:
    global _disk
    if _disk is None:
        try:
            with open(_disk_file(), encoding="utf-8") as f:
                _disk = {k: float(v) for k, v in json.load(f).items()}
        except (OSError, ValueError, AttributeError):
            _disk = {}
    return _disk


def _save() -> None:
    with _lock:
        try:
            tmp = _disk_file() + ".tmp"
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(_load(), f)
            os.replace(tmp, _disk_file())
        except OSError:
            pass


def known(sources: list[str], seconds: int = SECONDS) -> float | None:
    """The loudness already measured (this session or before), without measuring."""
    got = _cache.get((tuple(sources), seconds))
    if got is None:
        k = _disk_key(sources, seconds)
        got = _load().get(k) if k else None
    return got


def loudness(sources: list[str], ffmpeg: str, seconds: int = SECONDS, low: bool = False) -> float | None:
    """Integrated loudness (LUFS) of the first `seconds` of the sources played together; None if unknown.
    low: below-normal priority (the background measuring never slows the PC down)."""
    key = (tuple(sources), seconds)
    got = known(sources, seconds)
    if got is not None:
        _cache[key] = got
        return got
    cmd = [ffmpeg, "-hide_banner", "-nostats"]
    for s in sources:
        cmd += ["-t", str(seconds), "-i", s]
    n = len(sources)
    if n > 1:
        mix = "".join(f"[{i}:a]" for i in range(n)) + f"amix=inputs={n}:normalize=0,ebur128[out]"
        cmd += ["-filter_complex", mix, "-map", "[out]"]
    else:
        cmd += ["-af", "ebur128"]
    cmd += ["-f", "null", "-"]
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=30,
                           creationflags=0x08000000 | (0x00004000 if low else 0))
    except (OSError, subprocess.SubprocessError):
        return None
    found = re.findall(r"I:\s*(-?\d+(?:\.\d+)?) LUFS", r.stderr or "")
    if not found:
        return None
    value = float(found[-1])  # the summary at the end
    if value < -70:  # silence: nothing to measure
        return None
    _cache[key] = value
    k = _disk_key(sources, seconds)
    if k:
        _load()[k] = value
        if not low:
            _save()
    return value


def warm(groups: list[list[str]], ffmpeg: str) -> None:
    """Measures, one after the other at low priority, every chart not measured yet (once per library read)."""
    if _warming["on"] or not ffmpeg:
        return
    todo = [g for g in groups if g and known(g) is None]
    if not todo:
        return
    _warming["on"] = True

    def run():
        try:
            for i, g in enumerate(todo, 1):
                loudness(g, ffmpeg, low=True)
                if i % 25 == 0:
                    _save()
            _save()
        finally:
            _warming["on"] = False
    threading.Thread(target=run, daemon=True).start()


def scale(lufs: float | None, fallback: float = 1.0) -> float:
    """The volume factor that brings a track to TARGET (the stems measured together, as they sound: no extra cut
    for many stems). Unknown loudness: `fallback`."""
    if lufs is None:
        return fallback
    return max(0.05, min(1.0, 10 ** ((TARGET - lufs) / 20)))

