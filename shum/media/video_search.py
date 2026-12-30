"""Find and download the music video of a song (YouTube via yt-dlp, Unlicense).

Search uses the original title (kanji/kana) and the Latin names, then scores each video:
same song (title/artist), official channel, a real music video (MV/MUSiC CLiP/Official Video/
creditless OP), length close to the chart's audio. Lyric videos, covers, live takes, reactions,
"1 hour" loops and fan edits are pushed down. Nothing is downloaded until a video is chosen.
Only the picture (≤720p) and a small audio track for synchronisation are downloaded; the audio
is never added to the library.
"""

from __future__ import annotations

import os
import re
import time
from dataclasses import dataclass, field
from pathlib import Path

from rapidfuzz import fuzz

from ..matching.normalize import fold, has_native, same_words, sound_key, title_key

MAX_VIDEO_BYTES = 1536 * 1024 * 1024
# what kind of video the user wants (§12): the search words and a small preference in the score
KINDS = {"auto": "Automático (pela versão da música)", "mv": "Videoclipe musical",
         "anime": "Abertura/encerramento do anime", "background": "Vídeo de fundo alternativo"}
_KIND_QUERY = {"mv": "MV", "anime": "creditless", "background": "visualizer"}
_KIND_PREF = {"mv": r"music\s*video|musi[cс]\s*clip|\bmv\b|\bpv\b|official\s*(music\s*)?video",
              "anime": r"creditless|non[\s-]*credit|\bncop\b|\bnced\b|\b(op|ed|opening|ending)\b|オープニング|エンディング",
              "background": r"visuali[sz]er|background|loop\s*video|animated|art\s*track"}
SHORTER_LIMIT = 0.8  # a video this much shorter than a full song is probably the TV Size cut

_GOOD = [(r"music\s*video|musi[cс]\s*clip|\bmv\b|\bpv\b|official\s*(music\s*)?video|オフィシャル|ミュージックビデオ", 12,
          "videoclipe"),
         (r"creditless|non[\s-]*credit|\bncop\b|\bnced\b|ノンクレジット|clean\s*(op|ed|opening|ending)", 10,
          "abertura sem créditos"),
         (r"\b(op|ed|opening|ending)\b|オープニング|エンディング", 3, "abertura/encerramento")]
_STILL = (r"official\s*audio|\(audio\)|\[audio\]|\baudio\s*(oficial|official)|visuali[sz]er|static\s*video|"
          r"album\s*(version|art)|full\s*album")  # the song with the cover standing still, no clip
_BAD = [(r"lyric|lyrics|歌詞|letra|karaoke|カラオケ", 35, "vídeo de letra"),
        (r"\bcover\b|歌ってみた|弾いてみた|cover by|カバー", 25, "cover"),
        (r"\blive\b|ライブ|first take|concert|ao vivo|コンサート", 35, "ao vivo"),
        (r"reaction|react|リアクション", 30, "reação"),
        (r"1\s*hour|hour\s*loop|1時間|loop|耐久", 30, "repetição longa"),
        (r"piano|guitar\s*cover|drum\s*cover|bass\s*cover|instrumental|ピアノ|8[\s-]*bit|music\s*box|オルゴール", 20,
         "arranjo/instrumental"),
         (r"nightcore|sped\s*up|slowed|reverb|speed\s*up", 25, "versão alterada"),
        (r"amv|\bedit\b|剪輯|仿mv|fan\s*made|fanmade|mad\b", 12, "edição de fã"),
        (r"tutorial|how to|lesson|tab\b|guitar hero|clone hero|rock band|osu|chart", 30, "vídeo de jogo/aula")]


@dataclass
class VideoCandidate:
    id: str
    title: str
    channel: str = ""
    duration: float = 0.0
    views: int = 0
    verified: bool = False
    url: str = ""
    score: int = 0
    reasons: list[str] = field(default_factory=list)


def _ydl(opts: dict):
    import yt_dlp

    base = {"quiet": True, "no_warnings": True, "noprogress": True, "noplaylist": True,
            "socket_timeout": 20, "retries": 3,
            # YouTube needs a JavaScript runtime for its signatures (yt-dlp ≥ 2025.11): Deno or Node.js
            "js_runtimes": {"deno": {}, "node": {}}}
    return yt_dlp.YoutubeDL({**base, **opts})


