"""'Letras Sincronizadas': find synced lyrics (LRCLIB) or import a .lrc from the PC and write them into the
chart. Laid out like Vídeos: 1 choose the songs (tick boxes), 2 the writing, 3 download. Heavy work runs in a
background job (MainWindow.start_job)."""

from __future__ import annotations

from ..i18n import tr, tr_live

import html

from PySide6.QtCore import QItemSelectionModel, Qt
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (
    QAbstractItemView, QComboBox, QFileDialog, QHBoxLayout, QHeaderView, QLabel, QLineEdit, QMenu, QProgressBar,
    QPushButton, QSplitter, QTableWidget, QTableWidgetItem, QTextBrowser, QVBoxLayout, QWidget,
)

from ..matching.normalize import fold, found_in
from .design import icon, tc
from .theme import color
from .widgets import ChipBar, FlowLayout, sortable, tick_item

COLUMNS = ("Título", "Artista", "Chart", "Letra atual", "Situação", "")
CHECK = 5  # the ticks: last in the data, shown first
FILTERS = [("Sem letra", "none"), ("Com letra", "has"), ("Com erro", "error"), ("Todas", "all")]
MODES = [("Romaji / pinyin (o que o jogo consegue mostrar)", "game"),
         ("Escrita original (kanji e kana aparecem como '?' no jogo)", "original")]


