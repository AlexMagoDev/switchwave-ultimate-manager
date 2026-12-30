"""Small reusable SwitchWave components shared by the pages."""

from __future__ import annotations

from ..i18n import tr, tr_live
import html
import os

from PySide6.QtCore import QEvent, QObject, QPoint, QPointF, QRect, QRectF, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QAction, QIcon
from PySide6.QtWidgets import (QAbstractButton, QAbstractItemView, QAbstractSlider, QButtonGroup, QComboBox, QFrame,
                               QHBoxLayout, QHeaderView, QLabel, QLayout, QLineEdit, QMenu, QPushButton, QTabBar, QVBoxLayout, QWidget,
                               QWidgetItem)

from .theme import color


class ChipBar(QFrame):
    """Segmented chips driving an existing QComboBox (the combo stays the single source of truth, so the page
    logic does not change). Labels can show live counts with `set_counts`. When the window is too narrow for the
    chips, the combo itself is shown instead."""

    def __init__(self, combo: QComboBox, labels: list[str] | None = None):
        super().__init__()
        self.setObjectName("Segmented")
        self.combo = combo
        self.labels = labels or [combo.itemText(i) for i in range(combo.count())]
        self.group = QButtonGroup(self)
        self.buttons: list[QPushButton] = []
        lay = QHBoxLayout(self)
        lay.setContentsMargins(3, 3, 3, 3)
        lay.setSpacing(2)
        for i, text in enumerate(self.labels):
            b = QPushButton(tr_live(text))
            b.setObjectName("Chip")
            b.setCheckable(True)
            b.setFocusPolicy(Qt.TabFocus)
            b.setToolTip(tr_live(combo.itemText(i)))  # the full name, also when the chip is short
            b.setCursor(Qt.PointingHandCursor)
            b.clicked.connect(lambda _=False, i=i: combo.setCurrentIndex(i))
            self.group.addButton(b, i)
            self.buttons.append(b)
            lay.addWidget(b)
        lay.addWidget(combo)
        combo.hide()
        combo.currentIndexChanged.connect(self._sync)
        self._sync(combo.currentIndex())

    def sizeHint(self):  # always ask for the room the chips need, so they come back when there is space
        m = self.layout().contentsMargins()
        shown = [b for b in self.buttons if b not in getattr(self, "off", ())]
        w = sum(max(b.sizeHint().width(), b.minimumWidth()) for b in shown) + self.layout().spacing() * len(shown)
        return QSize(w + m.left() + m.right(), super().sizeHint().height())

    def minimumSizeHint(self):
        if getattr(self, "keep", False):  # always chips: the layout gives them their room
            return self.sizeHint()
        return self.combo.minimumSizeHint() + QSize(8, 6)

    def resizeEvent(self, ev):
        super().resizeEvent(ev)
        self._check()

    def showEvent(self, ev):
        super().showEvent(ev)
        self.updateGeometry()
        self._check()

    def _check(self) -> None:
        narrow = self.width() < self.sizeHint().width() and not getattr(self, "keep", False)
        if narrow != self.combo.isVisible():
            self.combo.setVisible(narrow)
            for b in self.buttons:
                b.setVisible(not narrow and b not in getattr(self, "off", ()))

    def hide_chip(self, i: int) -> None:
        """A choice kept in the combo for the program's own use, with no chip."""
        self.off = getattr(self, "off", set()) | {self.buttons[i]}
        self.buttons[i].hide()
        self.updateGeometry()

    def _sync(self, i: int) -> None:
        if 0 <= i < len(self.buttons):
            self.buttons[i].setChecked(True)

    def set_counts(self, counts: dict) -> None:
        """counts: combo data -> number shown after the label."""
        for i, b in enumerate(self.buttons):
            n = counts.get(self.combo.itemData(i))
            b.setText(tr_live(self.labels[i]) + (f"  {n}" if n is not None else ""))
            self.combo.setItemText(i, b.text().replace("  ", " — "))  # narrow windows show the combo
        self.updateGeometry()  # hidden chips do not ask for their new width themselves
        self._check()


QUICK_TASK = 3.0  # seconds: a task shorter than this makes no end sound, and starts close together sound once


def task_sound(win, kind: str, since: float | None = None) -> None:
    """A task or download starting ("start": two soft notes going up) or ending ("end": going down), from
    shum/assets/sounds/task_*.wav (made by packaging/make_task_sounds.py). Off with Configurações › Sons.
    Quick ones stay quiet: one start sound for tasks that begin close together, and an end sound only when the
    task took QUICK_TASK seconds or more (since: when it started)."""
    import time

    if getattr(win, "quiet", False) or not win.isVisible():
        return
    now = time.monotonic()
    # tasks one right after another (playlist found → charts searched → found…) are one chain: one sound when
    # it starts and one when the last one ends, never one per step
    last = getattr(win, "_task_event_at", -99.0)
    win._task_event_at = now
    if kind == "start":
        win._end_token = getattr(win, "_end_token", 0) + 1  # an end waiting to sound: the chain goes on
        if now - last < CHAIN_GAP:
            return
        win._chain_start = now
        win._last_start_sound = now
        return _play_task_sound(win, kind)
    begun = min(since if since is not None else now, getattr(win, "_chain_start", now))
    if now - begun < QUICK_TASK:
        return
    win._end_token = token = getattr(win, "_end_token", 0) + 1
    from PySide6.QtCore import QTimer

    def later():  # a moment later, only if no other task started meanwhile
        if getattr(win, "_end_token", 0) == token:
            _play_task_sound(win, "end")
    QTimer.singleShot(int(END_WAIT * 1000), later)


CHAIN_GAP = 15.0  # seconds: a task starting this soon after another started or ended belongs to the same chain
END_WAIT = 2.5  # seconds the end sound waits, in case the next step of the chain starts


def _play_task_sound(win, kind: str) -> None:
    import time

    if not getattr(getattr(win, "settings", None), "sounds", True):
        return
    try:
        sounds = win.__dict__.setdefault("_task_sounds", {})
        style_now = getattr(getattr(win, "settings", None), "sound_style", "suave")
        if sounds.get("_style") != style_now:  # another style chosen in Configurações: load it again
            sounds.clear()
            sounds["_style"] = style_now
        if kind not in sounds:
            from PySide6.QtCore import QUrl
            from PySide6.QtMultimedia import QSoundEffect

            from .design import asset

            style = getattr(getattr(win, "settings", None), "sound_style", "suave") or "suave"
            suffix = "" if style == "suave" else f"_{style}"  # Configurações › Sons das tarefas
            s = QSoundEffect(win)
            s.setSource(QUrl.fromLocalFile(asset("sounds", f"task_{kind}{suffix}.wav")))
            s.setVolume(0.55)
            sounds[kind] = s
        sounds[kind].play()
        win._task_sound_at = time.monotonic()
    except Exception:  # noqa: BLE001 (no sound device: nothing else changes)
        pass


STEP_NUM = "<span style='font-size:22px; font-weight:700'>{0}</span>"  # the purple step number, a little bigger


class FreeColumns(QObject):
    """Every list's columns can be dragged wider or narrower. A column that fills the rest of a list (Stretch) or
    fits its text (ResizeToContents) cannot be dragged in Qt: when the mouse reaches a header, those columns keep
    the width they have and become draggable, and the last column fills the rest instead. Nothing changes on
    screen until the user drags."""

    def eventFilter(self, obj, ev):
        if ev.type() == QEvent.Enter and isinstance(obj, QHeaderView) and obj.orientation() == Qt.Horizontal \
                and not obj.property("free_columns"):
            obj.setProperty("free_columns", True)
            fixed = (QHeaderView.Stretch, QHeaderView.ResizeToContents, QHeaderView.Fixed)
            lead = obj.property("fixed_cols") or []  # the checkbox / cover / ▶ block at the start stays as it is
            sizes = [(i, obj.sectionSize(i)) for i in range(obj.count())
                     if obj.sectionResizeMode(i) in fixed and i not in lead]
            if sizes:
                for i, w in sizes:
                    obj.setSectionResizeMode(i, QHeaderView.Interactive)
                    obj.resizeSection(i, w)
                obj.setStretchLastSection(True)
            obj.viewport().setMouseTracking(True)  # the cursor below follows the mouse over the titles
        if ev.type() == QEvent.MouseMove and isinstance(obj.parent(), QHeaderView) \
                and obj.parent().orientation() == Qt.Horizontal and obj is obj.parent().viewport():
            self._cursor(obj.parent(), ev.position().toPoint().x())
        return False

    @staticmethod
    def _cursor(hdr, x: int) -> None:
        """Like a spreadsheet: ↔ on the line between two titles (drag to resize), a hand on a title that sorts
        when clicked. Set after the header's own handling (which resets the cursor)."""
        shape = None
        for col in range(hdr.count()):
            if hdr.isSectionHidden(col):
                continue
            edge = hdr.sectionViewportPosition(col) + hdr.sectionSize(col)
            if abs(x - edge) <= 4 and hdr.sectionResizeMode(col) == QHeaderView.Interactive:
                shape = Qt.SplitHCursor
                break
        if shape is None:
            col = hdr.logicalIndexAt(x)
            model = hdr.model()
            titled = col >= 0 and model is not None and str(model.headerData(col, Qt.Horizontal) or "").strip()
            skip = getattr(getattr(hdr, "_sort_hints", None), "skip", ())
            if (titled or col == getattr(hdr, "_check_col", -1)) and hdr.sectionsClickable() and col not in skip:
                shape = Qt.PointingHandCursor
        vp = hdr.viewport()
        QTimer.singleShot(0, lambda: vp.setCursor(shape) if shape is not None else vp.unsetCursor())




CHECK_W = 46  # the box and its ⇅: the cover and the title come right after them


class _LeadColumns(QObject):
    """The ticks (and the cover and ▶ beside them) never leave the start of a list: they cannot be dragged, and a
    column dropped before them goes right after."""

    def __init__(self, hdr):
        super().__init__(hdr)
        self.hdr, self._busy = hdr, False
        hdr.sectionMoved.connect(self.keep)
        hdr.viewport().installEventFilter(self)

    def cols(self) -> list[int]:
        lead = [c for c in self.hdr.property("fixed_cols") or [] if c != self.hdr._check_col]
        return [self.hdr._check_col, *lead]

    def keep(self, *_a) -> None:
        if self._busy:
            return
        self._busy = True
        for i, c in enumerate(self.cols()):
            if self.hdr.visualIndex(c) != i:
                self.hdr.moveSection(self.hdr.visualIndex(c), i)
        self._busy = False

    def eventFilter(self, obj, ev):  # noqa: N802 (Qt API)
        if ev.type() == QEvent.MouseButtonPress:
            self.hdr.setSectionsMovable(self.hdr.logicalIndexAt(ev.position().toPoint()) not in self.cols())
        return False


