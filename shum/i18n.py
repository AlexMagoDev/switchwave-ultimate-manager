"""The program's language. Texts are written in Brazilian Portuguese in the code; tr() gives the same text in the
chosen language from shum/assets/i18n/<lang>.json (key = the Portuguese text). A text not translated yet stays
in Portuguese, so nothing ever breaks. Searches always use what the user typed, never a translation."""

from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path

LANGUAGES = {"pt": "Português (Brasil)", "en": "English", "es": "Español"}
_current = {"lang": "pt"}


def set_language(lang: str) -> None:
    _current["lang"] = lang if lang in LANGUAGES else "pt"


def language() -> str:
    return _current["lang"]


# The program speaks of charts: it organizes the charts the community publishes.
# Only the program's own texts change; song titles, artists and what the user types are never touched.
_CHART_WORDS = {
    "pt": [(r"\bMúsicas\b", "Charts"), (r"\bmúsicas\b", "charts"), (r"\bMúsica\b", "Chart"), (r"\bmúsica\b", "chart")],
    "en": [(r"\bSongs\b(?! folder)", "Charts"), (r"\bsongs\b(?! folder)", "charts"), (r"\bSong\b", "Chart"),
           (r"\bsong\b(?!\.ini)", "chart")],  # (the game's folder is really called "Songs": that name stays)
    "es": [(r"\bCanciones\b", "Charts"), (r"\bcanciones\b", "charts"), (r"\bCanción\b", "Chart"),
           (r"\bcanción\b", "chart")],
}


def charts_wording(lang: str, text: str) -> str:
    import re

    if "chart" in text.lower():
        return text  # it already speaks of charts: there "música" is the audio ("a IA ouve a música…"), kept
    for rx, new in _CHART_WORDS.get(lang, ()):
        text = re.sub(rx, new, text)
    return text


