"""'Pesquisar músicas': one search in every source at once, ranked results, safe install."""

from __future__ import annotations

from ..i18n import tr, tr_live

import html
import os
import shutil
import tempfile
import threading
import traceback
from pathlib import Path

from PySide6.QtCore import QObject, Qt, QUrl, Signal
from PySide6.QtGui import QColor, QDesktopServices
from PySide6.QtWidgets import (
    QAbstractItemView, QApplication, QCheckBox, QFileDialog, QMessageBox, QHBoxLayout, QHeaderView, QLabel, QLineEdit, QListWidget, QListWidgetItem, QProgressBar, QPushButton,
    QComboBox, QFrame, QGridLayout, QScrollArea, QSpinBox, QSplitter, QTableWidget, QTableWidgetItem, QTextBrowser, QVBoxLayout, QWidget,
)

from .design import icon
from .widgets import FlowLayout, over_text, sortable, tick_item, video_button
from ..core.paths import format_size
from ..explore import DIFFICULTIES, GENRES, INSTRUMENTS
from ..install.installer import install_sng
from ..matching.japanese import auto_romaji, has_japanese
from ..matching.normalize import match_key
from ..matching.rank import rank
from ..providers.catalog import MANUAL_SOURCES
from ..providers.base import EMPTY, ERROR, OK, STATUS_PT, ChartResult, Provider, ProviderResponse, search_all
from .song_card import PANEL_W
from .song_cell import CELL_W, SongCell, UnchartedTable, UrlImages, mark_row, play_key, say_box_locked
from .theme import color

# Few columns (the rest is in the details panel): cover + play, then what decides a download.
COLUMNS = ("", "Título", "Artista", "Guitarra", "Duração", "Confiança", "Situação", "")
CHECK = 7  # the ticks: last in the data, shown first


def song_keys(songs: list[dict]) -> dict[str, str]:
    """artist+title key -> folder name, for original and in-game (romaji) text."""
    out = {}
    for s in songs:
        for a, n in ((s.get("original_artist") or s["artist"], s.get("original_name") or s["name"]),
                     (s["artist"], s["name"])):
            if n:
                out.setdefault(match_key(a) + " — " + match_key(n), s["folder_name"])
    return out


DIFF_NAMES = (("E", "Fácil"), ("M", "Médio"), ("H", "Difícil"), ("X", "Expert"))


def difficulty_grid(r: ChartResult, theme: str) -> str:
    """Which difficulties each instrument has (with the note count when the source gives it)."""
    rows = [(k, v, True) for k, v in r.parts.items()] + [(k, v, False) for k, v in r.other_diffs.items()]
    if not rows:
        return ""
    ok, muted = color(theme, "ok"), color(theme, "muted")
    head = "".join(f"<th style='padding:2px 8px;color:{muted}'>{n}</th>" for _, n in DIFF_NAMES)
    body = ""
    for inst, letters, playable in rows:
        cells = ""
        for x, _n in DIFF_NAMES:
            n = r.note_counts.get(f"{inst} {x}")
            cells += (f"<td align='center' style='color:{ok}'>✔{f' {n}' if n else ''}</td>" if x in letters
                      else f"<td align='center' style='color:{muted}'>—</td>")
        name = html.escape(inst) + ("" if playable else tr(" <span style='color:{0}'>(não jogável)</span>").format(muted))
        body += f"<tr><td style='padding-right:10px'>{name}</td>{cells}</tr>"
    return (tr("<p style='margin:6px 0 2px'><b>Dificuldades</b> <span style='color:{0}'>(✔ = tem; número = notas)</span></p><table cellspacing='0'><tr><th></th>{1}</tr>{2}</table>").format(muted, head, body))


def _duration(ms: int) -> str:
    return f"{ms // 60000}:{ms // 1000 % 60:02d}" if ms else ""


class SearchWorker(QObject):
    response = Signal(object)  # ProviderResponse, as each source answers
    done = Signal(list)

    def __init__(self, providers: list[Provider], text: str, mb=None, page: int = 1):
        super().__init__()
        self.providers, self.text, self.mb, self.page = providers, text, mb, page
        self.tracks = None  # a Future with the songs a store has for the same text (it forgives accents and typos)
        self.alt: list[str] = []  # other names searched (official first, then automatic romaji)

    def run(self) -> None:
        jp = has_japanese(self.text) and self.page == 1  # other names only on the first page
        out = search_all(self.providers, self.text, timeout=20, on_response=None if jp else self.response.emit,
                         page=self.page)
        if jp:
            # Most charts are named in romaji/English: search again with the official name
            # (MusicBrainz) and the automatic romaji.
            if self.mb is not None:
                try:
                    self.alt += self.mb.title_aliases(self.text)[:2]
                except Exception:  # noqa: BLE001 - names are a bonus
                    pass
            self.alt.append(auto_romaji(self.text))
            online = [p for p in self.providers if p.id != "local"]
            for name in dict.fromkeys(self.alt):
                extra = {r.provider: r for r in search_all(online, name, timeout=30)}
                for r in out:
                    e = extra.get(r.provider)
                    if e and e.status == OK:
                        seen = {x.id for x in r.results}
                        r.results += [x for x in e.results if x.id not in seen]
                        r.total = max(r.total, e.total)
                        r.status, r.message, r.seconds = OK, "", r.seconds + e.seconds
                    elif e and r.status != OK:
                        r.status, r.message = e.status, e.message
        elif self.page == 1:
            self._as_written(out)
        self.done.emit(out)

    def _as_written(self, out: list) -> None:
        """The charts' site wants the exact accents and apostrophes ("dont stop" for "Don't Stop" finds nothing
        there): when nothing it answered has the typed words, the search is made again with the song's real name."""
        import re

        from ..matching.normalize import found_in, plain

        online = [p for p in self.providers if p.id != "local"]
        if self.tracks is None or not online or any(
                found_in(self.text, f"{x.name} {x.artist} {x.album}") for r in out for x in r.results):
            return
        try:
            tracks = self.tracks.result(timeout=6)
        except Exception:  # noqa: BLE001 - only a help
            return
        t = next((t for t in tracks or [] if found_in(self.text, f"{t['title']} {t['artist']}")), None)
        if t is None:
            return
        title = re.sub(r"\s*[(\[].*$", "", t["title"]).strip() or t["title"]
        title = re.sub(r"^(the|a|an)\s+(?=\S+\s)", "", title, flags=re.I)  # charts often go without it
        for name in dict.fromkeys((f"{title} {t['artist']}", title)):
            extra = {r.provider: r for r in search_all(online, name, timeout=20)}
            hit = False
            for r in out:
                e = extra.get(r.provider)
                good = [x for x in e.results if plain(title) in plain(x.name)] if e and e.status == OK else []
                if good:
                    hit, seen = True, {x.id for x in good}
                    r.results = good + [x for x in r.results if x.id not in seen]
                    r.total, r.status, r.message = max(r.total, len(r.results)), OK, ""
            if hit:
                self.alt.append(name)
                return


