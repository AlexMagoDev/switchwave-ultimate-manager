"""Song lists from files: CSV (exported playlists, spreadsheets), TXT ("Artista - Título"), JSON."""

from __future__ import annotations

import csv
import io
import json
import re
from pathlib import Path

from ..formats import decode_text
from ..matching.identify import TrackQuery, parse_track

MAX_LIST_BYTES = 20 * 1024 * 1024
MAX_TRACKS = 10000

_TITLE = ("track name", "track", "title", "título", "titulo", "name", "nome", "song", "música", "musica")
_ARTIST = ("artist name(s)", "artist names", "artist name", "artists", "artist", "artista", "artistas")
_ALBUM = ("album name", "album", "álbum")
_DURATION = ("duration (ms)", "duration_ms", "duration", "duração", "duracao", "length")
_ISRC = ("isrc",)


class ImportError_(ValueError):
    """List could not be read (message in Portuguese)."""


def _pick(row: dict, names) -> str:
    low = {str(k).strip().lower(): v for k, v in row.items() if k is not None}
    for n in names:
        v = low.get(n)
        if v not in (None, ""):
            return v if isinstance(v, str) else v
    return ""


def _duration(v) -> int:
    if isinstance(v, (int, float)):
        return int(v if v > 10000 else v * 1000)
    s = str(v or "").strip()
    m = re.fullmatch(r"(?:(\d+):)?(\d{1,2}):(\d{2})", s)
    if m:
        h, mi, se = int(m.group(1) or 0), int(m.group(2)), int(m.group(3))
        return (h * 3600 + mi * 60 + se) * 1000
    if s.isdigit():
        n = int(s)
        return n if n > 10000 else n * 1000
    return 0


def _artists(v) -> list[str] | str:
    if isinstance(v, list):
        return [a.get("name", "") if isinstance(a, dict) else str(a) for a in v]
    return str(v or "")


def _from_row(row: dict) -> TrackQuery | None:
    title = str(_pick(row, _TITLE) or "").strip()
    if not title:
        return None
    return parse_track(title, _artists(_pick(row, _ARTIST)), str(_pick(row, _ALBUM) or ""),
                       _duration(_pick(row, _DURATION)), str(_pick(row, _ISRC) or ""))


def parse_text_list(text: str) -> list[TrackQuery]:
    """One song per line: 'Artista - Título' (also 'Título' alone, or tab-separated)."""
    out = []
    for line in text.splitlines():
        line = line.strip().lstrip("﻿")
        if not line or line.startswith("#"):
            continue
        line = re.sub(r"^\d+[\.\)]\s+", "", line)  # "1. Artist - Title"
        if "\t" in line:
            a, _, t = line.partition("\t")
        elif " - " in line:
            a, _, t = line.partition(" - ")
        else:
            a, t = "", line
        out.append(parse_track(t.strip(), a.strip()))
    return out


def read_list(path: str | Path) -> list[TrackQuery]:
    p = Path(path)
    if p.stat().st_size > MAX_LIST_BYTES:
        raise ImportError_("Arquivo grande demais para uma lista de músicas")
    try:
        text, _ = decode_text(p.read_bytes())
    except ValueError as e:
        raise ImportError_(str(e)) from None
    ext = p.suffix.lower()
    if ext == ".json":
        try:
            doc = json.loads(text)
        except ValueError as e:
            raise ImportError_(f"JSON inválido: {e}") from None
        items = doc.get("tracks") or doc.get("items") or doc.get("songs") if isinstance(doc, dict) else doc
        if not isinstance(items, list):
            raise ImportError_("O JSON deve ser uma lista de músicas (ou ter 'tracks'/'items'/'songs')")
        tracks = []
        for it in items:
            if isinstance(it, dict):
                inner = it.get("track") or it.get("item")
                t = _from_row(inner if isinstance(inner, dict) else it)
                if t:
                    tracks.append(t)
            elif isinstance(it, str):
                tracks += parse_text_list(it)
    elif ext in (".csv", ".tsv"):
        sample = text[:4096]
        try:
            dialect = csv.Sniffer().sniff(sample, delimiters=",;\t")
        except csv.Error:
            dialect = csv.excel_tab if ext == ".tsv" else csv.excel
        rows = list(csv.DictReader(io.StringIO(text), dialect=dialect))
        if rows and not any(_pick(r, _TITLE) for r in rows[:20]):
            raise ImportError_("Não achei a coluna do título (use 'Track Name', 'Title' ou 'Título')")
        tracks = [t for t in (_from_row(r) for r in rows) if t]
    else:
        tracks = parse_text_list(text)
    if len(tracks) > MAX_TRACKS:
        raise ImportError_(f"Lista com mais de {MAX_TRACKS} músicas")
    return tracks
