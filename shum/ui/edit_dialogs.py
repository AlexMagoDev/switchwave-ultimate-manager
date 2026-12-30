"""Metadata editing and the Japanese-title fix: preview first, write only on confirmation."""

from __future__ import annotations

from ..i18n import tr, tr_live

import html
import threading

from PySide6.QtCore import QEvent, QObject, QPoint, QRect, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QFont, QPainter
from PySide6.QtWidgets import (
    QAbstractItemView, QDialog, QDialogButtonBox, QFormLayout, QFrame, QHBoxLayout, QHeaderView, QLabel, QLineEdit,
    QPushButton, QStyle, QStyledItemDelegate, QTableWidget, QTableWidgetItem, QTextBrowser, QVBoxLayout, QWidget,
)

from ..formats.songini import ANIME_KEY, LAST_MARK, with_anime
from ..library.edit import EDITABLE, LABELS_PT, IniPlan, is_last, plan_ini_edit, plan_anime_name, plan_last, plan_title_fix
from ..matching.japanese import ORIGINAL_ARTIST_KEY, ORIGINAL_NAME_KEY, ROMAJI_SOURCE_KEY, needs_fix, to_ascii
from .widgets import tick_item


def plans_html(plans: list[IniPlan], simulate: bool) -> str:
    e = html.escape
    rows = []
    for p in plans:
        if p.error:
            rows.append(f"<tr><td>{e(p.song_label)}</td><td colspan=3 style='color:#ff5d5d'>{e(p.error)}</td></tr>")
        for k, v in p.changes.items():
            rows.append(f"<tr><td>{e(p.song_label)}</td><td>{e(LABELS_PT.get(k, k))}</td>"
                        f"<td>{e(p.old_values.get(k, '') or '—')}</td><td><b>{e(v)}</b></td></tr>")
    head = ("<p><b>Modo de simulação ligado:</b> nada será gravado.</p>" if simulate else
            "<p>Só o song.ini é alterado; pastas não são renomeadas.</p>")
    created = sum(1 for p in plans if p.changes and p.old_sha1 is None)
    if created:
        head += f"<p>{created} música(s) não têm song.ini: um novo será criado.</p>"
    return head + (tr("<table cellpadding=4><tr><th align=left>Música</th><th align=left>Campo</th>"
                   "<th align=left>Atual</th><th align=left>Novo</th></tr>") + "".join(rows) + "</table>")


class ConfirmDialog(QDialog):
    def __init__(self, parent, title: str, plans: list[IniPlan], simulate: bool):
        super().__init__(parent)
        self.setWindowTitle(title)
        self.resize(760, 460)
        view = QTextBrowser()
        view.setHtml(plans_html(plans, simulate))
        n = sum(1 for p in plans if p.changes and not p.error)
        buttons = QDialogButtonBox()
        ok = buttons.addButton(("Simular" if simulate else "Aplicar") + f" ({n})", QDialogButtonBox.AcceptRole)
        ok.setObjectName("Primary")
        ok.setEnabled(n > 0)
        buttons.addButton(tr("Cancelar"), QDialogButtonBox.RejectRole)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        lay = QVBoxLayout(self)
        lay.addWidget(view)
        lay.addWidget(buttons)


class EditMetadataDialog(QDialog):
    def __init__(self, parent, song: dict):
        super().__init__(parent)
        self.song = song
        self.setWindowTitle(tr("Editar metadados"))
        self.fields: dict[str, QLineEdit] = {}
        form = QFormLayout()
        current = {"name": song["name"], "artist": song["artist"], "album": song["album"], "year": song["year"],
                   "genre": song["genre"], "charter": song["charter"]}
        self.current = {**current, ANIME_KEY: (song.get("ini_values") or {}).get(ANIME_KEY, "")}  # after the title
        for k in (*EDITABLE, ANIME_KEY):
            w = QLineEdit(self.current[k])
            self.fields[k] = w
            form.addRow(LABELS_PT[k], w)
        info = QLabel(tr("Você verá uma prévia antes de gravar."))
        info.setObjectName("Muted")
        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.button(QDialogButtonBox.Ok).setText(tr("Ver prévia"))
        buttons.button(QDialogButtonBox.Cancel).setText(tr("Cancelar"))
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        lay = QVBoxLayout(self)
        lay.addWidget(QLabel(f"<b>{html.escape(song['folder_name'])}</b>"))
        lay.addLayout(form)
        lay.addWidget(info)
        lay.addWidget(buttons)
        self.resize(520, 0)

    def plan(self) -> IniPlan:
        changes = {k: w.text().strip() for k, w in self.fields.items()}
        changes = {k: v for k, v in changes.items() if v != self.current[k]}
        if ANIME_KEY in changes:
            changes.setdefault("name", self.fields["name"].text().strip())
        return plan_ini_edit(self.song["folder"], changes)


