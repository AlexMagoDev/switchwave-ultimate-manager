"""Text normalisation for matching titles and artists (base for Etapa 2)."""

from __future__ import annotations

import re
import unicodedata
from functools import lru_cache

_TAG = re.compile(r"<[^>]*>")
_SPACE = re.compile(r"\s+")


def strip_tags(text: str) -> str:
    """Clone Hero rich-text tags such as <color=#f00> are not part of the title."""
    return _TAG.sub("", text or "")


@lru_cache(maxsize=65536)  # the same names are compared thousands of times (library × list)
def fold(text: str) -> str:
    """Case-insensitive, accent-insensitive, width-insensitive form.

    NFKC turns full-width letters (Ｂｌｅａｃｈ) and half-width katakana into their
    standard forms; accents are removed only from Latin letters, so kana and kanji
    keep their identity (removing dakuten would merge different words).
    """
    t = unicodedata.normalize("NFKC", strip_tags(text)).casefold()
    out = []
    for ch in unicodedata.normalize("NFD", t):
        if unicodedata.category(ch) == "Mn" and out and "LATIN" in unicodedata.name(out[-1], ""):
            continue
        out.append(ch)
    return unicodedata.normalize("NFC", "".join(out))


@lru_cache(maxsize=65536)
def match_key(text: str) -> str:
    """Punctuation and spacing removed; used for duplicate detection."""
    t = fold(text)
    t = re.sub(r"^the\s+", "", t)
    t = "".join(ch if (ch.isalnum()) else " " for ch in t)
    return _SPACE.sub(" ", t).strip()


def title_key(text: str) -> str:
    """match_key for comparing song names: U.S.A. = USA, T.N.T. = TNT, & = and, Ain't = Aint, case and accents
    ignored."""
    t = fold(text)
    t = re.sub(r"(?<=\b\w)\.(?=\w\b)", "", t)  # u.s.a. -> usa (letters split by dots)
    t = re.sub(r"(?<=\w)\.(?=\s|$)", "", t) if re.fullmatch(r"(\w\.)+\w?\.?", t.replace(" ", "")) else t
    t = re.sub(r"\s*['’`´]n['’`´]\s*", " n ", t)  # rock'n'roll = rock 'n' roll
    t = re.sub(r"['’`´]", "", t).replace("&", " and ")
    t = re.sub(r"\b(and|n)\b", "n", t)  # rock and roll = rock n roll
    return match_key(t)


def same_words(a: str, b: str) -> bool:
    """Every word of one name is in the other (spelling slips allowed in long words): "love" is not
    "love game", "rock n roll star" is not "rock n roll train"."""
    wa, wb = a.split(), b.split()

    def close(w: str, others: list[str]) -> bool:
        from rapidfuzz import fuzz

        return any(w == o or (len(w) >= 5 and len(o) >= 5 and fuzz.ratio(w, o) >= 85) for o in others)

    return bool(wa and wb) and all(close(w, wb) for w in wa) and all(close(w, wa) for w in wb)


def is_ascii_displayable(text: str) -> bool:
    return all(32 <= ord(c) < 127 for c in strip_tags(text))


_NATIVE = re.compile(r"[\u3040-\u30ff\u3400-\u9fff\uac00-\ud7af]")


def has_native(text: str) -> bool:
    """Japanese, Chinese or Korean letters in the text."""
    return bool(_NATIVE.search(text or ""))


def sound_key(text: str) -> str:
    """How a name sounds in Latin letters, loosely, so a song is found in any writing: オンリー (onrii) and "Only"
    both become "onli"; 大原ゆい子 and "Ohara Yuiko" come close. Japanese via romaji, Chinese via pinyin."""
    if has_native(text):
        from ..lyrics.romanize import pinyin_line, romaji_line

        text = romaji_line(text) if re.search(r"[\u3040-\u30ff]", text) or not re.search(r"[\u3400-\u9fff]", text) \
            else pinyin_line(text)
    t = re.sub(r"[^a-z0-9 ]", "", fold(text)).replace("r", "l").replace("y", "i").replace("ou", "o")
    return re.sub(r"(.)\1+", r"\1", t).strip()



@lru_cache(maxsize=20000)
def plain(text: str) -> str:
    """As people type it: no accents, no punctuation ("Don't": "dont", "A/B": "a b", "No. 8": "no 8", "×": "x")."""
    import re

    t = fold(text or "").replace("×", "x").replace("μ", "mu").replace("ø", "o").replace("æ", "ae").replace("ß", "ss")
    t = re.sub(r"['\u2018\u2019`\u00b4.]", "", t)
    return " ".join(re.sub(r"[^\w\s]|_", " ", t).split())


def found_in(typed: str, hay: str) -> bool:
    """A search in a list, never asking for accents, punctuation or the right spaces: every typed word is there, or all
    of it from the start of a word ("restart": "Re:START", "abcd": "AB/CD", "show no8": "Show No. 8")."""
    t, h = plain(typed), plain(hay)
    if not t:  # only signs typed ("!!!" is a band): as written
        return fold(typed).strip() in fold(hay)
    if all(w in h for w in t.split()):
        return True
    joined, words = t.replace(" ", ""), h.split()
    if len(joined) < 3 or joined not in "".join(words):
        return False
    return any("".join(words[i:]).startswith(joined) for i in range(len(words)))


def closeness(typed: str, values) -> int:
    """How close a song is to a search (lower first): 0 the title or artist exactly as typed, 1 the typed words as
    whole words ("I" in "I Love You"), 2 starting with it, 3 only containing it somewhere."""
    t = plain(typed)
    best = 3
    for v in values:
        f = plain(v or "")
        if not t or not f:
            continue
        if f == t or f.replace(" ", "") == t.replace(" ", ""):
            return 0
        words = f.split()
        if all(w in words for w in t.split()):
            best = min(best, 1)
        elif f.replace(" ", "").startswith(t.replace(" ", "")):
            best = min(best, 2)
    return best
