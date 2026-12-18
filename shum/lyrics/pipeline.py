"""Find synced lyrics for a song and write them into its chart, the way Switch Hero reads them.

Game rules (src/song.cpp, confirmed 2026-12-03):
- .chart: [Events] `tick = E "phrase_start"`, `E "lyric <word>"`, `E "phrase_end"`.
- .mid: track "PART VOCALS", text/lyric meta events (not starting with "["), notes 105/106 = phrases.
- Chart time = audio time - offset, offset = song.ini `delay` (ms) or else `offset` (s; song.ini over the
  .chart [Song] block). Syllable markers in words: trailing - or = join, + # ^ * % $ / " are dropped,
  _ becomes a space. The font is Latin-only.
"""

from __future__ import annotations

import os
import re
from dataclasses import dataclass, field
from pathlib import Path

from ..core.safewrite import Journal, SafeWriteError, file_sha1
from ..formats import FormatError, decode_text
from ..formats.chart import parse_chart_text
from ..formats.midi import parse_midi_bytes
from ..formats.songini import SongIni
from ..matching.finder import artist_similarity, title_similarity
from ..matching.identify import parse_track
from .lrc import Line, Word, parse_lrc, sung_lines
from .lrclib import LrcLib
from .romanize import game_line, looks_like_romanization, script

MAX_DURATION_GAP = 3.0  # seconds the chart's audio may be SHORTER than the LRCLIB recording (else another version)
MAX_LONGER_GAP = 12.0  # seconds it may be LONGER: charts often keep silence or a fade at the end


@dataclass
class Phrase:
    start: float
    end: float
    words: list[tuple[float, str]]


@dataclass
class LyricsFound:
    record_id: int
    track: str
    artist: str
    duration: float
    lines: list[Line]  # game-ready text (Latin)
    language: str  # script of the original lyrics
    romanized: str  # "original", "humana (LRCLIB)", "automática (romaji)", "automática (pinyin)"
    score: int
    notes: list[str] = field(default_factory=list)
    origin: str = ""  # set for a file from the PC

    @property
    def source(self) -> str:
        return self.origin or f"LRCLIB #{self.record_id}"


def lyrics_from_file(path: str, mode: str = "game") -> LyricsFound:
    """A .lrc chosen by the user. mode: "game" (romaji/pinyin when needed) or "original"."""
    raw = Path(path).read_bytes()
    if len(raw) > 2 * 1024 * 1024:
        raise SafeWriteError("Arquivo de letra grande demais")
    text = decode_text(raw)[0]
    lines = parse_lrc(text)
    if not sung_lines(lines):
        raise SafeWriteError("O arquivo não tem linhas com tempo no formato LRC ([mm:ss.xx] texto)")
    lang = script(" ".join(ln.text for ln in sung_lines(lines)[:20]))
    if lang == "ko" and mode == "game":
        raise SafeWriteError("Letra em coreano: o jogo não mostra e o programa ainda não converte")
    how = ("original" if mode == "original" or lang == "latin" else
           "automática (romaji)" if lang == "ja" else "automática (pinyin)")
    out = _original_lines(text) if mode == "original" else _game_lines(text, lang if lang in ("ja", "zh") else "latin")
    end = max((ln.time for ln in lines), default=0) + 8
    return LyricsFound(0, "", "", end, out, lang, how, 100, origin=f"arquivo {Path(path).name}")


# ------------------------------------------------------------------ choosing

def song_names(song: dict, extra=()) -> tuple[list[str], list[str]]:
    titles: list[str] = []
    for n in (song.get("original_name"), song.get("name"), *extra):
        if n:
            for t in parse_track(n).titles[:2]:
                if t and t not in titles:
                    titles.append(t)
    artists = [a for a in dict.fromkeys((song.get("original_artist"), song.get("artist"))) if a]
    return titles or [song.get("folder_name", "")], artists


def audio_seconds(song: dict) -> float:
    from ..media.ffmpeg import MediaError, probe

    # the whole song: song.* first, never the 30-second preview.ogg (it came first in A-Z and failed every match)
    files = [a for a in song.get("audio_files") or [] if not a.lower().startswith("preview")]
    files.sort(key=lambda a: not a.lower().startswith("song."))
    best = 0.0
    for a in files:
        try:
            d = probe(os.path.join(song["folder"], a)).duration
        except (MediaError, OSError):
            continue
        if a.lower().startswith("song.") and d > 0:
            return d
        best = max(best, d)  # separate instruments: the longest one is the song
    return best or (song.get("length_ms") or 0) / 1000


