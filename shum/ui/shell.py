"""Window frame of SwitchWave: collapsible sidebar, global search, bottom task bar, main area with the hero art."""

from __future__ import annotations

from ..i18n import tr, tr_live

import html

from PySide6.QtCore import QEasingCurve, QEvent, QPoint, QPropertyAnimation, QRectF, QSize, QStringListModel, Qt, Signal
from PySide6.QtGui import QColor, QLinearGradient, QPainter, QPixmap, QStandardItem, QStandardItemModel
from PySide6.QtWidgets import (
    QButtonGroup, QCompleter, QFrame, QHBoxLayout, QLabel, QLineEdit, QListWidget, QListWidgetItem, QProgressBar, QPushButton, QSizePolicy,
    QVBoxLayout, QWidget,
)

from .design import SIDEBAR, asset, icon, icon_pixmap, tc


# ---------------------------------------------------------------- sidebar


class NavBar(QFrame):
    """Sidebar navigation. Row numbers are the indexes of the page stack (same API as the old QListWidget:
    setCurrentRow / currentRow / currentRowChanged)."""

    currentRowChanged = Signal(int)
    reload_requested = Signal(int)  # a double click on an item: that page starts over
    pin_clicked = Signal()  # "Fixar menu": always open beside the pages / back to opening under the mouse

    def eventFilter(self, obj, ev):  # noqa: N802 (Qt API)
        if ev.type() == QEvent.MouseButtonDblClick:
            row = next((r for r, b in self.buttons.items() if b is obj), None)
            if row is not None:
                self.reload_requested.emit(row)
                return True
        return False

    def __init__(self, theme: str):
        super().__init__()
        self.setObjectName("Sidebar")
        self.theme = theme
        self.collapsed = False
        self.compact = 0  # 0 normal rows, 1 tighter, 2 tightest (short window and/or the player open)
        self.player = None  # MiniPlayer, added by the window above the footer
        self.buttons: dict[int, QPushButton] = {}
        self._items: list[tuple[int, str, str]] = []
        self._extra: list[QWidget] = []  # section titles: hidden when collapsed
        self.group = QButtonGroup(self)
        self.group.setExclusive(True)
        self._row = -1

        self.logo = QLabel()
        self.logo.setAlignment(Qt.AlignCenter)
        self.logo.setAccessibleName(tr("SwitchWave — Ultimate Chart Manager"))
        self._logo_full = QPixmap(asset("img", "logo.png"))
        self._logo_icon = QPixmap(asset("img", "icon.png"))
        self.pinned = False  # the window says: open for good beside the pages, or a strip that opens under the mouse
        self.full_w = 0  # the open menu's width (the logo is drawn for it while the menu slides open)
        self.collapse_btn = self.pin_btn = QPushButton()  # right under the logo: seen at once, bigger than before
        self.pin_btn.setObjectName("PinMenu")
        self.pin_btn.setCursor(Qt.PointingHandCursor)
        self.pin_btn.setFocusPolicy(Qt.TabFocus)  # focus ring for the keyboard, not after a mouse click
        self.pin_btn.setIconSize(QSize(20, 20))
        self.pin_btn.setMinimumHeight(38)
        sp = self.pin_btn.sizePolicy()
        sp.setRetainSizeWhenHidden(True)  # hidden in the strip, its room kept: the icons below never move
        self.pin_btn.setSizePolicy(sp)
        self.pin_btn.clicked.connect(self.pin_clicked)

        self.lay = QVBoxLayout(self)
        self.lay.setContentsMargins(12, 14, 12, 12)
        self.lay.setSpacing(2)
        self.lay.addWidget(self.logo)
        self.lay.addSpacing(6)
        self.lay.addWidget(self.pin_btn)
        self.lay.addSpacing(4)
        self.version = QLabel("")
        self.version.setObjectName("NavSection")
        self.version.setAlignment(Qt.AlignCenter)
        self._bottom = QVBoxLayout()
        self._bottom.setSpacing(2)
        self._body = QVBoxLayout()
        self._body.setSpacing(2)
        self.lay.addLayout(self._body)
        self.lay.addLayout(self._bottom)
        # the rows from the top, the player under them: a player opening or growing never moves a row (the icons
        # stay on the same line with the menu open or as a strip)
        self.lay.addStretch(1)  # only what the rows could not take (they grow first, all by the same amount)
        self.lay.addWidget(self.version)
        self._refresh_collapse_icon()

    # building
    def add_section(self, title: str, bottom: bool = False) -> None:
        target = self._bottom if bottom else self._body
        line = QFrame()
        line.setObjectName("NavLine")
        target.addSpacing(10)
        target.addWidget(line)
        target.addSpacing(6)
        self._extra.append(line)
        if title:
            lab = QLabel(title)
            lab.setObjectName("NavSection")
            lab.title = title
            lab.setFixedHeight(lab.sizeHint().height())  # the same height without its text (strip): no row moves
            target.addWidget(lab)
            target.addSpacing(2)
            self._extra.append(lab)

    def add_item(self, row: int, text: str, icon_name: str, bottom: bool = False) -> QPushButton:
        b = QPushButton("  " + text)  # gap between icon and text
        b.setObjectName("NavItem")
        b.setCheckable(True)
        b.setFocusPolicy(Qt.TabFocus)
        b.setCursor(Qt.PointingHandCursor)
        b.setIconSize(QSize(20, 20))
        b.setIcon(icon(icon_name, tc(self.theme, "text2"), 20, active="#FFFFFF"))
        b.setAccessibleName(text)  # (no mouse tip: the menu opens with the names under the mouse)
        b.clicked.connect(lambda _=False, r=row: self.setCurrentRow(r))
        b.installEventFilter(self)
        b.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Fixed)  # every row the same height (update_density)
        self.group.addButton(b, row)
        self.buttons[row] = b
        self._items.append((row, text, icon_name))
        (self._bottom if bottom else self._body).addWidget(b)
        return b

    def _style_items(self) -> None:
        pad = (8, 5, 3)[self.compact] + getattr(self, "_roomy", 0)
        small = " font-size: 13px;" if self.compact == 2 else ""
        for b in self.buttons.values():
            css = (f"text-align: center; padding: {pad}px 0;" if self.collapsed else
                   f"padding: {pad}px 12px;{small}" if self.compact or pad != 9 else "")
            if b.styleSheet() != css:  # restyling is slow: only when it really changes
                b.setStyleSheet(css)
            # the same height with or without the name beside the icon (the name's line is 1 px shorter): the
            # icons stay on their lines when the menu opens
            h = max(b.sizeHint().height(), 2 * pad + b.iconSize().height() + 2)
            if b.height() != h or b.minimumHeight() != h:
                b.setFixedHeight(h)

    # QListWidget-like API
    def setCurrentRow(self, row: int) -> None:
        if row in self.buttons:
            self.buttons[row].setChecked(True)
        if row != self._row:
            self._row = row
            self.currentRowChanged.emit(row)

    def currentRow(self) -> int:
        return self._row

    def count(self) -> int:
        return len(self.buttons)

    # collapse
    def set_collapsed(self, on: bool) -> None:
        self.collapsed = on
        self.lay.setContentsMargins(*((8, 14, 8, 12) if on else (12, 14, 12, 12)))
        for row, text, _ in self._items:
            self.buttons[row].setText("" if on else "  " + text)
            self.buttons[row].setMinimumWidth(0)  # the full text's width would push the icon out of the narrow menu
        self._style_items()
        for w in self._extra:
            if isinstance(w, QLabel):
                w.setText("" if on else w.title)  # empty, not hidden: the rows under it keep their place
        if not on:
            self.version.setText(getattr(self, "_version_text", self.version.text()))
        else:
            self._version_text = self.version.text() or getattr(self, "_version_text", "")
            self.version.setText("")  # empty, not hidden: the same room both ways (nothing moves)
        self.version.setFixedHeight(self.version.fontMetrics().height() + 4)
        if self.player:
            self.player.set_compact(on)
        self._refresh_collapse_icon()
        self.update_logo()

    def set_pinned(self, on: bool) -> None:
        self.pinned = on
        self._refresh_collapse_icon()

    def _refresh_collapse_icon(self) -> None:
        b = self.pin_btn
        b.setVisible(not self.collapsed)  # the strip shows only the pages' icons (an empty box looked like a shadow)
        b.setIcon(icon("pin-off" if self.pinned else "pin", tc(self.theme, "primary2" if not self.pinned else "text2"), 20))
        b.setText("" if self.collapsed else "  " + (tr("Soltar menu") if self.pinned else tr("Fixar menu aberto")))
        b.setAccessibleName(tr("Soltar o menu: ele fica só com os ícones e abre quando o mouse passa por cima")
                            if self.pinned else tr("Fixar o menu aberto ao lado das páginas"))

    def update_logo(self) -> None:
        full = max(120, (self.full_w or self.width()) - 24)
        if self.collapsed:
            src, w = self._logo_icon, 44
        else:
            src, w = self._logo_full, full
        if src.isNull():
            return
        if not self._logo_full.isNull():  # the open menu's logo height in both: nothing under it moves
            self.logo.setFixedHeight(round(self._logo_full.height() * full / self._logo_full.width()))
        ratio = self.devicePixelRatioF()
        pm = src.scaledToWidth(int(w * ratio), Qt.SmoothTransformation)
        pm.setDevicePixelRatio(ratio)
        self.logo.setPixmap(pm)

    def update_density(self) -> None:
        """The full menu needs ~760 px and the open player ~220 more: shorter windows get tighter rows, so the
        items never squeeze into each other (the player's cover shrinks or steps aside first)."""
        # One spacing for every row, chosen by the window's height alone: the same with the menu open or as a
        # strip, with or without the player (every icon always in the same place). The player
        # sits under the rows and takes what is left (its cover gets smaller in a short window).
        if self.layout() is None:
            return
        h = self.height()
        level = 0 if h >= 840 else 1 if h >= 770 else 2  # room under the rows for the open player, always
        rows = [b for b in self.buttons.values() if b.isVisibleTo(self)]
        if rows and self.player is not None and rows[0].height() > 0:
            # the rows' spacing that still leaves the open player a cover of 120 px under them (rows, logo and
            # section titles measured as they are now; the same both ways, open or as a strip)
            from .player import COVER

            pads = (8, 5, 3)  # roomier rows first: the player's cover shrinks before the rows get tight
            top = min(b.geometry().top() for b in rows)
            extra = max(b.geometry().bottom() for b in rows) - top - sum(b.height() for b in rows)
            w = self.full_w or self.width()
            player = self.player.full_height(w) - max(48, min(COVER, w - 108)) + 90
            low = self.version.height() + 4 + self.layout().contentsMargins().bottom()
            level = next((lv for lv in (0, 1) if top + extra + len(rows) * (2 * pads[lv] + 22) + player + low <= h), 2)
        if level != self.compact or getattr(self, "_roomy", 0):
            self.compact, self._roomy = level, 0
            self._style_items()
            self.update_logo()

    def resizeEvent(self, ev):
        super().resizeEvent(ev)
        if getattr(self, "sliding", False):  # opening over the page: only the width moves; redrawn at the end
            return
        self.update_logo()
        self.update_density()
        if self.player and self.player.isVisible():
            self.player.fit_cover()


