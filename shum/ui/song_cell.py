"""Cover + play button shown at the start of each song row (Explorar, Importar playlist)."""

from __future__ import annotations

import html

from ..i18n import tr, tr_live

from concurrent.futures import ThreadPoolExecutor

from PySide6.QtCore import QObject, QRectF, Qt, Signal
from PySide6.QtGui import QBrush, QColor, QPainter, QPainterPath, QPixmap
from PySide6.QtWidgets import QAbstractItemView, QHBoxLayout, QLabel, QPushButton, QSplitter, QStyledItemDelegate, QWidget

from ..matching.normalize import fold
from .design import icon, tc
from .widgets import sortable, tick_item

COVER = 40


def play_key(name: str, artist: str) -> str:
    """Same song in Explorar, Importar and the player (for the "playing now" highlight)."""
    return f"{fold(name or '')}|{fold(artist or '')}"


class _RowFill(QStyledItemDelegate):
    """The row colour painted over the whole cell first: Qt left the square of a checkbox out of it, and the rounded
    box then sat on a dark square (Gerador "Para gerar", Importar, Anime…)."""

    def paint(self, painter, option, index):
        bg = index.data(Qt.BackgroundRole)
        if bg is not None:
            painter.fillRect(option.rect, bg)
        super().paint(painter, option, index)

    def initStyleOption(self, option, index):
        super().initStyleOption(option, index)
        option.backgroundBrush = QBrush()  # already painted above (twice would darken the text part)


def mark_row(table, row: int, on: bool, theme: str, cell_col: int) -> None:
    """Paints the row of the song that is playing in another color (and turns its button into "stop")."""
    if on and type(table.itemDelegate()) is QStyledItemDelegate:  # (a table with its own delegate keeps it)
        table.setItemDelegate(_RowFill(table))
    brush = QBrush()
    if on:
        # soft, so the text stays easy to read: purple in the dark theme, light grey in the grey one, lilac in light
        c = QColor({"gray": "#FFFFFF", "light": "#7C3AED"}.get(theme, "#8B5CF6"))
        c.setAlpha({"gray": 34, "light": 40}.get(theme, 60))
        brush = QBrush(c)
    first = None
    for col in range(table.columnCount()):
        it = table.item(row, col)
        if it is not None:
            if bool(it.data(Qt.UserRole + 77)) == on and not on:
                continue  # never marked: nothing to undo (fast on long lists)
            it.setBackground(brush)
            f = it.font()
            f.setBold(on)
            it.setFont(f)
            it.setData(Qt.UserRole + 77, on)
            first = first or it
    if on and first is not None:
        table.scrollToItem(first, QAbstractItemView.EnsureVisible)  # the next song comes into view
    w = table.cellWidget(row, cell_col)
    if isinstance(w, SongCell):
        w.set_playing(on)


