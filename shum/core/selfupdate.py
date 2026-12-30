"""SwitchWave's own updates, from its GitHub page (Releases).

check() asks GitHub for the latest published version; download() fetches its zip only from github.com, checks it
against the SHA-256 GitHub publishes for it (nothing else is accepted), and unpacks it (names checked) into the
program's data folder; apply() writes a small script that waits for SwitchWave to close, copies the new files over
the program's folder (the music library and the settings live elsewhere: they are never touched) and opens it
again. Nothing inside the downloaded package is run except the new SwitchWave.exe itself."""

from __future__ import annotations

import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

from ..providers.http import get_json
from .config import app_data_dir
from .tools import ToolError, fetch_verified, latest_release, pick_asset, _extract

REPO = "AlexMagoDev/switchwave-ultimate-manager"  # the official page only (shum.OFFICIAL_PAGE)
PAGE = f"https://github.com/{REPO}/releases"
ASSET = r"SwitchWave-[0-9][\w.\-]*\.zip"
MAX_BYTES = 700 * 1024 * 1024


def version_key(v: str) -> tuple[int, ...]:
    """'v0.8.80-dev' -> (0, 8, 80): only the numbers before the label count."""
    head = (v or "").strip().lstrip("vV").split("-", 1)[0]
    return tuple(int(n) for n in re.findall(r"\d+", head))


def check(current: str, fetch=get_json) -> dict | None:
    """The newer published version ({"version", "notes", "release"}), or None when this one is the newest."""
    rel = latest_release(REPO, fetch)
    tag = str(rel.get("tag_name") or rel.get("name") or "")
    if not tag or version_key(tag) <= version_key(current):
        return None
    return {"version": tag.lstrip("vV"), "notes": str(rel.get("body") or ""), "release": rel}


def can_update_itself() -> bool:
    """Only the program from the zip (SwitchWave.exe) replaces its own files; run from the code it cannot."""
    return bool(getattr(sys, "frozen", False)) and Path(sys.executable).name.lower() == "switchwave.exe"


def work_dir() -> Path:
    return app_data_dir() / "atualizacao"


def download(info: dict, progress=None, cancel=None) -> Path:
    """Downloads and checks the new version; returns the folder with its files (SwitchWave.exe at the top)."""
    asset = pick_asset(info["release"], ASSET)  # refuses an asset without a published SHA-256
    folder = work_dir()
    shutil.rmtree(folder, ignore_errors=True)
    folder.mkdir(parents=True, exist_ok=True)
    free = shutil.disk_usage(folder).free
    if asset.size and free < asset.size * 3:
        raise ToolError("Não há espaço livre suficiente no disco para baixar a atualização.")
    zip_path = fetch_verified(asset, folder, progress, cancel, MAX_BYTES)
    staged = folder / "novo"
    staged.mkdir()

    def want(name: str) -> str | None:  # the zip holds one folder, SwitchWave/, with the program inside
        first, _, rest = name.partition("/")
        return rest if first.lower() == "switchwave" and rest else None
    _extract(zip_path, staged, want)
    zip_path.unlink(missing_ok=True)
    if not (staged / "SwitchWave.exe").is_file():
        shutil.rmtree(folder, ignore_errors=True)
        raise ToolError("O pacote baixado não tem o SwitchWave.exe; nada foi mudado.")
    return staged


def apply(staged: Path, pid: int, restart: bool = True, spawn=None) -> bool:
    """After SwitchWave (pid) closes: the new files over the program's folder, then it opens again (restart).
    The new SwitchWave.exe (downloaded and checked by download()) does it itself: `apply-update` waits for this
    one to close, copies its own folder over the old one and opens the program; no script, no console."""
    if not can_update_itself():
        return False
    install = Path(sys.executable).resolve().parent
    staged = Path(staged).resolve()
    if work_dir().resolve() not in staged.parents or not (staged / "SwitchWave.exe").is_file():
        return False  # only what download() unpacked
    args = [str(staged / "SwitchWave.exe"), "apply-update", str(install), str(int(pid)), "1" if restart else "0"]
    if spawn is not None:
        return spawn(args, str(staged))
    subprocess.Popen(args, cwd=str(staged), creationflags=0x08000000 | 0x00000008, close_fds=True)
    return True


def _wait_closed(pid: int, seconds: float = 120) -> None:
    if os.name != "nt":
        return
    import ctypes

    k = ctypes.windll.kernel32
    h = k.OpenProcess(0x00100000, False, int(pid))  # SYNCHRONIZE
    if h:
        k.WaitForSingleObject(h, int(seconds * 1000))
        k.CloseHandle(h)


def finish(install: str, pid: str, restart: str = "1") -> int:
    """Run by the NEW SwitchWave.exe from the download folder: waits for the old one, copies itself over it."""
    import time

    src = Path(sys.executable).resolve().parent
    dest = Path(install).resolve()
    if not (dest / "SwitchWave.exe").is_file() or src == dest:
        return 1  # only over a SwitchWave folder, never anywhere else
    failed = False
    _wait_closed(int(pid))
    for attempt in range(30):  # a file still held for a moment (antivirus, the old window closing): again
        try:
            shutil.copytree(src, dest, dirs_exist_ok=True)
            break
        except OSError:
            time.sleep(1)
    else:
        restart, failed = "1", True  # could not finish: the program opens again anyway, and offers the update later
    if restart == "1":
        subprocess.Popen([str(dest / "SwitchWave.exe")], cwd=str(dest), creationflags=0x00000008, close_fds=True)
    return 1 if failed else 0


def clean_leftovers() -> None:
    """At a normal start: the download folder of an update already installed goes away."""
    w = work_dir()
    if w.exists() and w.resolve() not in Path(sys.executable).resolve().parents:
        shutil.rmtree(w, ignore_errors=True)
