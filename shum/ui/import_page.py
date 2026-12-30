"""'Importar playlist': Spotify link or a list file -> compare with the library -> find the
best charts -> install the chosen ones in the background, one failure never stops the rest."""

from __future__ import annotations

from ..i18n import tr, tr_live

import html
import threading
import traceback

from PySide6.QtCore import QObject, QSize, Qt, Signal
from PySide6.QtGui import QColor, QFont, QPixmap
from PySide6.QtWidgets import (
    QAbstractItemView, QCheckBox, QFileDialog, QHBoxLayout, QHeaderView, QLabel, QLineEdit, QListWidget, QListWidgetItem,
    QProgressBar, QPushButton, QSizePolicy, QSplitter, QTableWidget, QTableWidgetItem, QTextBrowser, QVBoxLayout, QWidget,
)

from .design import icon
from .widgets import FlowLayout, over_text, video_button, sortable
from ..importers.batch import (FAILED, IN_LIBRARY, INSTALLED, PENDING, QUEUED, STATE_PT, ImportItem, check_library,
                               install_item)
from ..importers.files import read_list
from ..importers.spotify import SpotifyClient
from ..matching.finder import ERROR_ST, FOUND, MISSING, REVIEW
from .search_page import difficulty_grid
from .song_card import PANEL_W
from .song_cell import CELL_W, SongCell, UrlImages, mark_row, play_key, say_box_locked
from .theme import color

COLUMNS = ("", "", "Título", "Artista", "Duração", "Situação", "Chart escolhido", "Confiança", "Guitarra",
           "Anime")  # 1: cover + play; Anime (9) is shown right after Artista
STATE_COLOR = {FOUND: "ok", INSTALLED: "ok", IN_LIBRARY: "info", REVIEW: "aviso", MISSING: "muted",
               ERROR_ST: "erro", FAILED: "erro", QUEUED: "info", PENDING: "muted"}


def _dur(ms: int) -> str:
    return f"{ms // 60000}:{ms // 1000 % 60:02d}" if ms else ""


class Job(QObject):
    """Runs fn(job) in a thread; fn reports with job.step.emit(...) and checks job.cancelled()."""
    step = Signal(object)
    done = Signal(object)
    failed = Signal(str)

    def __init__(self, fn):
        super().__init__()
        self.fn = fn
        self._cancel = threading.Event()

    def cancel(self) -> None:
        self._cancel.set()

    def cancelled(self) -> bool:
        return self._cancel.is_set()

    def run(self) -> None:
        try:
            self.done.emit(self.fn(self))
        except Exception as e:  # noqa: BLE001 - shown to the user
            msg = "Cancelado" if self.cancelled() else plain_error(e)
            if msg != "Cancelado":  # the programmer details go to a log file, never on screen
                log_error(traceback.format_exc())
            self.failed.emit(msg)


def log_error(text: str) -> None:
    """Keeps the technical details of a failure in erros.log (app data folder), for a bug report."""
    try:
        import time as _t

        from ..core.config import app_data_dir

        p = app_data_dir() / "erros.log"
        if p.exists() and p.stat().st_size > 1_000_000:
            p.unlink()
        with open(p, "a", encoding="utf-8") as f:
            f.write(f"--- {_t.strftime('%Y-%m-%d %H:%M:%S')}\n{text}\n")
    except OSError:
        pass


def plain_error(e: BaseException) -> str:
    """A failure in words the user understands: our own messages as they are; library errors translated."""
    text = str(e) or type(e).__name__
    low = text.lower()
    if any(w in low for w in ("traceback", "yt_dlp", "error", "errno", "exception", "failed", "unable", "denied",
                              "invalid", "not found", "forbidden", "timed out")):  # an English library message
        if any(w in low for w in ("timed out", "connection", "getaddrinfo", "network", "resolve")):
            return tr("A internet caiu ou ficou lenta. Confira a conexão e tente de novo.")
        if "403" in low or "forbidden" in low:
            return tr("O site recusou o pedido agora. Isso costuma passar sozinho: tente de novo em alguns minutos.")
        if "no space" in low or "errno 28" in low:
            return tr("Falta espaço no disco. Libere espaço e tente de novo.")
        if "permission" in low or "errno 13" in low:
            return tr("O Windows não deixou gravar o arquivo (talvez esteja aberto em outro programa). Feche-o e tente de novo.")
        return (tr("Algo deu errado nesta tarefa. Tente de novo; se continuar, mande um e-mail para alexmagodev@gmail.com "
                "contando o que fez (os detalhes ficam no arquivo erros.log)."))
    return text


