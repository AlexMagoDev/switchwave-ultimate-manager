"""'Gerador de charts IA' (§11). Part 1: fill missing difficulties from the highest existing one (rules
adapted from chartgen), with a note preview. Part 2 (generation from audio with chartgen) shows its real
state: detected or not installed."""

from __future__ import annotations

from ..i18n import tr, tr_live

import html
from pathlib import Path

from PySide6.QtCore import QItemSelectionModel, QRectF, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QIcon, QPainter, QPen
from PySide6.QtWidgets import (
    QAbstractItemView, QButtonGroup, QCheckBox, QComboBox, QFormLayout, QFrame, QHBoxLayout, QHeaderView, QLabel, QLineEdit, QListWidget,
    QListWidgetItem,
    QProgressBar, QPushButton, QScrollArea, QScrollBar, QSizePolicy, QSpinBox, QSplitter, QTabWidget, QTableWidget, QTableWidgetItem, QTextBrowser,
    QVBoxLayout, QWidget,
)

from ..generate.chartgen import ai_generated
from .song_cell import UnchartedTable, play_column
from .widgets import FlowLayout, sortable
from ..formats.summary import DIFF_NAMES_PT
from ..generate.fill import GEN_KEY
from ..matching.normalize import fold, found_in
from .design import icon, tc
from .theme import color

COLUMNS = ("", "Título", "Artista", "Chart", "Guitarra", "Feitas pela IA", "Situação", "")  # 0: caixinha
PLAY = 7  # the ▶: last in the data, shown first
FILTERS = [("Dificuldades incompletas", "missing"), ("Já completadas pelo programa", "gen"), ("Todas", "all")]
LANE_COLORS = ["#3cb44b", "#e6194b", "#ffe119", "#4363d8", "#f58231"]


TAB_TIPS = ["A IA ouve o áudio de uma música sem chart e cria a chart inteira (chartgen)",
            "Cria as dificuldades que faltam (Fácil, Médio, Difícil) em músicas da biblioteca",
            "Cria baixo, teclado ou voz em notas para músicas da biblioteca",
            "As charts que a IA já gerou, com data e pasta"]


