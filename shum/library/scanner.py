"""Read-only library scanner.

Finds song folders with the same rules as Switch Hero 0.4 (`findSongs` in
src/song.cpp) and builds a diagnosis for each. It never writes, renames or deletes:
files are opened with "rb" only, folders are only listed.
"""

from __future__ import annotations

import hashlib
import os
import time
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Callable, Iterable, Iterator

from ..formats import MAX_FILE_BYTES, FormatError, decode_text
from ..formats.chart import parse_chart_text
from ..formats.midi import parse_midi_bytes
from ..formats.songini import SongIni, without_anime, without_mark
from ..formats.summary import INSTRUMENTS
from ..matching.japanese import ORIGINAL_ARTIST_KEY, ORIGINAL_NAME_KEY, needs_fix
from ..matching.normalize import match_key, strip_tags
from .issues import issue

MAX_DEPTH = 16
AUDIO_EXTS = (".opus", ".ogg", ".mp3", ".flac", ".wav")
# (stem file name, song.ini tag) in the game's order
STEMS = (
    ("song", "musicstream"), ("guitar", "guitarstream"), ("rhythm", "rhythmstream"),
    ("bass", "bassstream"), ("keys", "keysstream"), ("drums", "drumstream"),
    ("drums_1", "drumstream"), ("drums_2", "drum2stream"), ("drums_3", "drum3stream"),
    ("drums_4", "drum4stream"), ("vocals", "vocalstream"), ("vocals_1", ""), ("vocals_2", ""),
    ("vocals_explicit", ""), ("vocals_explicit_1", ""), ("vocals_explicit_2", ""),
    ("crowd", "crowdstream"),
)
VIDEO_EXTS = (".webm", ".mp4", ".mkv", ".avi", ".mov", ".m4v", ".wmv", ".mpg", ".mpeg")
COVER_NAMES = ("album.jpg", "album.png", "album.jpeg", "cover.jpg", "cover.png", "cover.jpeg")


@dataclass
class FolderListing:
    path: Path
    files: dict[str, os.DirEntry]  # lower-case name -> entry

    def find(self, name: str) -> os.DirEntry | None:
        return self.files.get(name.lower())


@dataclass
class SongRecord:
    folder: str
    rel_path: str
    folder_name: str
    signature: str
    name: str = ""
    artist: str = ""
    original_name: str = ""  # from shum_original_name: the real title when `name` is romaji
    original_artist: str = ""
    album: str = ""
    year: str = ""
    genre: str = ""
    charter: str = ""
    length_ms: int = 0
    chart_type: str = ""
    chart_md5: str = ""
    guitar_diffs: str = ""
    instruments: dict[str, str] = field(default_factory=dict)  # instrument -> "EMHX"
    other_tracks: list[str] = field(default_factory=list)
    lyric_count: int = 0
    section_count: int = 0
    star_power: bool = False
    audio_files: list[str] = field(default_factory=list)
    video_file: str = ""
    video_size: int = 0
    other_videos: list[str] = field(default_factory=list)
    cover_file: str = ""
    total_size: int = 0
    file_count: int = 0
    ini_values: dict[str, str] = field(default_factory=dict)
    parse_error: str = ""
    issues: list[dict] = field(default_factory=list)
    reused: bool = False  # unchanged since last scan: catalog row kept as is

    @property
    def norm_key(self) -> str:
        # Original text first, so a romaji copy and an untouched copy still match.
        return match_key(self.original_artist or self.artist) + " — " + match_key(self.original_name or self.name)


def walk_song_folders(root: str | Path, cancel: Callable[[], bool] | None = None) -> Iterator[FolderListing]:
    """Yield every folder containing notes.chart or notes.mid (case-insensitive)."""
    pending: list[tuple[Path, int]] = [(Path(root), 0)]
    while pending:
        if cancel and cancel():
            return
        folder, depth = pending.pop()
        files: dict[str, os.DirEntry] = {}
        subdirs: list[Path] = []
        try:
            with os.scandir(folder) as it:
                for e in it:
                    try:
                        if e.is_symlink():
                            continue
                        if e.is_file():
                            files[e.name.lower()] = e
                        elif e.is_dir() and depth < MAX_DEPTH and not e.name.startswith("."):
                            subdirs.append(Path(e.path))
                    except OSError:
                        continue
        except OSError:
            continue  # unreadable folder: skip it, keep walking (as the game does)
        if "notes.chart" in files or "notes.mid" in files:
            yield FolderListing(folder, files)
        for d in sorted(subdirs, reverse=True):
            pending.append((d, depth + 1))


