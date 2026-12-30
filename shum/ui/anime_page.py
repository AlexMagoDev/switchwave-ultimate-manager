"""'Modo anime': search an anime (AniList), list its openings/endings/insert songs from the theme
sources and send the chosen ones to the import flow (chart search → install → video → lyrics)."""

from __future__ import annotations

from ..i18n import Shown, tr, tr_live

import html

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (
    QAbstractItemView, QComboBox, QHBoxLayout, QHeaderView, QLabel, QLineEdit, QListWidget, QListWidgetItem,
    QProgressBar, QPushButton, QSplitter, QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget,
)

from .design import icon
from .widgets import FlowLayout, sortable
from ..anime.sources import KINDS, Anime, Theme, ThemeList
from .song_cell import CELL_W, SongCell, UrlImages, mark_row, play_key, say_box_locked
from .song_cell import is_stand_in, keep_newest, stand_in_cover
from .theme import color

COLUMNS = ("", "", "Tipo", "Título", "Título original", "Artista", "Episódios", "Fonte", "Chart")
CHART = len(COLUMNS) - 1  # what the chart search found for the row
VERSIONS = [("Qualquer versão", "both"), ("Só Full (completa)", "full"),
            ("Só TV Size (curta)", "tv")]
PLAY = 1  # column of the preview button
_SEASON_ORDER = {"WINTER": 0, "SPRING": 1, "SUMMER": 2, "FALL": 3}


def chronological(animes: list[Anime]) -> list[Anime]:
    """Seasons and movies in the order they came out (AniList sorts by how well the name matches)."""
    return sorted(animes, key=lambda a: (a.year or 9999, _SEASON_ORDER.get(a.season, 4)))
_FORMATS = Shown({"TV": "série", "TV_SHORT": "série curta", "MOVIE": "filme", "OVA": "OVA", "ONA": "ONA",
            "SPECIAL": "especial", "MUSIC": "clipe"})




