"""Full chart generation from an audio file with chartgen (github.com/ErnestSarna/chartgen, MIT).

chartgen is a separate install made by the user (install.bat in its folder creates `.venv`, ~3 GB of
packages plus ~2.5 GB of models on first use), so this app never downloads it. We only:
  - find it in the folder the user chose (chartgen/__main__.py + .venv/Scripts/python.exe);
  - run `python -m chartgen <audio> -o <temp> --name … --artist …` (fixed argument list, no shell),
    with CUDA hidden when the user asks for CPU only;
  - take the song folder it writes ("Artist - Title [chartgen]/" with notes.chart, song.ini, audio)
    and install it like any package: game rules, new folder, journal, undo.
Audio: the user's own file, or (asked by the user on 2026-12-03) a YouTube link that chartgen downloads itself
with yt-dlp; the link is the official upload picked by media.video_search.find_audio and confirmed by the user.
Store previews (30 s) are never used.
"""

from __future__ import annotations

import html
import os
import re
import subprocess
import tempfile
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

from ..core.config import Settings
from ..install.installer import InstallResult, install_staged
from ..library.scanner import walk_song_folders

REPO = "https://github.com/ErnestSarna/chartgen"
AUDIO_EXT = {".mp3", ".ogg", ".opus", ".flac", ".wav", ".m4a", ".webm"}
# chartgen reads these only through ffmpeg in its own YouTube path; given directly, its last stage (writing the
# song's audio) cannot open them ("Format not recognised") and the generation never finishes. Same as chartgen
# does for its downloads: a 48 kHz stereo WAV first.
NEEDS_WAV = {".m4a", ".webm"}


def to_wav(src: Path, dst: Path) -> Path:
    from ..core.tools import NO_WINDOW, find_ffmpeg

    ff = find_ffmpeg()
    if not ff:
        raise ChartgenError("Falta o FFmpeg para preparar o áudio. Instale em Programas extras.")
    r = subprocess.run([ff, "-y", "-v", "error", "-i", str(src), "-vn", "-ac", "2", "-ar", "48000", str(dst)],
                       capture_output=True, text=True, creationflags=NO_WINDOW)
    if r.returncode != 0 or not dst.is_file():
        raise ChartgenError("Não consegui preparar o áudio: " + (r.stderr or "")[-300:])
    return dst
NO_WINDOW = 0x08000000 if os.name == "nt" else 0
BELOW_NORMAL = 0x00004000 if os.name == "nt" else 0
BOOT = ("import runpy\ntry:\n    import sklearn.base\nexcept ImportError:\n    pass\n"
        "runpy.run_module('chartgen', run_name='__main__', alter_sys=True)")


def gpu_env(amd: bool) -> dict:
    """AMD cards: PyTorch's fast attention for ROCm is switched off by default ("experimental"), so the stem
    separation (BS-RoFormer) fell back to the slow path. Switched on, one song went from 553 s to 97 s on an
    RX 9060 XT with the same result (measured 2026-12-12). NVIDIA and CPU need nothing."""
    return {"TORCH_ROCM_AOTRITON_ENABLE_EXPERIMENTAL": "1"} if amd else {}
AI_MARK = {"shum_generated_diffs": "Guitar:EMHX", "shum_generated_by": "chartgen (gerado do áudio por IA)"}


# chartgen's code (MIT, github.com/ErnestSarna/chartgen v1.0.0), shipped inside the program and fixed here: it
# leaves as soon as it is done, and its last stage reads any audio ffmpeg reads. Its heavy libraries (PyTorch…)
# stay outside, installed only for whoever generates charts. See third_party/chartgen/LICENSE.
CODE = Path(__file__).resolve().parents[1] / "third_party" / "chartgen"


@dataclass
class ChartgenInstall:
    folder: Path
    python: str
    python_amd: str = ""  # .venv-amd (AMD's ROCm PyTorch), when prepared and checked


def find_chartgen(folder: str | os.PathLike | None, default: bool = True) -> ChartgenInstall | None:
    """The configured folder, else the program's own install folder: an empty or old setting never makes an
    installed chartgen look missing (the user saw "instale o chartgen" with it installed)."""
    from ..core.tools import amd_python, gen_python, tools_dir

    own = (gen_python() or amd_python()) if default else ""
    if own and (CODE / "chartgen" / "__main__.py").is_file():  # installed by the program, with no window
        return ChartgenInstall(CODE, own, amd_python())
    places = [Path(folder)] if folder else []
    if default:
        from ..core.tools import old_tools_dir

        places += [d / "chartgen" for d in (tools_dir(), old_tools_dir()) if d]
    for f in places:
        if not (f / "chartgen" / "__main__.py").is_file():
            continue
        py = next((p for v in (".venv", "venv") if (p := f / v / "Scripts" / "python.exe").is_file()), None)
        if py:  # its Python and libraries; the code that runs is the program's own copy, when it has one
            return ChartgenInstall(CODE if (CODE / "chartgen" / "__main__.py").is_file() else f, str(py),
                                   amd_python(f))
    return None


