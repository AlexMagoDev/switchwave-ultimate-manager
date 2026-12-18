"""Read a YouTube video or playlist from its link (no login): yt-dlp reads only the titles, channels and lengths
(nothing is downloaded). Each video title becomes a song: "Artist - Title (Official Video)" is split into artist
and title; YouTube Music fields (artist/track) and "Artist - Topic" channels are used when present."""

from __future__ import annotations

import re

from ..matching.identify import parse_track
from .spotify import Playlist, SpotifyError

MAX = 500
_VIDEO = re.compile(r"(?:youtube\.com/(?:watch\?(?:.*&)?v=|shorts/|embed/|live/)|youtu\.be/)([A-Za-z0-9_-]{11})")
_LIST = re.compile(r"youtube\.com/(?:playlist|watch)\?(?:.*&)?list=([A-Za-z0-9_-]{10,64})")
_JUNK = re.compile(r"\s*[\(\[][^)\]]*(official|oficial|video|vídeo|clipe|clip|lyric|letra|audio|áudio|hd|4k|mv|"
                   r"visualizer|legendado)[^)\]]*[\)\]]", re.I)


def youtube_link(text: str) -> tuple[str, str] | None:
    """("playlist", id) for a playlist link (also a watch link with &list=), ("video", id) for one video."""
    t = (text or "").strip()
    if not re.match(r"^https?://(?:www\.|m\.|music\.)?(?:youtube\.com|youtu\.be)/", t):
        return None
    m = _LIST.search(t)
    if m and not m.group(1).startswith("RD"):  # "RD…" = an automatic mix, not a real list
        return "playlist", m.group(1)
    m = _VIDEO.search(t)
    return ("video", m.group(1)) if m else None


def entry_query(e: dict):
    """One video → the song it carries."""
    title, artist = (e.get("track") or "").strip(), (e.get("artist") or e.get("creator") or "").strip()
    channel = (e.get("channel") or e.get("uploader") or "").strip()
    if not title:
        raw = _JUNK.sub("", e.get("title") or "").strip()
        parts = re.split(r"\s+[-–—]\s+", raw, maxsplit=1)
        if len(parts) == 2:
            artist, title = artist or parts[0], parts[1]
        else:
            title = raw
            if not artist and channel.endswith(" - Topic"):
                artist = channel[:-len(" - Topic")]
            elif not artist:
                artist = re.sub(r"(VEVO|Official|Oficial)$", "", channel).strip()
    q = parse_track(title, [artist] if artist else [], e.get("album") or "", int(float(e.get("duration") or 0) * 1000))
    vid = e.get("id") or ""
    if re.fullmatch(r"[A-Za-z0-9_-]{11}", vid):
        q.link = f"https://www.youtube.com/watch?v={vid}"
        q.source_id = f"youtube:{vid}"
    return q


def read_youtube(link: str, extract=None) -> Playlist:
    got = youtube_link(link)
    if not got:
        raise SpotifyError("Link do YouTube não reconhecido (use o link de um vídeo ou de uma playlist)")
    kind, yid = got
    url = (f"https://www.youtube.com/playlist?list={yid}" if kind == "playlist"
           else f"https://www.youtube.com/watch?v={yid}")
    if extract is None:
        from ..media.video_search import _ydl

        def extract(u):
            opts = {"skip_download": True, "noplaylist": kind != "playlist", "playlistend": MAX}
            if kind == "playlist":
                opts["extract_flat"] = "in_playlist"
            with _ydl(opts) as y:
                return y.extract_info(u, download=False)
    try:
        info = extract(url) or {}
    except Exception as e:  # noqa: BLE001 - yt-dlp's own errors: private, deleted, offline
        raise SpotifyError(f"Não consegui ler esse link do YouTube (privado, apagado ou sem internet): "
                           f"{str(e)[:160]}") from None
    entries = [e for e in (info.get("entries") or [info]) if isinstance(e, dict) and e.get("title")]
    entries = [e for e in entries if e.get("title") not in ("[Private video]", "[Deleted video]")][:MAX]
    if not entries:
        raise SpotifyError("Nenhum vídeo encontrado nesse link do YouTube")
    thumbs = info.get("thumbnails") or []
    cover = next((t.get("url", "") for t in reversed(thumbs) if str(t.get("url", "")).startswith("https://")), "")
    return Playlist(yid, info.get("title") or "YouTube", info.get("channel") or info.get("uploader") or "",
                    [entry_query(e) for e in entries], kind="playlist" if kind == "playlist" else "track",
                    cover_url=cover)
