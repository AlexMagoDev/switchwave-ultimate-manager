"""A list of songs (playlist/file) -> what is missing -> best charts -> installed.

Pure logic (no interface), used by the "Importar playlist" page and by tests.
"""

from __future__ import annotations

import os
import shutil
import tempfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable

from ..install.installer import InstallResult, install_sng
from ..matching.finder import ERROR_ST, FOUND, MISSING, REVIEW, ChartFinder, FindResult, library_match
from ..matching.rank import is_tv_size
from ..matching.identify import TrackQuery, _latin
from ..formats.songini import ANIME_KNOWN
from ..matching.japanese import (ORIGINAL_ARTIST_KEY, ORIGINAL_NAME_KEY, ROMAJI_SOURCE_KEY, auto_romaji,
                                  has_japanese, needs_fix, to_ascii)
from ..i18n import Shown
from ..providers.base import ChartResult, Provider

PENDING, IN_LIBRARY, INSTALLED, FAILED, QUEUED = "pendente", "na_biblioteca", "instalada", "falhou", "na_fila"
STATE_PT = Shown({PENDING: "Pendente", IN_LIBRARY: "Já na biblioteca", FOUND: "Chart encontrado", REVIEW: "Conferir",
            MISSING: "Chart não encontrada", ERROR_ST: "Erro na busca", INSTALLED: "Instalada", FAILED: "Falhou",
            QUEUED: "Na fila"})


@dataclass
class ImportItem:
    query: TrackQuery
    state: str = PENDING
    library_folder: str = ""
    find: FindResult | None = None
    chosen: ChartResult | None = None
    message: str = ""
    checked: bool = False
    installed_folder: str = ""
    installed_path: str = ""
    video: str = ""  # what happened with the video after installing
    lyrics: str = ""  # same for the lyrics

    def set_find(self, fr: FindResult) -> None:
        self.find = fr
        self.state = fr.status
        self.chosen = fr.best if fr.status in (FOUND, REVIEW) else None
        # the boxes stay as the user left them: nothing is ticked for them when a chart is found


def check_library(items: list[ImportItem], songs: list[dict]) -> int:
    n = 0
    for it in items:
        s = library_match(it.query, songs)
        if s and it.query.only and (it.query.only == "tv") != is_tv_size(s.get("name", ""), s.get("album", ""), "",
                                                                         s.get("length_ms") or 0):
            s = None  # the library has the other version of it
        if s:
            it.state, it.library_folder, it.checked = IN_LIBRARY, s["folder_name"], False
            n += 1
    return n


def find_all(items: list[ImportItem], finder: ChartFinder, progress: Callable[[int, ImportItem], None] | None = None,
             cancel: Callable[[], bool] | None = None, workers: int = 3) -> None:
    """Several songs at a time, in two rounds: one question for each song first (the sure ones show up at once), then
    the long search, only for the ones left. progress(i, item) comes as each one ends, from the worker threads."""
    from concurrent.futures import ThreadPoolExecutor

    def one(i: int, it: ImportItem) -> None:
        if cancel and cancel():
            return
        if it.state in (IN_LIBRARY, INSTALLED):
            return
        got = finder.quick(it.query, cancel) if first else finder.find(it.query, cancel)
        if got is None or cancel and cancel():
            return
        done.add(i)
        it.set_find(got)
        if progress:
            progress(i, it)

    done: set[int] = set()
    # (a couple at a time in the first round: more would only wait in line for the same site)
    for first, n in ((True, 3), (False, workers)) if hasattr(finder, "quick") else ((False, workers),):
        with ThreadPoolExecutor(max(1, min(n, workers))) as pool:
            for f in [pool.submit(one, i, it) for i, it in enumerate(items) if i not in done]:
                f.result()


def ini_update_for(q: TrackQuery, source: str) -> Callable[[dict], dict]:
    """Keep the playlist's original (Japanese/Chinese) names for later searches of video and
    lyrics, and make sure the game can draw the title (ASCII, official name first)."""

    def update(values: dict[str, str]) -> dict[str, str]:
        ch: dict[str, str] = {}
        name, artist = values.get("name", ""), values.get("artist", "")
        orig_title = next((t for t in q.titles if not _latin(t)), "")
        orig_artist = next((a for a in q.artist_names if not _latin(a)), "")
        if orig_title and not values.get(ORIGINAL_NAME_KEY):
            ch[ORIGINAL_NAME_KEY] = orig_title
        if orig_artist and not values.get(ORIGINAL_ARTIST_KEY):
            ch[ORIGINAL_ARTIST_KEY] = orig_artist
        auto = False
        for key, value, official in (("name", name, q.official.get("title", "")),
                                     ("artist", artist, q.official.get("artist", ""))):
            if value and needs_fix(value):
                ok_key = ORIGINAL_NAME_KEY if key == "name" else ORIGINAL_ARTIST_KEY
                ch.setdefault(ok_key, value)
                if official:
                    ch[key] = to_ascii(official)
                elif has_japanese(value):
                    ch[key], auto = to_ascii(auto_romaji(value)), True
        if "name" in ch or "artist" in ch:
            ch[ROMAJI_SOURCE_KEY] = "automatico" if auto else "fonte:" + q.official.get("source", "MusicBrainz")
        if q.official.get("anime") and not values.get("shum_anime"):
            ch["shum_anime"] = q.official["anime"]  # e.g. "<anime> OP 1" (anime mode)
        if q.official.get("anime_name"):
            from ..anime.naming import short

            ch[ANIME_KNOWN] = short(q.official["anime_name"])  # for the library: never searched again
        if q.source_id and not values.get("shum_track_id"):
            ch["shum_track_id"] = q.source_id  # e.g. spotify:track:<id>, to find the song again
        ch["shum_source"] = source
        return ch

    return update