def playable(url: str) -> bool:
    """True when YouTube serves this video now (it may be removed, private or blocked in the country even though
    the search still lists it). Only the page is read; nothing is downloaded."""
    other = {"extractor_args": {"youtube": {"player_client": ["tv", "web_safari", "mweb"]}}}
    for extra in ({}, other):
        try:
            with _ydl({"skip_download": True, **extra}) as y:
                if y.extract_info(url, download=False, process=False):
                    return True
        except Exception:  # noqa: BLE001 - unavailable or refused: the other client, then False
            continue
    return False


def from_link(text: str) -> VideoCandidate | None:
    """A YouTube link pasted by the user (watch?v=, youtu.be/, shorts/, embed/), or None if it is not one."""
    m = re.search(r"(?:youtube\.com/(?:watch\?(?:.*&)?v=|shorts/|embed/|live/)|youtu\.be/)([A-Za-z0-9_-]{11})", text)
    if not m:
        return None
    vid = m.group(1)
    return VideoCandidate(vid, "Link colado por você", url=f"https://www.youtube.com/watch?v={vid}", score=100,
                          reasons=["escolhido por você"])


def search_videos(query: str, n: int = 10) -> list[VideoCandidate]:
    with _ydl({"skip_download": True, "extract_flat": "in_playlist"}) as y:
        info = y.extract_info(f"ytsearch{n}:{query}", download=False)
    out = []
    for e in (info or {}).get("entries") or []:
        vid = e.get("id")
        if not vid or not re.fullmatch(r"[A-Za-z0-9_-]{6,20}", vid):
            continue
        out.append(VideoCandidate(vid, e.get("title") or "", e.get("channel") or e.get("uploader") or "",
                                  float(e.get("duration") or 0), int(e.get("view_count") or 0),
                                  bool(e.get("channel_is_verified")), f"https://www.youtube.com/watch?v={vid}"))
    return out


def _japanese_title(c_title: str, titles: list[str]) -> int:
    """Title match for a title written in Japanese (the official MV of "Only" is 「オンリー」): compares the sound
    of the quoted name or of the whole title. 0 when the title has no Japanese."""
    if not has_native(c_title):
        return 0
    parts = re.findall(r"[「『\"](.+?)[」』\"]", c_title) or [c_title]
    return max((fuzz.ratio(sound_key(x).replace(" ", ""), sound_key(p).replace(" ", "")) for x in titles for p in parts
                if len(sound_key(x)) >= 3), default=0)


_NOISE = re.compile(r"\b(official|oficial|music|musica|video|videoclipe|videoclip|clipe|clip|lyrics?|letra|audio|hd|hq|"
                    r"4k|1080p|720p|mv|pv|remaster(ed)?|remasterizad[oa]|version|versao|full|visualizer|from|"
                    r"the album|album|single|new|nuevo)\b")


def song_parts(video_title: str, artists: list[str]) -> list[str]:
    """song_part of each piece of "A - B" / "A: B" / "A | B" (with two artists the song may be on either side)."""
    pieces = [p for p in re.split(r"\s+[-–—|~]\s+|:\s+|\s+/\s+", video_title) if p.strip()]
    out = [song_part(p, artists) for p in pieces] + [song_part(video_title, artists)]
    return [x for x in dict.fromkeys(out) if x]


def song_part(video_title: str, artists: list[str]) -> str:
    """The song's name inside a video title: "Jefferson Starship - Stranger (Official Music Video)" -> "stranger".
    Artist names, brackets, "feat. X" and words such as official/video/remastered/year are taken out."""
    t = re.sub(r"[\(\[\{【「『].*?[\)\]\}】」』]", " ", video_title)  # (Official Video), [HD], 「...」 kept below
    t = fold(t)
    t = re.sub(r"\b(feat|ft|featuring|part|with)\b\.?.*$", " ", t)
    t = title_key(t)
    for a in sorted((title_key(a) for a in artists), key=len, reverse=True):
        if len(a) >= 2:
            t = re.sub(rf"(?<![a-z0-9]){re.escape(a)}(?![a-z0-9])", " ", t)
    t = _NOISE.sub(" ", t)
    t = re.sub(r"[^a-z0-9]+", " ", t).strip()
    no_year = re.sub(r"\s(19[5-9]\d|20[0-4]\d)$", "", t)  # "... 2011" remaster year; "1999" alone stays
    return no_year or t