class ImportPage(QWidget):
    preview_requested = Signal(object)  # ImportItem to listen to
    playing = ""  # play_key of the song in the player
    artist_requested = Signal(str)  # click on an artist: every chart of that artist
    list_set = Signal()  # another list on screen
    anime_requested = Signal(str, str, str)  # anime, title, artist: Modo Anime opens on that song's season
    video_requested = Signal(str)  # library folder name without video
    notice = Signal(str)  # a short confirmation for the pop-up notice
    generate_missing = Signal(list)  # [(title, artist)] of songs no source has a chart for
    _cover_got = Signal(int, int, str)  # list generation, row, image URL
    candidate_preview = Signal(object)  # ChartResult of "Outras opções encontradas": 30 s preview
    candidate_info = Signal(object)  # double click on an option: its full card

    def __init__(self, theme: str):
        super().__init__()
        self.theme = theme
        self.items: list[ImportItem] = []
        self.images = UrlImages()
        self.busy = ""
        self.list_name = ""

        title = QLabel(tr("Importar Playlist"))
        title.setObjectName("PageTitle")
        self.link = QLineEdit(placeholderText=tr("Cole o link da playlist"))
        self.link.setClearButtonEnabled(True)
        self.read_btn = QPushButton(tr("Importar"))
        self.read_btn.setObjectName("Primary")
        self.read_btn.setToolTip(tr("Lê a playlist do Spotify, Deezer ou YouTube pelo link"))
        self.file_btn = QPushButton(tr("Abrir arquivo…"))
        self.file_btn.setToolTip(tr("Abrir uma lista do PC: CSV com colunas de título/artista (ex.: exportada de um serviço de músicas),\n"
                                 "TXT com uma música por linha no formato 'Artista - Título', ou JSON."))
        self.resume_btn = QPushButton("")
        self.resume_btn.hide()
        self.link.setMinimumWidth(160)
        row = QHBoxLayout()  # one line, never wrapped
        row.setContentsMargins(0, 0, 0, 0)
        row.addWidget(self.link, 1)
        row.addWidget(self.read_btn)
        self.file_btn.hide()  # lists from a file were taken out: paste the link, and that is all
        self.spotify_info = QLabel("")
        self.spotify_info.setObjectName("Muted")
        self.spotify_info.setWordWrap(False)
        self.spotify_info.setTextFormat(Qt.RichText)

        self.summary = QLabel(tr("Nenhuma lista carregada."))
        self.find_btn = QPushButton(tr("Procurar charts"))
        self.find_btn.setObjectName("Primary")
        self.install_btn = QPushButton(tr("Instalar marcadas"))
        self.install_btn.setObjectName("Primary")
        self.with_video = QCheckBox(tr("Baixar o vídeo também"))
        self.with_video.setChecked(False)  # only when asked: a video is a big extra download
        self.with_video.setToolTip(tr("Depois de instalar, procura o videoclipe, sincroniza com o áudio e comprime\n"
                                   "(preset escolhido na Central de vídeos). Só aplica quando tem certeza."))
        self.with_lyrics = QCheckBox(tr("Letra também"))
        self.with_lyrics.setChecked(False)  # only when the user turns it on
        self.with_lyrics.setToolTip(tr("Se o chart vier sem letra, procura a letra sincronizada no LRCLIB e grava no\n"
                                    "chart (romaji/pinyin para japonês e chinês). Só quando a gravação é a mesma."))
        self.auto_btn = QPushButton(tr("Modo automático"))
        self.auto_btn.setToolTip(tr("Procura o que falta, instala os resultados claros com vídeo e letra, deixa os\n"
                                 "duvidosos para você e mostra um relatório no fim."))
        self.cancel_btn = QPushButton(tr("Cancelar"))
        self.cancel_btn.hide()
        self.bar = QProgressBar()
        self.bar.setMinimumWidth(300)  # "Procurando charts 3 de 40" whole
        self.bar.hide()
        self.prefs_btn = QPushButton()  # a gear: the row of actions fits one line
        self.prefs_btn.setIcon(icon("settings", color(theme, "text"), 18))
        self.prefs_btn.setAccessibleName(tr("Preferências"))
        self.prefs_btn.setCheckable(True)
        self.prefs_btn.setToolTip(tr("Preferências: o que fazer além de instalar o chart (vídeo, letra)"))
        self.prefs_row = QWidget()
        pr = QHBoxLayout(self.prefs_row)
        pr.setContentsMargins(0, 0, 0, 0)
        pr.addWidget(QLabel(tr("Ao instalar:")))
        pr.addWidget(self.with_video)
        pr.addWidget(self.with_lyrics)
        pr.addStretch(1)
        self.prefs_row.hide()
        self.prefs_btn.toggled.connect(self.prefs_row.setVisible)
        self.summary.setWordWrap(False)
        self.cover = QLabel()  # playlist/album art from Spotify, when there is one
        self.cover.setFixedSize(40, 40)
        self.cover.hide()
        acts = QHBoxLayout()
        acts.addWidget(self.cover)
        acts.addWidget(self.summary, 1)
        acts.addWidget(self.bar)
        acts.addWidget(self.cancel_btn)
        btns = FlowLayout()  # side by side; in a narrow window the last ones go to a second line, never overlap
        self.clear_btn = QPushButton(tr("Limpar playlist"))
        self.clear_btn.setObjectName("Ghost")
        self.clear_btn.setToolTip(tr("Tira a playlist e os resultados da tela (nada é apagado da biblioteca)"))
        self.clear_btn.clicked.connect(lambda: (self.set_items([], ""), self._show_details()))
        self.again_btn = QPushButton(tr("Atualizar playlist"))
        self.again_btn.setIcon(icon("refresh-cw", color(theme, "text"), 16))
        self.again_btn.setToolTip(tr("Monta a playlist de novo com os mesmos filtros: aparecem outras músicas do Chorus Encore"))
        self.again_btn.hide()
        btns.addWidget(self.again_btn)
        self.all_btn = QPushButton(tr("Selecionar tudo"))
        self.all_btn.setObjectName("Ghost")
        self.all_btn.setToolTip(tr("Marca todas as músicas que têm chart encontrado (para baixar todas de uma vez)"))
        self.all_btn.clicked.connect(lambda: self.check_all(not self._all_checked()))  # one button: marks or unmarks
        btns.addWidget(self.all_btn)
        self.gen_missing_btn = QPushButton(tr("Gerar com IA as sem chart"))
        self.gen_missing_btn.setObjectName("Ghost")  # lights up when songs with no chart are marked
        self.gen_missing_btn.setToolTip(tr("Manda para o Gerador de charts IA todas as músicas que nenhuma fonte tem.\n"
                                        "Lá você escolhe o áudio de cada uma; a lista aparece nas duas páginas."))
        self.gen_missing_btn.clicked.connect(lambda: self.generate_missing.emit(self.missing()))
        # select → install the marked → AI for the marked ones with no chart → more songs → clear → settings
        btns.addWidget(self.install_btn)
        btns.addWidget(self.gen_missing_btn)
        self.related_btn = QPushButton(tr("Encontrar músicas relacionadas"))
        self.related_btn.setObjectName("Primary")  # purple when there are songs to start from
        self.related_btn.setToolTip(tr("Completa a lista com músicas dos mesmos artistas e de artistas parecidos (Deezer),\n"
                                    "até 100 músicas. Só quando você clica."))
        btns.addWidget(self.related_btn)
        btns.addWidget(self.clear_btn)
        btns.addWidget(self.prefs_btn)  # the gear, last
        for b in (self.find_btn, self.auto_btn):  # the search runs by itself; no automatic mode
            b.setParent(self)
            b.hide()
        btns.addStretch(1)

        self.table = QTableWidget(0, len(COLUMNS))
        sortable(self.table, lambda: [self.items])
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
        for col, w in enumerate((36, CELL_W, 190, 140, 70, 130, 180, 80, 80, 130)):
            self.table.setColumnWidth(col, w)
        from .widgets import check_column, fixed_lead

        check_column(self.table, 0, lambda: self.all_btn.click())
        fixed_lead(self.table, (0, 1))  # checkbox, cover and ▶: one block, never resized
        from .widgets import FitColumns

        # Título, Artista, Situação and Chart share what is left: every column in sight, no sideways bar
        # (narrow: Confiança, Duração and Guitarra hide first; they are in the song's card too)
        self._fit = FitColumns(self.table, {2: 3, 3: 2, 5: 2, 6: 3, 9: 2}, minimum=80, drop=(7, 8, 4, 6))
        h.moveSection(h.visualIndex(9), h.visualIndex(3) + 1)
        self.table.cellClicked.connect(self._anime_cell)
        self.table.itemSelectionChanged.connect(self._show_details)
        self.table.itemSelectionChanged.connect(self._update_buttons)  # "relacionadas" lights with a selection
        self.table.cellClicked.connect(lambda r, c: c == 0 and r < len(self.items)
                                       and self.items[r].state in (IN_LIBRARY, INSTALLED)
                                       and say_box_locked(self.table, r, 0))
        self.table.cellClicked.connect(lambda r, c: c == 3 and r < len(self.items) and self.items[r].query.artists
                                       and over_text(self.table, self.table.model().index(r, c))
                                       and self.artist_requested.emit(self.items[r].query.artists[0]))
        self.table.itemChanged.connect(self._check_changed)

        self.details = QTextBrowser()
        self.cands = QListWidget()  # takes the height left under the card (the card comes first)
        self.cands.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Ignored)
        self.cands.setMinimumHeight(100)  # two options at least
        self.cand_cells: list[tuple[str, object]] = []  # (play key, SongCell) of the options shown
        self.cands.setToolTip(tr("Clique em uma opção para ver tudo sobre ela no cartão"))
        self.use_btn = QPushButton(tr("Trocar para o chart selecionado"))
        self.use_btn.setToolTip(tr("Troca o chart escolhido desta música pelo selecionado na lista acima e marca a "
                                "música;\ndepois clique em “Instalar marcadas”."))
        self.use_btn.clicked.connect(self._use_candidate)
        self.ai_note = QPushButton(tr("Gerar chart com IA…"))
        self.ai_note.setIcon(icon("sparkles", color(theme, "text"), 16))  # shown only when no chart was found
        self.ai_note.setToolTip(tr("Nenhuma fonte tem chart desta música.\nAbre o Gerador de charts IA com o título e "
                                "o artista preenchidos."))
        self.right = right = QWidget()
        right.setMinimumWidth(320)
        rl = QVBoxLayout(right)
        rl.setContentsMargins(0, 0, 0, 0)
        rl.addWidget(self.details, 0)
        self.cands_label = QLabel(tr("Outras opções encontradas:"))
        self.cands_label.setStyleSheet("font-size: 17px; font-weight: 600;")  # seen at once, as a section title
        self.cands_label.setWordWrap(True)
        rl.addWidget(self.cands_label)
        rl.addWidget(self.cands, 1)
        rl.addWidget(self.use_btn)
        rl.addWidget(self.ai_note)
        self.video_of = lambda folder: None  # MainWindow: folder name -> library song (or None)
        self.video_btn = video_button(theme)
        self.video_btn.clicked.connect(lambda: self.selected() and self.video_requested.emit(
            self.selected().library_folder or self.selected().installed_folder))
        rl.addWidget(self.video_btn)

        left = QWidget()  # the buttons sit over the list only: the side panel gets the full height
        ll = QVBoxLayout(left)
        ll.setContentsMargins(0, 0, 0, 0)
        ll.addLayout(btns)
        ll.addWidget(self.prefs_row)
        ll.addWidget(self.table, 1)
        split = QSplitter()
        split.setChildrenCollapsible(False)
        split.addWidget(left)
        right.hide()  # details only with a song selected

        from .widgets import STEP_NUM

        def step(n: str, text: str) -> QLabel:
            lab = QLabel(tr("<span style='color:{0}'>{1}</span>&nbsp; {2}").format(color(theme, 'accent'), STEP_NUM.format(n), tr_live(text)))
            lab.setObjectName("SectionTitle")
            lab.setStyleSheet("font-size: 18px;")
            return lab

        self.empty = QLabel(tr("Cole o link da playlist e clique em Importar."))
        self.empty.setToolTip(tr("O programa compara com a sua biblioteca, procura o melhor chart de cada música que "
                              "falta\n(guitarra nas 4 dificuldades primeiro) e instala só o que você marcar."))
        self.empty.setObjectName("Muted")
        self.empty.setWordWrap(True)
        self.list_box = QWidget()
        lb = QVBoxLayout(self.list_box)
        lb.setContentsMargins(0, 0, 0, 0)
        lb.addLayout(acts)
        lb.addWidget(split, 1)

        outer = QHBoxLayout(self)  # the side panel runs from the top of the tab: the card has the full height
        outer.setContentsMargins(40, 14, 40, 8)
        outer.setSpacing(18)
        body = QWidget()
        outer.addWidget(body, 1)
        outer.addWidget(right)
        right.setFixedWidth(PANEL_W)
        lay = QVBoxLayout(body)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(10)
        head = QHBoxLayout()  # title and the link on one line (no step titles: the screen goes to the list)
        head.setSpacing(16)
        head.addWidget(title)
        link_box = QWidget()  # (the flow row wraps inside its own box)
        link_box.setLayout(row)
        head.addWidget(link_box, 1)
        lay.addLayout(head)
        lay.addWidget(self.resume_btn, 0, Qt.AlignLeft)  # its own line: the link keeps its width beside the card
        lay.addWidget(self.spotify_info)
        lay.addWidget(self.empty)
        lay.addWidget(self.list_box, 1)
        self.stretch_end = QWidget()
        lay.addWidget(self.stretch_end, 1)
        self._filling = False
        self._update_buttons()
        self.details.setHtml(self._muted("Selecione uma música para ver os detalhes."))
        self._update_summary()  # starts empty: one hint line, no empty table or disabled buttons

    def _muted(self, text: str) -> str:
        return f"<p style='color:{color(self.theme, 'muted')}'>{html.escape(tr_live(text))}</p>"

    # ------------------------------------------------------------ list

    def set_cover(self, data: bytes) -> None:
        pm = QPixmap()
        if data and pm.loadFromData(data):
            dpr = self.devicePixelRatioF()
            pm = pm.scaled(int(40 * dpr), int(40 * dpr), Qt.KeepAspectRatioByExpanding, Qt.SmoothTransformation)
            pm.setDevicePixelRatio(dpr)
            self.cover.setPixmap(pm)
        self.cover.setVisible(not pm.isNull())

    def set_items(self, items: list[ImportItem], name: str) -> None:
        if name != getattr(self, "list_name", None):
            self.table.scrollToTop()  # another playlist: from the top
        seen, unique = set(), []
        for it in items:  # the same song twice in a playlist (seen with "Headlock"): shown and installed once
            key = (" ".join(it.query.title.lower().split()), " ".join(a.lower() for a in it.query.artists[:1]))
            if key not in seen:
                seen.add(key)
                unique.append(it)
        self.items = items = unique
        self.list_name = name
        self.fill()
        self.list_set.emit()

    def fill(self) -> None:
        self.spotify_info.setVisible(not self.items)  # a list loaded: that line gives its room to the list
        self.table.setRowCount(len(self.items))
        for row in range(len(self.items)):
            self._set_row(row)
        self._update_summary()
        self._show_details()

    def _key(self, it) -> str:
        return play_key(it.query.title, it.query.artists[0] if it.query.artists else "")

    def set_playing(self, key: str) -> None:
        """Highlights the song the player is playing ("" = none)."""
        self.playing = key
        for k, cell in getattr(self, "cand_cells", []):
            cell.set_playing(bool(key) and k == key)
        self._filling = True  # painting is not a check change
        try:
            for row, it in enumerate(self.items):
                mark_row(self.table, row, bool(key) and self._key(it) == key, self.theme, 1)
        finally:
            self._filling = False

    def refresh_row(self, row: int) -> None:
        self._set_row(row)
        self._update_summary()
        if row == self.table.currentRow():
            self._show_details()

    def _anime_cell(self, row: int, col: int) -> None:
        q = self.items[row].query if row < len(self.items) else None
        if col == 9 and q and q.official.get("anime_name") and over_text(self.table, self.table.model().index(row, col)):
            self.anime_requested.emit(q.official["anime_name"], q.title, q.artists[0] if q.artists else "")

    def set_anime(self, it) -> None:
        """The anime of a song, known now: only its column (and the count over the list)."""
        row = next((i for i, x in enumerate(self.items) if x is it), -1)
        if row >= 0 and self.table.item(row, 9) is not None:
            self._filling = True
            self._anime_item(row, it.query)
            self._filling = False
            self._update_summary()

    def _anime_item(self, row: int, q) -> None:
        from .design import anime_color

        name = q.official.get("anime_name", "")
        cell = QTableWidgetItem(name)
        cell.setForeground(QColor(anime_color(self.theme)))
        f = cell.font()
        f.setWeight(QFont.DemiBold)
        cell.setFont(f)
        if name:
            cell.setToolTip(tr("Ver as músicas de {0} no Modo Anime").format(name))
        self.table.setItem(row, 9, cell)

    def _set_row(self, row: int) -> None:
        self._filling = True
        try:
            it = self.items[row]
            q, c = it.query, it.chosen
            check = QTableWidgetItem()
            # songs with a chart (to install) and songs without one (to send to the AI generator)
            can = (c is not None and it.state in (FOUND, REVIEW, FAILED)) or it.state == MISSING
            check.setFlags((Qt.ItemIsUserCheckable | Qt.ItemIsEnabled | Qt.ItemIsSelectable) if can
                           else Qt.ItemIsEnabled | Qt.ItemIsSelectable)
            check.setCheckState(Qt.Checked if it.checked and can else Qt.Unchecked)
            self.table.setItem(row, 0, check)
            state = STATE_PT.get(it.state, it.state)
            if it.state == PENDING and str(self.busy).startswith("Procurando"):
                state = "Procurando…"  # with its turning ring (SpinDelegate) until the answer comes
            if it.state == IN_LIBRARY:
                chart = it.library_folder
            elif it.state == INSTALLED:
                chart = it.installed_folder
            from ..generate.chartgen import is_ai_folder

            made_by_ai = it.state in (IN_LIBRARY, INSTALLED) and is_ai_folder(chart)
            if made_by_ai:
                state = "Gerada com IA"  # in blue: the AI made this chart
            else:
                chart = f"{c.artist} - {c.name}" if c else it.message  # e.g. "Na fila do Gerador IA"
            cell = SongCell(self.theme, "Tocar" if it.state in (IN_LIBRARY, INSTALLED) else
                            "Ouvir uma prévia (30 s, sem baixar)")
            cell.play.connect(lambda it=it: self.preview_requested.emit(it))
            self.images.attach(cell, (c.art_url if c else "") or q.art_url, q.title)
            self.table.setCellWidget(row, 1, cell)
            vals = ["", q.title, ", ".join(q.artists), _dur(q.duration_ms), state, chart,
                    f"{c.confidence}%" if c and it.state not in (IN_LIBRARY,) else "",
                    (" ".join(ch if ch in c.guitar else "·" for ch in "EMHX") if c.guitar else "—") if c else ""]
            for col, v in enumerate(vals, start=1):
                cell = QTableWidgetItem(v)
                if col in (1, 4, 7, 8):
                    cell.setTextAlignment(Qt.AlignLeft | Qt.AlignVCenter)
                if col == 3 and q.artists:
                    f = cell.font()
                    f.setUnderline(True)
                    cell.setFont(f)
                    cell.setToolTip(tr('Ver todas as músicas de {0} que têm chart').format(q.artists[0]))
                if col == 5:
                    cell.setForeground(QColor(color(self.theme, "info" if made_by_ai
                                                    else STATE_COLOR.get(it.state, "muted"))))
                    tip = "\n".join(x for x in (it.message, it.video, it.lyrics) if x)
                    if tip:
                        cell.setToolTip(tip)
                self.table.setItem(row, col, cell)
            self._anime_item(row, q)
            if self.playing:
                mark_row(self.table, row, self._key(it) == self.playing, self.theme, 1)
        finally:
            self._filling = False

    def check_all(self, on: bool) -> None:
        for row in range(self.table.rowCount()):
            cell = self.table.item(row, 0)
            if cell is not None and cell.flags() & Qt.ItemIsUserCheckable:
                cell.setCheckState(Qt.Checked if on else Qt.Unchecked)

    def _all_checked(self) -> bool:
        cells = [self.table.item(r, 0) for r in range(self.table.rowCount())]
        cells = [c for c in cells if c is not None and c.flags() & Qt.ItemIsUserCheckable]
        return bool(cells) and all(c.checkState() == Qt.Checked for c in cells)

    def _sync_all_btn(self) -> None:
        on = self._all_checked()
        self.all_btn.setText(tr("Limpar seleção" if on else "Selecionar tudo"))
        self.all_btn.setToolTip(tr("Desmarca todas as músicas" if on else
                                "Marca todas as músicas que têm chart encontrado (para baixar todas de uma vez)"))

    def _check_changed(self, cell) -> None:
        if self._filling or cell.column() != 0:
            return
        it = self.items[cell.row()]
        it.checked = cell.checkState() == Qt.Checked
        self._update_summary()

    def mark_generator(self, titles: set[str], text: str) -> None:
        """Shows here what happens to the songs sent to the generator."""
        for it in self.items:
            if it.state == MISSING and it.query.title in titles:
                it.message = tr_live(text)
        self.fill()

    def missing(self) -> list[tuple[str, str]]:
        """Songs no source has: the marked ones, or all of them when none is marked."""
        return [(it.query.title, ", ".join(it.query.artists)) for it in self.items
                if it.state == MISSING and it.checked]

    def fetch_covers(self, lookup) -> None:
        """Fills the covers the list did not bring (lookup: song link -> image URL), in the background."""
        from concurrent.futures import ThreadPoolExecutor

        self._cover_gen = getattr(self, "_cover_gen", 0) + 1
        gen, items = self._cover_gen, list(self.items)
        todo = [(i, it.query) for i, it in enumerate(items) if not it.query.art_url]
        if not todo:
            return
        if not hasattr(self, "_cover_pool"):
            self._cover_pool = ThreadPoolExecutor(6)
            self._cover_got.connect(self._cover_arrived)

        def one(i, q):
            if gen != self._cover_gen:
                return  # another list was loaded meanwhile
            url = lookup(q)
            if url:
                q.art_url = url  # on the song itself: right even after the list is sorted
                self._cover_got.emit(gen, i, url)

        for i, q in todo:
            self._cover_pool.submit(one, i, q)

    def _cover_arrived(self, gen: int, _row: int, url: str) -> None:
        if gen != self._cover_gen:
            return  # another list was loaded meanwhile
        row = next((r for r, it in enumerate(self.items) if it.query.art_url == url), -1)  # its row now (sorting)
        if row < 0:
            return
        cell = self.table.cellWidget(row, 1)
        if cell is not None and not (self.items[row].chosen and self.items[row].chosen.art_url):
            self.images.attach(cell, url)

    def _update_summary(self) -> None:
        self._sync_all_btn()
        n = len(self.items)
        k = sum(1 for it in self.items if it.checked and it.state == MISSING)
        self.gen_missing_btn.setText(tr("Gerar com IA as marcadas sem chart") + (f" ({k})" if k else ""))
        self.list_box.setVisible(bool(n))
        self.empty.setVisible(not n)
        for w in (self.all_btn, self.install_btn, self.related_btn):  # nothing to act on yet
            w.setVisible(bool(n))
        self.gen_missing_btn.hide()  # the song's card has "Gerar com IA"; no bulk button here
        self.stretch_end.setVisible(not n)
        self.summary.setVisible(bool(n))  # empty: the hint line says it already
        if not n:
            self.summary.setText(tr("Nenhuma lista carregada."))
        else:
            count = {}
            for it in self.items:
                count[it.state] = count.get(it.state, 0) + 1
            parts = [f"{v} {STATE_PT[k].lower()}" for k, v in count.items()]
            self.summary.setText(tr('<b>{0}</b> · {1} músicas').format(html.escape(self.list_name), n)
                                 + (tr(" · {0} de anime").format(k) if (k := sum(bool(
                                     i.query.official.get("anime_name")) for i in self.items)) else ""))
            self.summary.setToolTip(", ".join(parts))
        self._update_buttons()

    def _update_buttons(self) -> None:
        idle = not self.busy
        self.read_btn.setEnabled(idle)
        self.with_video.setEnabled(idle)
        self.with_lyrics.setEnabled(idle)
        self.file_btn.setEnabled(idle)
        self.find_btn.setEnabled(idle and any(it.state not in (IN_LIBRARY, INSTALLED) for it in self.items))
        self.install_btn.setEnabled(not str(self.busy).startswith("Instalando")
                                    and any(it.checked and it.chosen for it in self.items))
        self.gen_missing_btn.setEnabled(any(it.checked and it.state == MISSING for it in self.items))
        self.related_btn.setEnabled(idle and bool(self.related_seeds()))
        self.auto_btn.setEnabled(idle and any(it.state not in (IN_LIBRARY, INSTALLED) for it in self.items))
        # one highlighted button: the next step of the usual way (paste link → find charts → install marked)
        can_install = self.install_btn.isEnabled()
        searching = any(it.state == PENDING for it in self.items)
        nxt = (self.install_btn if can_install else self.gen_missing_btn if self.gen_missing_btn.isEnabled()
               else self.read_btn if not self.items else None)
        for b, quiet in ((self.read_btn, ""), (self.install_btn, ""), (self.gen_missing_btn, "Ghost")):
            name = "Primary" if b is nxt else quiet
            if b.objectName() != name:
                b.setObjectName(name)
                b.style().unpolish(b)
                b.style().polish(b)
        self.resume_btn.setEnabled(idle)
        self.cancel_btn.setVisible(bool(self.busy))
        self.clear_btn.setVisible(bool(self.items))
        self.clear_btn.setEnabled(idle)
        self.bar.setVisible(False)  # the Central's bar below says it: never a second, bare bar on the page

    def show_resume(self, pending: int) -> None:
        self.resume_btn.setVisible(pending > 0)
        self.resume_btn.setText(tr('Retomar lista anterior ({0} por resolver)').format(pending))

    def ask_auto_options(self, todo: int, opts: dict, preset_label: str, space_note: str) -> dict | None:
        """Preferences for automatic mode; None when cancelled."""
        from PySide6.QtWidgets import QDialog, QDialogButtonBox

        dlg = QDialog(self)
        dlg.setWindowTitle(tr("Modo automático"))
        lay = QVBoxLayout(dlg)
        info = QLabel(tr('{0} música(s) da lista ainda não estão na biblioteca. O programa vai procurar as charts, instalar só os resultados claros (nota 85 ou mais) e deixar os duvidosos para você conferir. Músicas já instaladas são ignoradas. Se uma falhar, as outras continuam; sem vídeo ou sem letra a música é instalada do mesmo jeito.').format(todo))
        info.setWordWrap(True)
        lay.addWidget(info)
        diffs = QCheckBox(tr("Preferir charts com as 4 dificuldades (Fácil, Médio, Difícil e Expert)"))
        diffs.setChecked(bool(opts.get("all_difficulties", True)))
        video = QCheckBox(tr('Adicionar videoclipe ({0})').format(preset_label))
        video.setChecked(bool(opts.get("video")))
        lyrics = QCheckBox(tr("Adicionar letras sincronizadas"))
        lyrics.setChecked(bool(opts.get("lyrics")))
        ai = QCheckBox(tr("Gerar charts com IA quando não houver nenhum (disponível na Etapa 5)"))
        ai.setEnabled(False)
        for w in (diffs, video, lyrics, ai):
            lay.addWidget(w)
        space = QLabel(space_note + ("\n\nModo de simulação ligado: nada será gravado." if opts.get("simulation")
                                     else ""))
        space.setObjectName("Muted")
        space.setWordWrap(True)
        lay.addWidget(space)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.button(QDialogButtonBox.Ok).setText(tr("Iniciar"))
        bb.button(QDialogButtonBox.Cancel).setText(tr("Cancelar"))
        bb.accepted.connect(dlg.accept)
        bb.rejected.connect(dlg.reject)
        lay.addWidget(bb)
        if not dlg.exec():
            return None
        self.with_video.setChecked(video.isChecked())
        self.with_lyrics.setChecked(lyrics.isChecked())
        return {"all_difficulties": diffs.isChecked(), "video": video.isChecked(), "lyrics": lyrics.isChecked()}

    def set_busy(self, what: str, total: int = 0) -> None:
        searching = str(self.busy).startswith("Procurando") != str(what).startswith("Procurando")
        self.busy = what
        if searching:  # "Procurando…" (with its ring) on the rows still waiting, or back to "Pendente"
            for row, it in enumerate(self.items):
                if it.state == PENDING and row < self.table.rowCount():
                    self._set_row(row)
        if what:
            self.bar.setRange(0, total)
            self.bar.setValue(0)
            self.bar.setFormat(f"{tr_live(what)} {tr('%v de %m')}" if total else tr_live(what))
        self._update_buttons()

    def set_spotify_info(self, client_id: str = "", connected: bool = False) -> None:
        """One short notice: the program imports what the public page shows, and that is all."""
        self.spotify_info.setText(tr("Aviso: só é possível ler as 100 primeiras músicas da playlist."))
        self.spotify_info.setToolTip(tr("Aceita links do Spotify, do Deezer e do YouTube."))

    # ------------------------------------------------------------ details

    def related_seeds(self) -> list[ImportItem]:
        """The songs "Encontrar músicas relacionadas" starts from: the ticked ones, else the selected rows."""
        ticked = [it for it in self.items if it.checked]
        rows = sorted({i.row() for i in self.table.selectedIndexes()})
        return ticked or [self.items[r] for r in rows if r < len(self.items)]

    def selected(self) -> ImportItem | None:
        r = self.table.currentRow()
        return self.items[r] if 0 <= r < len(self.items) else None

    def _show_details(self) -> None:
        it = self.selected()
        self.cands.clear()
        self.cand_cells = []
        self.use_btn.setEnabled(False)
        self.ai_note.setVisible(False)  # the song's card already has "Gerar com IA"
        self.right.setVisible(bool(it))
        lib = self.video_of(it.library_folder or it.installed_folder) if it and (
            it.library_folder or it.installed_folder) else None
        self.video_btn.setVisible(bool(lib and not lib.get("video_file")))
        if not it:
            return
        e = html.escape
        muted = color(self.theme, "muted")
        q = it.query
        rows = [("Título", q.title), ("Artista", ", ".join(q.artists)), ("Álbum", q.album),
                ("Ano", q.year), ("Duração", _dur(q.duration_ms)), ("ISRC", q.isrc), ("Link original", q.link),
                ("Nomes pesquisados", " · ".join(q.titles)), ("Artista como", " · ".join(q.artist_names)),
                ("Nome oficial", (q.official.get("title", "") + (f" ({q.official.get('source', 'MusicBrainz')})" if q.official.get("title") else ""))),
                ("Versão pedida", ", ".join(q.versions)), ("Observações", ", ".join(q.notes)),
                ("Situação", STATE_PT.get(it.state, it.state)), ("Mensagem", it.message), ("Vídeo", it.video or (("sim" if lib.get("video_file") else "não") if lib else "")),
                ("Letra", it.lyrics),
                ("Pasta na biblioteca", it.library_folder or it.installed_folder)]
        table = "".join(f"<tr><td style='color:{muted};padding-right:10px'>{tr_live(k)}</td><td>{e(str(v))}</td></tr>"
                        for k, v in rows if v)
        extra = ""
        c = it.chosen
        if c:
            extra = (f"<h3>Chart escolhido — {c.confidence}%</h3><p>{e(c.artist)} - {e(c.name)}"
                     f"{' (' + e(c.charter) + ')' if c.charter else ''}</p>" + difficulty_grid(c, self.theme) +
                     f"<p style='color:{muted}'>" + " · ".join(x for x in (
                         "com letra" if c.has_lyrics else "sem letra", "com vídeo" if c.has_video else "",
                         c.album, c.year) if x) + "</p><ul>" +
                     "".join(f"<li>{e(x)}</li>" for x in c.reasons) + "</ul>")
        if it.find:
            if it.find.errors:
                extra += "<p style='color:%s'>%s</p>" % (color(self.theme, "aviso"), e("; ".join(it.find.errors)))
            extra += f"<p style='color:{muted}'>Buscas feitas: {e(' · '.join(it.find.searches))}</p>"
            for r in it.find.candidates:
                li = QListWidgetItem(f"{r.confidence}% · {r.artist} - {r.name} · {r.charter or '?'} · "
                                     f"guitarra {r.guitar or '—'}" + (f" · {', '.join(r.versions)}" if r.versions else ""))
                li.setData(Qt.UserRole, r)
                self.cands.addItem(li)
                self._cand_row(li, r)
            self.use_btn.setEnabled(bool(it.find.candidates) and it.state not in (INSTALLED, IN_LIBRARY))
        many = bool(it.find and len(it.find.candidates) >= 2)  # one chart only: nothing to choose between
        for w in (self.cands_label, self.cands, self.use_btn):  # no options: more room for the card
            w.setVisible(many)
        self.details.setHtml(f"<h2 style='margin-bottom:2px'>{e(q.title)}</h2><table>{table}</table>{extra}")

    def _cand_row(self, li, r) -> None:
        """Each option gets its cover and a play button: listen before choosing."""
        row = QWidget()
        lay = QHBoxLayout(row)
        lay.setContentsMargins(0, 2, 4, 2)
        cell = SongCell(self.theme, "Ouvir uma prévia desta opção (30 s, sem baixar)")
        cell.setFixedWidth(CELL_W)
        cell.play.connect(lambda r=r: self.candidate_preview.emit(r))
        self.images.attach(cell, r.art_url, r.name)
        full = li.text()
        room = PANEL_W - CELL_W - 44
        col = QVBoxLayout()
        col.setSpacing(1)
        for txt, css in ((f"{r.artist} - {r.name}", "font-weight: 600;"),
                         (f"{r.confidence}% · {r.charter or '?'} · guitarra {r.guitar or '—'}"
                          + (f" · {', '.join(r.versions)}" if r.versions else ""),
                          f"color: {color(self.theme, 'muted')}; font-size: 12px;")):
            lab = QLabel()
            lab.setStyleSheet(css)
            lab.setText(lab.fontMetrics().elidedText(txt, Qt.ElideRight, room))
            col.addWidget(lab)
        lay.addWidget(cell)
        lay.addLayout(col, 1)
        li.setText("")
        li.setToolTip(full)
        row.setToolTip(full)
        li.setSizeHint(QSize(0, 54))
        self.cands.setItemWidget(li, row)
        key = play_key(r.name, r.artist)
        if self.playing and key == self.playing:
            cell.set_playing(True)
        self.cand_cells.append((key, cell))

    def _use_candidate(self) -> None:
        it, li = self.selected(), self.cands.currentItem()
        if not it or not li:
            return
        same = it.chosen is li.data(Qt.UserRole)
        it.chosen = li.data(Qt.UserRole)
        it.state = FOUND  # picked by the user: that is the answer
        it.checked = True
        self.refresh_row(self.table.currentRow())
        c = it.chosen
        self.notice.emit(("Esse já era o chart escolhido" if same else f"Chart trocado para {c.artist} - {c.name}") +
                         ". A música está marcada: clique em “Instalar marcadas” para baixar.")


def load_file_items(path: str) -> list[ImportItem]:
    return [ImportItem(q) for q in read_list(path)]


def choose_file(parent) -> str:
    path, _ = QFileDialog.getOpenFileName(parent, tr("Abrir lista de músicas"), "",
                                          "Listas (*.csv *.tsv *.txt *.json);;Todos os arquivos (*)")
    return path


__all__ = ["ImportPage", "Job", "load_file_items", "choose_file", "SpotifyClient", "check_library", "install_item"]
