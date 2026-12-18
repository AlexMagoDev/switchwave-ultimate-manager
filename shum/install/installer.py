"""Install a downloaded package into the library, safely.

1. Unpack into a staging folder outside the library (never inside it).
2. Skip anything that is not song content (programs, scripts, links) — nothing is executed.
3. Validate with the same rules as Switch Hero: playable five-fret chart, audio the console plays.
4. Create a NEW folder in the library (never overwrite or merge into an existing one) and
   write each file through the journal, so "Histórico e restauração" can undo the install.
"""

from __future__ import annotations

import os
import shutil
import tempfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable

from ..core.paths import ensure_inside, safe_folder_name
from ..formats.songini import SongIni
from ..core.safewrite import Journal, SafeWriteError
from ..library.scanner import scan_folder, walk_song_folders
from .sng import SngError, read_sng, safe_name

BLOCKED_EXT = {".exe", ".bat", ".cmd", ".com", ".ps1", ".vbs", ".js", ".jse", ".wsf", ".msi", ".dll", ".scr",
               ".lnk", ".url", ".reg", ".hta", ".jar", ".py", ".sh", ".app"}
MAX_TOTAL = 2 * 1024 * 1024 * 1024
CRLF = chr(13) + chr(10)
REFUSE = {"CHART_INVALIDO": "o chart seria rejeitado pelo Switch Hero", "SEM_AUDIO": "o pacote não tem áudio",
          "SEM_TRILHA_5": "não há trilha de 5 trastes jogável", "SO_FLAC": "o áudio é só FLAC, que não toca no Switch"}


@dataclass
class InstallResult:
    ok: bool
    folder: str = ""
    batch_id: str = ""
    files: list[str] = field(default_factory=list)
    skipped: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    error: str = ""
    duplicate_of: list[str] = field(default_factory=list)
    simulated: bool = False
    chart_md5: str = ""
    ini_changes: dict[str, str] = field(default_factory=dict)


def _unique_folder(root: Path, name: str) -> Path:
    target = root / name
    n = 2
    while target.exists():
        target = root / f"{name} ({n})"
        n += 1
    return target


def install_sng(journal: Journal, root: str | os.PathLike, sng_path: str | os.PathLike, label: str,
                source: str, known_chart_md5: dict[str, str] | None = None, allow_duplicate: bool = False,
                skip_video: bool = True, simulate: bool = False, staging_parent: str | None = None,
                ini_update: Callable[[dict[str, str]], dict[str, str]] | None = None) -> InstallResult:
    """known_chart_md5: chart md5 -> folder already in the library (from the catalog).

    ini_update: gets the package's song.ini values, returns keys to set (e.g. the original
    Japanese title in shum_original_name, or a readable romaji name)."""
    root = Path(root)
    if not root.is_dir():
        return InstallResult(False, error="Pasta da biblioteca não encontrada")
    try:
        pkg = read_sng(sng_path)
    except (SngError, OSError) as e:
        return InstallResult(False, error=f"Pacote inválido: {e}")
    total = sum(e.length for e in pkg.files)
    if total > MAX_TOTAL:
        return InstallResult(False, error="Pacote grande demais")
    if shutil.disk_usage(root).free < total + 200 * 1024 * 1024:
        return InstallResult(False, error="Pouco espaço livre na pasta da biblioteca")

    res = InstallResult(False, simulated=simulate)
    staging = Path(tempfile.mkdtemp(prefix="shum-install-", dir=staging_parent))
    try:
        with open(pkg.path, "rb") as src:
            for e in pkg.files:
                low = e.name.lower()
                if Path(low).suffix in BLOCKED_EXT:
                    res.skipped.append(f"{e.name} (programa ou script: não copiado)")
                    continue
                if skip_video and low.startswith("video."):
                    res.skipped.append(f"{e.name} (vídeo: adicione depois, comprimido)")
                    continue
                with open(staging / e.name, "xb") as out:
                    pkg.extract_to(e, src, out)
        if not any(p.name.lower() == "song.ini" for p in staging.iterdir()):
            lines = ["[song]"]
            for k, v in pkg.metadata:
                if safe_name(k) and "=" not in k and chr(10) not in k:
                    lines.append(f"{k} = {v.replace(chr(10), ' ').replace(chr(13), ' ')}")
            (staging / "song.ini").write_text(CRLF.join(lines) + CRLF, encoding="utf-8")
        return install_staged(journal, root, staging, label, source, known_chart_md5, allow_duplicate,
                              simulate, ini_update, res)
    finally:
        shutil.rmtree(staging, ignore_errors=True)


