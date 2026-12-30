"""External programs the app uses: find them on the PC, or install them with one click.

Everything is installed in one folder of the user's, Documentos\\SwitchWave (programas, gen, amd), found by every
version of the program (no download again after an update): no administrator rights, nothing changed in Windows,
removing that folder removes them. Older versions installed in %LOCALAPPDATA%; what is there keeps being used. Downloads come
only from each project's official GitHub releases, over HTTPS, and every program file is checked against
the SHA-256 that GitHub publishes for it before being used; a program without a published checksum is
refused. (chartgen is source code: GitHub publishes no checksum for a release's source archive.)

  FFmpeg   BtbN/FFmpeg-Builds (GPL build, shared DLLs)   videos: sync, convert, compress; audio length
  Deno     denoland/deno                                YouTube needs a JavaScript runtime for yt-dlp
  7-Zip    ip7z/7zip (7zr.exe extracts 7z.exe + 7z.dll)  .7z and .rar packages (Windows tar is the fallback)
  chartgen code inside the program (ErnestSarna/chartgen v1.0.0, MIT); install_chartgen adds only its
           libraries: Python 3.12, PyTorch for this PC and requirements (~3 GB), with no window
"""

from __future__ import annotations

import glob
import hashlib
import importlib
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import zipfile
import zipimport
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

from ..providers.http import HttpError, download, get_json, get_text

GITHUB = "https://api.github.com/repos/{repo}/releases/latest"
NO_WINDOW = 0x08000000 if os.name == "nt" else 0
NEW_CONSOLE = 0x00000010 if os.name == "nt" else 0

Progress = Callable[[int, int, str], None]  # done, total, what


class ToolError(Exception):
    """Message in Portuguese."""


@dataclass
class ToolInfo:
    key: str
    name: str
    purpose: str
    size: str
    path: str = ""  # where it was found; "" when missing
    ours: bool = False  # installed by this app, or shipped with it (see `bundled_dir`)

    @property
    def found(self) -> bool:
        return bool(self.path)


TOOLS = {
    "ffmpeg": ("FFmpeg", "Converte e comprime os vídeos", "90 MB"),
    "deno": ("Deno", "Necessário para baixar vídeos do YouTube", "45 MB"),
    "7zip": ("7-Zip", "Abre músicas em pacotes .7z e .rar", "2 MB"),
    "chartgen": ("chartgen", "Gerador de charts com IA", "3 GB, mais 2,5 GB no primeiro uso"),
    "ytdlp": ("yt-dlp", "Baixa vídeos do YouTube (versão mais nova que a do programa)", "3 MB"),
}
NAME = ".arquivo"  # the name of that file (FFmpeg's says its version)
RETRY_WAIT = 3.0  # seconds before a download that fell is tried again
MARK = ".sha256"  # SHA-256 of the official file a program was installed from: tells whether there is a newer one


def home_dir() -> Path:
    """Documentos\\SwitchWave: the extra programs and the AI generator, the same for every version."""
    return Path(os.environ.get("SHUM_HOME_DIR") or Path.home() / "Documents" / "SwitchWave")


def _local(*parts: str) -> Path:
    return Path(os.environ.get("LOCALAPPDATA") or str(Path.home()), *parts)


def tools_dir() -> Path:
    return Path(os.environ.get("SHUM_TOOLS_DIR") or home_dir() / "programas")


def old_tools_dir() -> Path | None:
    """Where versions before 0.8.44 installed: still used, nothing is downloaded again."""
    return None if os.environ.get("SHUM_TOOLS_DIR") else _local("SwitchHeroUltimateManager", "programas")


def bundled_dir() -> Path | None:
    """'programas' next to the .exe: the complete zip ships FFmpeg, Deno and 7-Zip there, so a new PC needs no
    download. Only for the packaged program (or SHUM_BUNDLED_DIR in tests)."""
    if os.environ.get("SHUM_BUNDLED_DIR"):
        return Path(os.environ["SHUM_BUNDLED_DIR"])
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent / "programas"
    return None


def _our_dirs() -> list[Path]:
    """Updates installed with one click (tools_dir) win over the copies shipped in the zip."""
    b, old = bundled_dir(), old_tools_dir()
    return [tools_dir()] + ([old] if old else []) + ([b] if b else [])


def add_to_path() -> None:
    """Our programs first, so shutil.which and yt-dlp find them. Called at start-up and after installs."""
    extra = [str(r / d) for r in _our_dirs() for d in ("ffmpeg", "deno", "7zip") if (r / d).is_dir()]
    current = os.environ.get("PATH", "").split(os.pathsep)
    os.environ["PATH"] = os.pathsep.join(extra + [p for p in current if p not in extra])
    use_ytdlp()


# ------------------------------------------------------------------ finding


def _which(*names: str) -> str:
    for n in names:
        p = shutil.which(n)
        if p:
            return p
    return ""