class TitleFixDialog(QDialog):
    """Lists songs whose title the game would show as '?', with the proposed in-game name
    in an editable cell (automatic romaji can be wrong)."""

    COLS = ("Pasta", "Título original", "Nome no jogo", "Artista original", "Artista no jogo", "Observação")

    def __init__(self, parent, songs: list[dict]):
        super().__init__(parent)
        self.setWindowTitle(tr("Tornar títulos legíveis no jogo"))
        self.resize(1100, 560)
        self.rows: list[tuple[dict, IniPlan]] = []
        for s in songs:
            p = plan_title_fix(s)
            if p and p.changes:
                self.rows.append((s, p))
        self.table = QTableWidget(len(self.rows), len(self.COLS))
        self.table.setHorizontalHeaderLabels([tr_live(c) for c in self.COLS])
        self.table.verticalHeader().hide()
        self.table.setSelectionMode(QAbstractItemView.NoSelection)
        for r, (s, p) in enumerate(self.rows):
            vals = [s["folder_name"], p.changes.get(ORIGINAL_NAME_KEY, s["name"]), p.changes.get("name", s["name"]),
                    p.changes.get(ORIGINAL_ARTIST_KEY, s["artist"]), p.changes.get("artist", s["artist"]), p.note]
            for c, v in enumerate(vals):
                it = QTableWidgetItem(v)
                if c not in (2, 4):
                    it.setFlags(it.flags() & ~Qt.ItemIsEditable)
                self.table.setItem(r, c, it)
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        intro = QLabel(
            tr("O Switch Hero mostra kanji e kana como '?'. O nome em romaji vai para o campo exibido pelo jogo e o "
            "original fica guardado no song.ini, para o programa continuar encontrando vídeos, letras e charts. "
            "Pastas não são renomeadas (suas pontuações continuam valendo). Clique duas vezes em "
            "'Nome no jogo' para corrigir. Romaji automático pode errar: confira.")
        )
        intro.setWordWrap(True)
        if not self.rows:
            intro.setText(tr("Nenhuma das músicas escolhidas precisa de correção (ou já foram corrigidas)."))
        buttons = QDialogButtonBox()
        ok = buttons.addButton(tr('Ver prévia ({0})').format(len(self.rows)), QDialogButtonBox.AcceptRole)
        ok.setEnabled(bool(self.rows))
        buttons.addButton(tr("Cancelar"), QDialogButtonBox.RejectRole)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        lay = QVBoxLayout(self)
        lay.addWidget(intro)
        lay.addWidget(self.table, 1)
        lay.addWidget(buttons)

    def plans(self) -> list[IniPlan]:
        out = []
        for r, (s, p) in enumerate(self.rows):
            changes = dict(p.changes)
            edited = False
            for col, key in ((2, "name"), (4, "artist")):
                text = self.table.item(r, col).text().strip()
                if key in changes and text != changes[key]:
                    changes[key], edited = text, True
            if edited:
                changes[ROMAJI_SOURCE_KEY] = "manual"
            bad = [changes[k] for k in ("name", "artist") if k in changes and (not changes[k] or needs_fix(changes[k]))]
            plan = plan_ini_edit(s["folder"], changes, p.note)
            if bad:
                plan.error = "o nome no jogo ainda tem caracteres que o jogo não mostra (ou está vazio)"
            out.append(plan)
        return out