def describe_install(res: InstallResult) -> str:
    ch = res.ini_changes
    parts = ["Simulação: seria instalada" if res.simulated else "Instalada"]
    if ch.get("name") or ch.get("artist"):
        parts.append("nome no jogo: " + " - ".join(x for x in (ch.get("artist"), ch.get("name")) if x))
    orig = [x for x in (ch.get(ORIGINAL_ARTIST_KEY), ch.get(ORIGINAL_NAME_KEY)) if x]
    if orig:
        parts.append("nome original guardado para achar vídeo e letra: " + " - ".join(orig))
    parts += res.warnings
    return ". ".join(parts)


def install_item(item: ImportItem, provider: Provider, journal, root: str, known_md5: dict[str, str],
                 simulate: bool, temp_parent: str | None = None, progress=None, cancel=None) -> InstallResult:
    r = item.chosen
    if not r:
        return InstallResult(False, error="Nenhum chart escolhido")
    work = tempfile.mkdtemp(prefix="shum-download-", dir=temp_parent if temp_parent and Path(temp_parent).is_dir()
                            else None)
    try:
        pkg = os.path.join(work, "pacote.sng")
        provider.download(r, pkg, progress=progress, cancel=cancel)
        label = f"{r.artist} - {r.name}" + (f" ({r.charter})" if r.charter else "")
        return install_sng(journal, root, pkg, label, provider.name, known_md5, simulate=simulate,
                           staging_parent=work, ini_update=ini_update_for(item.query, f"{provider.name}:{r.id}"))
    finally:
        shutil.rmtree(work, ignore_errors=True)


# ---------------------------------------------------------------- automatic mode (§18)

AUTO_MIN = 85  # same bar as "encontrado"


def auto_choose(item: ImportItem, all_difficulties: bool) -> str:
    """Pick what automatic mode installs for one song. Only clear matches are taken ("Conferir"
    waits for the user). With all_difficulties a near-equal chart with Easy/Medium/Hard/Expert guitar
    wins; if none exists the best one is kept and the missing levels are reported (AI, Etapa 5)."""
    if item.state != FOUND or not item.find:
        return ""
    good = [c for c in item.find.candidates if c.confidence >= AUTO_MIN and c.downloadable
            and c.guitar]  # (no guitar: the game cannot play it)
    if not good:
        item.checked = False
        return "nenhum chart com nota suficiente para instalar sozinho"
    pick = good[0]
    note = ""
    if all_difficulties:
        full = [c for c in good if c.guitar == "EMHX"]
        if full:
            pick = full[0]
        else:
            missing = "".join(x for x in "EMHX" if x not in pick.guitar)
            names = {"E": "Fácil", "M": "Médio", "H": "Difícil", "X": "Expert"}
            note = ("faltam as dificuldades " + ", ".join(names[x] for x in missing) +
                    " (gerar com IA: Etapa 5)")
    item.chosen, item.checked = pick, True
    return note


def auto_report(name: str, items: list[ImportItem], notes: dict[int, str], options: dict,
                started: float, finished: float) -> str:
    """Plain-text report shown at the end and saved in the app data folder (pt-BR)."""
    import time as _t

    groups: dict[str, list[str]] = {k: [] for k in ("inst", "lib", "review", "missing", "fail", "other")}
    for i, it in enumerate(items):
        label = it.query.label
        extra = [x for x in (notes.get(i, ""), it.video, it.lyrics) if x]
        line = f"- {label}" + (f" → {it.installed_folder}" if it.installed_folder else "")
        if extra:
            line += "\n    " + "\n    ".join(extra)
        if it.state == INSTALLED:
            groups["inst"].append(line)
        elif it.state == IN_LIBRARY:
            groups["lib"].append(f"- {label} ({it.library_folder})" if it.library_folder else f"- {label}")
        elif it.state == REVIEW:
            best = it.chosen or (it.find.best if it.find else None)
            groups["review"].append(f"- {label}" + (f": talvez “{best.artist} - {best.name}” ({best.confidence}%)"
                                                    if best else ""))
        elif it.state == MISSING:
            groups["missing"].append(f"- {label}")
        elif it.state in (FAILED, ERROR_ST):
            groups["fail"].append(f"- {label}: {it.message or 'erro desconhecido'}")
        else:
            groups["other"].append(f"- {label}: {notes.get(i) or STATE_PT.get(it.state, it.state)}")
    head = [f"Modo automático — {name}",
            f"Início: {_t.strftime('%d/%m/%Y %H:%M', _t.localtime(started))} · duração: "
            f"{int(finished - started) // 60} min {int(finished - started) % 60} s",
            "Opções: " + ", ".join(k for k, v in options.items() if v is True) +
            ("" if not options.get("simulation") else " (SIMULAÇÃO: nada foi gravado)"), ""]
    titles = [("inst", "Instaladas"), ("lib", "Já estavam na biblioteca (ignoradas)"),
              ("review", "Precisam de você (resultado duvidoso: confira na lista e instale)"),
              ("missing", "Sem chart em nenhuma fonte (gerar com IA: Etapa 5)"),
              ("fail", "Falharam"), ("other", "Não processadas")]
    body = []
    for key, title in titles:
        if groups[key]:
            body += [f"{title}: {len(groups[key])}", *groups[key], ""]
    return "\n".join(head + body).rstrip() + "\n"
