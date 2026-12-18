"""Problems the catalog can report for a song. Severity: erro > aviso > info."""

from __future__ import annotations

ERROR, WARNING, INFO = "erro", "aviso", "info"

# code: (severity, short label used in filters)
ISSUES: dict[str, tuple[str, str]] = {
    "CHART_INVALIDO": (ERROR, "Chart inválido (o jogo rejeita)"),
    "SEM_AUDIO": (ERROR, "Sem áudio reconhecido"),
    "SO_FLAC": (ERROR, "Áudio só em FLAC (não toca no Switch)"),
    "SEM_TRILHA_5": (ERROR, "Sem trilha de 5 trastes"),
    "FLAC": (WARNING, "Possui stems FLAC"),
    "SEM_GUITARRA": (WARNING, "Sem guitarra principal"),
    "DIFICULDADES_INCOMPLETAS": (WARNING, "Dificuldades incompletas"),
    "VIDEO_NOME": (WARNING, "Vídeo com nome não reconhecido"),
    "VIDEO_GRANDE": (WARNING, "Vídeo grande"),
    "SEM_NOME_ARTISTA": (WARNING, "Sem nome ou artista"),
    "DUPLICADA": (WARNING, "Possível duplicata"),
    "TEXTO_NAO_ASCII": (INFO, "Título em japonês ou outra escrita (o jogo mostra '?')"),
    "SEM_VIDEO": (INFO, "Sem vídeo"),
    "SEM_LETRA": (INFO, "Sem letra"),
    "SEM_CAPA": (INFO, "Sem capa"),
    "METADADOS_INCOMPLETOS": (INFO, "Metadados incompletos"),
    "MIDI_E_CHART": (INFO, "notes.mid e notes.chart juntos (o jogo usa o MIDI)"),
}

SEVERITY_ORDER = {ERROR: 0, WARNING: 1, INFO: 2}


# Rules read in the Switch Hero code (COMPATIBILITY.md). Clone Hero is closed source, so in Clone Hero mode they are
# shown as Switch Hero rules (info), never as "the game rejects"; the ASCII-font one does not apply at all.
SWITCH_ONLY = {"CHART_INVALIDO", "SEM_TRILHA_5", "VIDEO_NOME", "MIDI_E_CHART"}  # FLAC: not in the CH audio spec, stays
GAMES = {"switch": "Switch Hero", "clonehero": "Clone Hero (PC) e jogos parecidos"}


def for_game(song: dict, game: str) -> dict:
    if game != "clonehero":
        return song
    out = []
    for i in song.get("issues") or []:
        if i["code"] == "TEXTO_NAO_ASCII":
            continue
        if i["code"] in SWITCH_ONLY:
            i = dict(i, severity=INFO, message=i["message"] + " — regra do Switch Hero")
        out.append(i)
    return dict(song, issues=out)


def issue(code: str, detail: str = "") -> dict:
    sev, label = ISSUES[code]
    return {"code": code, "severity": sev, "message": label + (f": {detail}" if detail else "")}