class InstallWorker(QObject):
    """Download (if not done yet) into a private temp folder, then install through the journal."""
    progress = Signal(int, int)
    done = Signal(object)  # InstallResult
    failed = Signal(str)

    def __init__(self, provider: Provider, result: ChartResult, work_dir: str, journal, root: str,
                 known_md5: dict[str, str], simulate: bool, allow_duplicate: bool = False):
        super().__init__()
        self.provider, self.result, self.work_dir = provider, result, work_dir
        self.journal, self.root, self.known_md5 = journal, root, known_md5
        self.simulate, self.allow_duplicate = simulate, allow_duplicate
        self._cancel = threading.Event()

    def cancel(self) -> None:
        self._cancel.set()

    @property
    def package(self) -> str:
        return os.path.join(self.work_dir, "pacote.sng")

    def run(self) -> None:
        try:
            if not os.path.exists(self.package):
                part = self.package + ".part"
                if os.path.exists(part):
                    os.remove(part)
                self.provider.download(self.result, part, progress=self.progress.emit, cancel=self._cancel.is_set)
                os.replace(part, self.package)
            r = self.result
            label = f"{r.artist} - {r.name}" + (f" ({r.charter})" if r.charter else "")
            res = install_sng(self.journal, self.root, self.package, label, self.provider.name, self.known_md5,
                              allow_duplicate=self.allow_duplicate, simulate=self.simulate,
                              staging_parent=self.work_dir)
            self.done.emit(res)
        except Exception as e:  # noqa: BLE001 - shown to the user; library untouched
            from .import_page import log_error, plain_error

            msg = str(e) or type(e).__name__
            if "cancelado" not in msg:
                log_error(traceback.format_exc())
                msg = plain_error(e)
            self.failed.emit(msg)


def new_work_dir(temp_path: str = "") -> str:
    base = temp_path if temp_path and Path(temp_path).is_dir() else None
    return tempfile.mkdtemp(prefix="shum-download-", dir=base)


def remove_work_dir(path: str) -> None:
    if path and Path(path).name.startswith("shum-download-"):
        shutil.rmtree(path, ignore_errors=True)


def random_filters_dialog(parent) -> dict | None:
    """Genre, artist, instrument, difficulty and size for a random playlist; None when cancelled."""
    from PySide6.QtWidgets import QDialog, QDialogButtonBox, QFormLayout

    d = QDialog(parent)
    d.setWindowTitle(tr("Playlist aleatória"))
    form = QFormLayout(d)
    genre = QComboBox()
    genre.addItem(tr("Qualquer"), "")
    for label, g in GENRES:
        genre.addItem(tr_live(label), g)
    artist = QLineEdit(placeholderText=tr("Opcional"))
    inst, diff = QComboBox(), QComboBox()
    for box, opts in ((inst, INSTRUMENTS), (diff, DIFFICULTIES)):
        for label, v in opts:
            box.addItem(tr_live(label), v)
    size = QSpinBox()
    size.setRange(5, 300)
    size.setValue(25)
    form.addRow(tr("Gênero"), genre)
    form.addRow(tr("Artista"), artist)
    form.addRow(tr("Instrumento"), inst)
    form.addRow(tr("Dificuldade"), diff)
    form.addRow(tr("Quantidade"), size)
    bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
    bb.button(QDialogButtonBox.Ok).setText(tr("Sortear"))
    bb.button(QDialogButtonBox.Cancel).setText(tr("Cancelar"))
    bb.accepted.connect(d.accept)
    bb.rejected.connect(d.reject)
    form.addRow(bb)
    if d.exec() != QDialog.Accepted:
        return None
    return {"genre": genre.currentData(), "artist": artist.text().strip(), "instrument": inst.currentData(),
            "difficulty": diff.currentData(), "size": size.value(), "random": True}