class LyricsPage(QWidget):
    def __init__(self, theme: str):
        super().__init__()
        self.theme = theme
        self.songs: list[dict] = []
        self.rows: list[dict] = []
        self.marked: set[str] = set()  # folders ticked in the first column
        self.messages: dict[str, str] = {}  # folder -> last result
        self.previews: dict[str, list[str]] = {}  # folder -> first lines written
        self.busy = ""
        self._filling = False

        title = QLabel(tr("Letras Sincronizadas"))
        title.setObjectName("PageTitle")
        note = QLabel(tr("Baixa a letra para ela aparecer no jogo durante a música. Só entra quando combina com a música."))
        note.setObjectName("Muted")
        note.setWordWrap(True)

        from .widgets import STEP_NUM

        def step(n: str, text: str) -> QLabel:  # numbered like Vídeos and Importar playlist
            lab = QLabel(tr("<span style='color:{0}'>{1}</span>&nbsp; {2}").format(color(theme, 'accent'), STEP_NUM.format(n), tr_live(text)))
            lab.setObjectName("SectionTitle")
            lab.setStyleSheet("font-size: 18px;")
            return lab

        # 1 the songs
        self.filter = QComboBox()
        for label, code in FILTERS:
            self.filter.addItem(tr_live(label), code)
        self.search = QLineEdit(placeholderText=tr("Buscar em todas: título, artista ou anime…"))
        self.search.setClearButtonEnabled(True)
        self.search.setMinimumWidth(220)
        self.filter.currentIndexChanged.connect(self.fill)
        self.search.textChanged.connect(self.fill)
        self.search.textChanged.connect(lambda _: self.table.scrollToTop())  # a new search: from the top
        self.categories = ChipBar(self.filter)
        self.categories.buttons[2].setToolTip(tr("Músicas em que a última tentativa nesta sessão falhou"))
        head1 = QHBoxLayout()  # number, title and its choices on one line
        head1.addWidget(step("1", "Escolha as músicas"))
        head1.addSpacing(12)
        head1.addWidget(self.categories)
        head1.addStretch(1)

        # 2 the writing
        self.mode = QComboBox()
        for label, code in MODES:
            self.mode.addItem(tr(label), code)
        self.writing = ChipBar(self.mode, ["Nosso alfabeto (recomendado)", "Escrita original"])
        self.writing.buttons[0].setToolTip(tr("Japonês e chinês escritos com as nossas letras (romaji, pinyin): o jogo mostra"))
        self.writing.buttons[1].setToolTip(tr("Como no original: o jogo mostra '?' no lugar de kanji e kana"))

        # 3 the actions
        self.mark_all_btn = QPushButton(tr("Selecionar tudo"))
        self.mark_all_btn.clicked.connect(lambda: self._mark_all(not self._all_marked()))
        self.all_missing_btn = QPushButton(tr("Baixar todas sem letra"))
        self.all_missing_btn.setIcon(icon("download", tc(theme, "text"), 16))
        self.find_btn = QPushButton(tr("Baixar letra das selecionadas"))
        self.find_btn.setObjectName("Primary")
        self.find_btn.setIcon(icon("mic-vocal", "#FFFFFF", 16))
        self.del_btn = QPushButton(tr("Excluir letras"))
        self.del_btn.setIcon(icon("trash-2", tc(theme, "text"), 16))
        self.del_btn.setToolTip(tr("Tira a letra das músicas selecionadas. Fica um backup no Histórico."))
        self.file_btn = QPushButton(tr("Importar arquivo .lrc…"))
        self.file_btn.setToolTip(tr("Um arquivo LRC com tempos ([mm:ss.xx] texto) para a música selecionada.\n"
                                 "Os tempos precisam ser os da mesma gravação do chart."))
        self.more_btn = QPushButton(tr("Mais ações"))
        more = QMenu(self.more_btn)
        more.addAction(icon("file-text", tc(theme, "text"), 16), tr("Importar arquivo .lrc…"), self.file_btn.click)
        self.more_btn.setMenu(more)
        self.file_btn.hide()  # (importing a .lrc file was taken out: nobody used it)
        self.more_btn.hide()
        self.cancel_btn = QPushButton(tr("Cancelar"))
        self.cancel_btn.hide()
        self.bar = QProgressBar()
        self.bar.hide()
        self.status = QLabel("")
        self.status.setObjectName("Muted")
        acts = QHBoxLayout()  # number, title and the buttons side by side, never wrapped
        acts.addWidget(step("3", "Baixe as letras"))
        acts.addSpacing(12)
        self.all_missing_btn.setParent(self)
        self.all_missing_btn.hide()  # not used: tick the songs and "Baixar letras"
        for b in (self.mark_all_btn, self.find_btn, self.del_btn):
            acts.addWidget(b)
        acts.addStretch()
        acts.addWidget(self.status)
        acts.addWidget(self.bar)
        acts.addWidget(self.cancel_btn)

        self.table = QTableWidget(0, len(COLUMNS))
        sortable(self.table, lambda: [self.rows])
        self.table.setHorizontalHeaderLabels([tr_live(c) for c in COLUMNS])
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.ExtendedSelection)
        self.table.setAlternatingRowColors(True)
        self.table.setShowGrid(False)
        self.table.setWordWrap(True)  # a long title: two lines in the row, never wider
        self.table.verticalHeader().hide()
        self.table.verticalHeader().setDefaultSectionSize(44)
        self.table.itemChanged.connect(self._item_changed)
        h = self.table.horizontalHeader()
        h.setSectionResizeMode(QHeaderView.Interactive)
        for col, w in enumerate((280, 180, 90, 120)):
            self.table.setColumnWidth(col, w)
        from .widgets import FitColumns, check_column

        check_column(self.table, CHECK, lambda: self.mark_all_btn.click())

        # Título, Artista and Situação share the width: no sideways bar on any screen (narrow: Chart hides first)
        self._fit = FitColumns(self.table, {0: 3, 1: 2, 4: 2}, minimum=80, drop=(2,))
        self.table.itemSelectionChanged.connect(self._show_details)
        self.details = QTextBrowser()
        split = QSplitter()
        split.setChildrenCollapsible(False)
        self.details.setMinimumWidth(320)
        self.details.hide()  # details only with a selection
        split.addWidget(self.table)
        split.addWidget(self.details)
        split.setStretchFactor(0, 3)
        split.setStretchFactor(1, 2)
        split.setSizes([780, 500])

        lay = QVBoxLayout(self)
        lay.setContentsMargins(40, 14, 40, 8)
        lay.setSpacing(10)
        lay.addWidget(title)
        lay.addWidget(note)
        lay.addLayout(head1)
        head2 = QHBoxLayout()
        head2.addWidget(step("2", "Letras em japonês ou chinês"))
        head2.addSpacing(12)
        head2.addWidget(self.writing)
        head2.addStretch(1)
        lay.addLayout(head2)
        lay.addLayout(acts)
        lay.addWidget(self.search)  # the filter right on top of the list it filters
        lay.addWidget(split, 1)
        lay.addSpacing(3 * self.table.verticalHeader().defaultSectionSize())  # three songs shorter (the list, the text)
        self._update_buttons()

    def chosen_mode(self) -> str:
        return self.mode.currentData()

    def set_songs(self, songs: list[dict]) -> None:
        self.songs = songs
        have = {s["folder"] for s in songs}
        self.marked &= have
        self.fill()

    def missing(self) -> list[dict]:
        """Every library song without lyrics (the "Baixar todas sem letra" button)."""
        return [s for s in self.songs if not s.get("lyric_count")]

    def fill(self) -> None:
        code = self.filter.currentData()
        words = fold(self.search.text()).split()
        keep = []
        failed = {f for f, m in self.messages.items()  # no lyrics found, or writing failed: "Com erro"
                  if m.startswith(("Letra falhou", "Desculpe", "Letra não adicionada"))}
        has_n = sum(1 for s in self.songs if s.get("lyric_count"))
        self.categories.set_counts({"none": len(self.songs) - has_n, "has": has_n,
                                    "error": sum(1 for s in self.songs if s["folder"] in failed),
                                    "all": len(self.songs)})
        self.categories.setEnabled(not words)  # searching by name: in every song, the chips do not count
        for s in self.songs:
            has = bool(s.get("lyric_count"))
            if not words and ((code == "none" and has) or (code == "has" and not has)  # a name typed: every song
                              or (code == "error" and s["folder"] not in failed)):
                continue
            hay = fold(" ".join((s["name"], s["artist"], s.get("original_name", ""), s.get("original_artist", ""),
                                 s.get("_anime_search", ""))))
            if not words or found_in(self.search.text(), hay):
                keep.append(s)
        if words:  # the closest first: exactly as typed, then as a whole word, then starting with it
            from ..matching.normalize import closeness

            keep.sort(key=lambda s: closeness(self.search.text(), (s["name"] or s["folder_name"], s["artist"],
                                                                     s.get("_anime_search", ""))))
        selected = {r["folder"] for r in self._highlighted()}
        self.rows = keep
        self._filling = True
        try:
            self.table.setRowCount(len(keep))
            ok = QColor(color(self.theme, "ok"))
            for row, s in enumerate(keep):
                msg = self.messages.get(s["folder"], "")
                vals = [s["name"] or s["folder_name"], s["artist"],
                        {"mid": "notes.mid", "chart": "notes.chart"}.get(s.get("chart_type", ""), ""),
                        f"✓ {s['lyric_count']} sílabas" if s.get("lyric_count") else "—", msg or "Sem letra"
                        if not s.get("lyric_count") else msg]
                self.table.setItem(row, CHECK, tick_item(s["folder"] in self.marked))
                for col, v in enumerate(vals):
                    it = QTableWidgetItem(v)
                    if col in (2, 3):
                        it.setTextAlignment(Qt.AlignLeft | Qt.AlignVCenter)
                    if col == 3 and s.get("lyric_count"):
                        it.setForeground(ok)
                    if col == 4 and msg:
                        c = ("ok" if msg.startswith(("Letra adicionada", "Simulação")) else
                             "erro" if msg.startswith("Letra falhou") else "aviso")
                        it.setText(tr_live(msg))
                        it.setForeground(QColor(color(self.theme, c)))
                        it.setToolTip(msg)
                    elif col == 4:
                        it.setForeground(QColor(color(self.theme, "muted")))
                    self.table.setItem(row, col, it)
                    if s["folder"] in selected:
                        self.table.selectionModel().select(self.table.model().index(row, 0), QItemSelectionModel.Select | QItemSelectionModel.Rows)  # added: all stay lit
        finally:
            self._filling = False
        self.status.setText("")  # the count is on the filter chips and on "Baixar marcadas (n)": not a third time
        self._show_details()

    # ------------------------------------------------------------ marks

    def _item_changed(self, it) -> None:
        if self._filling or it.column() != CHECK or it.row() >= len(self.rows):
            return
        f = self.rows[it.row()]["folder"]
        (self.marked.add if it.checkState() == Qt.Checked else self.marked.discard)(f)
        self._update_buttons()

    def _all_marked(self) -> bool:
        return bool(self.rows) and all(s["folder"] in self.marked for s in self.rows)

    def _mark_all(self, on: bool) -> None:
        for s in self.rows:
            (self.marked.add if on else self.marked.discard)(s["folder"])
        self.fill()

    def mark_folders(self, folders, show: str = "none") -> int:
        """Ticks only these songs (the Biblioteca's bulk "Adicionar letras"), shown and highlighted."""
        self.search.clear()
        self.filter.setCurrentIndex(max(0, self.filter.findData(show)))
        have = {s["folder"] for s in self.songs}
        self.marked = {f for f in folders if f in have}
        self.fill()
        from .widgets import show_marked

        show_marked(self.table, self.rows, self.marked)
        return len(self.marked)

    def _highlighted(self) -> list[dict]:
        rows = sorted({i.row() for i in self.table.selectionModel().selectedRows()}) if self.table.selectionModel() else []
        return [self.rows[r] for r in rows if r < len(self.rows)]

    def selected(self) -> list[dict]:
        """The ticked songs; with none ticked, the highlighted rows."""
        if self.marked:
            return [s for s in self.songs if s["folder"] in self.marked]
        return self._highlighted()

    # ------------------------------------------------------------ view

    def set_busy(self, what: str, total: int = 0) -> None:
        self.busy = what
        self.bar.hide()  # lyrics come back almost at once: no bar, no time left, no Cancelar here
        self.cancel_btn.hide()
        if what:
            self.bar.setRange(0, total)
            self.bar.setValue(0)
            self.bar.setFormat(f"{tr_live(what)} {tr('%v de %m')}" if total else tr_live(what))
        self._update_buttons()

    def _update_buttons(self) -> None:
        idle = not self.busy
        sel = self.selected()
        n = len(sel)
        self.find_btn.setEnabled(idle and bool(sel))
        self.find_btn.setText(tr("Baixar letra das selecionadas") + (f" ({n})" if n else ""))
        have = sum(1 for s in sel if s.get("lyric_count"))
        self.del_btn.setEnabled(idle)  # always looks normal; with nothing to remove it says so
        self.del_btn.setText(tr("Excluir letras") + (f" ({have})" if have else ""))
        miss = len(self.missing())
        self.all_missing_btn.setEnabled(idle and miss > 0)
        self.all_missing_btn.setText(tr("Baixar todas sem letra") + (f" ({miss})" if miss else ""))
        self.file_btn.setEnabled(idle and len(self._highlighted() or sel) == 1)
        on = self._all_marked()
        self.mark_all_btn.setText(tr("Limpar seleção" if on else "Selecionar tudo"))

    def _show_details(self) -> None:
        self._update_buttons()
        sel = self._highlighted() or self.selected()
        e = html.escape
        muted = color(self.theme, "muted")
        self.details.setVisible(bool(sel))
        if not sel:
            self.details.setHtml(tr("<p style='color:{0}'>Selecione uma ou mais músicas.</p>").format(muted))
            return
        if len(sel) > 1:
            n = sum(1 for s in sel if not s.get("lyric_count"))
            self.details.setHtml(f"<h3>{len(sel)} músicas selecionadas</h3><p>{n} sem letra.</p>")
            return
        s = sel[0]
        rows = [("Artista", s["artist"]), ("Título original", s.get("original_name", "")),
                ("Letra atual", f"{s['lyric_count']} sílabas" if s.get("lyric_count") else "nenhuma"),
                ("Origem da letra", (s.get("ini_values") or {}).get("shum_lyrics_source", "")),
                ("Último resultado", self.messages.get(s["folder"], ""))]
        table = "".join(f"<tr><td style='color:{muted};padding-right:10px'>{tr_live(k)}</td><td>{e(str(v))}</td></tr>"
                        for k, v in rows if v)
        prev = self.previews.get(s["folder"])
        extra = (tr("<h3>Começo da letra gravada</h3><p>") + "<br>".join(e(x) for x in prev) + "</p>") if prev else ""
        self.details.setHtml(f"<h2 style='margin-bottom:2px'>{e(s['name'] or s['folder_name'])}</h2>"
                             f"<table>{table}</table>{extra}")

    def choose_file(self) -> str:
        path, _ = QFileDialog.getOpenFileName(self, tr("Escolha o arquivo de letra"), "", "Letras (*.lrc *.txt);;Todos (*)")
        return path
