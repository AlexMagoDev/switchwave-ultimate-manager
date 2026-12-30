"""'Central de vídeos': find, download, sync and compress background videos; compress
existing ones. Heavy work runs in a background job (MainWindow.start_job)."""

from __future__ import annotations

from ..i18n import tr, tr_live

import os

import html
from pathlib import Path

from PySide6.QtCore import QItemSelectionModel, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QPixmap
from PySide6.QtWidgets import (
    QAbstractItemView, QCheckBox, QSizePolicy, QComboBox, QFileDialog, QHBoxLayout, QHeaderView, QLabel, QLineEdit, QListWidget,
    QListWidgetItem, QMenu, QProgressBar, QPushButton, QSpinBox, QSplitter, QTableWidget, QTableWidgetItem, QTextBrowser, QVBoxLayout,
    QWidget,
)

from ..core.paths import format_size
from ..matching.normalize import fold, found_in
from ..media.ffmpeg import probe
from ..media.encode import DEFAULT_PRESET, PRESETS, estimate_bytes, preset
from ..media.video_search import KINDS
from .design import icon, tc
from .song_card import PANEL_W
from .song_cell import SongCell, mark_row, play_key
from .theme import color
from .widgets import ChipBar, FlowLayout, sortable, tick_item, toggle_section
from .yt_preview import YoutubePreview

COLUMNS = ("Título", "Artista", "Duração", "Vídeo atual", "Qualidade", "Situação", "", "")
CHECK = 7  # the ticks: after ▶ in the data, shown first
PLAY = 6  # the play button: last in the data, shown first (the other column numbers stay as they were)
STATE = 5  # the "Situação" column


def quality_label(height: int) -> str:
    """The quality of a video by its height, in the names of the program's presets."""
    if not height:
        return ""
    for top, name in ((360, "360p Baixa"), (480, "480p Média"), (720, "720p Alta")):
        if height <= top + 8:  # (e.g. 368 or 486 lines are still that size)
            return name
    return tr("{0}p (acima de 720p)").format(height)
FILTERS = [("Sem vídeo", "none"), ("Vídeo grande ou com nome errado", "fix"), ("Com vídeo", "has"), ("Todas", "all")]


def video_state(s: dict, large_bytes: int) -> tuple[str, str]:
    codes = {i["code"] for i in s.get("issues") or []}
    if not s.get("video_file"):
        return "none", "Sem vídeo"
    if "VIDEO_NOME" in codes or s["video_file"].lower() != "video.webm":
        return "fix", "Nome errado (o jogo só lê video.webm)"
    if s.get("video_size", 0) > large_bytes:
        return "fix", "Grande: comprimir"
    return "has", "OK"


