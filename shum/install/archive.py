"""Safe unpacking of chart packages the user downloaded: .zip (Python), .7z and .rar (7-Zip, or the
bsdtar that ships with Windows 10/11). Nothing inside is ever executed.

Before anything is written the listing is checked: plain relative names only (no drive letters,
absolute paths, '..' or links), at most MAX_ENTRIES entries and MAX_TOTAL bytes once unpacked, and
compression ratios that only a "zip bomb" reaches are refused. Programs and scripts are not unpacked.
Everything goes to a staging folder outside the library.
"""

from __future__ import annotations

import os
import re
import shutil
import stat
import subprocess
import zipfile
from dataclasses import dataclass, field
from pathlib import Path, PurePosixPath

from .installer import BLOCKED_EXT

ARCHIVE_EXT = {".zip", ".7z", ".rar"}
MAX_ENTRIES = 20000
MAX_TOTAL = 8 * 1024 * 1024 * 1024
MAX_RATIO = 250  # unpacked/packed; real audio, charts and images stay far below
_NO_WINDOW = 0x08000000 if os.name == "nt" else 0  # CREATE_NO_WINDOW


class ArchiveError(ValueError):
    """Unsafe, broken or unsupported archive (message in Portuguese)."""


@dataclass
class Entry:
    name: str  # relative, '/'-separated
    size: int
    packed: int = 0
    is_dir: bool = False
    is_link: bool = False


@dataclass
class Extracted:
    files: list[str] = field(default_factory=list)
    skipped: list[str] = field(default_factory=list)
    tool: str = ""


def seven_zip() -> str:
    """7z.exe from a normal 7-Zip install or PATH; '' when absent."""
    for base in (os.environ.get("ProgramFiles", r"C:\Program Files"), os.environ.get("ProgramFiles(x86)", "")):
        if base and Path(base, "7-Zip", "7z.exe").is_file():
            return str(Path(base, "7-Zip", "7z.exe"))
    return shutil.which("7z") or ""


def windows_tar() -> str:
    p = Path(os.environ.get("SystemRoot", r"C:\Windows"), "System32", "tar.exe")
    return str(p) if p.is_file() else ""


def clean_name(name: str) -> str:
    """Validate one archive path; returns it normalised or raises ArchiveError."""
    n = name.replace("\\", "/")
    if not n or n.startswith("/") or re.match(r"^[A-Za-z]:", n) or "\0" in n:
        raise ArchiveError(f"Caminho inseguro dentro do arquivo: {name!r}")
    parts = [p for p in PurePosixPath(n).parts if p not in ("", ".")]
    if not parts or any(p == ".." for p in parts) or any(":" in p for p in parts):
        raise ArchiveError(f"Caminho inseguro dentro do arquivo: {name!r}")
    return "/".join(parts)


def check_listing(entries: list[Entry], archive_size: int) -> None:
    if len(entries) > MAX_ENTRIES:
        raise ArchiveError("O arquivo tem itens demais")
    total = 0
    for e in entries:
        if e.is_link:
            raise ArchiveError(f"O arquivo contém um atalho/link ({e.name}); não é seguro extrair")
        clean_name(e.name)
        total += e.size
        if e.packed and e.size > 50 * 1024 * 1024 and e.size / max(e.packed, 1) > MAX_RATIO:
            raise ArchiveError(f"Compressão suspeita em {e.name} (possível “bomba” de compressão)")
    if total > MAX_TOTAL:
        raise ArchiveError("O conteúdo descompactado passaria de 8 GB")
    if archive_size and total > 64 * 1024 * 1024 and total / archive_size > MAX_RATIO:
        raise ArchiveError("Compressão suspeita (possível “bomba” de compressão)")


def blocked(name: str) -> bool:
    return PurePosixPath(name.lower()).suffix in BLOCKED_EXT


# ------------------------------------------------------------------ zip

def _zip_entries(z: zipfile.ZipFile) -> list[Entry]:
    out = []
    for i in z.infolist():
        mode = i.external_attr >> 16
        out.append(Entry(i.filename, i.file_size, i.compress_size, i.is_dir(), stat.S_ISLNK(mode)))
    return out


def _extract_zip(path: Path, dest: Path, res: Extracted) -> None:
    try:
        z = zipfile.ZipFile(path)
    except zipfile.BadZipFile as e:
        raise ArchiveError(f"Arquivo .zip danificado: {e}") from None
    with z:
        entries = _zip_entries(z)
        check_listing(entries, path.stat().st_size)
        for info, e in zip(z.infolist(), entries):
            if e.is_dir:
                continue
            name = clean_name(info.filename)
            if blocked(name):
                res.skipped.append(f"{name} (programa ou script: não extraído)")
                continue
            target = dest.joinpath(*name.split("/"))
            target.parent.mkdir(parents=True, exist_ok=True)
            written = 0
            with z.open(info) as src, open(target, "xb") as out:  # "x": never overwrite
                while True:
                    chunk = src.read(1 << 20)
                    if not chunk:
                        break
                    written += len(chunk)
                    if written > info.file_size:  # header lied about the size
                        raise ArchiveError(f"Tamanho inconsistente em {name}")
                    out.write(chunk)
            res.files.append(name)
    res.tool = "zip"