# ---------------------------------------------------------------- global search


class GlobalSearch(QLineEdit):
    """Top search (Início only): Enter searches the library; the small list under it sends the text to Explorar
    (chart sources) or to Modo anime instead. The list is a plain child of the window, not a popup: it never
    holds the mouse, so a click anywhere else (the side menu included) works at once and closes it."""

    library = Signal(str)
    online = Signal(str)
    anime = Signal(str)

    ROW = 34  # px: one choice

    def __init__(self, theme: str):
        super().__init__()
        self.setObjectName("GlobalSearch")
        self.setPlaceholderText(tr("Pesquisar músicas, artistas, animes…"))
        self.setAccessibleName(tr("Busca geral"))
        self.setClearButtonEnabled(True)
        self.addAction(icon("search", tc(theme, "primary2"), 20), QLineEdit.LeadingPosition)
        self.setMinimumWidth(300)
        self.setMaximumWidth(720)
        self.setFixedHeight(46)  # bigger than the other fields: the main way in from Início
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self.setStyleSheet(f"QLineEdit#GlobalSearch {{ font-size: 16px; padding: 0 14px; border-radius: 14px;"
                           f" border: 2px solid {tc(theme, 'primary')}; background: {tc(theme, 'surface')}; }}"
                           f"QLineEdit#GlobalSearch:focus {{ border-color: {tc(theme, 'primary2')}; }}")
        self._choices: list[tuple[str, str]] = []
        self.theme = theme
        self.pop: QListWidget | None = None  # made on first use, as a child of the window
        self.textEdited.connect(self._suggest)
        self.returnPressed.connect(self._enter)

    def _list(self) -> QListWidget:
        if self.pop is None or self.pop.parentWidget() is not self.window():
            t = self.theme
            self.pop = QListWidget(self.window())
            self.pop.setObjectName("SearchChoices")
            self.pop.setFocusPolicy(Qt.NoFocus)  # the typing stays in the field
            self.pop.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
            self.pop.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
            self.pop.setIconSize(QSize(16, 16))
            self.pop.setMouseTracking(True)
            self.pop.setStyleSheet(
                f"QListWidget#SearchChoices {{ background: {tc(t, 'bg')}; border: 1px solid {tc(t, 'border')};"
                f" border-radius: 10px; padding: 4px; outline: none; }}"
                f"QListWidget#SearchChoices::item {{ color: {tc(t, 'text')}; padding: 0 10px; border-radius: 8px;"
                f" height: {self.ROW}px; }}"
                f"QListWidget#SearchChoices::item:hover, QListWidget#SearchChoices::item:selected {{"
                f" background: {tc(t, 'primary')}; color: #FFFFFF; }}")
            self.pop.itemClicked.connect(lambda it: self._emit(it.data(Qt.UserRole)))
            self.pop.hide()
        return self.pop

    def _suggest(self, text: str) -> None:
        q = text.strip()
        if not q:
            self.hide_choices()
            return
        short = q if len(q) <= 40 else q[:39] + "…"
        self._choices = [(f"Na minha biblioteca: “{short}”", "library"),
                         (f"Procurar charts para baixar: “{short}”", "online"),
                         (f"Procurar anime: “{short}”", "anime")]
        pop = self._list()
        pop.clear()
        for label, kind in self._choices:
            name = {"library": "music", "online": "download", "anime": "tv"}[kind]
            it = QListWidgetItem(icon(name, tc(self.theme, "text"), 16), label)
            it.setData(Qt.UserRole, kind)
            pop.addItem(it)
        pop.setCurrentRow(0)
        at = self.mapTo(self.window(), QPoint(0, self.height() + 4))
        pop.setGeometry(at.x(), at.y(), self.width(), len(self._choices) * self.ROW + 10)  # three rows, no more
        pop.raise_()
        pop.show()

    def hide_choices(self) -> None:
        if self.pop is not None:
            self.pop.hide()

    def keyPressEvent(self, ev):
        pop = self.pop
        if pop is not None and pop.isVisible():
            if ev.key() in (Qt.Key_Down, Qt.Key_Up):
                step = 1 if ev.key() == Qt.Key_Down else -1
                pop.setCurrentRow((pop.currentRow() + step) % pop.count())
                return
            if ev.key() == Qt.Key_Escape:
                self.hide_choices()
                return
        super().keyPressEvent(ev)

    def mousePressEvent(self, ev):  # only a click in the field brings the choices back, never the mouse passing by
        super().mousePressEvent(ev)
        if self.text().strip() and not (self.pop and self.pop.isVisible()):
            self._suggest(self.text())

    def focusOutEvent(self, ev):
        super().focusOutEvent(ev)
        self.hide_choices()  # the list takes no focus: losing it means a click somewhere else

    def hideEvent(self, ev):
        super().hideEvent(ev)
        self.hide_choices()

    def _enter(self) -> None:
        pop = self.pop
        kind = pop.currentItem().data(Qt.UserRole) if pop and pop.isVisible() and pop.currentItem() else "library"
        self._emit(kind)

    def _emit(self, kind: str) -> None:
        q = self.text().strip()
        self.hide_choices()
        if q:
            getattr(self, kind).emit(q)


