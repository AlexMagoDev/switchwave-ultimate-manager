"""Read a Spotify playlist, album or track from its link alone, without any login or developer app.

Source: the public embed page (open.spotify.com/embed/<kind>/<id>), the same page any site uses to
show the Spotify player. It carries the visible list as JSON: title, artists and duration of each
track. Limits, as Spotify serves the page: only public playlists, and at most the first 100 tracks of
a playlist. Only metadata is read (never audio or previews). The official API with login stays as
the option for private or longer playlists (spotify.py)."""

from __future__ import annotations

import json
import re

from ..matching.identify import TrackQuery, parse_track
from ..providers.http import HttpError, RateLimiter, get_text
from .spotify import KIND_PT, Playlist, SpotifyError, spotify_link

EMBED = "https://open.spotify.com/embed/{kind}/{id}"
EMBED_LIMIT = 100
_LIMITER = RateLimiter(1.0)
_NEXT = re.compile(r'<script id="__NEXT_DATA__" type="application/json">(.*?)</script>', re.S)
_TRACK_URI = re.compile(r"^spotify:track:([A-Za-z0-9]{22})$")


def _artists(subtitle: str) -> list[str]:
    # the page joins artists with "," followed by a no-break space
    return [a.strip() for a in re.split(r", |, ", subtitle or "") if a.strip()]


def _query(title: str, artists: list[str], album: str, duration_ms: int, uri: str) -> TrackQuery:
    q = parse_track(title, artists, album, int(duration_ms or 0))
    m = _TRACK_URI.match(uri or "")
    if m:
        q.source_id = uri
        q.link = f"https://open.spotify.com/track/{m.group(1)}"
    return q


def parse_embed(html: str, kind: str, sid: str) -> Playlist:
    m = _NEXT.search(html or "")
    if not m:
        raise SpotifyError("O Spotify não mostrou a lista (página diferente do esperado). Tente de novo mais tarde, "
                           "ou use o login do Spotify ou um CSV.")
    try:
        ent = json.loads(m.group(1))["props"]["pageProps"]["state"]["data"]["entity"]
    except (ValueError, KeyError, TypeError):
        raise SpotifyError("O Spotify não mostrou a lista: a playlist é privada ou o link está errado. Deixe a "
                           "playlist pública no Spotify, ou entre com sua conta (Configurações).") from None
    name = ent.get("name") or ent.get("title") or sid
    owner = ent.get("subtitle") or ""
    tracks: list[TrackQuery] = []
    skipped = 0
    if kind == "track":
        artists = [a.get("name", "") for a in ent.get("artists") or [] if isinstance(a, dict)]
        tracks.append(_query(ent.get("title") or name, artists, "", ent.get("duration") or 0, ent.get("uri", "")))
        owner = ", ".join(artists)
    else:
        album = name if kind == "album" else ""
        for t in ent.get("trackList") or []:
            if not isinstance(t, dict) or t.get("entityType", "track") != "track" or not t.get("title"):
                skipped += 1
                continue
            tracks.append(_query(t["title"], _artists(t.get("subtitle", "")), album, t.get("duration") or 0,
                                 t.get("uri", "")))
    pl = Playlist(sid, name, owner, tracks, skipped, kind)
    pl.truncated = kind == "playlist" and len(ent.get("trackList") or []) >= EMBED_LIMIT
    sources = [s for s in (ent.get("coverArt") or {}).get("sources") or [] if isinstance(s, dict) and s.get("url")]
    sources += [{"url": s["url"], "width": s.get("maxWidth") or 0}  # where the page keeps it since late 2026
                for s in (ent.get("visualIdentity") or {}).get("image") or [] if isinstance(s, dict) and s.get("url")]
    if sources:
        pl.cover_url = max(sources, key=lambda s: s.get("width") or 0)["url"]
        if kind != "playlist":  # an album's songs share its cover
            for q in tracks:
                q.art_url = pl.cover_url
    return pl


OEMBED = "https://open.spotify.com/oembed?url={link}"
_COVER_LIMITER = RateLimiter(0.15)


def track_cover(link: str, fetch=None) -> str:
    """Album art of one song from Spotify's public oEmbed (the embed page has no per-song image)."""
    if not link.startswith("https://open.spotify.com/track/"):
        return ""
    from ..providers.http import get_json

    try:
        doc = (fetch or (lambda u: get_json(u, _COVER_LIMITER, timeout=8)))(OEMBED.format(link=link))
    except Exception:  # noqa: BLE001 - no cover is fine
        return ""
    url = doc.get("thumbnail_url", "") if isinstance(doc, dict) else ""
    return url if url.startswith("https://") else ""


def read_public(link: str, fetch=None) -> Playlist:
    kind, sid = spotify_link(link)
    url = EMBED.format(kind=kind, id=sid)
    try:
        html = (fetch or (lambda u: get_text(u, _LIMITER, headers={"Accept-Language": "pt-BR,pt;q=0.9"})))(url)
    except HttpError as e:
        if e.code in (400, 404):
            raise SpotifyError(f"{KIND_PT[kind]} não encontrada no Spotify (privada, apagada ou link errado)") from None
        raise SpotifyError(f"Não consegui falar com o Spotify: {e}") from None
    return parse_embed(html, kind, sid)