# ------------------------------------------------------------------ 7z / rar

def _run(args: list[str], timeout: int) -> str:
    try:
        p = subprocess.run(args, capture_output=True, timeout=timeout, creationflags=_NO_WINDOW,
                           stdin=subprocess.DEVNULL)
    except subprocess.TimeoutExpired:
        raise ArchiveError("A extração demorou demais") from None
    out = p.stdout.decode("utf-8", errors="replace")
    if p.returncode not in (0, 1):  # 7-Zip: 1 = warning
        err = (p.stderr.decode("utf-8", errors="replace") or out).strip().splitlines()[-3:]
        raise ArchiveError("Não consegui abrir o arquivo: " + " ".join(err))
    return out


def _sevenzip_entries(exe: str, path: Path) -> list[Entry]:
    out = _run([exe, "l", "-slt", "-sccUTF-8", "-ba", "--", str(path)], 120)
    entries: list[Entry] = []
    cur: dict[str, str] = {}

    def flush():
        if cur.get("Path"):
            attrs = cur.get("Attributes", "")
            entries.append(Entry(cur["Path"], int(cur.get("Size") or 0), int(cur.get("Packed Size") or 0),
                                 cur.get("Folder") == "+" or attrs.startswith("D"),
                                 " l" in f" {attrs.lower()}" or cur.get("Symbolic Link", "") not in ("", "-")))

    for line in out.splitlines():
        if not line.strip():
            flush()
            cur = {}
            continue
        k, _, v = line.partition(" = ")
        cur[k.strip()] = v.strip()
    flush()
    return entries


def _extract_7z(exe: str, path: Path, dest: Path, res: Extracted) -> None:
    entries = _sevenzip_entries(exe, path)
    if not entries:
        raise ArchiveError("Arquivo vazio ou num formato que o 7-Zip não reconhece")
    check_listing(entries, path.stat().st_size)
    excl = [f"-xr!*{ext}" for ext in sorted(BLOCKED_EXT)]
    # -snl off by default (links stored as files); -spe no; -aos: skip existing; -p- never asks for password
    _run([exe, "x", "-y", "-aos", "-p-", "-sccUTF-8", f"-o{dest}", *excl, "--", str(path)], 1800)
    for e in entries:
        if e.is_dir:
            continue
        name = clean_name(e.name)
        (res.skipped if blocked(name) else res.files).append(
            f"{name} (programa ou script: não extraído)" if blocked(name) else name)
    res.tool = "7-Zip"


def _extract_tar(exe: str, path: Path, dest: Path, res: Extracted) -> None:
    out = _run([exe, "-tf", str(path)], 120)
    names = [n for n in out.splitlines() if n.strip()]
    # bsdtar's plain listing has no sizes: check names and count now, sizes after unpacking
    check_listing([Entry(n, 0) for n in names], 0)
    excl = []
    for ext in sorted(BLOCKED_EXT):
        excl += ["--exclude", f"*{ext}"]
    # -k: never overwrite; bsdtar refuses absolute paths and '..' by default (no -P)
    _run([exe, "-x", "-k", "-f", str(path), "-C", str(dest), *excl], 1800)
    total = 0
    for p in dest.rglob("*"):
        if p.is_symlink():
            p.unlink()
            raise ArchiveError("O arquivo contém um link; extração cancelada")
        if p.is_file():
            total += p.stat().st_size
            if total > MAX_TOTAL:
                raise ArchiveError("O conteúdo descompactado passaria de 8 GB")
            res.files.append(p.relative_to(dest).as_posix())
    res.skipped += [f"{clean_name(n)} (programa ou script: não extraído)" for n in names if blocked(n)]
    res.tool = "tar do Windows"


def extract(path: str | os.PathLike, dest: str | os.PathLike) -> Extracted:
    """Unpack `path` into the empty folder `dest` (outside the library)."""
    path, dest = Path(path), Path(dest)
    dest.mkdir(parents=True, exist_ok=True)
    if any(dest.iterdir()):
        raise ArchiveError("A pasta de preparo não está vazia")
    ext = path.suffix.lower()
    res = Extracted()
    if ext == ".zip":
        _extract_zip(path, dest, res)
    elif ext in (".7z", ".rar"):
        exe = seven_zip()
        if exe:
            _extract_7z(exe, path, dest, res)
        elif windows_tar():
            _extract_tar(windows_tar(), path, dest, res)
        else:
            raise ArchiveError("Para abrir .7z e .rar instale o 7-Zip (7-zip.org) — é gratuito.")
    else:
        raise ArchiveError(f"Formato não suportado: {ext or 'sem extensão'}")
    return res