def round_button(theme: str, name: str, tip: str) -> QPushButton:
    """Square icon button of the top bar (back, forward, bell, help)."""
    b = QPushButton()
    b.setObjectName("TopBtn")
    b.setFixedSize(36, 36)
    b.setCursor(Qt.PointingHandCursor)
    b.setIcon(icon(name, tc(theme, "text"), 19))
    b.setIconSize(QSize(19, 19))
    b.setToolTip(tip)
    b.setAccessibleName(tip)
    b.setStyleSheet(f"QPushButton#TopBtn {{ background: {tc(theme, 'surface')}; border: 1px solid {tc(theme, 'border')};"
                    f" border-radius: 10px; }} QPushButton#TopBtn:hover {{ border-color: {tc(theme, 'violet')}; }}"
                    "QPushButton#TopBtn:disabled { background: transparent; }")
    return b


class NoticeBell(QPushButton):
    """The bell: the notices of this session (the ones that slid down from the top), newest first. A pink dot
    means there are notices not seen yet."""

    def __init__(self, theme: str):
        super().__init__()
        self.theme = theme
        self.notices: list[tuple[str, str]] = []  # (hh:mm, plain text)
        self.unread = 0
        self.setObjectName("TopBtn")
        self.setFixedSize(36, 36)
        self.setCursor(Qt.PointingHandCursor)
        self.setIcon(icon("bell", tc(theme, "text"), 19))
        self.setIconSize(QSize(19, 19))
        pill = "rgba(255,255,255,0.78)" if tc(theme, "bg") > "#8" else "transparent"  # light: a pill over the art
        self.setStyleSheet(f"QPushButton#TopBtn {{ background: {pill}; border: none; border-radius: 10px; }}"
                           f"QPushButton#TopBtn:hover {{ background: {tc(theme, 'surface')}; }}"
                           "QPushButton#TopBtn::menu-indicator { image: none; width: 0; }")
        self.clicked.connect(self.open_menu)
        self._tip()

    def _tip(self) -> None:
        t = tr("Avisos desta sessão") + (f" ({self.unread} novos)" if self.unread else "")
        self.setToolTip(t)
        self.setAccessibleName(t)

    def add(self, text: str) -> None:
        import re
        import time

        plain = re.sub(r"<[^>]+>", " ", text.replace("<br>", " · "))
        plain = html.unescape(" ".join(plain.split()))
        if plain:
            self.notices.insert(0, (time.strftime("%H:%M"), plain))
            del self.notices[50:]
            self.unread += 1
            self._tip()
            self.update()

    def open_menu(self) -> None:
        """A small panel: a title, the notices newest first (whole text, wrapped) and "Limpar"."""
        from PySide6.QtWidgets import (QLabel, QListWidget, QListWidgetItem, QMenu, QPushButton, QVBoxLayout,
                                       QWidget, QWidgetAction)

        m = QMenu(self)
        panel = QWidget()
        lay = QVBoxLayout(panel)
        lay.setContentsMargins(12, 10, 12, 10)
        lay.setSpacing(8)
        head = QLabel(tr("<b style='font-size:15px'>Avisos</b>&nbsp;&nbsp;<span style='color:gray'>os que apareceram "
                      "no topo da janela</span>"))
        lay.addWidget(head)
        if not self.notices:
            empty = QLabel(tr("Nenhum aviso por enquanto."))
            empty.setStyleSheet("padding: 18px 0; color: gray;")
            lay.addWidget(empty)
        else:
            lst = QListWidget()
            lst.setWordWrap(True)
            lst.setFixedWidth(420)
            lst.setStyleSheet("QListWidget { border: none; background: transparent; }"
                              " QListWidget::item { padding: 8px 4px; border-bottom: 1px solid rgba(128,128,128,0.25); }")
            for when, text in self.notices[:30]:
                lst.addItem(QListWidgetItem(f"{when}  ·  {text}"))
            lst.setFixedHeight(min(380, 30 + 54 * len(self.notices[:30])))
            lay.addWidget(lst)
            clear = QPushButton(tr("Limpar avisos"))
            clear.clicked.connect(lambda: (self._clear(), m.close()))
            lay.addWidget(clear)
        wa = QWidgetAction(m)
        wa.setDefaultWidget(panel)
        m.addAction(wa)
        self.unread = 0
        self._tip()
        self.update()
        m.exec(self.mapToGlobal(self.rect().bottomLeft()))

    def _clear(self) -> None:
        self.notices.clear()

    def paintEvent(self, ev):
        super().paintEvent(ev)
        if self.unread:
            p = QPainter(self)
            p.setRenderHint(QPainter.Antialiasing)
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(tc(self.theme, "sakura")))
            p.drawEllipse(QRectF(self.width() - 15, 7, 8, 8))


