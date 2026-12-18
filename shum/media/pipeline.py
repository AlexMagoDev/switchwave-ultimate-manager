"""Video for one song: download (or take a file) -> sync with the chart audio -> compress ->
write video.webm + video_start_time through the journal (undoable).

Everything heavy happens in a private temporary folder; the library only receives the final,
verified file. An existing video.webm is backed up before it is replaced; other video files
(e.g. video.mp4, which the game ignores) are never deleted here.
"""

from __future__ import annotations

import os
import shutil
import tempfile
from dataclasses import dataclass, field
from pathlib import Path

from ..core.safewrite import Journal, SafeWriteError, file_sha1
from ..library.edit import plan_ini_edit, validator
from .encode import Preset, encode_webm
from .ffmpeg import MediaError, decode_mono, mix_mono, probe
from .sync import RATE, SyncResult, find_offset


@dataclass
class PreparedVideo:
    folder: str  # song folder in the library
    webm: str  # finished file in the temp folder
    video_start_ms: int
    sync: SyncResult | None
    size: int
    width: int
    height: int
    source: str  # "YouTube: <title>" or a file name
    notes: list[str] = field(default_factory=list)
    work_dir: str = ""

    def cleanup(self) -> None:
        if self.work_dir and Path(self.work_dir).name.startswith("shum-video-"):
            shutil.rmtree(self.work_dir, ignore_errors=True)


def cleanup_dir(path: str) -> None:
    if path and Path(path).name.startswith("shum-video-"):
        shutil.rmtree(path, ignore_errors=True)


def new_work_dir(temp_parent: str = "") -> str:
    base = temp_parent if temp_parent and Path(temp_parent).is_dir() else None
    return tempfile.mkdtemp(prefix="shum-video-", dir=base)


def song_audio(song: dict) -> list[str]:
    return [os.path.join(song["folder"], a) for a in song.get("audio_files") or []
            if os.path.isfile(os.path.join(song["folder"], a))]


def prepare(song: dict, picture: str, sound: str, preset: Preset, work_dir: str, source: str,
            trim: bool = True, cancel=None, stage=None) -> PreparedVideo:
    """picture: the downloaded/local video; sound: audio of the same video (may be the same file)."""
    notes = []
    stems = song_audio(song)
    if not stems:
        raise MediaError("A música não tem áudio para sincronizar")
    if stage:
        stage("Sincronizando com o áudio do chart…")
    sync = None
    offset_ms = 0
    try:
        chart = mix_mono(stems, RATE)
        vid = decode_mono(sound, RATE)
        sync = find_offset(chart, vid)
        audio_s = len(chart) / RATE
    except MediaError as e:
        notes.append(f"sincronização não feita: {e}")
        audio_s = (song.get("length_ms") or 0) / 1000
    if sync and sync.reliable:
        offset_ms = sync.offset_ms
        notes.append(f"sincronizado (confiança {sync.label}): vídeo {offset_ms / 1000:+.2f} s")
    elif sync:
        notes.append(f"sincronização {sync.label}: o vídeo pode ser de outra versão; começa junto com a música")
    start_s, dur_s = 0.0, 0.0
    if trim and sync and sync.reliable and audio_s:
        # keep only what the song can show (+2 s margin each side) to save space
        start_s = max(0.0, offset_ms / 1000 - 2)
        dur_s = audio_s + 4
        offset_ms -= int(round(start_s * 1000))
        if start_s > 0:
            notes.append(f"{start_s:.0f} s iniciais do vídeo cortados (não aparecem na música)")
    if stage:
        stage("Comprimindo o vídeo (VP8)…")
    out = os.path.join(work_dir, "video.webm")
    info = encode_webm(picture, out, preset, start_s, dur_s, cancel=cancel)
    if info["source_height"] and info["source_height"] < preset.height:
        notes.append(f"vídeo original tem só {info['source_height']}p (não foi ampliado)")
    notes += _limit_notes(preset, info)
    return PreparedVideo(song["folder"], out, offset_ms, sync, info["size"], info["width"], info["height"], source,
                         notes, work_dir)


def _limit_notes(p: Preset, info: dict) -> list[str]:
    out = []
    if info.get("kbps") and info["kbps"] < p.kbps:
        out.append(f"bitrate reduzido para {info['kbps']} kbps para caber em {p.max_mb:g} MB")
    if info.get("over_limit"):
        out.append(f"ficou um pouco acima de {p.max_mb:g} MB (o mínimo é 100 kbps)")
    return out


# ------------------------------------------------------------------ samples for the console

SAMPLE_PRESETS = ("360p-300", "480p-700", "720p-800")
_VIDEO_EXTS = (".webm", ".mp4", ".mkv", ".avi", ".mov", ".m4v", ".wmv", ".mpg", ".mpeg")


def sample_folder_name(song: dict, p: Preset) -> str:
    from ..core.paths import safe_folder_name

    return safe_folder_name(f"{song['folder_name']} (amostra {p.height}p {p.kbps}k)", 120)


