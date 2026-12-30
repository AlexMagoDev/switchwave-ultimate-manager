"""Read a YouTube video or playlist from its link (no login): yt-dlp reads only the titles, channels and lengths
(nothing is downloaded). Each video title becomes a song: "Artist - Title (Official Video)" is split into artist
and title; YouTube Music fields (artist/track) and "Artist - Topic" channels are used when present."""

from __future__ import annotations

import re

from ..matching.identify import parse_track
from .spotify import Playlist, SpotifyError

MAX = 500
MAX_MIX = 100  # a mix never ends: YouTube keeps adding songs to it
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
    # "RD…" = a mix YouTube makes by itself: read when the link is the mix's own page; in the link of a video
    # that was playing inside one, only that video was meant
    if m and (not m.group(1).startswith("RD") or "/playlist?" in t):
        return "playlist", m.group(1)
    m = _VIDEO.search(t)
    return ("video", m.group(1)) if m else None


_QUOTED = re.compile(r"[「『“]([^」』”]{1,80})[」』”]|(?:^|\s)\"([^\"]{2,80})\"(?=\s|$)")
_TAIL = re.compile(r"[\s\-–—|｜/]*\b(official\s+)?(music\s+video|lyric\s+video|lyrics?|visuali[sz]er|official\s+video|official\s+audio|"
                   r"mv|m/v|pv|amv|full|hd|4k)\b[\s.!]*$", re.I)


_ABOUT = re.compile(r"\s*(?:[(（][^()（）]*(?:アニメ|映画|劇場版|\banim(?:e|ation)\b|\b(?:opening|ending)\b)[^()（）]*[)）]|"
                    r"【[^【】]*(?:アニメ|映画|劇場版)[^【】]*】)", re.I)  # Song (TVアニメ『Show』OP)
_PAIR = re.compile(r"[<＜]([^/／<>＜＞]{1,60})[/／]([^/／<>＜＞]{1,40})[>＞]")  # … ＜Song/Artist＞
_SINGER = re.compile(r"(?:テーマ(?:曲|ソング)?|主題歌)\s*[:：]\s*([^:：/／|｜「『]{1,40})$")  # OPテーマ：Artist「Song」
# "Show Opening 2", "Show - Official Opening - Song"
_THEME = re.compile(r"^(.{2,60}?)[\s\-–—:]+(?:official\s+)?(opening|ending|op|ed)(?:\s+(?:theme|song))?(?:\s*(\d{1,2})(?:\s+(?=\w))?)?"
                    r"(?:(?:\s+[-–—]\s+|(?<=\d\s))(.+))?$", re.I)
_OST = re.compile(r"^(.{2,60}?)\s+OST\s+[-–—:]?\s*(.+)$")  # Show OST Song


def _video_names(raw: str, channel: str) -> tuple[str, str]:
    """(title, artist) from a video's title; artist "" when the title does not say it."""
    from ..matching.normalize import match_key

    raw = _ABOUT.sub("", raw).strip() or raw
    # Artist - Song "Show" Opening Theme: the quoted name is the anime's
    raw = re.sub(r"^(.+?\s[-–—]\s+[^\s\-–—].*?)[\s\-–—]*[\"“『「][^\"”』」]+[\"”』」]\s*(?:TV\s*)?(?:opening|ending|op|ed|anime)\b.*$", r"\1", raw, flags=re.I)
    raw = re.sub(r"(?<=\w{3})/(?=\w{3})", " / ", raw)  # Song/Artist
    left, _, right = raw.partition("-")
    if len(left) >= 3 and right[:1].strip() and " " not in left and not re.search(r"\s[-–—]\s", right) \
            and match_key(left) and match_key(left) in match_key(channel):  # Artist-Song
        return right.strip(), left
    if m := _PAIR.search(raw):
        return m.group(1).strip(), m.group(2).strip()
    raw = re.split(r"\s+[|｜]\s+", raw)[0] if not _QUOTED.search(raw) else raw
    while (cut := _TAIL.sub("", raw).strip()) != raw and cut:  # "… Official Music Video", "… MV"
        raw = cut
    raw = re.sub(r"^\s*[【\[][^】\]]{1,24}[】\]]\s*", "", raw) or raw  # 【MV】, [Official] at the start
    found = list(_QUOTED.finditer(raw))
    # TVアニメ『Show』OP「Song」: the first name is the anime's
    m = found[-1] if len(found) > 1 and re.search(r"アニメ|劇場版|映画|\banime\b", raw[:found[0].start()], re.I) else found[0] if found else None
    if m:  # Artist「Song」, 『Song』 Artist, nobodyknows+ "Song"
        before = re.sub(r"^[\s\-–—:【\[].*?[】\]]\s*", "", raw[:m.start()]).strip(" -–—:|/×")
        if len(found) > 1 and m is found[-1]:
            who = _SINGER.search(raw[:m.start()])  # what comes before is the anime, unless it says who sings
            before = who.group(1).strip() if who else ""
        return (m.group(1) or m.group(2)).strip(), before if len(before) <= 40 else ""
    slash = re.split(r"\s+[/／]\s+", raw)
    if len(slash) == 2 and match_key(slash[1]) and match_key(slash[1]) in match_key(channel):  # Song / Artist
        return slash[0].strip(), slash[1].strip()
    if len(slash) == 2 and match_key(slash[0]) and match_key(slash[0]) in match_key(channel):  # Artist / Song
        return slash[1].strip(), slash[0].strip()
    parts = re.split(r"\s+[-–—]\s+", raw, maxsplit=1)
    if len(parts) == 2:
        artist, title = parts
        who = match_key(channel)
        if len(who) >= 2 and match_key(title) == who != match_key(artist):  # "Song - Artist", on the artist's channel
            artist, title = title, artist
        return title.strip(), artist.strip()
    return raw, ""


