"""Covers for the genre playlists: the album art of the first Encore chart of each genre, cached for a day."""

from __future__ import annotations

from ..i18n import tr, tr_live

import threading
import time

from PySide6.QtCore import QObject, QRect, QRectF, Qt, Signal
from PySide6.QtGui import QColor, QFont, QLinearGradient, QPainter, QPainterPath, QPen, QPixmap
from PySide6.QtWidgets import QAbstractButton, QFrame, QHBoxLayout, QScrollArea, QWidget

from ..core.config import app_data_dir
from ..explore import GENRES

DAY = 24 * 3600


def cover_file(genre: str):
    return app_data_dir() / "genre_covers" / f"{genre.replace(' ', '_')}.jpg"


class GenreCovers(QObject):
    """Loads once per run in a background thread; buttons registered with add() get the cover as icon."""
    ready = Signal(str)

    def __init__(self):
        super().__init__()
        self.buttons: dict[str, list] = {}
        self._started = False
        self.ready.connect(self._apply)

    def add(self, genre: str, button) -> None:
        self.buttons.setdefault(genre, []).append(button)
        self._apply(genre)

    def start(self, provider) -> None:
        if self._started or provider is None:
            return
        self._started = True
        threading.Thread(target=self._load, args=(provider,), daemon=True).start()

    def _load(self, provider) -> None:
        from ..providers.http import get_bytes

        for _, genre in GENRES:
            f = cover_file(genre)
            if f.exists() and time.time() - f.stat().st_mtime < DAY:
                continue
            try:
                results, _ = provider.advanced(1, 5, genre=genre)
                art = next((r.art_url for r in results if r.art_url), "")
                if art:
                    data = get_bytes(art, provider.limiter, max_bytes=2 * 1024 * 1024)
                    f.parent.mkdir(parents=True, exist_ok=True)
                    f.write_bytes(data)
                    self.ready.emit(genre)
            except Exception:  # noqa: BLE001 - a missing cover only leaves the text button
                continue

    def _apply(self, genre: str) -> None:
        f = cover_file(genre)
        pix = QPixmap(str(f)) if f.exists() else QPixmap()
        if pix.isNull():
            return
        for b in self.buttons.get(genre, []):
            b.set_image(pix)


# A tile per genre: a big square cover with rounded corners, the name over a dark fade, a small lift on hover.
GENRE_TINT = {"rock": "#C2410C", "metal": "#3F3F46", "pop": "#DB2777", "anime": "#7C3AED", "punk": "#16A34A",
              "alternative": "#0891B2", "indie": "#CA8A04", "electronic": "#2563EB", "game": "#059669",
              "j-rock": "#DC2626", "hard rock": "#B91C1C", "classic rock": "#92400E", "progressive": "#4338CA",
              "metalcore": "#52525B", "death metal": "#1F2937", "power metal": "#6D28D9", "nu metal": "#374151",
              "hardcore": "#991B1B", "post-hardcore": "#9F1239", "emo": "#6B21A8", "grunge": "#57534E",
              "math rock": "#0E7490", "ska": "#15803D", "funk": "#C026D3", "jazz": "#1D4ED8", "blues": "#1E40AF",
              "hip hop": "#EA580C", "country": "#A16207", "folk": "#65A30D", "j-pop": "#EC4899", "k-pop": "#E11D48",
              "synthwave": "#9333EA", "reggae": "#16A34A"}


