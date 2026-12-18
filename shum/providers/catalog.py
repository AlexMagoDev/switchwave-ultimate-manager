"""Chart sources that offer no automated access we are allowed to use (checked 2026-12-04, details in
SOURCES.md). The app only opens their page in the browser, with the search text copied, and installs
whatever the user downloads through "Instalar pacote do PC" (.sng, .zip, .7z, .rar or a folder)."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class ManualSource:
    name: str
    url: str  # only pages confirmed to exist; never a guessed search URL
    formats: str
    why: str  # why it is manual (pt-BR, shown as tooltip)


MANUAL_SOURCES = [
    ManualSource("RhythmVerse", "https://rhythmverse.co/",
                 "Clone Hero (.chart/.mid em .zip/.rar/.7z, links de Google Drive e outros) e outros jogos",
                 "O robots.txt do site proíbe qualquer acesso automático (Disallow: /) e a API não é oficial. "
                 "Procure no navegador e instale o arquivo baixado com “Instalar pacote do PC”."),
    ManualSource("Custom Songs Central", "https://customsongscentral.com/",
                 "Arquivos CON/rba de outros jogos; alguns posts têm versão para Clone Hero",
                 "Blog sem API de busca pública. Arquivos CON não abrem no Switch Hero; use só "
                 "versões em notes.mid/notes.chart + song.ini."),
]