def find_ffmpeg() -> str:
    p, q = _which("ffmpeg"), _which("ffprobe")
    if p and q:
        return p
    local = os.environ.get("LOCALAPPDATA", "")
    hits = glob.glob(os.path.join(local, "Microsoft", "WinGet", "Packages", "*FFmpeg*", "*", "bin", "ffmpeg.exe"))
    return sorted(hits)[-1] if hits else ""


def find_deno() -> str:
    return _which("deno", "node")


def find_7zip() -> str:
    from ..install.archive import seven_zip

    return seven_zip()


def find_ytdlp() -> str:
    z = tools_dir() / "ytdlp" / "yt-dlp.zip"
    if z.is_file():
        return str(z)
    import importlib.util

    return "(embutido no programa)" if importlib.util.find_spec("yt_dlp") else ""


def _good_ytdlp(path: str | Path) -> bool:
    try:
        with zipfile.ZipFile(path) as z:
            return {"yt_dlp/__init__.py", "yt_dlp/version.py"} <= set(z.namelist())
    except (OSError, zipfile.BadZipFile):
        return False


def use_ytdlp(changed: bool = False) -> None:
    """The downloaded yt-dlp (newer) wins over the copy built into the program; drops an already loaded one.
    changed: its file was just replaced (Python would go on reading the new file by the old one's index). A damaged
    file is left out: the built-in copy works."""
    z = str(tools_dir() / "ytdlp" / "yt-dlp.zip")
    if changed and z in sys.path:
        sys.path.remove(z)
        sys.path_importer_cache.pop(z, None)
        getattr(zipimport, "_zip_directory_cache", {}).pop(z, None)
        importlib.invalidate_caches()
    if os.path.isfile(z) and z not in sys.path and _good_ytdlp(z):
        sys.path.insert(0, z)
        for name in [m for m in sys.modules if m == "yt_dlp" or m.startswith(("yt_dlp.", "yt_dlp_ejs"))]:
            del sys.modules[name]


def find_chartgen_folder(configured: str = "") -> str:
    from ..generate.chartgen import CODE, find_chartgen

    if gen_python() or amd_python():  # the program's own environment: its code is the program's copy
        return str(CODE)
    for f in (configured, *(str(d / "chartgen") for d in _our_dirs())):
        cg = find_chartgen(f, default=False) if f else None
        if cg:
            return str(cg.folder)
    return ""


def status(chartgen_path: str = "") -> list[ToolInfo]:
    add_to_path()
    found = {"ffmpeg": find_ffmpeg(), "deno": find_deno(), "7zip": find_7zip(),
             "chartgen": find_chartgen_folder(chartgen_path), "ytdlp": find_ytdlp()}
    out = []
    for key, (name, purpose, size) in TOOLS.items():
        p = found[key]
        out.append(ToolInfo(key, name, purpose, size, p, bool(p) and any(_inside(r, p) for r in _our_dirs())))
    return out


def find(key: str, chartgen_path: str = "") -> str:
    return next(t.path for t in status(chartgen_path) if t.key == key)


def _inside(root: Path, p: str) -> bool:
    try:
        return Path(p).resolve().is_relative_to(root.resolve())
    except (OSError, ValueError):
        return False


# ------------------------------------------------------------------ downloading


@dataclass
class Asset:
    name: str
    url: str
    size: int
    sha256: str


def latest_release(repo: str, fetch=get_json) -> dict:
    try:
        return fetch(GITHUB.format(repo=repo), headers={"Accept": "application/vnd.github+json"}, retries=1)
    except HttpError as e:
        raise ToolError(f"Não consegui consultar o GitHub ({e}). Confira a internet e tente de novo.") from None


LIST = "https://api.github.com/repos/{repo}/releases?per_page=8"
# where each project publishes the SHA-256 of its files: the way in when GitHub's API refuses (it allows 60 questions an
# hour for everybody behind the same internet address)
SUMS = {"BtbN/FFmpeg-Builds": ("releases/download/latest/", "checksums.sha256"),
        "yt-dlp/yt-dlp": ("releases/latest/download/", "SHA2-256SUMS"),
        "denoland/deno": ("releases/latest/download/", "deno-x86_64-pc-windows-msvc.zip.sha256sum")}


def _from_sums(repo: str, text=get_text) -> dict:
    """A release as the API tells it, made from the project's own list of SHA-256."""
    where, name = SUMS[repo]
    base = f"https://github.com/{repo}/{where}"
    doc = text(base + name, max_bytes=1 << 20)
    rows = re.findall(r"^([0-9a-fA-F]{64})\s+\*?(\S+)\s*$", doc, re.M)
    if not rows:  # one file alone: only its hash is there
        rows = [(h, name.rsplit(".", 1)[0]) for h in re.findall(r"\b[0-9a-fA-F]{64}\b", doc)[:1]]
    return {"assets": [{"name": n, "browser_download_url": base + n, "size": 0, "digest": "sha256:" + h.lower()}
                       for h, n in rows]}


