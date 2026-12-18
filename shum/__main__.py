"""Entry point: `python -m shum` opens the app; `python -m shum scan PASTA` prints a report."""

from __future__ import annotations

import argparse
import sys
from collections import Counter


def _scan_cli(path: str, large_mb: int) -> int:
    from .core.paths import format_size
    from .library.issues import ISSUES
    from .library.scanner import find_duplicates, scan_library

    res = scan_library(path, large_video_mb=large_mb)
    codes = Counter(i["code"] for s in res.songs for i in s.issues)
    print(f"Músicas encontradas: {len(res.songs)} em {res.seconds:.1f} s (somente leitura)")
    print(f"Espaço total: {format_size(sum(s.total_size for s in res.songs))}")
    print(f"Grupos de possíveis duplicatas: {len(find_duplicates(res.songs))}")
    for code, n in sorted(codes.items(), key=lambda kv: -kv[1]):
        print(f"  {ISSUES[code][1]}: {n}")
    for s in res.songs:
        if s.parse_error:
            print(f"  [erro] {s.rel_path}: {s.parse_error}")
    return 0


def _selftest(out: str, network: bool = False) -> int:
    """Checks the packaged program (bundled data, Qt) without touching any library; writes a JSON report."""
    import json
    import os

    res: dict[str, object] = {}
    try:
        from . import __version__
        from .formats.chart import parse_chart_text
        from .lyrics.romanize import pinyin_line, romaji_line

        res["version"] = __version__
        res["romaji"] = romaji_line("東京")
        res["pinyin"] = pinyin_line("你好")
        chart = "\n".join(["[Song]", "{", "  Resolution = 192", "}", "[SyncTrack]", "{", "  0 = B 120000", "}",
                           "[ExpertSingle]", "{", "  0 = N 0 0", "}", ""])
        res["chart_notes"] = parse_chart_text(chart).notes
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        from PySide6.QtWidgets import QApplication

        from .ui import app as _app  # noqa: F401 - every page imports
        QApplication.instance() or QApplication([])
        from .ui.design import asset, icon_pixmap, load_fonts

        res["ui"] = "ok"
        res["fonte"] = load_fonts()
        res["icone_svg"] = not icon_pixmap("house", "#FFFFFF", 20).isNull()
        from PySide6.QtMultimedia import QMediaFormat

        res["player_ogg"] = QMediaFormat.Ogg in QMediaFormat().supportedFileFormats(QMediaFormat.Decode)
        res["arte"] = all(os.path.isfile(asset("img", f)) for f in ("logo.png", "icon.png", "hero.jpg"))
        from .core import tools

        res["tools"] = {t.key: t.path for t in tools.status()}
        res["tools_dir"] = str(tools.tools_dir())
        import ssl

        res["certificates"] = len(ssl.create_default_context().get_ca_certs()) > 0 or "sistema"
        import yt_dlp  # noqa: F401
        import yt_dlp_ejs  # noqa: F401
        res["yt_dlp"] = "ok"
        if network:  # HTTPS from the packaged program + one real one-click install (Deno, ~45 MB)
            import subprocess

            from .importers.spotify_public import read_public

            res["spotify_sem_login"] = len(read_public("https://open.spotify.com/album/4yP0hdKOZPNshxUOjY0cZj").tracks)
            path = tools.find_deno() or tools.install_deno()
            ran = subprocess.run([path, "--version"], capture_output=True, text=True, timeout=60,
                                 creationflags=tools.NO_WINDOW)
            res["deno"] = ran.stdout.splitlines()[0] if ran.stdout else ran.stderr[:200]
            import tempfile  # the sound chartgen gets from a YouTube link (it failed with 403 in the program)

            from .media.video_search import download_audio

            tools.use_ytdlp()
            import yt_dlp as _y

            res["yt_dlp_versao"] = _y.version.__version__
            with tempfile.TemporaryDirectory() as tmp:
                got = download_audio("https://www.youtube.com/watch?v=5--rbMede8E", tmp)
                res["youtube_audio_kb"] = os.path.getsize(got) // 1024
        res["ok"] = True
    except Exception as e:  # report, never crash
        res["ok"] = False
        res["error"] = repr(e)
    with open(out, "w", encoding="utf-8") as f:
        json.dump(res, f, ensure_ascii=False, default=str)
    return 0 if res["ok"] else 1


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="shum")
    sub = ap.add_subparsers(dest="cmd")
    sc = sub.add_parser("scan", help="escaneia uma pasta sem alterar nada")
    sc.add_argument("path")
    sc.add_argument("--video-mb", type=int, default=20)
    st = sub.add_parser("selftest", help="confere o programa empacotado (não toca na biblioteca)")
    st.add_argument("out")
    st.add_argument("--rede", action="store_true", help="também testa a internet e instala o Deno")
    up = sub.add_parser("apply-update", help=argparse.SUPPRESS)  # (run by the new version itself: selfupdate.py)
    up.add_argument("install")
    up.add_argument("pid")
    up.add_argument("restart", nargs="?", default="1")
    args = ap.parse_args(argv)
    if args.cmd == "apply-update":
        from .core.selfupdate import finish

        return finish(args.install, args.pid, args.restart)
    if args.cmd == "selftest":
        return _selftest(args.out, args.rede)
    if args.cmd == "scan":
        return _scan_cli(args.path, args.video_mb)
    from .core.selfupdate import clean_leftovers
    from .ui.app import run

    clean_leftovers()
    return run()


if __name__ == "__main__":
    sys.exit(main())