class _TagDelegate(QStyledItemDelegate):
    """A small label: green what is done, orange what is not yet, grey when there is nothing to do."""

    def __init__(self, theme: str, parent=None):
        super().__init__(parent)
        from .design import tc

        self.colors = {"done": tc(theme, "success"), "todo": "#C2410C" if theme == "light" else "#FB923C",
                       "none": tc(theme, "text2")}

    def paint(self, p, opt, idx):  # noqa: N802 (Qt API)
        text, color = idx.data(Qt.DisplayRole), QColor(self.colors.get(idx.data(Qt.UserRole), "#888888"))
        box = QRect(opt.rect.x() + 2, 0, opt.fontMetrics.horizontalAdvance(text) + 20, 24)
        box.moveCenter(QPoint(box.center().x(), opt.rect.center().y()))
        p.save()
        if opt.state & QStyle.State_Selected:
            p.fillRect(opt.rect, opt.palette.highlight())
        if idx.data(Qt.BackgroundRole) is not None:  # the row of the song playing
            p.fillRect(opt.rect, idx.data(Qt.BackgroundRole))
        p.setRenderHint(QPainter.Antialiasing)
        fill = QColor(color)
        fill.setAlpha(38)
        p.setPen(color)
        p.setBrush(fill)
        p.drawRoundedRect(box, 12, 12)
        p.drawText(box, Qt.AlignCenter, text)
        p.restore()


class _Names(QObject):
    """Asks, in the background, from which anime each chart is; the ticked ones first."""

    found = Signal(str, str)  # folder, anime ("" when not certain)

    def __init__(self, namer, todo: dict[str, dict], first):
        super().__init__()
        self.namer, self.todo, self.first = namer, todo, first  # todo: folder -> chart, emptied as it goes
        self._lock = threading.Lock()
        self.stopped = False

    def start(self) -> None:
        for _ in range(2 if self.todo else 0):
            threading.Thread(target=self._run, daemon=True).start()

    def _next(self) -> dict | None:
        with self._lock:
            if self.stopped or not self.todo:
                return None
            folder = next((f for f in self.first() if f in self.todo), None) or next(iter(self.todo))
            return self.todo.pop(folder)

    def _run(self) -> None:
        while (s := self._next()) is not None:
            try:
                name = self.namer.find(s["name"], s["artist"], s.get("album", ""), 5)
            except Exception:  # noqa: BLE001 - offline: the chart goes without the name
                name = ""
            try:
                if not self.stopped:
                    self.found.emit(s["folder"], name)
            except RuntimeError:  # the screen was closed
                return


