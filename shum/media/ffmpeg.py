"""FFmpeg/FFprobe as external programs (installed by the user, e.g. winget Gyan.FFmpeg).

Only fixed argument lists are passed (no shell), so file names can never become commands.
"""

from __future__ import annotations

import glob
import json
import os
import shutil
import subprocess
from dataclasses import dataclass
from pathlib import Path

NO_WINDOW = 0x08000000 if os.name == "nt" else 0  # no console window popping up
BELOW_NORMAL = 0x00004000 if os.name == "nt" else 0


class MediaError(Exception):
    """Message in Portuguese."""


def _find(name: str) -> str:
    p = shutil.which(name)
    if p:
        return p
    local = os.environ.get("LOCALAPPDATA", "")
    hits = glob.glob(os.path.join(local, "Microsoft", "WinGet", "Packages", "*FFmpeg*", "*", "bin", f"{name}.exe"))
    if hits:
        return sorted(hits)[-1]
    raise MediaError(f"{name} não encontrado. Instale o FFmpeg em “Programas extras” (um clique).")


def ffmpeg() -> str:
    return _find("ffmpeg")


def ffprobe() -> str:
    return _find("ffprobe")


def run(args: list[str], timeout: float = 3600, cancel=None) -> subprocess.CompletedProcess:
    """Run a tool; raises MediaError with the last lines of its error output."""
    # always below normal priority: when the PC is busy Windows gives the other programs (and this window) the
    # time first, and the conversion takes every core again once the PC is free; nothing for the user to set
    flags = NO_WINDOW | BELOW_NORMAL
    proc = subprocess.Popen(args, stdout=subprocess.PIPE, stderr=subprocess.PIPE, stdin=subprocess.DEVNULL,
                            creationflags=flags)
    try:
        if cancel is None:
            out, err = proc.communicate(timeout=timeout)
        else:
            waited = 0.0
            while True:
                try:
                    out, err = proc.communicate(timeout=0.5)
                    break
                except subprocess.TimeoutExpired:
                    waited += 0.5
                    if cancel() or waited > timeout:
                        proc.kill()
                        proc.communicate()
                        raise MediaError("Cancelado" if cancel() else "Tempo esgotado") from None
    except subprocess.TimeoutExpired:
        proc.kill()
        proc.communicate()
        raise MediaError("Tempo esgotado") from None
    if proc.returncode != 0:
        tail = err.decode("utf-8", "replace").strip().splitlines()[-3:]
        raise MediaError("Falha no FFmpeg: " + " | ".join(tail))
    return subprocess.CompletedProcess(args, 0, out, err)


@dataclass
class Probe:
    duration: float
    width: int = 0
    height: int = 0
    fps: float = 0.0
    vcodec: str = ""
    acodec: str = ""
    has_audio: bool = False
    size: int = 0


def probe(path: str | os.PathLike) -> Probe:
    r = run([ffprobe(), "-v", "error", "-print_format", "json", "-show_format", "-show_streams", str(path)], 60)
    doc = json.loads(r.stdout or b"{}")
    fmt = doc.get("format") or {}
    p = Probe(float(fmt.get("duration") or 0), size=int(fmt.get("size") or 0))
    for s in doc.get("streams") or []:
        if s.get("codec_type") == "video" and not p.vcodec and not (s.get("disposition") or {}).get("attached_pic"):
            p.vcodec, p.width, p.height = s.get("codec_name", ""), int(s.get("width") or 0), int(s.get("height") or 0)
            num, _, den = str(s.get("avg_frame_rate") or s.get("r_frame_rate") or "0/1").partition("/")
            try:
                p.fps = float(num) / float(den or 1)
            except (ValueError, ZeroDivisionError):
                p.fps = 0.0
            if not p.duration:
                p.duration = float(s.get("duration") or 0)
        elif s.get("codec_type") == "audio" and not p.acodec:
            p.acodec, p.has_audio = s.get("codec_name", ""), True
            if not p.duration:
                p.duration = float(s.get("duration") or 0)
            if not p.duration:  # Ogg/Opus often keep the length only in tags
                tag = (s.get("tags") or {}).get("DURATION") or ""
                try:
                    h, m, sec = tag.split(":")
                    p.duration = int(h) * 3600 + int(m) * 60 + float(sec)
                except ValueError:
                    pass
    return p


def decode_mono(path: str | os.PathLike, rate: int = 8000, seconds: float | None = None):
    """Audio of any file as mono float32 samples (numpy array)."""
    import numpy as np

    args = [ffmpeg(), "-v", "error", "-i", str(path), "-vn", "-ac", "1", "-ar", str(rate)]
    if seconds:
        args += ["-t", f"{seconds:.3f}"]
    args += ["-f", "f32le", "-"]
    r = run(args, 600)
    return np.frombuffer(r.stdout, dtype=np.float32)


def mix_mono(paths: list[str], rate: int = 8000):
    """Sum of several stems (song.ogg + guitar.ogg + …) so sync sees the whole song."""
    import numpy as np

    parts = [decode_mono(p, rate) for p in paths]
    parts = [p for p in parts if len(p)]
    if not parts:
        raise MediaError("Áudio vazio")
    n = max(len(p) for p in parts)
    out = np.zeros(n, dtype=np.float32)
    for p in parts:
        out[:len(p)] += p
    return out
