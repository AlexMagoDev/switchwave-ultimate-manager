"""Lyrics for the game's font: Switch Hero draws Latin text only (src/look.cpp glyphFor; see
COMPATIBILITY.md), so Japanese becomes romaji (pykakasi) and Chinese becomes pinyin (pypinyin)."""

from __future__ import annotations

import re
import unicodedata

from rapidfuzz import fuzz

from ..matching.japanese import to_ascii

_KANA = re.compile(r"[぀-ヿㇰ-ㇿｦ-ﾟ]")
_HAN = re.compile(r"[㐀-䶿一-鿿]")
_HANGUL = re.compile(r"[가-힣ᄀ-ᇿ]")
_kakasi = None


def script(text: str) -> str:
    """"ja", "zh", "ko", "latin" (ASCII after dropping accents) or "other"."""
    if _KANA.search(text):
        return "ja"
    if _HAN.search(text):
        return "zh"
    if _HANGUL.search(text):
        return "ko"
    if _latin_share(text) > 0.9:
        return "latin"
    return "other"


def _latin_share(text: str) -> float:
    letters = [c for c in text if c.isalpha()]
    if not letters:
        return 1.0
    ok = sum(1 for c in letters if unicodedata.normalize("NFKD", c)[0].isascii())
    return ok / len(letters)


def _cap(s: str) -> str:
    s = re.sub(r"\s+", " ", s).strip()
    return s[:1].upper() + s[1:]


_HIRA_ONLY = re.compile(r"^[ぁ-ゖー]+$")
_PARTICLES = {"は": "wa", "を": "wo", "へ": "e", "が": "ga", "に": "ni", "の": "no", "で": "de", "と": "to",
              "も": "mo", "や": "ya", "か": "ka", "よ": "yo", "ね": "ne", "から": "kara", "まで": "made",
              "より": "yori", "けど": "kedo", "だけ": "dake"}


def romaji_line(text: str) -> str:
    """Hepburn romaji with words kept whole: okurigana and inflections stay on their word
    (連れて -> "tsurete"), particles stand alone (は -> "wa", を -> "wo")."""
    global _kakasi
    if _kakasi is None:
        import pykakasi

        _kakasi = pykakasi.kakasi()
    words: list[list] = []  # [romaji, is_particle, is_japanese, last original token]
    for p in _kakasi.convert(unicodedata.normalize("NFKC", text)):
        orig, hep = p["orig"], (p["hepburn"] or "").lower()
        jp = bool(_KANA.search(orig) or _HAN.search(orig))
        if not jp:
            words.append([orig, False, False, orig])
            continue
        if orig in _PARTICLES:
            words.append([_PARTICLES[orig], True, True, orig])
            continue
        prev = words[-1] if words else None
        # a hiragana run that starts with a particle after a noun: "をいつも" -> "wo itsumo"
        if (prev and prev[2] and not prev[1] and _HIRA_ONLY.match(orig) and len(orig) > 1
                and (orig[0] == "を" or (orig[0] in "はがも" and _HAN.search(prev[3])))):
            words.append([_PARTICLES[orig[0]], True, True, orig[0]])
            rest = "".join(x["hepburn"] for x in _kakasi.convert(orig[1:])).lower()
            words.append([rest, False, True, orig[1:]])
            continue
        if prev and prev[2] and not prev[1] and _HIRA_ONLY.match(orig):
            prev[3] = orig
            # inflection of the previous word; a final small tsu doubles the next consonant
            if prev[0].endswith("tsu") and hep[:1] not in "aeiou":
                prev[0] = prev[0][:-3] + hep[:1]
            prev[0] += hep
            continue
        words.append([hep, False, True, orig])
    return _cap(to_ascii(" ".join(w[0] for w in words)))


def pinyin_line(text: str) -> str:
    try:
        from pypinyin import lazy_pinyin
    except ImportError:  # optional package: fall back to the Japanese reader for Han characters
        return romaji_line(text)
    out = []
    for tok in lazy_pinyin(unicodedata.normalize("NFKC", text), errors=lambda s: list(s)):
        out.append(tok)
    # lazy_pinyin returns one item per Han character and keeps other runs together
    s = ""
    for tok in out:
        if s and tok.isascii() and tok.isalpha() and (s[-1].isalnum()):
            s += " "
        s += tok
    return _cap(to_ascii(s))


def game_line(text: str, lang: str) -> str:
    if lang == "ja":
        return romaji_line(text)
    if lang == "zh":
        return pinyin_line(text)
    return to_ascii(text)


def looks_like_romanization(native: list[str], latin: list[str], lang: str) -> float:
    """0-100: how much `latin` reads like a romanization of `native` (not a translation).
    Compares the whole text, so versions that break lines differently still match."""
    a = re.sub(r"[^a-z]", "", " ".join(game_line(n, lang) for n in native).lower())
    b = re.sub(r"[^a-z]", "", to_ascii(" ".join(latin)).lower())
    if not a or not b:
        return 0.0
    n = min(len(a), len(b))
    return float(fuzz.ratio(a[:n], b[:n]))
