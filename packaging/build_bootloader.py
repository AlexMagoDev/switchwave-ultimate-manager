"""Rebuilds PyInstaller's launcher (bootloader) on this PC, as PyInstaller's docs advise against antivirus false
positives: the stock launcher is shared by thousands of programs, some malicious, so antivirus programs distrust it.

Needs the free MinGW-w64 compiler (winget install BrechtSanders.WinLibs.POSIX.UCRT). Run once, and again after
updating PyInstaller:  python packaging/build_bootloader.py
The original launchers are kept in ...\\PyInstaller\\bootloader\\original-Windows-64bit-intel.
"""

from __future__ import annotations

import glob
import os
import shutil
import subprocess
import sys
import tarfile
import tempfile
from pathlib import Path

import PyInstaller

BOOT = Path(PyInstaller.__file__).parent / "bootloader" / "Windows-64bit-intel"
BACKUP = BOOT.parent / "original-Windows-64bit-intel"


def is_custom() -> bool:
    """True when the launcher in use is not the stock one shipped with PyInstaller."""
    return (BACKUP / "runw.exe").is_file() and (BACKUP / "runw.exe").read_bytes() != (BOOT / "runw.exe").read_bytes()


def main() -> None:
    gcc = glob.glob(os.path.expandvars(r"%LOCALAPPDATA%\Microsoft\WinGet\Packages\BrechtSanders.WinLibs*\mingw64\bin"))
    if not gcc:
        raise SystemExit("Instale o compilador: winget install BrechtSanders.WinLibs.POSIX.UCRT")
    with tempfile.TemporaryDirectory() as tmp:
        subprocess.run([sys.executable, "-m", "pip", "download", f"pyinstaller=={PyInstaller.__version__}",
                        "--no-binary", ":all:", "--no-deps", "-d", tmp], check=True)
        src = next(Path(tmp).glob("pyinstaller-*.tar.gz"))
        with tarfile.open(src) as t:
            t.extractall(tmp, filter="data")
        root = next(p for p in Path(tmp).iterdir() if p.is_dir())
        env = dict(os.environ, PATH=gcc[0] + os.pathsep + os.environ["PATH"])
        subprocess.run([sys.executable, "./waf", "distclean", "all", "--target-arch=64bit", "--gcc"],
                       cwd=root / "bootloader", env=env, check=True)
        BACKUP.mkdir(exist_ok=True)
        for exe in ("run.exe", "run_d.exe", "runw.exe", "runw_d.exe"):
            if not (BACKUP / exe).exists():
                shutil.copy2(BOOT / exe, BACKUP / exe)
            shutil.copy2(root / "PyInstaller" / "bootloader" / "Windows-64bit-intel" / exe, BOOT / exe)
    print("Iniciador recompilado e instalado:", BOOT)


if __name__ == "__main__":
    main()