def folder_signature(listing: FolderListing) -> str:
    h = hashlib.sha1()
    for name in sorted(listing.files):
        try:
            st = listing.files[name].stat()
            h.update(f"{name}\t{st.st_size}\t{st.st_mtime_ns}\n".encode("utf-8", "surrogatepass"))
        except OSError:
            h.update(f"{name}\t?\n".encode("utf-8", "surrogatepass"))
    return h.hexdigest()


def _read(entry: os.DirEntry) -> bytes:
    if entry.stat().st_size > MAX_FILE_BYTES:
        raise FormatError(f"{entry.name} maior que 64 MiB")
    with open(entry.path, "rb") as f:
        return f.read()


def _find_audio(listing: FolderListing, ini: dict[str, str]) -> list[str]:
    def locate(stem: str) -> str:
        for ext in AUDIO_EXTS:
            e = listing.find(stem + ext)
            if e:
                return e.name
        return ""

    numbered_drums = any(locate(f"drums_{i}") for i in range(1, 5))
    numbered_vocals = any(locate(f"vocals_{i}") for i in range(1, 3))
    out: list[str] = []
    for stem, tag in STEMS:
        if (stem == "drums" and numbered_drums) or (stem == "vocals" and numbered_vocals) or (
            stem == "drums_1" and not numbered_drums
        ):
            continue
        name = locate(stem)
        if not name and tag and ini.get(tag) and ini[tag] != "None":
            rel = ini[tag].replace("\\", "/")
            if not rel.startswith("/") and ".." not in rel.split("/") and ":" not in rel:
                e = listing.find(rel.split("/")[-1])
                if e:
                    name = e.name
        if name and name not in out:
            out.append(name)
    return out


def scan_one(root: str | Path, folder: str | Path, large_video_bytes: int = 0) -> dict:
    """Scan a single song folder (read-only) and return it as a catalog-style dict."""
    files: dict[str, os.DirEntry] = {}
    with os.scandir(folder) as it:
        for e in it:
            if not e.is_symlink() and e.is_file():
                files[e.name.lower()] = e
    return asdict(scan_folder(Path(root), FolderListing(Path(folder), files), large_video_bytes))