def install_staged(journal: Journal, root: Path, staging: Path, label: str, source: str,
                   known_chart_md5: dict[str, str] | None = None, allow_duplicate: bool = False,
                   simulate: bool = False, ini_update: Callable[[dict[str, str]], dict[str, str]] | None = None,
                   res: InstallResult | None = None, into: str | Path | None = None) -> InstallResult:
    """Validate one song folder that is already unpacked outside the library and copy its files
    (top level only) into a new library folder through the journal. `into`: an existing song folder whose files
    are replaced instead (a chart made again by the AI); the old ones are backed up and the folder keeps its name."""
    root = Path(root)
    res = res or InstallResult(False, simulated=simulate)
    if ini_update:
        ini_path = next((p for p in staging.iterdir() if p.name.lower() == "song.ini"), None)
        if ini_path is not None:
            ini = SongIni.parse_bytes(ini_path.read_bytes())
            changes = ini_update(ini.values()) or {}
            for k, v in changes.items():
                ini.set(k, v)
            if changes:
                ini_path.write_bytes(ini.to_bytes())
                res.ini_changes = dict(changes)
    found = [f for f in walk_song_folders(staging) if f.path == staging]
    if not found:
        res.error = "O pacote não contém uma música no formato esperado (notes.chart/notes.mid)"
        return res
    rec = scan_folder(staging, found[0], 0)
    res.chart_md5 = rec.chart_md5
    codes = {i["code"] for i in rec.issues}
    bad = [msg for code, msg in REFUSE.items() if code in codes]
    if bad:
        res.error = "Instalação recusada: " + "; ".join(bad) + (f" ({rec.parse_error})" if rec.parse_error else "")
        return res
    for i in rec.issues:
        if i["severity"] == "aviso" and i["code"] != "DUPLICADA":
            res.warnings.append(i["message"])
    if into and known_chart_md5:  # its own old chart is not a "duplicate"
        known_chart_md5 = {k: v for k, v in known_chart_md5.items() if v != Path(into).name}
    if known_chart_md5 and rec.chart_md5 in known_chart_md5:
        res.duplicate_of = [known_chart_md5[rec.chart_md5]]
        if not allow_duplicate:
            res.error = "Este mesmo chart já está na biblioteca"
            return res
    files = sorted(p.name for p in staging.iterdir() if p.is_file() and not p.is_symlink()
                   and Path(p.name.lower()).suffix not in BLOCKED_EXT)
    total = sum((staging / n).stat().st_size for n in files)
    if shutil.disk_usage(root).free < total + 200 * 1024 * 1024:
        res.error = "Pouco espaço livre na pasta da biblioteca"
        return res
    target = Path(into) if into else _unique_folder(root, safe_folder_name(label) or "Música")
    res.folder = str(target)
    res.files = files
    if simulate:
        res.ok = True
        return res
    ensure_inside(root, target)
    if into and not target.is_dir():
        res.error = "A pasta da chart antiga não existe mais"
        return res
    res.batch_id = journal.new_batch(f"{'Substituir' if into else 'Instalar'}: {target.name} ({source})", str(root))
    if not into:
        target.mkdir()
    try:
        from ..core.safewrite import file_sha1

        for name in res.files:
            old = target / name
            journal.write(root, old, (staging / name).read_bytes(), res.batch_id,
                          f"{'substituído' if into else 'instalado'} de {source}",
                          file_sha1(old) if into and old.is_file() else None)
    except (SafeWriteError, OSError) as e:
        journal.restore_batch(res.batch_id)  # undo the partial install
        res.error = f"Falha ao gravar na biblioteca: {e}"
        return res
    res.ok = True
    return res