def score_video(c: VideoCandidate, titles: list[str], artists: list[str], audio_s: float,
                want_short: bool = False, kind: str = "auto") -> None:
    t = fold(c.title)
    ch = fold(c.channel)
    if has_native(c.channel):  # 大原ゆい子Official → ohara iuiko oficial: the artist can be found in it
        ch += " " + sound_key(c.channel)
    reasons = []
    far = False
    cores = song_parts(c.title, artists)

    def title_score(x: str) -> int:
        # the song's name in the video title, whole: "Jane" never matches "Stranger" nor "Jane Says"
        x = title_key(x) or fold(x)
        if not cores:
            return int(fuzz.partial_ratio(x, t))
        best = 0
        for core in cores:
            whole = fuzz.ratio(x, core)
            if re.findall(r"\d+", x) != re.findall(r"\d+", core):
                whole = min(whole, 60)  # "#1 Crush" is not "#2 Crush"
            elif not same_words(x, core):
                whole = min(whole, 55)  # a word more or less: another song
            best = max(best, int(whole))
        return best

    ts = max((title_score(x) for x in titles if len(fold(x)) >= 2), default=0)
    ts = max(ts, _japanese_title(c.title, titles))
    a_in = max((max(fuzz.partial_ratio(fold(a), t + " " + ch), fuzz.partial_ratio(sound_key(a), ch)) for a in artists if len(fold(a)) >= 2), default=60)
    s = 0.55 * ts + 0.25 * a_in
    reasons.append("título confere" if ts >= 90 else "título parecido" if ts >= 70 else "título diferente")
    if ts < 70:
        s -= 25
    if any(len(fold(a)) >= 2 and fold(a).replace(" ", "") in ch.replace(" ", "") for a in artists) or \
            "official" in ch or "vevo" in ch or "公式" in c.channel:
        s += 10
        reasons.append("canal oficial")
    if c.verified:
        s += 4
    for pat, pts, why in _GOOD:
        if re.search(pat, t, re.I):
            s += pts
            reasons.append(why)
            break
    for pat, pts, why in _BAD:
        if re.search(pat, t, re.I) and not any(re.search(pat, fold(x), re.I) for x in titles):
            s -= pts
            reasons.append(why)
    if c.duration and audio_s:
        # the length on Spotify/Deezer/the chart settles doubts: a clip a little longer (intro) is fine
        diff = abs(c.duration - audio_s) / audio_s
        if diff <= 0.05:
            s += 12
            reasons.append("duração confere")
        elif diff <= 0.12:
            s += 5
            reasons.append("duração parecida")
        elif want_short and c.duration < 110:
            s += 4
        elif diff > 0.25:
            s -= 20
            far = True
            reasons.append(f"duração diferente ({int(c.duration // 60)}:{int(c.duration % 60):02d})")
    if c.duration and c.duration > 900:
        s -= 40
    if kind in _KIND_PREF and re.search(_KIND_PREF[kind], t, re.I):
        s += 8
        reasons.append("tipo escolhido")
    if not want_short and c.duration and audio_s and c.duration < SHORTER_LIMIT * audio_s:
        # never automatic: a TV Size video on a full song needs the user's choice (§12)
        s = min(s, 60)
        reasons.append("bem mais curto que a música (TV Size?): só aplicando à mão")
    if far and not want_short:
        s = min(s, 60)  # another recording or cut: never applied by itself, however right the title
    c.score = max(0, min(100, int(round(s))))
    # only the song over a still picture (the album cover): YouTube's "Artist - Topic" uploads, "Official Audio",
    # visualizers. Same song, but behind the notes a moving clip is better: it stays just under the clip (97%)
    if re.search(r"\s-\s*topic$", fold(c.channel)) or re.search(_STILL, t, re.I):
        c.score = min(c.score, 97)
        reasons.append("só a capa (sem clipe)")
    c.reasons = reasons