def has_nvidia() -> bool:
    """nvidia-smi answers only when an NVIDIA driver is installed."""
    try:
        r = subprocess.run(["nvidia-smi", "-L"], capture_output=True, timeout=10, creationflags=NO_WINDOW)
        return r.returncode == 0 and b"GPU" in r.stdout
    except (OSError, subprocess.TimeoutExpired):
        return False


def chartgen_info_html(settings: Settings | None = None) -> str:
    cg = find_chartgen(settings.chartgen_path if settings else "")
    if cg:
        return "Gerador pronto para usar."
    return ("Instale uma vez. Depois, cada música leva poucos minutos com placa de vídeo, ou uns "
            "20 min só com o processador.")


class ChartgenError(Exception):
    """Message in Portuguese."""


def is_youtube(text: str) -> bool:
    """Only plain video links reach chartgen (no playlists, no other sites, nothing that looks like an option)."""
    import re

    return bool(re.fullmatch(r"https://www\.youtube\.com/watch\?v=[A-Za-z0-9_-]{6,20}", text))


def _kill_tree(proc) -> None:
    """Ends chartgen and every process it started (taskkill /T), not just the top one."""
    if os.name == "nt":
        subprocess.run(["taskkill", "/PID", str(proc.pid), "/T", "/F"], capture_output=True, timeout=30,
                       creationflags=NO_WINDOW)
    proc.kill()
    proc.wait()