class AnimeLastView(QWidget):
    """Inside Minha Biblioteca, in place of the list. Anime together at the end of the game's list by artist: what it
    does (before and after, what to do on the console), then the anime; the search finds any other chart. The ticked
    ones go to the end or, when all of them are already there, back among the others; a second button does the same
    with the anime's name after the title. The list shows what is written now, never what would be."""

    apply_requested = Signal()
    closed = Signal()
    name_found = Signal(str, str)  # folder, anime: known only now
    names_requested = Signal()  # the anime's name in the titles (or out of them), nothing changes place
    play_requested = Signal(dict)
    chart_clicked = Signal(dict)  # its card opens beside the list, the same as in the library
    TAG_W = 176
    PLAY, CHECK, ANIME, NAMED = 3, 4, 5, 6  # (shown: CHECK, PLAY, title, artist, ANIME, order, NAMED)

    def __init__(self, songs: list[dict], simulate: bool = False, theme: str = "dark", card: bool = False,
                 namer=None, playing: str = ""):
        """songs: the whole library ("_anime": is one; "_picked": chosen by the user before opening). namer: says
        from which anime a chart is (anime.naming.AnimeNamer)."""
        super().__init__()
        from .design import anime_color, icon, tc

        self.anime_color = QColor(anime_color(theme))
        self.simulate = simulate
        # the ones still mixed first: with some already separated, what is new is seen at once
        self.songs = sorted(songs, key=lambda s: (is_last(s), s["artist"].lower(), (s["name"] or "").lower()))
        intro = QLabel(tr("Esta aba faz duas coisas com os animes na lista do jogo:"))
        intro.setStyleSheet("font-size: 15px; font-weight: 600;")
        join = QLabel(tr("<b>Juntar no fim da lista:</b> no jogo, os animes aparecem misturados com as outras músicas e podem ser "
                         "difíceis de achar. O programa coloca um símbolo (~) na frente do nome do artista, e todos ficam "
                         "juntos no fim da lista."))
        named = QLabel(tr("<b>Pôr nome do anime:</b> ao lado do título, você vê de qual anime é a música, assim: Título (Nome do "
                          "Anime)."))

        # the game's list before and after, the anime rows in colour: understood without reading
        demo = QHBoxLayout()
        demo.setSpacing(10)
        for title, rows in ((tr("Como é hoje"), ("Anime", "Rock", "Anime", "Pop", "Anime", "Metal")),
                            (tr("Como vai ficar"), ("Rock", "Pop", "Metal", "Anime", "Anime", "Anime"))):
            if demo.count():
                arrow = QLabel("→")
                arrow.setStyleSheet("font-size: 28px;")
                demo.addWidget(arrow)
            box = QFrame()
            box.setObjectName("Card")
            cl = QVBoxLayout(box)
            cl.setContentsMargins(12, 8, 12, 8)
            cl.setSpacing(3)
            cl.addWidget(QLabel(f"<b>{title}</b>"))
            for name in rows:
                row = QLabel(tr(name))
                row.setStyleSheet("padding: 2px 10px; border-radius: 6px; " + (
                    "background: #7C3AED; color: #FFFFFF; font-weight: 600;" if name == "Anime" else
                    "background: rgba(128,128,128,0.18);"))
                cl.addWidget(row)
            demo.addWidget(box, 1)

        self.search = QLineEdit(placeholderText=tr("Procurar por chart, artista ou anime…"))
        self.search.setMaximumWidth(520)  # a name fits; no need for the whole screen
        self.search.setClearButtonEnabled(True)
        self.search.addAction(icon("search", tc(theme, "text2"), 16), QLineEdit.LeadingPosition)
        self.search.textChanged.connect(lambda _: self._fill())
        self.all_btn = QPushButton(tr("Marcar todas"))  # one button: with anything ticked it clears
        self.all_btn.clicked.connect(lambda: self._tick_all(not self.on))
        from .song_cell import play_column
        from .widgets import check_column, fixed_lead, sortable

        self.shown: list[dict] = []
        self.table = QTableWidget(0, 7)
        self.table.setHorizontalHeaderLabels([tr("Título"), tr("Artista"), tr("Ordem no jogo"), "", "", tr("Anime"),
                                              tr("Nome no título")])
        self.table.verticalHeader().hide()
        self.table.verticalHeader().setDefaultSectionSize(44)
        self.table.setAlternatingRowColors(True)
        self.table.setShowGrid(False)
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SingleSelection)
        self.table.cellClicked.connect(self._row_clicked)
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        for col in (2, self.NAMED):
            self.table.setItemDelegateForColumn(col, _TagDelegate(theme, self.table))
        sortable(self.table, lambda: [self.shown], skip=(self.PLAY,))  # like every list: sort, resize and drag the columns
        head = self.table.horizontalHeader()
        head.setSectionResizeMode(QHeaderView.Interactive)
        head.setSectionsMovable(True)
        head.setStretchLastSection(True)  # the label takes what the names leave
        self.table.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.table.viewport().installEventFilter(self)
        head.moveSection(head.visualIndex(self.ANIME), 2)
        head.moveSection(head.visualIndex(self.PLAY), 0)
        self.table.setColumnWidth(self.PLAY, 96)
        self.table.setColumnWidth(2, self.TAG_W)
        check_column(self.table, self.CHECK, self.all_btn.click)
        head._auto_cols = {0, 1, self.ANIME}
        fixed_lead(self.table, (self.CHECK, self.PLAY))
        self.playing = playing
        self.table.free_height = True
        self._play = play_column(self.table, self.PLAY, lambda: self.shown, theme, self.play_requested.emit,
                                 lambda: self.playing)
        self.table.itemChanged.connect(self._changed)
        self.on: set[str] = set()
        self.names: dict[str, str] = {}  # folder -> anime, "" when nobody knows for sure
        self.namer, self.finder = namer, None
        self.names_note = QLabel()
        self.names_note.setObjectName("Muted")
        self.name_btn = QPushButton()
        self.name_btn.setObjectName("Primary")
        self.name_btn.clicked.connect(self.names_requested)
        self.ok = QPushButton()
        self.ok.setObjectName("Primary")
        self.ok.clicked.connect(self.apply_requested)
        opts = QHBoxLayout()  # right over the list, on the left: what is done with the ticked ones
        opts.setSpacing(12)
        for w in (self.all_btn, self.ok, self.name_btn, self.names_note):
            opts.addWidget(w)
        opts.addStretch(1)

        missing = QLabel(tr("<b>Não achou um anime?</b> Procure pelo nome na barra acima e marque."))
        note = QLabel(tr("Nada é apagado e suas pontuações continuam. Para desfazer, marque só as que já foram mudadas: o botão "
                         "passa a fazer o contrário."))
        romaji = QLabel(tr("<b>Título em japonês?</b> O jogo não mostra essas letras, então o programa troca por letras "
                           "comuns: さくら vira Sakura."))
        romaji.setToolTip(tr("O título original fica guardado.\nSe o nome novo ficar errado, clique na chart com o botão "
                             "direito, na Biblioteca, e escolha “Editar metadados…”."))
        self.romaji = romaji
        steps = ((tr("<b>1. Marque os animes</b> e clique no botão do que você quer fazer. A mudança é feita direto no cartão SD, "
                     "sem copiar nada."),
                  tr("<b>2. Devolva o cartão ao Switch</b> (antes de tirar, use “Ejetar” no Windows).")) if card else
                 (tr("<b>1. Coloque o cartão SD do Switch no PC:</b> o programa acha as músicas e muda direto nele, sem copiar "
                     "nada."),
                  tr("<b>2. Marque os animes</b> e clique no botão do que você quer fazer.")))
        step1, step2, step3 = (QLabel(t) for t in (
            *steps, tr("<b>3. No jogo do Switch, aperte ZR</b> até aparecer “por ARTISTA” para ver os animes juntos. Pronto!")))
        for lab in (missing, romaji, note, step1, step2, step3, join, named):
            lab.setWordWrap(True)
        for lab in (missing, romaji, note):
            lab.setObjectName("Muted")
        self.back = QPushButton(tr("Voltar à biblioteca"))
        self.back.setIcon(icon("chevron-left", tc(theme, "text"), 16))
        self.back.clicked.connect(self.closed)
        title = QLabel(tr("Juntar animes no fim da lista"))
        title.setObjectName("PageTitle")
        top = QHBoxLayout()
        top.setSpacing(14)
        top.addWidget(self.back)
        top.addWidget(title)
        top.addStretch(1)
        about = self.about = QFrame()
        about.setObjectName("Card")
        text = QVBoxLayout()
        text.setSpacing(6)
        for lab in (intro, join, named, step1, step2, step3, note):
            text.addWidget(lab)
        al = QHBoxLayout(about)
        al.setContentsMargins(18, 14, 18, 14)
        al.setSpacing(24)
        al.addLayout(text, 3)
        al.addLayout(demo, 2)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(40, 14, 40, 8)  # the library's own margins
        lay.setSpacing(10)
        lay.addLayout(top)
        lay.addWidget(about)
        find = QHBoxLayout()
        find.addWidget(self.search, 1)
        find.addStretch(1)
        lay.addLayout(find)
        lay.addLayout(opts)
        self.row = QHBoxLayout()  # the list and, beside it, the card of the chart clicked (LibraryPage.show_anime)
        self.row.setSpacing(0)
        self.row.addWidget(self.table, 1)
        lay.addLayout(self.row, 1)
        lay.addWidget(missing)
        lay.addWidget(romaji)
        self.on = {s["folder"] for s in songs if s.get("_picked")}
        if not self.on and not any(is_last(s) for s in songs):
            self.on = {s["folder"] for s in songs if s.get("_anime")}  # the first time: every anime ticked
        self.listed: set[str] = set(self.on)
        self.load(songs)

    def load(self, songs: list[dict]) -> None:
        """The library, now or after it was read again: the search, the ticks and the names found stay."""
        # the ones still mixed first: with some already separated, what is new is seen at once
        self.songs = sorted(songs, key=lambda s: (is_last(s), s["artist"].lower(), (s["name"] or "").lower()))
        self._fixes: dict[str, IniPlan | None] = {}
        self.at_end = {s["folder"] for s in songs if is_last(s)}
        self.on &= {s["folder"] for s in songs}
        self.listed |= {s["folder"] for s in songs if s.get("_anime")} | self.at_end
        todo = {}
        self.pending: set[str] = set()  # asked, no answer yet
        for s in self.songs:
            folder, own = s["folder"], (s.get("ini_values") or {}).get(ANIME_KEY, "") or s.get("_name") or ""
            if own or not s.get("_anime") or self.namer is None:
                self.names[folder] = own
            elif folder not in self.names:
                known = self.namer.known(s["name"], s["artist"], s.get("album", ""))
                if known is None:
                    todo[folder] = s
                    self.pending.add(folder)
                else:
                    self.names[folder] = known
        if self.finder is not None:
            self.finder.stopped = True
        self._asked = len(todo)
        self.finder = _Names(self.namer, todo, lambda: list(self.on))
        self.finder.found.connect(self._name_found)
        self._siblings()
        self._fill()
        self.finder.start()

    def _siblings(self) -> bool:
        """Nobody knew it, but another chart of the same single or album has its anime."""
        from ..anime.naming import from_siblings

        anime = [s for s in self.songs if s.get("_anime")]
        if any(s["folder"] not in self.names for s in anime):
            return False
        more = from_siblings(anime, self.names)
        self.names.update(more)
        return bool(more)

    def show_card_side(self, on: bool, folder: str = "") -> None:
        """With a card open the explanation folds away: the whole card fits beside the list."""
        self.about.setVisible(not on)
        row = next((r for r, s in enumerate(self.shown) if s["folder"] == folder), -1)
        if on and row >= 0:
            self.table.selectRow(row)
            QTimer.singleShot(0, self.table, lambda: self.table.scrollToItem(self.table.item(row, 0)))

    def _row_clicked(self, row: int, col: int) -> None:
        if col not in (self.CHECK, self.PLAY) and row < len(self.shown):
            self.chart_clicked.emit(self.shown[row])

    def eventFilter(self, obj, ev):  # noqa: N802 (Qt API)
        if ev.type() in (QEvent.Resize, QEvent.Show):
            self._widths()
        return False

    def _widths(self) -> None:
        """Título and Artista as wide as their longest name (less when there is no room, until the user drags one)."""
        hdr = self.table.horizontalHeader()
        hints = getattr(hdr, "_sort_hints", None)
        if hints is None or hints.user_sized or not self.shown:
            return
        fm = self.table.fontMetrics()
        cols = (0, 1, self.ANIME)
        want = [max(110, max(fm.horizontalAdvance(self.table.item(r, c).text()) for r in range(len(self.shown))) + 26)
                for c in cols]
        want[1:] = [min(w, 230) for w in want[1:]]  # eight singers must not push the labels away: two lines
        room = self.table.viewport().width() - self.table.columnWidth(self.CHECK) - self.table.columnWidth(self.PLAY) \
            - self.TAG_W - 150  # (150: "Nome no título")
        if sum(want) > room > 0:  # the longest names go to a second line
            want = [max(110, room * w // sum(want)) for w in want]
        for c, w in zip(cols, want):
            hdr.resizeSection(c, w)
        hdr.resizeSection(2, self.TAG_W)

    def _name_state(self, s: dict) -> tuple[str, str]:
        """(label, colour) of "Nome no título"."""
        folder, own = s["folder"], (s.get("ini_values") or {}).get(ANIME_KEY, "")
        name = self.names.get(folder, "")
        if own or name and with_anime(s["name"], to_ascii(name)) == s["name"]:
            return tr("Já tem"), "done"
        if name:
            return tr("Falta"), "todo"
        return (tr("Procurando…") if folder in self.pending else tr("Não achei") if s.get("_anime") else "—"), "none"

    def _row_texts(self, s: dict) -> dict[int, tuple[str, str]]:
        """Column → (text, colour of a label): what is written now."""
        own, last = (s.get("ini_values") or {}).get(ANIME_KEY, ""), is_last(s)
        return {0: (with_anime(s["name"] or s["folder_name"], own), ""), 1: (s["artist"] or "—", ""),
                2: (tr("No fim da lista") if last else tr("No meio das outras"), "done" if last else "todo"),
                self.ANIME: (self.names.get(s["folder"]) or "—", ""), self.NAMED: self._name_state(s)}

    def _title_tip(self, s: dict) -> str:
        """How the title will be with the anime's name, before any button is pressed."""
        name = s["name"] or s["folder_name"]
        if self._name_state(s)[1] == "todo":
            return tr("Vai ficar assim no jogo: {0}").format(with_anime(name, to_ascii(self.names[s["folder"]])))
        return with_anime(name, (s.get("ini_values") or {}).get(ANIME_KEY, ""))

    def _rename(self) -> None:
        """New answers about the anime: only those two columns."""
        self.table.blockSignals(True)
        for r, s in enumerate(self.shown):
            texts = self._row_texts(s)
            for c in (self.ANIME, self.NAMED):
                it, (text, kind) = self.table.item(r, c), texts[c]
                it.setText(text)
                it.setToolTip(text)
                it.setData(Qt.UserRole, kind)
            self.table.item(r, 0).setToolTip(self._title_tip(s))
        self.table.blockSignals(False)
        self._widths()

    def _name_found(self, folder: str, name: str) -> None:
        self.names[folder] = name
        self.name_found.emit(folder, name)
        self.pending.discard(folder)
        self._siblings()
        self._rename()
        self._buttons()

    def renamed(self) -> tuple[list[dict], bool]:
        """(charts, take the name out?): the ticked ones whose name is known and not in the title; only when all have
        it, the ones to take it from."""
        ticked = [s for s in self.songs if s["folder"] in self.on]
        lack = [s for s in ticked if self._name_state(s)[1] == "todo"]
        return (lack, False) if lack else ([s for s in ticked if (s.get("ini_values") or {}).get(ANIME_KEY)], True)

    def name_plans(self) -> list[IniPlan]:
        rows, out = self.renamed()
        return [plan_anime_name(s, "" if out else self.names[s["folder"]]) for s in rows]

    def stop(self) -> None:
        """The screen closes: no more questions about names."""
        self.finder.stopped = True

    def set_playing(self, key: str) -> None:
        self.playing = key
        self._play.set_playing(key)

    def _matches(self) -> list[dict]:
        """The anime, the ones at the end and the ones ticked; with a search, any chart of the library."""
        from ..matching.normalize import closeness, fold, found_in

        typed = self.search.text()
        if not fold(typed).strip():
            return [s for s in self.songs if s["folder"] in self.listed]
        got = [s for s in self.songs if found_in(typed, fold(
            f"{s['name']} {s['artist']} {s.get('album', '')} {s['folder_name']} {self.names.get(s['folder'], '')} "
            f"{s.get('_anime_search', '')}"))]
        # the closest first (title, artist or anime); among equals, the anime
        return sorted(got, key=lambda s: (closeness(typed, (s["name"], s["artist"], self.names.get(s["folder"], ""),
                                                              s.get("_anime_search", ""))),
                                          s["folder"] not in self.listed))[:300]

    def _fill(self) -> None:
        self.shown = self._matches()
        self.table.horizontalHeader().setSortIndicatorShown(False)
        self.table.blockSignals(True)
        self.table.setRowCount(0)  # the ▶ of the old rows go: each one plays its own song
        self.table.setRowCount(len(self.shown))
        fixed = False
        for r, s in enumerate(self.shown):
            folder = s["folder"]
            if folder not in self._fixes:
                self._fixes[folder] = None if is_last(s) else plan_title_fix(s)
            fixed = fixed or bool(self._fixes[folder])  # Japanese, which the game draws as "?": the note below says it
            self.table.setItem(r, self.CHECK, tick_item(folder in self.on))
            for c, (text, kind) in self._row_texts(s).items():
                cell = QTableWidgetItem(text)
                cell.setFlags(Qt.ItemIsEnabled | Qt.ItemIsSelectable)
                cell.setToolTip(text if c else self._title_tip(s))
                cell.setData(Qt.UserRole, kind)
                if c == self.ANIME:
                    cell.setForeground(self.anime_color)
                    f = cell.font()
                    f.setWeight(QFont.DemiBold)
                    cell.setFont(f)
                self.table.setItem(r, c, cell)
        self.table.blockSignals(False)
        self.romaji.setVisible(fixed)
        self._buttons()
        self._play()
        self._widths()

    def _changed(self, it) -> None:
        if it.column() == self.CHECK:
            folder = self.shown[it.row()]["folder"]
            (self.on.add if it.checkState() == Qt.Checked else self.on.discard)(folder)
            self.listed.add(folder)  # one found by the search stays in sight when the search is cleared
            self._buttons()

    def _tick_all(self, on: bool) -> None:
        """The rows in sight."""
        rows = {s["folder"] for s in self.shown}
        self.on = self.on | rows if on else self.on - rows
        self.listed |= rows
        self.table.blockSignals(True)
        for r, s in enumerate(self.shown):
            self.table.item(r, self.CHECK).setCheckState(Qt.Checked if s["folder"] in self.on else Qt.Unchecked)
        self.table.blockSignals(False)
        self.table.viewport().update()
        self._buttons()

    def changed(self) -> list[tuple[dict, bool]]:
        """(chart, goes to the end?): the ticked ones still mixed, even a single one; only when every ticked one is
        already at the end do they come back."""
        ticked = [s for s in self.songs if s["folder"] in self.on]
        return [(s, True) for s in ticked if s["folder"] not in self.at_end] or [(s, False) for s in ticked]

    def _buttons(self) -> None:
        from .widgets import set_undo

        todo, (rows, out) = self.changed(), self.renamed()
        back = bool(todo) and not todo[0][1]
        left = len(self.pending)
        self.names_note.setText(tr("Procurando de qual anime é cada uma… {0} de {1} (só na primeira vez)").format(
            self._asked - left, self._asked) if left else "")
        self.all_btn.setText(tr("Desmarcar todas") if self.on else tr("Marcar todas"))
        text = (tr("Deixar misturado como antes ({0})").format(len(todo)) if back else
                tr("Juntar no fim da lista ({0})").format(len(todo)) if todo else tr("Juntar no fim da lista"))
        self.ok.setText(f"{tr('Simular')}: {text}" if self.simulate and todo else text)
        self.ok.setEnabled(bool(todo))
        set_undo(self.ok, back)
        self.ok.setToolTip(
            tr("As marcadas já estão no fim da lista. Este botão desfaz: elas voltam para o meio das outras.") if back else
            tr("No jogo, as marcadas vão para o fim da lista, todas juntas. As que já estão lá continuam lá.") if todo else
            tr("Junta os animes no fim da lista do jogo, para achar mais fácil. Marque pelo menos um."))
        self.name_btn.setText(tr("Tirar nome do anime ({0})").format(len(rows)) if rows and out else
                              tr("Pôr nome do anime ({0})").format(len(rows)) if rows else tr("Pôr nome do anime"))
        self.name_btn.setEnabled(bool(rows))
        set_undo(self.name_btn, bool(rows and out))
        busy = bool(self.on & self.pending)
        self.name_btn.setToolTip(
            tr("As marcadas já têm o nome do anime. Este botão desfaz: o título volta a ficar sem ele.") if rows and out else
            tr("No jogo, o título das marcadas passa a mostrar de qual anime é: Título (Nome do Anime). A ordem não muda.")
            if rows else
            tr("O programa ainda está procurando de qual anime são as marcadas.") if busy else
            tr("O programa não achou de qual anime são as marcadas. Para escrever, use “Editar metadados” no cartão da chart.")
            if self.on else
            tr("Mostra no jogo de qual anime é cada música, ao lado do título. Marque pelo menos um."))

    def plans(self) -> list[IniPlan]:
        return [plan_last(s, on) for s, on in self.changed()]
