"""Where the songs go: a folder (the microSD card's songs folder, or a test folder) or the FTP server
that Switch Hero runs on the console.

Rules taken from the game's code (R-drg/switch-hero 0.4.0):
  - songs live in sd:/switch/switch-hero/songs; settings.cfg, scores.cfg, career.cfg and band.cfg sit one
    level up and are never touched (we only ever write inside the songs folder);
  - a folder with the FAT archive bit set is seen by the console as a file and the song disappears
    (`src/song.cpp`, archiveBitError) → we clear that bit on every folder we write into;
  - names starting with "." are skipped by the game's scan (`looksLikeFolder`), so our temporary files are
    called ".shum-part-<name>" and are never read as a chart even if a copy is interrupted;
  - FTP (`src/ftp.cpp`): port 5000, anonymous, passive only, root = songs folder, LIST in `ls -l` form with
    UTC times, STOR/MKD/DELE/RNFR/RNTO/RETR/SIZE; RNTO refuses an existing name.
"""

from __future__ import annotations

import ftplib
import io
import os
import shutil
import socket
import string
import time
from calendar import timegm
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

from ..core.paths import ensure_inside, is_inside

PART = ".shum-part-"
OLD = ".shum-old-"
CHUNK = 1024 * 1024
FAT32_MAX = 4 * 1024 ** 3 - 1
FILE_ATTRIBUTE_ARCHIVE = 0x20
GAME_FILES = {"settings.cfg", "scores.cfg", "career.cfg", "band.cfg"}
# Clone Hero (PC) keeps its settings, scores and song cache next to Songs, in Documents/Clone Hero.
CH_FILES = {"settings.ini", "scoredata.bin", "songcache.bin", "profiles.bin"}
MONTHS = {m: i for i, m in enumerate(("jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov",
                                       "dec"), 1)}


class ExportError(Exception):
    """One file or song failed; the others go on. Message in Portuguese."""


class ExportInterrupted(Exception):
    """The card was removed or the console stopped answering: the whole export stops safely."""


@dataclass
class RemoteEntry:
    name: str
    size: int
    mtime: float
    is_dir: bool


Progress = Callable[[int], None]  # bytes written since the last call


# ------------------------------------------------------------------ folder / microSD card


def _clear_archive_bit(path: Path) -> None:
    if os.name != "nt":
        return
    import ctypes

    k32 = ctypes.windll.kernel32
    attrs = k32.GetFileAttributesW(str(path))
    if attrs != -1 and attrs != 0xFFFFFFFF and attrs & FILE_ATTRIBUTE_ARCHIVE:
        k32.SetFileAttributesW(str(path), attrs & ~FILE_ATTRIBUTE_ARCHIVE)


def has_archive_bit(path: Path) -> bool:
    if os.name != "nt":
        return False
    import ctypes

    attrs = ctypes.windll.kernel32.GetFileAttributesW(str(path))
    return attrs not in (-1, 0xFFFFFFFF) and bool(attrs & FILE_ATTRIBUTE_ARCHIVE)


def filesystem_name(path: Path) -> str:
    if os.name != "nt":
        return ""
    import ctypes

    root = os.path.splitdrive(os.path.abspath(path))[0] + "\\"
    buf = ctypes.create_unicode_buffer(64)
    ok = ctypes.windll.kernel32.GetVolumeInformationW(root, None, 0, None, None, None, buf, 64)
    return buf.value if ok else ""


@dataclass
class Destination:
    songs: Path | None
    note: str = ""
    error: str = ""
    is_card: bool = False