class NotePreview(QWidget):
    """Side-by-side highways (one per difficulty) of a stretch of the song; time runs upwards."""

    def __init__(self):
        super().__init__()
        self.setMinimumHeight(150)  # the text about the song above it keeps its room
        self.data: dict = {}
        self.start = 0.0
        self.seconds = 12.0
        self.end = 0.0  # the last note's second: how far the scroll goes
        self.wheel_target = None  # the scroll bar beside: the mouse wheel over the drawing moves it

    def set_data(self, data: dict, start: float = 0.0) -> None:
        self.data, self.start = data or {}, start
        tempo = self.data.get("tempo")
        notes = [n for k, v in self.data.items() if isinstance(k, int) for n in v]
        self.end = max((tempo.seconds(t + sus) for t, _l, sus in notes), default=0.0) if tempo else 0.0
        self.update()

    def wheelEvent(self, ev):
        if self.wheel_target is None:
            return super().wheelEvent(ev)
        d = ev.angleDelta().y()  # one notch: one second; down = later, like a page
        if d:
            self.wheel_target.setValue(self.wheel_target.value() + (1 if d < 0 else -1) * max(1, abs(d) // 120))
        ev.accept()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.fillRect(self.rect(), QColor("#121124"))
        tempo = self.data.get("tempo")
        diffs = sorted(k for k in self.data if isinstance(k, int))
        if not tempo or not diffs:
            p.setPen(QColor("#B9B0CE"))
            p.drawText(self.rect(), Qt.AlignCenter, tr("Clique numa música para ver as notas"))
            return
        w, h = self.width(), self.height() - 22
        col_w = w / len(diffs)
        for ci, d in enumerate(reversed(diffs)):  # Expert on the left
            x0 = ci * col_w + 8
            lane_w = (col_w - 16) / 5
            made = d in self.data.get("generated", ())  # made by the AI now: lilac (its name never cut)
            p.setPen(QColor("#A78BFA" if made else "#e8e8e8"))
            label = p.fontMetrics().elidedText(tr(DIFF_NAMES_PT[d]), Qt.ElideRight, int(col_w - 16))
            p.drawText(QRectF(x0, h, col_w - 16, 20), Qt.AlignCenter, label)
            p.setPen(QPen(QColor("#40364F"), 1))
            for k in range(6):
                p.drawLine(int(x0 + k * lane_w), 0, int(x0 + k * lane_w), h)
            for t, lane, sus in self.data[d]:
                sec = tempo.seconds(t) - self.start
                if sec < 0 or sec > self.seconds:
                    continue
                y = h - sec / self.seconds * h
                c = QColor("#c07cff") if lane == 7 else QColor(LANE_COLORS[min(lane, 4)])
                if sus:
                    y2 = h - min(self.seconds, tempo.seconds(t + sus) - self.start) / self.seconds * h
                    p.fillRect(QRectF(x0 + (min(lane, 4) + 0.42) * lane_w, y2, lane_w * 0.16, y - y2), c.darker(130))
                if lane == 7:
                    p.fillRect(QRectF(x0 + 2, y - 3, lane_w * 5 - 4, 6), c)
                else:
                    p.setBrush(c)
                    p.setPen(Qt.NoPen)
                    p.drawEllipse(QRectF(x0 + lane * lane_w + lane_w * 0.18, y - lane_w * 0.22,
                                         lane_w * 0.64, lane_w * 0.44))


class GeneratePage(QWidget):
    track_search = Signal(str)  # search any song (even without chart) to fill title and artist
    play_requested = Signal(dict)  # the ▶ beside a library song

    def __init__(self, theme: str):
        super().__init__()
        self.theme = theme
        self.cg_cover = ""  # cover of the song chosen in the search
        self.cg_seconds = 0  # length of the song chosen in the search (Deezer metadata), for the YouTube check
        self.cg_orig = ("", "")  # the song's real title and artist (for finding its audio); cg_name may be edited
        self.songs: list[dict] = []
        self.rows: list[dict] = []
        self.messages: dict[str, str] = {}
        self.busy = ""

        title = QLabel(tr("Gerar Chart (IA)"))
        title.setObjectName("PageTitle")
        intro = QLabel(tr("A IA ouve a música e cria as notas para o jogo, quando ninguém fez uma chart dela."))
        intro.setObjectName("Muted")
        intro.setWordWrap(True)
        intro.setProperty("keep_open", True)  # always in sight under the title, never folded behind an arrow
        note = QLabel(tr("A IA cria só as dificuldades que faltam (Fácil, Médio…)."))
        note.setToolTip(tr("Quando a música tem o Expert (ou outra dificuldade mais alta) "
                      "feito por pessoas e faltam as mais fáceis, o programa gera só as que faltam, com as regras do "
                      "chartgen (calibradas em 800 charts humanas). O que já existe não muda; as dificuldades geradas "
                      "ficam marcadas no song.ini e na lista. Não é a mesma coisa que uma chart feita por pessoas: "
                      "teste antes e desfaça no Histórico se não gostar."))
        note.setWordWrap(True)
        note.setTextFormat(Qt.RichText)
        self.filter = QComboBox()
        for label, code in FILTERS:
            self.filter.addItem(tr(label), code)
        self.search = QLineEdit(placeholderText=tr("Filtrar por título, artista ou anime…"))
        self.search.setClearButtonEnabled(True)
        self.search.setMinimumWidth(170)  # room to type even with the song card open beside
        self.filter.currentIndexChanged.connect(self.fill)
        self.search.textChanged.connect(self.fill)
        self.search.textChanged.connect(lambda _: self.table.scrollToTop())  # a new search: from the top
        opts = QHBoxLayout()  # step 1's buttons: "Selecionar tudo" first, then which songs; the filter goes below
        from .widgets import ChipBar

        # which songs: clear chips with their counts, first on the row (a small menu went unnoticed)
        self.filter_chips = ChipBar(self.filter, ["Falta dificuldade", "Feitas pela IA", "Todas"])
        self.filter_chips.keep = True

        self.preview_btn = QPushButton(tr("Prévia"))
        self.preview_btn.setToolTip(tr("Calcula as dificuldades da música selecionada sem gravar nada"))
        self.fill_btn = QPushButton(tr("Completar dificuldades das marcadas"))
        self.fill_btn.setObjectName("Primary")
        self.mark_all_btn = QPushButton(tr("Selecionar tudo"))
        self.mark_all_btn.clicked.connect(lambda: self.set_marks(not self._all_marked()))  # one button: both ways
        self.marked_folders: set[str] = set()
        opts.addWidget(self.mark_all_btn)  # step 1 (pick the songs): "Selecionar tudo" first
        opts.addWidget(self.filter_chips)  # then which songs
        opts.addStretch(1)
        self.cancel_btn = QPushButton(tr("Cancelar"))
        self.cancel_btn.hide()
        self.bar = QProgressBar()
        self.bar.hide()
        self.status = QLabel("")
        self.status.setObjectName("Muted")
        acts = QHBoxLayout()  # one line, never a button under another
        acts.addWidget(self.fill_btn)
        acts.addWidget(self.preview_btn)
        acts.addStretch()
        acts.addWidget(self.status)
        acts.addWidget(self.bar)
        acts.addWidget(self.cancel_btn)

        self.table = QTableWidget(0, len(COLUMNS))
        sortable(self.table, lambda: [self.rows], skip=(PLAY,))
        self.table.setHorizontalHeaderLabels([tr_live(c) for c in COLUMNS])
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.ExtendedSelection)
        self.table.setAlternatingRowColors(True)
        self.table.setShowGrid(False)
        self.table.verticalHeader().hide()
        self.table.verticalHeader().setDefaultSectionSize(44)  # room for the cover and the ▶
        h = self.table.horizontalHeader()
        h.setSectionResizeMode(QHeaderView.Interactive)
        for col, w in enumerate((36, 180, 140, 80, 80, 150)):  # Título and Artista both in sight beside the notes
            self.table.setColumnWidth(col, w)
        h.setSectionsMovable(True)  # drag a column title to change its place
        h.moveSection(PLAY, 0)
        self.table.setColumnWidth(PLAY, 96)
        from .widgets import FitColumns, check_column, fixed_lead

        check_column(self.table, 0, lambda: self.mark_all_btn.click())
        fixed_lead(self.table, (0, PLAY))

        # Título, Artista and Situação share what is left: no sideways bar in a full-screen window
        self._fit = FitColumns(self.table, {1: 3, 2: 2, 6: 2}, minimum=70, drop=(5, 4, 3, 2, 6))  # narrow: IA, Guitarra, Chart, Artista, Situação hide (in the card)
        self.playing = ""
        self.table.free_height = True  # the list, the text and the note drawing take the tab's height (as the card)
        self._play = play_column(self.table, PLAY, lambda: self.rows, theme, self.play_requested.emit,
                                 lambda: self.playing)
        self.table.itemSelectionChanged.connect(self._selection_changed)
        self.table.itemChanged.connect(self._mark_changed)

        self.preview = NotePreview()
        # walking through the song: the mouse wheel over the drawing, or the bar beside it, one second a step
        self.scroll = QScrollBar(Qt.Vertical)
        self.scroll.setFixedWidth(16)
        self.scroll.setStyleSheet(  # easy to see and to grab: a visible track and a purple handle
            f"QScrollBar:vertical {{ background: #2A2440; width: 16px;"
            " border-radius: 8px; margin: 0; }"
            f"QScrollBar::handle:vertical {{ background: {color(theme, 'accent')}; min-height: 40px;"
            " border-radius: 7px; margin: 1px; }"
            "QScrollBar::add-line, QScrollBar::sub-line { height: 0; }"
            "QScrollBar::add-page, QScrollBar::sub-page { background: none; }")
        self.scroll.setSingleStep(1)
        self.scroll.setPageStep(12)
        self.scroll.setToolTip(tr("Arraste para andar pela música"))
        self.preview.wheel_target = self.scroll
        self.when = QLabel()  # where in the song, and how to move: one line
        self.when.setWordWrap(True)
        self.when.setToolTip(tr("Role o mouse sobre o desenho (ou arraste a barra) para andar pela música."))
        self.scroll.valueChanged.connect(self._scrolled)
        self.start = QWidget()  # the drawing with its time and bar: shown only when there are notes
        sl = QVBoxLayout(self.start)
        sl.setContentsMargins(0, 0, 0, 0)
        sl.setSpacing(4)
        sl.addWidget(self.when)
        row = QHBoxLayout()
        row.setSpacing(4)
        row.addWidget(self.preview, 1)
        row.addWidget(self.scroll)
        sl.addLayout(row, 1)
        self.details = QTextBrowser()
        self.details.setMaximumHeight(150)
        self.details.setMinimumHeight(70)
        self.details.setHtml(tr("Clique numa música para ver as notas"))
        self.start.hide()  # the note drawing and its bar only when there are notes to show
        right = QWidget()
        rl = QVBoxLayout(right)
        rl.setContentsMargins(0, 0, 0, 0)
        rl.addWidget(self.details)
        rl.addWidget(self.start, 100)
        rl.addStretch(1)  # with no note drawing the text stays on top
        split = QSplitter()
        split.addWidget(self.table)
        split.addWidget(right)
        split.setSizes([600, 680])  # half each: the list keeps Título and Artista, the note drawing its room
        split.setStretchFactor(0, 1)
        split.setStretchFactor(1, 1)

        self.chartgen = QLabel("")
        self.chartgen.setObjectName("Muted")
        self.chartgen.setWordWrap(True)
        self.chartgen.setTextFormat(Qt.RichText)
        self.chartgen.setOpenExternalLinks(True)
        # the generator's code is inside the program now: no folder to point at (the old "Selecionar pasta…" was
        # taken for "where the song is saved"); kept hidden for old settings only
        self.cg_folder_btn = QPushButton(tr("Pasta do chartgen…"))
        self.cg_folder_btn.hide()
        self.cg_install_btn = QPushButton(tr("Instalar o gerador…"))
        self.cg_install_btn.setObjectName("Primary")
        self.cg_install_btn.setToolTip(tr("Baixa uma vez as bibliotecas de IA do gerador (Python e PyTorch para a sua "
                                       "placa ou CPU), sem janelas: o progresso aparece aqui."))
        self.cg_status = QLabel("")
        self.cg_status.hide()
        # where the new song is saved: the library (the game sees it) unless another folder is chosen
        self.out_dir = ""
        self.cg_out_btn = QPushButton("")
        self.cg_out_btn.setToolTip(tr("Onde a música gerada é salva. Na biblioteca ela aparece no jogo."))
        self.cg_out_note = QLabel(tr("Fora da biblioteca a música não aparece no jogo até você movê-la para lá."))
        self.cg_out_note.setObjectName("Muted")
        self.cg_out_note.hide()
        self.set_out("")
        self.cg_name = QLineEdit()  # what is written is what the chart gets: no grey hint inside the field
        self.cg_name.textEdited.connect(lambda _t: setattr(self, "cg_cover", ""))  # another song: its own cover
        self.cg_artist = QLineEdit()
        from PySide6.QtWidgets import QButtonGroup, QRadioButton

        self.cg_normal = QRadioButton(tr("Normal (recomendado)"))
        self.cg_normal.setToolTip(tr("Separa a guitarra e o piano da música (melhor transcrição) e transcreve a voz para a\n"
                                  "letra. Demora mais, mas a chart sai melhor."))
        self.cg_fast = QRadioButton(tr("Rápido (menor qualidade)"))
        self.cg_fast.setToolTip(tr("Separa os instrumentos com o Demucs (bem mais rápido) e pega a letra só no LRCLIB, sem\n"
                                "transcrever a voz. A chart fica menos refinada."))
        self.cg_mode = QButtonGroup(self)
        self.cg_mode.addButton(self.cg_normal)
        self.cg_mode.addButton(self.cg_fast)
        self.cg_normal.setChecked(True)
        self.cg_cpu = QCheckBox(tr("Usar só a CPU"))
        self.cg_cpu.setToolTip(tr("Sem placa NVIDIA ou AMD preparada o chartgen usa a CPU de qualquer jeito (bem mais lento)."))
        self.cg_gpu = QLabel("")  # which graphics card chartgen will use
        self.cg_gpu.setObjectName("Muted")
        self.cg_gpu.setWordWrap(True)
        self.cg_amd_btn = QPushButton(tr("Preparar para placa AMD…"))  # optional: generating is the main action
        self.cg_amd_btn.setToolTip(tr("Instala o PyTorch da AMD (ROCm) num ambiente próprio do chartgen, para gerar na "
                                   "placa em vez da CPU.\nPrecisa do driver AMD 26.2.2 ou mais novo."))
        self.cg_amd_btn.hide()
        self.gpu = ("", "", False)  # kind, card name, AMD environment ready
        self.cg_audio_btn = QPushButton(tr("Gerar de um arquivo de áudio no PC"))
        self.cg_audio_btn.setToolTip(tr("Escolha um arquivo de áudio seu (mp3, wav, flac, ogg, m4a…). Ele entra na lista;\n"
                                     "clique duas vezes no nome ou no artista para mudar como a música será salva."))
        self.cg_ready = False
        self.cg_yt_btn = QPushButton(tr("Gerar as marcadas"))  # (the list's own button does it; kept for old wiring)
        self.cg_yt_btn.hide()
        self.cg_link_btn = QPushButton(tr("Gerar de um vídeo do YouTube"))
        self.cg_link_btn.setToolTip(tr("Cole o link de qualquer vídeo do YouTube: a chart é gerada do áudio dele."))
        self.cg_link_field = QLineEdit(placeholderText=tr("Cole aqui o link do YouTube e aperte Enter"))
        self.cg_link_field.setClearButtonEnabled(True)
        self.cg_link_field.hide()
        self.cg_link_btn.clicked.connect(lambda: (self.cg_link_field.setVisible(not self.cg_link_field.isVisible()),
                                                  self.cg_link_field.setFocus()))
        from .song_cell import TrackPicker

        self.picker = TrackPicker(theme)  # left: search, at most 5 songs, dragged to the list on the right
        self.picker.search.connect(self.track_search)
        self.track_query, self.track_btn = self.picker.query, self.picker.btn  # (older names)
        self.tracks = UnchartedTable(theme, "", "Gerar", "Gerar as marcadas", removable=True)
        # one row with the list's own buttons: the PC file and the YouTube link last; the link field opens below
        # short names, so the whole row fits side by side in one line (the tooltips say the rest)
        self.cg_audio_btn.setText(tr("Do PC"))
        self.cg_link_btn.setText(tr("Do YouTube"))
        self.tracks.del_label = tr("Remover")
        self.tracks.del_btn.setText(self.tracks.del_label)
        self.tracks.many_label = "Gerar marcadas"
        self.tracks.many_btn.setText(self.tracks.many_label)
        self.cg_audio_btn.setIcon(icon("folder-open", tc(theme, "text"), 14))
        self.cg_link_btn.setIcon(icon("square-play", tc(theme, "text"), 14))
        tb = self.tracks
        tb.top.setSpacing(6)
        src = QHBoxLayout()  # "Para gerar": right under its title, the other ways in
        src.setSpacing(6)
        src.addWidget(self.cg_audio_btn)
        src.addWidget(self.cg_link_btn)
        src.addStretch(1)
        self.tracks.lay.insertLayout(0, src)
        for b in (tb.all_btn, tb.many_btn, tb.del_btn, self.cg_audio_btn, self.cg_link_btn):
            b.setStyleSheet("padding-left: 8px; padding-right: 8px;")  # a little tighter: one line, side by side
        self.tracks.lay.insertWidget(self.tracks.lay.indexOf(self.tracks.table), self.cg_link_field)
        self.tracks.table.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Expanding)  # songs dragged in never widen it
        self.tracks.generate.connect(self._use_track)
        self.tracks.dropped.connect(self.add_track)
        self.picker.add.connect(self.add_track)
        self.cg_name.textChanged.connect(lambda _: self._update_buttons())
        from .widgets import STEP_NUM

        def step(n: str, text: str) -> QLabel:
            lab = QLabel(tr("<span style='color:{0}'>{1}</span>&nbsp; {2}").format(color(theme, 'accent'), STEP_NUM.format(n), tr_live(text)))
            lab.setStyleSheet("font-size: 17px; font-weight: 600;")
            return lab

        # tab 1: complete the difficulties of songs in the library
        fill_tab = QWidget()
        fl = QVBoxLayout(fill_tab)
        fl.setContentsMargins(0, 12, 0, 0)
        note.setObjectName("Muted")
        fl.addWidget(note)
        fl.addWidget(step("1", "Marque as músicas"))
        fl.addLayout(opts)
        fl.addWidget(self.search)  # the filter right on top of the list it filters
        split.setMaximumHeight(16777215)
        fl.addWidget(split, 100)
        row2 = QHBoxLayout()  # the step and its buttons on one line
        row2.addWidget(step("2", "Complete as dificuldades"))
        row2.addSpacing(10)
        row2.addLayout(acts, 1)
        fl.addLayout(row2)
        fl.addStretch(1)  # (only what the list does not take: below, never between the steps)

        # tab 2: a whole chart, in 3 steps
        audio_tab = QWidget()
        al = QVBoxLayout(audio_tab)
        al.setContentsMargins(0, 12, 0, 0)
        al.setSpacing(10)
        self.cg_link = QLabel("")  # (old "download it yourself" line)
        self.cg_link.hide()
        for w in (self.chartgen, self.cg_gpu, self.cg_folder_btn, self.cg_amd_btn, self.cg_cpu, self.cg_out_btn):
            w.setParent(audio_tab)  # card, processor, "Salvar em": the program decides alone (GPU when there is one)
            w.hide()
        self.cg_cpu.setChecked(False)
        al.addWidget(step("1", "Tipo de geração"))
        self.kinds_row = FlowLayout()  # one line; too narrow (card open): the checkboxes go below, never cut
        al.addLayout(self.kinds_row)
        al.addWidget(step("2", "Escolha as músicas"))
        s1 = QLabel(tr("Na busca só aparecem músicas que não têm chart. Arraste para \u201cPara gerar\u201d ou clique em +; "
                    "clique duas vezes no nome para mudar como será salva."))
        s1.setObjectName("Muted")
        s1.setWordWrap(True)  # breaks when there is little room, never cut
        al.addWidget(s1)
        cols = QHBoxLayout()
        cols.setSpacing(14)
        for widget, head, stretch in ((self.picker, "Buscar", 1), (self.tracks, "Para gerar", 3)):
            card = QFrame()
            card.setObjectName("Card")
            cl = QVBoxLayout(card)
            cl.setContentsMargins(14, 12, 14, 12)
            hl_ = QLabel(tr_live(head))
            hl_.setStyleSheet("font-weight: 700; font-size: 15px;")
            cl.addWidget(hl_)
            cl.addWidget(widget, 1)
            # room for 7 songs in each box (the other 3 of the 10 by scrolling): the "Para gerar" list is the
            # taller one (its buttons, header and rows), measured on its own rows and buttons
            row_h = self.tracks.table.verticalHeader().defaultSectionSize()
            need = (hl_.sizeHint().height() + 2 * self.tracks.all_btn.sizeHint().height()
                    + self.tracks.table.horizontalHeader().sizeHint().height() + int(7.3 * row_h) + 12 + 24 + 3 * 8)
            # as tall as the tab leaves (never taller): the page itself never scrolls, only the lists inside
            card.setMinimumHeight(min(240, need))
            if widget is self.picker:  # a fixed width for the search; "Para gerar" (its buttons) gets the rest
                self.gen_box = card  # the song card on the right starts on this box's top line
                card.setMinimumWidth(250)
                card.setMaximumWidth(400)
            cols.addWidget(card, stretch)
        al.addLayout(cols, 1)
        self._cols = cols
        audio_tab.installEventFilter(self)  # narrow (the card open, a small window): one box above the other
        self.pending_box = QWidget()  # (the queue of "Gerar as marcadas", never shown)
        pb = QVBoxLayout(self.pending_box)
        self.pending = QListWidget()
        self.pending.currentItemChanged.connect(self._pending_chosen)
        pb.addWidget(self.pending)
        self.pending_box.hide()
        al.addWidget(self.pending_box)
        for w in (self.cg_name, self.cg_artist):  # the song being generated: set from the list (edited there)
            w.setParent(audio_tab)
            w.hide()
        self.cg_video = QCheckBox(tr("Baixar o vídeo junto"))
        self.cg_parts = QCheckBox(tr("Baixo e teclado"))
        self.cg_parts.setToolTip(tr("Também cria baixo e teclado, quando a música tem. Demora mais."))
        self.adv_btn = QPushButton("")  # (gone: the program picks the card or the processor by itself)
        self.adv_btn.hide()
        self.adv_box = QWidget()
        self.adv_box.hide()
        kinds = self.kinds_row
        kinds.addWidget(self.cg_normal)
        kinds.addWidget(self.cg_fast)
        kinds.addSpacing(12)
        kinds.addWidget(self.cg_video)
        kinds.addWidget(self.cg_parts)
        kinds.addStretch(1)
        self.cg_out_note.setParent(audio_tab)
        self.cg_out_note.hide()
        row1 = QHBoxLayout()  # only before the generator is installed
        row1.addWidget(self.cg_status)
        row1.addWidget(self.cg_install_btn)
        row1.addStretch(1)
        self.cg_install_note = QLabel(tr("Antes da primeira vez, instale o gerador (uma vez só)."))
        self.cg_install_note.setObjectName("Muted")
        al.addLayout(row1)
        self.cg_install_note.setParent(audio_tab)
        self.cg_install_note.hide()  # gone: generating offers the install in a window when needed

        self.tabs = QTabWidget()
        self.tabs.setDocumentMode(True)
        self.tabs.tabBar().setDrawBase(False)  # no bright base line under the tabs
        scroll = QScrollArea()  # the steps are taller than a small window
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)  # never sideways: rows wrap instead
        scroll.setFrameShape(QFrame.NoFrame)
        scroll.setWidget(audio_tab)
        self.tabs.addTab(scroll, tr("Gerar com IA"))
        self.tabs.addTab(fill_tab, tr("Completar dificuldades"))
        from .parts_tab import PartsTab

        self.parts = PartsTab(theme)  # Gerar outros instrumentos: same layout as Completar dificuldades
        self.tabs.addTab(self.parts, tr("Outros instrumentos"))
        # history: every chart of the library made by chartgen, with date and folder (click opens Explorer)
        hist = QWidget()
        hl = QVBoxLayout(hist)
        hl.setContentsMargins(0, 12, 0, 0)
        self.hist_note = QLabel("")
        self.hist_note.setObjectName("Muted")
        self.hist_note.setWordWrap(True)
        self.hist = QTableWidget(0, 4)
        sortable(self.hist, lambda: [self.generated])
        self.hist.setHorizontalHeaderLabels([tr_live(c) for c in ["Música", "Artista", "Gerada em", "Pasta no PC (clique para abrir)"]])
        self.hist.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.hist.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.hist.setAlternatingRowColors(True)
        self.hist.setShowGrid(False)
        self.hist.verticalHeader().hide()
        for col, w in enumerate((240, 170, 130, 240)):
            self.hist.setColumnWidth(col, w)
        self.hist.verticalHeader().setDefaultSectionSize(44)  # a long name or path: two lines, never wider
        from .widgets import FitColumns

        self._hist_fit = FitColumns(self.hist, {0: 3, 1: 2, 3: 3}, minimum=80, drop=(1,))  # narrow: Artista hides
        self.hist.cellClicked.connect(self._hist_clicked)
        hl.addWidget(self.hist_note)
        hl.addWidget(self.hist, 1)
        self.generated: list[dict] = []
        self.tabs.addTab(hist, tr("Histórico"))
        self.hist_tab = hist
        # the tabs are toggle buttons (the one shown stays marked), not the plain tab bar
        self.tabs.tabBar().hide()
        seg = QFrame()
        seg.setObjectName("Segmented")
        sl = QHBoxLayout(seg)  # one line, never a tab under another (short names, so they fit beside the card)
        sl.setContentsMargins(4, 4, 4, 4)
        sl.setSpacing(2)
        group = QButtonGroup(self)
        self.tab_btns: list[QPushButton] = []
        for i in range(self.tabs.count()):
            b = QPushButton(self.tabs.tabText(i))
            b.setObjectName("Chip")
            b.setToolTip(tr(TAB_TIPS[i]))  # the short name on the tab, what it does here
            b.setCheckable(True)
            b.setCursor(Qt.PointingHandCursor)
            b.clicked.connect(lambda _=False, i=i: self.tabs.setCurrentIndex(i))
            group.addButton(b)
            sl.addWidget(b)
            self.tab_btns.append(b)
        self.tab_btns[0].setChecked(True)
        self.tabs.currentChanged.connect(lambda i: self.tab_btns[i].setChecked(True))
        seg_row = QHBoxLayout()
        seg_row.addWidget(seg)
        seg_row.addStretch(1)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(40, 14, 16, 8)  # less on the right: wider boxes, the title still lines up
        lay.addWidget(title)
        lay.addWidget(intro)
        lay.addLayout(seg_row)
        lay.addWidget(self.tabs, 1)
        self._update_buttons()

    def set_chartgen_info(self, html_text: str, ready: bool = False) -> None:
        self.chartgen.setText(html_text)
        self.chartgen.hide()  # (step 3 says it in one line, only while the generator is missing)
        self.cg_ready = ready
        self.cg_status.hide()  # ready: nothing to say, the Gerar buttons just work
        self.cg_install_note.hide()
        self.cg_install_btn.hide()
        self._update_buttons()

    def set_out(self, folder: str) -> None:
        """"" = the library."""
        self.out_dir = folder or ""
        name = Path(folder).name if folder else tr("Biblioteca")
        self.cg_out_btn.setText(tr('Salvar em: {0}').format(name))
        self.cg_out_note.setVisible(bool(folder) and not self.cg_out_btn.isHidden())  # its button is hidden here: never loose on the page

    def search_names(self) -> tuple[str, str]:
        """The real title and artist of the song being generated (what its audio is found by)."""
        if self.cg_orig[0]:
            return self.cg_orig
        return self.cg_name.text().strip(), self.cg_artist.text().strip()

    def _orig_title(self, name: str) -> str:
        t = next((x for x in self.tracks.tracks if name in (x.get("save_title"), x["title"])), None)
        return t["title"] if t else name

    def prefill(self, name: str, artist: str, seconds: int = 0, cover: str = "") -> None:
        self.tabs.setCurrentIndex(0)
        t = next((x for x in self.tracks.tracks if (x["title"], x["artist"]) == (name, artist)), {}) \
            if hasattr(self, "tracks") else {}
        self.cg_orig = (name, artist)
        self.cg_name.setText(t.get("save_title") or name)  # how the chart is saved (edited in the list)
        self.cg_artist.setText(t.get("save_artist") if t.get("save_artist") is not None else artist)
        self.cg_seconds = seconds or int(t.get("seconds") or 0)  # (the list knows the length and the cover)
        self.cg_cover = cover or t.get("cover") or ""  # goes into the generated song as album.jpg

    def add_track(self, t: dict) -> None:
        """A song into the list to generate: on top, ticked, and filled in below (a second time: moved up)."""
        key = (t["title"], t["artist"])
        self.tracks.set_tracks([t] + [x for x in self.tracks.tracks if (x["title"], x["artist"]) != key])
        self.tracks.check_first()
        self.prefill(t["title"], t["artist"], int(t.get("seconds") or 0), t.get("cover") or "")

    def _use_track(self, name: str, artist: str) -> None:
        t = next((t for t in self.tracks.tracks if t["title"] == name and t["artist"] == artist), {})
        self.prefill(name, artist, int(t.get("seconds") or 0), t.get("cover") or "")

    def add_pending(self, songs: list[tuple[str, str]], fill: bool = True) -> None:
        """(title, artist) of songs no source has a chart for; the first one is filled in."""
        have = {self.pending.item(i).data(Qt.UserRole) for i in range(self.pending.count())}
        for name, artist in songs:
            if (name, artist) not in have:
                it = QListWidgetItem(f"{artist} - {name}" if artist else name)
                it.setData(Qt.UserRole, (name, artist))
                self.pending.addItem(it)
                have.add((name, artist))
        if songs and fill:  # (the queue itself is not shown: the songs are in the search list above)
            self.prefill(*songs[0])
            match = [i for i in range(self.pending.count()) if self.pending.item(i).data(Qt.UserRole) == songs[0]]
            self.pending.setCurrentRow(match[0])

    def done_pending(self, name: str) -> None:
        """A chart was generated for this title: it leaves both lists of step 2, and the next one is filled in."""
        from ..matching.normalize import match_key

        key = match_key(self._orig_title(name))
        for i in reversed(range(self.pending.count())):
            if match_key(self.pending.item(i).data(Qt.UserRole)[0]) == key:
                self.pending.takeItem(i)
        left = [t for t in self.tracks.tracks if match_key(t["title"]) != key]
        if len(left) != len(self.tracks.tracks):
            self.tracks.set_tracks(left)
        if self.pending.count():
            self.pending.setCurrentRow(0)
            self._pending_chosen(self.pending.item(0))

    def drop_pending(self, song: tuple) -> None:
        """A song waiting its turn, cancelled in the Central de Downloads: it leaves both lists of step 2."""
        for i in reversed(range(self.pending.count())):
            if self.pending.item(i).data(Qt.UserRole) == song:
                self.pending.takeItem(i)
        left = [t for t in self.tracks.tracks if (t["title"], t["artist"]) != song]
        if len(left) != len(self.tracks.tracks):
            self.tracks.set_tracks(left)

    def next_pending(self, name: str) -> bool:
        """Skips to the song after `name` in the list (the YouTube picker's "Pular"). False at the end."""
        from ..matching.normalize import match_key

        rows = [self.pending.item(i).data(Qt.UserRole) for i in range(self.pending.count())]
        name = self._orig_title(name)
        idx = next((i for i, r in enumerate(rows) if match_key(r[0]) == match_key(name)), -1)
        if idx + 1 >= len(rows):
            return False
        self.pending.setCurrentRow(idx + 1)
        self._pending_chosen(self.pending.item(idx + 1))
        return True

    def _pending_chosen(self, cur, _prev=None) -> None:
        if cur is not None:
            self.prefill(*cur.data(Qt.UserRole))

    def card_anchor(self):
        """Where the song card on the right starts: on the top line of the tab's box of songs (Gerar com IA: the
        "Buscar" / "Para gerar" boxes); Completar dificuldades / Outros instrumentos: step 1's buttons."""
        return {0: getattr(self, "gen_box", None), 1: self.mark_all_btn,
                2: self.parts.mark_all_btn}.get(self.tabs.currentIndex())

    def fit_to_card(self, bottom: int | None) -> None:
        """Completar dificuldades / Outros instrumentos: the list (with the text and the note drawing) ends on the
        song card's bottom line (bottom: window y), or takes the tab's height with no card."""
        from PySide6.QtCore import QPoint

        box = {1: self.table.parentWidget(), 2: self.parts.table}.get(self.tabs.currentIndex())
        if box is None:
            return
        if bottom is None:
            box.setMaximumHeight(16777215)
            return
        top = box.mapTo(self.window(), QPoint(0, 0)).y()
        box.setMaximumHeight(max(box.minimumHeight(), bottom - top))

    def set_songs(self, songs: list[dict]) -> None:
        self.songs = songs
        miss = sum(any(i["code"] == "DIFICULDADES_INCOMPLETAS" for i in s.get("issues") or ()) for s in songs)
        made = sum(bool((s.get("ini_values") or {}).get(GEN_KEY, "")) for s in songs)
        self.filter_chips.set_counts({"missing": miss, "gen": made, "all": len(songs)})
        self.fill()
        self.set_generated(ai_generated(songs))

    def set_generated(self, songs: list[dict]) -> None:
        self.generated = songs
        self.tab_btns[self.tabs.indexOf(self.hist_tab)].setText(f"{tr('Histórico')} ({len(songs)})" if songs else tr("Histórico"))
        self.hist_note.setText(tr("Charts da biblioteca feitos pelo chartgen (marcados no song.ini, que o jogo ignora). "
                               "Clique no caminho para abrir a pasta no Explorer." if songs else
                               "Nenhuma chart gerada por IA na biblioteca ainda."))
        self.hist.setRowCount(len(songs))
        for row, s in enumerate(songs):
            for col, v in enumerate((s.get("name") or s.get("folder_name", ""), s.get("artist", ""),
                                     s["generated_at"] or "—", s.get("folder", ""))):
                it = QTableWidgetItem(v)
                it.setToolTip(v)
                if col == 3:
                    f = it.font()
                    f.setUnderline(True)
                    it.setFont(f)
                    it.setForeground(QColor(color(self.theme, "accent")))
                self.hist.setItem(row, col, it)

    def _hist_clicked(self, row: int, col: int) -> None:
        import os
        from pathlib import Path

        if col == 3 and row < len(self.generated) and Path(self.generated[row]["folder"]).is_dir():
            self.opened = self.generated[row]["folder"]
            if not getattr(self, "quiet_open", False):
                os.startfile(self.opened)  # Explorer; read-only

    def fill(self) -> None:
        code = self.filter.currentData()  # the chip chosen counts also while searching
        words = fold(self.search.text()).split()
        keep = []
        for s in self.songs:
            incomplete = any(i["code"] == "DIFICULDADES_INCOMPLETAS" for i in s.get("issues") or ())
            gen = (s.get("ini_values") or {}).get(GEN_KEY, "")
            if (code == "missing" and not incomplete) or (code == "gen" and not gen):
                continue
            hay = fold(" ".join((s["name"], s["artist"], s.get("original_name", ""), s.get("_anime_search", ""))))
            if not words or found_in(self.search.text(), hay):
                keep.append(s)
        selected = {r["folder"] for r in self.selected()}
        if words:  # the closest first: exactly as typed, then as a whole word, then starting with it
            from ..matching.normalize import closeness

            keep.sort(key=lambda s: closeness(self.search.text(), (s["name"] or s["folder_name"], s["artist"],
                                                                     s.get("_anime_search", ""))))
        self.rows = keep
        self.table.blockSignals(True)
        self.table.setRowCount(0)  # no old ▶ stays on another song
        self.table.setRowCount(len(keep))
        for row, s in enumerate(keep):
            msg = self.messages.get(s["folder"], "")
            box = QTableWidgetItem()
            box.setFlags(Qt.ItemIsUserCheckable | Qt.ItemIsEnabled | Qt.ItemIsSelectable)
            box.setCheckState(Qt.Checked if s["folder"] in self.marked_folders else Qt.Unchecked)
            self.table.setItem(row, 0, box)
            vals = [s["name"] or s["folder_name"], s["artist"],
                    {"mid": "notes.mid", "chart": "notes.chart"}.get(s.get("chart_type", ""), ""),
                    s.get("guitar_diffs") or "—", (s.get("ini_values") or {}).get(GEN_KEY, ""), msg]
            for col, v in enumerate(vals, 1):
                it = QTableWidgetItem(v)
                if col == 6 and msg:
                    it.setForeground(QColor(color(self.theme, "ok" if msg.startswith(("Completada", "Simulação"))
                                                  else "erro" if msg.startswith("Falhou") else "aviso")))
                    it.setToolTip(msg)
                self.table.setItem(row, col, it)
            if s["folder"] in selected:
                self.table.selectionModel().select(self.table.model().index(row, 0), QItemSelectionModel.Select | QItemSelectionModel.Rows)  # added: all stay lit
        self.table.blockSignals(False)
        self._play()
        self.status.setText("")  # the count is on the filter chips and on "Baixar marcadas (n)": not a third time
        self._update_buttons()

    def set_playing(self, key: str) -> None:
        self.playing = key
        self._play.set_playing(key)
        self.parts.set_playing(key)

    def selected(self) -> list[dict]:
        sm = self.table.selectionModel()
        rows = sorted({i.row() for i in sm.selectedRows()}) if sm else []
        return [self.rows[r] for r in rows if r < len(self.rows)]

    def marked(self) -> list[dict]:
        """The songs with the box ticked; none ticked: the selected rows."""
        rows = [s for s in self.rows if s["folder"] in self.marked_folders]
        return rows or self.selected()

    def _all_marked(self) -> bool:
        return bool(self.rows) and all(s["folder"] in self.marked_folders for s in self.rows)

    def mark_folders(self, folders, show: str = "missing") -> int:
        """Completar dificuldades with only these songs ticked (the Biblioteca's bulk action), highlighted."""
        self.tabs.setCurrentIndex(1)
        self.search.clear()
        self.filter.setCurrentIndex(max(0, self.filter.findData(show)))
        have = {s["folder"] for s in self.songs}
        self.marked_folders = {f for f in folders if f in have}
        self.fill()
        from .widgets import show_marked

        show_marked(self.table, self.rows, self.marked_folders)
        return len(self.marked_folders)

    def set_marks(self, on: bool) -> None:
        for s in self.rows:
            (self.marked_folders.add if on else self.marked_folders.discard)(s["folder"])
        self.fill()

    def _mark_changed(self, it) -> None:
        if it.column() != 0 or it.row() >= len(self.rows):
            return
        folder = self.rows[it.row()]["folder"]
        (self.marked_folders.add if it.checkState() == Qt.Checked else self.marked_folders.discard)(folder)
        self._update_buttons()

    def show_plan(self, song: dict, plan) -> None:
        e = html.escape
        if plan.error:
            self.details.setHtml(f"<b>{e(song['name'] or song['folder_name'])}</b><br>"
                                 f"<span style='color:{color(self.theme, 'erro')}'>{e(plan.error)}</span>")
            self.preview.set_data({})
            self.start.hide()
            return
        rows = []
        for inst, diffs in plan.counts.items():
            rows.append(f"{e(inst)}: " + ", ".join(f"{DIFF_NAMES_PT[d]} {n} notas" for d, n in sorted(diffs.items())))
        self.details.setHtml(f"<b>{e(song['name'] or song['folder_name'])}</b><br>{e(plan.describe())}<br>"
                             + "<br>".join(rows) + "<br><span style='color:#A78BFA'>"
                             + e(tr("Nada foi gravado ainda. Em lilás: as que a IA vai criar.")) + "</span>")
        self._fit_details()
        QTimer.singleShot(0, self._fit_details)  # again once the column has its real width
        data = dict(plan.preview)
        inst = data.get("inst", "Guitar")
        data["generated"] = {"EMHX".index(x) for x in plan.generated.get(inst, "")}
        self.preview.set_data(data, 0.0)
        self.scroll.blockSignals(True)
        self.scroll.setRange(0, max(0, int(self.preview.end - self.preview.seconds + 1)))
        self.scroll.setValue(0)
        self.scroll.blockSignals(False)
        self._scrolled(0)
        has = bool(data.get("tempo")) and any(isinstance(k, int) and v for k, v in data.items())
        self.start.setVisible(has)

    def _fit_details(self) -> None:
        """The song's text box only as tall as its text: the rest of the height goes to the note drawing."""
        d = self.details
        doc = d.document()
        doc.setTextWidth(max(100, d.viewport().width()))
        d.setFixedHeight(max(70, min(150, int(doc.size().height()) + 2 * d.frameWidth() + 6)))

    def _scrolled(self, v: int) -> None:
        p = self.preview
        p.set_data(p.data, float(v))

        def mmss(s: float) -> str:
            return f"{int(s) // 60}:{int(s) % 60:02d}"

        self.when.setText(f"<b>{tr('Mostrando {0} a {1} de {2}').format(mmss(v), mmss(min(p.end, v + p.seconds)), mmss(p.end))}</b>"
                          f"<span style='color:{color(self.theme, 'muted')}'> · {tr('role o mouse')}</span>")

    def set_busy(self, what: str, total: int = 0) -> None:
        self.busy = what
        self.bar.hide()  # counts the progress for the Central's bar below, which shows it with Cancelar
        self.cancel_btn.hide()
        if what:
            self.bar.setRange(0, total)
            self.bar.setValue(0)
            self.bar.setFormat(f"{tr_live(what)} {tr('%v de %m')}" if total else tr_live(what))
        self._update_buttons()

    def set_gpu(self, kind: str, name: str, amd_ready: bool) -> None:
        """What card chartgen will use, in words (nothing is faked: AMD needs its own environment first)."""
        self.gpu = (kind, name, amd_ready)
        if kind == "nvidia":
            text = tr("Usa a sua placa de vídeo ({0}): rápido.").format(name)
        elif kind == "amd" and amd_ready:
            text = tr("Usa a sua placa de vídeo ({0}): rápido.").format(name)
        elif kind == "amd":
            text = tr("Usa o processador por enquanto. “Preparar para placa AMD” deixa bem mais rápido ({0}).").format(name)
        elif kind == "amd-old":
            text = tr("Usa o processador: a sua placa ({0}) não é aceita pela IA no Windows. Fica mais lento.").format(name)
        else:
            text = "Usa o processador (nenhuma placa de vídeo compatível): fica mais lento." if name or kind else ""
        self.cg_gpu.setText(text)
        self._update_buttons()

    def _selection_changed(self) -> None:
        self._update_buttons()

    def eventFilter(self, obj, ev):  # noqa: N802 (Qt API)
        from PySide6.QtCore import QEvent
        from PySide6.QtWidgets import QBoxLayout

        if ev.type() == QEvent.Resize:  # side by side only when both boxes have room; else Buscar above Para gerar
            side = obj.width() >= 760
            self._cols.setDirection(QBoxLayout.LeftToRight if side else QBoxLayout.TopToBottom)
            self.gen_box.setMaximumWidth(400 if side else 16777215)
        return False

    def _update_buttons(self) -> None:
        idle = not self.busy
        sel = self.selected()
        self.preview_btn.setEnabled(idle and len(sel) == 1)
        todo = self.marked()
        n = sum(1 for s in self.rows if s["folder"] in self.marked_folders)
        self.fill_btn.setEnabled(idle and bool(todo))
        self.fill_btn.setText(tr("Completar dificuldades das marcadas") + f" ({n})" if n else
                              tr("Completar dificuldades da selecionada") if len(todo) == 1 else
                              tr("Completar dificuldades das selecionadas"))
        self.mark_all_btn.setEnabled(idle and bool(self.rows))
        self.mark_all_btn.setText(tr("Limpar seleção" if self._all_marked() else "Selecionar tudo"))
        self.cg_folder_btn.setEnabled(idle)
        self.cg_install_btn.setEnabled(idle)
        self.cg_install_btn.hide()
        self.cg_out_btn.setEnabled(idle)
        self.cg_amd_btn.setEnabled(idle)
        for w in (self.cg_name, self.cg_artist, self.cg_cpu):
            w.setEnabled(idle and self.cg_ready)
        self.cg_audio_btn.setEnabled(True)  # only adds a file to the list: works while a search or job runs too
        self.cg_yt_btn.setEnabled(idle and self.cg_ready and bool(self.cg_name.text().strip()))
