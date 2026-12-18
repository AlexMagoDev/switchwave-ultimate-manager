"""User settings stored as JSON in %APPDATA%. Written atomically."""

from __future__ import annotations

import json
import os
import tempfile
from dataclasses import asdict, dataclass, field, fields
from pathlib import Path


def app_data_dir() -> Path:
    base = os.environ.get("SHUM_DATA_DIR") or os.path.join(
        os.environ.get("APPDATA", str(Path.home())), "SwitchHeroUltimateManager"  # old name kept on purpose: data of earlier versions
    )
    p = Path(base)
    p.mkdir(parents=True, exist_ok=True)
    return p


def screen_fit_scale() -> int:
    """The size of the screens that fits this monitor, in %: they were drawn for about 1600×1000 (in Windows' own
    scaled points, so the Windows zoom counts too); a smaller screen gets them smaller in steps of 5%, never under
    75% (smaller text is hard to read). Read before the window exists: no Qt here."""
    if os.name != "nt":
        return 100
    try:
        import ctypes

        u = ctypes.windll.user32
        dpi = u.GetDpiForSystem() or 96  # 96 when this process is not DPI-aware: the sizes are already scaled
        from ctypes import wintypes

        r = wintypes.RECT()  # the screen without the taskbar: the height the window really gets
        if u.SystemParametersInfoW(0x30, 0, ctypes.byref(r), 0):  # SPI_GETWORKAREA
            w, h = (r.right - r.left) * 96 / dpi, (r.bottom - r.top) * 96 / dpi
        else:
            w, h = u.GetSystemMetrics(0) * 96 / dpi, u.GetSystemMetrics(1) * 96 / dpi
    except Exception:
        return 100
    if w <= 0 or h <= 0:
        return 100
    fit = min(1.0, w / 1600, h / 1000)
    return max(75, int(fit * 100 + 1e-6) // 5 * 5)


@dataclass
class Settings:
    game: str = ""  # switch | clonehero ("" until the user picks it on the start page)
    tour_done: bool = False  # the guided tour was seen (or skipped) once; Configurações shows it again
    setup_done: bool = False  # first steps on the start page finished (can be shown again in Settings)
    library_path: str = ""
    temp_path: str = ""
    theme: str = "dark"  # dark | light
    language: str = ""  # pt | en | es; "" = not chosen yet (the first of the Primeiros passos)
    update_auto: bool = True  # look for a new SwitchWave on GitHub when it opens (once a day) and get it
    update_checked: str = ""  # the day of the last look (YYYY-MM-DD)
    menu_pinned: bool = False  # the side menu always open; off: a strip of icons that opens under the mouse
    ui_scale: int = 0  # size of every screen in %: 0 = automatic (screen_fit_scale), else 100/90/80/70 (at start)
    large_video_mb: int = 20
    simulation: bool = False  # preview everything, write nothing
    intro: bool = True  # pick animation when the program opens
    intro_sound: bool = True  # guitar lick with it
    greeting_gender: str = "m"  # the Início jokes: "m" Bem-vindo (default) or "f" Bem-vinda
    sounds: bool = True  # the guitar note of the notices
    sound_style: str = "suave"  # the start/end sounds of tasks: "suave", "guitarra" or "sino" (off: sounds False)
    sound_suave_v1: bool = False  # once: copies from older versions (another default then) start on "suave" too
    opened_before: bool = False  # Início says "Bem-vindo!" the first time, then a different joke each start
    last_greeting: str = ""
    wanted_difficulties: list[str] = field(default_factory=lambda: ["E", "M", "H", "X"])
    spotify_client_id: str = ""  # public id of the user's own Spotify app (not a secret)
    spotify_use_login: bool = False  # off: the app never touches a Spotify account (public pages only)
    use_musicbrainz: bool = True  # official romaji/English names; sends only titles and artist names
    video_preset: str = "480p-700"
    video_custom: list[int] = field(default_factory=lambda: [480, 500, 30])  # height, kbps, max fps
    video_max_mb: int = 0  # 0 = no limit per video
    video_two_pass: bool = False
    chartgen_path: str = ""  # folder of the user's chartgen install (has .venv and chartgen/)
    chartgen_cpu_only: bool = False
    chartgen_out: str = ""  # where AI charts are saved; "" = the library (the game sees them there)
    chartgen_parts: bool = False  # also bass and keys (one more chartgen run each)
    chartgen_video: bool = False  # download the music video right after the AI chart is installed
    chartgen_fast: bool = True  # old setting (fast was the default), no longer read
    chartgen_mode: str = "normal"  # "normal" (recommended: better charts) or "fast"  # Demucs stems + LRCLIB lyrics only (no Whisper): much faster
    favorites: list[str] = field(default_factory=list)  # folder names with the heart (the songs are not touched)
    wishlist: list[dict] = field(default_factory=list)  # songs not installed with the heart: title, artist, cover
    economy: bool = False  # lower priority and fewer threads for conversions (§19)
    export_mode: str = "folder"  # folder | ftp (§21)
    export_ch_path: str = ""  # Clone Hero Songs folder on the PC
    videos_path: str = ""  # folder the Videos page reads and writes ("" = the library)
    export_path: str = ""  # microSD card, its songs folder, or a test folder
    export_ftp_host: str = ""
    export_ftp_port: int = 5000

    @classmethod
    def load(cls, path: Path | None = None) -> "Settings":
        path = path or app_data_dir() / "config.json"
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return cls()
        known = {f.name for f in fields(cls)}
        data.pop("use_musicbrainz", None)
        if not data.get("sound_suave_v1"):  # once, for copies from older versions: the default "suave"
            data["sound_style"], data["sound_suave_v1"] = "suave", True
        data.pop("simulation", None)  # the simulation mode left the program: a copy that had it on writes again
        data.pop("videos_path", None)  # one folder for every tab (the Videos tab had its own, read at each start)  # the search sources always work: no longer a choice (old "off" undone)
        return cls(**{k: v for k, v in data.items() if k in known})

    def save(self, path: Path | None = None) -> None:
        path = path or app_data_dir() / "config.json"
        path.parent.mkdir(parents=True, exist_ok=True)
        fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=".config-", suffix=".tmp")
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(asdict(self), f, ensure_ascii=False, indent=2)
        os.replace(tmp, path)