def run_chartgen(cg: ChartgenInstall, audio: str | os.PathLike, out_dir: str | os.PathLike, name: str,
                 artist: str, cpu_only: bool = False, economy: bool = False, fast: bool = False,
                 timeout: float = 40 * 60, lyrics: bool = True,
                 cancel: Callable[[], bool] | None = None, log: Callable[[str], None] | None = None,
                 stage: Callable[[int], None] | None = None) -> Path:
    """Returns the song folder chartgen wrote inside out_dir."""
    if is_youtube(str(audio)):
        # the program downloads the sound itself, with its own up-to-date yt-dlp: chartgen's copy gets old and
        # YouTube refuses it (403, "Requested format is not available"), which failed the whole generation
        import shutil

        from ..media.video_search import download_audio

        tmp = tempfile.mkdtemp(prefix="swgen_")
        try:
            if log:
                log("Baixando o áudio do YouTube…")
            try:
                got = Path(download_audio(str(audio), tmp))
            except Exception as e:  # noqa: BLE001 - yt-dlp raises many kinds; the user gets one clear message
                raise ChartgenError("Não consegui baixar o áudio do YouTube (" + str(e).splitlines()[0][:200] +
                                    "). Tente de novo ou use um arquivo de áudio seu.") from e
            named = to_wav(got, got.with_name((name or "audio")[:80].translate(
                str.maketrans('<>:"/\\|?*', "_________")) + ".wav"))
            return run_chartgen(cg, named, out_dir, name, artist, cpu_only, economy, fast, timeout, lyrics,
                                cancel, log, stage)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)
    else:
        audio = Path(audio)
        if audio.suffix.lower() not in AUDIO_EXT or not audio.is_file():
            raise ChartgenError("Escolha um arquivo de áudio (mp3, ogg, opus, flac, wav ou m4a)")
        if audio.suffix.lower() in NEEDS_WAV:
            import shutil

            tmp = tempfile.mkdtemp(prefix="swgen_")
            try:
                wav = to_wav(audio, Path(tmp) / (audio.stem + ".wav"))
                return run_chartgen(cg, wav, out_dir, name, artist, cpu_only, economy, fast, timeout, lyrics,
                                    cancel, log, stage)
            finally:
                shutil.rmtree(tmp, ignore_errors=True)
        src, stem = str(audio), audio.stem
    python = cg.python_amd if cg.python_amd and not cpu_only else cg.python  # AMD card: its own environment
    # BOOT instead of "-m chartgen": scikit-learn is loaded before chartgen starts its threads. Two threads loading
    # it at once failed ("partially initialized module sklearn.base") and chartgen silently skipped the
    # followed-instrument analysis (measured 2026-12-12: every run on the AMD card lost it).
    args = [python, "-c", BOOT, src, "-o", str(out_dir), "--name", name or stem,
            "--artist", artist or "Unknown"]
    env = dict(os.environ)
    env.update(gpu_env(python == cg.python_amd and not cpu_only))
    if cpu_only:
        env["CUDA_VISIBLE_DEVICES"] = ""  # torch then sees no GPU
        env["HIP_VISIBLE_DEVICES"] = ""
    env["PYTHONIOENCODING"] = "utf-8"
    env["PYTHONUNBUFFERED"] = "1"  # each "[k/6]" line reaches the program when it is printed
    if fast:
        # chartgen's own switches: Demucs (~8 s a song on a GPU) instead of BS-RoFormer (~40 s, far slower on a
        # CPU), and lyrics only from LRCLIB (no Whisper transcription). Slightly lower quality, much faster.
        env["CHARTGEN_STEMS"] = "demucs"
        if lyrics:
            args += ["--lyric-source", "online"]
    if not lyrics:  # a bass or piano stem has no words
        args += ["--no-lyrics"]
    if is_youtube(src):  # chartgen's yt-dlp needs Deno/Node (YouTube signatures) and FFmpeg: the app's own copies
        from ..core.tools import find_deno, find_ffmpeg

        extra = [os.path.dirname(p) for p in (find_deno(), find_ffmpeg()) if p]
        env["PATH"] = os.pathsep.join(extra + [env.get("PATH", "")])
    flags = NO_WINDOW | BELOW_NORMAL  # yields to the PC when it is busy, full speed when it is free
    with tempfile.TemporaryFile() as errf:
        proc = subprocess.Popen(args, cwd=cg.folder, env=env, stdout=errf, stderr=subprocess.STDOUT,
                                stdin=subprocess.DEVNULL, creationflags=flags)
        start = time.monotonic()
        seen = 0
        done_at = 0.0  # chartgen printed "done -> folder" but its process may never exit (measured 2026-12-12: the
        # song folder was complete and python.exe sat there for good; the program waited on it until the timeout)
        while proc.poll() is None:
            if done_at and time.monotonic() - done_at > 15:
                _kill_tree(proc)
                break
            if (cancel and cancel()) or time.monotonic() - start > timeout:
                _kill_tree(proc)
                raise ChartgenError("Cancelado" if cancel and cancel() else
                                    f"A geração passou de {int(timeout // 60)} min e foi interrompida")
            time.sleep(0.5)
            if not done_at and _said_done(errf):
                done_at = time.monotonic()
            if stage is not None:  # chartgen prints "[k/6] …" at each step: the program follows it
                k = _last_stage(errf)
                if k > seen:
                    seen = k
                    stage(k)
        errf.seek(0)
        tail = errf.read()[-4000:].decode("utf-8", "replace").strip().splitlines()
    if log:
        for line in tail[-20:]:
            log(line)
    if proc.returncode != 0 and not done_at:
        hint = " (não conseguiu baixar do YouTube? Use um arquivo de áudio seu)" if is_youtube(src) else ""
        raise ChartgenError("O chartgen falhou: " + " | ".join(tail[-3:]) + hint)
    found = [f.path for f in walk_song_folders(out_dir)]
    if len(found) != 1:
        raise ChartgenError("O chartgen terminou, mas não encontrei a pasta da música gerada")
    return Path(found[0])


def _said_done(f) -> bool:
    try:
        end = f.seek(0, os.SEEK_END)
        f.seek(max(0, end - 6000))
        tail = f.read()
        f.seek(0, os.SEEK_END)
    except (OSError, ValueError):
        return False
    return b"done -> " in tail


def _last_stage(f) -> int:
    """The last "[k/6]" chartgen wrote so far. The file is shared with chartgen (same handle, same position), so
    it is read with os.pread-like care: the position is put back where chartgen writes (the end)."""
    try:
        end = f.seek(0, os.SEEK_END)
        f.seek(max(0, end - 6000))
        tail = f.read().decode("utf-8", "replace")
        f.seek(0, os.SEEK_END)
    except (OSError, ValueError):
        return 0
    found = re.findall(r"\[(\d)/6\]", tail)
    return int(found[-1]) if found else 0


AI_FOLDERS: set[str] = set()  # folder names (lower case) of library songs made by the AI, renewed at each scan


