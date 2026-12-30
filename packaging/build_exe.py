"""Builds dist/SwitchWave/ (folder with the .exe) with PyInstaller, plus the complete zip.

Run: python packaging/build_exe.py   (or Gerar-executavel.bat). The complete zip also ships FFmpeg, Deno and 7-Zip
in `programas/` (downloaded with the app's own one-click installers: official GitHub releases, SHA-256 checked),
so a new PC needs no download. chartgen (~5.5 GB, per machine) stays a one-click install.
`--sem-programas` builds without them."""

from __future__ import annotations

import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
NAME = "SwitchWave"

LICENSES = """Programas incluídos nesta pasta (cada um com a licença do próprio projeto)

FFmpeg  -> pasta ffmpeg  ({ffmpeg})
  Licença: GNU GPL versão 3 (ffmpeg/LICENSE.txt). Build de BtbN: https://github.com/BtbN/FFmpeg-Builds
  Código-fonte: https://ffmpeg.org/download.html e as releases de BtbN, que indicam cada fonte usada.
Deno    -> pasta deno  ({deno})
  Licença: MIT (deno/LICENSE.md). https://github.com/denoland/deno
7-Zip   -> pasta 7zip  ({seven})
  Licença: GNU LGPL + restrição do unRAR (7zip/License.txt). https://github.com/ip7z/7zip

Baixados das releases oficiais no GitHub, com a soma SHA-256 publicada conferida.
Se você instalar uma versão nova pela página "Programas extras", ela fica em
%LOCALAPPDATA%\\SwitchHeroUltimateManager\\programas e passa a ser usada no lugar destas.
"""


def _first_line(exe: str, *args: str) -> str:
    r = subprocess.run([exe, *args], capture_output=True, text=True, timeout=60)
    text = (r.stdout or r.stderr).strip()
    return text.splitlines()[0].split(" Copyright")[0].strip(" :") if text else "?"


def bundle_licenses(out: Path) -> None:
    """Every license the bundled parts ask to travel with them: Python's, Qt's LGPL (PySide6's wheel only has a
    pointer to the commercial one) and each Python package found inside _internal, in licencas/<name>/."""
    import importlib.metadata as md

    dest = out / "licencas"
    shutil.rmtree(dest, ignore_errors=True)
    dest.mkdir()
    py = Path(sys.base_prefix) / "LICENSE.txt"
    if py.is_file():
        (dest / "Python").mkdir()
        shutil.copy2(py, dest / "Python" / "LICENSE.txt")
    (dest / "Qt-PySide6").mkdir()
    shutil.copy2(ROOT / "packaging" / "licenses" / "LGPL-3.0.txt", dest / "Qt-PySide6" / "LGPL-3.0.txt")
    inside = {p.name.lower() for p in (out / "_internal").iterdir()}
    for d in md.distributions():
        name = d.metadata.get("Name") or ""
        tops = (d.read_text("top_level.txt") or "").split() or [name.replace("-", "_")]
        if not any(t.lower() in inside for t in tops):
            continue  # not bundled
        files = [f for f in (d.files or []) if any(k in f.name.upper() for k in ("LICEN", "COPYING", "NOTICE"))]
        for f in files:
            src = Path(d.locate_file(f))
            if src.is_file():
                (dest / name).mkdir(exist_ok=True)
                shutil.copy2(src, dest / name / src.name)


def bundle_tools(out: Path) -> None:
    """The app's own one-click installers, pointed at dist/.../programas."""
    folder = out / "programas"
    os.environ["SHUM_TOOLS_DIR"] = str(folder)
    from shum.core import tools

    def progress(done, total, what):
        if total and done >= total:
            print(f"  {what}: {total >> 20} MB")

    paths = {}
    for key in ("ffmpeg", "deno", "7zip"):
        print(f"Incluindo {tools.TOOLS[key][0]}...")
        paths[key] = tools.INSTALLERS[key](progress)
    if not (folder / "ffmpeg" / "LICENSE.txt").is_file():
        raise SystemExit("O pacote do FFmpeg veio sem LICENSE.txt; não dá para distribuir sem a licença.")
    deno_dir = Path(paths["deno"]).parent  # the release zip has only deno.exe: its MIT license goes beside it
    shutil.copy2(ROOT / "packaging" / "licenses" / "Deno-LICENSE.md", deno_dir / "LICENSE.md")
    (folder / "LICENCAS.txt").write_text(LICENSES.format(
        ffmpeg=_first_line(paths["ffmpeg"], "-version")[:70], deno=_first_line(paths["deno"], "--version"),
        seven=_first_line(paths["7zip"])[:70]), encoding="utf-8")


