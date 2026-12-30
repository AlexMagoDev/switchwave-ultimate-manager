"""Confidence and ordering of search results (first version of §7/§10 of the spec).

Confidence (0–100) says how sure we are that a result is the song searched for.
Preference only orders results of similar confidence: full five-fret guitar (EMHX),
lyrics, video. Popularity and ratings are not used: the sources do not provide them.
"""

from __future__ import annotations

import re

from rapidfuzz import fuzz

from ..providers.base import ChartResult
from .normalize import fold, title_key

# (label, pattern) — checked on title, album and the source's description
VERSION_TAGS = [
    ("TV Size", r"\btv[\s._-]*(size|ver(sion)?|edit)\b|\(tv\)|テレビサイズ|tvサイズ"),
    ("Ao vivo", r"\blive\b|ao vivo|ライブ"),
    ("Cover", r"\bcover(ed)?\b|カバー"),
    ("Remix", r"\bremix\b|\bmix\)|リミックス"),
    ("Acústica", r"\bacoustic\b|acústic|アコースティック"),
    ("Acelerada", r"\b(sped[\s-]*up|nightcore|speed[\s-]*up)\b"),
    ("Instrumental", r"\binstrumental\b|\boff[\s-]*vocal\b"),
    ("Versão curta", r"\b(short|radio)[\s-]*(ver(sion)?|edit)\b"),
    ("Full", r"\bfull[\s-]*(size|ver(sion)?)\b|フルサイズ"),
]


def detect_versions(*texts: str) -> list[str]:
    t = " ".join(x for x in texts if x).lower()
    return [label for label, pat in VERSION_TAGS if re.search(pat, t)]


TV_MS = 115_000  # an opening on TV is 1:30; nothing longer than this is one


def is_tv_size(name: str, album: str = "", description: str = "", length_ms: int = 0) -> bool:
    return "TV Size" in detect_versions(name, album, description) or 0 < (length_ms or 0) <= TV_MS


def _strip_versions(t: str) -> str:
    return re.sub(r"[\(\[][^\)\]]*[\)\]]", " ", t)


def score(query: str, r: ChartResult) -> tuple[int, list[str]]:
    q = fold(query)
    title, artist = fold(_strip_versions(r.name)), fold(r.artist)
    both = f"{artist} {title}"
    s_both = fuzz.token_set_ratio(q, both)
    s_title = fuzz.token_set_ratio(q, title)
    s = max(s_both, s_title * 0.9)
    reasons = []
    if q and (q in both or both in q):
        s = max(s, 95)
    extra = set(title_key(_strip_versions(r.name)).split()) - set(title_key(query).split())
    if extra:  # the result's title has words the search does not ("Jane Says" for "jane"): another song
        s = min(s, 75)
    if s >= 90:
        reasons.append("título/artista correspondem")
    elif s >= 70:
        reasons.append("correspondência parcial")
    else:
        reasons.append("correspondência fraca")
    return int(round(s)), reasons


def preference(r: ChartResult) -> float:
    p = 0.0
    p += len(r.guitar) * 2  # all four difficulties on lead guitar is the user's preference
    p += 1 if r.has_lyrics else 0
    p += 0.5 if r.has_video else 0
    p += 0.5 if len(r.parts) > 1 else 0
    return p


def rank(query: str, results: list[ChartResult], alt_queries: list[str] | None = None) -> list[ChartResult]:
    """alt_queries: other spellings of the same search (e.g. the automatic romaji of a Japanese title)."""
    for r in results:
        r.confidence, r.reasons = max((score(q, r) for q in [query, *(alt_queries or [])] if q),
                                      key=lambda x: x[0])
        r.versions = detect_versions(r.name, r.album, r.description)
        if r.guitar == "EMHX":
            r.reasons.append("guitarra nas 4 dificuldades")
        elif r.guitar:
            r.reasons.append(f"guitarra só em {r.guitar}")
        else:
            r.reasons.append("sem guitarra principal")
    # confidence in bands of 10 first, then preference, then the source's own order
    return sorted(results, key=lambda r: (-(r.confidence // 10), -preference(r)))