def resolve_destination(chosen: str | os.PathLike, library_root: str | os.PathLike = "",
                        game: str = "switch") -> Destination:
    """The user may pick the card itself, switch/switch-hero or the songs folder; or any test folder.
    game="clonehero": the Clone Hero folder (Documents/Clone Hero) or its Songs folder."""
    if not chosen:
        return Destination(None, error="Escolha a pasta de destino")
    p = Path(chosen).resolve()
    if not p.is_dir():
        return Destination(None, error="A pasta de destino não existe (o cartão está conectado?)")
    if game == "clonehero":
        if p.name.lower() != "songs" and ((p / "Songs").is_dir() or any((p / f).exists() for f in CH_FILES)):
            p = p / "Songs"  # created on export when missing
        if any((p / f).exists() for f in CH_FILES):
            return Destination(None, error="Esta pasta tem as configurações e pontuações do Clone Hero; escolha a "
                                           "pasta Songs dentro dela")
    for cand in (() if game == "clonehero" else
                 (p / "switch" / "switch-hero" / "songs", p / "switch-hero" / "songs", p / "songs")):
        if cand.is_dir():
            p = cand
            break
    else:
        if game == "clonehero":
            pass
        elif (p / "switch" / "switch-hero").is_dir():
            p = p / "switch" / "switch-hero" / "songs"  # game installed, no songs yet: created on export
        elif p.name.lower() == "switch-hero":
            p = p / "songs"
    is_card = p.name.lower() == "songs" and p.parent.name.lower() == "switch-hero"
    if library_root and (is_inside(library_root, p, True) or is_inside(p, library_root, True)):
        return Destination(None, error="O destino não pode ser a própria biblioteca nem estar dentro dela")
    if p.parent == p or (p.exists() and Path(p.anchor) == p):
        return Destination(None, error="Escolha uma pasta, não a raiz do disco (no cartão: switch/switch-hero/songs)")
    windir = os.environ.get("SystemRoot", r"C:\Windows")
    for system in (windir, os.environ.get("ProgramFiles", ""), os.environ.get("ProgramFiles(x86)", "")):
        if system and is_inside(system, p, True):
            return Destination(None, error="Pasta do sistema não pode ser destino")
    if any((p / f).exists() for f in GAME_FILES):
        return Destination(None, error="Esta pasta tem os arquivos de configuração e pontuação do jogo; escolha a "
                                       "pasta songs dentro dela")
    if game == "clonehero":
        is_card = p.name.lower() == "songs" and p.parent.name.lower() == "clone hero"
        return Destination(p, note="Pasta Songs do Clone Hero" if is_card else "Pasta de teste (não é a pasta Songs "
                           "do Clone Hero)", is_card=is_card)
    note = ("Cartão do Switch Hero: switch/switch-hero/songs" if is_card else
            "Pasta de teste (não é a pasta songs do Switch Hero num cartão)")
    return Destination(p, note=note, is_card=is_card)


def find_cards() -> list[tuple[str, Path]]:
    """Drives that look like a Switch microSD card (have a switch folder)."""
    out = []
    if os.name != "nt":
        return out
    import ctypes

    mask = ctypes.windll.kernel32.GetLogicalDrives()
    for i, letter in enumerate(string.ascii_uppercase):
        if not mask & (1 << i) or letter in "AB":
            continue
        root = Path(f"{letter}:\\")
        try:
            if (root / "switch").is_dir():
                game = (root / "switch" / "switch-hero").is_dir()
                out.append((f"{letter}: {'(Switch Hero instalado)' if game else '(pasta switch)'}", root))
        except OSError:
            continue
    return out