def entry_query(e: dict):
    """One video → the song it carries."""
    from ..matching.japanese import has_japanese
    from ..matching.normalize import match_key

    other = None
    title, artist = (e.get("track") or "").strip(), (e.get("artist") or e.get("creator") or "").strip()
    channel = (e.get("channel") or e.get("uploader") or "").strip()
    if not title:
        owner = re.sub(r"\s*(VEVO|(Official|Oficial)(\s+YouTube)?(\s+(Channel|Canal))?|- (Topic|Tema))\s*$", "", channel,
                       flags=re.I).strip()
        title, named = _video_names(_JUNK.sub("", e.get("title") or "").strip(), owner)
        artist = artist or named or owner
        if named and match_key(named) != match_key(owner) and has_japanese(named) and not has_japanese(title):
            other = named, owner  # "Japanese title - English title", on the singer's channel
    pieces = re.split(r"\s+[|｜]\s+", _JUNK.sub("", e.get("title") or "").strip())
    theme = None if e.get("track") else _THEME.match(pieces[0])
    if theme and theme.group(4):
        title, artist = theme.group(4).strip(), owner
    elif theme and len(pieces) > 1 and match_key(pieces[1]) not in ("", match_key(owner)):  # Show Opening | Song by Artist
        title, _, by = pieces[1].partition(" by ")
        artist = by.strip() or owner
    elif not e.get("track") and channel.endswith("- Topic"):  # YouTube's own page of an artist: the title is only the song's
        title, artist = (e.get("title") or "").strip(), owner
    ost = None if e.get("track") or theme else _OST.match(title)
    if ost:
        title = _TAIL.sub("", re.sub(r"\s+full\s+version\s*$", "", ost.group(2), flags=re.I))
    many = [a.strip() for a in e.get("artists") or [] if isinstance(a, str) and a.strip()]  # each one by itself:
    # "artist" joins them all in one text, which is nobody's name
    q = parse_track(title, list(dict.fromkeys(many)) or ([artist] if artist else []), e.get("album") or "", int(float(e.get("duration") or 0) * 1000))
    if other:
        q.add_title(other[0])
        q.add_artist(other[1])
    if theme:  # which song that is, the list of anime songs knows (AnimeNamer.names_for)
        q.official["theme_of"] = theme.group(1).strip()
        q.official["theme"] = f"{'Opening' if theme.group(2).lower() in ('opening', 'op') else 'Ending'} {int(theme.group(3) or 1)}"
    if ost:
        q.official["theme_of"] = ost.group(1).strip()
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
    more = "&playnext=1" if yid.startswith("RD") else ""  # without it YouTube calls a mix "unviewable"
    url = (f"https://www.youtube.com/playlist?list={yid}{more}" if kind == "playlist"
           else f"https://www.youtube.com/watch?v={yid}")
    if extract is None:
        from ..media.video_search import _ydl

        def extract(u):
            opts = {"skip_download": True, "noplaylist": kind != "playlist", "playlistend": MAX_MIX if yid.startswith("RD") else MAX}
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
    entries = list({e.get("id") or i: e for i, e in enumerate(entries)}.values())  # a mix may repeat songs
    if not entries:
        raise SpotifyError("Nenhum vídeo encontrado nesse link do YouTube")
    thumbs = info.get("thumbnails") or []
    cover = next((t.get("url", "") for t in reversed(thumbs) if str(t.get("url", "")).startswith("https://")), "")
    return Playlist(yid, info.get("title") or "YouTube", info.get("channel") or info.get("uploader") or "",
                    [entry_query(e) for e in entries], kind="playlist" if kind == "playlist" else "track",
                    cover_url=cover)