def find_videos(titles: list[str], artists: list[str], audio_s: float, want_short: bool = False,
                max_queries: int = 2, kind: str = "auto") -> list[VideoCandidate]:
    """Up to `max_queries` searches (original title first, then the Latin name)."""
    artist = artists[0] if artists else ""
    word = _KIND_QUERY.get(kind) or ("creditless" if want_short else "MV")
    queries = []
    for t in titles[:max_queries]:
        queries.append(f"{artist} {t} {word}".strip())
    seen: dict[str, VideoCandidate] = {}
    from concurrent.futures import ThreadPoolExecutor

    qs = list(dict.fromkeys(queries))

    def search(q: str) -> list[VideoCandidate]:
        # plan B: YouTube sometimes answers nothing for one word order ("Yuiko Ohara Only") and 10 videos for
        # another ("Only Yuiko Ohara"), so an empty answer is asked again title first, then without the extra word
        out = search_videos(q)
        for alt in (f"{q.removeprefix(artist).replace(word, '').strip()} {artist}".strip(), q.replace(word, "").strip()):
            if out or not alt or alt == q:
                continue
            out = search_videos(alt)
        return out

    with ThreadPoolExecutor(max_workers=max(1, len(qs))) as pool:  # the searches at the same time, not one by one
        found = list(pool.map(search, qs))
    for results in found:
        for c in results:
            if c.id not in seen:
                score_video(c, titles, artists, audio_s, want_short, kind)
                seen[c.id] = c
    return sorted(seen.values(), key=lambda c: (-c.score, -c.views))


def find_audio(title: str, artist: str, seconds: float = 0, search=None, also: str = "") -> list[VideoCandidate]:
    """Good YouTube audio for the AI generator, best first; empty when none is clearly the right recording.
    Prefers the artist's "Topic" channel and "Official Audio" uploads (music videos often have intros that would
    shift the chart). also: the title a store writes ("Japanese - English"). With a known length (Deezer metadata) the upload must be within 4 s of it."""
    from ..providers.preview import artist_names

    search = search or search_videos
    seen: dict[str, VideoCandidate] = {}
    for q in (f"{artist} {title} official audio".strip(), f"{artist} {title}".strip()):
        for c in search(q):
            if c.id in seen:
                continue
            score_video(c, [x for x in (title, also) if x], artist_names(artist) if artist else [], seconds)
            ch, t = fold(c.channel), fold(c.title)
            official = False
            if ch.endswith(" - topic") or ch.endswith("- topic"):
                c.score += 12
                c.reasons.append("canal oficial do artista (Topic)")
                official = True
            if re.search(r"official\s*audio|audio\s*oficial|公式音源", t, re.I):
                c.score += 10
                c.reasons.append("áudio oficial")
                official = True
            if "canal oficial" in c.reasons:
                official = True
            if re.search(_GOOD[0][0], t, re.I):
                c.score -= 3  # a music video may have an intro or a skit
            if seconds and c.duration and abs(c.duration - seconds) > 4:
                official = False  # another version or a cut: never chosen alone
                c.reasons.append("duração não confere")
            c.score = max(0, min(100, c.score))
            c.url = f"https://www.youtube.com/watch?v={c.id}"  # always a plain video link for chartgen
            if official and c.score >= 75:
                seen[c.id] = c
    return sorted(seen.values(), key=lambda c: (-c.score, -c.views))


def similar_audio(title: str, artist: str, seconds: float = 0, search=None, n: int = 10, also: str = "") -> list[VideoCandidate]:
    """Up to n uploads with a similar title, best first, for the user to listen to and pick when none is clearly
    the official recording (find_audio came back empty). Nothing is chosen automatically from this list."""
    search = search or search_videos
    from concurrent.futures import ThreadPoolExecutor

    from ..providers.preview import artist_names

    qs = [f"{artist} {title}".strip(), f"{artist} {title} audio".strip()]
    with ThreadPoolExecutor(max_workers=2) as pool:
        found = list(pool.map(search, qs))
    seen: dict[str, VideoCandidate] = {}
    for results in found:
        for c in results:
            if c.id in seen or (c.duration and c.duration > 900):
                continue
            score_video(c, [x for x in (title, also) if x], artist_names(artist) if artist else [], seconds)
            c.url = f"https://www.youtube.com/watch?v={c.id}"
            seen[c.id] = c
    return sorted(seen.values(), key=lambda c: (-c.score, -c.views))[:n]