def _record_score(rec: dict, titles: list[str], artists: list[str], audio_s: float) -> int:
    t = title_similarity(titles, rec.get("trackName") or "")
    a = artist_similarity(artists, rec.get("artistName") or "")
    if t < 80 or a < 60:
        return 0
    longer = audio_s - float(rec.get("duration") or 0) if audio_s else 0.0  # > 0: the chart's audio is longer
    if audio_s and (longer < -MAX_DURATION_GAP or longer > MAX_LONGER_GAP):
        return 0
    gap = abs(longer)
    return int(t * 0.5 + a * 0.3 + (20 - min(gap, 10) * 2))


def find_lyrics(song: dict, client: LrcLib, extra_titles=(), audio_s: float | None = None,
                cancel=None, mode: str = "game") -> tuple[LyricsFound | None, str]:
    """Best synced lyrics for the song, or (None, reason in Portuguese).
    mode "game": Latin text the game can draw; "original": the lyrics as written (kanji etc.)."""
    found, why = _find(song, client, extra_titles, audio_s, cancel)
    if not found or mode != "original" or found.language not in ("ja", "zh"):
        return found, why
    native = getattr(found, "_native", None)
    if native is None:
        return found, why
    return LyricsFound(native["id"], native["trackName"], native["artistName"], float(native["duration"]),
                       _original_lines(native["syncedLyrics"]), found.language, "original", found.score,
                       ["o jogo mostra '?' no lugar de kanji/kana"]), ""


def _find(song: dict, client: LrcLib, extra_titles=(), audio_s: float | None = None,
          cancel=None) -> tuple[LyricsFound | None, str]:
    titles, artists = song_names(song, extra_titles)
    if audio_s is None:
        audio_s = audio_seconds(song)
    seen: dict[int, dict] = {}
    queries = [(t, a) for t in titles[:3] for a in artists[:2]][:4] or [(titles[0], "")]
    for t, a in queries:
        if cancel and cancel():
            return None, "cancelado"
        for rec in client.search(t, a):
            seen.setdefault(rec.get("id"), rec)
        # stop once a good Latin record is in hand (Japanese/Chinese songs also look for a human romanization)
        if any(_record_score(r, titles, artists, audio_s) >= 85 and r.get("syncedLyrics")
               and script(r["syncedLyrics"][:400]) == "latin" for r in seen.values()):
            break
    if not seen:
        for rec in client.search_text(f"{titles[0]} {artists[0] if artists else ''}".strip()):
            seen.setdefault(rec.get("id"), rec)
    if not seen:
        return None, "Nenhuma letra encontrada no LRCLIB"
    good = []
    for rec in seen.values():
        if rec.get("instrumental"):
            continue
        s = _record_score(rec, titles, artists, audio_s)
        if s and rec.get("syncedLyrics"):
            good.append((s, rec))
    if not good:
        if any(r.get("instrumental") and _record_score(r, titles, artists, audio_s) for r in seen.values()):
            return None, "o LRCLIB diz que esta música é instrumental (sem voz)"
        same = [r for r in seen.values() if _record_score(r, titles, artists, 0)]  # this song, any length
        if same and not any(r.get("syncedLyrics") for r in same):
            return None, "O LRCLIB só tem a letra desta música sem tempo (não sincronizada)"
        if same:
            return None, "O LRCLIB só tem a letra de outra versão desta música (duração diferente)"
        return None, "Nenhuma letra desta música no LRCLIB"
    good.sort(key=lambda x: -x[0])
    # native-script record and, when the song is Japanese/Chinese, a human romanization of it
    by_lang = [(s, r, script(" ".join(ln.text for ln in sung_lines(parse_lrc(r["syncedLyrics"]))[:20])))
               for s, r in good]
    best_s, best, lang = by_lang[0]
    native = next(((s, r, lg) for s, r, lg in by_lang if lg in ("ja", "zh")), None)
    result = _pick(by_lang, best_s, best, lang, native)
    if result[0] is not None and native:
        result[0]._native = native[1]  # for mode "original"
    if result[0] is not None and audio_s and abs(audio_s - result[0].duration) > MAX_DURATION_GAP:
        from ..i18n import tr

        result[0].notes.append(tr("a gravação tem {0} s de diferença do áudio: confira se a letra está no tempo")
                               .format(f"{abs(audio_s - result[0].duration):.0f}"))
    return result