# ---------------------------------------------------------------- task bar


class TaskLine(QWidget):
    """One running task in the Central de Tarefas: type icon, description (song name in bold), real progress, ×."""

    cancel = Signal(str)

    def __init__(self, theme: str):
        super().__init__()
        self.theme, self.key = theme, ""
        self.ic = QLabel()
        self.ic.setFixedSize(24, 24)
        self.what = QLabel()
        self.what.setTextFormat(Qt.RichText)
        self.bar = QProgressBar()
        self.bar.setTextVisible(False)
        self.bar.setFixedHeight(8)
        self.pct = QLabel()
        self.pct.setFixedWidth(170)
        self.x = QPushButton()
        self.x.setObjectName("PlayerBtn")
        self.x.setFixedSize(26, 26)
        self.x.setIcon(icon("x", tc(theme, "text2"), 16))
        self.x.setToolTip(tr("Cancelar esta tarefa"))
        self.x.setStyleSheet("QPushButton { border: none; background: transparent; border-radius: 13px; }"
                             f"QPushButton:hover {{ background: {tc(theme, 'surface2')}; }}")
        self.x.clicked.connect(lambda: self.cancel.emit(self.key))
        self.ic.hide()  # the Central's own icon already says what it is: no second icon per line
        lay = QHBoxLayout(self)
        lay.setContentsMargins(46, 0, 0, 0)  # lined up under the title
        lay.setSpacing(12)
        lay.addWidget(self.what, 3)
        lay.addWidget(self.bar, 3)
        lay.addWidget(self.pct)
        lay.addWidget(self.x)

    def show_task(self, t: dict) -> None:
        from .tasks_page import task_kind

        label, tok, ic = task_kind(t["what"])
        col = tc(self.theme, tok)
        self.key = t.get("key", "")
        self.ic.setPixmap(icon_pixmap(ic, col, 20, self.devicePixelRatioF()))
        self.ic.setToolTip(label)
        what = html.escape(t["what"])
        if ": " in what:  # "Baixando charts: <b>Kaze no Utagoe</b>"
            head, rest = what.split(": ", 1)
            what = f"{head}: <b>{rest}</b>"
        note = t.get("note", "")
        if note:  # what it is doing right now (which song, which step)
            what += f" <span style='color:{tc(self.theme, 'text2')}'>— {html.escape(note)}</span>"
        self.what.setText(what)
        self.what.setToolTip(t["what"] + (f"\n{note}" if note else ""))
        if getattr(self, "_col", "") != col:  # a style change is expensive: only when the type changes
            self._col = col
            self.bar.setStyleSheet(
                f"QProgressBar {{ background: {tc(self.theme, 'surface2')}; border: none; border-radius: 4px; }}"
                f"QProgressBar::chunk {{ border-radius: 4px; background: qlineargradient(x1:0, y1:0, x2:1, y2:0,"
                f" stop:0 {col}, stop:1 {tc(self.theme, 'violet')}); }}")
        v, m = t["value"], t["maximum"]
        self.bar.setVisible(not str(t.get("key", "")).startswith("queued"))
        if str(t.get("key", "")).startswith("queued"):  # waiting: no moving bar, it is not running yet
            self.pct.setText(tr("na fila"))
        elif m > 0:
            frac = min(v, m) / m
            self.bar.setRange(0, 1000)
            self.bar.setValue(int(frac * 1000))
            self.pct.setText(tr('{0}%  ({1} de {2})').format(int(frac * 100), v, m))
        else:  # no known total: moving bar, no invented number
            self.bar.setRange(0, 0)
            note = t.get("note", "").split(" · ")[0].replace("Pode demorar: ", "")
            self.pct.setText(note[:28] + ("…" if len(note) > 28 else "") if note else "em andamento")
            self.pct.setToolTip(t.get("note", ""))
        self.x.setVisible(bool(t.get("cancellable")))