def video_error_text(e: BaseException, fixed: bool = False) -> str:
    """What happened, in plain words (no programmer details), after every try failed."""
    t = str(e).lower()
    if "403" in t or "forbidden" in t:
        return ("O YouTube recusou este vídeo mesmo depois de 8 tentativas, já com o yt-dlp e o Deno atualizados. "
                "Costuma ser bloqueio só deste vídeo: escolha outro da lista ou use um arquivo do PC."
                if fixed else
                "O YouTube recusou o download deste vídeo agora (tentei de vários jeitos, e o yt-dlp e o Deno já estão "
                "na versão mais nova). Escolha outro vídeo da lista ou tente de novo em alguns minutos.")
    if "private" in t or "unavailable" in t or "removed" in t or "not available" in t:
        return "Este vídeo não está disponível (foi removido, é privado ou bloqueado no Brasil). Escolha outro da lista."
    if "sign in" in t or "age" in t and "confirm" in t:
        return "O YouTube pede login para este vídeo (restrição de idade). Escolha outro vídeo da lista."
    if "max_filesize" in t or "larger than" in t:
        return "O vídeo é grande demais para baixar. Escolha outro da lista."
    if any(w in t for w in ("timed out", "connection", "resolve", "network", "getaddrinfo")):
        return "A internet caiu ou ficou lenta durante o download (tentei 4 vezes). Confira a conexão e tente de novo."
    return "Não consegui baixar este vídeo (tentei 4 vezes). Tente de novo em alguns minutos ou escolha outro da lista."


def refused(e: BaseException) -> bool:
    """YouTube said no (403, "format not available"): most often an old yt-dlp or no JavaScript runtime."""
    t = str(e).lower()
    return any(w in t for w in ("403", "forbidden", "format is not available", "requested format", "sign in to confirm",
                                "needs to be reloaded"))


def fix_tools(fetch=None) -> list[str]:
    """When YouTube refuses a download: brings the official newest yt-dlp if this one is older, and Deno (the
    JavaScript runtime yt-dlp needs for YouTube) if it is missing. Both from their official GitHub pages, checked
    like in "Programas extras". Returns what changed (empty: nothing to fix here, or offline)."""
    from ..core import tools

    done = []
    try:
        if not tools.find_deno():
            tools.install_deno()
            tools.add_to_path()
            done.append("Deno")
    except Exception:  # noqa: BLE001 - offline or GitHub busy: the other fix, then the message
        pass
    try:
        import yt_dlp.version

        rel = tools.latest_release("yt-dlp/yt-dlp", *([fetch] if fetch else []))
        newest = str(rel.get("tag_name") or "")
        if newest and newest > yt_dlp.version.__version__:  # dates: "2026.12.12" > "2026.12.06"
            tools.install_ytdlp()
            done.append("yt-dlp " + newest)
    except Exception:  # noqa: BLE001
        pass
    return done