def _pick(by_lang, best_s, best, lang, native) -> tuple[LyricsFound | None, str]:
    if native and lang == "latin":
        # the best one is Latin: keep it only if it reads like a romanization of the native one
        n_lines = [ln.text for ln in sung_lines(parse_lrc(native[1]["syncedLyrics"]))][:12]
        l_lines = [ln.text for ln in sung_lines(parse_lrc(best["syncedLyrics"]))][:12]
        if looks_like_romanization(n_lines, l_lines, native[2]) >= 55:
            lines = _game_lines(best["syncedLyrics"], "latin")
            return LyricsFound(best["id"], best["trackName"], best["artistName"], float(best["duration"]), lines,
                               native[2], "humana (LRCLIB)", best_s), ""
        best_s, best, lang = native
    elif native and lang != native[2]:
        best_s, best, lang = native
    if lang in ("ja", "zh"):
        # prefer a human romanization of this same native record when one exists
        n_lines = [ln.text for ln in sung_lines(parse_lrc(best["syncedLyrics"]))][:12]
        for s, r, lg in by_lang:
            if lg == "latin":
                l_lines = [ln.text for ln in sung_lines(parse_lrc(r["syncedLyrics"]))][:12]
                if looks_like_romanization(n_lines, l_lines, lang) >= 55:
                    return LyricsFound(r["id"], r["trackName"], r["artistName"], float(r["duration"]),
                                       _game_lines(r["syncedLyrics"], "latin"), lang, "humana (LRCLIB)", s), ""
        how = "automática (romaji)" if lang == "ja" else "automática (pinyin)"
        return LyricsFound(best["id"], best["trackName"], best["artistName"], float(best["duration"]),
                           _game_lines(best["syncedLyrics"], lang), lang, how, best_s,
                           ["leitura automática pode errar algumas palavras"]), ""
    if lang not in ("latin",):
        return None, "Letra em uma escrita que o jogo não mostra e que não sei converter"
    return LyricsFound(best["id"], best["trackName"], best["artistName"], float(best["duration"]),
                       _game_lines(best["syncedLyrics"], "latin"), "latin", "original", best_s), ""


def _original_lines(lrc: str) -> list[Line]:
    """Text as written (Japanese stays Japanese: the game shows '?' for it, other games read it)."""
    import unicodedata

    return [Line(ln.time, unicodedata.normalize("NFKC", ln.text).strip(),
                 [Word(w.time, unicodedata.normalize("NFKC", w.text)) for w in ln.words]) for ln in parse_lrc(lrc)]


def _game_lines(lrc: str, lang: str) -> list[Line]:
    out = []
    for ln in parse_lrc(lrc):
        if not ln.text.strip():
            out.append(Line(ln.time, ""))
            continue
        if ln.words and lang == "latin":
            words = [Word(w.time, game_line(w.text, lang)) for w in ln.words]
            words = [w for w in words if w.text]
            out.append(Line(ln.time, " ".join(w.text for w in words), words))
        else:
            out.append(Line(ln.time, game_line(ln.text, lang)))
    return out


# ------------------------------------------------------------------ timing

_DROP = re.compile(r'[#^*%$/"+_§<>{}\[\]]')


def clean_word(w: str) -> str:
    """A word the game shows as it is (its syllable markers would change or hide it)."""
    w = _DROP.sub("", w).strip()
    return w.rstrip("-=").strip()