VERSION_INFO = """VSVersionInfo(
  ffi=FixedFileInfo(filevers={nums}, prodvers={nums}),
  kids=[StringFileInfo([StringTable('041604B0', [
    StringStruct('CompanyName', 'SwitchWave'),
    StringStruct('LegalCopyright', '© 2026 SwitchWave'),
    StringStruct('ProductName', 'SwitchWave — Ultimate Chart Manager'),
    StringStruct('FileDescription', 'SwitchWave — Ultimate Chart Manager'),
    StringStruct('ProductVersion', '{ver}'), StringStruct('FileVersion', '{ver}'),
    StringStruct('OriginalFilename', 'SwitchWave.exe'), StringStruct('InternalName', 'SwitchWave')])]),
    VarFileInfo([VarStruct('Translation', [0x0416, 1200])])])
"""


def version_file(version: str) -> Path:
    """Windows file properties (Details tab): company, product, version and copyright. Antivirus heuristics
    distrust programs with these fields empty; UPX packing (--noupx) is also left off for the same reason."""
    nums = tuple((list(map(int, re.findall(r"\d+", version)[:3])) + [0, 0, 0, 0])[:4])
    f = ROOT / "build" / "version_info.txt"
    f.parent.mkdir(exist_ok=True)
    f.write_text(VERSION_INFO.format(nums=nums, ver=version), encoding="utf-8")
    return f


def export_dirs() -> list[Path]:
    """Where each finished zip is also copied: the folders named in packaging/export_dir.txt, one per line (not in
    git; e.g. the Google Drive one and one on the PC)."""
    f = ROOT / "packaging" / "export_dir.txt"
    if not f.is_file():
        return []
    dirs = [Path(line.strip()) for line in f.read_text(encoding="utf-8").splitlines() if line.strip()]
    return [d for d in dirs if d.is_dir()]


def next_version(exports: list[Path]) -> str:
    """The version in shum/__init__.py; when its zip is already in the export folder, the last number goes up
    (0.8.1 -> 0.8.2) and is saved, so every exported zip has its own version."""
    import re

    init = ROOT / "shum" / "__init__.py"
    text = init.read_text(encoding="utf-8")
    ver = re.search(r'__version__ = "([^"]+)"', text).group(1)
    while any((d / f"{NAME}-{ver}.zip").exists() for d in exports):
        ver = re.sub(r"(\d+)(?=\D*$)", lambda m: str(int(m.group(1)) + 1), ver, count=1)
    if f'"{ver}"' not in text:
        init.write_text(re.sub(r'__version__ = "[^"]+"', f'__version__ = "{ver}"', text), encoding="utf-8")
        print(f"Nova versão: {ver}")
    return ver


def main() -> int:
    sys.path.insert(0, str(ROOT))
    exports = export_dirs()
    __version__ = next_version(exports)

    sys.path.insert(0, str(ROOT / "packaging"))
    from build_bootloader import is_custom

    if not is_custom():  # stock launcher: more antivirus false positives
        print("AVISO: o iniciador do PyInstaller é o padrão. Rode uma vez: python packaging/build_bootloader.py")
    args = [sys.executable, "-m", "PyInstaller", "--noconfirm", "--clean", "--windowed", "--noupx", "--name", NAME,
            "--distpath", str(ROOT / "dist"), "--workpath", str(ROOT / "build"), "--specpath", str(ROOT / "build"),
            "--paths", str(ROOT), "--collect-data", "pykakasi", "--collect-data", "pypinyin",
            "--icon", str(ROOT / "shum" / "assets" / "img" / "switchwave.ico"),
            "--version-file", str(version_file(__version__)),
            "--add-data", f"{ROOT / 'shum' / 'assets'}{os.pathsep}shum/assets", "--add-data", f"{ROOT / 'shum' / 'third_party'}{os.pathsep}shum/third_party", "--hidden-import", "PySide6.QtSvg", "--hidden-import", "PySide6.QtMultimedia", "--hidden-import", "PySide6.QtMultimediaWidgets", "--hidden-import", "PySide6.QtNetwork",
            "--exclude-module", "PIL",
            "--exclude-module", "pytest", "--exclude-module", "mido", "--exclude-module", "tkinter",
            str(ROOT / "packaging" / "launch.py")]
    print(" ".join(args))
    r = subprocess.run(args, cwd=ROOT)
    if r.returncode:
        return r.returncode
    out = ROOT / "dist" / NAME
    for doc in ("README.md", "THIRD_PARTY_LICENSES.md", "LICENSE"):  # (the working notes stay on the developer's PC)
        shutil.copy2(ROOT / doc, out / doc)
    bundle_licenses(out)
    (out / "VERSAO.txt").write_text(f"SwitchWave — Ultimate Chart Manager {__version__}\n", encoding="utf-8")
    if "--sem-programas" not in sys.argv:
        bundle_tools(out)
    archive = shutil.make_archive(str(ROOT / "dist" / f"{NAME}-{__version__}"), "zip", ROOT / "dist", NAME)
    print(f"Pronto: {out / (NAME + '.exe')}")
    print(f"Para levar a outro computador: {archive} (descompacte e abra o .exe)")
    for export in exports:
        try:
            shutil.copy2(archive, export / Path(archive).name)
            print(f"Copiado para: {export / Path(archive).name}")
        except OSError as e:  # one folder full or offline (Drive): the others still get it
            print(f"AVISO: não deu para copiar para {export}: {e}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