def download_video(c: VideoCandidate, folder: str, max_height: int = 720, progress=None, cancel=None) -> tuple[str, str]:
    """Picture (≤ max_height) and a small audio track, into `folder`. Returns (video, audio) paths."""
    if not re.fullmatch(r"[A-Za-z0-9_-]{6,20}", c.id):
        raise ValueError("identificador de vídeo inválido")

    def hook(d):
        if cancel and cancel():
            raise KeyboardInterrupt("cancelado")
        if progress and d.get("status") == "downloading":
            progress(int(d.get("downloaded_bytes") or 0), int(d.get("total_bytes") or d.get("total_bytes_estimate") or 0))

    url = f"https://www.youtube.com/watch?v={c.id}"
    common = {"progress_hooks": [hook], "max_filesize": MAX_VIDEO_BYTES, "overwrites": True,
              "http_chunk_size": 10 * 1024 * 1024,  # YouTube slows down single long requests
              "paths": {"home": folder, "temp": folder}, "restrictfilenames": True}
    fmt_v = (f"bv*[height<={max_height}][vcodec^=vp]/bv*[height<={max_height}][vcodec^=avc]/"
             f"bv*[height<={max_height}]/b[height<={max_height}]")
    common["retries"] = common["fragment_retries"] = 5

    def get(fmt: str, name: str, extra: dict) -> None:
        with _ydl({**common, **extra, "format": fmt, "outtmpl": {"default": name}}) as y:
            y.download([url])

    import time
    from concurrent.futures import ThreadPoolExecutor

    # YouTube refuses some requests now and then (403, "format not available"): each new try asks in another way
    tries = ({}, {"extractor_args": {"youtube": {"player_client": ["tv", "web_safari", "mweb"]}}},
             {"http_chunk_size": 0, "extractor_args": {"youtube": {"player_client": ["android_vr", "ios"]}}},
             {"http_chunk_size": 0})
    last = None
    # if every way is refused, the tools are brought up to date (newest yt-dlp, Deno) and every way tried again
    fixed = False
    for k, extra in enumerate(tries + ("fix",) + tries):
        if extra == "fix":
            if last is None or not refused(last) or not fix_tools():
                break
            fixed = True
            continue
        try:  # picture and sound at the same time
            with ThreadPoolExecutor(max_workers=2) as pool:
                jobs = [pool.submit(get, fmt_v, "picture.%(ext)s", extra),
                        pool.submit(get, "ba[abr<=160]/ba/b", "sound.%(ext)s", extra)]
                for j in jobs:
                    j.result()
            last = None
            break
        except KeyboardInterrupt:
            raise ValueError("Download cancelado") from None
        except Exception as e:  # noqa: BLE001 (tried again below; the user sees a plain message at the end)
            last = e
            if cancel and cancel():
                raise ValueError("Download cancelado") from None
            time.sleep(2 * (k % 5 + 1))  # a little longer each time, again after the tools are updated
    if last is not None:
        raise ValueError(video_error_text(last, fixed)) from last
    pics = [p for p in Path(folder).glob("picture.*") if not p.name.endswith(".part")]
    snd = [p for p in Path(folder).glob("sound.*") if not p.name.endswith(".part")]
    if not pics:
        raise ValueError("O vídeo não foi baixado")
    return str(pics[0]), str(snd[0]) if snd else str(pics[0])


def preview_clip(url: str, folder: str, video: bool = True, start: int = 30, seconds: int = 30) -> str:
    """A short piece of a YouTube video (360p with sound, or only the sound) saved in `folder`, for listening/watching
    before choosing. YouTube refuses to stream its links straight to the player, so yt-dlp fetches only this piece."""
    if not re.fullmatch(r"https://www\.youtube\.com/watch\?v=[A-Za-z0-9_-]{6,20}", url):
        raise ValueError("link de vídeo inválido")
    from yt_dlp.utils import download_range_func

    from ..core.tools import find_ffmpeg

    # YouTube rarely offers picture and sound in one file now: a small picture and the sound are joined
    fmt = ("18/b[height<=480][vcodec!=none][acodec!=none]/bv*[height<=480]+ba/bv*+ba/b" if video
           else "ba[ext=m4a]/ba/b")
    opts = {"format": fmt, "outtmpl": {"default": "preview.%(ext)s"}, "paths": {"home": folder, "temp": folder},
            "overwrites": True, "download_ranges": download_range_func(None, [(start, start + seconds)]),
            "merge_output_format": "mp4"}
    ff = find_ffmpeg()
    if ff:
        opts["ffmpeg_location"] = os.path.dirname(ff)
    other = {"extractor_args": {"youtube": {"player_client": ["tv", "web_safari", "mweb"]}}}
    for k, extra in enumerate(({}, other)):  # refused ("format not available", 403): once more with other clients
        try:
            with _ydl({**opts, **extra}) as y:
                y.download([url])
            break
        except Exception:  # noqa: BLE001 - yt-dlp's DownloadError; the last try reports it
            for p in Path(folder).glob("preview.*"):
                p.unlink(missing_ok=True)
            if k == 1:
                raise
    got = [p for p in Path(folder).glob("preview.*") if not p.name.endswith(".part")]
    if not got:
        raise ValueError("A prévia não foi baixada")
    return str(got[0])