def check_column(table, col: int, toggle_all) -> None:
    """The ticks in a column of their own, always the first one: a click on its title (a small box) sorts the list
    with the ticked rows first, like the title of any other column; a double click calls toggle_all, what the
    page's "Selecionar tudo" does. Fill it with tick_item()."""
    from PySide6.QtCore import QTimer

    hdr = table.horizontalHeader()
    if getattr(hdr, "_check_timer", None) is None:
        hdr._check_timer = QTimer(hdr, singleShot=True)  # a click waits to know whether a second one comes

        def double(c: int) -> None:
            if c == hdr._check_col:
                hdr._check_timer.stop()
                toggle_all()
        hdr.sectionDoubleClicked.connect(double)
        hdr._check_timer.timeout.connect(lambda: hdr._sort_ticks())
        hdr._lead = _LeadColumns(hdr)
    hdr._check_col = col
    hdr.setSectionResizeMode(col, QHeaderView.Fixed)
    table.setColumnWidth(col, CHECK_W)
    hdr.moveSection(hdr.visualIndex(col), 0)
    it = table.horizontalHeaderItem(col)
    if it is not None:
        it.setToolTip(tr("Um clique: marcadas primeiro. Dois cliques: marcar ou desmarcar todas."))


def set_undo(button, on: bool) -> None:
    """A button that does something and, when it is already done, undoes it: the logo's pink while it undoes. For any
    main button (#Primary) of the program with both actions."""
    if bool(button.property("undo")) != on:
        button.setProperty("undo", on)
        button.style().unpolish(button)
        button.style().polish(button)


def tick_item(on: bool, can: bool = True):
    """The box of one row; can=False: an empty box that cannot be ticked."""
    from PySide6.QtWidgets import QTableWidgetItem

    it = QTableWidgetItem("")
    it.setFlags(Qt.ItemIsEnabled | Qt.ItemIsSelectable | (Qt.ItemIsUserCheckable if can else Qt.NoItemFlags))
    it.setCheckState(Qt.Checked if on and can else Qt.Unchecked)
    return it


def fixed_lead(table, cols) -> None:
    """The checkbox, cover and ▶ columns at the start of a list: one block that is never dragged wider or
    narrower (no ↔ on its edges), always first."""
    hdr = table.horizontalHeader()
    for c in cols:
        hdr.setSectionResizeMode(c, QHeaderView.Fixed)
    hdr.setProperty("fixed_cols", list(cols))


def step_label(theme: str, n: str, text: str) -> QLabel:
    lab = QLabel()
    lab.setStyleSheet("font-size: 17px; font-weight: 600;")
    lab.step = (theme, n, text)
    set_step_done(lab, False)
    return lab


def set_step_done(lab: QLabel, done: bool) -> None:
    """Every step keeps its number; a finished one gets a green ✓ beside it."""
    theme, n, text = lab.step
    mark = f"<span style='color:{color(theme, 'accent')}'>{STEP_NUM.format(n)}</span>"
    if done:
        mark += f"&nbsp;<span style='color:{color(theme, 'ok')}'>{STEP_NUM.format('✓')}</span>"
    lab.setText(tr('{0}&nbsp; {1}').format(mark, tr_live(text)))
    lab.setToolTip(tr("Feito") if done else "")


def toggle_section(text: str, content: QWidget, tip: str = "") -> QPushButton:
    """A button that shows/hides `content` (progressive disclosure)."""
    b = QPushButton(tr_live(text))
    b.setCheckable(True)
    if tip:
        b.setToolTip(tr_live(tip))
    content.hide()
    b.toggled.connect(content.setVisible)
    return b


