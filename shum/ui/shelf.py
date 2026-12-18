"""A row of covers like the streaming apps (Netflix, Apple TV): only whole covers, as many as fit the width, and
round ‹ › arrows on the sides that turn the page. Nothing is ever cut at the edge and there is no scroll bar."""

from __future__ import annotations

from PySide6.QtCore import QEasingCurve, QEvent, QPropertyAnimation, QRect, QSize, Qt, QVariantAnimation
from PySide6.QtWidgets import QPushButton, QWidget

from ..i18n import tr
from .design import icon


class PagedShelf(QWidget):
    """items: widgets; sizer(widget, side) sizes one for a cover of `side` px and returns its height."""

    ARROW = 36

    def __init__(self, sizer, min_side: int = 130, max_side: int = 230, gap: int = 16, aspect: float = 1.0,
                 rows: int = 1, side_arrows: bool = True, overlay: bool = False, arrow: int = 0):
        super().__init__()
        self.overlay = overlay  # big ‹ › floating on the covers' left and right edges (Explorar)
        if arrow:
            self.ARROW = arrow
        self._drag = None  # [start x, dragged?, start pos] while the mouse holds a cover
        self._anim = None
        self.rows = rows  # more than one: a page is a block of rows (Explorar)
        self.side_arrows = side_arrows  # False: the covers start at the left edge, the page puts ‹ › elsewhere
        self.aspect = aspect  # cover height / width: 1.5 for posters (Apple TV), 1 for album covers
        self.sizer, self.min_side, self.max_side, self.gap = sizer, min_side, max_side, gap
        self.items: list[QWidget] = []
        self.pos = 0.0  # px scrolled (an endless row: it wraps around)
        self._gap = gap
        self.per_page = 1
        self.side = min_side
        self.cap = max_side  # the page may ask for smaller covers so everything fits the window's height
        self._h = 0
        self.clip = QWidget(self)  # the covers live here: cut at its edges, so none ever passes under an arrow
        self.prev = self._arrow("chevron-left", "Anteriores", -1)
        self.next = self._arrow("chevron-right", "Próximas", 1)

    def _arrow(self, name: str, tip: str, step: int) -> QPushButton:
        from .widgets import CircleButton

        if self.overlay:  # bright and big: easy to see on any cover
            b = CircleButton(self.ARROW, "rgba(124,58,237,0.92)", "rgba(255,255,255,0.75)", "#8B5CF6", "#FFFFFF",
                             self, ring=2)
        else:
            b = CircleButton(self.ARROW, "rgba(12,8,24,0.72)", "rgba(255,255,255,0.28)", "rgba(124,58,237,0.9)",
                             "#FFFFFF", self)  # painted smooth (a style-sheet circle is jagged)
        b.setObjectName("ShelfArrow")
        k = int(self.ARROW * 0.55)
        b.setIcon(icon(name, "#FFFFFF", k))
        b.setIconSize(QSize(k, k))
        b.setToolTip(tr(tip))
        b.clicked.connect(lambda: self.turn(step))
        return b

    def set_items(self, items: list[QWidget]) -> None:
        for w in self.items:
            if w not in items:
                w.hide()
        self.items = list(items)
        for w in self.items:
            w.setParent(self.clip)
            w.installEventFilter(self)  # hold and drag a cover: the row follows the hand and stops where it is let go
        self.pos = 0.0
        self._place()

    def set_cap(self, side: int) -> None:
        side = max(self.min_side, min(self.max_side, side))
        if side != self.cap:
            self.cap = side
            self._place()

    # an endless row: `pos` px scrolled from the first column; the last column is followed by the first again
    def _cols(self) -> int:
        return max(1, -(-len(self.items) // self.rows))

    def _stride(self) -> int:
        return self.side + self._gap

    def _total(self) -> int:
        return self._cols() * self._stride()

    def scrolls(self) -> bool:
        return self._total() > self._room() + self.gap

    def pages(self) -> int:  # kept for callers: more than one = the row scrolls
        return 2 if self.scrolls() else 1

    def shown(self) -> list[QWidget]:
        return [w for w in self.items if w.isVisible() and w.x() >= 0 and w.x() + w.width() <= self._room() + 1]

    def turn(self, step: int) -> None:
        if not self.scrolls():
            return
        cols = max(1, (self._room() + self._gap) // self._stride())  # one screen of covers
        self._slide(self.pos + step * cols * self._stride())

    def _slide(self, to: float) -> None:
        if self._anim is not None:
            self._anim.stop()
        a = QVariantAnimation(self)
        a.setStartValue(float(self.pos))
        a.setEndValue(float(to))
        a.setDuration(int(180 + 260 * min(1.0, abs(to - self.pos) / max(1, self._room()))))
        a.setEasingCurve(QEasingCurve.OutCubic)
        a.valueChanged.connect(self._scroll_to)

        def done():
            self._anim = None
        a.finished.connect(done)
        self._anim = a
        a.start()

    def _scroll_to(self, pos) -> None:
        self.pos = float(pos) % max(1, self._total()) if self.scrolls() else 0.0
        self._lay()

    def eventFilter(self, obj, ev):  # noqa: N802 (Qt API)
        t = ev.type()
        if t == QEvent.MouseButtonPress and ev.button() == Qt.LeftButton and self.scrolls():
            self._drag = [ev.globalPosition().x(), False, self.pos]
        elif t == QEvent.MouseMove and self._drag is not None:
            dx = ev.globalPosition().x() - self._drag[0]
            if not self._drag[1] and abs(dx) > 10:
                self._drag[1] = True
                if self._anim is not None:
                    self._anim.stop()
                    self._anim = None
            if self._drag[1]:
                self._scroll_to(self._drag[2] - dx)  # the covers follow the mouse, pixel by pixel
                return True
        elif t == QEvent.MouseButtonRelease and self._drag is not None:
            dragged = self._drag[1]
            self._drag = None
            if dragged:  # not a click: the row stays exactly where it was let go
                if hasattr(obj, "setDown"):
                    obj.setDown(False)
                return True
        return super().eventFilter(obj, ev)

    def _lay(self) -> int:
        side, room, stride = self.side, self._room(), self._stride()
        total, wrap = self._total(), self.scrolls()
        row_h = 0
        for i, w in enumerate(self.items):
            c, r = divmod(i, self.rows)  # column by column: dragging brings in whole columns
            x = c * stride - (self.pos if wrap else 0)
            if wrap:
                x %= total
                if x > room:
                    x -= total
            if x + side <= 0 or x >= room:
                w.hide()
                continue
            hh = self.sizer(w, side)
            row_h = max(row_h, hh)
            w.setGeometry(QRect(int(x), r * (hh + self.gap), side, hh))
            w.show()
        for b in (self.prev, self.next):
            b.raise_()
        return row_h

    def _room(self) -> int:
        if not self.side_arrows:
            return max(1, self.width())
        return max(1, self.width() - 2 * (self.ARROW + 8))  # the arrows sit outside the covers, never over one

    def _metrics(self) -> tuple[int, int]:
        room = self._room()
        side = max(self.min_side, min(self.cap, room))  # the biggest the height allows (the page sets the cap)
        n = max(1, (room + self.gap) // (side + self.gap))  # then as many of them as fit the width
        return n * self.rows, side

    def _place(self) -> None:
        n, side = self._metrics()
        self.per_page, self.side = n, side
        cols = max(1, n // self.rows)
        # what is left of the width goes between the covers, so a full screen ends at the right edge (no hole)
        self._gap = self.gap if cols < 2 or self._cols() < cols else \
            min(60, max(self.gap, (self._room() - cols * side) // (cols - 1)))
        if not self.scrolls():
            self.pos = 0.0
        row_h = self.sizer(self.items[0], side) if self.items else side
        self._lay()
        h = row_h * self.rows + self.gap * (self.rows - 1)
        x0 = self.ARROW + 8 if self.side_arrows else 0
        self.clip.setGeometry(x0, 0, self._room(), max(h, 1))
        if h != self._h:
            self._h = h
            self.setFixedHeight(h)
        many = self.scrolls()
        if not self.side_arrows:
            for b in (self.prev, self.next):
                b.setVisible(many)
            return
        mid = (h - self.ARROW) // 2 if self.overlay else max(0, (min(h, int(side * self.aspect)) - self.ARROW) // 2)
        for b, bx in ((self.prev, 0), (self.next, self.width() - self.ARROW)):  # in the margins, beside the covers
            b.setVisible(many)
            b.move(bx, mid)
            b.raise_()

    def resizeEvent(self, ev):  # noqa: N802 (Qt API)
        super().resizeEvent(ev)
        self._place()

    def sizeHint(self):  # noqa: N802 (Qt API)
        return QSize(800, self._h or self.cap)

    def minimumSizeHint(self):  # noqa: N802 (Qt API)
        return QSize(self.min_side + self.ARROW, self._h or self.min_side)