def rounded(pix: QPixmap, size: int, radius: float) -> QPixmap:
    """Square crop, scaled, with rounded corners."""
    if pix.isNull():
        return pix
    pix = pix.scaled(size, size, Qt.KeepAspectRatioByExpanding, Qt.SmoothTransformation)
    out = QPixmap(size, size)
    out.fill(Qt.transparent)
    p = QPainter(out)
    p.setRenderHint(QPainter.Antialiasing)
    path = QPainterPath()
    path.addRoundedRect(QRectF(0, 0, size, size), radius, radius)
    p.setClipPath(path)
    p.drawPixmap(0, 0, pix, (pix.width() - size) // 2, (pix.height() - size) // 2, size, size)
    p.end()
    return out


_STAND_IN_DIR = None


def is_stand_in(path: str) -> bool:
    return bool(path) and _STAND_IN_DIR is not None and path.startswith(str(_STAND_IN_DIR))


def stand_in_cover(title: str) -> str:
    """A cover drawn by the program (gradient, note and title) for a song with no picture anywhere, as a file
    in a temporary folder of this session (deleted when the program closes)."""
    global _STAND_IN_DIR
    import atexit
    import shutil
    import tempfile
    import zlib
    from pathlib import Path

    from ..generate.cover_art import generic_cover

    if _STAND_IN_DIR is None:
        _STAND_IN_DIR = Path(tempfile.mkdtemp(prefix="switchwave-capas-"))
        atexit.register(shutil.rmtree, _STAND_IN_DIR, True)
    path = _STAND_IN_DIR / f"{zlib.crc32((title or '').encode('utf-8')):08x}.jpg"
    if not path.exists():
        data = generic_cover(title, 240)
        if not data:
            return ""
        path.write_bytes(data)
        old = sorted(_STAND_IN_DIR.glob("*.jpg"), key=lambda p: p.stat().st_mtime)
        for p in old[:max(0, len(old) - STAND_IN_KEEP)]:  # only the newest few hundred stay (~15 KB each)
            p.unlink(missing_ok=True)  # (drawn again, the same, if that song shows up once more)
    return str(path)


STAND_IN_KEEP = 300


def keep_newest(d: dict, n: int) -> None:
    """A memory of this session that never grows past n entries: the oldest go first."""
    while len(d) > n:
        d.pop(next(iter(d)))


class UrlImages(QObject):
    """Album art from the internet, downloaded in the background and kept in memory."""
    ready = Signal(str)
    _got = Signal(str, bytes)

    def __init__(self, size: int = COVER, radius: float = 8, keep: int = 400):
        super().__init__()
        self.size, self.radius = size, radius
        self.keep = keep  # only the last N pictures stay in memory (a small list cover is ~10 KB: 400 ≈ 4 MB)
        self.images: dict[str, QPixmap] = {}
        self._pending: set[str] = set()
        self._waiting: dict[str, list] = {}  # url -> cells waiting for it
        self._pool = ThreadPoolExecutor(8)
        self._got.connect(self._store)

    def get(self, url: str) -> QPixmap | None:
        if not url:
            return None
        if url in self.images:
            return self.images[url]
        if url not in self._pending:
            self._pending.add(url)
            self._pool.submit(self._fetch, url)
        return None

    def attach(self, cell, url: str, title: str = "") -> None:
        """Shows the cover in the cell now, or as soon as it arrives. title: with no cover (or one that does
        not load) a cover drawn by the program for this song stands in, never an empty grey square."""
        if not url and title:
            url = stand_in_cover(title)
        try:
            cell._want_url = url  # a cover still on its way for an older song must not land here later
            if title:
                cell._stand_in = title
        except (AttributeError, RuntimeError):
            pass
        pix = self.get(url)
        if pix is not None:
            cell.set_cover(pix)
        elif url:
            self._waiting.setdefault(url, []).append(cell)

    def _fetch(self, url: str) -> None:
        from ..providers.http import get_bytes

        try:
            if not url.startswith(("http://", "https://")):  # a library song: its own album.png/jpg
                with open(url, "rb") as f:
                    self._got.emit(url, f.read(6 * 1024 * 1024))
                return
            self._got.emit(url, get_bytes(url, max_bytes=6 * 1024 * 1024))
        except Exception:  # noqa: BLE001 - no cover is fine
            self._got.emit(url, b"")

    def _store(self, url: str, data: bytes) -> None:
        self._pending.discard(url)
        pix = QPixmap()
        if data and pix.loadFromData(data):
            self.images[url] = rounded(pix, self.size, self.radius) if self.size else pix  # 0: the original
            while self.keep and len(self.images) > self.keep:
                self.images.pop(next(iter(self.images)))  # the oldest goes
            for cell in self._waiting.pop(url, []):
                if getattr(cell, "_want_url", url) != url:
                    continue  # this cell shows another song now
                try:
                    cell.set_cover(self.images[url])
                except RuntimeError:
                    pass  # the row was rebuilt meanwhile
            self.ready.emit(url)
        else:
            for cell in self._waiting.pop(url, []):  # it did not load: the drawn stand-in, if the song is known
                title = getattr(cell, "_stand_in", "")
                if title and getattr(cell, "_want_url", url) == url and not is_stand_in(url):
                    try:
                        self.attach(cell, stand_in_cover(title), title)
                    except RuntimeError:
                        pass


CELL_W = 8 + 2 + COVER + 10 + 34 + 4  # column width: item padding (4+4), margins, cover, gap, button


class RoundButton(QPushButton):
    """The list's round play button: the same look as the player's (purple radial gradient, a 2px violet ring,
    a light ring under the mouse), painted smooth because style-sheet circles have jagged edges.
    off=True: no preview, a muted red."""

    def __init__(self, size: int, theme: str = "dark"):
        super().__init__()
        from .design import tc

        self.setFixedSize(size, size)
        self.d = size
        self.off = False
        self._hover = False
        self.colors = tc(theme, "primary"), tc(theme, "violet"), tc(theme, "text")

    def enterEvent(self, e):  # noqa: N802 (Qt API)
        self._hover = True
        self.update()
        super().enterEvent(e)

    def leaveEvent(self, e):  # noqa: N802 (Qt API)
        self._hover = False
        self.update()
        super().leaveEvent(e)

    def paintEvent(self, _):  # noqa: N802 (Qt API)
        from PySide6.QtCore import QPointF, QRectF
        from PySide6.QtGui import QPainter, QPen, QRadialGradient

        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setRenderHint(QPainter.SmoothPixmapTransform)
        prim, violet, text = self.colors
        r = QRectF(self.rect()).adjusted(1, 1, -1, -1)  # the 2px ring inside the button
        g = QRadialGradient(QPointF(r.center().x(), r.top() + r.height() * 0.4), r.width() * 0.7)
        if self.off:
            g.setColorAt(0, QColor("#4a2530"))
            g.setColorAt(1, QColor("#3a1a24"))
            ring = QColor("#6b3340")
        else:
            g.setColorAt(0, QColor(violet))
            g.setColorAt(1, QColor(prim))
            ring = QColor(text if self._hover else violet)
        p.setBrush(g)
        p.setPen(QPen(ring, 2))
        p.drawEllipse(r)
        ic = self.icon()
        if not ic.isNull():
            s = self.iconSize()
            pm = ic.pixmap(s, self.devicePixelRatioF())
            x = round((self.width() - s.width()) / 2 + (1 if getattr(self, "is_play", False) else 0))
            p.drawPixmap(x, round((self.height() - s.height()) / 2), pm)
        p.end()


IN_LIBRARY_TAG = "Essa música já está na sua biblioteca, não dá para marcar"


def flash_tag(anchor: QWidget, at, text: str) -> None:
    """A small red tag fades in at `at` (a point of `anchor`, vertically centred), stays a few seconds and fades away,
    floating over the window so nothing in the row moves."""
    from PySide6.QtCore import QPropertyAnimation, QTimer
    from PySide6.QtWidgets import QGraphicsOpacityEffect

    win = anchor.window()
    if win is None:
        return
    tag = QLabel(text, win)
    tag.setAttribute(Qt.WA_TransparentForMouseEvents)
    tag.setStyleSheet("background: rgba(60,18,28,0.92); color: #FCA5A5; border: 1px solid rgba(248,113,113,0.5);"
                      " border-radius: 10px; padding: 3px 10px; font-weight: 600; font-size: 12px;")
    tag.adjustSize()
    p = anchor.mapTo(win, at)
    tag.move(p.x(), p.y() - tag.height() // 2)
    fx = QGraphicsOpacityEffect(tag)
    tag.setGraphicsEffect(fx)
    tag.show()
    tag.raise_()

    def fade(a: float, b: float, then=None):
        an = QPropertyAnimation(fx, b"opacity", tag)
        an.setDuration(450)
        an.setStartValue(a)
        an.setEndValue(b)
        if then:
            an.finished.connect(then)
        an.start()

    fade(0.0, 1.0)
    QTimer.singleShot(2800, tag, lambda: fade(1.0, 0.0, tag.deleteLater))


def say_box_locked(table, row: int, col: int, text: str = IN_LIBRARY_TAG) -> bool:
    """A click on a song's box that cannot be marked (it is already in the library): the tag says why, beside the box.
    Only a click on the box itself (its first 34 px) counts, so clicking the title does not nag."""
    from PySide6.QtCore import QPoint
    from PySide6.QtGui import QCursor

    it = table.item(row, col)
    if it is None or it.flags() & Qt.ItemIsUserCheckable:
        return False
    rect = table.visualItemRect(it)
    x = table.viewport().mapFromGlobal(QCursor.pos()).x()
    if not rect.left() <= x <= rect.left() + 34:
        return False
    flash_tag(table.viewport(), QPoint(rect.left() + 34, rect.center().y()), text)
    return True


class SongCell(QWidget):
    """Cover and a clear round play button; `play` fires with the row's song."""
    play = Signal()
    _live: "weakref.WeakSet[SongCell]" = None

    @classmethod
    def no_preview_for_loading(cls) -> None:
        """The preview asked for does not exist: the cell that was loading it shows a muted red ×."""
        for cell in list(cls._live or []):
            try:
                if cell._spin.isActive():
                    cell.set_unavailable()
            except RuntimeError:
                pass  # its row was rebuilt meanwhile

    def __init__(self, theme: str, tip: str = "Ouvir uma prévia (30 s, sem baixar)", with_cover: bool = True,
                 size: int = 32):
        super().__init__()
        self.tip = tip = tr_live(tip)
        self.cover = QLabel()
        self.cover.setFixedSize(COVER, COVER)
        self.cover.setStyleSheet(f"background: {tc(theme, 'surface2')}; border-radius: 8px;")
        import weakref

        if SongCell._live is None:
            SongCell._live = weakref.WeakSet()
        SongCell._live.add(self)
        self.btn = RoundButton(size, theme)
        self.btn.setObjectName("PlayBtn")
        self.btn.is_play = True
        self.btn.setIcon(icon("play", "#FFFFFF", max(11, round(size * 0.4))))
        from PySide6.QtCore import QSize

        self.btn.setIconSize(QSize(max(11, round(size * 0.4)), max(11, round(size * 0.4))))
        self.btn.setToolTip("")  # no mouse tip on a ▶: obvious, and it flickered while the icon turned
        self.btn.setAccessibleName(tip)
        self.btn.setCursor(Qt.PointingHandCursor)
        self.btn.clicked.connect(self._clicked)
        self.playing = False
        from PySide6.QtCore import QTimer

        self._angle = 0
        self._spin = QTimer(self, interval=70, timeout=self._turn)  # "loading" wheel while the preview is fetched
        self._give_up = QTimer(self, singleShot=True, interval=25000, timeout=lambda: self.set_loading(False))
        lay = QHBoxLayout(self)
        # the play button sits in the middle between the cover and the title (the title text starts ~11 px
        # after the button's cell: its 4 px item padding plus the text's own padding)
        lay.setContentsMargins(2, 0, 4, 0)  # close to the checkbox before it and to the title after it
        lay.setSpacing(10)
        lay.addWidget(self.cover)
        lay.addWidget(self.btn)
        if not with_cover:  # only the play button (Modo anime: the songs have no cover of their own)
            self.cover.hide()
            lay.setContentsMargins(4, 0, 4, 0)

    def _clicked(self) -> None:
        if not self.playing:
            self.set_loading(True)
            self._select_my_row()  # the card beside the list follows the song the user clicked
        self.play.emit()

    def _select_my_row(self) -> None:
        from PySide6.QtWidgets import QTableWidget

        w = self.parentWidget()
        while w is not None and not isinstance(w, QTableWidget):
            w = w.parentWidget()
        if w is None:
            return
        for r in range(w.rowCount()):
            for c in range(w.columnCount()):
                if w.cellWidget(r, c) is self:
                    if w.currentRow() != r:
                        w.selectRow(r)
                    return

    def set_loading(self, on: bool) -> None:
        if on:
            self._spin.start()
            self._give_up.start()
            self.btn.setAccessibleName(tr("Carregando a prévia…"))
        elif self._spin.isActive():
            self._spin.stop()
            self._give_up.stop()
            self.set_playing(self.playing)

    def _turn(self) -> None:
        from .design import icon_pixmap
        from .widgets import ring_frames

        if not getattr(self, "_frames", None):  # turned around its own centre: it turns in place, no shaking
            self._frames = ring_frames(icon_pixmap("loader-circle", "#FFFFFF", 16, self.devicePixelRatioF()))
        self._angle = (self._angle + 1) % len(self._frames)
        self.btn.setIcon(self._frames[self._angle])

    def set_playing(self, on: bool) -> None:
        self.playing = on
        if self._spin.isActive():
            self._spin.stop()
            self._give_up.stop()
        if self.btn.off and not on:  # no preview: the × stays
            return
        self.btn.is_play = not on
        self.btn.setIcon(icon("square" if on else "play", "#FFFFFF", 12 if on else 14))
        tip = "Parar" if on else self.tip
        self.btn.setToolTip("")  # no mouse tip on a ▶: obvious, and it flickered while the icon turned
        self.btn.setAccessibleName(tip)

    def set_unavailable(self) -> None:
        """This song has no 30 s preview: a muted red × in place of play (a click tries again)."""
        self._spin.stop()
        self._give_up.stop()
        self.btn.off = True
        self.btn.is_play = False
        self.btn.setIcon(icon("x", "#F2A0A8", 14))
        self.btn.setToolTip(tr("Esta música não tem prévia de 30 s"))
        self.btn.update()
        self._say_no_preview()

    def _say_no_preview(self) -> None:
        """"Sem prévia" fades in right beside the red ×, stays a few seconds and fades away (over the next column,
        so nothing in the row moves)."""
        from PySide6.QtCore import QPoint

        if self.btn.isVisible():
            flash_tag(self.btn, QPoint(self.btn.width() + 8, self.btn.height() // 2), tr("Sem prévia"))

    def set_cover(self, pix: QPixmap | None) -> None:
        if pix is not None and not pix.isNull():
            self.cover.setPixmap(pix)


class UnchartedTable(QWidget):
    """Songs that exist but have no chart in any source (Deezer metadata): listen to a preview and send to the
    AI generator. Used in Explorar and in Gerar Chart (IA)."""
    preview = Signal(dict)  # the track
    generate = Signal(str, str)  # title, artist
    generate_many = Signal(list)  # [(title, artist)] ticked in the list
    find_many = Signal(list)  # [(title, artist)] ticked: look for a chart online once more
    opened = Signal(dict)  # a click on the title or artist: that song's card
    dropped = Signal(dict)  # a song dragged here from the search list beside (Gerar Chart)
    changed = Signal()  # songs taken out of the list
    CHECK = 6  # the ticks: last in the data, shown first

    def __init__(self, theme: str, heading: str, button: str = "Gerar com IA",
                 many: str = "Gerar com IA as marcadas", removable: bool = False):
        from PySide6.QtWidgets import QAbstractItemView, QHeaderView, QTableWidget, QVBoxLayout

        super().__init__()
        self.theme = theme
        self.button = button = tr_live(button)
        self.tracks: list[dict] = []
        self.art = UrlImages()
        self.heading = QLabel(tr_live(heading))
        self.heading.setObjectName("Muted")
        self.heading.setWordWrap(True)
        self.table = QTableWidget(0, 7)
        sortable(self.table, lambda: [self.tracks])
        self.table.setHorizontalHeaderLabels([tr_live(c) for c in ["", "Título", "Artista", "Duração", "", "Chart online", ""]])
        self.results: dict[tuple[str, str], object] = {}  # (title, artist) -> best chart found by "Procurar"
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.table.setSelectionMode(QAbstractItemView.NoSelection)
        self.table.setShowGrid(False)
        self.table.verticalHeader().hide()
        self.table.verticalHeader().setDefaultSectionSize(48)
        self.table.setWordWrap(True)  # a long title: two lines in the row, never wider (as in Modo Anime)
        h = self.table.horizontalHeader()
        h.setSectionResizeMode(QHeaderView.Interactive)
        from .widgets import check_column, fixed_lead

        check_column(self.table, self.CHECK, self._toggle_all)
        fixed_lead(self.table, (0,))  # cover and ▶: one block, never resized
        for col, w in enumerate((CELL_W, 220, 160, 70)):  # the title no wider than it needs
            self.table.setColumnWidth(col, w)
        self.table.setColumnWidth(4, 150)  # room for "Instalar chart" (a button in a cell never sets its width)
        h.setStretchLastSection(True)  # "Chart online": found or not, after "Procurar chart online"
        self.many_label = many = tr_live(many)
        self.many_btn = QPushButton(many)
        self.many_btn.setEnabled(False)
        self.many_btn.clicked.connect(lambda: self.generate_many.emit(self.checked()))
        self.find_btn = QPushButton(tr("Procurar chart online"))
        self.find_btn.setToolTip(tr("Procura de novo, em todas as fontes, uma chart feita por pessoas para as marcadas"))
        self.find_btn.setEnabled(False)
        self.find_btn.clicked.connect(lambda: self.find_many.emit(self.checked()))
        self.table.itemChanged.connect(lambda it: it.column() == self.CHECK and self._update_many())
        self.table.cellClicked.connect(lambda r, c: c in (1, 2, 3) and r < len(self.tracks)
                                       and self.opened.emit(self.tracks[r]))
        self.removable = removable
        self.del_label = tr("Remover da lista as marcadas")
        self.del_btn = QPushButton(self.del_label)
        self.del_btn.setIcon(icon("trash-2", tc(theme, "text"), 14))
        self.del_btn.setToolTip(tr("Tira da lista as músicas marcadas (nada é apagado do PC)"))
        self.del_btn.setEnabled(False)
        self.del_btn.clicked.connect(lambda: self.remove(self.checked()))
        from .widgets import FlowLayout

        top = FlowLayout()  # the buttons on the left, next to the list they act on; narrow: a second line
        self.top = top
        self.all_btn = QPushButton(tr("Selecionar tudo"))  # one button: marks all, then unmarks all
        self.all_btn.clicked.connect(self._toggle_all)
        if not removable:  # (never setVisible(True) before it has a parent: it flashed as a tiny window at start)
            self.all_btn.hide()
        top.addWidget(self.all_btn)
        top.addWidget(self.find_btn)
        top.addWidget(self.many_btn)
        top.addWidget(self.del_btn)
        top.addWidget(self.heading, 1)
        if not removable:
            self.del_btn.hide()
        if removable:  # Gerar Chart: a list to generate from, filled by dragging songs in; no chart search here
            self.find_btn.hide()
            self.table.setHorizontalHeaderLabels([tr_live(c) for c in ["", "Título", "Artista", "Duração", "", "", ""]])
            check_column(self.table, self.CHECK, self._toggle_all)  # (new titles: its tip again)
            for col, w in ((1, 190), (3, 64), (4, 80)):
                self.table.setColumnWidth(col, w)
            self.table.horizontalHeader().setStretchLastSection(False)
            self.table.setColumnWidth(5, 44)
            self.table.setColumnWidth(2, 120)  # the title takes the rest: no side scroll bar in a narrow box
            from .widgets import FitColumns

            # Título and Artista share the width; narrow (the card open): Duração hides (it is in the card)
            self._fit = FitColumns(self.table, {1: 3, 2: 2}, minimum=80, drop=(3, 2))  # then Artista too
            self.many_btn.setObjectName("Primary")
            # a double click on the title or the artist edits how the chart is saved, right in the cell
            self.table.setEditTriggers(QAbstractItemView.DoubleClicked | QAbstractItemView.EditKeyPressed)
            self.table.itemChanged.connect(self._edited)
            self.setAcceptDrops(True)
            self.empty = QLabel(tr("Arraste para cá as músicas da busca ao lado."))
            self.empty.setObjectName("Muted")
            self.empty.setAlignment(Qt.AlignCenter)
        lay = QVBoxLayout(self)
        self.lay = lay
        lay.setContentsMargins(0, 0, 0, 0)
        lay.addLayout(top)
        lay.addWidget(self.table, 1)
        if removable:
            lay.addWidget(self.empty, 1)  # the empty list takes the room: the buttons stay on top, level with the search
            self._show_empty()
        else:
            self.hide()

    def _show_empty(self) -> None:
        self.empty.setVisible(not self.tracks)
        self.table.setVisible(bool(self.tracks))
        for b in (self.all_btn, self.many_btn, self.del_btn):
            b.setVisible(bool(self.tracks))

    def _toggle_all(self) -> None:
        cells = [self.table.item(r, self.CHECK) for r in range(self.table.rowCount())]
        on = not all(c is not None and c.checkState() == Qt.Checked for c in cells)
        self.table.blockSignals(True)
        for c in cells:
            if c is not None:
                c.setCheckState(Qt.Checked if on else Qt.Unchecked)
        self.table.blockSignals(False)
        self._update_many()

    def _edited(self, it) -> None:
        """Title (1) or artist (2) typed over: only how the chart is saved; the real names stay for the search."""
        row, col = it.row(), it.column()
        if col not in (1, 2) or row >= len(self.tracks):
            return
        t = self.tracks[row]
        key, real = ("save_title", t["title"]) if col == 1 else ("save_artist", t["artist"])
        text = it.text().strip()
        shown = t.get(key) if t.get(key) is not None else real
        if text == shown:
            return  # (only the box was ticked)
        if not text and col == 1:
            text = real
        t[key] = None if text == real else text
        it.setToolTip(f"Salva como: {text}\nNome original (usado para achar o áudio): {real}" if t[key] is not None
                      else text)
        self.changed.emit()

    def remove(self, pairs) -> None:
        keys = set(pairs)
        self.set_tracks([t for t in self.tracks if (t["title"], t["artist"]) not in keys])
        self.changed.emit()

    def check_first(self) -> None:
        it = self.table.item(0, self.CHECK)
        if it is not None:
            it.setCheckState(Qt.Checked)
            self.table.selectRow(0)

    def dragEnterEvent(self, ev):  # noqa: N802 - Qt's name
        if self.removable and ev.mimeData().hasFormat(TRACK_MIME):
            ev.acceptProposedAction()
            self.setStyleSheet(f"UnchartedTable {{ border: 2px dashed {tc(self.theme, 'primary')}; border-radius: 10px; }}")

    def dragLeaveEvent(self, ev):  # noqa: N802
        self.setStyleSheet("")

    def dropEvent(self, ev):  # noqa: N802
        import json

        self.setStyleSheet("")
        if ev.mimeData().hasFormat(TRACK_MIME):
            self.dropped.emit(json.loads(bytes(ev.mimeData().data(TRACK_MIME)).decode("utf-8")))
            ev.acceptProposedAction()

    def checked(self) -> list[tuple[str, str]]:
        return [(t["title"], t["artist"]) for row, t in enumerate(self.tracks)
                if self.table.item(row, self.CHECK) and self.table.item(row, self.CHECK).checkState() == Qt.Checked]

    def _update_many(self) -> None:
        n = len(self.checked())
        self.many_btn.setEnabled(bool(n))
        self.many_btn.setText(f"{self.many_label} ({n})" if n else self.many_label)
        self.find_btn.setEnabled(bool(n))
        self.find_btn.setText(tr("Procurar chart online") + (f" ({n})" if n else ""))
        self.del_btn.setEnabled(bool(n))
        self.del_btn.setText(f"{self.del_label} ({n})" if n else self.del_label)
        if hasattr(self, "all_btn"):
            self.all_btn.setText(tr("Limpar seleção" if self.tracks and n == len(self.tracks) else "Selecionar tudo"))

    def set_tracks(self, tracks: list[dict]) -> None:
        from PySide6.QtWidgets import QTableWidgetItem

        self.tracks = list(tracks)
        self.table.blockSignals(True)
        self.table.setRowCount(len(self.tracks))
        for row, t in enumerate(self.tracks):
            cell = SongCell(self.theme)
            cell.play.connect(lambda t=t: self.preview.emit(t))
            self.art.attach(cell, t.get("cover", ""), t.get("title", ""))
            self.table.setCellWidget(row, 0, cell)
            self.table.setItem(row, self.CHECK, tick_item(False))  # tick several to send them together
            secs = int(t.get("seconds") or 0)
            title = t.get("save_title") or t["title"]
            artist = t["artist"] if t.get("save_artist") is None else t["save_artist"]
            for col, v in enumerate((title, artist, f"{secs // 60}:{secs % 60:02d}" if secs else "—"), 1):
                it = QTableWidgetItem(v)
                it.setToolTip(v + (f" · {t['album']}" if col == 1 and t.get("album") else ""))
                if not (self.removable and col in (1, 2)):
                    it.setFlags(it.flags() & ~Qt.ItemIsEditable)
                self.table.setItem(row, col, it)
            b = QPushButton(self.button)
            b.setToolTip(tr("Nenhuma fonte tem chart desta música: o Gerador de charts IA cria uma."))
            b.clicked.connect(lambda _=False, t=t: self.generate.emit(t["title"], t["artist"]))
            if self.removable:
                b.setStyleSheet("QPushButton { margin: 7px 4px; padding: 4px 6px; }")  # air around it, in the middle of the row
            self.table.setCellWidget(row, 4, b)
            self.table.setItem(row, 5, QTableWidgetItem(""))
            if self.removable:
                x = QPushButton()
                x.setIcon(icon("x", tc(self.theme, "text2"), 16))
                x.setToolTip(tr("Tirar da lista"))
                x.setStyleSheet("QPushButton { border: none; background: transparent; border-radius: 16px; margin: 8px 6px; padding: 0; }"
                                f"QPushButton:hover {{ background: {tc(self.theme, 'surface2')}; }}")
                x.clicked.connect(lambda _=False, t=t: self.remove([(t["title"], t["artist"])]))
                self.table.setCellWidget(row, 5, x)
        self.table.blockSignals(False)
        if self.removable:  # as wide as the longest thing its button says: it never goes over the ×
            fm = self.table.fontMetrics()
            words = (self.button, tr("Gerando…"), tr("Na fila"), tr("Conferindo…"))
            self.table.setColumnWidth(4, max(fm.horizontalAdvance(w) for w in words) + 44)
            self._fit.fit()
        self.mark_busy(getattr(self, "_busy_states", {}), force=True)

    def mark_busy(self, states: dict, force: bool = False) -> None:
        """(title, artist) → "Gerando…" / "Na fila" / "Conferindo…": that song's button says it and cannot be
        clicked again until it is done."""
        if not force and states == getattr(self, "_busy_states", None):
            return
        self._busy_states = dict(states)
        for row, t in enumerate(self.tracks):
            b = self.table.cellWidget(row, 4)
            if isinstance(b, QPushButton):
                label = states.get((t["title"], t["artist"]))
                b.setText(tr(label) if label else self.button)
                b.setEnabled(not label)
        self._update_many()
        if self.removable:
            self._show_empty()
        else:
            self.setVisible(bool(self.tracks))

    install = Signal(object)  # a chart found by "Procurar chart online": install it

    def set_status(self, title: str, artist: str, text: str, result=None) -> None:
        """The "Chart online" column of that song, after the search ran right here (no change of page)."""
        from PySide6.QtGui import QColor

        from .theme import color

        for row, t in enumerate(self.tracks):
            if (t["title"], t["artist"]) != (title, artist):
                continue
            if result is not None:
                self.results[(title, artist)] = result
                b = QPushButton(tr("Instalar chart"))  # one per found row: plain, so the list is not all purple
                b.setToolTip(tr('Chart feita por pessoas, de {0}: instala na biblioteca').format(getattr(result, 'charter', '') or 'um charter'))
                b.clicked.connect(lambda _=False, r=result: self.install.emit(r))
                self.table.setCellWidget(row, 4, b)
            it = self.table.item(row, 5)
            if it is not None:
                it.setText(tr_live(text))
                it.setForeground(QColor(color(self.theme, "ok" if result is not None else "muted")))

    def set_playing(self, key: str) -> None:
        for row, t in enumerate(self.tracks):
            mark_row(self.table, row, bool(key) and play_key(t["title"], t["artist"]) == key, self.theme, 0)


TRACK_MIME = "application/x-shum-track"


class TrackRow(QWidget):
    """One search result: cover with play, title and artist, and +. Dragged by the mouse to the list beside."""
    play = Signal(dict)
    add = Signal(dict)

    def __init__(self, theme: str, art: "UrlImages"):
        super().__init__()
        self.theme, self.art, self.track = theme, art, None
        self.setCursor(Qt.OpenHandCursor)
        self.setToolTip(tr("Arraste para a lista ao lado"))
        self.setFixedHeight(56)
        self.cell = SongCell(theme)
        self.cell.play.connect(lambda: self.track and self.play.emit(self.track))
        self.title = QLabel()
        self.title.setStyleSheet("font-weight: 600;")
        self.title.setWordWrap(True)  # a long title: two lines and a taller row, never cut (as in Modo Anime)
        self.artist = QLabel()
        self.artist.setObjectName("Muted")
        from PySide6.QtWidgets import QSizePolicy, QVBoxLayout

        for lab in (self.title, self.artist):
            lab.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        names = QVBoxLayout()
        names.setSpacing(0)
        names.addWidget(self.title)
        names.addWidget(self.artist)
        self.plus = QPushButton()
        self.plus.setIcon(icon("plus", tc(theme, "text"), 16))
        self.plus.setToolTip(tr("Pôr na lista para gerar"))
        self.plus.setFixedSize(32, 32)
        self.plus.clicked.connect(lambda: self.track and self.add.emit(self.track))
        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 0, 4, 0)
        lay.addWidget(self.cell)
        lay.addLayout(names, 1)
        lay.addWidget(self.plus)
        self._press = None

    def set_track(self, t: dict) -> None:
        self.track = t
        self.title.setText(t["title"])
        done = bool(t.get("ai_done"))  # made by the AI before: still here, so it can be made again
        self.artist.setTextFormat(Qt.RichText if done else Qt.PlainText)
        self.artist.setText((f"<span style='color:#A78BFA; font-weight:600'>✓ {html.escape(tr('Já gerada'))}</span> · "
                             f"{html.escape(t['artist'])}") if done else t["artist"])
        self.artist.setToolTip(tr("Você já gerou a chart desta música com IA (está na biblioteca). Gerar de novo "
                                  "pergunta se quer uma nova ou substituir a que existe.") if done else "")
        self.art.attach(self.cell, t.get("cover", ""), t.get("title", ""))
        self._fit_height()

    def _fit_height(self) -> None:
        """56 px, or taller when the title needs two lines at this width (a third line ends in "…")."""
        from PySide6.QtCore import QRect

        if self.track is None:
            return
        text = self.track["title"]
        fm = self.title.fontMetrics()
        w = max(40, self.width() - self.cell.sizeHint().width() - self.plus.width() - 4 - 2 * self.layout().spacing())
        two = 2 * fm.lineSpacing()
        if fm.boundingRect(QRect(0, 0, w, 10 * two), Qt.TextWordWrap, text).height() > two:
            text = fm.elidedText(text, Qt.ElideRight, 2 * w - fm.averageCharWidth() * 4)
        self.title.setText(text)
        self.title.setToolTip(self.track["title"] if text != self.track["title"] else "")
        if self.artist.textFormat() == Qt.PlainText:  # one line, ending in "…" (never cut in the middle of a letter)
            self.artist.setText(self.artist.fontMetrics().elidedText(self.track["artist"], Qt.ElideRight, w))
        lines = fm.boundingRect(QRect(0, 0, w, 10 * two), Qt.TextWordWrap, text).height() // fm.lineSpacing()
        self.setFixedHeight(56 if lines <= 1 else 56 + fm.lineSpacing())

    def resizeEvent(self, ev):  # noqa: N802 (Qt API)
        super().resizeEvent(ev)
        if ev.oldSize().width() != ev.size().width():
            self._fit_height()

    def mousePressEvent(self, ev):  # noqa: N802 - Qt's name
        self._press = ev.position().toPoint()
        super().mousePressEvent(ev)

    def mouseMoveEvent(self, ev):  # noqa: N802
        from PySide6.QtWidgets import QApplication

        if self._press is None or self.track is None or (
                ev.position().toPoint() - self._press).manhattanLength() < QApplication.startDragDistance():
            return
        import json

        from PySide6.QtCore import QMimeData
        from PySide6.QtGui import QDrag

        mime = QMimeData()
        mime.setData(TRACK_MIME, json.dumps(self.track).encode("utf-8"))
        drag = QDrag(self)
        drag.setMimeData(mime)
        drag.setPixmap(self.grab())
        drag.setHotSpot(self._press)
        self._press = None
        drag.exec(Qt.CopyAction)


class TrackPicker(QWidget):
    """Gerar Chart's search list: up to 5 songs, no scrolling, each dragged (or +) to the list to generate."""
    search = Signal(str)
    play = Signal(dict)
    add = Signal(dict)
    MAX = 10  # the 10 closest to what was typed, each one confirmed to have no chart

    def __init__(self, theme: str):
        from PySide6.QtWidgets import QLineEdit, QVBoxLayout

        super().__init__()
        self.art = UrlImages()
        self.query = QLineEdit(placeholderText=tr("Nome da música ou artista"))
        self.query.setClearButtonEnabled(True)
        self.btn = QPushButton(tr("Buscar"))
        self.btn.setIcon(icon("search", tc(theme, "text"), 14))
        self.btn.clicked.connect(lambda: self.query.text().strip() and self.search.emit(self.query.text().strip()))
        self.query.returnPressed.connect(self.btn.click)
        top = QHBoxLayout()
        top.addWidget(self.query, 1)
        top.addWidget(self.btn)
        self.rows = [TrackRow(theme, self.art) for _ in range(self.MAX)]
        self.empty = QLabel(tr("Busque uma música ou artista para ver até 10 resultados."))
        self.empty.setWordWrap(True)  # a narrow window: two lines, never cut
        self.empty.setObjectName("Muted")
        self.empty.setAlignment(Qt.AlignCenter)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(4)
        lay.addLayout(top)
        lay.addWidget(self.empty)
        from PySide6.QtWidgets import QFrame, QScrollArea, QWidget

        box = QWidget()
        rows = QVBoxLayout(box)
        rows.setContentsMargins(0, 0, 0, 0)
        rows.setSpacing(4)
        for r in self.rows:
            r.play.connect(self.play)
            r.add.connect(self.add)
            r.hide()
            rows.addWidget(r)
        rows.addStretch(1)
        scroll = QScrollArea()  # 15 results: they scroll inside the box, the page keeps its size
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        scroll.setWidget(box)
        lay.addWidget(scroll, 1)

    def set_tracks(self, tracks: list[dict]) -> None:
        tracks = tracks[:self.MAX]
        for i, r in enumerate(self.rows):
            if i < len(tracks):
                r.set_track(tracks[i])
            r.setVisible(i < len(tracks))
        self.empty.setVisible(not tracks)
        self.btn.setEnabled(True)


def play_column(table, col: int, rows, theme: str, on_play, playing):
    """A ▶ in column col of a library list, made only for the rows on screen as they scroll in (thousands at once
    froze the window). rows() gives the songs in row order, playing() the key that plays now. Returns refresh():
    call it after filling the table (with setRowCount(0) first, so no old button stays on another song)."""

    def key(s: dict) -> str:
        return play_key(s.get("name") or s.get("folder_name", ""), s.get("artist", ""))

    def refresh(*_args) -> None:
        songs = rows()
        # 10 songs in sight, the rest by scrolling: measured on the rows themselves (the screen scale changes them)
        row_h = table.rowHeight(0) if table.rowCount() else table.verticalHeader().defaultSectionSize()
        box = table.parentWidget() if isinstance(table.parentWidget(), QSplitter) else table
        # 7 songs and a slice of the 8th, so it shows there is more below; the note drawing beside follows it.
        # The same height empty or full (the header's own size: it may not be laid out yet)
        head = max(table.horizontalHeader().height(), table.horizontalHeader().sizeHint().height())
        h = head + int(7.4 * row_h) + 2 * table.frameWidth() - 28
        if getattr(table, "free_height", False):  # this list takes the room it has (at least 4 songs)
            box.setMinimumHeight(head + 4 * row_h)
            box.setMaximumHeight(16777215)
        else:
            box.setMaximumHeight(h)
            box.setMinimumHeight(h)
        top = max(0, table.rowAt(0))
        end = table.rowAt(table.viewport().height() - 1)
        end = max(end, top + 40)  # filled while hidden, the list has no height yet: make enough for the first screen
        for row in range(top, min(len(songs), end + 4)):
            if table.cellWidget(row, col) is None:
                s = songs[row]
                cell = SongCell(theme, "Ouvir esta música", size=28)
                cell.cover.setFixedSize(34, 34)  # the song's cover, then its ▶ (as in the other lists)
                import os

                pm = QPixmap(os.path.join(s["folder"], s["cover_file"])) if s.get("cover_file") else QPixmap()
                if pm.isNull():  # no picture in the folder: the cover drawn by the program
                    pm = QPixmap(stand_in_cover(s.get("name") or s.get("folder_name", "")))
                if not pm.isNull():
                    cell.set_cover(rounded(pm.scaled(34, 34, Qt.KeepAspectRatioByExpanding,
                                                     Qt.SmoothTransformation), 34, 6))
                cell.play.connect(lambda s=s: on_play(s))
                table.setCellWidget(row, col, cell)
                mark_row(table, row, bool(playing()) and key(s) == playing(), theme, col)

    def set_playing(now: str) -> None:
        for row, s in enumerate(rows()[:table.rowCount()]):
            if table.cellWidget(row, col) is not None:
                mark_row(table, row, bool(now) and key(s) == now, theme, col)

    table.verticalScrollBar().valueChanged.connect(refresh)
    refresh.set_playing = set_playing
    refresh()  # the height from the start, before any song is listed
    return refresh