def find_asset(repo: str, pattern: str, prefer=None, fetch=get_json, text=None) -> Asset:
    """The official file, whatever goes wrong with one way to it: the newest release; the ones before it (a release
    just made may still be without its files, or name them another way); the project's list of SHA-256."""
    text = text or (get_text if fetch is get_json else None)
    try:
        return pick_asset(latest_release(repo, fetch), pattern, prefer)
    except ToolError as first:
        try:
            older = fetch(LIST.format(repo=repo), headers={"Accept": "application/vnd.github+json"}, retries=0)
        except HttpError:
            older = []
        for rel in older if isinstance(older, list) else []:
            if rel.get("draft") or rel.get("prerelease") and repo not in ("BtbN/FFmpeg-Builds",):
                continue
            try:
                return pick_asset(rel, pattern, prefer)
            except ToolError:
                continue
        if text is not None and repo in SUMS:
            try:
                return pick_asset(_from_sums(repo, text), pattern, prefer)
            except (HttpError, ToolError):
                pass
        raise first


def pick_asset(release: dict, pattern: str, prefer=None) -> Asset:
    rx = re.compile(pattern)
    cands = [a for a in release.get("assets") or [] if rx.fullmatch(a.get("name", ""))]
    if not cands:
        raise ToolError("A versão publicada não tem o arquivo esperado para Windows")
    a = max(cands, key=prefer) if prefer else cands[0]
    digest = a.get("digest") or ""
    if not digest.startswith("sha256:"):
        raise ToolError(f"{a['name']} não tem soma de verificação publicada; por segurança não foi instalado")
    return Asset(a["name"], a["browser_download_url"], int(a.get("size") or 0), digest.split(":", 1)[1].lower())