def make_samples(song: dict, presets: list[Preset], work_dir: str, cancel=None, stage=None) -> list[PreparedVideo]:
    """Encode the song's current video once per preset (same sync), for side-by-side tests on the console."""
    out = []
    for p in presets:
        if stage:
            stage(f"Amostra {p.label}…")
        d = os.path.join(work_dir, p.id)
        os.makedirs(d, exist_ok=True)
        prep = compress_existing(song, p, d, cancel)
        prep.work_dir = ""  # the caller's work_dir is cleaned once at the end
        prep.source = p.label
        out.append(prep)
    return out


def apply_samples(journal: Journal, root: str, song: dict, samples: list[PreparedVideo], presets: list[Preset],
                  simulate: bool = False) -> tuple[str, list[str]]:
    """Each sample becomes a NEW song folder next to the original (chart, audio, cover copied; name tagged
    "[amostra 480p]"), so it can be played on the console. The original is never touched. Undo removes them."""
    from ..core.paths import ensure_inside
    from ..formats.songini import SongIni

    src = Path(song["folder"])
    files = [f for f in src.iterdir() if f.is_file() and not f.name.startswith(".")
             and f.suffix.lower() not in _VIDEO_EXTS]
    ini = next((f for f in files if f.name.lower() == "song.ini"), None)
    targets = [Path(root) / sample_folder_name(song, p) for p in presets]
    for t in targets:
        ensure_inside(root, t)
        if t.exists():
            raise SafeWriteError(f"Já existe uma pasta de amostra: {t.name} (restaure-a no Histórico primeiro)")
    if simulate:
        return "", [t.name for t in targets]
    bid = journal.new_batch(f"Amostras de vídeo: {song['folder_name']}", root)
    try:
        for t, p, prep in zip(targets, presets, samples):
            t.mkdir()
            for f in files:
                data = f.read_bytes()
                if f is ini:
                    doc = SongIni.parse_bytes(data)
                    doc.set("name", f"{doc.get('name') or song['folder_name']} [amostra {p.height}p {p.kbps}k]")
                    doc.set("video_start_time", str(prep.video_start_ms))
                    data = doc.to_bytes()
                journal.write(root, t / f.name, data, bid, f"amostra {p.label}", None)
            journal.write(root, t / "video.webm", Path(prep.webm).read_bytes(), bid, f"vídeo {p.label}", None)
    except (SafeWriteError, OSError):
        journal.restore_batch(bid)
        raise
    return bid, [t.name for t in targets]


def compress_existing(song: dict, preset: Preset, work_dir: str, cancel=None) -> PreparedVideo:
    """Re-encode the song's current video (any name) with the preset; its sync is kept."""
    src = os.path.join(song["folder"], song.get("video_file") or "")
    if not song.get("video_file") or not os.path.isfile(src):
        raise MediaError("A música não tem vídeo")
    try:
        vst = int(round(float((song.get("ini_values") or {}).get("video_start_time") or 0)))
    except ValueError:
        vst = 0
    out = os.path.join(work_dir, "video.webm")
    info = encode_webm(src, out, preset, cancel=cancel)
    notes = [f"antes {os.path.getsize(src) // 1024} KB, agora {info['size'] // 1024} KB"] + _limit_notes(preset, info)
    if song["video_file"].lower() != "video.webm":
        notes.append(f"{song['video_file']} continua na pasta (o jogo não o usa); apague quando quiser")
    return PreparedVideo(song["folder"], out, vst, None, info["size"], info["width"], info["height"],
                         song["video_file"], notes, work_dir)


def apply_video(journal: Journal, root: str, p: PreparedVideo, description: str, simulate: bool = False) -> str:
    """Write video.webm and video_start_time in one undoable batch. Returns the batch id ("" if simulated)."""
    folder = Path(p.folder)
    target = folder / "video.webm"
    existing = next((x for x in folder.iterdir() if x.name.lower() == "video.webm" and x.is_file()), None)
    if existing:
        target = existing
    old_sha = file_sha1(target) if existing else None
    plan = plan_ini_edit(folder, {"video_start_time": str(p.video_start_ms)})
    if plan.error:
        raise SafeWriteError(plan.error)
    if simulate:
        return ""
    data = Path(p.webm).read_bytes()
    check = probe(p.webm)
    if check.vcodec != "vp8" or check.has_audio:
        raise SafeWriteError("Vídeo novo inválido; nada foi alterado")
    bid = journal.new_batch(description, root)
    try:
        journal.write(root, target, data, bid, f"vídeo de {p.source}", old_sha)
        if plan.changes:
            journal.write(root, plan.file, plan.new_bytes, bid, f"song.ini: video_start_time = {p.video_start_ms}",
                          plan.old_sha1, validator(plan))
    except (SafeWriteError, OSError):
        journal.restore_batch(bid)  # all or nothing
        raise
    return bid