class SearchPage(QWidget):
    _cover_got = Signal(str, str)  # "name|artist", picture URL (from a background thread)
    cover_lookup = None  # (title, artist) -> picture URL; set by the window (only title and artist are sent)
    search_requested = Signal(str, list)  # text, provider ids
    page_requested = Signal(str, list, int)  # text, provider ids, page (2, 3… of the same search)
    install_requested = Signal(object)  # ChartResult
    video_requested = Signal(str)  # library folder without video
    related_requested = Signal(list)  # [ChartResult]: songs like these (same and similar artists)
    install_many = Signal(list)  # [ChartResult] marked in the list: installed together, like a playlist
    cancel_requested = Signal()
    preview_requested = Signal(object)  # ChartResult to listen to before downloading
    playing = ""  # play_key of the song in the player
    artist_requested = Signal(str)  # click on an artist: every chart of that artist
    playlist_requested = Signal(str, dict)  # name, filters (genre, artist, instrument, difficulty, size)

    def __init__(self, theme: str, providers: list[Provider]):
        super().__init__()
        self.theme = theme
        self.providers = providers
        self.results: list[ChartResult] = []
        self.images = UrlImages()
        self.library_keys: dict[str, str] = {}
        self._status: dict[str, ProviderResponse | None] = {}

        title = QLabel(tr("Explorar"))
        title.setObjectName("PageTitle")
        self.query = QLineEdit(placeholderText=tr("Chart ou artista. Trilha sonora: escreva filme ou série antes do nome"))
        self.query.setClearButtonEnabled(True)
        self.query.returnPressed.connect(self._search)
        self.search_btn = QPushButton(tr("Pesquisar"))
        self.search_btn.setObjectName("Primary")
        self.search_btn.clicked.connect(self._search)
        # one line: title, search, sources (a menu) and the package button; the genres start right under it
        top = QHBoxLayout()
        top.setSpacing(10)
        top.addWidget(title)
        top.addSpacing(8)
        top.addWidget(self.query, 1)
        top.addWidget(self.search_btn)

        from PySide6.QtWidgets import QMenu, QWidgetAction

        self.checks: dict[str, QCheckBox] = {}
        self.sources_btn = QPushButton(tr("Fontes"))
        self.sources_btn.setToolTip(tr("Onde procurar (todas marcadas) e outras fontes no navegador"))
        src_menu = QMenu(self.sources_btn)
        for p in providers:
            cb = QCheckBox(tr(p.name))
            cb.setChecked(True)
            cb.setToolTip(tr_live(p.description))
            cb.setStyleSheet("QCheckBox { padding: 6px 12px; }")
            self.checks[p.id] = cb
            wa = QWidgetAction(src_menu)
            wa.setDefaultWidget(cb)
            src_menu.addAction(wa)
        src_menu.addSeparator()
        self.more_btn = src_menu.addAction(tr("Outras fontes (no navegador)"))
        self.more_btn.setCheckable(True)
        self.more_btn.setToolTip(tr("Sites sem acesso automático permitido: abrem no navegador"))
        self.sources_btn.setMenu(src_menu)
        top.addWidget(self.sources_btn)
        self.more_row = QWidget()
        mr = QHBoxLayout(self.more_row)
        mr.setContentsMargins(0, 0, 0, 0)
        more = QLabel(tr("Consultar no navegador (o texto da busca é copiado; depois de baixar, use “Instalar pacote do "
                      "PC…”):"))
        more.setObjectName("Muted")
        mr.addWidget(more)
        self.manual_btns: list[QPushButton] = []
        for s in MANUAL_SOURCES:
            btn = QPushButton(s.name)
            btn.setToolTip(tr('{0}\n\nFormatos: {1}\n{2}').format(s.why, s.formats, s.url))
            btn.clicked.connect(lambda _=False, s=s: self._open_manual(s))
            self.manual_btns.append(btn)
            mr.addWidget(btn)
        mr.addStretch(1)
        self.more_row.hide()
        self.more_btn.toggled.connect(self.more_row.setVisible)
        self.package_btn = QPushButton(tr("Instalar pacote do PC…"))
        self.package_btn.setToolTip(tr("Uma música ou um pack baixado: .sng, .zip, .7z, .rar ou uma pasta.\n"
                                    "Programas e scripts nunca são extraídos; cada música é conferida com as regras "
                                    "do Switch Hero."))
        self.package_btn.setParent(self)
        self.package_btn.hide()  # not used in Explorar

        # before a search: genre playlists as big covers (they give way to the results)
        self.genre_row = QWidget()
        gv = QVBoxLayout(self.genre_row)
        gv.setContentsMargins(0, 10, 0, 0)
        gv.setSpacing(10)
        gh = QLabel(tr("Playlists por gênero"))
        gh.setObjectName("SectionTitle")
        gh.setToolTip(tr("Músicas do Chorus Encore. Abrem em Importar playlist, para baixar algumas ou todas."))
        from ..explore import GENRES
        from .genre_covers import GenreCard
        from .shelf import PagedShelf

        cards = []
        self.genre_buttons = []
        for label, genre in GENRES:
            c = GenreCard(label, genre, 160)
            c.setFocusPolicy(Qt.TabFocus)
            c.clicked.connect(lambda _=False, l=label, g=genre: self.playlist_requested.emit(
                tr("Gênero: {0}").format(tr(l)), {"genre": g, "size": 100}))
            self.genre_buttons.append((genre, c))
            cards.append(c)

        def size_genre(c, side):  # posters, taller than wide (Apple TV)
            c.side, c.tall = side, int(side * 1.45)
            c.setFixedSize(side, c.tall + 4)
            return c.tall + 4

        # two rows from the left edge, ‹ › at the right of the title: more genres than fit, a page at a time
        self.genre_shelf = PagedShelf(size_genre, 90, 190, 18, 1.45, rows=2, overlay=True, arrow=48)  # more per page
        self.genre_shelf.set_items(cards)
        from PySide6.QtWidgets import QMenu as _Menu

        self.random_btn = QPushButton(tr("Playlist aleatória"))  # a side road: Pesquisar is the highlighted one
        self.random_btn.setIcon(icon("shuffle", "#FFFFFF", 16))
        self.random_btn.setToolTip(tr("Sorteia músicas do Encore: na hora (gênero surpresa) ou com os seus filtros"))
        rmenu = _Menu(self.random_btn)
        rmenu.addAction(icon("shuffle", color(theme, "text"), 16), tr("Surpreenda-me (gênero sorteado, 25 músicas)"),
                        self._random_now)
        rmenu.addAction(icon("sparkles", color(theme, "text"), 16), tr("Surpreenda-me no Expert (25 músicas)"),
                        lambda: self._random_now("expert"))
        rmenu.addSeparator()
        rmenu.addAction(icon("settings", color(theme, "text"), 16), tr("Escolher gênero, artista, instrumento…"),
                        self._random_dialog)
        self.random_btn.setMenu(rmenu)
        gh_row = QHBoxLayout()
        gh_row.setSpacing(8)
        gh_row.addWidget(gh)
        gh_row.addStretch(1)
        gh_row.addWidget(self.random_btn)  # the ‹ › float big on the covers' sides (and the covers can be dragged)
        gv.addLayout(gh_row)
        gv.addWidget(self.genre_shelf, 0)
        gv.addStretch(1)
        self.genre_row.installEventFilter(self)  # the covers take the height the row gets (two rows, whole)
        self.status = QLabel("")
        self.status.setTextFormat(Qt.RichText)
        self.status.setWordWrap(True)

        self.table = QTableWidget(0, len(COLUMNS))
        sortable(self.table, lambda: [self.results])
        self.table.setHorizontalHeaderLabels([tr_live(c) for c in COLUMNS])
        from .widgets import SpinDelegate

        SpinDelegate.on(self.table, 5, color(theme, "accent"))  # a ring beside "Procurando…"
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SingleSelection)
        self.table.setAlternatingRowColors(True)
        self.table.setShowGrid(False)
        self.table.setWordWrap(True)  # a long title goes to a second line (rows are tall enough) instead of wider
        self.table.verticalHeader().hide()
        self.table.verticalHeader().setDefaultSectionSize(48)
        h = self.table.horizontalHeader()
        h.setSectionResizeMode(QHeaderView.Interactive)
        for col, w in enumerate((CELL_W, 300, 200, 90, 80, 90, 160)):
            self.table.setColumnWidth(col, w)
        from .widgets import fixed_lead

        fixed_lead(self.table, (0,))  # cover and ▶: one block, never resized
        from .widgets import FitColumns, check_column

        check_column(self.table, CHECK, lambda: self.mark_all_btn.click())

        # Título, Artista and Situação share the width; narrow: Confiança, Duração, Guitarra hide (they are in the card)
        self._fit = FitColumns(self.table, {1: 3, 2: 2, 6: 2}, minimum=80, drop=(5, 4, 3))
        self.table.itemSelectionChanged.connect(self._show_details)
        self.table.cellClicked.connect(self._cell_clicked)

        self.details = QTextBrowser()
        self.install_btn = QPushButton(tr("Instalar na biblioteca"))
        self.install_btn.setObjectName("Primary")
        self.install_btn.setEnabled(False)
        self.install_btn.clicked.connect(self._install)
        self.open_btn = QPushButton(tr("Abrir pasta do chart"))
        self.open_btn.setIcon(icon("folder-open", color(theme, "text"), 16))
        self.open_btn.setEnabled(False)
        self.open_btn.clicked.connect(lambda: self._open_folder())
        self.cancel_btn = QPushButton(tr("Cancelar download"))
        self.cancel_btn.hide()
        self.cancel_btn.clicked.connect(self.cancel_requested.emit)
        self.bar = QProgressBar()
        self.bar.hide()
        self.right = right = QWidget()
        right.setMinimumWidth(320)
        rl = QVBoxLayout(right)
        rl.setContentsMargins(0, 0, 0, 0)
        rl.addWidget(self.details, 1)
        # the same song with more than one chart: one row in the list, the other charts here, under its card
        self.alts_title = QLabel(tr("Outras charts desta música"))
        self.alts_title.setStyleSheet("font-weight: 700; padding-top: 6px;")
        self.alts_list = QListWidget()
        self.alts_list.setMaximumHeight(170)
        self.alts_list.itemClicked.connect(self._use_alt)
        self.alts: dict[int, list] = {}  # id(result shown) -> the other charts of the same song
        for w in (self.alts_title, self.alts_list):
            rl.addWidget(w)
            w.hide()
        rl.addWidget(self.bar)
        b = QHBoxLayout()
        for w in (self.install_btn, self.open_btn):  # the song's card has both: no loose copies at the bottom
            w.setParent(self)
            w.hide()
        b.addWidget(self.cancel_btn)
        rl.addLayout(b)
        self.video_btn = video_button(theme)
        self.video_btn.clicked.connect(lambda: self.selected() and self.video_requested.emit(self.folder_of(self.selected())))
        rl.addWidget(self.video_btn)

        # several at once, like a playlist: tick the songs and download them together
        self.mark_all_btn = QPushButton(tr("Selecionar tudo"))
        self.mark_all_btn.clicked.connect(lambda: self._mark_all(not self._all_marked()))  # one button: both ways
        self.many_btn = QPushButton(tr("Baixar marcadas"))
        self.many_btn.setObjectName("Primary")
        self.many_btn.setToolTip(tr("Instala todas as músicas marcadas de uma vez (vão para Importar playlist, onde dá para "
                                 "acompanhar)"))
        self.many_btn.clicked.connect(lambda: self.install_many.emit(self.checked()))
        self.related_btn = QPushButton(tr("Encontrar músicas relacionadas"))  # purple when songs are marked or selected
        self.related_btn.setObjectName("Primary")
        self.related_btn.setToolTip(tr("Procura músicas dos mesmos artistas e de artistas parecidos (Deezer) às marcadas "
                                    "(ou selecionadas)"))
        self.related_btn.setEnabled(False)
        self.related_btn.clicked.connect(lambda: self.related_requested.emit(self.related_seeds()))
        self.table.itemSelectionChanged.connect(self._update_many)
        self.ai_btn = QPushButton(tr("Gerar chart com IA as marcadas"))  # lights up for marked songs with no chart
        self.ai_btn.setObjectName("Ghost")
        self.ai_btn.setToolTip(tr("Manda as músicas marcadas que não têm chart em nenhuma fonte para o Gerar Chart (IA)"))
        self.ai_btn.clicked.connect(lambda: self.uncharted.generate_many.emit(
            [(r.name, r.artist) for r in self.checked_nochart()]))
        self.nochart: dict[int, str] = {}  # id(row) -> "Procurando…" / "Sem chart" (songs no source had)
        self.table.itemChanged.connect(lambda it: it.column() == 1 and self._update_many())
        left = QWidget()
        ll = QVBoxLayout(left)
        ll.setContentsMargins(0, 0, 0, 0)
        mr2 = FlowLayout()
        for b in (self.mark_all_btn, self.many_btn, self.related_btn, self.ai_btn):
            mr2.addWidget(b)
        ll.addLayout(mr2)
        ll.addWidget(self.table, 1)
        self.pager = QWidget()  # ‹ 1 2 3 … › under the results, like a web search
        self.pager_lay = QHBoxLayout(self.pager)
        self.pager_lay.setContentsMargins(0, 4, 0, 0)
        self.pager.hide()
        ll.addWidget(self.pager)
        self.page, self.pages, self._last = 1, 1, ("", [])
        split = QSplitter()
        split.setChildrenCollapsible(False)
        split.addWidget(left)

        outer = QHBoxLayout(self)  # the side panel runs from the top of the tab: the card has the full height
        outer.setContentsMargins(40, 14, 40, 8)
        outer.setSpacing(18)
        body = QWidget()
        outer.addWidget(body, 1)
        outer.addWidget(right)
        right.setFixedWidth(PANEL_W)
        right.hide()  # nothing to show before a search: the genres get the whole width
        lay = QVBoxLayout(body)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.addLayout(top)
        self.suggest = QLabel("")  # "Nenhuma chart. Você quis dizer …?" (Deezer understands typos)
        self.suggest.setTextFormat(Qt.RichText)
        self.suggest.setCursor(Qt.PointingHandCursor)
        acc = color(theme, "accent").lstrip("#")
        r_, g_, b_ = (int(acc[i:i + 2], 16) for i in (0, 2, 4))
        self.suggest.setStyleSheet(  # a banner that is seen at once, not a grey line
            f"QLabel {{ background: rgba({r_},{g_},{b_},0.16); border: 2px solid #{acc}; border-radius: 12px;"
            " padding: 10px 16px; font-size: 18px; }")
        self.suggest.linkActivated.connect(self._use_suggestion)
        self.suggest.hide()
        lay.addWidget(self.suggest)
        lay.addWidget(self.more_row)
        lay.addWidget(self.status)
        lay.addWidget(self.genre_row, 1)
        lay.addWidget(split, 1)
        # songs that exist but no source has a chart for (a real song nobody charted yet): preview + AI generator
        self.uncharted = UnchartedTable(theme, "Sem chart em nenhuma fonte: ouça a prévia e, se quiser, gere a chart "
                                               "com IA.")
        # five songs seen at once (the list of charts above gives up the room); "Selecionar tudo" in place of
        # "Procurar chart online" (a song is here because no source has a chart); the AI button purple when lit
        un = self.uncharted
        un.find_btn.hide()
        un.all_btn.show()
        un.many_btn.setObjectName("Primary")
        un.table.setMinimumHeight(un.table.horizontalHeader().sizeHint().height() + 5 * 48 + 4)
        un.setMaximumHeight(16777215)
        title = QLabel(tr("Músicas encontradas sem chart: gere com IA!"))  # the second list's own title
        title.setStyleSheet("font-weight: 800; font-size: 22px; padding-top: 10px;")
        self.uncharted.lay.insertWidget(0, title)
        self.uncharted.heading.setText("")  # the title above says it already
        lay.addWidget(self.uncharted)  # two lists: the charts above, the songs with no chart below
        self.uncharted.hide()
        self.split = split
        split.hide()  # shown with the first results
        self._busy = False
        self.details.setHtml(self._muted("Selecione um resultado para ver os detalhes."))

    def showEvent(self, ev) -> None:
        super().showEvent(ev)
        self.uncharted.setVisible(bool(self.uncharted.tracks))  # back from another tab: the list below is still there

    def eventFilter(self, obj, ev):  # noqa: N802 (Qt API)
        from PySide6.QtCore import QEvent

        if obj is getattr(self, "genre_row", None) and ev.type() == QEvent.Resize:
            head = 10 + 40 + 10  # margin, the title row, spacing
            side = int((obj.height() - head - 18 - 8) / 2 / 1.45) - 3  # two rows of posters, whole
            self.genre_shelf.set_cap(min(side, 190))  # smaller posters: more genres per page
        return super().eventFilter(obj, ev)

    # ------------------------------------------------------------ playlists

    def _random_now(self, difficulty: str = "") -> None:
        import random

        label, g = random.choice(GENRES)
        diffs = [v for _, v in DIFFICULTIES]
        d = difficulty if difficulty in diffs else (diffs[0] if diffs else "")
        self.playlist_requested.emit(tr("Aleatória: {0}").format(tr_live(label)), {"genre": g, "artist": "", "instrument": INSTRUMENTS[0][1],
                                                             "difficulty": d, "size": 25, "random": True})

    def _random_dialog(self) -> None:
        got = random_filters_dialog(self)
        if got:
            self.playlist_requested.emit("Playlist aleatória", got)

    # ------------------------------------------------------------ helpers

    def _muted(self, text: str) -> str:
        return f"<p style='color:{color(self.theme, 'muted')}'>{html.escape(tr_live(text))}</p>"

    def set_library(self, songs: list[dict]) -> None:
        self.library_keys = song_keys(songs)
        self.library_paths = {s["folder_name"]: s.get("folder", "") for s in songs}
        self.library_songs = {s.get("folder", ""): s for s in songs}
        if self.results:
            self._fill()

    def _find_cover(self, r: ChartResult) -> None:
        lookup = self.cover_lookup
        key = f"{r.name}|{r.artist}"
        if not lookup or key in getattr(self, "_cover_asked", set()):
            return
        if not hasattr(self, "_cover_pool"):
            from concurrent.futures import ThreadPoolExecutor

            self._cover_pool = ThreadPoolExecutor(6)
            self._cover_asked: set[str] = set()
            self._cover_got.connect(self._cover_arrived)
        self._cover_asked.add(key)

        def one():
            try:
                url = lookup(r.name, r.artist)
            except Exception:  # noqa: BLE001 (no cover: the grey square stays)
                url = ""
            if url:
                self._cover_got.emit(key, url)

        self._cover_pool.submit(one)

    def _cover_arrived(self, key: str, url: str) -> None:
        for row, r in enumerate(self.results):
            if f"{r.name}|{r.artist}" == key and not r.art_url:
                r.art_url = url  # kept: sorting or another page view finds it
                cell = self.table.cellWidget(row, 0)
                if cell is not None:
                    self.images.attach(cell, url, r.name)

    def cover_of(self, r: ChartResult) -> str:
        """The picture for the row: the chart's own, else the library copy's album art (the card shows it too)."""
        if r.art_url:
            return r.art_url
        name = self.in_library(r)
        s = self.library_songs.get(r.local_folder or self.library_paths.get(name, ""), {}) if name else {}
        return os.path.join(s["folder"], s["cover_file"]) if s.get("cover_file") else ""

    def in_library(self, r: ChartResult) -> str:
        if r.provider == "local":
            return Path(r.local_folder).name
        return self.library_keys.get(match_key(r.artist) + " — " + match_key(r.name), "")

    def choose_package(self) -> str:
        box = QMessageBox(self)
        box.setWindowTitle(tr("Instalar pacote do PC"))
        box.setText(tr("O que você baixou?"))
        f = box.addButton(tr("Um arquivo (.sng, .zip, .7z, .rar)…"), QMessageBox.AcceptRole)
        d = box.addButton(tr("Uma pasta (música ou pack já extraído)…"), QMessageBox.AcceptRole)
        box.addButton(tr("Cancelar"), QMessageBox.RejectRole)
        box.exec()
        if box.clickedButton() is f:
            path, _ = QFileDialog.getOpenFileName(self, tr("Escolha o pacote"), "",
                                                  "Pacotes (*.sng *.zip *.7z *.rar);;Todos (*)")
            return path
        if box.clickedButton() is d:
            return QFileDialog.getExistingDirectory(self, tr("Escolha a pasta da música ou do pack"))
        return ""

    # MainWindow.start_job uses these for "Instalar pacote do PC"
    def set_busy(self, what: str, total: int = 0) -> None:
        self._busy = bool(what)
        self.search_btn.setEnabled(not what)
        self.package_btn.setEnabled(not what)
        self.bar.setVisible(False)  # the Central's bar below says it: never a second, bare bar on the page
        if what:
            self.bar.setRange(0, total)
            self.bar.setValue(0)
            self.bar.setFormat(f"{tr_live(what)} {tr('%v de %m')}" if total else tr_live(what))

    def fill(self) -> None:
        pass

    def _open_manual(self, s) -> None:
        text = self.query.text().strip()
        if text:
            QApplication.clipboard().setText(text)
        QDesktopServices.openUrl(QUrl(s.url))
        note = f"{s.name} aberto no navegador" + (tr("; “{0}” copiado para colar na busca do site.").format(text) if text else ".")
        self.status.setText(html.escape(note))

    def provider(self, pid: str) -> Provider | None:
        return next((p for p in self.providers if p.id == pid), None)

    # ------------------------------------------------------------ search

    def _search(self) -> None:
        text = self.query.text().strip()
        ids = [pid for pid, cb in self.checks.items() if cb.isChecked()]
        if not text or self._busy:
            return
        if not ids:
            self.status.setText(tr("Marque pelo menos uma fonte."))
            return
        self._last = (text, list(ids))  # pages 2, 3… repeat this very search
        self.search_requested.emit(text, ids)

    def search_started(self, ids: list[str]) -> None:
        self.suggest.hide()
        self._busy = True
        self.search_btn.setEnabled(False)
        self.results = []
        self.nochart = {}
        self.uncharted.set_tracks([])
        self._status = {pid: None for pid in ids}
        self.table.setRowCount(0)
        self.details.setHtml(self._muted("Pesquisando…"))
        self._show_status()

    def provider_answered(self, resp: ProviderResponse) -> None:
        self._status[resp.provider] = resp
        self._show_status()

    def search_finished(self, query: str, responses: list[ProviderResponse], alt: list[str] | None = None,
                        page: int = 1) -> None:
        per = max((getattr(self.provider(r.provider), "per_page", 0) for r in responses), default=0)
        total = max((r.total for r in responses if getattr(self.provider(r.provider), "per_page", 0)), default=0)
        self.page = page
        if page == 1:
            self.pages = max(1, -(-total // per)) if per else 1
        self._show_pager()
        self._busy = False
        self.search_btn.setEnabled(True)
        for r in responses:
            self._status[r.provider] = r
        self._show_status()
        allr = [x for r in responses if r.status == OK for x in r.results]
        alt = list(dict.fromkeys(alt or []))
        self.results = self._group(rank(query, allr, alt))
        self.table.scrollToTop()  # a new search: from the top
        self.ai_btn.hide()  # the songs with no chart are in their own list below, with its own AI button
        self.nochart = {}
        if alt:
            self.status.setText(self.status.text() + "<br><span style='color:" + color(self.theme, "muted") +
                                tr("'>Também pesquisado como: <b>") + html.escape(" · ".join(alt)) + tr("</b> "
                                "(nome oficial do MusicBrainz quando existe, depois romaji automático).</span>"))
        self._fill()
        if not self.results:
            self.details.setHtml(self._muted("Nenhuma fonte encontrou esta música. Tente outra grafia, só o título, "
                                             "ou o título original (por exemplo, em japonês)."))
        else:
            self.details.setHtml(self._muted("Selecione um resultado para ver os detalhes."))

    def _show_pager(self) -> None:
        while self.pager_lay.count():
            w = self.pager_lay.takeAt(0).widget()
            if w:
                w.deleteLater()
        self.pager.setVisible(self.pages > 1)
        if self.pages <= 1:
            return
        first = max(1, min(self.page - 4, self.pages - 9))
        self.pager_lay.addStretch()
        for label, n in [("‹ Anterior", self.page - 1)] + [(str(n), n) for n in range(first, min(self.pages, first + 9) + 1)] \
                + [("Próxima ›", self.page + 1)]:
            b = QPushButton(label)
            b.setObjectName("Chip")
            b.setCheckable(True)
            b.setChecked(n == self.page and label == str(n))
            b.setEnabled(1 <= n <= self.pages and n != self.page)
            b.clicked.connect(lambda _=False, n=n: self._go_page(n))
            self.pager_lay.addWidget(b)
        self.pager_lay.addStretch()

    def _go_page(self, n: int) -> None:
        text, ids = self._last
        if text and not self._busy:
            self.page_requested.emit(text, ids, n)

    def _show_status(self) -> None:
        """Only a source that failed is mentioned (what answered and in how long is noise for the user)."""
        parts = []
        for pid, resp in self._status.items():
            if resp is None or resp.status != ERROR:
                continue
            p = self.provider(pid)
            name = html.escape(tr(p.name) if p else pid)
            if resp is None:
                parts.append(f"<b>{name}</b>: <span style='color:{color(self.theme, 'muted')}'>consultando…</span>")
                continue
            c = {OK: "ok", EMPTY: "muted", ERROR: "erro"}.get(resp.status, "muted")
            txt = STATUS_PT.get(resp.status, resp.status)
            if resp.status == OK:
                shown = len(resp.results)
                txt += f" — {shown}" + (f" de {resp.total}" if resp.total > shown else "") + " resultado(s)"
            if resp.message:
                txt += f" ({html.escape(resp.message)})"
            parts.append(f"<b>{name}</b>: <span style='color:{color(self.theme, c)}'>{txt}</span>"
                         f" <span style='color:{color(self.theme, 'muted')}'>{resp.seconds:.1f}s</span>")
        self.status.setText(" &nbsp;·&nbsp; ".join(parts))

    def _cell_clicked(self, row: int, col: int) -> None:
        if col == CHECK and row < len(self.results) and self.in_library(self.results[row]) \
                and say_box_locked(self.table, row, CHECK):
            return
        if col == 2 and row < len(self.results) and self.results[row].artist                 and over_text(self.table, self.table.model().index(row, col)):  # only on the name itself
            self.artist_requested.emit(self.results[row].artist)
        if col == 6 and row < len(self.results):  # "Na biblioteca": open that folder
            self._open_folder(self.results[row])

    def show_artist(self, artist: str, results: list, found: int) -> None:
        """Every chart of one artist (Chorus Encore, exact artist name)."""
        self.uncharted.set_tracks([])
        for r in results:  # the exact artist asked for: sure it is that artist's chart
            r.confidence = r.confidence or 100
        self.ai_btn.hide()  # only charts that exist here: nothing to generate (difficulties: in the card)
        self.results = self._group(results)
        self.nochart = {}
        more = f" (mostrando {len(results)})" if found > len(results) else ""
        self.status.setText(tr('Todas as charts de <b>{0}</b> no Chorus Encore: {1}{2}').format(html.escape(artist), found, more))
        self._fill()
        self.details.setHtml(self._muted("Selecione uma música para ver os detalhes." if results else
                                         "Nenhuma chart com esse nome exato de artista."))

    def _group(self, results: list) -> list:
        """One row per song: the charts of the same title and artist after the best one wait under its card."""
        from ..matching.normalize import match_key

        self.alts = {}
        first: dict[tuple, ChartResult] = {}
        out = []
        for r in results:
            if r.provider == "local" or self.in_library(r):  # Explorar is for discovering: the library has its tab
                continue
            k = (match_key(r.name), match_key(r.artist))
            if k in first:
                self.alts.setdefault(id(first[k]), []).append(r)
            else:
                first.setdefault(k, r)
                out.append(r)
        return out

    def show_alts(self, r) -> None:
        """Under the card of r: its other charts (charter, source, confidence); a click puts that one in the list."""
        others = self.alts.get(id(r), []) if r is not None else []
        self.alts_list.clear()
        for x in others:
            who = getattr(x, "charter", "") or "charter desconhecido"
            g = " ".join(ch if ch in x.guitar else "·" for ch in "EMHX") if x.guitar else "—"
            it = QListWidgetItem(f"{x.confidence}% · {who} · {getattr(self.provider(x.provider), 'name', x.provider)}"
                                 f" · {g}")
            it.setData(Qt.UserRole, x)
            it.setToolTip(tr("Clique para usar esta chart no lugar da mostrada"))
            self.alts_list.addItem(it)
        for w in (self.alts_title, self.alts_list):
            w.setVisible(bool(others))

    def _use_alt(self, item) -> None:
        row = self.table.currentRow()
        if not 0 <= row < len(self.results):
            return
        old, new = self.results[row], item.data(Qt.UserRole)
        rest = [x for x in self.alts.pop(id(old), []) if x is not new]
        self.alts[id(new)] = [old] + rest
        self.results[row] = new
        self._fill()
        self.table.selectRow(row)

    def set_suggestion(self, text: str) -> None:
        self.suggest.setVisible(bool(text))
        if text:
            e = html.escape
            self.suggest.setText(tr("Você quis dizer <a href='{0}' style='color:{1}; text-decoration:none'><b>{2}</b></a>? <span style='font-size:13px'>(clique para buscar)</span>").format(e(text, quote=True), color(self.theme, 'accent'), e(text)))

    def _use_suggestion(self, text: str) -> None:
        self.suggest.hide()
        self.query.setText(text)
        self._search()

    def set_uncharted(self, tracks: list[dict]) -> list[ChartResult]:
        """Songs that exist but this search had no chart for: the list below, "Procurando…" while every source is
        asked (resolve_nochart moves a song up when a chart turns up). Returns one row per song."""
        self.results = [r for r in self.results if id(r) not in self.nochart]
        self.nochart = {}
        tracks = [t for t in tracks  # songs already in the library: not news (the library tab has them)
                  if match_key(t["artist"]) + " — " + match_key(t["title"]) not in self.library_keys]
        self.uncharted.set_tracks(tracks)
        self.uncharted.table.scrollToTop()
        rows = []
        for t in tracks:
            r = ChartResult(provider="preview", id="", name=t["title"], artist=t["artist"], album=t.get("album", ""),
                            length_ms=int(t.get("seconds") or 0) * 1000, art_url=t.get("cover", ""))
            r._track = (t["title"], t["artist"])
            rows.append(r)
            self.uncharted.set_status(t["title"], t["artist"], "Procurando…")
        if tracks:
            self.genre_row.hide()
        return rows

    def resolve_nochart(self, r: ChartResult, found: ChartResult | None) -> None:
        """The answer for a song of set_uncharted: its chart (installable) or "Sem chart" (for the AI)."""
        key = getattr(r, "_track", None)
        if key is None or not any((t["title"], t["artist"]) == key for t in self.uncharted.tracks):
            return  # another search meanwhile
        from ..matching.normalize import match_key

        same = found is not None and match_key(found.artist) == match_key(key[1]) and not any(
            (x.provider, x.id) == (found.provider, found.id) for x in self.results)
        if same and self.in_library(found):  # that chart is already in the library: nothing new to show
            self.uncharted.remove([key])
        elif same:  # a chart of this very song after all (same artist, not listed yet): up to the list of charts
            self.uncharted.remove([key])
            self.results.append(found)
            self.split.show()
            self._fill()
        else:
            self.uncharted.set_status(*key, "Sem chart")

    def checked_nochart(self) -> list[ChartResult]:
        return [r for row, r in enumerate(self.results) if self.nochart.get(id(r)) == "Sem chart"
                and self.table.item(row, CHECK) and self.table.item(row, CHECK).checkState() == Qt.Checked]

    def _fill(self) -> None:
        from ..generate.chartgen import is_ai_folder

        self.split.setVisible(bool(self.results))
        self.genre_row.setVisible(not self.results and not self.uncharted.tracks)
        self.uncharted.setVisible(bool(self.uncharted.tracks))
        marks = {id(r) for r in self.checked()} | {id(r) for r in self.checked_nochart()} \
            if self.table.rowCount() == len(self.results) else set()
        self.table.blockSignals(True)
        self.table.setRowCount(len(self.results))
        for row, r in enumerate(self.results):
            have = self.in_library(r)
            cell = SongCell(self.theme, "Tocar a música da biblioteca" if r.provider == "local" else
                            "Ouvir uma prévia (30 s, sem baixar)")
            cell.play.connect(lambda r=r: self.preview_requested.emit(r))
            url = self.cover_of(r)
            self.images.attach(cell, url, r.name)
            if not url:  # the chart came without a picture: look for the song's cover in the background
                self._find_cover(r)
            self.table.setCellWidget(row, 0, cell)
            vals = ["", r.name, r.artist,
                    " ".join(ch if ch in r.guitar else "·" for ch in "EMHX") if r.guitar else "—",
                    _duration(r.length_ms), f"{r.confidence}%" if r.confidence else "—",
                    (tr("Gerada com IA") if r.provider == "local" and is_ai_folder(have) else
                     tr("Na biblioteca") if r.provider == "local" else tr("parecida: ") + have) if have else
                    tr("Chart encontrada")]
            state = self.nochart.get(id(r))
            if state:  # a song with no chart in this search: being looked up everywhere, or none anywhere
                vals[3], vals[5], vals[6] = "", tr_live(state), ""
            # download several, or the AI; in the library: an empty box that says why on click
            can = bool((self.can_install(r) and not have) or state == "Sem chart")
            self.table.setItem(row, CHECK, tick_item(id(r) in marks, can) if can or have else QTableWidgetItem(""))
            for col, v in enumerate(vals):
                it = QTableWidgetItem(v)
                if col in (3, 4, 5):
                    it.setTextAlignment(Qt.AlignLeft | Qt.AlignVCenter)
                if col == 5:
                    c = "ok" if r.confidence >= 90 else "aviso" if r.confidence >= 70 else "muted"
                    it.setForeground(QColor(color(self.theme, "muted" if state else c)))
                if col == 2 and r.artist:
                    f = it.font()
                    f.setUnderline(True)
                    it.setFont(f)
                    it.setToolTip(tr('Ver todas as músicas de {0} que têm chart').format(r.artist))
                if col == 1:
                    if have:  # already in the library: "Situação" says it (no second check beside the box)
                        it.setToolTip(tr('Já está na biblioteca: {0}').format(have))
                if col == 6 and have:
                    it.setForeground(QColor(color(self.theme, ("info" if is_ai_folder(have) else "ok")
                                                  if r.provider == "local" else "aviso")))
                    f = it.font()
                    f.setUnderline(True)
                    it.setFont(f)
                    it.setToolTip(tr('Abrir a pasta “{0}” no Explorer').format(have))
                elif col == 6 and not state:
                    it.setForeground(QColor(color(self.theme, "ok")))
                self.table.setItem(row, col, it)
            if self.playing:
                mark_row(self.table, row, play_key(r.name, r.artist) == self.playing, self.theme, 0)
        self.table.blockSignals(False)
        self._update_many()

    def can_install(self, r: ChartResult) -> bool:
        p = self.provider(r.provider)
        return bool(r.provider != "local" and r.downloadable and p and p.can_download)

    def checked(self) -> list[ChartResult]:
        return [r for row, r in enumerate(self.results) if id(r) not in self.nochart
                and self.table.item(row, CHECK) and self.table.item(row, CHECK).checkState() == Qt.Checked]

    def _all_marked(self) -> bool:
        """Every song that can be ticked (not in the library yet) is ticked."""
        cells = [(self.table.item(row, CHECK), r) for row, r in enumerate(self.results)]
        cells = [c for c, r in cells if c and c.flags() & Qt.ItemIsUserCheckable and not self.in_library(r)]
        return bool(cells) and all(c.checkState() == Qt.Checked for c in cells)

    def _mark_all(self, on: bool) -> None:
        self.table.blockSignals(True)
        for row, r in enumerate(self.results):
            it = self.table.item(row, CHECK)
            if it and it.flags() & Qt.ItemIsUserCheckable:
                it.setCheckState(Qt.Checked if on and not self.in_library(r) else Qt.Unchecked)
        self.table.blockSignals(False)
        self._update_many()

    def _update_many(self) -> None:
        n = len(self.checked())
        self.many_btn.setText(tr("Baixar marcadas") + (f" ({n})" if n else ""))
        k = len(self.checked_nochart())
        self.ai_btn.setText(tr("Gerar chart com IA as marcadas") + (f" ({k})" if k else ""))
        self.ai_btn.setEnabled(bool(k))
        self.mark_all_btn.setText(tr("Limpar seleção" if self._all_marked() else "Selecionar tudo"))
        self.many_btn.setEnabled(bool(n))  # lit as soon as a song is marked (it waits its turn if needed)
        self.related_btn.setEnabled(bool(self.related_seeds()))

    def related_seeds(self) -> list:
        """The songs "Encontrar músicas relacionadas" starts from: the ticked ones, else the selected rows."""
        rows = sorted({i.row() for i in self.table.selectedIndexes()})
        return self.checked() or [self.results[r] for r in rows if r < len(self.results)]

    def set_playing(self, key: str) -> None:
        """Highlights the song the player is playing ("" = none)."""
        self.playing = key
        for row, r in enumerate(self.results):
            mark_row(self.table, row, bool(key) and play_key(r.name, r.artist) == key, self.theme, 0)
        self.uncharted.set_playing(key)

    # ------------------------------------------------------------ details & actions

    def selected(self) -> ChartResult | None:
        rows = self.table.selectionModel().selectedRows()
        return self.results[rows[0].row()] if rows and rows[0].row() < len(self.results) else None

    def _show_details(self) -> None:
        r = self.selected()
        installing = self.cancel_btn.isVisible()
        p = self.provider(r.provider) if r else None
        self.install_btn.setEnabled(bool(r and r.downloadable and p and p.can_download and not installing))
        self.open_btn.setEnabled(bool(r and self.folder_of(r)))
        lib = getattr(self, "library_songs", {}).get(self.folder_of(r)) if r else None
        self.video_btn.setVisible(bool(lib and not lib.get("video_file")))
        self.right.setVisible(bool(r) or installing)
        if not r:
            return
        e = html.escape
        muted = color(self.theme, "muted")
        if id(r) in self.nochart:
            self.details.setHtml(f"<h2>{e(r.name)}</h2><p>{e(r.artist)}</p><p style='color:{muted}'>"
                                 + ("Procurando a chart em todas as fontes…" if self.nochart[id(r)] != "Sem chart" else
                                    tr("Nenhuma fonte tem chart desta música. Ouça a prévia e, se quiser, marque e use "
                                    "<b>Gerar chart com IA as marcadas</b>.")) + "</p>")
            return
        have = self.in_library(r)
        rows = [("Artista", r.artist), ("Álbum", r.album), ("Ano", r.year), ("Gênero", r.genre),
                ("Charter", r.charter), ("Duração", _duration(r.length_ms)),
                ("Partes de 5 trastes", "" if r.parts else "nenhuma"),
                ("Não jogáveis no Switch Hero", ", ".join(x for x in r.other_parts if x not in r.other_diffs)),
                ("Letra", "sim" if r.has_lyrics else "não"),
                ("Vídeo de fundo", "sim (baixado sem o vídeo; ele será adicionado depois, comprimido)"
                 if r.has_video else "não"),
                ("Vídeo na biblioteca", ("sim (" + format_size(lib.get("video_size") or 0) + ")" if lib.get("video_file")
                                         else "não") if lib else ""),
                ("Solos marcados", "sim" if r.has_solos else ""),
                ("Versão", ", ".join(r.versions)), ("Descrição da fonte", r.description),
                ("Fonte", tr(p.name) if p else r.provider), ("Pasta", r.local_folder)]
        table = "".join(f"<tr><td style='color:{muted};padding-right:10px'>{tr_live(k)}</td><td>{e(str(v))}</td></tr>"
                        for k, v in rows if v)
        why = "".join(f"<li>{e(x)}</li>" for x in r.reasons)
        warn = ""
        if have and r.provider != "local":
            warn = (tr("<p style='color:{0}'>Você já tem uma música com este título e artista: {1}. Se o chart for o mesmo, a instalação é recusada.</p>").format(color(self.theme, 'aviso'), e(have)))
        if r.provider != "local" and not r.guitar:
            warn += (f"<p style='color:{color(self.theme, 'erro')}'>Sem guitarra principal: só pode ser jogado se "
                     "houver outra parte de 5 trastes.</p>")
        self.details.setHtml(f"<h2 style='margin-bottom:2px'>{e(r.name)}</h2>{difficulty_grid(r, self.theme)}"
                             f"<table>{table}</table>{warn}"
                             f"<h3>Confiança {r.confidence}%</h3><ul>{why}</ul>")

    def _install(self) -> None:
        r = self.selected()
        if r:
            self.install_requested.emit(r)

    def folder_of(self, r: ChartResult) -> str:
        """The library folder of this chart (installed copy or the same song already there), if it exists."""
        path = r.local_folder or getattr(self, "library_paths", {}).get(self.in_library(r), "")
        return path if path and Path(path).is_dir() else ""

    def _open_folder(self, r: ChartResult | None = None) -> None:
        path = self.folder_of(r or self.selected()) if (r or self.selected()) else ""
        if path:
            self.opened = path
            if not getattr(self, "quiet_open", False):
                os.startfile(path)  # opens Explorer; read-only

    def install_started(self) -> None:
        self.install_btn.setEnabled(False)
        self.cancel_btn.show()
        self.right.show()
        self.bar.setRange(0, 0)
        self.bar.setFormat(tr("Baixando…"))
        self.bar.show()

    def install_progress(self, done: int, total: int) -> None:
        if total:
            self.bar.setRange(0, total)
            self.bar.setValue(done)
            self.bar.setFormat(tr('Baixando… {0} de {1}').format(format_size(done), format_size(total)))
        else:
            self.bar.setFormat(tr('Baixando… {0}').format(format_size(done)))

    def install_finished(self) -> None:
        self.cancel_btn.hide()
        self.bar.hide()
        self._show_details()