def download_audio(url: str, folder: str) -> str:
    """The whole sound of a YouTube video saved in `folder` (for chartgen: its own yt-dlp gets old and YouTube
    refuses it with 403 / "Requested format is not available"; this copy is the program's, kept up to date)."""
    if not re.fullmatch(r"https://www\.youtube\.com/watch\?v=[A-Za-z0-9_-]{6,20}", url):
        raise ValueError("link de vídeo inválido")
    from ..core.tools import find_ffmpeg

    # the same way the videos are fetched (they work): pieces of 10 MB, since YouTube answers a long single
    # request with "403 Forbidden". YouTube also refuses now and then for a moment ("403", "The page needs to be
    # reloaded"): up to 4 tries, a pause between them, alternating its own client and others
    opts = {"format": "ba[abr<=160]/ba/b", "outtmpl": {"default": "audio.%(ext)s"},
            "paths": {"home": folder, "temp": folder}, "overwrites": True,
            "http_chunk_size": 10 * 1024 * 1024, "retries": 5, "fragment_retries": 5}
    ff = find_ffmpeg()
    if ff:
        opts["ffmpeg_location"] = os.path.dirname(ff)
    other = {"extractor_args": {"youtube": {"player_client": ["tv", "web_safari", "mweb"]}}}
    tries = [{}, other, {}, other]
    fixed = False
    k = 0
    while True:
        if k:
            time.sleep(4 * (k % 4))
        try:
            with _ydl({**opts, **tries[k % 4]}) as y:
                y.download([url])
            break
        except Exception as e:  # noqa: BLE001 - yt-dlp's DownloadError; the last try reports it
            for p in Path(folder).glob("audio.*"):
                p.unlink(missing_ok=True)
            k += 1
            if k % 4 == 0:  # every way refused: newest yt-dlp / Deno, then once more; else the error
                if fixed or not refused(e) or not fix_tools():
                    raise
                fixed = True
    got = [p for p in Path(folder).glob("audio.*") if not p.name.endswith(".part")]
    if not got:
        raise ValueError("O áudio não foi baixado do YouTube")
    return str(got[0])


_last_clip = ""


def youtube_preview(title: str, artist: str, length_ms: int = 0, search=None, clip=None) -> dict | None:
    """30 s of the song from YouTube, for songs Deezer has no preview of (the chart exists, so the song does).
    Only a result whose title matches and, with a known length, within 25 % of it; saved in a temporary folder
    (the previous one is removed). None when nothing fits."""
    global _last_clip
    import tempfile

    from ..providers.preview import _COPY, artist_names

    search = search or search_videos
    secs = length_ms / 1000
    best = None
    for c in search(f"{artist} {title}".strip(), 6):
        score_video(c, [title], artist_names(artist) if artist else [], secs)
        if secs and c.duration and abs(c.duration - secs) / secs > 0.25:
            continue
        if _COPY.search(c.title or "") and not _COPY.search(title):
            continue  # a cover or karaoke is not the song
        if c.score >= 50 and (best is None or c.score > best.score):
            best = c
    if best is None:
        return None
    folder = tempfile.mkdtemp(prefix="sw-preview-")
    try:
        start = 30 if not best.duration or best.duration > 75 else 0
        path = (clip or preview_clip)(f"https://www.youtube.com/watch?v={best.id}", folder, False, start, 30)
    except Exception:  # noqa: BLE001 - no preview, like Deezer's "none"
        cleanup(folder)
        return None
    if _last_clip:
        cleanup(_last_clip)
    _last_clip = folder
    return {"url": path, "cover": "", "title": title, "artist": artist,
            "duration_ms": int((best.duration or 0) * 1000), "source": "YouTube"}


def cleanup(folder: str) -> None:
    for p in Path(folder).glob("*"):
        try:
            p.unlink()
        except OSError:
            pass
    try:
        os.rmdir(folder)
    except OSError:
        pass
