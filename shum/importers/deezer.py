"""Read a Deezer playlist, album or track from its link alone (no login): Deezer's public API
(api.deezer.com/<kind>/<id> and its /tracks list, paged with "next"). Only metadata is read: title,
artists, album and duration of each track. Public playlists only; up to MAX tracks."""

from __future__ import annotations

import re

from ..matching.identify import parse_track
from ..providers.http import HttpError, RateLimiter, get_json
from .spotify import Playlist, SpotifyError

API = "https://api.deezer.com/{kind}/{id}"
MAX = 1000
_LIMITER = RateLimiter(0.2)
_LINK = re.compile(r"^https?://(?:www\.)?deezer\.com/(?:[a-z]{2}(?:-[a-z]{2})?/)?(playlist|album|track)/(\d{1,20})(?:[/?#].*)?$",
                   re.I)
KIND_PT = {"playlist": "Playlist", "album": "Álbum", "track": "Música"}


def deezer_link(text: str) -> tuple[str, str] | None:
    m = _LINK.match((text or "").strip())
    return (m.group(1).lower(), m.group(2)) if m else None


def _query(t: dict):
    artist = (t.get("artist") or {}).get("name", "")
    q = parse_track(t.get("title", ""), [artist] if artist else [], (t.get("album") or {}).get("title", ""),
                    int(t.get("duration") or 0) * 1000)
    if t.get("link"):
        q.link = t["link"]
    if t.get("id"):
        q.source_id = f"deezer:track:{t['id']}"
    cover = (t.get("album") or {}).get("cover_medium", "")
    if cover and hasattr(q, "art_url"):
        q.art_url = cover
    return q


def read_deezer(link: str, fetch=None) -> Playlist:
    got = deezer_link(link)
    if not got:
        raise SpotifyError("Link do Deezer não reconhecido (use o link completo: deezer.com/…/playlist/123)")
    kind, did = got
    fetch = fetch or (lambda u: get_json(u, _LIMITER))
    try:
        doc = fetch(API.format(kind=kind, id=did))
    except HttpError as e:
        raise SpotifyError(f"Não consegui falar com o Deezer: {e}") from None
    if not isinstance(doc, dict) or doc.get("error"):
        raise SpotifyError(f"{KIND_PT[kind]} não encontrada no Deezer (privada, apagada ou link errado)")
    if kind == "track":
        tracks = [doc]
        name, owner = doc.get("title", ""), (doc.get("artist") or {}).get("name", "")
        cover = (doc.get("album") or {}).get("cover_big", "")
    else:
        name = doc.get("title", "")
        owner = (doc.get("creator") or doc.get("artist") or {}).get("name", "")
        cover = doc.get("picture_big") or doc.get("cover_big") or ""
        tracks, url = [], API.format(kind=kind, id=did) + "/tracks?limit=100"
        while url and len(tracks) < MAX:
            try:
                page = fetch(url)
            except HttpError:
                break
            data = page.get("data") if isinstance(page, dict) else None
            if not data:
                break
            tracks += [t for t in data if isinstance(t, dict)]
            nxt = page.get("next") or ""
            url = nxt if nxt.startswith("https://api.deezer.com/") else ""
        if kind == "album":
            for t in tracks:  # the album's tracks list leaves the album out of each track
                t.setdefault("album", {"title": name, "cover_medium": doc.get("cover_medium", "")})
    usable = [t for t in tracks if t.get("title")]
    return Playlist(did, name, owner, [_query(t) for t in usable[:MAX]], skipped=len(tracks) - len(usable),
                    kind=kind, cover_url=cover)