@lru_cache(maxsize=None)
def _table(lang: str) -> dict[str, str]:
    """Portuguese: the program's own texts (the keys of the other tables) with the chart wording; others: their
    translations, with the same wording."""
    name = "en" if lang == "pt" else lang
    try:
        raw = json.loads((Path(__file__).parent / "assets" / "i18n" / f"{name}.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    if lang == "pt":
        return {k: charts_wording("pt", k) for k in raw}
    return {k: charts_wording(lang, v) for k, v in raw.items()}


def tr(text: str) -> str:
    return _table(_current["lang"]).get(text, text)


@lru_cache(maxsize=None)
def _patterns(lang: str) -> list:
    """The translated texts with {0}, {1}… as patterns, longest first (the most specific wins)."""
    import re

    out = []
    for key, value in _table(lang).items():
        if "{" not in key:
            continue
        parts = re.split(r"\{(\d+)\}", key)
        if len(parts) < 3 or not any(parts[0::2]):
            continue
        rx = "".join(re.escape(x) if i % 2 == 0 else f"(?P<g{x}>.+?)" for i, x in enumerate(parts))
        try:
            out.append((len("".join(parts[0::2])), re.compile(rx + r"\Z", re.S), value))
        except re.error:  # the same {n} twice: not a pattern
            continue
    return [x[1:] for x in sorted(out, key=lambda x: -x[0])]


def tr_live(text: str) -> str:
    """tr() for texts made while the program runs (task titles, progress): "Procurando charts de Alpha…" is found
    as "Procurando charts de {0}…", and only the fixed words change; names stay as they are. A title ending in
    ":" followed by more text ("Instalando: 3 músicas") translates its first part."""
    if not text:
        return text
    lang = _current["lang"]
    if lang == "pt":  # only the program's own texts: a song called "Música de Rua" keeps its name
        return _live_pt(text)
    return _live(lang, text)


@lru_cache(maxsize=20000)
def _live_pt(text: str) -> str:
    """Portuguese: a program text, whole, or made from one whose fixed words say "música" ("{0} músicas
    encontradas"): those words become "chart"; the names put in it never change."""
    table = _table("pt")
    if text in table:
        return table[text]
    for rx, key in _pt_patterns():
        m = rx.match(text)
        if m:
            g = m.groupdict()
            return charts_wording("pt", key).format(*[g[f"g{i}"] for i in range(len(g))])
    return _phrases_pt(text)


def _phrases_pt(text: str) -> str:
    """A sentence the program built ("Instalar 3 música(s)…", "nenhuma das músicas…"): "música" right after an
    article, a preposition or a number becomes "chart". Never inside quotes (“…” or "…"), where the program puts
    song names, and never at the start (a song title begins with its own word)."""
    import re

    if "úsica" not in text or "chart" in text.lower():
        return text  # (with "chart" in it, "música" is the audio: kept)
    lead = (r"\b((?i:a|as|da|das|na|nas|à|às|uma|umas|nenhuma|esta|estas|essa|essas|cada|outra|outras|toda|todas|"
            r"sua|suas|minha|minhas|mesma|mesmas|qual|quais|de|em|por)|\d+)(\s+)(m)úsica")  # lowercase only: "A Música do Ano" is a title
    parts = re.split(r"(“[^”]*”|\"[^\"]*\")", text)  # odd items: quoted names, left as they are
    for i in range(0, len(parts), 2):
        parts[i] = re.sub(lead, lambda m: f"{m.group(1)}{m.group(2)}{'C' if m.group(3) == 'M' else 'c'}hart", parts[i])
    return "".join(parts)


@lru_cache(maxsize=None)
def _pt_patterns() -> list:
    import re

    out = []
    for key in _table("pt"):
        parts = re.split(r"\{(\d+)\}", key)
        fixed = "".join(parts[0::2])
        if len(parts) < 3 or charts_wording("pt", fixed) == fixed or len(fixed.strip()) < 6:
            continue
        if sorted(parts[1::2]) != [str(i) for i in range(len(parts[1::2]))]:
            continue  # the same {n} twice, or not 0, 1, 2…: not a pattern
        rx = "".join(re.escape(x) if i % 2 == 0 else f"(?P<g{x}>.+?)" for i, x in enumerate(parts))
        try:
            out.append((len(fixed), re.compile(rx + r"\Z", re.S), key))
        except re.error:
            continue
    return [x[1:] for x in sorted(out, key=lambda x: -x[0])]


@lru_cache(maxsize=20000)
def _live(lang: str, text: str) -> str:  # every shown text passes here: the same text is worked out once
    table = _table(lang)
    if text in table:
        return table[text]
    for rx, value in _patterns(lang):
        m = rx.match(text)
        if m:
            g = m.groupdict()
            return value.format(*[tr_live(g[f"g{i}"]) for i in range(len(g))]) if all(
                f"g{i}" in g for i in range(len(g))) else text
    head, sep, rest = text.partition(": ")
    if sep and head + ":" in table:
        return f"{table[head + ':']} {tr_live(rest)}"
    if sep and head in table:
        return f"{table[head]}: {tr_live(rest)}"
    return text


def tr_tip(text: str) -> str:
    """A mouse-over hint in the chosen language, whatever part of the program set it: the whole text, else
    line by line (hints often join a fixed sentence and a name, one per line)."""
    if not text:
        return text
    whole = tr_live(text)
    if whole != text or "\n" not in text:
        return whole
    return "\n".join(tr_live(line) for line in text.split("\n"))


def localized_asset(name: str) -> str:
    """shum/assets/<name> in the chosen language when it exists (apoio.en.md), else the Portuguese one."""
    base = Path(__file__).parent / "assets"
    stem, dot, ext = name.rpartition(".")
    p = base / f"{stem}.{_current['lang']}.{ext}"
    return str(p if _current["lang"] != "pt" and p.is_file() else base / name)


class Shown(dict):
    """A table of texts that are shown on screen, kept in Portuguese (the keys of the translations) and translated
    each time one is read, so a table built at import time still follows the language chosen later."""

    def __getitem__(self, key):
        return tr(super().__getitem__(key))

    def get(self, key, default=None):
        return tr(super().__getitem__(key)) if key in self else default

    def values(self):
        return [self[k] for k in self]

    def items(self):
        return [(k, self[k]) for k in self]