class VideosPage(QWidget):
    _height_got = Signal(str, object, int)  # video path, size, picture height (from a background thread)
    folder_requested = Signal()  # choose another folder of songs for this page
    folder_reset = Signal()  # back to the library
    link_chosen = Signal(str)  # a YouTube link pasted by the user, for the selected song
    search_wanted = Signal(str)  # a song clicked whose videos were not looked up yet: look them up now
    play_requested = Signal(dict)  # the play button beside a song: the player plays it

    def __init__(self, theme: str):
        super().__init__()
        self.theme = theme
        self.playing = ""
        self.songs: list[dict] = []
        self.rows: list[dict] = []
        self.large_bytes = 20 * 1024 * 1024
        self.candidates: dict[str, list] = {}  # folder -> VideoCandidate list
        self.messages: dict[str, str] = {}  # folder -> last result
        self._formats: dict = {}  # (video path, size) -> "VP8 · 854×480 · 30 fps"
        self._heights: dict = {}  # (video path, size) -> lines of the picture (0 = unknown), read in the background
        self._height_got.connect(self._height_arrived)
        self._covers: dict[str, QPixmap | None] = {}
        self.marked: set[str] = set()  # folders ticked in the first column
        self.busy = ""

        title = QLabel(tr("Vídeos e Compressão"))
        title.setObjectName("PageTitle")
        self.folder_label = QLabel("")
        self.folder_label.setObjectName("Muted")
        self.folder_btn = QPushButton(tr("Escolher pasta…"))
        self.folder_btn.setToolTip(tr("Ler e gravar vídeos em outra pasta de músicas (a biblioteca não muda)"))
        self.folder_btn.clicked.connect(self.folder_requested)
        self.folder_reset_btn = QPushButton(tr("Usar a biblioteca"))
        self.folder_reset_btn.clicked.connect(self.folder_reset)
        self.folder_reset_btn.hide()
        folder_row = QHBoxLayout()
        folder_row.addWidget(QLabel(tr("Pasta:")))
        folder_row.addWidget(self.folder_btn)
        folder_row.addWidget(self.folder_reset_btn)
        folder_row.addWidget(self.folder_label, 1)
        self.folder_label.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)  # a long path never pushes over the title
        self.preset = QComboBox()
        for p in PRESETS:
            self.preset.addItem(tr_live(p.label), p.id)
        self.preset.addItem(tr("Personalizado…"), "custom")
        self.preset.setCurrentIndex(self.preset.findData(DEFAULT_PRESET))
        self.custom_h = QSpinBox(minimum=144, maximum=1080, singleStep=24, value=480, suffix="p")
        self.custom_k = QSpinBox(minimum=100, maximum=3000, singleStep=50, value=500, suffix=" kbps")
        self.custom_f = QSpinBox(minimum=10, maximum=30, value=30, suffix=" fps")
        self.custom_box = QWidget()
        cb = QHBoxLayout(self.custom_box)
        cb.setContentsMargins(0, 0, 0, 0)
        for w in (self.custom_h, self.custom_k, self.custom_f):
            cb.addWidget(w)
        self.custom_k.hide()  # only the height is chosen: bitrate and fps follow it (the usual for that height)
        self.custom_f.hide()
        self.custom_note = QLabel()
        self.custom_note.setObjectName("Muted")
        cb.addWidget(self.custom_note)
        self.custom_box.setToolTip(tr("Escolha só a altura (ex.: 240p, 480p, 1080p). O bitrate e os 30 fps são os comuns "
                                   "para ela.\nAcima de 720p pode travar no Switch; no Clone Hero funciona.\n"
                                   "Vídeos menores nunca são ampliados."))
        self.max_mb = QSpinBox(minimum=0, maximum=500, value=0, suffix=" MB")
        self.max_mb.setSpecialValueText(tr("sem limite"))
        self.max_mb.setToolTip(tr("Tamanho máximo de cada vídeo. Músicas longas recebem um bitrate menor para caber."))
        self.two_pass = QCheckBox(tr("Duas passagens"))
        self.two_pass.setToolTip(tr("Analisa o vídeo antes de comprimir: qualidade um pouco melhor no mesmo tamanho, "
                                 "leva o dobro do tempo."))
        self.trim = QCheckBox(tr("Cortar o que a música não mostra"))
        self.trim.setChecked(True)
        self.trim.setToolTip(tr("Depois de sincronizar, remove o começo e o fim do vídeo que ficam fora da música."))
        for w in (self.preset, self.custom_h, self.custom_k, self.custom_f, self.max_mb):
            sig = w.currentIndexChanged if isinstance(w, QComboBox) else w.valueChanged
            sig.connect(self._preset_changed)
        self.two_pass.toggled.connect(self._preset_changed)
        self.filter = QComboBox()
        for label, code in FILTERS:
            self.filter.addItem(tr_live(label), code)
        self.search = QLineEdit(placeholderText=tr("Buscar em todas: título, artista ou anime…"))
        self.search.setClearButtonEnabled(True)
        self.filter.currentIndexChanged.connect(self.fill)
        self.search.textChanged.connect(self.fill)
        self.search.textChanged.connect(lambda _: self.table.scrollToTop())  # a new search: from the top
        self.kind = QComboBox()
        for code, label in KINDS.items():
            self.kind.addItem(tr(label), code)
        self.kind.setToolTip(tr("Para anime: videoclipe, abertura/encerramento (sem créditos) ou outro vídeo de fundo.\n"
                             "Vídeo bem mais curto que a música (TV Size em uma versão Full) nunca é aplicado sozinho."))
        self.categories = ChipBar(self.filter, ["Sem vídeo", "Vídeos grandes", "Com vídeo", "Todas"])
        self.categories.hide_chip(3)  # three chips; "Todas" stays only for the program's own use
        self.categories.setToolTip(tr("Vídeo grande: acima do tamanho escolhido em Configurações"))
        self.quality = ChipBar(self.preset, [p.label.split(" (")[0].replace(" · ", " ") for p in PRESETS]
                               + [tr("Personalizado")])
        for b, p in zip(self.quality.buttons, PRESETS):  # the same chips as the rest of the program: the chosen one filled
            b.setToolTip(f"{p.kbps} kbps" + (tr(" (pode travar no console)") if p.height > 720 else ""))
        self.quality.setToolTip(tr("Qualidade da conversão (VP8 sem som). 720p é o limite seguro no console."))
        self.categories.keep = self.quality.keep = True  # always the chips, never the old list in their place
        self.advanced = QWidget()
        adv = QHBoxLayout(self.advanced)
        adv.setContentsMargins(0, 0, 0, 0)
        adv.addWidget(QLabel(tr("Tipo de vídeo:")))
        adv.addWidget(self.kind)
        adv.addWidget(QLabel(tr("Limite por vídeo:")))
        adv.addWidget(self.max_mb)
        adv.addWidget(self.trim)
        adv.addStretch()
        self.adv_btn = toggle_section("Opções avançadas", self.advanced,
                                      "Tipo de vídeo (anime), limite de tamanho, duas passagens e corte")
        self.estimate = QLabel("")  # how much the ticked songs' videos will take, with this quality (a fact, not a button)
        self.estimate.setObjectName("Muted")
        self.estimate.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)  # never pushes the row wider
        self.estimate.setToolTip(tr("Média estimada pelo tamanho que cada vídeo fica nesta qualidade (duração da música)."))
        self.search.setMaximumWidth(320)
        self.mark_all_btn = QPushButton(tr("Selecionar tudo"))
        self.mark_all_btn.clicked.connect(lambda: self._mark_all(not self._all_marked()))  # one button: both ways
        self.unmark_btn = QPushButton(tr("Desmarcar todas"))
        self.unmark_btn.clicked.connect(lambda: self._mark_all(False))

        self.find_btn = QPushButton(tr("Procurar vídeo"))
        self.auto_btn = QPushButton(tr("Baixar marcadas"))
        self.auto_btn.setObjectName("Primary")
        self.auto_btn.setToolTip(tr("Para cada música selecionada: procura, baixa o melhor vídeo, sincroniza, comprime e "
                                 "grava. Só aplica quando o vídeo é claramente o certo; os outros ficam para você ver."))
        self.all_missing_btn = QPushButton(tr("Baixar os sem vídeo"))
        self.all_missing_btn.setToolTip(tr("Seleciona todas as músicas sem vídeo e roda o Automático nelas (dá para cancelar)."))
        self.all_missing_btn.clicked.connect(self.run_all_missing)
        self.compress_btn = QPushButton(tr("Comprimir as selecionadas"))
        self.file_btn = QPushButton(tr("Usar arquivo do PC…"))
        self.samples_btn = QPushButton(tr("Amostras 360p/480p/720p"))
        self.samples_btn.setToolTip(tr("Cria cópias da música selecionada com o vídeo em 360p, 480p e 720p, para você\n"
                                    "comparar no console antes de processar a biblioteca. Usa o vídeo atual ou, se não\n"
                                    "houver, o vídeo escolhido na lista. Apague-as depois restaurando no Histórico."))
        self.cancel_btn = QPushButton(tr("Cancelar"))
        self.cancel_btn.hide()
        self.bar = QProgressBar()
        self.bar.hide()
        self.status = QLabel("")
        self.status.setObjectName("Muted")
        # Less used actions grouped (§24), so the row fits narrow windows; the buttons keep their logic.
        self.open_btn = QPushButton(tr("Abrir pasta do chart"))
        self.open_btn.setIcon(icon("folder-open", tc(theme, "text"), 16))
        self.open_btn.clicked.connect(self._open_folder)
        self.more_btn = QPushButton(tr("Mais ações"))
        more = QMenu(self.more_btn)
        for b in (self.open_btn, self.file_btn, self.samples_btn):
            act = more.addAction(b.text())
            act.setToolTip(b.toolTip())
            act.triggered.connect(b.click)
            more.aboutToShow.connect(lambda a=act, b=b: a.setEnabled(b.isEnabled()))
        more.setToolTipsVisible(True)
        self.more_btn.setMenu(more)
        # gone: "Mais ações" (the card has "Abrir pasta"; the samples were never used),
        # "Baixar os sem vídeo" and "Duas passagens" (every video is made in two passes now)
        for b in (self.open_btn, self.more_btn, self.samples_btn, self.all_missing_btn, self.two_pass):
            b.setParent(self)
            b.hide()
        acts = QHBoxLayout()  # side by side, never wrapped
        for b in (self.unmark_btn, self.compress_btn):  # their job is in the 2-in-1 buttons now
            b.setParent(self)
            b.hide()
        for b in (self.mark_all_btn, self.auto_btn):
            acts.addWidget(b)
        acts.addWidget(self.status)
        acts.addStretch()
        self.busy_row = QHBoxLayout()  # while it works: its own line, so the buttons above keep their room
        self.busy_text = QLabel("")  # what it is doing now and how far (a moving bar shows no text)
        self.busy_text.setObjectName("Muted")
        self.busy_text.hide()
        self.busy_row.addWidget(self.busy_text)
        self.busy_row.addWidget(self.bar, 1)  # the time left goes after it, before Cancelar (MainWindow adds it)
        self.busy_row.addWidget(self.cancel_btn)

        self.table = QTableWidget(0, len(COLUMNS))
        self._icons_shown: set[int] = set()
        self.table.verticalScrollBar().valueChanged.connect(self._show_icons)
        sortable(self.table, lambda: [self.rows], skip=(PLAY,))
        self.table.setHorizontalHeaderLabels([tr_live(c) for c in COLUMNS])
        self.table.horizontalHeader().moveSection(PLAY, 0)  # like the other lists: play, then the song
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.ExtendedSelection)
        self.table.setAlternatingRowColors(True)
        self.table.setShowGrid(False)
        self.table.setWordWrap(True)  # a long title: two lines in the row, never wider
        self.table.verticalHeader().hide()
        self.table.verticalHeader().setDefaultSectionSize(44)
        from PySide6.QtCore import QSize

        self.table.setIconSize(QSize(34, 34))
        self.table.itemChanged.connect(self._item_changed)
        h = self.table.horizontalHeader()
        h.setSectionResizeMode(QHeaderView.Interactive)
        for col, w in enumerate((260, 180, 76, 110, 110)):
            self.table.setColumnWidth(col, w)
        self.table.setColumnWidth(PLAY, 52)
        from .widgets import fixed_lead

        fixed_lead(self.table, (PLAY,))  # the ▶ before the title: never resized
        self.table.setColumnWidth(STATE, 140)
        from .widgets import FitColumns, check_column

        check_column(self.table, CHECK, lambda: self.mark_all_btn.click())
        # Título, Artista and Situação share the width: no sideways bar on any screen (narrow: Duração hides first)
        self._fit = FitColumns(self.table, {0: 3, 1: 2, STATE: 2}, minimum=80, drop=(2, 4))
        self.table.itemSelectionChanged.connect(self._show_details)

        self.details = QTextBrowser()
        self.cands = QListWidget()
        self.use_btn = QPushButton(tr("Baixar e aplicar este vídeo"))
        self.use_btn.setObjectName("Primary")
        # the right column scrolls up and down as a whole (never sideways): the card, the videos found and the
        # preview keep their full size, nothing is squeezed under something else
        from PySide6.QtWidgets import QFrame, QScrollArea

        # on top, what scrolls (card, videos found, the preview's picture); fixed under it, always whole, the buttons
        self.right = right = QWidget()
        col = QVBoxLayout(right)
        col.setContentsMargins(0, 0, 0, 0)
        col.setSpacing(8)
        self._scroll = scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        scroll.setStyleSheet("QScrollArea, QScrollArea > QWidget > QWidget { background: transparent; }")
        inner = QWidget()
        scroll.setWidget(inner)
        col.addWidget(scroll, 1)
        rl = QVBoxLayout(inner)
        rl.setContentsMargins(0, 0, 0, 0)
        rl.setSpacing(8)
        rl.addWidget(self.details, 3)
        self.find_btn.setIcon(icon("search", tc(theme, "text"), 16))
        self.find_btn.setParent(self)  # the search starts by itself when a song is clicked
        self.find_btn.hide()
        self._searched: set[str] = set()
        self._linked: dict[str, object] = {}  # folder -> the video of the link the user pasted
        self.replacing: set[str] = set()  # songs with a video whose "Vídeo instalado" was clicked to change it
        self.cands_label = QLabel(tr("Vídeos encontrados (melhores primeiro):"))
        self.cands_label.setStyleSheet("font-size: 17px; font-weight: 600;")  # seen at once, as a section title
        self.cands_label.setWordWrap(True)
        rl.addWidget(self.cands_label)
        self.cands.setMaximumHeight(16777215)  # set to whole rows when filled
        self.cands.setTextElideMode(Qt.ElideRight)  # never a sideways scroll
        self.cands.setSpacing(3)  # two lines per video and a little air between them
        self.cands.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.cands.setWordWrap(False)
        rl.addWidget(self.cands)
        self.preview = YoutubePreview(video=True)
        self.preview.row.insertWidget(2, self.file_btn)  # beside "Abrir no YouTube", bottom right
        # the narrow panel: "Ver prévia" on its own line, "Abrir no YouTube" and the PC file under it on the right
        self.preview.row.removeWidget(self.preview.play_btn)
        self.preview.lay.insertWidget(0, self.preview.play_btn)
        self.preview.row.insertStretch(0, 1)
        self.file_btn.setText(tr("Arquivo do PC…"))
        rl.addStretch(1)  # (the preview's picture goes right above this, inside what scrolls)
        self.preview.place_screen = lambda w: rl.insertWidget(rl.indexOf(self.cands) + 1, w)
        col.addWidget(self.preview)
        browse = QPushButton(tr("Ver no navegador"))
        browse.clicked.connect(self._open_in_browser)
        self.browse_btn = browse
        browse.setParent(self)  # "Abrir no YouTube" (under the list) already does it: no second button on the same line
        browse.hide()
        self.use_btn.setText(tr("Baixar e aplicar"))
        self.use_btn.setToolTip(tr("Baixa o vídeo marcado acima, sincroniza com a música e grava na pasta dela"))
        self.link = QLineEdit()
        self.link.setPlaceholderText(tr("Ou cole o link do YouTube"))  # short: it fits whole in the field
        self.link_btn = QPushButton(tr("Usar link"))
        self.link_btn.clicked.connect(self._use_link)
        self.link.returnPressed.connect(self._use_link)
        link_row = QHBoxLayout()
        link_row.addWidget(self.link, 1)
        link_row.addWidget(self.link_btn)
        col.addLayout(link_row)
        col.addWidget(self.use_btn)  # the last step: after picking (or pasting) the video
        self.link_btn.setEnabled(False)
        self.link.textChanged.connect(lambda t: self.link_btn.setEnabled(bool(t.strip())))
        for w in (self.cands_label, self.cands, self.preview, self.use_btn):
            w.hide()  # only after "Procurar vídeo" found something

        from .widgets import STEP_NUM

        def step(n: str, text: str) -> QLabel:  # numbered like Importar playlist
            lab = QLabel(tr("<span style='color:{0}'>{1}</span>&nbsp; {2}").format(color(theme, 'accent'), STEP_NUM.format(n), tr_live(text)))
            lab.setObjectName("SectionTitle")
            lab.setStyleSheet("font-size: 18px;")
            return lab

        outer = QHBoxLayout(self)  # the side panel runs from the top of the tab, like Importar playlist
        outer.setContentsMargins(40, 14, 40, 8)
        outer.setSpacing(18)
        body = QWidget()
        outer.addWidget(body, 1)
        outer.addWidget(right)
        right.setFixedWidth(PANEL_W + 12)  # (+ room for its scroll bar)
        right.hide()  # only with a selection
        # "Ver prévia": the column goes down to the video, whole, with its buttons under it
        self.preview.changed.connect(lambda: self.preview.playing and QTimer.singleShot(
            50, lambda: self.preview.screen and self._scroll.ensureWidgetVisible(self.preview.screen, 0, 8)))
        lay = QVBoxLayout(body)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(10)
        lay.addWidget(title)
        # one folder for the whole program (the library, changed only in Configurações): no folder of its own here
        for w in (self.folder_btn, self.folder_reset_btn, self.folder_label):
            w.setParent(self)
            w.hide()
        row1 = FlowLayout()  # each step's controls on its heading's line; too narrow (card open): the rest goes below
        row1.addWidget(step("1", "Escolha as músicas"))
        row1.addWidget(self.categories)
        self.search.setMaximumWidth(300)
        self.search.setMinimumWidth(160)
        row1.addWidget(self.search)
        row1.addStretch(1)
        lay.addLayout(row1)
        row2 = FlowLayout()
        row2.addWidget(step("2", "Qualidade do vídeo"))
        row2.addWidget(self.quality)
        row2.addWidget(self.custom_box)
        self.adv_btn.hide()  # no "Opções avançadas": the defaults (and Personalizado) are enough
        row2.addWidget(self.estimate, 1)
        lay.addLayout(row2)
        self.advanced.setParent(self)
        self.advanced.hide()
        row3 = QHBoxLayout()  # step 3 and its buttons on one line, as steps 1 and 2
        row3.addWidget(step("3", "Baixe ou comprima"))
        row3.addSpacing(10)
        row3.addLayout(acts, 1)
        lay.addLayout(row3)
        lay.addLayout(self.busy_row)
        lay.addWidget(self.table, 1)
        # three songs shorter than the room it has: the list is not taller than it needs to be
        lay.addSpacing(3 * self.table.verticalHeader().defaultSectionSize())
        self.cands.currentRowChanged.connect(lambda _: self._update_buttons())
        self.cands.currentRowChanged.connect(lambda _: self.preview.set_url(getattr(self.chosen_candidate(), "url", "")))
        self.cands.itemDoubleClicked.connect(lambda _: self.preview.toggle())
        self.custom_box.setVisible(False)
        self._update_buttons()

    def set_folder(self, path: str, is_library: bool) -> None:
        self.folder_label.setText((path or "nenhuma pasta escolhida") + ("" if is_library or not path else
                                                                          "  (pasta própria dos vídeos)"))
        self.folder_label.setToolTip(path)
        self.folder_reset_btn.setVisible(bool(path) and not is_library)

    # ------------------------------------------------------------ data

    def chosen_preset(self):
        p = preset(self.preset.currentData(), self.custom_h.value())  # bitrate and fps: the usual for the height
        return p.with_options(self.max_mb.value(), self.two_pass.isChecked())

    def _preset_changed(self, *_):
        self.custom_box.setVisible(self.preset.currentData() == "custom")
        self._custom_note()
        self.options_changed()
        if self.table.rowCount():
            self._show_details()
        self._update_buttons()  # "Converter para tamanho menor/maior" follows the chosen quality

    def _custom_note(self) -> None:
        h = self.custom_h.value()
        self.custom_note.setText(f"{preset('custom', h).kbps} kbps · 30 fps" + (tr(" · pode travar no Switch") if h > 720
                                                                                   else ""))

    def options_changed(self) -> None:
        """Replaced by MainWindow to save the choice in the settings."""

    def load_options(self, pid: str, custom: list[int], max_mb: float, two_pass: bool) -> None:
        widgets = (self.preset, self.custom_h, self.custom_k, self.custom_f, self.max_mb, self.two_pass)
        for w in widgets:
            w.blockSignals(True)
        i = self.preset.findData(pid)
        self.preset.setCurrentIndex(i if i >= 0 else self.preset.findData(DEFAULT_PRESET))
        if len(custom) == 3:
            self.custom_h.setValue(int(custom[0]))
            self.custom_k.setValue(int(custom[1]))
            self.custom_f.setValue(int(custom[2]))
        self.max_mb.setValue(int(max_mb or 0))
        self.two_pass.setChecked(bool(two_pass))
        for w in widgets:
            w.blockSignals(False)
        self.custom_box.setVisible(self.preset.currentData() == "custom")
        self._custom_note()

    def set_songs(self, songs: list[dict], large_mb: int) -> None:
        self.songs = songs
        self.large_bytes = large_mb * 1024 * 1024
        self._covers.clear()
        self.fill()

    def showEvent(self, ev):  # the rows on screen get their covers once the page is seen
        super().showEvent(ev)
        from PySide6.QtCore import QTimer

        QTimer.singleShot(0, self._show_icons)

    def _show_icons(self, *_args) -> None:
        from PySide6.QtGui import QIcon

        top = max(0, self.table.rowAt(0))
        end = self.table.rowAt(self.table.viewport().height() - 1)
        end = min(len(self.rows) - 1, top + 30) if end < 0 else end
        old = self.table.blockSignals(True)
        for row in range(top, min(len(self.rows), end + 4)):
            if row in self._icons_shown:
                continue
            self._icons_shown.add(row)
            # the play button too, only for the rows on screen: 1,300 of them at once froze the window
            if self.table.cellWidget(row, PLAY) is None:
                s = self.rows[row]
                play = SongCell(self.theme, "Ouvir esta música", with_cover=False)
                play.play.connect(lambda s=s: self.play_requested.emit(s))
                self.table.setCellWidget(row, PLAY, play)
                key = play_key(s["name"] or s["folder_name"], s["artist"])
                mark_row(self.table, row, bool(self.playing) and key == self.playing, self.theme, PLAY)
            pm = self._cover(self.rows[row])
            it = self.table.item(row, 0)
            if pm and it is not None:
                it.setIcon(QIcon(pm))
        self.table.blockSignals(old)

    def _cover(self, s: dict) -> QPixmap | None:
        key = s["folder"]
        if key not in self._covers:
            pm = None
            if s.get("cover_file"):
                p = QPixmap(os.path.join(s["folder"], s["cover_file"]))
                if not p.isNull():
                    pm = p.scaled(34, 34, Qt.KeepAspectRatioByExpanding, Qt.SmoothTransformation)
            if pm is None:  # no picture in the folder: the cover drawn by the program (never an empty square)
                from .song_cell import stand_in_cover

                drawn = QPixmap(stand_in_cover(s.get("name") or s.get("folder_name", "")))
                if not drawn.isNull():
                    pm = drawn.scaled(34, 34, Qt.KeepAspectRatioByExpanding, Qt.SmoothTransformation)
            self._covers[key] = pm
        return self._covers[key]

    def _all_marked(self) -> bool:
        return bool(self.rows) and all(s["folder"] in self.marked for s in self.rows)

    def convert_targets(self) -> list[dict]:
        """What "Converter para a qualidade selecionada" works on: the selected songs with a video; with nothing
        selected under "Vídeo grande ou com nome errado" or "Com vídeo", every song the list shows."""
        sel = self.selected()
        if not sel and self.filter.currentData() in ("fix", "has"):
            sel = list(self.rows)
        return [s for s in sel if s.get("video_file")]

    def converting(self) -> bool:
        """The songs in play already have a video: the main button converts instead of downloading."""
        sel = self.selected()
        if not sel and self.filter.currentData() in ("fix", "has"):
            return bool(self.convert_targets())
        return bool(sel) and all(s.get("video_file") for s in sel)

    def grows(self) -> bool:
        """The chosen quality is above the selected videos' own (by the picture's height when it is known;
        else by size). Going down in quality is never "bigger"."""
        sel = self.convert_targets()
        p = self.chosen_preset()
        hs = [h for h in self.current_heights(sel) if h]
        if hs:
            return p.height > max(hs) + 8
        new = sum(estimate_bytes(p, (s.get("length_ms") or 0) / 1000 + 4) for s in sel)
        return bool(sel) and new > sum(s.get("video_size", 0) for s in sel)

    def _mark_all(self, on: bool) -> None:
        for s in self.rows:
            (self.marked.add if on else self.marked.discard)(s["folder"])
        if not on:
            self.marked.clear()
        self.fill()

    def _item_changed(self, it) -> None:
        if it.column() != CHECK or it.row() >= len(self.rows):
            return
        f = self.rows[it.row()]["folder"]
        (self.marked.add if it.checkState() == Qt.Checked else self.marked.discard)(f)
        self._show_details()

    def fill(self) -> None:
        code = self.filter.currentData()
        words = fold(self.search.text()).split()
        keep = []
        counts = {"all": len(self.songs)}
        for s in self.songs:
            st, _ = video_state(s, self.large_bytes)
            counts[st] = counts.get(st, 0) + 1
        self.categories.set_counts({k: counts.get(k, 0) for k in ("none", "fix", "has", "all")})
        self.categories.setEnabled(not words)  # searching by name: in every song, the chips do not count
        for s in self.songs:
            st, _ = video_state(s, self.large_bytes)
            if code != "all" and st != code and not words:  # a name typed: searched in every song
                continue
            hay = fold(" ".join((s["name"], s["artist"], s.get("original_name", ""), s.get("original_artist", ""),
                                 s.get("_anime_search", ""))))
            if not words or found_in(self.search.text(), hay):
                keep.append(s)
        if words:  # the closest first: exactly as typed, then as a whole word, then starting with it
            from ..matching.normalize import closeness

            keep.sort(key=lambda s: closeness(self.search.text(), (s["name"] or s["folder_name"], s["artist"],
                                                                     s.get("_anime_search", ""))))
        selected = {r["folder"] for r in self.selected()}
        self.rows = keep
        old = self.table.blockSignals(True)
        self.table.setRowCount(0)  # the play buttons of the old rows go (each one plays its own song)
        self.table.setRowCount(len(keep))
        for row, s in enumerate(keep):
            st, label = video_state(s, self.large_bytes)
            msg = self.messages.get(s["folder"], "")
            ms = s.get("length_ms") or 0
            vals = [s["name"] or s["folder_name"], s["artist"], f"{ms // 60000}:{ms // 1000 % 60:02d}" if ms else "",
                    f"{format_size(s['video_size'])}" if s.get("video_file") else "—", self._quality(s), tr_live(msg) if msg else tr(label)]
            self.table.setItem(row, CHECK, tick_item(s["folder"] in self.marked))
            for col, v in enumerate(vals):
                it = QTableWidgetItem(v)
                if col in (2, 3):
                    it.setTextAlignment(Qt.AlignLeft | Qt.AlignVCenter)
                if col == STATE:
                    c = "ok" if st == "has" and not msg else "aviso" if st == "fix" else "muted"
                    if msg.startswith("Falhou") or msg.startswith("Não aplicado"):
                        c = "erro" if msg.startswith("Falhou") else "aviso"
                    elif msg.startswith("Vídeo aplicado") or msg.startswith("Comprimido"):
                        c = "ok"
                    it.setForeground(QColor(color(self.theme, c)))
                    it.setToolTip(msg or label)
                self.table.setItem(row, col, it)
                if s["folder"] in selected:
                    self.table.selectionModel().select(self.table.model().index(row, 0), QItemSelectionModel.Select | QItemSelectionModel.Rows)  # added: all stay lit
        self.table.blockSignals(old)
        self._icons_shown = set()
        self._show_icons()  # only the covers on screen: reading 1,000+ pictures at once froze the window
        self.status.setText("")  # the count is on the filter chips and on "Baixar marcadas (n)": not a third time
        self._show_details()

    def set_playing(self, key: str) -> None:
        """The song the player is playing: its row in another color and its button turns into stop."""
        self.playing = key
        for row, s in enumerate(self.rows[:self.table.rowCount()]):
            on = bool(key) and play_key(s["name"] or s["folder_name"], s["artist"]) == key
            if self.table.cellWidget(row, PLAY) is not None:
                mark_row(self.table, row, on, self.theme, PLAY)

    def run_all_missing(self) -> None:
        """Shows every song without video, selects them all and starts the existing automatic flow."""
        self.search.clear()
        self.filter.setCurrentIndex(self.filter.findData("none"))
        self.marked = {s["folder"] for s in self.rows}
        self.fill()
        self.table.selectAll()
        if self.rows:
            self.auto_btn.click()

    def focus_folder(self, folder: str, mark: bool = False) -> bool:
        """Shows and selects one song (the red "Baixar vídeo" of the other tabs). False when it is not in this folder."""
        import os

        want = os.path.normcase(os.path.abspath(folder))
        self.marked.clear()  # old marks must not ride along with this one song
        for w in (self.search, self.filter):  # one rebuild of the list, not three
            w.blockSignals(True)
        self.search.clear()
        self.filter.setCurrentIndex(self.filter.findData("all"))
        for w in (self.search, self.filter):
            w.blockSignals(False)
        self.categories._sync(self.filter.currentIndex())  # the chips follow the filter changed above (its signal was held)
        self.fill()
        for row, s in enumerate(self.rows):
            if os.path.normcase(os.path.abspath(s["folder"])) == want:
                if mark:  # ticked too: the buttons act on it right away
                    self.marked = {s["folder"]}
                    self.fill()
                self.table.clearSelection()
                self.table.selectRow(row)
                self.table.scrollToItem(self.table.item(row, 0))
                return True
        return False

    def mark_folders(self, folders, show: str = "all") -> int:
        """Ticks these songs (the Biblioteca's bulk "Baixar vídeos"); returns how many are in this folder.
        show: the step-1 chip to show them under ("fix" = the big videos)."""
        self.search.clear()
        self.filter.setCurrentIndex(max(0, self.filter.findData(show)))
        have = {s["folder"] for s in self.songs}
        self.marked = {f for f in folders if f in have}  # only these: any old ticks are cleared
        self.fill()
        from .widgets import show_marked

        show_marked(self.table, self.rows, self.marked)
        return len(self.marked)

    def selected(self) -> list[dict]:
        """The ticked songs when any is ticked, else the highlighted rows."""
        if self.marked:
            return [s for s in self.songs if s["folder"] in self.marked]
        return self.highlighted()

    def highlighted(self) -> list[dict]:
        rows = sorted({i.row() for i in self.table.selectionModel().selectedRows()}) if self.table.selectionModel() else []
        return [self.rows[r] for r in rows if r < len(self.rows)]

    def current(self) -> dict | None:
        """The one song in focus: the highlighted row (marks don't hide its details), else the only marked one."""
        hi = self.highlighted()
        if len(hi) == 1:
            return hi[0]
        sel = self.selected()
        return sel[0] if len(sel) == 1 else None

    def chosen_candidate(self):
        it = self.cands.currentItem()
        return it.data(Qt.UserRole) if it else None

    # ------------------------------------------------------------ view

    def set_busy(self, what: str, total: int = 0) -> None:
        self.busy = what
        quick = what.startswith("Procurando vídeos")  # one song's search: back almost at once, no bar for it
        self.bar.setVisible(False)  # the Central's bar below says it: never a second, bare bar on the page
        self.cancel_btn.setVisible(bool(what) and not quick)
        self.busy_text.setText(tr_live(what))
        self.busy_text.setVisible(bool(what))
        if what:
            # one song: a moving bar from the first second (search and connection take a while before any byte)
            self.bar.setRange(0, total if total > 1 else 0)
            self.bar.setValue(0)
            self.bar.setFormat(f"{tr_live(what)} {tr('%v de %m')}" if total > 1 else tr_live(what))
        self._update_buttons()

    def _update_buttons(self) -> None:
        idle = not self.busy
        one = self.current()
        sel = self.selected()
        self.find_btn.setEnabled(idle and one is not None)
        conv = self.converting()
        if conv:
            sel = self.convert_targets()
        self.auto_btn.setEnabled(idle and bool(sel))
        n = len(sel)
        up = conv and self.grows()
        what = tr("Converter marcadas" if conv else "Baixar marcadas")  # short: the row fits one line
        self.auto_btn.setText(f"{what} ({n})" if n else what)
        self.auto_btn.setToolTip(tr(
            "As selecionadas já têm vídeo menor que esta qualidade: converte para ela (mais bitrate; a imagem não "
            "fica maior que a original). O original só sai depois de a conversão dar certo." if up else
            "As selecionadas já têm vídeo: comprime cada uma para esta qualidade, num arquivo menor (o original só "
            "sai depois de a conversão dar certo)." if conv else
            "Para cada música selecionada: procura, baixa o melhor vídeo, sincroniza, comprime e grava. Só aplica "
            "quando o vídeo é claramente o certo; os outros ficam para você ver."))
        all_on = self._all_marked()
        self.mark_all_btn.setText(tr("Limpar seleção" if all_on else "Selecionar tudo"))
        self._update_estimate(sel)
        self.all_missing_btn.setEnabled(idle and any(video_state(s, self.large_bytes)[0] == "none" for s in self.songs))
        self.compress_btn.setEnabled(idle and bool(sel) and all(s.get("video_file") for s in sel))
        # one song's own choices work even while another task runs: the program queues them (never a dead button)
        self.file_btn.setEnabled(one is not None)
        self.open_btn.setEnabled(one is not None)
        self.samples_btn.setEnabled(one is not None and bool(one.get("video_file") or self.chosen_candidate()))
        self.use_btn.setEnabled(one is not None and self.chosen_candidate() is not None)

    def _update_estimate(self, sel: list[dict]) -> None:
        p = self.chosen_preset()
        pool = [s for s in (self.rows or self.songs) if s.get("length_ms")]
        secs = (sum(s["length_ms"] for s in pool) / len(pool) / 1000) if pool else 240  # a typical song: 4 min
        avg = tr("Média ≈ {0} por música").format(format_size(estimate_bytes(p, secs + 4)))
        todo = [s for s in sel if not s.get("video_file")]  # the ones "Baixar vídeo" will download
        if not todo:
            self.estimate.setText(avg)
            self.estimate.setToolTip(tr("Tamanho médio de um vídeo nesta qualidade (pela duração das músicas da lista)"))
            return
        total = sum(estimate_bytes(p, (s.get("length_ms") or 0) / 1000 + 4) for s in todo)
        self.estimate.setText(tr('{0} · ≈ {1} para {2} sem vídeo').format(avg, format_size(total), len(todo)))
        self.estimate.setToolTip(tr('Download estimado de {0} para {1} música{2} sem vídeo, nesta qualidade').format(format_size(total), len(todo), 's' if len(todo) != 1 else ''))

    def _quality(self, s: dict) -> str:
        """The "Qualidade" cell: known at once when it was read before, else read in the background."""
        if not s.get("video_file"):
            return "—"
        key = (os.path.join(s["folder"], s["video_file"]), s.get("video_size"))
        if key in self._heights:
            return quality_label(self._heights[key])
        self._heights[key] = 0
        if not hasattr(self, "_probe_pool"):
            from concurrent.futures import ThreadPoolExecutor

            self._probe_pool = ThreadPoolExecutor(2)

        def one():
            try:
                h = int(probe(key[0]).height or 0)
            except Exception:  # noqa: BLE001 - no FFmpeg yet or unreadable: stays empty
                h = 0
            self._height_got.emit(key[0], key[1], h)

        self._probe_pool.submit(one)
        return "…"

    def _height_arrived(self, path: str, size, height: int) -> None:
        self._heights[(path, size)] = height
        for row, s in enumerate(self.rows):
            if s.get("video_file") and os.path.join(s["folder"], s["video_file"]) == path:
                it = self.table.item(row, 4)
                if it is not None:
                    self.table.blockSignals(True)
                    it.setText(quality_label(height) or "—")
                    self.table.blockSignals(False)

    def current_heights(self, songs: list[dict]) -> list[int]:
        return [self._heights.get((os.path.join(s["folder"], s["video_file"]), s.get("video_size")), 0)
                if s.get("video_file") else 0 for s in songs]

    def _video_format(self, s: dict) -> str:
        """Codec, resolution and frame rate of the current video (ffprobe on one file, cached); '' if unknown."""
        if not s.get("video_file"):
            return ""
        path = os.path.join(s["folder"], s["video_file"])
        key = (path, s.get("video_size"))
        if key not in self._formats:
            try:
                pr = probe(path)
                self._formats[key] = f"{pr.vcodec.upper()} · {pr.width}×{pr.height} · {pr.fps:.0f} fps" if pr.vcodec else ""
            except Exception:  # no FFmpeg yet, or unreadable file: just leave the line out
                self._formats[key] = ""
        return self._formats[key]

    def _show_details(self) -> None:
        self._update_buttons()
        self.cands.clear()
        for w in (self.cands_label, self.cands, self.preview, self.use_btn):
            w.hide()
        one = self.current()
        self.link.setVisible(one is not None)
        self.link_btn.setVisible(one is not None)
        sel = [one] if one else self.selected()
        e = html.escape
        muted = color(self.theme, "muted")
        p = self.chosen_preset()
        self.right.setVisible(bool(sel))
        if not sel:
            self.details.setHtml(f"<p style='color:{muted}'>Selecione músicas. O vídeo é procurado pelo nome original "
                                 "(japonês incluído) e pelo nome em romaji, sincronizado com o áudio do chart e "
                                 "comprimido em VP8 sem áudio. O vídeo anterior fica no backup.</p>")
            return
        if len(sel) > 1:
            secs = sum((s.get("length_ms") or 0) for s in sel) / 1000
            self.details.setHtml(tr("<h3>{0} músicas marcadas</h3><p>Com {1}: cerca de {2} no total.</p>" if self.marked else
                                    "<h3>{0} músicas selecionadas</h3><p>Com {1}: cerca de {2} no total.</p>").format(
                len(sel), e(tr_live(p.label)), format_size(estimate_bytes(p, secs))))
            return
        s = sel[0]
        st, label = video_state(s, self.large_bytes)
        rows = [("Artista", s["artist"]), ("Título original", s.get("original_name", "")),
                ("Vídeo atual", f"{s['video_file']} ({format_size(s['video_size'])})" if s.get("video_file") else "nenhum"),
                ("Formato do vídeo", self._video_format(s)),
                ("Situação", label),
                ("Estimativa com o preset", format_size(estimate_bytes(p, (s.get("length_ms") or 0) / 1000))),
                ("Último resultado", self.messages.get(s["folder"], ""))]
        table = "".join(f"<tr><td style='color:{muted};padding-right:10px'>{tr_live(k)}</td><td>{e(str(v))}</td></tr>"
                        for k, v in rows if v)
        self.details.setHtml(f"<h2 style='margin-bottom:2px'>{e(s['name'] or s['folder_name'])}</h2><table>{table}</table>")
        installed = bool(s.get("video_file")) and s["folder"] not in self.replacing
        self.link.setVisible(not installed)  # a video in place: the list only after "Vídeo instalado" → trocar
        self.link_btn.setVisible(not installed)
        if installed:
            self._update_buttons()
            return
        if s["folder"] not in self.candidates and s["folder"] not in self._searched and not self.busy:
            self._searched.add(s["folder"])  # clicked: its videos are looked up now, no button to press
            self.cands_label.setText(tr("Procurando vídeos desta música…"))
            self.cands_label.show()
            self.search_wanted.emit(s["folder"])
        linked = self._linked.get(s["folder"])
        shown = ([linked] if linked else []) + [c for c in self.candidates.get(s["folder"], [])
                                                if not linked or c.id != linked.id][:5]
        if s["folder"] in self.candidates or linked:
            self.cands_label.setText(tr("Vídeos encontrados (melhores primeiro):" if shown else
                                     "Nenhum vídeo encontrado: cole o link do YouTube abaixo."))
            self.cands_label.show()
        for c in shown:  # the 5 best (and the pasted link on top): easy to compare
            d = f"{int(c.duration // 60)}:{int(c.duration % 60):02d}" if c.duration else "?"
            # two lines: the whole width for the title, then match, length of the video and channel
            li = QListWidgetItem(f"{c.title}\n{c.score}% parecido  ·  {d}  ·  {c.channel}")
            li.setToolTip(f"{c.title}\n" + ", ".join(c.reasons) + f"\n{c.url}")
            li.setData(Qt.UserRole, c)
            self.cands.addItem(li)
        if self.cands.count():
            self.cands.setCurrentRow(0)
            rows = min(3, self.cands.count())  # three at a time; the others by scrolling the list itself
            self.cands.setFixedHeight(rows * (max(self.cands.sizeHintForRow(0), 1) + 2 * self.cands.spacing())
                                      + 2 * self.cands.frameWidth() + 2)
        for w in (self.cands, self.use_btn):
            w.setVisible(self.cands.count() > 0)
        self.preview.show()  # with "Usar arquivo do PC" beside "Abrir no YouTube", even with no video found
        self._update_buttons()

    def _open_in_browser(self) -> None:
        from PySide6.QtCore import QUrl
        from PySide6.QtGui import QDesktopServices

        c = self.chosen_candidate()
        if c and c.url:
            QDesktopServices.openUrl(QUrl(c.url))

    def _use_link(self) -> None:
        """The pasted link becomes the first video of the list, already chosen; "Baixar e aplicar" then lights up."""
        from ..media.video_search import from_link

        s, text = self.current(), self.link.text().strip()
        cand = from_link(text) if text else None
        if s is None or cand is None:
            self.link.setPlaceholderText(tr("Isso não parece um link do YouTube (ex.: https://www.youtube.com/watch?v=…)"))
            self.link.clear()
            return
        cand.score, cand.reasons = 100, ["link colado por você"]
        cand.title = cand.title or "Vídeo do link colado"
        self._linked[s["folder"]] = cand
        self.link.clear()
        self._show_details()
        self.cands.setCurrentRow(0)

    def _open_folder(self) -> None:
        s = self.current()
        if s and os.path.isdir(s["folder"]):
            self.opened = s["folder"]
            if not getattr(self, "quiet_open", False):
                os.startfile(s["folder"])  # noqa: S606 - the user's own song folder, opened in Explorer

    def choose_file(self) -> str:
        path, _ = QFileDialog.getOpenFileName(self, tr("Escolha o arquivo de vídeo"), "",
                                              "Vídeos (*.mp4 *.mkv *.webm *.mov *.avi *.m4v);;Todos (*)")
        return path