class TaskBar(QFrame):
    """Central de Tarefas at the bottom of every page: what is really running, by type, with progress and ×."""

    clicked = Signal()  # open the full Central de Downloads page
    cancel = Signal(str)  # task key
    clear_done = Signal()
    CATS = [("", "Todas"), ("Download", "Downloads"), ("Conversão", "Conversões"), ("IA", "IA")]

    def __init__(self, theme: str):
        super().__init__()
        self.setObjectName("TaskBar")
        self.setCursor(Qt.PointingHandCursor)
        self.setToolTip(tr("Abrir a Central de Downloads e tarefas"))
        self.setAccessibleName(tr("Central de Downloads"))
        self.setFocusPolicy(Qt.StrongFocus)
        self.theme = theme
        self.tasks: list[dict] = []
        self.cat = ""
        self.ic = QLabel()
        self.ic.setObjectName("TaskIcon")
        self.ic.setFixedSize(34, 34)
        self.ic.setAlignment(Qt.AlignCenter)
        self.ic.setPixmap(icon_pixmap("download", tc(theme, "wave"), 22, self.devicePixelRatioF()))
        self.title = QLabel(tr("Central de Downloads"))
        self.title.setStyleSheet("font-weight: 700; font-size: 15px;")
        self.label = QLabel(tr("Nenhuma tarefa em andamento"))
        self.label.setObjectName("Muted")
        names = QVBoxLayout()
        names.setSpacing(0)
        names.addWidget(self.title)
        names.addWidget(self.label)
        pv, pb = tc(theme, "violet"), tc(theme, "border")
        pill_css = (f"QPushButton {{ border: 1px solid {pb}; border-radius: 12px; padding: 3px 14px; min-height: 16px;"
                    f" background: {tc(theme, 'surface')}; }} QPushButton:hover {{ border-color: {pv}; }}"
                    f"QPushButton:checked {{ background: qlineargradient(x1:0, y1:0, x2:1, y2:0,"
                    f" stop:0 {tc(theme, 'primary')}, stop:1 {pv}); border-color: {pv}; color: #FFFFFF; }}")
        self.pills: dict[str, QPushButton] = {}
        group = QButtonGroup(self)
        for code, label in self.CATS:
            b = QPushButton(tr(label))
            b.setCheckable(True)
            b.setStyleSheet(pill_css)
            b.setCursor(Qt.PointingHandCursor)
            b.clicked.connect(lambda _=False, c=code: self._pick(c))
            group.addButton(b)
            self.pills[code] = b
        self.pills[""].setChecked(True)
        self.clear_btn = QPushButton(tr("Limpar concluídas"))
        self.clear_btn.setIcon(icon("trash-2", tc(theme, "text2"), 14))
        self.clear_btn.setToolTip(tr("Limpa a lista de tarefas concluídas e com erro desta sessão"))
        self.clear_btn.clicked.connect(self.clear_done)
        self.open_btn = QPushButton()
        self.open_btn.setObjectName("PlayerBtn")
        self.open_btn.setIcon(icon("chevron-up", tc(theme, "text2"), 16))
        self.open_btn.setToolTip(tr("Abrir a Central de Downloads (fila, concluídas, relatórios)"))
        self.open_btn.setStyleSheet("QPushButton { border: none; background: transparent; }")
        self.open_btn.clicked.connect(self.clicked)
        head = QHBoxLayout()
        head.setSpacing(10)
        head.addWidget(self.ic)
        head.addLayout(names)
        head.addSpacing(16)
        for b in self.pills.values():
            head.addWidget(b)
        head.addStretch(1)
        self.clear_btn.hide()  # (the Central de Downloads page has the full list; the bar is only what runs)
        self.open_btn.hide()  # a click anywhere on the bar opens it
        self.lines: list[TaskLine] = []
        self.rows = QVBoxLayout()
        self.rows.setSpacing(0)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(12, 6, 14, 6)
        lay.setSpacing(2)
        lay.addLayout(head)
        lay.addLayout(self.rows)
        self.bar = QProgressBar()  # the one loading bar, under the line
        self.bar.setTextVisible(False)
        self.bar.setFixedHeight(6)
        # its own colors (the tutorial's cyan to pink), apart from the purple buttons around it
        self.bar.setStyleSheet("QProgressBar { background: rgba(255,255,255,0.08); border: none; border-radius: 3px; }"
                               "QProgressBar::chunk { border-radius: 3px; background: qlineargradient(x1:0, y1:0, "
                               "x2:1, y2:0, stop:0 #35C9EB, stop:0.5 #8B5CF6, stop:1 #EC4899); }")
        self.bar.hide()
        from PySide6.QtCore import QTimer

        self._angle = 0.0  # the light turning around the bar while a task runs (as around the tutorial's buttons)
        self._spin = QTimer(self)
        self._spin.setInterval(30)
        self._spin.timeout.connect(self._turn)
        lay.addWidget(self.bar)
        self.x = QPushButton(tr("Cancelar tarefa"))  # a real button with words, not a lone ×
        self.x.setIcon(icon("x", tc(theme, "text"), 14))
        self.x_key = ""
        self.x.clicked.connect(lambda: self.cancel.emit(self.x_key))
        head.addWidget(self.x)
        # "Minimizar": only a turning ring stays in the corner (a task still runs); a click on it opens the bar again
        from .widgets import Spinner

        self.min_btn = QPushButton()
        self.min_btn.setIcon(icon("chevron-down", tc(theme, "text"), 16))
        self.min_btn.setToolTip(tr("Minimizar: fica só uma rodinha girando no canto enquanto a tarefa roda"))
        self.min_btn.setAccessibleName(tr("Minimizar a Central de Downloads"))
        self.min_btn.clicked.connect(lambda: self.set_minimized(True))
        head.addWidget(self.min_btn)
        self.mini = Spinner(tc(theme, "violet"), 34)
        self.mini.setToolTip(tr("Tarefa rodando em segundo plano: clique para ver"))
        self.mini.clicked.connect(lambda: self.set_minimized(False))
        self.mini_row = QHBoxLayout()
        self.mini_row.setContentsMargins(0, 0, 0, 0)
        self.mini_row.addStretch(1)
        self.mini_row.addWidget(self.mini)
        lay.addLayout(self.mini_row)
        self.mini.hide()
        self.minimized = False
        self._heads = [self.ic, self.title, self.label, self.x, self.min_btn]
        self.label.setMinimumWidth(120)
        self.show_tasks([])

    def _turn(self) -> None:
        self._angle = (self._angle - 4) % 360
        self.update()

    def _glow_on(self) -> bool:
        return not self.minimized and self.isVisible() and any(
            not str(t.get("key", "")).startswith("queued") for t in getattr(self, "tasks", []))

    def paintEvent(self, ev) -> None:  # noqa: N802 (Qt API)
        super().paintEvent(ev)
        if not self._glow_on():
            if self._spin.isActive():
                self._spin.stop()
            return
        if not self._spin.isActive():
            self._spin.start()
        from PySide6.QtCore import QRectF
        from PySide6.QtGui import QColor, QConicalGradient, QPainter, QPen

        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        r = QRectF(self.rect()).adjusted(1, 1, -1, -1)
        g = QConicalGradient(r.center(), self._angle)
        g.setColorAt(0.0, QColor(53, 201, 235, 255))
        g.setColorAt(0.18, QColor(236, 72, 153, 230))
        g.setColorAt(0.35, QColor(139, 92, 246, 0))
        g.setColorAt(1.0, QColor(53, 201, 235, 255))
        p.setPen(QPen(g, 2))  # a little thinner than the tutorial's
        p.setBrush(Qt.NoBrush)
        p.drawRoundedRect(r, 14, 14)
        p.end()

    def set_minimized(self, on: bool) -> None:
        self.minimized = on
        self.update()
        for w in self._heads:
            w.setVisible(not on)
        self.bar.setVisible(not on and bool(self.tasks))
        self.mini.set_running(on)
        self.setAttribute(Qt.WA_StyledBackground, not on)
        self.setStyleSheet("#TaskBar { background: transparent; border: none; }" if on else "")
        if not on:
            self.show_tasks(self.tasks)

    def _pick(self, code: str) -> None:
        self.cat = code
        self._fill()

    def show_tasks(self, tasks: list) -> None:
        """tasks: dicts (key, what, value, maximum, cancellable[, note]) or (what, value, maximum) tuples.
        Always one line (what runs now, in short, and how many wait) with one bar under it: the bar never grows
        with the number of tasks. Every task in detail: the Central de Downloads page (a click here)."""
        self.tasks = [t if isinstance(t, dict) else {"key": "", "what": t[0], "value": t[1], "maximum": t[2]}
                      for t in tasks]
        self.tasks = [{**t, "what": tr_live(t["what"]), "note": tr_live(t.get("note", ""))} for t in self.tasks]
        run = [t for t in self.tasks if not str(t.get("key", "")).startswith("queued")]
        waiting = len(self.tasks) - len(run)
        for b in self.pills.values():
            b.hide()  # the filters live on the full page
        for line in self.lines:
            line.hide()
        if not run:
            self.label.setText(tr("Nenhuma tarefa em andamento") + (tr(" · {0} na fila").format(waiting) if waiting else ""))
            self.label.setToolTip("")
            self.bar.hide()
            self.x.hide()
            return
        t = run[0]
        what = t["what"].strip()
        note = t.get("note", "")
        extra = [tr("+{0} em andamento").format(len(run) - 1) if len(run) > 1 else "",
                 tr("{0} na fila").format(waiting) if waiting else ""]
        mx, val = int(t.get("maximum") or 0), int(t.get("value") or 0)
        # the time left, always going down (the same clock as the Central's rows): the task's own pace when it
        # tells how far it is, else how long the same kind took before on this PC
        from .tasks_page import Clock

        clock = getattr(self, "_clock", None)
        if clock is None or clock.what != what:
            clock = self._clock = Clock()
            clock.what = what  # (only read here: the Central's own rows teach the times, never twice)
        left = "" if t.get("timed") or "faltam" in note or "min" in note else clock.text(val / mx if mx > 0 else 0.0, mx)
        text = " · ".join(x for x in [what.rstrip(":") + (f" — {note}" if note else "")] + extra + [left] if x)
        self.label.setText(self.label.fontMetrics().elidedText(text, Qt.ElideRight, max(200, self.label.width(), self.width() - 460)))
        self.label.setToolTip("\n".join(x["what"] + (f" — {x['note']}" if x.get("note") else "") for x in self.tasks))
        self.bar.setRange(0, mx if mx > 0 else 0)  # 0: a moving bar when the size is unknown
        if mx > 0:
            self.bar.setValue(val)
        self.bar.setVisible(not self.minimized)
        self.mini.setToolTip(text)
        if self.minimized:
            self.x.hide()
            return
        self.x.setVisible(bool(t.get("cancellable", True)) and bool(t.get("key")))
        self.x_key = t.get("key", "")

    def _fill(self) -> None:
        self.show_tasks(self.tasks)

    def set_can_clear(self, on: bool) -> None:
        self.clear_btn.setEnabled(on)

    def mousePressEvent(self, ev):
        if ev.button() == Qt.LeftButton and not self.minimized:
            self.clicked.emit()
        super().mousePressEvent(ev)

    def keyPressEvent(self, ev):
        if ev.key() in (Qt.Key_Return, Qt.Key_Enter, Qt.Key_Space):
            self.clicked.emit()
        else:
            super().keyPressEvent(ev)