class GenreCard(QAbstractButton):
    _shown: "weakref.WeakSet[GenreCard]"  # every card on screen (Início and Explorar): stop_all ends the wait

    def __init__(self, label: str, genre: str, size: int = 168):
        super().__init__()
        import weakref

        if not hasattr(GenreCard, "_shown"):
            GenreCard._shown = weakref.WeakSet()
        GenreCard._shown.add(self)
        self._spin_at = -1  # ≥ 0 while its playlist is being put together: blurred, a turning ring, "Carregando…"
        self._spin = None
        self.clicked.connect(lambda: self.set_loading(True))
        label = tr_live(label)  # the name shown (the Encore genre text stays the same)
        self.label, self.genre, self.side = label, genre, size
        self.tall = size  # the art's height: taller than wide for a poster (Apple TV style)
        self.image = QPixmap()
        self.setFixedSize(size, size + 4)  # room for the 2 px lift
        self.setCursor(Qt.PointingHandCursor)
        self.setToolTip(tr('Playlist {0}: abre em Importar playlist').format(label))
        self.setAccessibleName(tr('Playlist {0}').format(label))

    def set_loading(self, on: bool) -> None:
        from PySide6.QtCore import QTimer

        if self._spin is None:
            self._spin = QTimer(self, interval=30)
            self._spin.timeout.connect(self._turn)
        self._spin_at = 0 if on else -1
        self._spin.start() if on else self._spin.stop()
        self.update()

    def _turn(self) -> None:
        self._spin_at = (self._spin_at + 8) % 360
        self.update()

    @staticmethod
    def stop_all() -> None:
        """The playlist is ready (or failed): every card waiting shows its picture again."""
        for c in list(getattr(GenreCard, "_shown", ())):
            if c._spin_at >= 0:
                c.set_loading(False)

    def set_image(self, pix: QPixmap) -> None:
        self.image = pix
        self._scaled = None
        self.update()

    def enterEvent(self, e):
        self.update()
        super().enterEvent(e)

    def leaveEvent(self, e):
        self.update()
        super().leaveEvent(e)

    def paintEvent(self, _):
        s, t = self.side, self.tall or self.side
        lift = 0 if self.underMouse() else 2
        r = QRectF(0, lift, s, t)
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setRenderHint(QPainter.SmoothPixmapTransform)
        path = QPainterPath()
        path.addRoundedRect(r, 14, 14)
        p.setClipPath(path)
        p.fillRect(r, QColor(GENRE_TINT.get(self.genre, "#4C1D95")))
        if not self.image.isNull():
            cached = getattr(self, "_scaled", None)  # scaled once per size, not at every paint (resizing was slow)
            if cached is None or cached[0] != (s, t):
                self._scaled = cached = ((s, t), self.image.scaled(s, t, Qt.KeepAspectRatioByExpanding,
                                                                  Qt.SmoothTransformation))
            img = cached[1]
            if self._spin_at >= 0:  # waiting: the picture blurred (drawn small, then stretched back smoothly)
                img = img.scaled(max(1, img.width() // 12), max(1, img.height() // 12), Qt.IgnoreAspectRatio,
                                 Qt.SmoothTransformation).scaled(img.size(), Qt.IgnoreAspectRatio,
                                                                 Qt.SmoothTransformation)
            p.drawPixmap(r.toRect(), img, QRect((img.width() - s) // 2, (img.height() - t) // 2, s, t))
        fade = QLinearGradient(0, lift + t * 0.5, 0, lift + t)
        fade.setColorAt(0, QColor(0, 0, 0, 0))
        fade.setColorAt(1, QColor(0, 0, 0, 215))
        p.fillRect(r, fade)
        f = QFont(self.font())
        f.setPixelSize(max(15, s // 8))
        f.setBold(True)
        from PySide6.QtGui import QFontMetrics

        while f.pixelSize() > 10 and QFontMetrics(f).horizontalAdvance(self.label) > s - 20:
            f.setPixelSize(f.pixelSize() - 1)  # the whole name always fits ("Alternativo" was cut)
        p.setFont(f)
        p.setPen(QColor("#FFFFFF"))
        if self._spin_at < 0:  # (while loading only the ring and "Carregando…")
            p.drawText(r.adjusted(12, 0, -10, -10), Qt.AlignLeft | Qt.AlignBottom, self.label)
        if self._spin_at >= 0:  # over the name: a dark veil, the turning ring and "Carregando…" under it
            p.fillRect(r, QColor(10, 6, 24, 150))
            ring = max(22, s // 5)
            box = QRectF(r.center().x() - ring / 2, r.center().y() - ring / 2 - 10, ring, ring)
            p.setPen(QPen(QColor(255, 255, 255, 60), 4))
            p.drawEllipse(box)
            p.setPen(QPen(QColor("#FFFFFF"), 4, Qt.SolidLine, Qt.RoundCap))
            p.drawArc(box, -self._spin_at * 16, 100 * 16)
            f2 = QFont(self.font())
            f2.setPixelSize(max(12, s // 12))
            f2.setBold(True)
            p.setFont(f2)
            p.drawText(QRectF(r.left(), box.bottom() + 8, r.width(), 24), Qt.AlignHCenter | Qt.AlignTop,
                       tr("Carregando…"))
        if self.hasFocus():
            p.setClipping(False)
            p.setPen(QPen(QColor("#FFFFFF"), 2))
            p.drawRoundedRect(r.adjusted(1, 1, -1, -1), 14, 14)
        p.end()


def genre_shelf(size: int, on_click) -> tuple[QScrollArea, list]:
    """A horizontal row of genre cards (scrolls sideways when the window is narrow)."""
    row = QWidget()
    lay = QHBoxLayout(row)
    lay.setContentsMargins(0, 0, 0, 0)
    lay.setSpacing(14)
    cards = []
    for label, genre in GENRES:
        c = GenreCard(label, genre, size)
        c.setFocusPolicy(Qt.TabFocus)
        c.clicked.connect(lambda _=False, l=label, g=genre: on_click(l, g))
        lay.addWidget(c)
        cards.append((genre, c))
    lay.addStretch(1)
    area = QScrollArea()
    area.setWidget(row)
    area.setWidgetResizable(True)
    area.setFrameShape(QFrame.NoFrame)
    area.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
    area.setFixedHeight(size + 4 + 14)  # cards + room for the horizontal scroll bar
    area.setStyleSheet("QScrollArea, QScrollArea > QWidget > QWidget { background: transparent; }")
    return area, cards


def genre_grid(size: int, on_click, cols: int = 5) -> tuple[QWidget, list]:
    """All genre cards at once, in rows (for a page with room, like Explorar before a search)."""
    from PySide6.QtWidgets import QGridLayout

    box = QWidget()
    grid = QGridLayout(box)
    grid.setContentsMargins(0, 0, 0, 0)
    grid.setHorizontalSpacing(14)
    grid.setVerticalSpacing(10)
    cards = []
    for i, (label, genre) in enumerate(GENRES):
        c = GenreCard(label, genre, size)
        c.setFocusPolicy(Qt.TabFocus)
        c.clicked.connect(lambda _=False, l=label, g=genre: on_click(l, g))
        grid.addWidget(c, i // cols, i % cols)
        cards.append((genre, c))
    grid.setColumnStretch(cols, 1)
    return box, cards


class GenreWall(QWidget):
    """Every genre cover at once, as big as the space allows and never cut: the number of columns and the size
    are chosen so all of them fit the area (like a streaming app's category wall)."""

    ASPECT = 1.45  # posters, taller than wide (Apple TV)

    def __init__(self, on_click, gap: int = 18):
        super().__init__()
        self.gap = gap
        self.cards = []
        for label, genre in GENRES:
            c = GenreCard(label, genre, 160)
            c.setParent(self)
            c.setFocusPolicy(Qt.TabFocus)
            c.clicked.connect(lambda _=False, l=label, g=genre: on_click(l, g))
            self.cards.append((genre, c))
        self.setMinimumHeight(120)

    def resizeEvent(self, ev):  # noqa: N802 (Qt API)
        super().resizeEvent(ev)
        w, h, g, n = self.width(), self.height(), self.gap, len(self.cards)
        best = (0, 1)
        for cols in range(2, n + 1):
            rows = -(-n // cols)
            side = min((w - g * (cols - 1)) // cols, int(((h - g * (rows - 1)) // rows - 4) / self.ASPECT), 300)
            if side > best[0]:
                best = (side, cols)
        side, cols = best
        side = max(60, side)
        tall = int(side * self.ASPECT)
        left = max(0, (w - cols * side - (cols - 1) * g) // 2)  # centred: no empty strip on one side
        for i, (_, c) in enumerate(self.cards):
            c.side, c.tall = side, tall
            c.setFixedSize(side, tall + 4)
            c.move(left + (i % cols) * (side + g), (i // cols) * (tall + 4 + g))