def is_ai_song(s: dict) -> bool:
    """A library song made by chartgen: the program's mark in song.ini, or chartgen's own "[chartgen]" name."""
    ini = s.get("ini_values") or {}
    named = (s.get("folder_name", "") + (s.get("name") or "")).lower()
    return ("chartgen" in ini.get("shum_generated_by", "") or "[chartgen]" in named or "ia chartgen" in named
            or "chartgen" in (s.get("charter") or "").lower())


def is_ai_folder(folder: str) -> bool:
    """A library folder (name or full path) whose song the AI made."""
    return bool(folder) and Path(folder).name.lower() in AI_FOLDERS


def ai_generated(songs: list[dict]) -> list[dict]:
    """Library songs made by chartgen: the program's mark in song.ini, or chartgen's own "[chartgen]" name/charter
    (folders generated before the mark existed). Newest first; each gets "generated_at" ("" when unknown)."""
    out = []
    for s in songs:
        ini = s.get("ini_values") or {}
        named = (s.get("folder_name", "") + (s.get("name") or "")).lower()
        made = ("chartgen" in ini.get("shum_generated_by", "") or "[chartgen]" in named or "ia chartgen" in named
                or "chartgen" in (s.get("charter") or "").lower())
        if made:
            when = ini.get("shum_generated_at", "")
            if not when:
                try:
                    import datetime

                    when = datetime.datetime.fromtimestamp(os.path.getmtime(s["folder"])).strftime("%Y-%m-%d %H:%M")
                except (OSError, KeyError):
                    when = ""
            out.append({**s, "generated_at": when})
    return sorted(out, key=lambda s: s["generated_at"], reverse=True)


def add_cover(song_dir: Path, url: str, name: str = "", artist: str = "", get=None, find=None,
              audio: str = "") -> bool:
    """album.jpg/png for the generated song: the cover the user saw when choosing it (`url`), else the song's
    cover on Deezer/iTunes. chartgen only looks inside the audio file (a WAV has none), so its songs came without
    one. Best effort: no cover never stops the song from being installed."""
    from ..library.scanner import COVER_NAMES
    from ..providers.http import get_bytes
    from ..providers.preview import find_hd_cover, hd_cover

    if any((Path(song_dir) / n).is_file() for n in COVER_NAMES):
        return True
    data = cover_bytes(url, name, artist, get, find, audio)  # the chosen picture; if it fails, looked up by name
    if not image_ext(data):  # nothing anywhere (someone talking, a recording of one's own): a cover drawn here
        from .cover_art import generic_cover

        data = generic_cover(name)
    ext = image_ext(data)
    if not ext:
        return False
    (Path(song_dir) / f"album{ext}").write_bytes(data)
    return True


def image_ext(data: bytes) -> str:
    return ".jpg" if data[:3] == b"\xff\xd8\xff" else ".png" if data[:8] == b"\x89PNG\r\n\x1a\n" else ""


def file_tags(audio: str) -> tuple[bytes, str, str]:
    """What an audio file of the PC says about itself: the picture inside it (mp3, flac, m4a) and its title and
    artist tags. (b"", "", "") when there are none or FFmpeg is missing."""
    import json

    from ..media.ffmpeg import ffmpeg, ffprobe, run

    title = artist = ""
    try:
        doc = json.loads(run([ffprobe(), "-v", "error", "-show_entries",
                              "format_tags=title,artist:stream_tags=title,artist", "-of", "json", audio],
                             timeout=30).stdout or b"{}")
        tags: dict[str, str] = {}
        for part in [doc.get("format") or {}, *(doc.get("streams") or [])]:
            for k, v in (part.get("tags") or {}).items():
                tags.setdefault(k.lower(), str(v).strip())
        title, artist = tags.get("title", ""), tags.get("artist", "")
    except Exception:  # noqa: BLE001 - no tags: the other ways
        pass
    pic = b""
    try:
        out = run([ffmpeg(), "-v", "error", "-i", audio, "-an", "-frames:v", "1", "-c:v", "mjpeg",
                   "-f", "image2pipe", "-"], timeout=60).stdout
        pic = out if image_ext(out) else b""
    except Exception:  # noqa: BLE001 - no picture inside
        pass
    return pic, title, artist


def youtube_thumbs(link: str) -> list[str]:
    """The picture YouTube shows for a video (the big one, then the one every video has)."""
    import re

    m = re.search(r"[?&]v=([A-Za-z0-9_-]{6,20})", link or "")
    return [f"https://i.ytimg.com/vi/{m.group(1)}/{n}.jpg" for n in ("maxresdefault", "hqdefault")] if m else []


