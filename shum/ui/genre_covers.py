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
# a first picture for each genre, by its address: with no search before, they all come at once the first time
ART = "https://files.enchor.us/{0}.jpg"
FIRST = {
    "rock": "c658bd5b73c530481de2db028d394dec",
    "metal": "23b641c1c0b96f648ba014666cbb5b98",
    "pop": "6d69fd1b440c180fb67dc1dc1f6edfe6",
    "anime": "8bfe8091bfe06dc2643ea6dbe64c224c",
    "punk": "f5cf5b28ef4d133f7fd7dcc947b7b046",
    "alternative": "d7b54bbf36172045f3fdec3d775e8bf1",
    "indie": "2c400d0f2110584e3e32d5124f2f79f4",
    "electronic": "b12c3d66f8d27f705456d2574352e2e3",
    "game": "82fc0f3573802f97af3c941fea1a94ce",
    "j-rock": "a692eb673154ef52f23c8400773d9335",
    "hard rock": "85403e2baf2b12fb6d7bd48bf7ba8d96",
    "classic rock": "7edb0c7390719848c86cc259c39959da",
    "progressive": "1d83ec9835e2fbdc44a98115cf7c9b4c",
    "metalcore": "e435ef058a5df72d03fef16968833f0d",
    "death metal": "d81801904d03773d3b2399fd07dbed43",
    "power metal": "c10aed825f9833988fe5bd60b388c604",
    "nu metal": "59c42ca80e70b06c3b17ee75b66171cf",
    "hardcore": "8e9045b076c44a22076a076c68c0c969",
    "post-hardcore": "c84a45d9d4620a1f31d2dbd6383b4b1e",
    "emo": "eeb78836946cf1765b7acdbe79f49a67",
    "grunge": "941677b7b0d71a31d015c65285b5b610",
    "math rock": "9a822a04fcc4a37aecd8edbbf20b9599",
    "ska": "bc5a0dc1bb53c55c4ddc36652465debf",
    "funk": "1602993a9cdb8b1ebaf0ca9f9e70ae26",
    "jazz": "41eb469c037379d38f52ac8ad892e7f0",
    "blues": "e2dfcf50d0aa61ea6daa2580eeaf120f",
    "hip hop": "62b97cbf7ba100c21545861483322aab",
    "country": "f5bae35e5013d4637fbfdc81346d2950",
    "folk": "8742d53bf848cf10a1e58c950f35dc8f",
    "j-pop": "e130f54252d4c362008d2a13d0d3c69b",
    "k-pop": "e7be74926fe65b78bc87375362766ef7",
    "synthwave": "afea1426ef234b7d6cf5fbf1aba5bc0f",
    "reggae": "c02b507546d77a1f9eb2e25381f63006",
}


def cover_file(genre: str):
    return app_data_dir() / "genre_covers" / f"{genre.replace(' ', '_')}.jpg"


class GenreCovers(QObject):
    """Loads once per run in the background; buttons registered with add() get the cover as icon. The missing ones
    first, together; the ones older than a day are then looked for again, one by one (one request a second)."""
    ready = Signal(str)
    wait = 5.0  # seconds before the daily search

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

        def first(genre: str) -> None:
            try:
                self._save(genre, get_bytes(ART.format(FIRST[genre]), max_bytes=2 * 1024 * 1024))
            except Exception:  # noqa: BLE001 - the search below looks for another one
                pass

        missing = [g for _, g in GENRES if g in FIRST and not cover_file(g).exists()]
        if missing:
            from concurrent.futures import ThreadPoolExecutor

            with ThreadPoolExecutor(6) as pool:
                list(pool.map(first, missing))
        time.sleep(self.wait)  # the program is still opening
        for _, genre in GENRES:
            f = cover_file(genre)
            if f.exists() and time.time() - f.stat().st_mtime < DAY:
                continue
            try:
                results, _ = provider.advanced(1, 20, genre=genre)
            except Exception:  # noqa: BLE001 - a missing cover only leaves the text button
                continue
            for art in list(dict.fromkeys(r.art_url for r in results if r.art_url))[:4]:  # one too big: the next one
                try:
                    self._save(genre, get_bytes(art, provider.limiter, max_bytes=2 * 1024 * 1024))
                    break
                except Exception:  # noqa: BLE001
                    continue

    def _save(self, genre: str, data: bytes) -> None:
        f = cover_file(genre)
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_bytes(data)
        self.ready.emit(genre)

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