def phrases_from_lines(lines: list[Line], audio_end: float) -> list[Phrase]:
    """One phrase per sung line. Word times come from the LRC when it has them; otherwise the words
    are spread over the line by length (the game lights each word at its time)."""
    out: list[Phrase] = []
    for i, ln in enumerate(lines):
        if not ln.text.strip():
            continue
        nxt = next((x.time for x in lines[i + 1:] if x.time > ln.time), min(ln.time + 8, audio_end or ln.time + 8))
        gap = max(0.3, nxt - ln.time)
        if ln.words:
            words = [(w.time, clean_word(w.text)) for w in ln.words]
        else:
            toks = [clean_word(t) for t in ln.text.split()]
            toks = [t for t in toks if t]
            total = sum(len(t) + 1 for t in toks) or 1
            span = min(gap * 0.85, max(1.0, total * 0.2))
            words, acc = [], 0
            for t in toks:
                words.append((ln.time + span * acc / total, t))
                acc += len(t) + 1
        words = [(t, w) for t, w in words if w]
        if not words:
            continue
        end = min(nxt - 0.05, max(words[-1][0] + 0.6, ln.time + min(gap * 0.85, 1.0)) + 0.5)
        out.append(Phrase(ln.time, max(end, words[-1][0] + 0.1), words))
    return out


def song_offset(folder: Path, chart_meta: dict) -> float:
    """Seconds, as the game computes it: song.ini delay (ms) > offset (s, song.ini over .chart)."""
    meta = {k.lower(): v for k, v in chart_meta.items()}
    ini = next((p for p in folder.iterdir() if p.name.lower() == "song.ini" and p.is_file()), None)
    if ini:
        meta.update({k.lower(): v for k, v in SongIni.read(ini).values().items()})
    try:
        if "delay" in meta:
            return float(meta["delay"]) / 1000
        if "offset" in meta:
            return float(meta["offset"])
    except ValueError:
        pass
    return 0.0


# ------------------------------------------------------------------ writing

@dataclass
class LyricsPlan:
    folder: str
    chart_file: str
    old_sha1: str
    new_bytes: bytes
    words: int
    phrases: int
    expected_lyrics: int
    kind: str


def _chart_events(phrases: list[Phrase], to_tick) -> list[tuple[int, int, str]]:
    ev = []
    for p in phrases:
        s, e = to_tick(p.start), to_tick(p.end)
        if s < 0:
            continue
        e = max(e, s + 1)
        ev.append((s, 0, "phrase_start"))
        for t, w in p.words:
            ev.append((max(s, min(to_tick(t), e - 1)), 1, "lyric " + w))
        ev.append((e, 2, "phrase_end"))
    ev.sort(key=lambda x: (x[0], x[1]))
    return ev


def _insert_chart(text: str, events: list[tuple[int, int, str]]) -> str:
    nl = "\r\n" if "\r\n" in text else "\n"
    lines = text.splitlines()
    new = [f'  {t} = E "{s}"' for t, _, s in events]
    start = next((i for i, ln in enumerate(lines) if ln.strip() == "[Events]"), None)
    if start is None:
        # place [Events] after [SyncTrack] (or [Song]) block
        anchor = next((i for i, ln in enumerate(lines) if ln.strip() == "[SyncTrack]"), None)
        if anchor is None:
            anchor = next(i for i, ln in enumerate(lines) if ln.strip() == "[Song]")
        close = next(i for i in range(anchor, len(lines)) if lines[i].strip() == "}")
        block = ["[Events]", "{", *new, "}"]
        out = lines[:close + 1] + block + lines[close + 1:]
    else:
        close = next(i for i in range(start, len(lines)) if lines[i].strip() == "}")
        body = [ln for ln in lines[start + 1:close] if ln.strip() != "{"]
        keyed = []
        for seq, ln in enumerate(body):
            k = ln.split("=", 1)[0].strip()
            keyed.append((int(k) if k.isdigit() else 0, 0, seq, ln))
        for seq, (t, _, s) in enumerate(events):
            keyed.append((t, 1, seq, f'  {t} = E "{s}"'))
        keyed.sort(key=lambda x: (x[0], x[1], x[2]))
        out = lines[:start + 1] + ["{"] + [x[3] for x in keyed] + lines[close:]
    return nl.join(out) + (nl if text.endswith(("\n", "\r")) else "")


def _vlq(n: int) -> bytes:
    out = [n & 0x7F]
    n >>= 7
    while n:
        out.append(0x80 | (n & 0x7F))
        n >>= 7
    return bytes(reversed(out))