def cover_bytes(url: str, name: str, artist: str, get=None, find=None, audio: str = "") -> bytes:
    """A song's picture: `url` first (its HD size, then as given); for a file of the PC the picture inside it,
    then Deezer/iTunes by its title/artist tags; then Deezer/iTunes by title and artist ("[chartgen]" and
    "IA Chartgen" left out); for a YouTube link, at last, the video's own picture. b"" when there is none."""
    import re

    from ..providers.http import get_bytes
    from ..providers.preview import find_hd_cover, hd_cover

    get = get or get_bytes
    name = re.sub(r"\s*(\[chartgen\]|ia chartgen)\s*$", "", name or "", flags=re.I).strip()
    tries: list = [hd_cover(url), url] if url else []
    local = bool(audio) and not is_youtube(audio) and Path(audio).is_file()
    if local:
        pic, t_name, t_artist = file_tags(audio)
        if pic:
            return pic
        if t_name and (t_name, t_artist) != (name, artist):
            tries.append((t_name, t_artist))  # the file's tags: the song's real names, whatever it is called
    tries.append((name, artist))  # by name
    tries += youtube_thumbs(audio) if audio and is_youtube(audio) else []
    for u in dict.fromkeys(tries):
        try:
            if isinstance(u, tuple):
                u = (find or find_hd_cover)(*u) if u[0] else ""
            data = get(u, max_bytes=8 << 20) if u else b""
        except Exception:  # noqa: BLE001 - try the next way
            continue
        if image_ext(data):
            return data
    return b""


def game_name(text: str, official=None) -> str:
    """The same name in letters the game can draw: the Latin one it already has beside it, else the official one
    (official(text) -> names, for artists), else as it sounds."""
    from ..matching.japanese import _latin_beside, auto_romaji, has_japanese, needs_fix, to_ascii

    if not needs_fix(text):
        return text
    latin = _latin_beside(text)
    if not latin and official is not None:
        for wait in (0, 2, 4):  # (a busy moment of the site: asked again)
            time.sleep(wait)
            try:
                latin = next((a for a in official(text) if a.isascii()), "")
                break
            except Exception:  # noqa: BLE001 - offline: read by the program itself
                continue
    return latin or to_ascii(auto_romaji(text) if has_japanese(text) else text) or text


def install_generated(journal, root: str, song_dir: Path, label: str, known_md5: dict[str, str],
                      simulate: bool = False, parts: str = "", source: tuple[str, str] = ("", ""),
                      into: str = "", genre: str = "", anime: str = "") -> InstallResult:
    """anime: which one the song is from, when it is known (Modo Anime, a playlist): kept in song.ini for the cards."""
    from ..formats.songini import ANIME_KNOWN
    from ..matching.japanese import ORIGINAL_ARTIST_KEY, ORIGINAL_NAME_KEY, needs_fix

    def mark(values: dict[str, str]) -> dict[str, str]:
        import datetime

        # song.ini keys the game ignores; the program reads them for the "Geradas por IA" list
        diffs = AI_MARK["shum_generated_diffs"] + parts  # e.g. ",Bass:EMHX,Keys:EMHX"
        out = {**AI_MARK, "shum_generated_diffs": diffs,
               "shum_generated_at": datetime.datetime.now().strftime("%Y-%m-%d %H:%M")}
        if source and source[0]:  # the song's real names, whatever it was saved as (cover, metadata lookups)
            out["shum_source_title"], out["shum_source_artist"] = source[0], source[1] or ""
        if genre and values.get("genre", "").strip().lower() in ("", "unknown", "unknown genre"):
            out["genre"] = genre
        if anime:
            out[ANIME_KNOWN] = anime
            if (out.get("genre") or values.get("genre", "")).strip().lower() in ("", "unknown", "unknown genre"):
                out["genre"] = "Anime"
        for key, kept in (("name", ORIGINAL_NAME_KEY), ("artist", ORIGINAL_ARTIST_KEY)):
            if needs_fix(values.get(key, "")):  # letters the game draws as "?"
                out[key], out[kept] = game_name(values[key]), values[key]
        return out

    # copy-free: install_staged reads the folder and writes the files through the journal
    return install_staged(journal, Path(root), song_dir, label, "chartgen (IA)", known_md5, False, simulate,
                          ini_update=mark, into=into or None)