def fetch_verified(asset: Asset, folder: Path, progress: Progress | None, cancel, max_bytes: int,
                   dl=download) -> Path:
    if not asset.url.startswith("https://github.com/"):
        raise ToolError("Endereço de download inesperado; nada foi baixado")
    dest = folder / asset.name
    if asset.size and shutil.disk_usage(folder).free < asset.size * 3 + (50 << 20):
        raise ToolError(f"Falta espaço no disco para baixar {asset.name} ({asset.size * 3 >> 20} MB livres)")
    for attempt in range(3):  # the line may fall: twice more before giving up
        dest.unlink(missing_ok=True)
        try:
            dl(asset.url, str(dest), max_bytes, (lambda d, t: progress(d, t or asset.size, asset.name)) if progress
               else None, cancel)
            break
        except HttpError as e:
            dest.unlink(missing_ok=True)
            if attempt == 2 or cancel and cancel() or "espaço" in str(e) or e.code in (401, 403, 404, 410):
                raise ToolError(f"O download de {asset.name} falhou: {e}") from None
            time.sleep(RETRY_WAIT * (attempt + 1))
    h = hashlib.sha256()
    with open(dest, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    if h.hexdigest() != asset.sha256:
        dest.unlink(missing_ok=True)
        raise ToolError(f"{asset.name}: o arquivo baixado não confere com o publicado; foi descartado")
    return dest


def _extract(zip_path: Path, dest: Path, want: Callable[[str], str | None]) -> int:
    """Copies the members `want` maps to a relative name (or None to skip). Names are checked."""
    from ..install.archive import clean_name

    n = 0
    with zipfile.ZipFile(zip_path) as z:
        for info in z.infolist():
            if info.is_dir():
                continue
            rel = want(clean_name(info.filename))
            if not rel:
                continue
            target = dest / clean_name(rel)
            target.parent.mkdir(parents=True, exist_ok=True)
            with z.open(info) as src, open(target, "xb") as out:
                shutil.copyfileobj(src, out)
            n += 1
    return n


def _swap_in(staged: Path, final: Path) -> None:
    """Replace `final` with `staged` (both inside tools_dir). In use now (a conversion running): the one there is put
    back, so there is always a working copy."""
    old = final.with_name(f"{final.name}.antigo{time.monotonic_ns()}")
    try:
        if final.exists():
            os.replace(final, old)
        os.replace(staged, final)
    except OSError:
        if old.exists() and not final.exists():
            os.replace(old, final)
        raise ToolError("Ele está em uso agora. A versão que já estava instalada continua valendo; a nova entra na "
                        "próxima vez que o programa abrir.") from None
    shutil.rmtree(old, ignore_errors=True)


def clean_leftovers() -> None:
    """Old copies and temporary folders of an install that was cut off (more than a day ago)."""
    try:
        for p in tools_dir().iterdir():
            if p.is_dir() and (".antigo" in p.name or p.name.startswith(".")) and time.time() - p.stat().st_mtime > 86400:
                shutil.rmtree(p, ignore_errors=True)
    except OSError:
        pass


def _works(exe: Path, *args: str) -> bool:
    """Does the program just unpacked really open? (a broken build, a missing part, the antivirus)"""
    for wait in (0, 3):  # (the antivirus may hold a new file for a moment)
        time.sleep(wait)
        try:
            if subprocess.run([str(exe), *args], capture_output=True, timeout=60, stdin=subprocess.DEVNULL,
                              creationflags=NO_WINDOW).returncode == 0:
                return True
        except (OSError, subprocess.TimeoutExpired):
            continue
    return False


def _must_work(exe: Path, name: str, *args: str) -> None:
    if not _works(exe, *args):
        raise ToolError(f"O {name} baixado não abriu neste PC (o antivírus pode ter bloqueado). Nada foi trocado")


def _version_key(a: dict) -> tuple:
    m = re.search(r"-n(\d+)\.(\d+)", a.get("name", ""))
    return (int(m.group(1)), int(m.group(2))) if m else (0, 0)


# ------------------------------------------------------------------ installers


# "n9.1-latest" in their fixed release, "n9.1-69-g8cae55430e" in the one of the day (GitHub names either the latest)
FFMPEG_ASSET = r"ffmpeg-n\d+\.\d+(?:\.\d+)?-(?:latest|(?:\d+-g)?[0-9a-f]+)-win64-gpl-shared-\d+\.\d+\.zip"


def install_ffmpeg(progress: Progress | None = None, cancel=None, fetch=get_json, dl=download) -> str:
    asset = find_asset("BtbN/FFmpeg-Builds", FFMPEG_ASSET, _version_key, fetch)
    return _install_zip("ffmpeg", asset, 400 << 20, _ffmpeg_member, "ffmpeg.exe", progress, cancel, dl)


def _ffmpeg_member(n: str) -> str | None:
    """bin/* plus the GPL license text, which must travel with the program."""
    if "/bin/" in n:
        return n.split("/bin/", 1)[1]
    return "LICENSE.txt" if n.count("/") == 1 and n.endswith("/LICENSE.txt") else None


def install_deno(progress: Progress | None = None, cancel=None, fetch=get_json, dl=download) -> str:
    asset = find_asset("denoland/deno", r"deno-x86_64-pc-windows-msvc\.zip", None, fetch)
    return _install_zip("deno", asset, 300 << 20, lambda n: "deno.exe" if n.lower().endswith("deno.exe") else None,
                        "deno.exe", progress, cancel, dl)


def _install_zip(key: str, asset: Asset, max_bytes: int, want, exe: str, progress, cancel, dl) -> str:
    root = tools_dir()
    root.mkdir(parents=True, exist_ok=True)
    work = Path(tempfile.mkdtemp(prefix=f".{key}-", dir=root))
    try:
        z = fetch_verified(asset, work, progress, cancel, max_bytes, dl)
        staged = work / key
        staged.mkdir()
        if not _extract(z, staged, want) or not (staged / exe).is_file():
            raise ToolError(f"O pacote de {TOOLS[key][0]} não tem {exe}")
        _must_work(staged / exe, TOOLS[key][0], "-version" if key == "ffmpeg" else "--version")
        (staged / MARK).write_text(asset.sha256, encoding="ascii")
        (staged / NAME).write_text(asset.name, encoding="utf-8")
        _swap_in(staged, root / key)
    finally:
        shutil.rmtree(work, ignore_errors=True)
    add_to_path()
    return str(root / key / exe)


def install_7zip(progress: Progress | None = None, cancel=None, fetch=get_json, dl=download,
                 run=subprocess.run) -> str:
    tool = find_asset("ip7z/7zip", r"7zr\.exe", None, fetch)
    setup = find_asset("ip7z/7zip", r"7z\d+-x64\.exe", None, fetch)
    root = tools_dir()
    root.mkdir(parents=True, exist_ok=True)
    work = Path(tempfile.mkdtemp(prefix=".7zip-", dir=root))
    try:
        zr = fetch_verified(tool, work, progress, cancel, 10 << 20, dl)
        sfx = fetch_verified(setup, work, progress, cancel, 20 << 20, dl)
        out = work / "x"
        # the installer is a 7z archive: 7zr unpacks it (nothing is installed in Windows, no admin)
        r = run([str(zr), "x", "-y", f"-o{out}", str(sfx), "7z.exe", "7z.dll", "License.txt"],
                capture_output=True, timeout=120, creationflags=NO_WINDOW)
        if r.returncode != 0 or not (out / "7z.exe").is_file() or not (out / "7z.dll").is_file():
            raise ToolError("Não consegui extrair o 7-Zip")
        _must_work(out / "7z.exe", "7-Zip")
        (out / MARK).write_text(setup.sha256, encoding="ascii")
        _swap_in(out, root / "7zip")
    finally:
        shutil.rmtree(work, ignore_errors=True)
    add_to_path()
    return str(root / "7zip" / "7z.exe")


def install_ytdlp(progress: Progress | None = None, cancel=None, fetch=get_json, dl=download) -> str:
    asset = find_asset("yt-dlp/yt-dlp", r"yt-dlp", None, fetch)  # the official zipapp (pure Python)
    root = tools_dir()
    root.mkdir(parents=True, exist_ok=True)
    work = Path(tempfile.mkdtemp(prefix=".ytdlp-", dir=root))
    try:
        f = fetch_verified(asset, work, progress, cancel, 50 << 20, dl)
        if not _good_ytdlp(f):
            raise ToolError("O yt-dlp baixado não é o pacote esperado; nada foi trocado")
        staged = work / "ytdlp"
        staged.mkdir()
        os.replace(f, staged / "yt-dlp.zip")
        (staged / MARK).write_text(asset.sha256, encoding="ascii")
        _swap_in(staged, root / "ytdlp")
    finally:
        shutil.rmtree(work, ignore_errors=True)
    use_ytdlp(changed=True)
    return str(root / "ytdlp" / "yt-dlp.zip")


def check_updates(fetch=get_json) -> list[str]:
    """Programs this app installed (in tools_dir) whose newest official file differs from the installed one.
    Offline or GitHub unreachable: those are skipped (nothing to report, nothing changed)."""
    clean_leftovers()
    out = []
    for key, (repo, pattern, prefer) in RELEASES.items():
        folder = tools_dir() / key
        if not folder.is_dir() and key != "ytdlp":
            continue
        try:
            latest = find_asset(repo, pattern, prefer, fetch)
            if not folder.is_dir():
                out.append(key)  # only the yt-dlp inside the program, as old as it is: YouTube changes every few weeks
            elif key == "ffmpeg":
                # a new build of the same version comes out every day (90 MB): only a newer version is worth it
                if prefer({"name": latest.name}) > _ffmpeg_here(folder):
                    out.append(key)
            elif not (folder / MARK).is_file() or (folder / MARK).read_text(encoding="ascii").strip() != latest.sha256:
                out.append(key)
        except (ToolError, OSError, ValueError):
            continue
    return out


def _ffmpeg_here(folder: Path) -> tuple:
    """(major, minor) of the FFmpeg installed: by the name of its file, or asked to itself; (0, 0) when it does not open."""
    if (folder / NAME).is_file():
        return _version_key({"name": (folder / NAME).read_text(encoding="utf-8")})
    try:
        r = subprocess.run([str(folder / "ffmpeg.exe"), "-version"], capture_output=True, text=True, timeout=30,
                           creationflags=NO_WINDOW)
        m = re.search(r"version n?(\d+)\.(\d+)", r.stdout or "")
        return (int(m.group(1)), int(m.group(2))) if m else (0, 0)
    except (OSError, subprocess.TimeoutExpired):
        return (0, 0)


def install_chartgen(progress: Progress | None = None, cancel=None, cpu_only: bool = False, dl=download,
                     popen=subprocess.Popen, run=subprocess.run, gpus: list[str] | None = None) -> str:
    """The generator's libraries, with no window and no script of someone else's: its code ships inside the program
    (generate/chartgen.CODE); here only Python 3.12 (python.org, signature checked), PyTorch for this PC and the
    generator's own requirements go into a short-path environment. AMD cards (RDNA 3/4): AMD's PyTorch; NVIDIA:
    CUDA; anything else: the CPU build. Replaces chartgen's setup.ps1, which ran in a console window with
    "-ExecutionPolicy Bypass" (an antivirus raised an alarm on it). Returns the code folder."""
    from ..generate.chartgen import CODE

    kind, _card = gpu_kind(detect_gpus(run) if gpus is None else gpus)
    if kind == "amd" and not cpu_only:
        try:
            install_chartgen_amd(str(CODE), progress, cancel, dl, run, popen)
            return str(CODE)
        except ToolError as e:
            if "não enxergou a placa" not in str(e):
                raise
            if progress:  # an old driver: the CPU build works today; the card can be prepared later
                progress(0, 0, "A placa AMD não foi aceita; instalando a versão para CPU…")
    cuda = kind == "nvidia" and not cpu_only
    step = _stepper(CODE, progress, cancel, popen, total=12 + 14 + (600 if cuda else 120) + 130 + 6 + 4)
    py312 = _ensure_py312(progress, cancel, dl, run, step)
    venv = gen_venv()
    py = _make_venv(py312, venv, step, run, "Criando o ambiente do gerador…")
    step([str(py), "-m", "pip", "install", "--upgrade", "pip", "--quiet"], "Atualizando o pip…")
    step([str(py), "-m", "pip", "install", "--no-cache-dir", "torch==2.9.1", "torchaudio==2.9.1", "--index-url",
          TORCH_CUDA if cuda else TORCH_CPU],
         "Baixando o PyTorch para a placa NVIDIA…" if cuda else "Baixando o PyTorch para a CPU…")
    step([str(py), "-m", "pip", "install", "--no-cache-dir", "-r", "requirements.txt"], "Instalando o resto do gerador…")
    step([str(py), "-m", "pip", "install", "--no-cache-dir", "basic-pitch==0.4.0", "--no-deps"],
         "Instalando o basic-pitch…")  # its wheel asks for a tensorflow that does not exist; ONNX is enough
    step.say("Conferindo o gerador…", 10**6)
    try:
        r = run([str(py), "-c", "import torch, chartgen.pipeline"], cwd=str(CODE), capture_output=True, text=True,
                timeout=600, creationflags=NO_WINDOW)
        why = (r.stderr or "").strip().splitlines()[-1:] if r.returncode else []
    except (OSError, subprocess.TimeoutExpired) as e:
        why = [str(e)]
    if why:
        raise ToolError("A instalação do gerador não chegou ao fim: " + why[0][:200] + ". Clique em Tentar de novo.")
    (venv / GEN_OK).write_text("ok", encoding="ascii")
    return str(CODE)


TORCH_CUDA = "https://download.pytorch.org/whl/cu126"  # chartgen's own choice: wants no very new driver
TORCH_CPU = "https://download.pytorch.org/whl/cpu"
GEN_OK = "SWITCHWAVE_OK"


def gen_venv() -> Path:
    """Short path too (see amd_venv): %LOCALAPPDATA%\\SWG."""
    if os.environ.get("SHUM_GEN_DIR"):
        return Path(os.environ["SHUM_GEN_DIR"])
    old = _local("SWG")  # made by an older version: kept
    return old if (old / GEN_OK).is_file() else home_dir() / "gen"


def gen_python() -> str:
    py = gen_venv() / "Scripts" / "python.exe"
    return str(py) if py.is_file() and (gen_venv() / GEN_OK).is_file() else ""


# About how long each step takes (seconds; measured on a 500 Mb/s line, CPU build 282 s in all): pip tells no
# progress without a terminal, so the bar moves by these, as an estimate, and never claims 100 % before the end.
_SECS = {"Criando o ambiente": 12, "Atualizando o pip": 14, "Instalando o Python 3.12": 40,
         "Baixando o PyTorch para a CPU": 120, "Baixando o PyTorch para a placa NVIDIA": 600,
         "Baixando o ROCm": 420, "Baixando o PyTorch da AMD": 200, "Instalando o resto": 130,
         "Instalando o basic-pitch": 6}


def _make_venv(py312: str, venv: Path, step, run, what: str) -> Path:
    """The environment's python.exe; one cut off half way (no pip in it) is made again instead of failing for ever."""
    py = venv / "Scripts" / "python.exe"
    if py.is_file():
        try:
            ok = run([str(py), "-m", "pip", "--version"], capture_output=True, text=True, timeout=120,
                     creationflags=NO_WINDOW).returncode == 0
        except (OSError, subprocess.TimeoutExpired):
            ok = False
        if ok:
            return py
        shutil.rmtree(venv, ignore_errors=True)
    step([py312, "-m", "venv", str(venv)], what)
    return py


def _stepper(folder, progress, cancel, popen, total: int = 0):
    """Runs one install command with no window; its own error message goes into the ToolError. With `total`
    (seconds for the whole install), progress goes as thousandths of it: (done, 1000, text)."""
    base = [0]

    def say(text: str, at: float | None = None) -> None:
        at = base[0] if at is None else at
        if progress:
            progress(min(990, int(1000 * at / total)), 1000, text) if total else progress(0, 0, text)

    def step(args: list[str], what: str) -> None:
        secs = next((v for k, v in _SECS.items() if what.startswith(k)), 30)
        say(what, base[0])
        start = time.monotonic()
        with tempfile.TemporaryFile() as out:
            proc = popen(args, cwd=str(folder), stdout=out, stderr=subprocess.STDOUT,
                         stdin=subprocess.DEVNULL, creationflags=NO_WINDOW)
            while proc.poll() is None:
                if cancel and cancel():
                    proc.kill()
                    raise ToolError("Cancelado; rode de novo para continuar de onde parou")
                time.sleep(1)
                if total:  # never past the step's own share until it really ends
                    say(what, base[0] + min(time.monotonic() - start, secs * 0.95))
            out.seek(0)
            tail = [x for x in out.read()[-3000:].decode("utf-8", "replace").splitlines() if x.strip()]
        base[0] += secs
        if proc.returncode != 0:
            why = next((x.strip() for x in reversed(tail) if x.strip().startswith("ERROR")), tail[-1] if tail else "")
            raise ToolError(f"Falhou: {what.rstrip('…')}. {why[:300]}".rstrip())
    step.say = say
    return step


def _ensure_py312(progress, cancel, dl, run, step) -> str:
    """Python 3.12 only for this program (python.org installer, PSF signature checked, quiet, per user)."""
    py312 = _find_py312(run)
    if py312:
        return py312
    work = Path(tempfile.mkdtemp(prefix=".py312-", dir=tools_dir()))
    try:
        exe = work / "python-3.12.10-amd64.exe"
        try:
            dl(PY312, str(exe), 60 << 20, (lambda d, t: progress(d, t, "Python 3.12")) if progress else None, cancel)
        except HttpError as e:
            raise ToolError(f"O download do Python 3.12 falhou: {e}") from None
        if not _signed_by_psf(exe, run):
            raise ToolError("O instalador do Python baixado não tem a assinatura da Python Software Foundation; "
                            "nada foi instalado")
        target = tools_dir() / "python312"
        step([str(exe), "/quiet", "InstallAllUsers=0", f"TargetDir={target}", "Include_launcher=0",
              "PrependPath=0", "Include_test=0", "Shortcuts=0", "AssociateFiles=0"],
             "Instalando o Python 3.12 só para o SwitchWave…")
    finally:
        shutil.rmtree(work, ignore_errors=True)
    py312 = _find_py312(run)
    if not py312:
        raise ToolError("O Python 3.12 não ficou pronto")
    return py312


# ------------------------------------------------------------------ chartgen on AMD graphics cards
# chartgen's own setup knows only NVIDIA (CUDA) or CPU. AMD publishes PyTorch for Windows built on ROCm, which
# torch reports through the same torch.cuda API chartgen uses (chartgen/stems.py, lyrics.py), so chartgen runs on
# the card unchanged. Those wheels exist only for Python 3.12 (chartgen's venv uses 3.13), so a second venv,
# .venv-amd, is made beside it. Source: rocm.docs.amd.com › Radeon › Windows › "PyTorch via PIP installation"
# (ROCm 7.2.1, torch 2.9.1, read 2026-12-03; needs the AMD graphics driver 26.2.2 or newer).
AMD_ROCM = "https://repo.radeon.com/rocm/windows/rocm-rel-7.2.1/"
AMD_SDK = [AMD_ROCM + n for n in ("rocm_sdk_core-7.2.1-py3-none-win_amd64.whl",
                                  "rocm_sdk_devel-7.2.1-py3-none-win_amd64.whl",
                                  "rocm_sdk_libraries_custom-7.2.1-py3-none-win_amd64.whl", "rocm-7.2.1.tar.gz")]
AMD_TORCH = [AMD_ROCM + n for n in ("torch-2.9.1%2Brocm7.2.1-cp312-cp312-win_amd64.whl",
                                    "torchaudio-2.9.1%2Brocm7.2.1-cp312-cp312-win_amd64.whl",
                                    "torchvision-0.24.1%2Brocm7.2.1-cp312-cp312-win_amd64.whl")]
PY312 = "https://www.python.org/ftp/python/3.12.10/python-3.12.10-amd64.exe"  # last 3.12 with a Windows installer
AMD_OK = "SWITCHWAVE_OK"  # written in .venv-amd only after torch saw the card
# Cards in AMD's Windows ROCm list (RDNA 3 / RDNA 4 and the Ryzen AI APUs); older Radeons keep the CPU.
_AMD_ROCM_CARD = re.compile(r"RX\s*[79]\d{3}|PRO\s*W[79]\d{3}|AI\s*PRO\s*R9\d{3}|Radeon\s*8[89]0M|80[4-6]0S",
                            re.I)


def detect_gpus(run=subprocess.run) -> list[str]:
    """Names of the graphics cards (Windows asks the driver; nothing is sent anywhere)."""
    try:
        r = run(["powershell", "-NoProfile", "-Command",
                 "(Get-CimInstance Win32_VideoController).Name"], capture_output=True, text=True, timeout=20,
                creationflags=NO_WINDOW)
        return [x.strip() for x in (r.stdout or "").splitlines() if x.strip()]
    except (OSError, subprocess.TimeoutExpired):
        return []


def gpu_kind(names: list[str]) -> tuple[str, str]:
    """('nvidia'|'amd'|'amd-old'|'', card name). NVIDIA wins when there are both."""
    for n in names:
        if "nvidia" in n.lower():
            return "nvidia", n
    for n in names:
        low = n.lower()
        if "amd" in low or "radeon" in low:
            return ("amd" if _AMD_ROCM_CARD.search(n) else "amd-old"), n
    return "", names[0] if names else ""


def _find_py312(run=subprocess.run) -> str:
    for d in _our_dirs():
        own = d / "python312" / "python.exe"
        if own.is_file():
            return str(own)
    try:
        r = run(["py", "-3.12", "-c", "import sys; print(sys.executable)"], capture_output=True, text=True,
                timeout=30, creationflags=NO_WINDOW)
        exe = (r.stdout or "").strip().splitlines()[-1] if r.returncode == 0 and r.stdout.strip() else ""
        return exe if exe and Path(exe).is_file() else ""
    except (OSError, subprocess.TimeoutExpired, IndexError):
        return ""


def _signed_by_psf(path: Path, run=subprocess.run) -> bool:
    """The Python installer must carry a valid Windows signature of the Python Software Foundation."""
    cmd = (f"$s = Get-AuthenticodeSignature -LiteralPath '{path}'; "
           "if ($s.Status -eq 'Valid' -and $s.SignerCertificate.Subject -match 'Python Software Foundation') "
           "{ 'ok' } else { 'no' }")
    try:
        r = run(["powershell", "-NoProfile", "-Command", cmd], capture_output=True, text=True, timeout=60,
                creationflags=NO_WINDOW)
        return (r.stdout or "").strip() == "ok"
    except (OSError, subprocess.TimeoutExpired):
        return False


def amd_venv() -> Path:
    """The AMD environment lives at a SHORT path: AMD's ROCm wheels hold files whose names alone are ~155
    characters, so inside the chartgen folder they pass Windows' 260-character limit and pip fails
    (seen on 2026-12-03: "No such file or directory … TensileLibrary_…gfx1200.co")."""
    if os.environ.get("SHUM_AMD_DIR"):
        return Path(os.environ["SHUM_AMD_DIR"])
    old = _local("SWA")  # made by an older version: kept
    return old if (old / AMD_OK).is_file() else home_dir() / "amd"  # Documents\SwitchWave\amd is short enough


def amd_python(chartgen_folder: str | os.PathLike = "") -> str:
    """python.exe of the AMD environment when it was made and checked; "" otherwise."""
    venv = amd_venv()
    py = venv / "Scripts" / "python.exe"
    return str(py) if py.is_file() and (venv / AMD_OK).is_file() else ""


def install_chartgen_amd(chartgen_folder: str, progress: Progress | None = None, cancel=None, dl=download,
                         run=subprocess.run, popen=subprocess.Popen) -> str:
    """Python 3.12 (python.org, signature checked) + AMD's ROCm PyTorch + chartgen's own requirements in
    chartgen/.venv-amd. Returns its python.exe; raises ToolError (in Portuguese) when the card is not accepted."""
    folder = Path(chartgen_folder)
    if not (folder / "chartgen" / "__main__.py").is_file() or not (folder / "requirements.txt").is_file():
        raise ToolError("Instale o chartgen primeiro (Gerar Chart › Gerar áudio com IA)")

    step = _stepper(folder, progress, cancel, popen, total=12 + 14 + 420 + 200 + 130 + 6 + 4)
    say = step.say

    py312 = _ensure_py312(progress, cancel, dl, run, step)
    venv = amd_venv()
    py = _make_venv(py312, venv, step, run, "Criando o ambiente do chartgen para placa AMD…")
    step([str(py), "-m", "pip", "install", "--upgrade", "pip", "--quiet"], "Atualizando o pip…")
    step([str(py), "-m", "pip", "install", "--no-cache-dir", *AMD_SDK], "Baixando o ROCm da AMD…")
    step([str(py), "-m", "pip", "install", "--no-cache-dir", *AMD_TORCH], "Baixando o PyTorch da AMD…")
    step([str(py), "-m", "pip", "install", "-r", "requirements.txt"], "Instalando o resto do chartgen…")
    step([str(py), "-m", "pip", "install", "basic-pitch==0.4.0", "--no-deps"], "Instalando o basic-pitch…")
    say("Conferindo se o PyTorch enxerga a placa…")
    r = run([str(py), "-c", "import sys, torch; sys.exit(0 if torch.cuda.is_available() else 3)"],
            capture_output=True, text=True, timeout=600, cwd=str(folder), creationflags=NO_WINDOW)
    if r.returncode != 0:
        raise ToolError("O PyTorch da AMD foi instalado, mas não enxergou a placa: ela não é aceita por ele ou o "
                        "driver está antigo. Atualize o driver da AMD para a versão 26.2.2 ou mais nova (AMD "
                        "Software: Adrenalin) e clique de novo; enquanto isso o chartgen usa a CPU.")
    (venv / AMD_OK).write_text("ok", encoding="ascii")
    return str(py)


INSTALLERS = {"ffmpeg": install_ffmpeg, "deno": install_deno, "7zip": install_7zip, "chartgen": install_chartgen,
              "ytdlp": install_ytdlp}
# key -> (GitHub repo, asset name, preference): the same files the installers use, for check_updates
RELEASES = {
    "ffmpeg": ("BtbN/FFmpeg-Builds", FFMPEG_ASSET, _version_key),
    "deno": ("denoland/deno", r"deno-x86_64-pc-windows-msvc\.zip", None),
    "7zip": ("ip7z/7zip", r"7z\d+-x64\.exe", None),
    "ytdlp": ("yt-dlp/yt-dlp", r"yt-dlp", None),
}
