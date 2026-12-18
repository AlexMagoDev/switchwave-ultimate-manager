"""Background video for Switch Hero: video.webm, VP8, no audio, never upscaled, ≤ 30 fps.

Presets from the spec (§ vídeos). The console decodes in software, so small and simple wins:
VP8 is the cheapest of the formats the game reads (VP8/VP9/AV1, COMPATIBILITY.md).
"""

from __future__ import annotations

import os
from dataclasses import dataclass, replace

from .ffmpeg import MediaError, ffmpeg, probe, run


@dataclass(frozen=True)
class Preset:
    id: str
    label: str
    height: int
    kbps: int
    fps: int = 30  # maximum; a source with fewer frames keeps its own rate
    max_mb: float = 0  # size limit per video (0 = none): lowers the bitrate of long videos
    two_pass: bool = False  # slower, spends the bits better

    def with_options(self, max_mb: float = 0, two_pass: bool = False) -> "Preset":
        return replace(self, max_mb=max(0.0, float(max_mb or 0)), two_pass=bool(two_pass))

    def kbps_for(self, seconds: float) -> int:
        """Bitrate actually used: the preset's, lowered when needed to stay under max_mb."""
        if self.max_mb and seconds > 0:
            fit = int(self.max_mb * 1024 * 1024 * 8 / 1000 / seconds / 1.03 * 0.97)
            return max(100, min(self.kbps, fit))
        return self.kbps


PRESETS = [
    # names anyone understands, from the smallest file to the best picture (the numbers stay in the tooltips)
    Preset("360p-300", "360p Baixa", 360, 300),
    Preset("480p-700", "480p Média", 480, 700),  # (the old "Muito boa"; 480p-500 and 720p-1000 left:
    Preset("720p-800", "720p Alta", 720, 800),             # three choices are enough, Personalizado does the rest)
    # the best picture: two passes keep 1080p clean at a modest bitrate (~12 MB a minute); may stutter on the Switch
    Preset("1080p-1600", "1080p Ultra", 1080, 1600),
]
DEFAULT_PRESET = "480p-700"  # a saved id that is gone falls back to this one


# the usual bitrate for each height, in line with the three presets (360p 300, 480p 700, 720p 800 kbps)
_AUTO_KBPS = ((144, 150), (240, 250), (360, 300), (480, 700), (720, 800), (1080, 1600))


def auto_kbps(height: int) -> int:
    """Personalizado: only the height is chosen; the bitrate follows it (straight line between the points above)."""
    pts = _AUTO_KBPS
    if height <= pts[0][0]:
        return pts[0][1]
    for (h0, k0), (h1, k1) in zip(pts, pts[1:]):
        if height <= h1:
            return int(round((k0 + (k1 - k0) * (height - h0) / (h1 - h0)) / 50) * 50) or k0
    return pts[-1][1]


def preset(pid: str, custom_height: int = 0, custom_kbps: int = 0, custom_fps: int = 30) -> Preset:
    if pid == "custom":
        h = max(144, min(1080, int(custom_height or 480)))  # above 720p may stutter on the console (Clone Hero: fine)
        k = max(100, min(3000, int(custom_kbps))) if custom_kbps else auto_kbps(h)
        f = max(10, min(30, int(custom_fps or 30)))
        return Preset("custom", f"{h}p · {k} kbps (personalizado)", h, k, f)
    for p in PRESETS:
        if p.id == pid:
            return p
    return next(p for p in PRESETS if p.id == DEFAULT_PRESET)


def estimate_bytes(p: Preset, seconds: float) -> int:
    return int(p.kbps_for(seconds) * 1000 / 8 * seconds * 1.03)


def encode_webm(src: str, dest: str, p: Preset, start_s: float = 0.0, duration_s: float = 0.0,
                cancel=None) -> dict:
    """Encode src -> dest (a new file). start/duration trim the parts the song never shows."""
    info = probe(src)
    if not info.vcodec:
        raise MediaError("O arquivo não tem imagem de vídeo")
    height = min(p.height, info.height or p.height)  # never upscale
    fps_filter = f",fps={p.fps}" if info.fps > p.fps + 0.5 else ""  # never raise the frame rate
    vf = f"scale=-2:{height}:flags=lanczos{fps_filter},format=yuv420p"
    head = [ffmpeg(), "-v", "error", "-y"]
    if start_s > 0:
        head += ["-ss", f"{start_s:.3f}"]
    head += ["-i", src]
    if duration_s > 0:
        head += ["-t", f"{duration_s:.3f}"]
    length = max(0.0, (info.duration or 0) - start_s)
    if duration_s:
        length = min(duration_s, length) if length else duration_s
    kb = p.kbps_for(length)
    # always two passes with alt-ref frames and a longer keyframe gap: measured on a 720p clip at 800 kbps, SSIM
    # 0.965 -> 0.984 (a much cleaner picture) with a slightly smaller file; about 20 s per minute of video
    enc = ["-map", "0:v:0", "-an", "-sn", "-dn", "-map_metadata", "-1", "-vf", vf,
           "-c:v", "libvpx", "-b:v", f"{kb}k", "-maxrate", f"{kb * 2}k", "-bufsize", f"{kb * 4}k",
           "-quality", "good", "-g", "240", "-auto-alt-ref", "1", "-lag-in-frames", "16",
           "-arnr-maxframes", "7", "-arnr-strength", "3", "-threads", str(max(1, min(8, (os.cpu_count() or 2))))]
    log = os.path.join(os.path.dirname(os.path.abspath(dest)), "vp8pass")
    run(head + enc + ["-cpu-used", "5", "-pass", "1", "-passlogfile", log, "-f", "webm", os.devnull],
        timeout=4 * 3600, cancel=cancel)  # the first pass only measures: fast
    run(head + enc + ["-cpu-used", "4", "-pass", "2", "-passlogfile", log, "-f", "webm", dest], timeout=4 * 3600,
        cancel=cancel)
    out = probe(dest)
    if out.vcodec != "vp8" or out.has_audio or not out.duration or out.height > p.height:
        raise MediaError("O vídeo convertido não passou na verificação")
    expected = info.duration - start_s if info.duration else 0
    if duration_s:
        expected = min(duration_s, expected) if expected else duration_s
    if expected > 0 and abs(out.duration - expected) > 1.5:
        raise MediaError("O vídeo convertido ficou com duração diferente; nada foi aplicado")
    return {"duration": out.duration, "width": out.width, "height": out.height, "size": out.size,
            "source_height": info.height, "kbps": kb,
            "over_limit": bool(p.max_mb and out.size > p.max_mb * 1024 * 1024 * 1.05)}