def scan_folder(root: Path, listing: FolderListing, large_video_bytes: int, signature: str | None = None) -> SongRecord:
    folder = listing.path
    rec = SongRecord(
        folder=str(folder),
        rel_path=os.path.relpath(folder, root) if folder != root else ".",
        folder_name=folder.name,
        signature=signature or folder_signature(listing),
    )
    for e in listing.files.values():
        try:
            rec.total_size += e.stat().st_size
            rec.file_count += 1
        except OSError:
            pass

    ini_entry = listing.find("song.ini")
    ini: dict[str, str] = {}
    if ini_entry:
        try:
            ini = SongIni.parse_bytes(_read(ini_entry)).values()
        except (OSError, FormatError) as e:
            rec.issues.append(issue("METADADOS_INCOMPLETOS", f"song.ini ilegível ({e})"))
    rec.ini_values = ini

    mid, chart = listing.find("notes.mid"), listing.find("notes.chart")
    summary = None
    chart_meta: dict[str, str] = {}
    try:
        if mid:
            rec.chart_type = "mid"
            data = _read(mid)
            rec.chart_md5 = hashlib.md5(data).hexdigest()
            summary = parse_midi_bytes(data)
            if chart:
                rec.issues.append(issue("MIDI_E_CHART"))
        else:
            rec.chart_type = "chart"
            data = _read(chart)
            rec.chart_md5 = hashlib.md5(data).hexdigest()
            text, _ = decode_text(data)
            summary = parse_chart_text(text)
            chart_meta = summary.metadata
    except (OSError, FormatError, ValueError) as e:
        rec.parse_error = str(e)
        rec.issues.append(issue("CHART_INVALIDO", str(e)))

    # Same precedence as the game: .chart [Song] first, song.ini overrides.
    meta = {**chart_meta, **ini}
    rec.name = without_anime(strip_tags(meta.get("name", "")).strip(), ini)  # nor the anime written after the title
    rec.artist = without_mark(strip_tags(meta.get("artist", "")).strip())  # searches never see the mark
    rec.original_name = meta.get(ORIGINAL_NAME_KEY, "").strip()
    rec.original_artist = meta.get(ORIGINAL_ARTIST_KEY, "").strip()
    rec.album = strip_tags(meta.get("album", "")).strip()
    rec.year = meta.get("year", "").strip().lstrip(",").strip()
    rec.genre = meta.get("genre", "").strip()
    rec.charter = strip_tags(meta.get("charter", "") or meta.get("frets", "")).strip()
    try:
        rec.length_ms = int(float(ini.get("song_length", "0") or 0))
    except ValueError:
        rec.length_ms = 0

    if summary is not None:
        rec.instruments = {i: summary.difficulties(i) for i in INSTRUMENTS if summary.difficulties(i)}
        rec.guitar_diffs = summary.difficulties("Guitar")
        rec.other_tracks = summary.other_tracks
        rec.lyric_count = summary.lyric_count
        rec.section_count = summary.section_count
        rec.star_power = summary.star_power
        if not rec.length_ms:
            rec.length_ms = int(summary.length_seconds * 1000)
        if not summary.playable:
            rec.issues.append(issue("SEM_TRILHA_5"))
        elif not rec.guitar_diffs:
            rec.issues.append(issue("SEM_GUITARRA", ", ".join(rec.instruments)))
        elif rec.guitar_diffs != "EMHX":
            missing = "".join(c for c in "EMHX" if c not in rec.guitar_diffs)
            rec.issues.append(issue("DIFICULDADES_INCOMPLETAS", f"faltam {missing}"))
        if rec.lyric_count == 0:
            rec.issues.append(issue("SEM_LETRA"))

    rec.audio_files = _find_audio(listing, ini)
    if not rec.audio_files:
        rec.issues.append(issue("SEM_AUDIO"))
    else:
        flac = [a for a in rec.audio_files if a.lower().endswith(".flac")]
        if flac and len(flac) == len(rec.audio_files):
            rec.issues.append(issue("SO_FLAC"))
        elif flac:
            rec.issues.append(issue("FLAC", ", ".join(flac)))

    video = listing.find("video.webm")
    if video:
        rec.video_file = video.name
        try:
            rec.video_size = video.stat().st_size
        except OSError:
            pass
        if large_video_bytes and rec.video_size > large_video_bytes:
            rec.issues.append(issue("VIDEO_GRANDE", f"{rec.video_size / 1048576:.1f} MB".replace(".", ",")))
    rec.other_videos = sorted(
        e.name for k, e in listing.files.items() if k.endswith(VIDEO_EXTS) and k != "video.webm"
    )
    if not video:
        rec.issues.append(issue("SEM_VIDEO"))
        if rec.other_videos:
            rec.issues.append(issue("VIDEO_NOME", ", ".join(rec.other_videos)))

    for c in COVER_NAMES:
        e = listing.find(c)
        if e:
            rec.cover_file = e.name
            break
    if not rec.cover_file:
        rec.issues.append(issue("SEM_CAPA"))

    if not rec.name or not rec.artist:
        rec.issues.append(issue("SEM_NOME_ARTISTA"))
    missing_meta = [k for k, v in (("álbum", rec.album), ("ano", rec.year), ("gênero", rec.genre), ("charter", rec.charter)) if not v]
    if missing_meta:
        rec.issues.append(issue("METADADOS_INCOMPLETOS", ", ".join(missing_meta)))
    if needs_fix(rec.name or rec.folder_name) or needs_fix(rec.artist):
        rec.issues.append(issue("TEXTO_NAO_ASCII"))
    return rec


@dataclass
class ScanResult:
    root: str
    songs: list[SongRecord]
    reused: int
    seconds: float
    cancelled: bool = False


def scan_library(
    root: str | Path,
    known_signatures: dict[str, str] | None = None,
    large_video_mb: int = 20,
    progress: Callable[[int, str], None] | None = None,
    cancel: Callable[[], bool] | None = None,
) -> ScanResult:
    """Scan root. Folders whose signature is in known_signatures are not re-parsed:
    they come back as SongRecord with only folder + signature set (reused=True)."""
    t0 = time.perf_counter()
    root = Path(root)
    known = known_signatures or {}
    songs: list[SongRecord] = []
    reused = 0
    for n, listing in enumerate(walk_song_folders(root, cancel), 1):
        if cancel and cancel():
            return ScanResult(str(root), songs, reused, time.perf_counter() - t0, True)
        sig = folder_signature(listing)
        if known.get(str(listing.path)) == sig:
            rec = SongRecord(folder=str(listing.path), rel_path="", folder_name=listing.path.name, signature=sig)
            rec.reused = True
            reused += 1
        else:
            rec = scan_folder(root, listing, large_video_mb * 1048576, sig)
        songs.append(rec)
        if progress:
            progress(n, rec.name or rec.folder_name)
    return ScanResult(str(root), songs, reused, time.perf_counter() - t0, bool(cancel and cancel()))


def find_duplicates(records: Iterable[SongRecord]) -> dict[str, list[str]]:
    """Group folders sharing the same chart bytes or the same normalised artist+title."""
    groups: dict[str, list[str]] = {}
    for r in records:
        if r.chart_md5:
            groups.setdefault("md5:" + r.chart_md5, []).append(r.folder)
        if r.name:
            groups.setdefault("txt:" + r.norm_key, []).append(r.folder)
    return {k: v for k, v in groups.items() if len(v) > 1}