def _midi_vocals_track(phrases: list[Phrase], to_tick) -> bytes:
    ev: list[tuple[int, int, bytes]] = []
    for p in phrases:
        s, e = to_tick(p.start), to_tick(p.end)
        if s < 0:
            continue
        e = max(e, s + 1)
        ev.append((s, 1, bytes([0x90, 105, 100])))
        for t, w in p.words:
            try:
                data = w.encode("latin-1")
            except UnicodeEncodeError:  # original script: UTF-8, as other chart tools write it
                data = w.encode("utf-8")
            ev.append((max(s, min(to_tick(t), e - 1)), 2, b"\xff\x05" + _vlq(len(data)) + data))
        ev.append((e, 0, bytes([0x80, 105, 0])))
    ev.sort(key=lambda x: (x[0], x[1]))
    name = b"PART VOCALS"
    body = bytearray(b"\x00\xff\x03" + _vlq(len(name)) + name)
    last = 0
    for t, _, data in ev:
        body += _vlq(t - last) + data
        last = t
    body += b"\x00\xff\x2f\x00"
    return b"MTrk" + len(body).to_bytes(4, "big") + bytes(body)


def plan_lyrics(song: dict, found: LyricsFound) -> LyricsPlan:
    folder = Path(song["folder"])
    chart = next((p for p in folder.iterdir() if p.name.lower() == "notes.chart" and p.is_file()), None)
    mid = next((p for p in folder.iterdir() if p.name.lower() == "notes.mid" and p.is_file()), None)
    target = mid or chart  # the game prefers notes.mid when both exist
    if target is None:
        raise SafeWriteError("A música não tem notes.chart nem notes.mid")
    data = target.read_bytes()
    try:
        summ = parse_midi_bytes(data) if target is mid else parse_chart_text(decode_text(data)[0])
    except FormatError as e:
        raise SafeWriteError(f"O chart atual tem um problema: {e}") from None
    if summ.lyric_count:
        raise SafeWriteError("O chart já tem letra; nada foi alterado")
    if target is mid and summ.vocals_track:
        raise SafeWriteError("O MIDI já tem uma trilha PART VOCALS; nada foi alterado")
    offset = song_offset(folder, summ.metadata)
    tempo = summ.tempo

    def to_tick(sec: float) -> int:
        return int(round(tempo.tick_at(sec - offset)))

    phrases = phrases_from_lines(found.lines, found.duration)
    if not phrases:
        raise SafeWriteError("A letra encontrada está vazia")
    if target is mid:
        if data[8:10] not in (b"\x00\x00", b"\x00\x01"):
            raise SafeWriteError("Formato de MIDI não suportado")
        count = int.from_bytes(data[10:12], "big")
        new = bytearray(data)
        new[8:10] = b"\x00\x01"
        new[10:12] = (count + 1).to_bytes(2, "big")
        new += _midi_vocals_track(phrases, to_tick)
        new_bytes = bytes(new)
    else:
        text, enc = decode_text(data)
        ev = _chart_events(phrases, to_tick)
        new_text = _insert_chart(text, ev)
        new_bytes = new_text.encode("utf-8-sig" if enc == "utf-8-sig" else "utf-16" if enc == "utf-16"
                                    else "utf-8" if enc == "utf-8" else "cp1252", "replace")
    words = sum(len(p.words) for p in phrases if to_tick(p.start) >= 0)
    return LyricsPlan(str(folder), str(target), file_sha1(target), new_bytes, words,
                      sum(1 for p in phrases if to_tick(p.start) >= 0), words, "mid" if target is mid else "chart")


def lyrics_validator(plan: LyricsPlan, old_notes: dict):
    def check(data: bytes) -> None:
        summ = parse_midi_bytes(data) if plan.kind == "mid" else parse_chart_text(decode_text(data)[0])
        if summ.notes != old_notes:
            raise SafeWriteError("As notas mudariam; nada foi gravado")
        if summ.lyric_count != plan.expected_lyrics:
            raise SafeWriteError("A letra não foi lida como esperado; nada foi gravado")
    return check


