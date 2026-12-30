"""Install songs the user already has on the PC: a song folder, a .sng, or a .zip/.7z/.rar that may
hold one song or a whole pack (folders and/or .sng files). Each song goes through install_staged
(game rules, duplicates, journal), so one bad song never stops the others."""

from __future__ import annotations

import os
import shutil
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

from ..core.safewrite import Journal
from ..formats.songini import SongIni, without_anime, without_mark
from ..library.scanner import walk_song_folders
from .archive import ARCHIVE_EXT, ArchiveError, blocked, extract
from .installer import InstallResult, install_sng, install_staged
from .sng import SngError, read_sng

PACKAGE_EXT = ARCHIVE_EXT | {".sng"}


@dataclass
class PackageSong:
    label: str
    result: InstallResult


def song_label(folder: Path, fallback: str) -> str:
    ini = next((p for p in folder.iterdir() if p.is_file() and p.name.lower() == "song.ini"), None)
    if ini is not None:
        try:
            v = SongIni.parse_bytes(ini.read_bytes()).values()
        except (OSError, ValueError):
            v = {}
        name, charter = without_anime(v.get("name", "").strip(), v), v.get("charter", "").strip()
        artist = without_mark(v.get("artist", "").strip())
        if name:
            return (f"{artist} - {name}" if artist else name) + (f" ({charter})" if charter else "")
    return fallback


def _sng_label(p: Path) -> str:
    try:
        meta = dict(read_sng(p).metadata)
    except (SngError, OSError):
        return p.stem
    name, artist, charter = (meta.get(k, "").strip() for k in ("name", "artist", "charter"))
    if not name:
        return p.stem
    return (f"{artist} - {name}" if artist else name) + (f" ({charter})" if charter else "")


def _copy_song(src: Path, dest: Path, skip_video: bool, skipped: list[str]) -> None:
    dest.mkdir(parents=True)
    for p in src.iterdir():
        if not p.is_file() or p.is_symlink():
            continue
        low = p.name.lower()
        if blocked(low):
            skipped.append(f"{p.name} (programa ou script: não copiado)")
        elif skip_video and low.startswith("video."):
            skipped.append(f"{p.name} (vídeo: adicione depois, comprimido)")
        else:
            shutil.copy2(p, dest / p.name)


def install_package(journal: Journal, root: str | os.PathLike, path: str | os.PathLike, source: str,
                    known_chart_md5: dict[str, str] | None = None, simulate: bool = False,
                    skip_video: bool = True, allow_duplicate: bool = False, staging_parent: str | None = None,
                    progress: Callable[[int, int, str], None] | None = None,
                    cancel: Callable[[], bool] | None = None) -> list[PackageSong]:
    """Returns one entry per song found. Raises ArchiveError when the package itself is refused."""
    path, root = Path(path), Path(root)
    if path.resolve().is_relative_to(root.resolve()):
        raise ArchiveError("Esse arquivo já está dentro da biblioteca; escolha um que esteja fora dela")
    known = dict(known_chart_md5 or {})
    out: list[PackageSong] = []
    work = Path(tempfile.mkdtemp(prefix="shum-pacote-", dir=staging_parent))
    try:
        sngs: list[Path] = []
        folders: list[Path] = []
        pre_skipped: list[str] = []
        ext = path.suffix.lower()
        if path.is_dir():
            for i, f in enumerate(walk_song_folders(path)):
                dest = work / f"m{i:04d}"
                _copy_song(f.path, dest, skip_video, pre_skipped)
                folders.append(dest)
            sngs = sorted(p for p in path.rglob("*.sng") if p.is_file() and not p.is_symlink())
        elif ext == ".sng":
            sngs = [path]
        elif ext in ARCHIVE_EXT:
            unpacked = work / "x"
            ex = extract(path, unpacked)
            pre_skipped += ex.skipped
            for i, f in enumerate(walk_song_folders(unpacked)):
                dest = work / f"m{i:04d}"
                _copy_song(f.path, dest, skip_video, pre_skipped)
                folders.append(dest)
            sngs = sorted(p for p in unpacked.rglob("*") if p.is_file() and p.suffix.lower() == ".sng")
        else:
            raise ArchiveError("Escolha uma pasta de música, um .sng, .zip, .7z ou .rar")
        if not folders and not sngs:
            raise ArchiveError("Nenhuma música encontrada (procurei notes.chart, notes.mid e .sng)")
        total = len(folders) + len(sngs)
        n = 0
        for f in folders:
            if cancel and cancel():
                break
            label = song_label(f, f.name)
            if progress:
                progress(n, total, label)
            res = install_staged(journal, root, f, label, source, known, allow_duplicate, simulate)
            out.append(PackageSong(label, res))
            n += 1
            if res.ok and res.chart_md5:
                known[res.chart_md5] = res.folder
        for s in sngs:
            if cancel and cancel():
                break
            if progress:
                progress(n, total, s.stem)
            label = _sng_label(s)
            res = install_sng(journal, root, s, label, source, known, allow_duplicate, skip_video, simulate,
                              str(work))
            out.append(PackageSong(label, res))
            n += 1
            if res.ok and res.chart_md5:
                known[res.chart_md5] = res.folder
        if out and pre_skipped:
            out[0].result.skipped = pre_skipped + out[0].result.skipped
        return out
    finally:
        shutil.rmtree(work, ignore_errors=True)