class AnimePage(QWidget):
    generate_requested = Signal(list)  # [(title, artist)]: songs without chart go to the AI generator
    preview_requested = Signal(str, str)  # title, artist: 30 s preview, even for songs without chart
    _cover_got = Signal(int, "qlonglong", str)  # list generation, id(theme), picture URL (from a background thread)
    cover_lookup = None  # (title, artist) -> picture URL; set by the window (only title and artist are sent)
    library_cover = None  # folder name -> the library song's own cover file; set by the window

    def __init__(self, theme: str):
        super().__init__()
        self.theme = theme
        self.animes: list[Anime] = []
        self.current: ThemeList | None = None
        self.busy = ""
        self.playing = ""

        title = QLabel(tr("Modo anime"))
        title.setObjectName("PageTitle")
        note = QLabel(tr("Busque o anime e clique em uma temporada ou filme: as charts das músicas são procuradas na "
                      "hora. Você pode escrever em romaji, inglês, japonês, espanhol, português, chinês ou coreano, "
                      "porém se atente à grafia."))
        note.setWordWrap(False)
        note.setObjectName("Muted")
        self.query = QLineEdit(placeholderText=tr("Nome do anime (em romaji, inglês ou japonês)…"))
        self.query.setClearButtonEnabled(True)
        self.search_btn = QPushButton(tr("Pesquisar anime"))
        self.search_btn.setObjectName("Primary")
        top = QHBoxLayout()
        top.addWidget(self.query, 1)
        top.addWidget(self.search_btn)
        self.suggest = QLabel("")  # "Não encontrado. Você quis dizer …?" right under the search bar
        self.suggest.setTextFormat(Qt.RichText)
        self.suggest.setCursor(Qt.PointingHandCursor)
        self.suggest.linkActivated.connect(self._use_suggestion)
        acc = color(theme, "accent").lstrip("#")
        r_, g_, b_ = (int(acc[i:i + 2], 16) for i in (0, 2, 4))
        self.suggest.setStyleSheet(  # a banner that is seen at once (as in Explorar), not a small grey line
            f"QLabel {{ background: rgba({r_},{g_},{b_},0.16); border: 2px solid #{acc}; border-radius: 12px;"
            " padding: 10px 16px; font-size: 18px; }")
        self.suggest.hide()

        self.anime_list = QListWidget()
        self.anime_list.setMinimumWidth(190)
        self.anime_list.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)  # a long name ends in "…" (whole in its tooltip)
        self.anime_list.setTextElideMode(Qt.ElideRight)
        self.counts: dict[int, int] = {}

        self.version = QComboBox()
        for label, code in VERSIONS:
            self.version.addItem(tr(label), code)
        self.version.setToolTip(tr("TV Size é o corte de ~1:30 usado na abertura do anime. “Qualquer versão” aceita as duas (a completa primeiro);\n"
                                "escolhendo só uma, só ela aparece."))
        self.mark_all = QPushButton(tr("Selecionar tudo"))
        self.mark_all.setObjectName("Ghost")
        self.items: list = []  # ImportItem per row, once the chart search ran
        # the way most people go: mark songs, install them (Primary); the rest is quieter
        self.send_btn = QPushButton(tr("Baixar marcadas"))
        self.send_btn.setToolTip(tr("Baixa as marcadas que têm chart; as que não têm vão para o Gerar Chart (IA)"))
        self.send_btn.setObjectName("Primary")
        self.import_btn = QPushButton(tr("Enviar para Importar playlist"))
        self.import_btn.setToolTip(tr("Leva as músicas marcadas (ou todas, sem nenhuma marcada) para Importar playlist, "
                                   "sem instalar nada: lá você confere, escolhe e instala."))
        self.ai_btn = QPushButton(tr("Gerar com IA"))  # for the marked songs no source has a chart of
        self.ai_btn.setObjectName("Ghost")
        self.ai_btn.setIcon(icon("sparkles", color(theme, "text"), 16))
        self.ai_btn.setToolTip(tr("Manda só as músicas marcadas para o Gerador de charts IA (use quando nenhuma fonte "
                               "tiver a chart)."))
        self.ai_btn.clicked.connect(lambda: self.generate_requested.emit(
            [(t.title or t.title_native, ", ".join(t.artists)) for t in self.no_chart_themes()]))
        self.find_btn = QPushButton(tr("Procurar chart"))  # the marked songs (all of them when none is marked)
        self.find_btn.setObjectName("Ghost")
        self.find_btn.setIcon(icon("search", color(theme, "text"), 16))
        self.find_btn.setToolTip(tr("Procura de novo a chart das músicas marcadas (sem nenhuma marcada: de todas)"))
        self.cancel_btn = QPushButton(tr("Cancelar"))
        self.cancel_btn.hide()
        self.bar = QProgressBar()
        self.bar.hide()
        acts = FlowLayout()
        self.version.setMaximumWidth(210)  # room for both buttons on the same line
        acts.addWidget(self.version)
        acts.addWidget(self.mark_all)
        acts.addWidget(self.send_btn)  # right after "Selecionar tudo"
        acts.addWidget(self.ai_btn)
        self.find_btn.setParent(self)  # the search runs by itself (twice when needed): no button for it
        self.find_btn.hide()
        acts.addStretch()
        acts.addWidget(self.bar)
        acts.addWidget(self.cancel_btn)
        self.import_btn.setParent(self)  # the Anime tab works by itself: nothing goes to Importar playlist
        self.import_btn.hide()

        self.add_title = QLineEdit(placeholderText=tr("Título de uma música que não apareceu"))
        self.add_artist = QLineEdit(placeholderText=tr("Artista"))
        self.add_kind = QComboBox()
        for code in ("OP", "ED", "IN", "TEMA"):
            self.add_kind.addItem(tr(KINDS[code]), code)
        self.add_btn = QPushButton(tr("Adicionar à lista"))
        self.add_toggle = QPushButton(tr("+ Adicionar música que faltou"))  # the form only opens when asked
        self.add_toggle.setObjectName("Link")
        self.add_toggle.clicked.connect(lambda: self._show_add(True))
        self.add_box = QWidget()
        add = QHBoxLayout(self.add_box)
        add.setContentsMargins(0, 0, 0, 0)
        add.addWidget(self.add_kind)
        add.addWidget(self.add_title, 2)
        add.addWidget(self.add_artist, 1)
        add.addWidget(self.add_btn)

        self.header = QLabel("")
        self.header.setWordWrap(True)
        self.header.setTextFormat(Qt.RichText)
        self.table = QTableWidget(0, len(COLUMNS))
        sortable(self.table, lambda: [self.current.themes if self.current else None, self.items], skip=(PLAY,))
        self.table.setHorizontalHeaderLabels([tr_live(c) for c in COLUMNS])
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setAlternatingRowColors(True)
        self.table.setShowGrid(False)
        self.table.verticalHeader().hide()
        self.table.verticalHeader().setDefaultSectionSize(28)
        h = self.table.horizontalHeader()
        h.setSectionResizeMode(QHeaderView.Interactive)
        for col, w in enumerate((30, CELL_W, 70, 230, 170, 170, 90, 110, 130)):
            self.table.setColumnWidth(col, w)
        from .widgets import check_column, fixed_lead

        check_column(self.table, 0, lambda: self.mark_all.click())
        fixed_lead(self.table, (0, 1))  # checkbox, cover and ▶: one block, never resized
        from .widgets import FitColumns

        # Título, Artista and Chart share the width: no sideways bar, whatever the screen
        self._fit = FitColumns(self.table, {3: 3, 5: 2, 8: 2}, minimum=80, drop=(5, 2))  # narrow: Artista, Tipo hide (in the card)
        for col in (4, 6, 7):  # Título original (almost always empty), Episódios, Fonte: in the title's tooltip
            self.table.setColumnHidden(col, True)
        h.moveSection(CHART, 4)  # shown right after Título (only the on-screen order changes)
        self.table.verticalHeader().setDefaultSectionSize(48)
        self.art = UrlImages()
        self.covers: dict[int, str] = {}  # id(theme) -> picture URL of the song
        self._cover_gen = 0
        self._cover_got.connect(self._cover_arrived)
        self.table.itemChanged.connect(lambda _: self._update_buttons())
        self.table.cellClicked.connect(lambda r, c: c == 0 and say_box_locked(self.table, r, 0))
        from .widgets import SpinDelegate

        SpinDelegate.on(self.table, CHART, color(theme, "accent"))  # a ring beside "Procurando…"

        from PySide6.QtWidgets import QGridLayout

        self._table_gap = QWidget()
        self._table_gap.setFixedHeight(0)
        list_title = QLabel(tr("Temporadas e filmes"))
        list_title.setStyleSheet("font-size: 17px; font-weight: 600;")  # as the other section titles
        list_title.setToolTip(tr("Cada temporada, filme ou OVA do anime; as músicas da direita vêm do que estiver selecionado"))
        self.anime_list.setFixedWidth(260)  # a narrow column: the songs get the room
        # one grid: the title on the row of the song buttons, the list's top at the table's top
        split = QWidget()
        g = QGridLayout(split)
        g.setContentsMargins(0, 0, 0, 0)
        g.setHorizontalSpacing(14)
        g.setVerticalSpacing(6)
        g.addWidget(self.header, 0, 1)
        g.addWidget(list_title, 1, 0, Qt.AlignLeft | Qt.AlignVCenter)
        g.addLayout(acts, 1, 1)
        g.addWidget(self._table_gap, 2, 1)
        g.addWidget(self.anime_list, 3, 0)
        g.addWidget(self.table, 3, 1)
        g.addWidget(self.add_toggle, 4, 1, Qt.AlignLeft)
        g.addWidget(self.add_box, 5, 1)
        g.setRowStretch(3, 1)
        g.setColumnStretch(1, 1)
        self.add_box.hide()

        lay = QVBoxLayout(self)
        lay.setContentsMargins(40, 14, 40, 8)
        lay.addWidget(title)
        lay.addWidget(note)
        lay.addLayout(top)
        lay.addWidget(self.suggest)
        lay.addWidget(split, 1)

        self.query.textChanged.connect(lambda _: self._update_buttons())
        self.add_title.textChanged.connect(lambda _: self._update_buttons())
        self.mark_all.clicked.connect(lambda: self._mark(not self._all_marked()))  # one button: both ways
        self.add_btn.clicked.connect(self.add_manual)
        self.set_themes(None)

    # ------------------------------------------------------------ data
    def set_animes(self, animes: list[Anime], error: str = "", counts: dict[int, int] | None = None) -> None:
        self.animes = chronological(animes)
        if animes:  # the best match on top (it is the one opened), the others by date
            self.animes.remove(animes[0])
            self.animes.insert(0, animes[0])
        if counts:  # a season or film with no song is not listed (when the song list answered)
            self.animes = [a for a in self.animes if counts.get(a.id)] or self.animes
        self.counts = counts or {}
        self.anime_list.clear()
        for a in self.animes:
            n = self.counts.get(a.id)
            when = " ".join(tr(w) for w in a.when.split())  # "outono 2019": the season translated
            extra = " · ".join(x for x in (_FORMATS.get(a.format, a.format), when,
                                           tr("{0} músicas").format(n) if n else "") if x)
            it = QListWidgetItem(f"{a.title}\n{extra}")
            others = list(dict.fromkeys(x for x in (a.english, a.native) if x and x != a.title))
            tip = [a.title]
            if others:
                tip.append(tr("Também chamado: ") + ", ".join(others))
            tip += [extra, tr("Clique para ver as aberturas e encerramentos.")] if extra else \
                [tr("Clique para ver as aberturas e encerramentos.")]
            it.setToolTip("\n".join(tip))
            if counts is not None and not n:
                it.setForeground(QColor(color(self.theme, "muted")))
            self.anime_list.addItem(it)
        if error:
            self.header.setText(tr("<span style='color:{0}'>{1}</span>").format(color(self.theme, 'erro'), html.escape(error)))
        elif not animes:
            self.header.setText(tr("Nenhum anime encontrado com esse nome."))

    def set_suggestion(self, name: str) -> None:
        self.suggest.setVisible(bool(name))
        if name:
            e = html.escape
            self.suggest.setText(tr("Não encontrado. Você quis dizer <a href='{0}' style='color:{1}'><b>{2}</b></a>?").format(e(name, quote=True), color(self.theme, 'accent'), e(name)))

    def _use_suggestion(self, name: str) -> None:
        self.suggest.hide()
        self.query.setText(name)
        self.search_btn.click()

    def chosen_anime(self) -> Anime | None:
        r = self.anime_list.currentRow()
        return self.animes[r] if 0 <= r < len(self.animes) else None

    def set_themes(self, tl: ThemeList | None) -> None:
        self.current = tl
        self.items = []
        self.table.blockSignals(True)
        themes = tl.themes if tl else []
        self.table.setRowCount(len(themes))
        self.table.scrollToTop()  # another anime: its songs from the top
        for row, t in enumerate(themes):
            self._set_row(row, t, checked=False)  # nothing chosen for the user: they mark what they want
        self.table.blockSignals(False)
        self.set_playing(self.playing)
        self._update_header()
        self._update_buttons()
        self._fetch_covers(themes)

    def _fetch_covers(self, themes: list) -> None:
        """The song's cover for each row, in the background (a few at a time)."""
        from concurrent.futures import ThreadPoolExecutor

        self._cover_gen += 1
        self.covers = {}
        gen, lookup = self._cover_gen, self.cover_lookup
        if not lookup or not themes:
            return
        if not hasattr(self, "_cover_pool"):
            self._cover_pool = ThreadPoolExecutor(6)
        memo = self.__dict__.setdefault("_cover_memo", {})  # kept while the program is open: a season seen again
        # gets its covers at once, never looked up twice

        def one(tid, names, artist, key):
            for name in names:  # the Latin title, then the original one (Deezer knows many songs only by it)
                if gen != self._cover_gen:
                    return  # another anime was opened meanwhile
                try:
                    url = lookup(name, artist)
                except Exception:  # noqa: BLE001 (no cover: a drawn one instead)
                    url = ""
                if url:
                    memo[key] = url
                    keep_newest(memo, 3000)  # (only addresses: ~0.5 MB at most)
                    self._cover_got.emit(gen, tid, url)
                    return
            if gen == self._cover_gen:  # (not kept: a busy moment of the site is tried again next time)
                self._cover_got.emit(gen, tid, "")  # none found: a cover drawn by the program meanwhile

        for t in themes:
            names = list(dict.fromkeys(x for x in (t.title, t.title_native) if x))
            artist = ", ".join(t.artists[:1])
            key = (tuple(names), artist)
            if key in memo:
                self._cover_arrived(gen, id(t), memo[key])
            else:  # a drawn cover right away, never an empty square; the real one replaces it when it arrives
                self._cover_arrived(gen, id(t), "")
                self._cover_pool.submit(one, id(t), names, artist, key)

    def _cover_arrived(self, gen: int, tid: int, url: str) -> None:
        if gen != self._cover_gen or not self.current:
            return
        if not url:
            t = next((x for x in self.current.themes if id(x) == tid), None)
            url = stand_in_cover(t.title or t.title_native) if t is not None else ""
            if not url:
                return
        old = self.covers.get(tid, "")
        if old and not old.startswith("http") and url.startswith("http") and not is_stand_in(old):
            return  # the library song's own cover stays (a drawn stand-in gives way to a real one)
        if old and not is_stand_in(old) and is_stand_in(url):
            return  # a real cover already there
        self.covers[tid] = url  # by song, not by row: the list may have been sorted meanwhile
        row = next((r for r, t in enumerate(self.current.themes) if id(t) == tid), -1)
        cell = self.table.cellWidget(row, PLAY) if row >= 0 else None
        if cell is not None:  # (with the title: a picture that does not load gives way to the drawn one)
            t = self.current.themes[row]
            self.art.attach(cell, url, t.title or t.title_native)

    def cover_of(self, t) -> str:  # (a drawn stand-in when the song has no cover anywhere)
        return self.covers.get(id(t), "")

    def _set_row(self, row: int, t: Theme, checked: bool) -> None:
        chk = QTableWidgetItem()
        chk.setFlags(Qt.ItemIsUserCheckable | Qt.ItemIsEnabled | Qt.ItemIsSelectable)
        chk.setCheckState(Qt.Checked if checked else Qt.Unchecked)
        self.table.setItem(row, 0, chk)
        play = SongCell(self.theme, "Ouvir uma prévia (30 s) para decidir se vale gerar com IA")
        play.play.connect(lambda t=t: self.preview_requested.emit(t.title or t.title_native, ", ".join(t.artists[:1])))
        self.table.setCellWidget(row, PLAY, play)
        vals = [tr(t.label), t.title, t.title_native, ", ".join(t.artists), t.episodes, t.source]
        for col, v in enumerate(vals, PLAY + 1):
            it = QTableWidgetItem(v)
            it.setToolTip(v)
            self.table.setItem(row, col, it)
        extra = "\n".join(x for x in (t.title or t.title_native, f"Episódios: {t.episodes}" if t.episodes else "",
                                       f"Fonte: {t.source}" if t.source else "") if x)
        self.table.item(row, PLAY + 2).setToolTip(extra)

    def set_chart(self, row: int, it) -> None:
        """Shows what the chart search found for this row (it: ImportItem, None = still searching)."""
        from ..importers.batch import IN_LIBRARY, INSTALLED
        from ..matching.finder import FOUND, REVIEW
        from ..matching.rank import is_tv_size

        state = it.state if it else ""
        text, key = {IN_LIBRARY: ("Na biblioteca", "ok"), INSTALLED: ("Instalada", "ok"),
                     FOUND: ("Encontrada", "ok"), REVIEW: ("Encontrada (conferir)", "aviso")}.get(
            state, ("Procurando…", "muted") if not it or state == "pendente" else ("Chart não encontrada", "muted"))
        from ..generate.chartgen import is_ai_folder

        if state in (IN_LIBRARY, INSTALLED) and is_ai_folder(it.library_folder or it.installed_folder):
            text, key = "Gerada com IA", "info"  # in blue: the AI made this chart
        elif state == FOUND and it.chosen and is_tv_size(it.chosen.name, it.chosen.album, it.chosen.description,
                                                         it.chosen.length_ms):
            text = "Encontrada (TV Size)"
        elif it and state not in (FOUND, REVIEW, IN_LIBRARY, INSTALLED, "pendente") and getattr(it.find, "other_version", False):
            text = "Só existe a completa" if it.query.only == "tv" else "Só existe a TV Size"
        cell = QTableWidgetItem(tr_live(text))
        cell.setForeground(QColor(color(self.theme, key)))
        self.table.blockSignals(True)
        self.table.setItem(row, CHART, cell)
        box = self.table.item(row, 0)
        if box is not None and state in (IN_LIBRARY, INSTALLED):  # nothing to download: the box says why on click
            box.setFlags(Qt.ItemIsEnabled | Qt.ItemIsSelectable)
            box.setCheckState(Qt.Unchecked)
        self.table.blockSignals(False)
        if self.playing and self.current and row < len(self.current.themes):  # the new cell keeps the row's mark
            t = self.current.themes[row]
            if play_key(t.title or t.title_native, ", ".join(t.artists[:1])) == self.playing:
                mark_row(self.table, row, True, self.theme, PLAY)
        own = (self.library_cover(it.library_folder) if it and state in (IN_LIBRARY, INSTALLED)
               and getattr(it, "library_folder", "") and self.library_cover else "")
        if own and self.current and row < len(self.current.themes):  # in the library: always its own cover
            self._cover_arrived(self._cover_gen, id(self.current.themes[row]), own)
            self._update_buttons()
            return
        best = (getattr(it, "chosen", None) or (it.find.best if getattr(it, "find", None) and state in (FOUND, REVIEW)
                                                 else None)) if it else None
        art = getattr(best, "art_url", "") or ""
        if art and self.current and row < len(self.current.themes):  # no cover yet: the chart's own picture
            t = self.current.themes[row]
            if id(t) not in self.covers or is_stand_in(self.covers[id(t)]):
                self._cover_arrived(self._cover_gen, id(t), art)
        self._update_buttons()

    def found_rows(self) -> list[int]:
        """Checked rows whose chart was found and is not in the library yet."""
        marked = {id(t) for t in self.checked_themes()}
        return [r for r, it in enumerate(self.items) if it and it.chosen and self.current
                and id(self.current.themes[r]) in marked and it.state not in ("na_biblioteca", "instalada")]

    def _update_header(self) -> None:
        tl = self.current
        if not tl:
            self.header.hide()  # no floating "choose an anime" line: the list on the left says it by itself
            return
        self.header.setVisible(not tl.themes)  # the list says it already; only a warning is shown here
        a = tl.anime
        e = html.escape
        ops = sum(1 for t in tl.themes if t.kind == "OP")
        eds = sum(1 for t in tl.themes if t.kind == "ED")
        self.header.setToolTip("\n".join(f"{k}: {v}" for k, v in tl.status.items()))
        failed = tl.status and all("indisponível" in v for v in tl.status.values())
        warn = (f"<br><span style='color:{color(self.theme, 'erro')}'>Nenhuma fonte respondeu agora; tente de novo "
                "em alguns minutos ou adicione a música abaixo.</span>" if failed else "")
        self.header.setText(tr("<b style='font-size:15px'>{0}</b> {1} · {2} músicas ({3} aberturas, {4} encerramentos){5}").format(e(a.title), e(a.when), len(tl.themes), ops, eds, warn))

    def set_playing(self, key: str) -> None:
        """Highlights the song the player is playing ("" = none)."""
        self.playing = key
        for row, t in enumerate(self.current.themes if self.current else []):
            on = bool(key) and play_key(t.title or t.title_native, ", ".join(t.artists[:1])) == key
            mark_row(self.table, row, on, self.theme, PLAY)

    @staticmethod
    def only_short(it) -> bool:
        """The only chart found is the TV cut, and the short one was not what was asked for."""
        from ..matching.finder import FOUND
        from ..matching.rank import is_tv_size

        c = it.chosen if it and it.state == FOUND else None
        return bool(c) and it.query.only != "tv" and is_tv_size(c.name, c.album, c.description, c.length_ms)

    def no_chart_themes(self) -> list[Theme]:
        """The marked songs with no chart (for "Gerar chart com IA")."""
        return self._to_generate(False)

    def _to_generate(self, short: bool) -> list[Theme]:
        """short: the ones that only have the TV cut too (the whole song can be made)."""
        from ..matching.finder import MISSING

        if not self.current:
            return []
        marked = {id(t) for t in self.checked_themes()}
        have = self.items if len(self.items) == len(self.current.themes) else []
        return [t for r, t in enumerate(self.current.themes) if id(t) in marked and have and have[r]
                and (have[r].state == MISSING or short and self.only_short(have[r]))]

    def checked_themes(self) -> list[Theme]:
        if not self.current:
            return []
        return [t for row, t in enumerate(self.current.themes)
                if self.table.item(row, 0) and self.table.item(row, 0).checkState() == Qt.Checked]

    def tv_size(self) -> bool:
        return self.version.currentData() == "tv"

    def any_version(self) -> bool:
        return self.version.currentData() == "both"

    def _all_marked(self) -> bool:
        n = self.table.rowCount()
        return n > 0 and all(self.table.item(r, 0).checkState() == Qt.Checked for r in range(n))

    def _mark(self, on: bool) -> None:
        for row in range(self.table.rowCount()):
            self.table.item(row, 0).setCheckState(Qt.Checked if on else Qt.Unchecked)

    def _show_add(self, on: bool) -> None:
        self.add_box.setVisible(on)
        self.add_toggle.setVisible(not on and self.current is not None)
        if on:
            self.add_title.setFocus()

    def add_manual(self) -> None:
        if not self.current or not self.add_title.text().strip():
            return
        from ..anime.sources import _split_native
        title, native = _split_native(self.add_title.text())
        artists = [a.strip() for a in self.add_artist.text().split(",") if a.strip()]
        t = Theme(self.add_kind.currentData(), 0, title, native, artists, "", "Adicionada por você",
                  self.current.anime.title)
        self.current.themes.append(t)
        row = self.table.rowCount()
        self.table.blockSignals(True)
        self.table.setRowCount(row + 1)
        self._set_row(row, t, checked=True)
        self.table.blockSignals(False)
        self.add_title.clear()
        self.add_artist.clear()
        self._update_header()
        self._update_buttons()

    # ------------------------------------------------------------ busy state (MainWindow.start_job)
    def set_busy(self, what: str, total: int = 0) -> None:
        self.busy = what
        self.bar.setVisible(False)  # the big ring under the title shows it (BusyBanner, with "n de m")
        self.cancel_btn.setVisible(bool(what))
        if what:
            self.bar.setRange(0, total)
            self.bar.setValue(0)
            self.bar.setFormat(tr_live(what))
        self._update_buttons()

    def fill(self) -> None:
        self._update_buttons()

    def _update_buttons(self) -> None:
        idle = not self.busy
        self.search_btn.setEnabled(bool(self.query.text().strip()))  # a new search stops the old one
        self.anime_list.setEnabled(True)  # a click on another season stops what was running and opens it
        has = bool(self.current and self.current.themes)
        for w in (self.version, self.mark_all, self.send_btn, self.ai_btn):  # nothing before a season
            w.setVisible(has)
        self.find_btn.setEnabled(idle)
        self.add_toggle.setVisible(self.current is not None and self.add_box.isHidden())
        if self.current is None:
            self.add_box.hide()
        k = len(self.checked_themes())
        k, ai = len(self.no_chart_themes()), len(self._to_generate(True))
        self.ai_btn.setText(tr("Gerar com IA") + (f" ({ai})" if ai else ""))  # short: the four stay on one line
        # the marked songs with a chart (installed here) and those with none (sent to Gerar Chart): both count
        n = len(self.found_rows()) + k
        self.send_btn.setEnabled(not self.busy.startswith("Instalando") and bool(n))  # also while charts are found
        self.send_btn.setText(tr("Baixar marcadas") + (f" ({n})" if n else ""))
        self.import_btn.setEnabled(idle and has)
        self.ai_btn.setEnabled(bool(ai))
        self.mark_all.setEnabled(idle and has)
        self.mark_all.setText(tr("Limpar seleção" if has and self._all_marked() else "Selecionar tudo"))
        self.add_btn.setEnabled(idle and self.current is not None and bool(self.add_title.text().strip()))