def apply_lyrics(journal: Journal, root: str, plan: LyricsPlan, found: LyricsFound, description: str,
                 simulate: bool = False) -> str:
    """Write the chart (validated: same notes, all words readable) and record the source in song.ini,
    in one undoable batch. Returns the batch id ("" if simulated)."""
    from ..library.edit import plan_ini_edit, validator

    if simulate:
        return ""
    old = Path(plan.chart_file).read_bytes()
    old_notes = (parse_midi_bytes(old) if plan.kind == "mid" else parse_chart_text(decode_text(old)[0])).notes
    ini = plan_ini_edit(plan.folder, {"shum_lyrics_source": found.source,
                                      "shum_lyrics_romanized": found.romanized})
    bid = journal.new_batch(description, root)
    try:
        journal.write(root, plan.chart_file, plan.new_bytes, bid,
                      f"letra ({plan.words} palavras, {plan.phrases} frases) de {found.source}", plan.old_sha1,
                      lyrics_validator(plan, old_notes))
        if not ini.error and ini.changes:
            journal.write(root, ini.file, ini.new_bytes, bid, "song.ini: origem da letra", ini.old_sha1,
                          validator(ini))
    except (SafeWriteError, OSError):
        journal.restore_batch(bid)
        raise
    return bid


def _strip_chart(text: str) -> str:
    """The chart without its lyric events (lyric, phrase_start, phrase_end); everything else stays as it was."""
    nl = "\r\n" if "\r\n" in text else "\n"
    out, inside = [], False
    for ln in text.splitlines():
        s = ln.strip()
        if s.startswith("["):
            inside = s == "[Events]"
        if inside and "=" in s:
            val = s.split("=", 1)[1].strip()
            if val.startswith('E "lyric ') or val in ('E "phrase_start"', 'E "phrase_end"'):
                continue
        out.append(ln)
    return nl.join(out) + (nl if text.endswith(("\n", "\r")) else "")


def _strip_midi(data: bytes) -> bytes:
    """The MIDI without its PART VOCALS track."""
    if data[:4] != b"MThd":
        raise SafeWriteError("Formato de MIDI não suportado")
    hlen = int.from_bytes(data[4:8], "big")
    pos, kept, dropped = 8 + hlen, [], 0
    while pos + 8 <= len(data):
        n = int.from_bytes(data[pos + 4:pos + 8], "big")
        chunk = data[pos:pos + 8 + n]
        if chunk[:4] == b"MTrk" and b"PART VOCALS" in chunk[8:48]:
            dropped += 1
        else:
            kept.append(chunk)
        pos += 8 + n
    head = bytearray(data[:8 + hlen])
    head[10:12] = (int.from_bytes(data[10:12], "big") - dropped).to_bytes(2, "big")
    return bytes(head) + b"".join(kept)


def remove_lyrics(journal: Journal, root: str, song: dict, simulate: bool = False) -> str:
    """Takes the lyrics out of the song's chart (notes untouched, checked before writing), with a backup in
    the Histórico. Returns the batch id ("" if simulated or there was nothing to take out)."""
    folder = Path(song["folder"])
    files = {p.name.lower(): p for p in folder.iterdir() if p.is_file()}
    target = files.get("notes.mid") or files.get("notes.chart")
    if target is None:
        raise SafeWriteError("A música não tem notes.chart nem notes.mid")
    old = target.read_bytes()
    mid = target.name.lower() == "notes.mid"
    summ = parse_midi_bytes(old) if mid else parse_chart_text(decode_text(old)[0])
    if not summ.lyric_count:
        return ""
    if mid:
        new = _strip_midi(old)
    else:
        text, enc = decode_text(old)
        new = _strip_chart(text).encode("utf-8-sig" if enc == "utf-8-sig" else "utf-16" if enc == "utf-16"
                                        else "utf-8" if enc == "utf-8" else "cp1252", "replace")
    if simulate:
        return ""

    def check(data: bytes) -> None:
        s = parse_midi_bytes(data) if mid else parse_chart_text(decode_text(data)[0])
        if s.notes != summ.notes:
            raise SafeWriteError("As notas mudariam; nada foi gravado")
        if s.lyric_count:
            raise SafeWriteError("A letra não saiu toda; nada foi gravado")

    bid = journal.new_batch(f"Excluir letra: {song.get('folder_name') or folder.name}", root)
    try:
        journal.write(root, str(target), new, bid, "letra excluída", file_sha1(target), check)
    except (SafeWriteError, OSError):
        journal.restore_batch(bid)
        raise
    return bid