class FlowLayout(QLayout):
    """A row that wraps to the next line instead of squeezing its widgets: in a narrow window the buttons keep
    their full text. Same calls as the QHBoxLayout rows it replaces (addStretch is a no-op)."""

    def __init__(self, parent: QWidget | None = None, spacing: int = 8):
        super().__init__(parent)
        self._items = []
        self._stretch: dict[int, int] = {}  # widget id -> stretch: takes what is left of its line
        self.setContentsMargins(0, 0, 0, 0)
        self.setSpacing(spacing)

    def addItem(self, item):
        self._items.append(item)

    def addStretch(self, stretch: int = 0):
        pass

    def addSpacing(self, size: int):  # noqa: N802 (Qt API): the spacing between items is enough here
        pass

    def addWidget(self, w, stretch: int = 0, alignment=None):  # noqa: N802 (Qt API)
        super().addWidget(w)
        if stretch:
            self._stretch[id(w)] = stretch

    def insertWidget(self, i, w):  # noqa: N802 (Qt API)
        self.addChildWidget(w)
        self._items.insert(i, QWidgetItem(w))
        self.invalidate()

    def count(self):
        return len(self._items)

    def itemAt(self, i):
        return self._items[i] if 0 <= i < len(self._items) else None

    def takeAt(self, i):
        return self._items.pop(i) if 0 <= i < len(self._items) else None

    def expandingDirections(self):
        return Qt.Orientation(0)

    def hasHeightForWidth(self):
        return True

    def heightForWidth(self, width):
        return self._place(QRect(0, 0, width, 0), apply=False)

    def setGeometry(self, rect):
        super().setGeometry(rect)
        self._place(rect, apply=True)

    def sizeHint(self):
        return self.minimumSize()

    def minimumSize(self):
        size = QSize()
        for it in self._items:
            if not it.isEmpty():
                size = size.expandedTo(it.minimumSize().expandedTo(it.sizeHint()))
        return size

    def _place(self, rect, apply):
        lines, line, x, gap = [], [], rect.x(), self.spacing()
        for it in self._items:
            if it.isEmpty():  # hidden widgets take no room
                continue
            hint = it.sizeHint()
            if line and x + hint.width() > rect.right() + 1:
                lines.append(line)
                line, x = [], rect.x()
            line.append((it, x, hint))
            x += hint.width() + gap
        if line:
            lines.append(line)
        y = rect.y()
        for line in lines:
            h = max(hint.height() for _, _, hint in line)
            if apply:  # each widget centred on its line, so labels sit level with the buttons
                end = line[-1][1] + line[-1][2].width()
                st = [self._stretch.get(id(it.widget()), 0) for it, _, _ in line]
                extra = max(0, rect.right() + 1 - end) if any(st) else 0
                shift = 0
                for (it, lx, hint), s in zip(line, st):
                    add = extra * s // sum(st) if s else 0
                    w = it.widget()
                    hh = h if isinstance(w, (QPushButton, QLineEdit, QComboBox)) else hint.height()  # same height
                    it.setGeometry(QRect(QPoint(lx + shift, y + (h - hh) // 2),
                                         QSize(min(hint.width() + add, rect.width()), hh)))
                    shift += add
            y += h + gap
        return max(0, y - gap - rect.y())


class Toast(QLabel):
    """Phone-style notice at the top of the window that goes away by itself after a few seconds."""

    from PySide6.QtCore import Signal as _Signal

    shown = _Signal(str)  # every notice, for the bell in the top bar

    def __init__(self, parent: QWidget, theme: str):
        super().__init__(parent)
        from PySide6.QtCore import QTimer

        from .design import tc

        self.setWordWrap(False)  # one line, always
        self.setAlignment(Qt.AlignVCenter | Qt.AlignLeft)
        # vivid, like a phone notification: purple to pink, white bold text
        self._style(30)
        # "Abrir pasta" inside the notice, for the ones that saved a final file (download, AI chart…): the notice
        # keeps its size; the text only leaves room on the right for it
        self.open_btn = QPushButton(tr("Abrir pasta"), self)
        self.open_btn.setCursor(Qt.PointingHandCursor)
        # solid white with purple text: a see-through fill over the fading notice drew jagged edges
        self.open_btn.setStyleSheet("QPushButton { background: #FFFFFF; color: #5B21B6; border: none;"
                                    " border-radius: 8px; padding: 0 14px; font-size: 13px; font-weight: 700; }"
                                    " QPushButton:hover { background: #EDE9FE; }")
        self.open_btn.setFixedHeight(32)
        self.open_btn.clicked.connect(lambda: (self._action or self._open_folder)())
        self.open_btn.hide()
        self.close_btn = QPushButton(self)  # an X: closes it now, without waiting
        from .design import icon as _icon

        self.close_btn.setIcon(_icon("x", "#FFFFFF", 16))
        self.close_btn.setCursor(Qt.PointingHandCursor)
        self.close_btn.setToolTip(tr("Fechar"))
        self.close_btn.setFixedSize(28, 28)
        self.close_btn.setStyleSheet("QPushButton { background: transparent; color: #FFFFFF; border: none;"
                                     " border-radius: 14px; font-size: 15px; font-weight: 700; padding: 0; }"
                                     " QPushButton:hover { background: rgba(255,255,255,0.25); }")
        self.close_btn.clicked.connect(self.fade_out)
        self._folder = ""
        self._action = None
        self._sound = None
        from PySide6.QtCore import QEasingCurve, QPropertyAnimation
        from PySide6.QtWidgets import QGraphicsOpacityEffect

        self.setTextFormat(Qt.RichText)
        self.fade = QGraphicsOpacityEffect(self)
        self.setGraphicsEffect(self.fade)
        self.slide = QPropertyAnimation(self, b"pos", self)  # comes down from above the window
        self.slide.setDuration(320)
        self.slide.setEasingCurve(QEasingCurve.OutCubic)
        self.fading = QPropertyAnimation(self.fade, b"opacity", self)
        self.fading.setDuration(600)
        self.fading.finished.connect(lambda: self.fade.opacity() < 0.05 and self.hide())
        self.timer = QTimer(self, singleShot=True, timeout=self.fade_out)
        self.hide()

    def _ding(self) -> None:
        """A short chime (shum/assets/sounds/notify.wav, made for this program), when the window is on screen."""
        win = self.window()
        if getattr(win, "quiet", False) or not win.isVisible():
            return
        import time

        now = time.monotonic()
        if now - getattr(win, "_task_sound_at", -9.0) < 1.5 or now - getattr(win, "_task_event_at", -99.0) < 8:
            return  # tasks running in a row: their own start/end sounds say it (never a chime per step)
        if not getattr(getattr(win, "settings", None), "sounds", True):
            return  # Configurações › Aparência › Sons dos avisos
        try:
            if self._sound is None:
                from PySide6.QtCore import QUrl
                from PySide6.QtMultimedia import QSoundEffect

                from .design import asset

                self._sound = QSoundEffect(self)
                self._sound.setSource(QUrl.fromLocalFile(asset("sounds", "notify.wav")))
                self._sound.setVolume(0.6)
            self._sound.play()
        except Exception:  # noqa: BLE001 (no sound device: the notice is still shown)
            pass

    def _style(self, right: int, left: int = 30) -> None:
        # deep purple (the pink end made white text hard to read)
        self.setStyleSheet("background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #6D28D9, stop:1 #4C1D95);"
                           f" color: #FFFFFF; padding: 18px {right}px 18px {left}px;"
                           " border: 2px solid rgba(255,255,255,0.55);"
                           " border-radius: 18px; font-size: 17px; font-weight: 600;")

    def _open_folder(self) -> None:
        from PySide6.QtCore import QUrl
        from PySide6.QtGui import QDesktopServices

        if self._folder and os.path.exists(self._folder):
            QDesktopServices.openUrl(QUrl.fromLocalFile(self._folder))
        self.fade_out()

    def show_message(self, text: str, seconds: float = 0, folder: str = "", action=None) -> None:
        """Shows the notice without blocking anything: the rest of the window stays usable. It stays about 8 s, a
        little more for long texts (time to read). `folder`: where a final file was saved; the notice then has an
        "Abrir pasta" button (and a few more seconds to reach it). `action`: (label, function) for another button in
        the same place, such as "Escolher pasta"."""
        text = tr_live(text)
        has = bool(folder or action)
        # short, like a phone: about 4 s, a little more for long texts and for the "Abrir pasta" button
        seconds = (seconds * 0.6 if seconds else min(7.0, 3.5 + len(text) / 60)) + (2 if has else 0)
        self._folder = folder or ""
        self._action = (lambda f=action[1]: (f(), self.fade_out())) if action else None
        self.open_btn.setText(action[0] if action else "Abrir pasta")
        self.open_btn.setVisible(has)
        self._ding()
        self.shown.emit(text)
        self.setToolTip("")
        self.ensurePolished()  # the 17 px bold font of the style sheet
        self.open_btn.ensurePolished()
        self.open_btn.adjustSize()
        from PySide6.QtGui import QFontMetrics, QTextDocument

        doc = QTextDocument()
        doc.setDefaultFont(self.font())
        doc.setHtml(text)
        tw = int(doc.idealWidth()) - 2 * int(doc.documentMargin()) + 14  # a little air: the last letter whole
        left, gap = 24, 12
        right = 8 + self.close_btn.width() + gap + (self.open_btn.width() + gap if has else 0)
        par = self.parentWidget()
        most = max(300, par.width() - 80)
        if left + tw + right > most:  # too long for one line: cut with "…" (the whole text in the tip and the bell)
            plain = doc.toPlainText().replace("\n", " ")
            text = html.escape(QFontMetrics(self.font()).elidedText(plain, Qt.ElideRight, most - left - right - 6))
            self.setToolTip(plain)
            tw = most - left - right
        w = left + tw + right
        self._style(right, left)
        self.setText(text)
        self.setFixedWidth(w)
        self.adjustSize()
        h = self.height()
        self.close_btn.move(w - 8 - self.close_btn.width() - 4, (h - self.close_btn.height()) // 2)
        self.open_btn.move(self.close_btn.x() - gap - self.open_btn.width(), (h - self.open_btn.height()) // 2)
        x = (par.width() - w) // 2
        self.fading.stop()
        self.fade.setOpacity(1.0)
        self.slide.stop()
        self.slide.setStartValue(QPoint(x, -self.height()))
        self.slide.setEndValue(QPoint(x, 14))
        self.raise_()
        self.show()
        self.slide.start()
        self.timer.start(int(seconds * 1000))

    def fade_out(self) -> None:
        self.fading.stop()
        self.fading.setStartValue(self.fade.opacity())
        self.fading.setEndValue(0.0)
        self.fading.start()


class TopAligner(QObject):
    """Keeps a column's box starting on the same line as the box beside it (the user's rule: every tab's boxes
    begin at one height). `spacer` sits right above `follower`; its height is whatever makes the follower's top
    meet the anchor's top."""

    def __init__(self, anchor: QWidget, follower: QWidget, spacer: QWidget, anchor_spacer: QWidget | None = None):
        super().__init__(anchor)
        self.anchor, self.follower, self.spacer = anchor, follower, spacer
        self.anchor_spacer = anchor_spacer  # above the anchor: used when the follower starts lower
        for w in (anchor, follower):
            w.installEventFilter(self)

    def eventFilter(self, obj, ev):  # noqa: N802 (Qt API)
        if ev.type() in (QEvent.Move, QEvent.Resize, QEvent.Show) and not getattr(self, "_due", False):
            from PySide6.QtCore import QTimer

            self._due = True  # once, after the layout has settled (mid-layout positions are not final)
            QTimer.singleShot(0, self.fit)
        return False

    def fit(self) -> None:
        self._due = False
        try:
            win = self.anchor.window()
            gap = self.anchor.mapTo(win, QPoint(0, 0)).y() - self.follower.mapTo(win, QPoint(0, 0)).y()
        except RuntimeError:
            return
        if not gap:
            return
        other = self.anchor_spacer.height() if self.anchor_spacer is not None else 0
        total = self.spacer.height() - other + gap  # >0: room above the follower; <0: above the anchor
        self.spacer.setFixedHeight(max(0, total))
        if self.anchor_spacer is not None:
            self.anchor_spacer.setFixedHeight(max(0, -total))


def pulse(b, big: int = 0, burst: bool = True) -> None:
    """The heart beats twice (lub-dub, with a bounce) and, when it becomes a favourite, little pink hearts and a
    ring burst out around it. Unfavouriting only squeezes it down and back."""
    from PySide6.QtCore import QEasingCurve, QVariantAnimation

    base = getattr(b, "_pulse_base", None) or b.iconSize().width()
    b._pulse_base = base
    a = QVariantAnimation(b)
    if burst:
        big = big or int(base * 1.25)
        a.setDuration(760)  # a soft heartbeat: two smooth swells, no squeeze-and-shake
        for t, k in ((0, 1), (0.22, big / base), (0.45, 1.0), (0.66, 1 + (big / base - 1) * 0.6), (1, 1)):
            a.setKeyValueAt(t, base * k)
        HeartBurst(b)
    else:
        a.setDuration(360)
        for t, k in ((0, 1), (0.5, 0.86), (1, 1)):
            a.setKeyValueAt(t, base * k)
    a.setEasingCurve(QEasingCurve.Linear)
    a.valueChanged.connect(lambda v: v is not None and b.setIconSize(QSize(int(v), int(v))))  # (None: clicked
    # again while the last one still ran)
    a.start(QVariantAnimation.DeleteWhenStopped)


class HeartBurst(QWidget):
    """A ring and eight small hearts flying out of a button and fading, drawn over the window (clicks pass)."""

    SIZE = 150

    def __init__(self, b: QWidget):
        from PySide6.QtCore import QEasingCurve, QVariantAnimation

        win = b.window()
        super().__init__(win)
        self.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.resize(self.SIZE, self.SIZE)
        c = b.mapTo(win, b.rect().center())
        self.move(c.x() - self.SIZE // 2, c.y() - self.SIZE // 2)
        self.t = 0.0
        self.show()
        self.raise_()
        a = QVariantAnimation(self)
        a.setDuration(750)
        a.setStartValue(0.0)
        a.setEndValue(1.0)
        a.setEasingCurve(QEasingCurve.OutCubic)
        a.valueChanged.connect(self._step)
        a.finished.connect(self.deleteLater)
        a.start(QVariantAnimation.DeleteWhenStopped)

    def _step(self, v) -> None:
        self.t = float(v)
        self.update()

    def paintEvent(self, _ev):  # noqa: N802 (Qt API)
        import math

        from PySide6.QtGui import QColor, QPainter, QPainterPath, QPen

        t, mid = self.t, self.SIZE / 2
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        fade = max(0.0, 1 - t)
        ring = QColor("#F472B6")
        ring.setAlphaF(0.7 * fade)
        p.setPen(QPen(ring, 3 * fade + 0.5))
        r = 14 + 46 * t
        p.drawEllipse(QPointF(mid, mid), r, r)
        p.setPen(Qt.NoPen)
        for i in range(8):
            ang = math.radians(i * 45 + 22)
            d = 16 + 50 * t
            x, y = mid + d * math.cos(ang), mid + d * math.sin(ang) - 6 * t  # drifting up a little
            s = (5 if i % 2 else 7) * (1 - 0.4 * t)
            col = QColor("#F472B6" if i % 2 else "#FB7185")
            col.setAlphaF(fade)
            p.setBrush(col)
            h = QPainterPath()  # a small heart: two round tops and a point
            h.moveTo(x, y + s * 0.9)
            h.cubicTo(x - s * 1.3, y, x - s * 0.7, y - s, x, y - s * 0.35)
            h.cubicTo(x + s * 0.7, y - s, x + s * 1.3, y, x, y + s * 0.9)
            p.drawPath(h)
        p.end()


def ring_frames(base, n: int = 24) -> list:
    """The ring turned around its own centre, painted into a canvas of the same size: it turns in place.
    (Rotating the picture and cutting the middle out moved it a pixel back and forth: the ring shook.)"""
    from PySide6.QtGui import QPainter, QPixmap

    out = []
    for k in range(n):
        pm = QPixmap(base.size())
        pm.setDevicePixelRatio(base.devicePixelRatio())
        pm.fill(Qt.transparent)
        p = QPainter(pm)
        p.setRenderHint(QPainter.SmoothPixmapTransform)
        p.setRenderHint(QPainter.Antialiasing)
        w, h = base.width() / base.devicePixelRatio(), base.height() / base.devicePixelRatio()
        p.translate(w / 2, h / 2)
        p.rotate(k * 360 / n)
        p.drawPixmap(QPointF(-w / 2, -h / 2), base)
        p.end()
        out.append(QIcon(pm))
    return out


def set_button_busy(b: QPushButton, text: str = "") -> None:
    """A big turning ring right beside the button's text while its task runs (text: "Baixando vídeo…"), drawn as
    the button's own icon so it sits next to the words, not at the edge. text "" gives the button back."""
    from PySide6.QtCore import QTimer
    from PySide6.QtGui import QPixmap, QTransform

    from .design import icon_pixmap

    t = getattr(b, "_busy_timer", None)
    if text:
        if t is None:
            b._busy_text, b._busy_icon, b._busy_size = b.text(), b.icon(), b.iconSize()
            fg = b.palette().buttonText().color().name()
            ratio = b.devicePixelRatioF()
            base = icon_pixmap("loader-circle", fg, 22, ratio, 2.6)
            frames = ring_frames(base)
            t = b._busy_timer = QTimer(b)
            b._busy_step = 0

            def turn():
                try:
                    b._busy_step = (b._busy_step + 1) % len(frames)
                    b.setIcon(frames[b._busy_step])
                except RuntimeError:
                    t.stop()

            t.timeout.connect(turn)
            t.start(45)
            b.setIcon(frames[0])
            b.setIconSize(QSize(22, 22))
        b.setText("  " + text)
        b.setEnabled(False)
        b.setStyleSheet(b.styleSheet() + "QPushButton:disabled { color: #FFFFFF; }")  # readable while it works
    elif t is not None:
        t.stop()
        t.deleteLater()
        b._busy_timer = None
        b.setText(b._busy_text)
        b.setIcon(b._busy_icon)
        b.setIconSize(b._busy_size)
        b.setEnabled(True)


def spin_icon(b, ms: int = 700) -> None:
    """The button's icon turns into a turning ring for a moment (a page reloading from the side menu)."""
    from PySide6.QtCore import QTimer
    from PySide6.QtGui import QTransform

    from .design import icon_pixmap

    if getattr(b, "_spin_timer", None) is not None:
        return
    old, ratio = b.icon(), b.devicePixelRatioF()
    base = icon_pixmap("loader-circle", "#FFFFFF", b.iconSize().width(), ratio, 2.4)
    frames = ring_frames(base)
    t = b._spin_timer = QTimer(b)
    step = [0]

    def turn():
        step[0] += 1
        b.setIcon(frames[step[0] % len(frames)])

    def end():
        t.stop()
        b._spin_timer = None
        b.setIcon(old)

    t.timeout.connect(turn)
    t.start(60)
    QTimer.singleShot(ms, end)


def video_button(theme: str) -> QPushButton:
    """Red "Baixar vídeo": searches and downloads the song's video right there (no question)."""
    b = QPushButton(tr("Baixar vídeo"))
    b.setObjectName("VideoBtn")
    red = color(theme, "erro")
    b.setStyleSheet(f"QPushButton#VideoBtn {{ background: {red}; color: #FFFFFF; border: none; border-radius: 8px;"
                    f" padding: 7px 14px; font-weight: 600; }} QPushButton#VideoBtn:hover {{ background: {red}CC; }}"
                    " QPushButton#VideoBtn:disabled { background: #6b3a44; color: #d8c8cc; }")
    b.hide()
    return b


class _StayOpenMenu(QMenu):
    """Ticking an option does not close the list, so several can be ticked in a row."""

    def mouseReleaseEvent(self, e):
        a = self.activeAction()
        if a is not None and a.isCheckable() and a.isEnabled():
            a.trigger()
            return
        super().mouseReleaseEvent(e)


class MultiCombo(QPushButton):
    """A filter button that opens a list with check boxes (several can be ticked). Same calls as the QComboBox
    it replaces: addItem(label, data) — the first item, with data "", means "all" —, currentData() ("" when none
    is ticked, else a frozenset), findData, setCurrentIndex, clear, currentIndexChanged."""
    currentIndexChanged = Signal(int)

    MAX_H = 340  # a small panel that scrolls (a menu of every artist filled the whole screen, with no way out)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.items: list[tuple[str, object, QAction | None]] = []
        self.menu_ = _StayOpenMenu(self)
        self.setMenu(self.menu_)
        self.setCursor(Qt.PointingHandCursor)
        self.menu_.aboutToShow.connect(self._build_panel)

    def addItem(self, label: str, data="") -> None:
        a = QAction(label, self)  # state only: the panel shows them
        if data == "" and not self.items:
            a.triggered.connect(lambda: self.setCurrentIndex(0))
        else:
            a.setCheckable(True)
            a.toggled.connect(self._changed)
        self.items.append((label, data, a))
        self._label()

    def _build_panel(self) -> None:
        from PySide6.QtGui import QCursor
        from PySide6.QtWidgets import QListWidget, QListWidgetItem, QWidgetAction

        self.menu_.clear()
        panel = QWidget()
        lay = QVBoxLayout(panel)
        lay.setContentsMargins(6, 6, 6, 6)
        lay.setSpacing(6)
        find = QLineEdit()
        find.setPlaceholderText(tr("Procurar…"))
        find.setClearButtonEnabled(True)
        lst = QListWidget()
        lst.setFrameShape(QFrame.NoFrame)
        filling = [True]
        for label, data, a in self.items:
            it = QListWidgetItem(label)
            if a.isCheckable():  # the box is drawn; the click is handled below (once, wherever it lands on the row)
                it.setFlags(it.flags() & ~Qt.ItemIsUserCheckable)
                it.setCheckState(Qt.Checked if a.isChecked() else Qt.Unchecked)
            lst.addItem(it)
        filling[0] = False
        rows = min(len(self.items), 12)
        lst.setFixedHeight(min(self.MAX_H, max(1, rows) * (lst.sizeHintForRow(0) if lst.count() else 24) + 6))
        lst.setMinimumWidth(max(self.width(), min(360, lst.sizeHintForColumn(0) + 40)))

        def refresh():
            filling[0] = True
            for i, (_l, _d, a) in enumerate(self.items):
                if a.isCheckable():
                    lst.item(i).setCheckState(Qt.Checked if a.isChecked() else Qt.Unchecked)
            filling[0] = False

        def changed(it):
            if filling[0]:
                return
            a = self.items[lst.row(it)][2]
            if a.isCheckable():
                a.setChecked(it.checkState() == Qt.Checked)

        def clicked(it):
            a = self.items[lst.row(it)][2]
            if not a.isCheckable():  # "Todos": clears every tick
                self.setCurrentIndex(0)
                refresh()
            else:  # on the box or on the name: ticks or unticks it (the box ticking itself too undid the click)
                it.setCheckState(Qt.Unchecked if it.checkState() == Qt.Checked else Qt.Checked)

        def search(text):
            t = text.strip().lower()
            for i in range(lst.count()):
                lst.item(i).setHidden(bool(t) and i > 0 and t not in lst.item(i).text().lower())

        lst.itemChanged.connect(changed)
        lst.itemClicked.connect(clicked)
        find.textChanged.connect(search)
        close = QPushButton(tr("Fechar"))
        close.clicked.connect(self.menu_.close)
        lay.addWidget(find)
        find.setVisible(len(self.items) > 12)  # only once inside the panel: shown before, it became a window of
        lay.addWidget(lst)  # its own for a moment, took the focus and the list closed as it opened (artists)
        lay.addWidget(close, 0, Qt.AlignRight)
        wa = QWidgetAction(self.menu_)
        wa.setDefaultWidget(panel)
        self.menu_.addAction(wa)
        if not find.isHidden():
            QTimer.singleShot(0, find.setFocus)

    def count(self) -> int:
        return len(self.items)

    def itemText(self, i: int) -> str:
        return self.items[i][0]

    def findData(self, data) -> int:
        return next((i for i, it in enumerate(self.items) if it[1] == data), -1)

    def clear(self) -> None:
        self.menu_.clear()
        for _l, _d, a in self.items:
            a.deleteLater()
        self.items = []
        self._label()

    def selected(self) -> frozenset:
        return frozenset(d for _l, d, a in self.items if a is not None and a.isCheckable() and a.isChecked())

    def currentData(self):
        sel = self.selected()
        return sel if sel else ""

    def set_selected(self, values) -> None:
        values = set(values) if isinstance(values, (set, frozenset)) else ({values} if values else set())
        self._quiet = True
        for _l, d, a in self.items:
            if a is not None and a.isCheckable():
                a.setChecked(d in values)
        self._quiet = False
        self._changed()

    def setCurrentIndex(self, i: int) -> None:
        """0 = all (nothing ticked); another index ticks only that option."""
        self.set_selected({self.items[i][1]} if 0 < i < len(self.items) else set())

    def _changed(self, *_):
        if getattr(self, "_quiet", False):
            return
        self._label()
        if not self.signalsBlocked():
            self.currentIndexChanged.emit(len(self.selected()))

    def _label(self) -> None:
        if not self.items:
            self.setText("")
            return
        names = [l for l, d, a in self.items if a is not None and a.isCheckable() and a.isChecked()]
        all_label = self.items[0][0]
        self.setText(all_label if not names else names[0] if len(names) == 1 else f"{names[0]} +{len(names) - 1}")


def over_text(view, index) -> bool:
    """True when the mouse is on the text of that cell (a name), not on the empty part of the cell beside it."""
    from PySide6.QtGui import QCursor

    if index is None or not index.isValid():
        return False
    text = str(index.data() or "")
    rect = view.visualRect(index)
    x = view.viewport().mapFromGlobal(QCursor.pos()).x()
    return bool(text) and rect.left() <= x <= rect.left() + 10 + view.fontMetrics().horizontalAdvance(text)


def translate_on_display() -> None:
    """Every text the screens show goes through the chosen language at the moment it is shown: buttons, labels,
    tabs, lists, menus and table headers. A text set anywhere without tr() (built while the program runs, or
    missed) still comes out translated; names that are not in the tables stay as they are. In Portuguese it
    changes nothing. Done once; the language is read at each call."""
    from PySide6.QtGui import QAction
    from PySide6.QtWidgets import QComboBox, QLabel, QLineEdit, QMenu, QTableWidget, QTabWidget

    from ..i18n import tr_live

    if getattr(translate_on_display, "done", False):
        return
    translate_on_display.done = True

    def wrap(cls, name, arg=0):
        orig = getattr(cls, name)

        def call(self, *a, **k):
            if len(a) > arg and isinstance(a[arg], str):
                a = (*a[:arg], tr_live(a[arg]), *a[arg + 1:])
            return orig(self, *a, **k)
        setattr(cls, name, call)

    for cls, name, arg in ((QAbstractButton, "setText", 0), (QLabel, "setText", 0), (QAction, "setText", 0),
                           (QTabWidget, "setTabText", 1), (QTabWidget, "addTab", 1), (QTabBar, "setTabText", 1),
                           (QComboBox, "addItem", 0), (QComboBox, "setItemText", 1),
                           (QLineEdit, "setPlaceholderText", 0)):
        wrap(cls, name, arg)
    from PySide6.QtWidgets import QMessageBox

    for name in ("setText", "setInformativeText"):  # the program's messages (chart wording in Portuguese too)
        wrap(QMessageBox, name, 0)
    for name in ("question", "warning", "information", "critical"):
        orig_box = getattr(QMessageBox, name)

        def box(*a, _orig=orig_box, **k):  # (parent, title, text, …)
            a = [tr_live(x) if isinstance(x, str) and i in (1, 2) else x for i, x in enumerate(a)]
            return _orig(*a, **k)
        setattr(QMessageBox, name, staticmethod(box))
    orig_items, orig_headers = QComboBox.addItems, QTableWidget.setHorizontalHeaderLabels
    QComboBox.addItems = lambda self, items: orig_items(self, [tr_live(x) for x in items])
    QTableWidget.setHorizontalHeaderLabels = lambda self, labels: orig_headers(self, [tr_live(x) for x in labels])
    orig_add = QMenu.addAction

    def add_action(self, *a, **k):  # addAction(text, ...) or addAction(icon, text, ...)
        a = [tr_live(x) if isinstance(x, str) and i < 2 else x for i, x in enumerate(a)]
        return orig_add(self, *a, **k)
    QMenu.addAction = add_action


def _lang() -> str:
    from ..i18n import language

    return language()


class _HeaderCap(QWidget):
    """On top of a list's vertical scroll bar, as tall as the column titles and with the same line under them:
    the titles' band reaches the list's right edge and the bar starts under it (before, the bar ran up beside
    the titles and their band ended short of the box)."""

    def __init__(self, table):
        super().__init__()
        self.table = table
        self.setAttribute(Qt.WA_TransparentForMouseEvents)
        table.horizontalHeader().installEventFilter(self)

    @staticmethod
    def add(table) -> None:
        table.setProperty("head_cap", True)
        if not table.horizontalHeader().isVisible() and table.horizontalHeader().isHidden():
            return
        cap = table._head_cap = _HeaderCap(table)  # kept: without it Python could drop its half ("no attribute 'table'")
        table.addScrollBarWidget(cap, Qt.AlignTop)
        cap.fit()

    def fit(self) -> None:
        if getattr(self, "table", None) is None:
            return  # its window is being taken apart
        hdr = self.table.horizontalHeader()
        h = 0 if hdr.isHidden() else hdr.height() or hdr.sizeHint().height()
        if self.height() != h or self.minimumHeight() != h:
            self.setFixedHeight(h)

    def eventFilter(self, obj, ev):  # noqa: N802 (Qt API)
        if ev.type() in (QEvent.Resize, QEvent.Show, QEvent.Hide):
            self.fit()
        return False

    def paintEvent(self, _):
        from PySide6.QtGui import QColor, QPainter
        from PySide6.QtWidgets import QApplication

        from .design import palette

        p = QPainter(self)
        c = QColor(palette(QApplication.instance().property("sw_theme") or "dark")["border"])
        c.setAlpha(230)
        p.fillRect(0, self.height() - 1, self.width(), 1, c)  # the titles' bottom line, carried on


class HandCursor(QObject):
    """The pointing hand over everything that can be clicked, anywhere in the app: buttons, check boxes, combos,
    tabs, sliders and the rows/covers of lists, tables and grids."""

    _CLICKABLE = (QAbstractButton, QComboBox, QTabBar, QAbstractSlider)

    def eventFilter(self, obj, ev):  # noqa: N802 (Qt API): sees every event of the app, so it stays tiny
        t = ev.type()
        if t == QEvent.Polish:
            self.polish(obj)
        elif t == QEvent.MouseMove and isinstance(obj, QWidget):
            view = obj.parentWidget()
            if isinstance(view, QAbstractItemView) and obj is view.viewport():
                want = Qt.PointingHandCursor if view.indexAt(ev.position().toPoint()).isValid() else Qt.ArrowCursor
                if obj.cursor().shape() != want:
                    obj.setCursor(want)
        elif t == QEvent.ToolTip and isinstance(obj, QWidget):
            if self._says_the_same(obj):
                return True  # a tip that only repeats the button's own text is not shown
            return self._tip(obj, ev)
        return False

    def polish(self, obj, lang: str | None = None) -> None:
        from PySide6.QtWidgets import QTableView

        if isinstance(obj, QTableView) and not obj.property("head_cap"):
            _HeaderCap.add(obj)
        if isinstance(obj, (QAbstractButton, QLabel)) and obj.text():
            obj.setText(obj.text())  # a text given when it was made (QPushButton("…")): translated (and the chart
            # wording, in Portuguese too) as shown
        if isinstance(obj, self._CLICKABLE):
            if obj.cursor().shape() == Qt.ArrowCursor and not obj.property("nohand"):
                obj.setCursor(Qt.PointingHandCursor)

    def polish_all(self, root) -> None:
        """Once, for a window built while this filter was off (it saw 60,000+ events then: half a second)."""
        lang = _lang()
        for w in [root, *root.findChildren(QWidget)]:
            self.polish(w, lang)

    @staticmethod
    def _says_the_same(obj) -> bool:
        import re

        text = getattr(obj, "text", None)
        if not callable(text) or not obj.isVisible():
            return False
        try:
            shown = text()
        except TypeError:
            return False
        if "…" in (shown or "") or "..." in (shown or ""):
            return False  # a shortened text: the tip shows the whole of it

        def norm(s: str) -> str:
            s = re.sub(r"<[^>]+>|\(\d+\)|[^\w ]", " ", s or "").lower()
            return " ".join(s.split())

        a, b = norm(shown), norm(obj.toolTip())
        if not a or not b:
            return False
        return a == b or (len(b) - len(a) < 12 and (a in b or b in a)) \
            or same_words(shown, obj.toolTip())  # only a word or two more, or the same words: still the same

    @staticmethod
    def _tip(obj, ev) -> bool:
        """Every mouse-over hint goes out translated, wherever it was set (a widget, a row of a list or table)."""
        from PySide6.QtWidgets import QToolTip

        from ..i18n import tr_tip

        view = obj.parentWidget()  # (Portuguese too: the chart wording)
        if isinstance(view, QAbstractItemView) and obj is view.viewport():
            index = view.indexAt(ev.pos())
            tip = index.data(Qt.ToolTipRole)
            shown = index.data(Qt.DisplayRole)
            if isinstance(tip, str) and isinstance(shown, str) and shown and same_words(shown, tip):
                rect = view.visualRect(index).adjusted(4, 0, -4, 0)
                fm = view.fontMetrics()
                wrap = Qt.TextWordWrap if getattr(view, "wordWrap", lambda: False)() else 0
                need = fm.boundingRect(rect, wrap, shown)
                if need.width() <= rect.width() and need.height() <= rect.height():
                    return True  # the cell already shows all of it: a hint would only repeat it
        else:
            tip = obj.toolTip()
        if not isinstance(tip, str) or not tip or tr_tip(tip) == tip:
            return False
        QToolTip.showText(ev.globalPos(), tr_tip(tip), obj)
        return True


class Spinner(QWidget):
    """A turning ring shown while the program loads or searches something (hidden when idle)."""

    clicked = Signal()

    def __init__(self, color_hex: str, size: int = 26, parent=None):
        from PySide6.QtCore import QTimer

        super().__init__(parent)
        self.setFixedSize(size, size)
        self._color = color_hex
        self._angle = 0
        self._timer = QTimer(self)
        self._timer.setInterval(40)
        self._timer.timeout.connect(self._turn)
        self.setCursor(Qt.PointingHandCursor)
        self.hide()

    def set_running(self, on: bool, tip: str = "") -> None:
        self.setToolTip(tip)
        if on == self.isVisible():
            return
        self.setVisible(on)
        (self._timer.start if on else self._timer.stop)()

    def _turn(self) -> None:
        self._angle = (self._angle + 12) % 360
        self.update()

    def mousePressEvent(self, e) -> None:  # noqa: N802 (Qt API)
        if e.button() == Qt.LeftButton:
            self.clicked.emit()

    def paintEvent(self, _) -> None:  # noqa: N802 (Qt API)
        from PySide6.QtGui import QColor, QPainter, QPen

        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        r = QRect(4, 4, self.width() - 8, self.height() - 8)
        pen = QPen(QColor(self._color), 3, Qt.SolidLine, Qt.RoundCap)
        faint = QColor(self._color)
        faint.setAlpha(50)
        p.setPen(QPen(faint, 3))
        p.drawEllipse(r)
        p.setPen(pen)
        p.drawArc(r, -self._angle * 16, 100 * 16)
        p.end()


class BusyBanner(QWidget):
    """A big turning ring and what the tab is doing, right under the tab's title (before any button), so it is
    clear the program is working and not frozen."""

    def __init__(self, color_hex: str, parent=None):
        super().__init__(parent)
        from PySide6.QtWidgets import QHBoxLayout, QLabel

        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 2, 0, 2)
        self.spin = Spinner(color_hex, 40)
        self.spin.setCursor(Qt.ArrowCursor)
        self.text = QLabel("")
        self.text.setStyleSheet("font-size: 15px; font-weight: 600;")
        # the time left stands out (a filled pill in the accent colour, bigger text), as status chips do
        self.eta = QLabel("")
        self.eta.setStyleSheet(f"background: {color_hex}; color: #FFFFFF; font-size: 16px; font-weight: 700;"
                               " border-radius: 14px; padding: 5px 14px;")
        self.eta.hide()
        lay.addWidget(self.spin)
        lay.addWidget(self.text)
        lay.addWidget(self.eta)
        lay.addStretch(1)
        self.hide()

    def set_running(self, what: str) -> None:
        what = what.strip().rstrip(":")
        what, _, eta = what.partition(" · Tempo estimado: ")
        what = tr_live(what)
        self.eta.setText(tr("Tempo estimado: {0}").format(tr_live(eta)) if eta else "")
        self.eta.setVisible(bool(eta))
        if what:
            self.text.setText(what if what.endswith(("…", ")")) or eta else what + "…")
        self.spin.set_running(bool(what))
        self.setVisible(bool(what))


def _sort_key(table, row: int, col: int):
    """Text without accents or case; numbers ("3:45", "95%", "12") as numbers; ticked boxes first; empty last."""
    import re

    from ..matching.normalize import fold

    it = table.item(row, col)
    if it is not None and it.flags() & Qt.ItemIsUserCheckable and not it.text():
        return (0, 0 if it.checkState() == Qt.Checked else 1, "")
    text = it.text().strip() if it is not None else ""
    if not text:
        w = table.cellWidget(row, col)
        text = (w.text() if hasattr(w, "text") and callable(w.text) else "").strip() if w else ""
    if not text or text in ("—", "-"):
        return (2, 0, "")
    num = re.fullmatch(r"(\d+):(\d\d)|(\d+(?:[.,]\d+)?)\s*%?", text)
    if num:
        v = int(num[1]) * 60 + int(num[2]) if num[1] else float(num[3].replace(",", "."))
        return (0, v, "")
    return (1, 0, fold(text))


def sortable(table, lists, on_sorted=None, skip: tuple = ()) -> None:
    """Click a column title to sort the rows by it (A→Z, click again Z→A; the arrow shows which). The page's
    own data (lists, and dicts keyed by row) is reordered the same way, so every row keeps its song."""
    from PySide6.QtWidgets import QTableWidgetItem

    hdr = table.horizontalHeader()
    hdr.setSectionsClickable(True)
    hdr.setDefaultAlignment(Qt.AlignLeft | Qt.AlignVCenter)  # the title right above its column's text
    state = {"col": -1, "desc": False}

    def clicked(col: int) -> None:
        if col == getattr(hdr, "_check_col", -1) and getattr(hdr, "_check_timer", None) is not None:
            from PySide6.QtWidgets import QApplication

            hdr._check_timer.start(QApplication.doubleClickInterval())  # sorts then, if it was a single click
            return
        sort(col)

    def sort(col: int) -> None:
        n = table.rowCount()
        if col in skip or n < 2:
            return
        desc = state["col"] == col and not state["desc"]
        order = sorted(range(n), key=lambda r: _sort_key(table, r, col), reverse=desc)
        rank = {old: new for new, old in enumerate(order)}
        table.blockSignals(True)
        tmp = table.columnCount()
        table.insertColumn(tmp)  # a hidden helper column carries the new order; Qt moves rows, widgets included
        for r in range(n):
            table.setItem(r, tmp, QTableWidgetItem(f"{rank[r]:07d}"))
        table.sortItems(tmp)
        table.removeColumn(tmp)
        table.blockSignals(False)
        for data in lists():
            if isinstance(data, list) and len(data) == n:
                data[:] = [data[i] for i in order]
            elif isinstance(data, dict):
                moved = {rank[k]: v for k, v in data.items() if isinstance(k, int) and k in rank}
                data.clear()
                data.update(moved)
        state.update(col=col, desc=desc)
        hdr.setSortIndicator(col, Qt.DescendingOrder if desc else Qt.AscendingOrder)
        hdr.setSortIndicatorShown(col != getattr(hdr, "_check_col", -1))  # (its own arrow is drawn in _SortHints)
        if on_sorted:
            on_sorted()

    hdr.sectionClicked.connect(clicked)
    hdr._sort_ticks = lambda: sort(hdr._check_col)
    hdr._sort_hints = _SortHints(hdr, state, skip)


def show_marked(table, rows: list[dict], folders) -> None:
    """The rows of these songs selected (purple, as if clicked) and the first one scrolled into sight."""
    from PySide6.QtCore import QItemSelectionModel

    table.clearSelection()
    first = None
    for r, s in enumerate(rows):
        if s["folder"] in folders:
            table.selectionModel().select(table.model().index(r, 0),
                                          QItemSelectionModel.Select | QItemSelectionModel.Rows)
            first = r if first is None else first
    if first is not None:
        table.scrollTo(table.model().index(first, 0))


class FitColumns(QObject):
    """The text columns of a list (flex: column → share) shrink and grow with the list's width, so every column
    is in sight with no sideways bar; long text ends in "…". Once the user drags any column, the widths are
    the user's and this stops."""

    def __init__(self, table, flex: dict[int, int], minimum: int = 90, drop: tuple = ()):
        """drop: columns hidden (first ones first) when the list is too narrow for every column; their data is
        also in the song's card. They come back when there is room again."""
        super().__init__(table)
        self.table, self.flex, self.minimum, self.drop = table, flex, minimum, drop
        self._dropped: set[int] = set()
        hdr = table.horizontalHeader()
        hdr.setStretchLastSection(False)
        hdr._auto_cols = set(flex)  # the title-width rule (_SortHints._room) leaves them to this
        table.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)  # never a sideways bar: the columns fit instead
        table.viewport().installEventFilter(self)

    def eventFilter(self, obj, ev):  # noqa: N802 (Qt API)
        if ev.type() in (QEvent.Resize, QEvent.Show):
            self.fit()
        return False

    def fit(self) -> None:
        hdr = self.table.horizontalHeader()
        hints = getattr(hdr, "_sort_hints", None)
        if hints is not None and hints.user_sized:
            return
        cols = range(hdr.count())
        width = self.table.viewport().width()

        widths = getattr(self, "_widths", {})
        self._widths = widths

        def size(c: int) -> int:  # a dropped column keeps the width it had before it was hidden
            return widths.get(c, 0) if hdr.isSectionHidden(c) else hdr.sectionSize(c)

        def need_all(hidden: set) -> int:  # every shown column at its narrowest
            return sum(size(c) if c not in self.flex else
                       max(self.minimum, hints.need(c) if hints is not None else 0)
                       for c in cols if not (hdr.isSectionHidden(c) and c not in self._dropped) and c not in hidden)
        hide: set[int] = set()
        for c in self.drop:
            if need_all(hide) <= width:
                break
            hide.add(c)
        for c in self.drop:
            if (c in hide) != (c in self._dropped):
                if c in hide:
                    widths[c] = hdr.sectionSize(c)
                hdr.setSectionHidden(c, c in hide)
                if c not in hide and widths.get(c):
                    hdr.resizeSection(c, widths[c])
        self._dropped = hide
        fixed = sum(hdr.sectionSize(c) for c in cols if c not in self.flex and not hdr.isSectionHidden(c))
        room = width - fixed
        flex = {c: s for c, s in self.flex.items() if not hdr.isSectionHidden(c)}  # a hidden one takes no room
        total = sum(flex.values()) or 1
        mins = {c: max(self.minimum, hints.need(c) if hints is not None else 0) for c in flex}
        sizes = {c: max(mins[c], room * share // total) for c, share in flex.items()}
        over = sum(sizes.values()) - room  # a column held at its minimum took more than its share: the
        for c in sorted(sizes, key=lambda c: sizes[c] - mins[c], reverse=True):  # widest ones give it back
            if over <= 0:
                break
            give = min(over, sizes[c] - mins[c])
            sizes[c] -= give
            over -= give
        if sizes and sum(sizes.values()) < room:  # the pixels the division rounded off: to the widest column, so
            big = max(sizes, key=sizes.get)  # the columns end exactly at the list's edge (no gap in the line)
            sizes[big] += room - sum(sizes.values())
        for c, w in sizes.items():  # never narrower than its title and arrows (a sideways bar instead)
            hdr.resizeSection(c, w)


class _SortHints(QWidget):
    """A faint ⇅ on every column that can be sorted, so people know the title is clickable (Qt only draws the
    arrow on the column already sorted). Drawn over the header, never catching the mouse."""

    def __init__(self, hdr, state: dict, skip: tuple):
        super().__init__(hdr.viewport())
        self.hdr, self.state, self.skip = hdr, state, skip
        self.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.user_sized: set[int] = set()  # columns the user dragged: their width is the user's, never put back
        hdr.sectionResized.connect(self._dragged)
        hdr.sectionResized.connect(self._follow)
        hdr.sectionMoved.connect(self._follow)
        hdr.geometriesChanged.connect(self._follow)
        hdr.sortIndicatorChanged.connect(self._follow)
        hdr.sortIndicatorChanged.connect(lambda *_: self._room())
        hdr.viewport().installEventFilter(self)
        self._follow()

    def eventFilter(self, obj, ev):  # noqa: N802 (Qt API)
        if ev.type() in (QEvent.Resize, QEvent.Show):
            self._room()
            self._follow()
        return False

    def _dragged(self, col: int, _old: int, new: int) -> None:
        from PySide6.QtWidgets import QApplication

        if QApplication.mouseButtons() & Qt.LeftButton and self.hdr.underMouse():
            # a drag on the titles; not a click on a song (the card opening narrowed the list meanwhile)
            self.user_sized.add(col)
        need = self.need(col)
        if 0 < new < need:  # never so narrow that the arrows sit on the title (dragged or squeezed)
            self.hdr.resizeSection(col, need)

    def need(self, col: int) -> int:
        """The width a titled column needs: its whole title, the faint ⇅ and, if sorted now, Qt's arrow."""
        try:
            model = self.hdr.model()
        except RuntimeError:
            return 0
        if model is None or col >= model.columnCount():
            return 0
        if col == getattr(self.hdr, "_check_col", -1):
            return CHECK_W
        text = str(model.headerData(col, Qt.Horizontal) or "")
        if not text.strip():
            return 0
        from PySide6.QtGui import QFont, QFontMetrics

        f = QFont(self.hdr.font())
        f.setWeight(QFont.DemiBold)
        sorted_now = self.hdr.isSortIndicatorShown() and self.hdr.sortIndicatorSection() == col
        # text + left padding + right padding (22, where the faint ⇅ sits) + air; Qt's own arrow (18 + 6)
        return QFontMetrics(f).horizontalAdvance(text) + 6 + 22 + 8 + (24 if sorted_now else 0)

    def _room(self) -> None:
        """Every column title fits whole, with room for the arrow (a narrow column cut "Duração" to "uraçã")."""
        try:
            model = self.hdr.model()
        except RuntimeError:
            return
        if model is None:
            return
        last = model.columnCount() - 1
        for col in range(model.columnCount()):
            if self.hdr.isSectionHidden(col) or (col == last and self.hdr.stretchLastSection()):
                continue
            need = self.need(col)
            if self.hdr.sectionSize(col) < need:
                self.hdr.resizeSection(col, need)

    def _follow(self, *_):
        try:
            self.setGeometry(self.hdr.viewport().rect())
            self.raise_()
            self.show()
            self.update()
        except RuntimeError:
            pass  # the table is being closed

    def paintEvent(self, _):  # noqa: N802 (Qt API)
        from PySide6.QtCore import QPointF, QRectF
        from PySide6.QtGui import QColor, QPainter, QPen

        from .theme import color

        model = self.hdr.model()
        if model is None:
            return
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        c = QColor(color("dark", "muted"))
        c.setAlpha(170)
        p.setPen(QPen(c, 1.6, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        h = self.height()
        # a thin line after every titled column (where its width can be dragged, like Excel); none over the
        # cover, ▶ or heart columns: they belong with the title beside them
        line = QColor(color("dark", "muted"))
        line.setAlpha(90)
        last = max((c for c in range(model.columnCount()) if not self.hdr.isSectionHidden(c)),
                   key=self.hdr.visualIndex, default=-1)
        for col in range(model.columnCount()):
            if col == last or self.hdr.isSectionHidden(col):
                continue
            if str(model.headerData(col, Qt.Horizontal) or "").strip():
                x = self.hdr.sectionViewportPosition(col) + self.hdr.sectionSize(col) - 1
                p.setPen(QPen(line, 1))
                p.drawLine(QPointF(x, h * 0.22), QPointF(x, h * 0.78))
        p.setPen(QPen(c, 1.6, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        box = getattr(self.hdr, "_check_col", -1)
        if 0 <= box < model.columnCount() and not self.hdr.isSectionHidden(box):  # the ticks' title: a small ticked box
            x = self.hdr.sectionViewportPosition(box) + 9
            if box == self.state["col"]:  # sorted by the ticks
                p.setPen(QPen(QColor("#A855F7"), 2, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
            p.drawRoundedRect(QRectF(x, h / 2 - 8, 16, 16), 4, 4)
            p.drawPolyline([QPointF(x + 4, h / 2), QPointF(x + 7, h / 2 + 3.5), QPointF(x + 12.5, h / 2 - 3.5)])
            if box == self.state["col"]:  # its order now, pointing like the arrow Qt draws on the other titles
                d = -1 if self.state["desc"] else 1
                self._chevron(p, x + 26, h / 2 - d * 4, d)
            else:
                self._chevron(p, x + 26, h / 2, -1)
                self._chevron(p, x + 26, h / 2, 1)
            p.setPen(QPen(c, 1.6, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        for col in range(model.columnCount()):
            if col in self.skip or self.hdr.isSectionHidden(col) or self.hdr.sectionSize(col) < 40:
                continue
            if col == self.state["col"]:
                continue  # Qt's own, brighter arrow is there
            if not str(model.headerData(col, Qt.Horizontal) or "").strip():
                continue  # the cover column
            x = self.hdr.sectionViewportPosition(col) + self.hdr.sectionSize(col) - 16
            for d in (-1, 1):  # a small ˄ above a small ˅
                self._chevron(p, x, h / 2, d)
        p.end()

    @staticmethod
    def _chevron(p, x: float, y: float, d: int) -> None:
        from PySide6.QtCore import QPointF

        p.drawPolyline([QPointF(x - 3.5, y + d * 2), QPointF(x, y + d * 6.5), QPointF(x + 3.5, y + d * 2)])


def fold_help(title: QLabel, note: QLabel, accent: str) -> None:
    """A how-to text folded into its title: a click on the ▸ next to the title opens it on the page (▾ closes it
    again). Nothing pops up on hover: the help shows only when asked for. Less text on screen, one click away."""
    from .theme import _chevron

    base = title.text()
    size = title.fontMetrics().height()  # the arrow as tall as the letters, centred on them
    arrows = {False: _chevron("chevron-right", accent), True: _chevron("chevron-down", accent)}

    def show(open_: bool) -> None:
        title.setText(tr("{0}&nbsp;<a href='help'><img src='{1}' width='{2}' height='{3}' align='middle'></a>").format(base, arrows[open_], size, size))
        note.setVisible(open_)

    title.setTextFormat(Qt.RichText)
    title.setToolTip("")
    title.linkActivated.connect(lambda _: show(not note.isVisible()))
    show(False)


class ButtonRoom(QObject):
    """App-wide rule: a button with text always has room for that text in bold plus an inner margin (18 px each
    side), so a click, a checked state or a bolder style never cuts the letters or makes them touch the edge.
    Buttons with a fixed size (icons) are left alone."""
    PAD = 18

    def __init__(self, app):
        super().__init__(app)
        self._seen: dict = {}
        app.installEventFilter(self)

    CONTROL_H = 36  # every button, text field and drop-down of the program: one height (rows line up)
    SKIP = {"NavItem", "Chip", "Pill", "ShelfArrow", "PlayRound", "PlayerBtn", "TopBtn"}

    CHARTGEN_TIP = ("chartgen: cria a música para o jogo com IA. Ele escuta o áudio e escreve as notas "
                    "(Fácil, Médio, Difícil e Expert). Com placa de vídeo leva poucos minutos; só com a CPU, bem mais.")

    def eventFilter(self, obj, ev):  # noqa: N802 (Qt API)
        t = ev.type()
        if t == QEvent.ToolTip and obj.property("_cg_tip"):  # the word "chartgen", anywhere: explained, with a fade
            FadeTip.show_for(obj, self.CHARTGEN_TIP if not obj.toolTip() else obj.toolTip() + "\n\n" + self.CHARTGEN_TIP)
            return True
        if t in (QEvent.Leave, QEvent.Hide, QEvent.MouseButtonPress) and obj.property("_cg_tip"):
            FadeTip.fade_out()
        if t == QEvent.ToolTip and isinstance(obj, QAbstractButton) and obj.toolTip() and obj.isVisible():
            # a button's tip sits just above the button, never over the text beside or under it
            from PySide6.QtWidgets import QApplication, QToolTip

            top = obj.mapToGlobal(QPoint(0, 0))
            QToolTip.showText(top, obj.toolTip(), obj)  # once to learn its height, then again above the button
            tip = next((t for t in QApplication.topLevelWidgets()
                        if t.metaObject().className() == "QTipLabel"), None)  # (still rolling in)
            if tip is not None:  # (Qt adds 2, 16 px to the point it is given)
                x = top.x() + max(0, (obj.width() - tip.sizeHint().width()) // 2)  # centred over the button
                QToolTip.showText(QPoint(x - 2, top.y() - tip.height() - 4 - 16), obj.toolTip() + "\u200b", obj,
                                  obj.rect())  # (a new text: Qt moves it) stays while the mouse is on the button
            return True
        if t == QEvent.Show and isinstance(obj, (QLabel, QAbstractButton)) and not isinstance(obj, FadeTip) \
                and "chartgen" in obj.text().lower():
            obj.setProperty("_cg_tip", True)
            obj.setAttribute(Qt.WA_AlwaysShowToolTips)
        if t in (QEvent.Paint, QEvent.Show, QEvent.StyleChange, QEvent.FontChange) and isinstance(obj, QPushButton):
            try:
                self.fit(obj)
            except RuntimeError:
                pass
        if t == QEvent.Show and isinstance(obj, (QPushButton, QLineEdit, QComboBox)):
            try:
                self.level(obj)
            except RuntimeError:
                pass
        if t == QEvent.Show and isinstance(obj, QAbstractItemView) and not obj.property("_smooth"):
            # every list scrolls by pixels, not by whole rows: the last song is never left half under the edge
            obj.setProperty("_smooth", True)
            obj.setVerticalScrollMode(QAbstractItemView.ScrollPerPixel)
            obj.verticalScrollBar().setSingleStep(24)
        return False

    def level(self, w) -> None:
        if w.minimumHeight() == w.maximumHeight() or w.objectName() in self.SKIP or isinstance(w, CircleButton):
            return  # deliberately sized (icons, circles, chips, the menu)
        if isinstance(w, QPushButton) and "\n" in w.text():
            return
        if 26 <= w.sizeHint().height() <= 46:  # a normal control (not a big card that happens to be a button)
            w.setFixedHeight(self.CONTROL_H)

    def fit(self, b) -> None:
        text = b.text().replace("&&", "\0").replace("&", "").replace("\0", "&")
        if not text or b.minimumWidth() == b.maximumWidth() or b.objectName() == "NavItem" \
                or b.property("card_btn"):  # icons, fixed, menu; the card's buttons keep the card's width (text cut)
            return
        key = (text, b.font().key(), b.iconSize().width() if not b.icon().isNull() else 0, b.menu() is not None)
        need = self._seen.get(key)
        if need is None:
            from PySide6.QtGui import QFont, QFontMetrics

            f = QFont(b.font())
            f.setWeight(QFont.Bold)
            need = max(QFontMetrics(f).horizontalAdvance(line) for line in text.split("\n")) + 2 * self.PAD
            if not b.icon().isNull():
                need += b.iconSize().width() + 8
            if b.menu() is not None:
                need += 22  # the menu arrow
            self._seen[key] = need
        if b.minimumWidth() < need <= b.maximumWidth():
            b.setMinimumWidth(need)



def _qcolor(c):
    """QColor from '#RRGGBB' or 'rgba(r,g,b,a)' (a 0-1), the way the style sheets write them."""
    from PySide6.QtGui import QColor

    if not c or c == "transparent":
        return None
    if c.startswith("rgba"):
        r, g, b, a = (float(x) for x in c[c.index("(") + 1:c.rindex(")")].split(","))
        q = QColor(int(r), int(g), int(b))
        q.setAlphaF(a)
        return q
    return QColor(c)


class CircleButton(QPushButton):
    """A round button painted with antialiasing (style-sheet circles come out jagged): fill, ring, hover colours,
    an optional radial gradient, and either its icon or a drawn × (two straight lines, exactly centred)."""

    def __init__(self, size: int, bg: str = "", border: str = "", hover: str = "", hover_border: str = "",
                 parent=None, ring: float = 1.0, grad: tuple | None = None, cross: str = ""):
        super().__init__(parent)
        self.setFixedSize(size, size)
        self.setCursor(Qt.PointingHandCursor)
        self.setAttribute(Qt.WA_Hover)
        self.colors = (bg, border, hover, hover_border)
        self.ring, self.grad, self.cross = ring, grad, cross

    def paintEvent(self, _ev):  # noqa: N802 (Qt API)
        from PySide6.QtGui import QPainter, QPen, QRadialGradient

        bg, border, hover, hover_border = self.colors
        on = self.underMouse() and self.isEnabled()
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        w = self.ring if (hover_border if on else border) else 0
        r = QRectF(self.rect()).adjusted(w / 2 + 0.5, w / 2 + 0.5, -w / 2 - 0.5, -w / 2 - 0.5)
        ring = _qcolor(hover_border if on and hover_border else border)
        p.setPen(QPen(ring, w) if ring is not None and w else Qt.NoPen)
        if self.grad:
            g = QRadialGradient(r.center().x(), r.top() + r.height() * 0.4, r.width() * 0.7)
            g.setColorAt(0, _qcolor(self.grad[0]))
            g.setColorAt(1, _qcolor(self.grad[1]))
            p.setBrush(g)
        else:
            fill = _qcolor(hover if on and hover else bg)
            p.setBrush(fill if fill is not None else Qt.NoBrush)
        p.drawEllipse(r)
        if self.cross:
            c, d = QRectF(self.rect()).center(), self.width() * 0.17
            p.setPen(QPen(_qcolor(self.cross), 1.8, Qt.SolidLine, Qt.RoundCap))
            p.drawLine(QPointF(c.x() - d, c.y() - d), QPointF(c.x() + d, c.y() + d))
            p.drawLine(QPointF(c.x() - d, c.y() + d), QPointF(c.x() + d, c.y() - d))
        elif not self.icon().isNull():
            s = self.iconSize()
            box = QRect((self.width() - s.width()) // 2, (self.height() - s.height()) // 2, s.width(), s.height())
            self.icon().paint(p, box, Qt.AlignCenter, QIcon.Normal if self.isEnabled() else QIcon.Disabled)
        p.end()


def same_words(text: str, tip: str) -> bool:
    """True when a hint only repeats the words already on the button (a hint must add something)."""
    import re
    import unicodedata

    def roots(s: str) -> set[str]:
        s = unicodedata.normalize("NFKD", s.lower())
        return {w[:5] for w in re.findall(r"[a-z]{3,}", "".join(c for c in s if not unicodedata.combining(c)))}
    a, b = roots(text), roots(tip)
    return bool(a & b) and len(b - a) <= 1 or b <= a


def close_button(size: int = 26, tip: str = "Fechar", parent=None) -> CircleButton:
    """The one × of the program: a soft red circle with a straight, centred cross."""
    b = CircleButton(size, "rgba(239,68,68,0.16)", "rgba(248,113,113,0.45)", "rgba(239,68,68,0.34)", "#F87171",
                     parent, cross="#FCA5A5")
    b.setToolTip(tip)
    b.setAccessibleName(tip)
    return b


class MarginAligner(QObject):
    """A side panel's content starts on the same line as the list beside it: its layout's top margin follows the
    list's top (every tab with a card on the right; measured after the layout settles)."""

    def __init__(self, anchor: QWidget, panel: QWidget):
        super().__init__(panel)
        self.anchor, self.panel, self._due = anchor, panel, False
        for w in (anchor, panel):
            w.installEventFilter(self)

    def eventFilter(self, obj, ev):  # noqa: N802 (Qt API)
        if ev.type() in (QEvent.Move, QEvent.Resize, QEvent.Show) and not self._due:
            from PySide6.QtCore import QTimer

            self._due = True
            QTimer.singleShot(0, self.fit)
        return False

    def fit(self) -> None:
        self._due = False
        lay = self.panel.layout()
        if lay is None or not self.anchor.isVisible() or not self.panel.isVisible():
            return
        win = self.panel.window()
        dy = self.anchor.mapTo(win, QPoint(0, 0)).y() - self.panel.mapTo(win, QPoint(0, 0)).y()
        m = lay.contentsMargins()
        # on the list's line; but when the panel's content (card, found videos, buttons) would not fit there, it
        # moves up as much as needed: nothing ever covers the card
        need = lay.sizeHint().height() - m.top()
        dy = max(0, min(dy, self.panel.height() - need))
        if dy != m.top():
            lay.setContentsMargins(m.left(), dy, m.right(), m.bottom())


class FadeTip(QLabel):
    """A tooltip that fades in under the mouse and fades out when the mouse leaves (used for "chartgen")."""

    _one = None

    def __init__(self):
        super().__init__(None, Qt.ToolTip | Qt.FramelessWindowHint)
        self.setWordWrap(True)
        self.setMaximumWidth(380)
        self.setStyleSheet("QLabel { background: #241B3A; color: #F5F3FF; border: 1px solid #8B5CF6;"
                           " border-radius: 8px; padding: 8px 10px; font-size: 13px; }")
        from PySide6.QtCore import QPropertyAnimation

        self.anim = QPropertyAnimation(self, b"windowOpacity", self)
        self.anim.setDuration(180)
        self.anim.finished.connect(lambda: self.windowOpacity() < 0.05 and self.hide())

    @classmethod
    def show_for(cls, w, text: str) -> None:
        from PySide6.QtGui import QCursor

        try:
            cls._one.isVisible()
        except (RuntimeError, AttributeError):
            cls._one = FadeTip()
        tip = cls._one
        tip.setText(text)
        tip.adjustSize()
        pos = QCursor.pos()
        tip.move(pos.x() + 14, pos.y() + 20)
        if not tip.isVisible():
            tip.setWindowOpacity(0.0)
            tip.show()
        tip.anim.stop()
        tip.anim.setStartValue(tip.windowOpacity())
        tip.anim.setEndValue(1.0)
        tip.anim.start()

    @classmethod
    def fade_out(cls) -> None:
        tip = cls._one
        try:
            if tip is None or not tip.isVisible():
                return
        except RuntimeError:  # already deleted (closing the program)
            cls._one = None
            return
        tip.anim.stop()
        tip.anim.setStartValue(tip.windowOpacity())
        tip.anim.setEndValue(0.0)
        tip.anim.start()


class ShiftRangeCheck(QObject):
    """Windows' habit in every list of checkboxes: tick one, hold Shift and tick another, and every row between them
    gets the same mark. Installed once on the application, so it works in every table of the program."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self._last = None  # (view, row, column) of the last checkbox clicked

    def eventFilter(self, obj, ev):  # noqa: N802 - Qt's name
        if ev.type() == QEvent.Polish and isinstance(obj, QHeaderView) and obj.orientation() == Qt.Horizontal:
            obj.setSectionsMovable(True)  # every list: drag a column title to put that column elsewhere
        if ev.type() == QEvent.MouseButtonRelease and ev.button() == Qt.LeftButton:
            view = obj.parent()
            if isinstance(view, QAbstractItemView) and obj is view.viewport():
                idx = view.indexAt(ev.position().toPoint())
                if idx.isValid() and idx.flags() & Qt.ItemIsUserCheckable and idx.data(Qt.CheckStateRole) is not None:
                    shift = bool(ev.modifiers() & Qt.ShiftModifier)
                    last = self._last
                    self._last = (view, idx.row(), idx.column())
                    if shift and last and last[0] is view and last[2] == idx.column() and last[1] != idx.row():
                        from PySide6.QtCore import QTimer

                        QTimer.singleShot(0, lambda v=view, a=last[1], i=idx: self._fill(v, a, i))
                elif idx.isValid() and ev.modifiers() & Qt.ShiftModifier:
                    # Shift+click on a row (not on its box): the rows it selected get their box ticked too
                    from PySide6.QtCore import QTimer

                    QTimer.singleShot(0, lambda v=view, i=idx: self._tick_selected(v, i))
        return False

    def _tick_selected(self, view, idx) -> None:
        model, sel = view.model(), view.selectionModel()
        if model is None or sel is None:
            return
        col = next((c for c in range(model.columnCount(idx.parent()))
                    if model.index(idx.row(), c, idx.parent()).data(Qt.CheckStateRole) is not None), -1)
        if col < 0:
            return
        for r in sorted({i.row() for i in sel.selectedIndexes()}):
            i = model.index(r, col, idx.parent())
            if i.flags() & Qt.ItemIsUserCheckable and model.data(i, Qt.CheckStateRole) != Qt.Checked:
                model.setData(i, Qt.Checked, Qt.CheckStateRole)
        self._last = (view, idx.row(), col)

    @staticmethod
    def _fill(view, start: int, idx) -> None:
        model = view.model()
        if model is None or not idx.isValid():
            return
        state = model.data(idx, Qt.CheckStateRole)  # what the click just set on the last one
        lo, hi = sorted((start, idx.row()))
        for r in range(lo, hi + 1):
            i = model.index(r, idx.column(), idx.parent())
            if i.flags() & Qt.ItemIsUserCheckable and model.data(i, Qt.CheckStateRole) != state:
                model.setData(i, state, Qt.CheckStateRole)


class SpinDelegate(QObject):
    """A small turning ring right after "Procurando…" in a list's cell, until the answer comes (any list).
    Installed with `SpinDelegate.on(view, column)`; the other cells paint as before."""

    @staticmethod
    def on(view, column: int, accent: str = "#A855F7") -> None:
        import time

        from PySide6.QtCore import QTimer
        from PySide6.QtGui import QColor, QFontMetrics, QPainter, QPen
        from PySide6.QtWidgets import QStyledItemDelegate

        class _D(QStyledItemDelegate):
            def paint(self, p, opt, idx):
                super().paint(p, opt, idx)
                text = idx.data() or ""
                if not str(text).startswith(("Procurando", tr("Procurando…").rstrip("…"))):
                    return
                fm = QFontMetrics(opt.font)
                x = opt.rect.left() + 6 + fm.horizontalAdvance(str(text)) + 8
                s = 12
                r = QRectF(x, opt.rect.center().y() - s / 2, s, s)
                p.save()
                p.setRenderHint(QPainter.Antialiasing)
                pen = QPen(QColor(accent), 2)
                pen.setCapStyle(Qt.RoundCap)
                p.setPen(pen)
                p.drawArc(r, int(-(time.monotonic() * 360 % 360) * 16), 270 * 16)
                p.restore()

        d = _D(view)
        view.setItemDelegateForColumn(column, d)

        def tick():
            if not view.isVisible():
                return
            m = view.model()
            if m is None:
                return
            if any(str(m.index(r, column).data() or "").startswith("Procurando") for r in range(m.rowCount())):
                view.viewport().update()

        t = QTimer(view, interval=60, timeout=tick)
        t.start()