# ---------------------------------------------------------------- main area (hero art behind the home page)


class MainArea(QWidget):
    """Paints the background and, on the home page only, the guitarist illustration blended into it with
    gradients (never stretched; cropped and faded instead)."""

    def __init__(self, theme: str):
        super().__init__()
        self.setObjectName("MainArea")
        self.theme = theme
        self.show_hero = False
        self.hero_bottom = 320  # y (in this widget) where the art has faded out
        self.scroll = 0
        self._src = QPixmap(asset("img", "hero.jpg"))
        self._cache: tuple[tuple, QPixmap] | None = None

    def set_hero(self, on: bool, bottom: int | None = None, scroll: int | None = None) -> None:
        changed = on != self.show_hero
        self.show_hero = on
        if bottom is not None and bottom != self.hero_bottom:
            self.hero_bottom, changed = bottom, True
        if scroll is not None and scroll != self.scroll:
            self.scroll, changed = scroll, True
        if changed:
            self.update()

    def _scaled(self, w: int) -> QPixmap:
        ratio = self.devicePixelRatioF()
        key = (w, ratio)
        if not self._cache or self._cache[0] != key:
            pm = self._src.scaledToWidth(int(w * ratio), Qt.SmoothTransformation)
            pm.setDevicePixelRatio(ratio)
            self._cache = (key, pm)
        return self._cache[1]

    def paintEvent(self, ev):
        p = QPainter(self)
        bg = QColor(tc(self.theme, "bg"))
        p.fillRect(self.rect(), bg)
        if not self.show_hero or self._src.isNull():
            return
        W = self.width()
        # sized by the hero's height (not the window's width): the same picture, whole, windowed or full screen
        ratio = self._src.width() / self._src.height()
        # at least half the window wide (full screen too), never past 90 %; it fades out behind the first cards
        img_w = min(int(W * 0.9), max(int(max(260, self.hero_bottom * 1.12) * ratio), int(W * 0.5)))
        img_h = int(img_w / ratio)
        left = W - img_w + int(img_w * 0.04)  # a little cropped on the right, like the reference
        top = -int(img_h * 0.04) - self.scroll
        bottom = max(self.hero_bottom, min(img_h - int(img_h * 0.04), self.hero_bottom + 160)) - self.scroll
        p.save()
        p.setClipRect(0, 0, W, max(0, bottom))
        p.drawPixmap(left, top, self._scaled(img_w))
        # horizontal blend: background on the left (text stays legible) into the art on the right
        g = QLinearGradient(left, 0, left + img_w * 0.42, 0)
        g.setColorAt(0.0, bg)
        g.setColorAt(0.45, QColor(bg.red(), bg.green(), bg.blue(), 170))
        g.setColorAt(1.0, QColor(bg.red(), bg.green(), bg.blue(), 0))
        p.fillRect(QRectF(left, top, img_w * 0.42 + 1, img_h), g)
        if left > 0:
            p.fillRect(QRectF(0, top, left, img_h), bg)
        # vertical blend: the art fades out before the cards
        fade_top = bottom - max(140, int(img_h * 0.30))
        v = QLinearGradient(0, fade_top, 0, bottom)
        v.setColorAt(0.0, QColor(bg.red(), bg.green(), bg.blue(), 0))
        v.setColorAt(1.0, bg)
        p.fillRect(QRectF(0, fade_top, W, bottom - fade_top + 1), v)
        p.restore()


def fade_in(widget: QWidget, ms: int = 160) -> None:
    """Short opacity animation when a page appears (no continuous effects)."""
    from PySide6.QtWidgets import QGraphicsOpacityEffect

    eff = QGraphicsOpacityEffect(widget)
    widget.setGraphicsEffect(eff)
    anim = QPropertyAnimation(eff, b"opacity", widget)
    anim.setDuration(ms)
    anim.setStartValue(0.0)
    anim.setEndValue(1.0)
    anim.setEasingCurve(QEasingCurve.OutCubic)
    anim.finished.connect(lambda: widget.setGraphicsEffect(None))
    anim.start()
