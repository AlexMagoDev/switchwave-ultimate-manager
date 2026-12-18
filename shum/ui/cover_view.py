"""The cover, big, over the blurred and darkened window: it tilts toward the mouse (a light 3D effect).
A click on the cover breaks a few pixels off where it was clicked (they fly out and the hole heals); the "Fechar"
button under it, or Esc, closes it."""

from __future__ import annotations

from ..i18n import tr

import math
import random

from PySide6.QtCore import QEvent, QPointF, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QFont, QPainter, QPixmap, QTransform
from PySide6.QtWidgets import QWidget

from .song_cell import rounded

TILT = 9.0  # degrees at the cover's edge


class CoverView(QWidget):
    _hd = Signal(bytes)
    HD_CACHE: dict[tuple[str, str], bytes] = {}  # (title, artist) -> picture, for this session

    def __init__(self, window: QWidget, pix: QPixmap, title: str = "", artist: str = "", url: str = ""):
        super().__init__(window)
        self._looking = False
        self.setAttribute(Qt.WA_DeleteOnClose)
        self.setMouseTracking(True)
        self.setFocusPolicy(Qt.StrongFocus)
        self.setCursor(Qt.PointingHandCursor)
        self.setAccessibleName(f"Capa de {title}" if title else "Capa")
        self.setToolTip("")
        self._shards: list[list] = []  # [x, y, vx, vy, angle, spin, src QRectF, age] in cover coordinates
        self._holes: list[list] = []  # [QRectF, age]: where pieces broke off (heals after a moment)
        self._btn_hover = False
        self._src = pix
        self._bg = self._blurred(window.grab())
        self._tilt = [0.0, 0.0, 1.0]  # around x, around y, scale (what is shown)
        self._goal = [0.0, 0.0, 1.0]
        self._intro = 0.0  # 0 → 1 in the first frames: fades and grows in
        self._timer = QTimer(self)
        self._timer.setInterval(15)
        self._timer.timeout.connect(self._step)
        self.setGeometry(window.rect())
        self._make_cover()
        window.installEventFilter(self)
        self._hd.connect(self._got_hd)
        if min(pix.width(), pix.height()) < 800 and (url or title):  # a small picture: the same cover in HD
            self._find_hd(title, artist, url)
        self.show()
        self.raise_()
        self.setFocus()
        self._timer.start()

    # ------------------------------------------------------------ pictures
    @staticmethod
    def _blurred(shot: QPixmap) -> QPixmap:
        if shot.isNull():
            return shot
        w, h = shot.width(), shot.height()
        small = shot.scaled(max(1, w // 14), max(1, h // 14), Qt.IgnoreAspectRatio, Qt.SmoothTransformation)
        small = small.scaled(max(1, w // 7), max(1, h // 7), Qt.IgnoreAspectRatio, Qt.SmoothTransformation)
        out = small.scaled(w, h, Qt.IgnoreAspectRatio, Qt.SmoothTransformation)
        out.setDevicePixelRatio(shot.devicePixelRatio())
        return out

    def _make_cover(self) -> None:
        room = max(160, min(self.height() * 0.70, self.width() * 0.6))
        native = min(self._src.width(), self._src.height()) / max(1.0, self.devicePixelRatioF())
        self.side = int(max(160, min(room, native * 1.25)))  # never stretched far past its real size: sharp
        ratio = self.devicePixelRatioF()
        self._cover = rounded(self._src, int(self.side * ratio), 18 * ratio)  # full quality on any screen
        self._cover.setDevicePixelRatio(ratio)

    def _find_hd(self, title: str, artist: str, url: str = "") -> None:
        key = (title, artist, url)
        if key in self.HD_CACHE:
            self._got_hd(self.HD_CACHE[key])
            return
        import threading

        self._looking = True

        def work():  # only the title and the artist are sent (Deezer, else iTunes)
            data = b""
            try:
                from ..providers.http import get_bytes
                from ..providers.preview import find_hd_cover

                from ..providers.preview import hd_cover

                big = hd_cover(url) if url else ""  # the very picture on screen, in its biggest size
                if not big or big == url:
                    big = find_hd_cover(title, artist) if title else ""  # else: looked up (checked below)
                if big:
                    data = get_bytes(big, max_bytes=8 * 1024 * 1024)
            except Exception:  # noqa: BLE001 (the picture already shown stays)
                data = b""
            self.HD_CACHE[key] = data
            while len(self.HD_CACHE) > 8:  # memory only, the last few; nothing is saved on disk
                self.HD_CACHE.pop(next(iter(self.HD_CACHE)))
            try:
                self._hd.emit(data)
            except RuntimeError:  # closed meanwhile
                pass

        threading.Thread(target=work, daemon=True).start()

    def _got_hd(self, data: bytes) -> None:
        self._looking = False
        pix = QPixmap()
        if data and pix.loadFromData(data) and min(pix.width(), pix.height()) > min(self._src.width(),
                                                                                 self._src.height())                 and self._same_picture(self._src, pix):  # never another album's cover
            self._src = pix
            self._make_cover()
        self.update()

    @staticmethod
    def _same_picture(a: QPixmap, b: QPixmap) -> bool:
        """Both pictures shrunk to 12×12 grey squares and compared: the same cover in another size passes."""
        from PySide6.QtGui import QImage

        def tiny(p: QPixmap) -> list[int]:
            img = p.toImage().scaled(12, 12, Qt.IgnoreAspectRatio, Qt.SmoothTransformation)
            img = img.convertToFormat(QImage.Format_Grayscale8)
            return [img.pixelColor(x, y).value() for y in range(12) for x in range(12)]

        x, y = tiny(a), tiny(b)
        return sum(abs(i - j) for i, j in zip(x, y)) / len(x) < 28

    def _cover_rect(self) -> QRectF:
        c = QPointF(self.width() / 2, self.height() / 2 - 18)
        return QRectF(c.x() - self.side / 2, c.y() - self.side / 2, self.side, self.side)

    # ------------------------------------------------------------ motion
    def _step(self) -> None:
        import time

        # moved by the time that really passed, not per frame: a slower window (not maximised, a busy PC)
        # shows fewer frames, never a slow-motion effect
        now = time.monotonic()
        k = min(4.0, max(0.5, (now - getattr(self, "_last", now - 0.015)) / 0.015))
        self._last = now
        self._intro = min(1.0, self._intro + 0.12 * k)
        moving = False
        ease = 1 - (1 - 0.18) ** k
        for i in range(3):
            d = self._goal[i] - self._tilt[i]
            if abs(d) > 0.002:
                self._tilt[i] += d * ease
                moving = True
            else:
                self._tilt[i] = self._goal[i]
        for sh in self._shards:  # flying pieces: outward, falling, turning, fading
            sh[0] += sh[2] * k
            sh[1] += sh[3] * k
            sh[3] += 0.55 * k
            sh[4] += sh[5] * k
            sh[7] += k
        self._shards = [sh for sh in self._shards if sh[7] < 48]
        for h in self._holes:
            h[1] += k
        self._holes = [h for h in self._holes if h[1] < 110]
        self.update()
        if not moving and self._intro >= 1.0 and not self._shards and not self._holes:
            self._timer.stop()

    def mouseMoveEvent(self, e) -> None:  # noqa: N802 (Qt API)
        r = self._cover_rect()
        p = e.position()
        hover = self._button_rect().contains(p)
        if hover != self._btn_hover:
            self._btn_hover = hover
            self.update()
        if r.contains(p):
            dx = (p.x() - r.center().x()) / (r.width() / 2)
            dy = (p.y() - r.center().y()) / (r.height() / 2)
            self._goal = [-dy * TILT, dx * TILT, 1.03]
        else:
            self._goal = [0.0, 0.0, 1.0]
        if not self._timer.isActive():
            self._timer.start()

    def leaveEvent(self, e) -> None:  # noqa: N802 (Qt API)
        self._goal = [0.0, 0.0, 1.0]
        self._timer.start()
        super().leaveEvent(e)

    def _button_rect(self) -> QRectF:
        r = self._cover_rect()
        return QRectF(self.width() / 2 - 80, r.bottom() + 26, 160, 44)

    def _transform(self, a: float = 1.0) -> QTransform:
        r = self._cover_rect()
        ax, ay, sc = self._tilt
        sc *= 0.92 + 0.08 * a
        t = QTransform()
        t.translate(r.center().x(), r.center().y())
        t.rotate(ay, Qt.YAxis, 1400)
        t.rotate(ax, Qt.XAxis, 1400)
        t.scale(sc, sc)
        t.translate(-self.side / 2, -self.side / 2)
        return t

    def _shatter(self, x: float, y: float) -> None:
        """Small square pieces around the click break off and fly out (light: a few dozen, for under a second)."""
        cell, radius = max(8, self.side // 40), max(36, self.side // 9)
        for gx in range(int(x - radius), int(x + radius), cell):
            for gy in range(int(y - radius), int(y + radius), cell):
                cx, cy = gx + cell / 2, gy + cell / 2
                d = math.hypot(cx - x, cy - y)
                if d > radius or not (0 <= gx and gx + cell <= self.side and 0 <= gy and gy + cell <= self.side):
                    continue
                if random.random() < d / radius * 0.45:  # ragged edge
                    continue
                ang = math.atan2(cy - y, cx - x) + random.uniform(-0.5, 0.5)
                speed = random.uniform(2.5, 7.5) * (1.2 - d / radius * 0.6)
                src = QRectF(gx, gy, cell, cell)
                ratio = self._cover.devicePixelRatio()
                piece = self._cover.copy(int(gx * ratio), int(gy * ratio), int(cell * ratio), int(cell * ratio))
                piece.setDevicePixelRatio(ratio)  # cut once: each frame draws a small piece, not the whole cover
                self._shards.append([float(gx), float(gy), math.cos(ang) * speed, math.sin(ang) * speed - 2.0,
                                     0.0, random.uniform(-14, 14), src, 0, piece])
                self._holes.append([src, 0])
        if not self._timer.isActive():
            self._timer.start()

    # ------------------------------------------------------------ closing
    def mouseReleaseEvent(self, e) -> None:  # noqa: N802 (Qt API)
        p = e.position()
        if self._button_rect().contains(p):
            self.close()
            return
        if self._cover_rect().adjusted(-20, -20, 20, 20).contains(p):
            inv, ok = self._transform().inverted()
            if ok:
                q = inv.map(p)
                if 0 <= q.x() <= self.side and 0 <= q.y() <= self.side:
                    self._shatter(q.x(), q.y())

    def keyPressEvent(self, e) -> None:  # noqa: N802 (Qt API)
        if e.key() in (Qt.Key_Escape, Qt.Key_Return, Qt.Key_Enter, Qt.Key_Space):
            self.close()
        else:
            super().keyPressEvent(e)

    def eventFilter(self, obj, ev) -> bool:  # noqa: N802 (Qt API): follows the window's size
        if ev.type() == QEvent.Resize and obj is self.parentWidget():
            self.setGeometry(obj.rect())
            self._make_cover()
        return False

    def closeEvent(self, e) -> None:  # noqa: N802 (Qt API)
        if self.parentWidget() is not None:
            self.parentWidget().removeEventFilter(self)
        self._timer.stop()
        super().closeEvent(e)

    # ------------------------------------------------------------ painting
    def paintEvent(self, _) -> None:  # noqa: N802 (Qt API)
        a = self._intro
        p = QPainter(self)
        p.setRenderHints(QPainter.Antialiasing | QPainter.SmoothPixmapTransform)
        p.setOpacity(a)
        p.drawPixmap(self.rect(), self._bg)
        p.fillRect(self.rect(), QColor(0, 0, 0, 165))
        r = self._cover_rect()
        p.setTransform(self._transform(a))
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(0, 0, 0, 110))  # soft shadow under the cover
        p.drawRoundedRect(QRectF(6, 14, self.side, self.side), 20, 20)
        p.drawPixmap(0, 0, self._cover)
        for rect, age in self._holes:  # the broken spots: dark, then they fill in again
            k = 1.0 if age < 60 else max(0.0, 1 - (age - 60) / 50)
            p.fillRect(rect, QColor(8, 6, 16, int(235 * k)))
        for x, y, _vx, _vy, ang, _spin, src, age, piece in self._shards:
            p.save()
            p.setOpacity(max(0.0, 1 - age / 48) * a)
            p.translate(x + src.width() / 2, y + src.height() / 2)
            p.rotate(ang)
            p.drawPixmap(QPointF(-src.width() / 2, -src.height() / 2), piece)
            p.restore()
        p.resetTransform()
        b = self._button_rect()  # a real button: filled, with a border that lights up under the mouse
        p.setOpacity(a)
        p.setPen(QColor(255, 255, 255, 230 if self._btn_hover else 140))
        p.setBrush(QColor(139, 92, 246) if self._btn_hover else QColor(124, 58, 237))
        p.drawRoundedRect(b, 22, 22)
        f = QFont(self.font())
        f.setPointSizeF(12)
        f.setBold(True)
        p.setFont(f)
        p.setPen(QColor("#FFFFFF"))
        p.drawText(b, Qt.AlignCenter, tr("Fechar"))
        if self._looking:
            f.setBold(False)
            f.setPointSizeF(9.5)
            p.setFont(f)
            p.setPen(QColor(255, 255, 255, 170))
            p.drawText(QRectF(0, b.bottom() + 10, self.width(), 24), Qt.AlignHCenter | Qt.AlignTop,
                       tr("Buscando a capa em alta qualidade…"))
        p.end()


class BusyVeil(QWidget):
    """The whole window blurred, with "Carregando…" and a turning ring, while the page reloads (F5)."""

    def __init__(self, window: QWidget, text: str = "Carregando…"):
        super().__init__(window)
        self.setAttribute(Qt.WA_DeleteOnClose)
        self.setCursor(Qt.BusyCursor)
        self._text = text
        self._bg = CoverView._blurred(window.grab())
        self._angle = 0
        self._timer = QTimer(self)
        self._timer.setInterval(30)
        self._timer.timeout.connect(self._turn)
        self.setGeometry(window.rect())
        self.show()
        self.raise_()
        self._timer.start()

    def _turn(self) -> None:
        self._angle = (self._angle + 10) % 360
        self.update()

    def mousePressEvent(self, e) -> None:  # noqa: N802 (Qt API): nothing behind is clicked while it reloads
        e.accept()

    def paintEvent(self, _) -> None:  # noqa: N802 (Qt API)
        from PySide6.QtCore import QRect
        from PySide6.QtGui import QPen

        p = QPainter(self)
        p.setRenderHints(QPainter.Antialiasing | QPainter.SmoothPixmapTransform)
        p.drawPixmap(self.rect(), self._bg)
        p.fillRect(self.rect(), QColor(0, 0, 0, 120))
        cx, cy = self.width() // 2, self.height() // 2
        ring = QRect(cx - 22, cy - 46, 44, 44)
        p.setPen(QPen(QColor(255, 255, 255, 50), 4))
        p.drawEllipse(ring)
        p.setPen(QPen(QColor("#A855F7"), 4, Qt.SolidLine, Qt.RoundCap))
        p.drawArc(ring, -self._angle * 16, 110 * 16)
        f = QFont(self.font())
        f.setPointSizeF(14)
        f.setBold(True)
        p.setFont(f)
        p.setPen(QColor("#FFFFFF"))
        p.drawText(QRectF(0, cy + 12, self.width(), 34), Qt.AlignHCenter | Qt.AlignTop, self._text)
        p.end()
