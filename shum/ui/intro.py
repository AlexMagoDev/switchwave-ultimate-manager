"""Opening animation: the SwitchWave pick rises from the bottom, spins once (360°) and the program opens, with a
short guitar lick (shum/assets/sounds/intro.wav, composed for this program by packaging/make_intro_sound.py)."""

from __future__ import annotations

from PySide6.QtCore import QElapsedTimer, QEventLoop, QRectF, Qt, QTimer, QUrl
from PySide6.QtGui import QGuiApplication, QPainter, QPixmap, QTransform
from PySide6.QtWidgets import QWidget

INTRO_VOLUME = 0.22  # the opening lick, gentle (0.6 was too loud)

from .design import asset

RISE, SPIN, HOLD = 600, 900, 150  # ms
SIZE = 220


class Intro(QWidget):
    def __init__(self):
        super().__init__(None, Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowStaysOnTopHint
                         | Qt.WindowType.Tool)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.pick = QPixmap(asset("img", "icon.png")).scaled(SIZE, SIZE, Qt.AspectRatioMode.KeepAspectRatio,
                                                               Qt.TransformationMode.SmoothTransformation)
        self.resize(SIZE + 40, SIZE * 2)
        screen = QGuiApplication.primaryScreen().availableGeometry()
        self.move(screen.center() - self.rect().center())
        self.clock = QElapsedTimer()
        self.timer = QTimer(self, interval=16, timeout=self.update)

    def play(self, sound: bool = True) -> None:
        """Shows the animation and returns when it ends (about 1.6 s); the lick keeps playing after."""
        if sound:
            try:
                from PySide6.QtMultimedia import QSoundEffect

                self._sound = QSoundEffect(QGuiApplication.instance())  # outlives this widget
                self._sound.setSource(QUrl.fromLocalFile(asset("sounds", "intro.wav")))
                self._sound.setVolume(INTRO_VOLUME)
                self._sound.play()
            except Exception:
                pass  # no audio device: the animation alone
        self.show()
        self.clock.start()
        self.timer.start()
        loop = QEventLoop()
        QTimer.singleShot(RISE + SPIN + HOLD, loop.quit)
        loop.exec()
        self.timer.stop()

    def paintEvent(self, _event) -> None:
        t = self.clock.elapsed() if self.clock.isValid() else 0
        rise = min(1.0, t / RISE)
        ease = 1 - (1 - rise) ** 3  # fast start, soft stop
        spin = max(0.0, min(1.0, (t - RISE) / SPIN))
        angle = 360 * (spin * spin * (3 - 2 * spin))  # smooth start and stop
        y = self.height() / 2 + (1 - ease) * self.height() / 2
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        p.setOpacity(ease)
        p.translate(self.width() / 2, y)
        p.setTransform(QTransform().rotate(angle, Qt.Axis.YAxis), True)  # turns like a coin flipped in the air
        p.drawPixmap(-self.pick.width() // 2, -self.pick.height() // 2, self.pick)
        p.end()





class Outro(QWidget):
    """Closing animation: the page drains into the SwitchWave pick like water down a plughole (the bottom first,
    narrowing and swirling into it), then the pick fades while the closing lick (outro.wav) plays to its end: the
    program only quits after the last note."""

    PICK_IN, DRAIN = 200, 800  # ms: the pick appears, then the page drains into it (quick: the user is leaving)

    def __init__(self, shot: QPixmap, geometry):
        super().__init__(None, Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowStaysOnTopHint
                         | Qt.WindowType.Tool)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.shot = shot
        self.setGeometry(geometry)
        self.pick = QPixmap(asset("img", "icon.png")).scaled(SIZE, SIZE, Qt.AspectRatioMode.KeepAspectRatio,
                                                               Qt.TransformationMode.SmoothTransformation)
        self.total = self.DRAIN + 500  # the lick's start plays; the program does not wait for its last note
        self.clock = QElapsedTimer()
        self.timer = QTimer(self, interval=16, timeout=self.update)

    def play(self, sound: bool = True) -> None:
        if sound:
            try:
                from PySide6.QtMultimedia import QSoundEffect

                self._sound = QSoundEffect(QGuiApplication.instance())
                self._sound.setSource(QUrl.fromLocalFile(asset("sounds", "outro.wav")))
                self._sound.setVolume(INTRO_VOLUME)
                self._sound.play()
            except Exception:
                pass
        self.show()
        self.clock.start()
        self.timer.start()
        loop = QEventLoop()
        QTimer.singleShot(self.total, loop.quit)
        loop.exec()
        self.timer.stop()
        self.hide()

    def paintEvent(self, _event) -> None:
        import math

        t = self.clock.elapsed() if self.clock.isValid() else 0
        snd = getattr(self, "_sound", None)
        if snd is not None and t > self.DRAIN:  # the lick fades out with the pick instead of being cut
            snd.setVolume(INTRO_VOLUME * max(0.0, 1 - (t - self.DRAIN) / max(1, self.total - self.DRAIN)))
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        w, h = self.width(), self.height()
        cx, cy = w / 2, h * 0.5  # the plughole: the pick, in the middle of the window
        a = max(0.0, min(1.0, t / self.DRAIN))
        dpr = self.shot.devicePixelRatio()
        band = 6  # the page in thin rows: each one narrows toward the pick and slides into it
        for y0 in range(0, h, band):
            v = y0 / h  # 0 top, 1 bottom: the bottom goes first
            q = max(0.0, min(1.0, a * 1.7 - (1 - v) * 0.7))
            if q >= 1.0:
                continue
            e = q * q * (3 - 2 * q)
            rw = w * (1 - e)
            yy = y0 + (cy - y0) * e
            swirl = math.sin(e * math.pi * 1.5 + v * 6) * 26 * e  # a little turn, as water around a drain
            p.setOpacity(1 - e * 0.6)
            p.drawPixmap(QRectF(cx - rw / 2 + swirl, yy, rw, band * (1 - e * 0.85) + 0.6), self.shot,
                         QRectF(0, y0 * dpr, w * dpr, band * dpr))
        k = min(1.0, t / self.PICK_IN)  # the pick: in, takes the page (a gulp), then fades with the last note
        gulp = 1 + 0.12 * math.sin(min(1.0, a) * math.pi)
        tail = max(0.0, (t - self.DRAIN) / max(1, self.total - self.DRAIN - 150))
        p.setOpacity(min(1.0, k) * (1 - min(1.0, tail)))
        p.translate(cx, cy)
        s = (0.35 + 0.65 * (k * k * (3 - 2 * k))) * gulp * (1 - 0.35 * min(1.0, tail))
        p.scale(s * 0.62, s * 0.62)
        p.rotate(-a * 360)  # one whole turn: the pick ends the right way up
        p.drawPixmap(-self.pick.width() // 2, -self.pick.height() // 2, self.pick)
        p.end()