class FolderTarget:
    kind = "folder"

    def __init__(self, songs: Path):
        self.root = Path(songs)
        self.fs = filesystem_name(self.root) if self.root.exists() else ""
        self.tolerance = 2.0  # FAT keeps times in 2-second steps
        self.desc = str(self.root)

    def _alive(self) -> None:
        anchor = Path(self.root.anchor or self.root)
        if not anchor.exists() or not self.root.parent.exists():
            raise ExportInterrupted("O cartão (ou a pasta de destino) não está mais acessível. A exportação parou; "
                                    "nada pela metade ficou com o nome final. Reconecte e exporte de novo para continuar.")

    def _path(self, rel: str) -> Path:
        return ensure_inside(self.root, self.root / rel)

    def listdir(self, rel_dir: str) -> dict[str, RemoteEntry] | None:
        p = self._path(rel_dir) if rel_dir else self.root
        try:
            out = {}
            with os.scandir(p) as it:
                for e in it:
                    st = e.stat(follow_symlinks=False)
                    out[e.name.lower()] = RemoteEntry(e.name, st.st_size, st.st_mtime, e.is_dir(follow_symlinks=False))
            return out
        except FileNotFoundError:
            return None
        except OSError as e:
            self._alive()
            raise ExportError(f"Não consegui ler {rel_dir}: {e}")

    def free_space(self) -> int | None:
        p = self.root
        while not p.exists() and p.parent != p:
            p = p.parent
        try:
            return shutil.disk_usage(p).free
        except OSError:
            return None

    def makedirs(self, rel_dir: str) -> None:
        try:
            self.root.mkdir(parents=True, exist_ok=True)
            cur = self.root
            for part in Path(rel_dir).parts:
                cur = ensure_inside(self.root, cur / part)
                cur.mkdir(exist_ok=True)
                _clear_archive_bit(cur)
        except OSError as e:
            self._alive()
            raise ExportError(f"Não consegui criar a pasta {rel_dir}: {e}")

    def put(self, local: Path, rel: str, progress: Progress | None = None,
            cancel: Callable[[], bool] | None = None) -> None:
        final = self._path(rel)
        size = local.stat().st_size
        if self.fs.upper() == "FAT32" and size > FAT32_MAX:
            raise ExportError(f"{local.name} tem mais de 4 GB, o limite do cartão em FAT32")
        tmp = final.with_name(PART + final.name)
        try:
            with open(local, "rb") as src, open(tmp, "wb") as dst:
                while True:
                    if cancel and cancel():
                        raise ExportError("Cancelado")
                    chunk = src.read(CHUNK)
                    if not chunk:
                        break
                    dst.write(chunk)
                    if progress:
                        progress(len(chunk))
                dst.flush()
                os.fsync(dst.fileno())
            if tmp.stat().st_size != size:
                raise ExportError(f"{local.name}: o tamanho gravado não confere")
            st = local.stat()
            os.utime(tmp, (st.st_atime, st.st_mtime))  # same time as on the PC: next export sees it unchanged
            os.replace(tmp, final)
        except BaseException as e:
            try:
                tmp.unlink(missing_ok=True)
            except OSError:
                pass
            if isinstance(e, ExportError):
                raise
            if isinstance(e, OSError):
                self._alive()
                raise ExportError(f"{rel}: {e}")
            raise

    def get(self, rel: str) -> bytes:
        return self._path(rel).read_bytes()

    def close(self) -> None:
        pass


# ------------------------------------------------------------------ FTP of the game


def parse_list_line(line: str, now: float | None = None) -> RemoteEntry | None:
    """`drwxr-xr-x 1 switch switch  0 Dec  3 14:05 Name` (UTC; year instead of time for old files)."""
    parts = line.split(None, 8)
    if len(parts) < 9 or parts[0][:1] not in "d-":
        return None
    try:
        size = int(parts[4])
        month = MONTHS[parts[5][:3].lower()]
        day = int(parts[6])
        now = now or time.time()
        if ":" in parts[7]:
            hh, mm = (int(x) for x in parts[7].split(":"))
            year = time.gmtime(now).tm_year
            t = timegm((year, month, day, hh, mm, 59, 0, 0, 0))  # end of the minute (listing has no seconds)
            if t > now + 86400:
                t = timegm((year - 1, month, day, hh, mm, 59, 0, 0, 0))
        else:
            t = timegm((int(parts[7]), month, day, 23, 59, 59, 0, 0, 0))  # only the day is known
    except (KeyError, ValueError):
        return None
    return RemoteEntry(parts[8], size, float(t), parts[0].startswith("d"))


