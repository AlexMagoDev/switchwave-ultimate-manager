"""Gerar outros instrumentos: the AI makes the parts a library song is missing (bass, keys, the singer's melody as
notes, the guitar alone), laid out like Completar dificuldades. The parts are written into the song's own
notes.chart in the sections Switch Hero and Clone Hero read (see shum/generate/extra_parts.py)."""

from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (QAbstractItemView, QCheckBox, QHBoxLayout, QHeaderView, QLabel, QLineEdit,
                               QProgressBar, QPushButton, QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget)

from ..i18n import tr
from .song_cell import play_column
from .widgets import sortable

PLAY = 4  # the ▶: last in the data, shown first

# stem -> (name shown, tip). The guitar is left out: the AI chart already has it.
PARTS = [
    ("bass", "Baixo", ""),
    ("piano", "Teclado", ""),
    ("vocals", "Voz (em notas)", "A melodia de quem canta, para tocar nos botões. No jogo aparece como Ritmo."),
]
SHOWN = {"Guitar": "Guitarra", "Bass": "Baixo", "Rhythm": "Ritmo", "Co-op": "Guitarra Co-op", "Keys": "Teclado"}


class PartsTab(QWidget):
    generate = Signal(list, tuple)  # songs (library dicts), stems to make
    cancel = Signal()
    play_requested = Signal(dict)

    def __init__(self, theme: str):
        super().__init__()
        self.theme = theme
        self.songs: list[dict] = []
        self.shown: list[dict] = []
        self.marked: set[str] = set()
        note = QLabel(tr("A IA cria as notas dos instrumentos que a música ainda não tem."))
        note.setObjectName("Muted")
        note.setWordWrap(True)
        self.boxes: dict[str, QCheckBox] = {}
        inst = QHBoxLayout()
        inst.setSpacing(14)
        for stem, label, tip in PARTS:
            b = QCheckBox(tr(label))
            b.setToolTip(tr(tip) if tip else "")
            b.setChecked(stem in ("bass", "piano"))
            b.toggled.connect(self._update)
            self.boxes[stem] = b
            inst.addWidget(b)
        inst.addStretch()
        self.search = QLineEdit(placeholderText=tr("Filtrar por título ou artista…"))
        self.search.setClearButtonEnabled(True)
        self.search.textChanged.connect(self.fill)
        self.mark_all_btn = QPushButton(tr("Selecionar tudo"))
        self.mark_all_btn.clicked.connect(self._toggle_all)
        find = QHBoxLayout()
        find.addWidget(self.mark_all_btn)
        find.addWidget(self.search, 1)
        self.go_btn = QPushButton(tr("Gerar instrumentos"))
        self.go_btn.setObjectName("Primary")
        self.go_btn.setToolTip(tr("Uma música por vez; alguns minutos por instrumento"))
        self.go_btn.clicked.connect(self._go)
        self.status = QLabel("")
        self.status.setObjectName("Muted")
        self.bar = QProgressBar()
        self.bar.hide()
        self.cancel_btn = QPushButton(tr("Cancelar"))
        self.cancel_btn.hide()
        self.cancel_btn.clicked.connect(self.cancel)
        acts = QHBoxLayout()
        acts.addWidget(self.go_btn)
        acts.addWidget(self.status, 1)
        acts.addWidget(self.bar)
        acts.addWidget(self.cancel_btn)
        self.table = QTableWidget(0, 5)
        self.table.free_height = True  # the list takes the tab's height (as tall as the song card beside it)
        self.table.setHorizontalHeaderLabels(["", tr("Título"), tr("Artista"), tr("Já tem"), ""])
        sortable(self.table, lambda: [self.shown], skip=(PLAY,))
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setAlternatingRowColors(True)
        self.table.setShowGrid(False)
        self.table.verticalHeader().hide()
        self.table.verticalHeader().setDefaultSectionSize(44)  # room for the cover and the ▶
        for col, w in enumerate((36, 260, 180)):
            self.table.setColumnWidth(col, w)
        h = self.table.horizontalHeader()
        h.setSectionResizeMode(QHeaderView.Interactive)
        h.setSectionsMovable(True)  # drag a column title to change its place
        h.moveSection(PLAY, 0)
        self.table.setColumnWidth(PLAY, 96)
        from .widgets import check_column, fixed_lead

        check_column(self.table, 0, lambda: self.mark_all_btn.click())
        fixed_lead(self.table, (0, PLAY))
        h.setSectionResizeMode(3, QHeaderView.Stretch)
        self.playing = ""
        self._play = play_column(self.table, PLAY, lambda: self.shown, theme, self.play_requested.emit,
                                 lambda: self.playing)
        self.table.itemChanged.connect(self._mark_changed)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 12, 0, 0)
        lay.setSpacing(10)
        from .theme import color

        from .widgets import STEP_NUM

        def step(n: str, text: str) -> QLabel:  # the same numbered steps as "Gerar áudio com IA"
            lab = QLabel(tr("<span style='color:{0}'>{1}</span>&nbsp; {2}").format(color(theme, "accent"), STEP_NUM.format(n), tr(text)))
            lab.setStyleSheet("font-size: 17px; font-weight: 600;")
            return lab

        lay.addWidget(note)
        inst.insertWidget(0, step("1", "Escolha os instrumentos"))  # the step and its boxes on one line
        inst.insertSpacing(1, 10)
        lay.addLayout(inst)
        lay.addWidget(step("2", "Marque as músicas"))
        lay.addLayout(find)
        self.table.setMaximumHeight(16777215)
        lay.addWidget(self.table, 100)
        acts.insertWidget(0, step("3", "Gere"))  # the step and its button on one line
        acts.insertSpacing(1, 10)
        lay.addLayout(acts)
        lay.addStretch(1)  # (only what the list does not take: below, never between the steps)
        self._update()

    def which(self) -> tuple[str, ...]:
        return tuple(s for s, b in self.boxes.items() if b.isChecked())

    def set_songs(self, songs: list[dict]) -> None:
        # only .chart songs with a guitar part and the whole song in one audio file can get new parts
        self.songs = [s for s in songs if s.get("instruments", {}).get("Guitar")]
        self.fill()

    def fill(self) -> None:
        text = self.search.text().strip().lower()
        self.shown = [s for s in self.songs if not text
                      or text in f"{s.get('name', '')} {s.get('artist', '')}".lower()]
        self.table.blockSignals(True)
        self.table.setRowCount(0)  # no old ▶ stays on another song
        self.table.setRowCount(len(self.shown))
        for row, s in enumerate(self.shown):
            chk = QTableWidgetItem()
            chk.setFlags(Qt.ItemIsUserCheckable | Qt.ItemIsEnabled | Qt.ItemIsSelectable)
            chk.setCheckState(Qt.Checked if s["folder"] in self.marked else Qt.Unchecked)
            self.table.setItem(row, 0, chk)
            have = ", ".join(tr(SHOWN.get(i, i)) for i in s.get("instruments", {}))
            for col, v in enumerate((s.get("name") or s.get("folder_name", ""), s.get("artist", ""), have), 1):
                it = QTableWidgetItem(v)
                it.setToolTip(v)
                self.table.setItem(row, col, it)
        self.table.blockSignals(False)
        self._play()
        self._update()

    def set_playing(self, key: str) -> None:
        self.playing = key
        self._play.set_playing(key)

    def _mark_changed(self, it: QTableWidgetItem) -> None:
        if it.column() != 0 or it.row() >= len(self.shown):
            return
        f = self.shown[it.row()]["folder"]
        if it.checkState() == Qt.Checked:
            self.marked.add(f)
        else:
            self.marked.discard(f)
        self._update()

    def _toggle_all(self) -> None:
        folders = {s["folder"] for s in self.shown}
        if folders <= self.marked:
            self.marked -= folders
        else:
            self.marked |= folders
        self.fill()

    def _update(self) -> None:
        n = len([s for s in self.songs if s["folder"] in self.marked])
        busy = self.cancel_btn.isVisible()
        self.go_btn.setEnabled(bool(n and self.which()) and not busy)
        self.go_btn.setText(tr("Gerar instrumentos") + (f" ({n})" if n else ""))
        shown = {s["folder"] for s in self.shown}
        self.mark_all_btn.setText(tr("Limpar seleção" if shown and shown <= self.marked else "Selecionar tudo"))

    def _go(self) -> None:
        songs = [s for s in self.songs if s["folder"] in self.marked]
        if songs and self.which():
            self.generate.emit(songs, self.which())

    def set_busy(self, what: str, total: int = 0) -> None:
        self.busy = what
        self.bar.hide()  # the progress and Cancelar are in the Central's bar below (no second one here)
        self.bar.setRange(0, 0)
        self.cancel_btn.hide()
        self.status.setText(what)
        self._update()