class FtpTarget:
    kind = "ftp"

    def __init__(self, host: str, port: int = 5000, timeout: float = 20.0, ftp_factory=ftplib.FTP):
        self.host, self.port = host.strip(), int(port)
        self.desc = f"ftp://{self.host}:{self.port} (pasta songs do Switch Hero)"
        self.tolerance = 61.0  # the listing shows minutes only
        self.ftp = ftp_factory()
        self.ftp.encoding = "utf-8"
        try:
            self.ftp.connect(self.host, self.port, timeout=timeout)
            self.ftp.login()  # anonymous: the game accepts any name
            self.ftp.set_pasv(True)
        except (OSError, EOFError, ftplib.Error) as e:
            raise ExportInterrupted(f"Não consegui conectar ao Switch em {self.host}:{self.port} ({e}). No jogo, abra "
                                    "o modo FTP e confira o endereço mostrado na tela; o PC e o Switch precisam estar "
                                    "na mesma rede.")

    @staticmethod
    def _v(rel: str) -> str:
        return "/" + rel.replace("\\", "/").strip("/")

    def _call(self, fn, *args):
        try:
            return fn(*args)
        except ftplib.error_perm:
            raise
        except (OSError, EOFError, ftplib.Error) as e:
            raise ExportInterrupted(f"A conexão com o Switch caiu ({e}). A exportação parou; o arquivo que estava "
                                    "indo ficou com nome temporário e é ignorado pelo jogo. Exporte de novo para "
                                    "continuar.")

    def listdir(self, rel_dir: str) -> dict[str, RemoteEntry] | None:
        lines: list[str] = []
        try:
            self._call(self.ftp.retrlines, f"LIST {self._v(rel_dir)}", lines.append)
        except ftplib.error_perm:
            return None
        now = time.time()
        out = {}
        for line in lines:
            e = parse_list_line(line, now)
            if e:
                out[e.name.lower()] = e
        return out

    def free_space(self) -> int | None:
        return None  # the game's server does not say

    def makedirs(self, rel_dir: str) -> None:
        cur = ""
        for part in Path(rel_dir).parts:
            cur = f"{cur}/{part}"
            try:
                self._call(self.ftp.mkd, cur)
            except ftplib.error_perm:
                try:
                    self._call(self.ftp.cwd, cur)  # already there
                    self._call(self.ftp.cwd, "/")
                except ftplib.error_perm as e:
                    raise ExportError(f"Não consegui criar a pasta {cur} no Switch: {e}")

    def put(self, local: Path, rel: str, progress: Progress | None = None,
            cancel: Callable[[], bool] | None = None) -> None:
        final = self._v(rel)
        folder, name = final.rsplit("/", 1)
        tmp, old = f"{folder}/{PART}{name}", f"{folder}/{OLD}{name}"

        def cb(chunk: bytes) -> None:
            if cancel and cancel():
                raise ExportError("Cancelado")
            if progress:
                progress(len(chunk))

        try:
            with open(local, "rb") as fh:
                self._call(self.ftp.storbinary, f"STOR {tmp}", fh, 256 * 1024, cb)
            size = self._call(self.ftp.size, tmp)
            if size is not None and int(size) != local.stat().st_size:
                raise ExportError(f"{local.name}: o tamanho recebido pelo Switch não confere")
            replaced = False
            try:
                self._call(self.ftp.rename, final, old)  # keep the old file until the new one has its name
                replaced = True
            except ftplib.error_perm:
                pass
            self._call(self.ftp.rename, tmp, final)
            if replaced:
                try:
                    self._call(self.ftp.delete, old)
                except ftplib.error_perm:
                    pass
        except ftplib.error_perm as e:
            try:
                self.ftp.delete(tmp)
            except Exception:
                pass
            raise ExportError(f"{rel}: o Switch recusou ({e})")
        except ExportError:
            try:
                self.ftp.delete(tmp)
            except Exception:
                pass
            raise

    def get(self, rel: str) -> bytes:
        buf = io.BytesIO()
        self._call(self.ftp.retrbinary, f"RETR {self._v(rel)}", buf.write)
        return buf.getvalue()

    def close(self) -> None:
        try:
            self.ftp.quit()
        except (OSError, EOFError, ftplib.Error):
            try:
                self.ftp.close()
            except OSError:
                pass


def local_ip_hint() -> str:
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect(("10.255.255.255", 1))
            return s.getsockname()[0]
    except OSError:
        return ""
