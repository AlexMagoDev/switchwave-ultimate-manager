"""Watch or listen to 30 s of a YouTube video before choosing it (Vídeos tab, "Gerar com IA" audio check).

The piece is fetched by yt-dlp into a temporary folder (YouTube refuses direct streaming to the player) and
played in the app; the folder is removed when the next preview starts or the panel goes away."""

from __future__ import annotations

from ..i18n import tr

import os
import shutil
import tempfile
import threading

from PySide6.QtCore import Qt, QUrl, Signal
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget

from ..media.video_search import preview_clip


class _SaysWhenFull(QLabel):
    """A status line shown only while it has something to say (no empty gap under the buttons)."""

    def setText(self, text: str) -> None:
        super().setText(text)
        self.setVisible(bool(text))


class VolumeControl(QWidget):
    """A speaker button; a click opens a volume bar beside it (0-100 %) that folds away 3 s after the last touch,
    and the mouse wheel over it changes the volume too, like the player's. The level is shared by every preview
    and kept while the program runs."""

    level = 1.0
    changed = Signal(float)

    def __init__(self, parent=None):
        from PySide6.QtCore import QTimer
        from PySide6.QtWidgets import QSlider

        from .design import icon

        super().__init__(parent)
        self._icon = icon
        self.btn = QPushButton()
        self.btn.setFlat(True)
        self.btn.setFixedSize(34, 34)
        self.btn.setAccessibleName(tr("Volume"))
        self.btn.clicked.connect(self._open)
        self.bar = QSlider(Qt.Horizontal)
        self.bar.setRange(0, 100)
        self.bar.setFixedWidth(110)
        self.bar.setAccessibleName(tr("Volume"))
        self.bar.hide()
        self.bar.valueChanged.connect(lambda v: self.set_level(v / 100))
        self._fold = QTimer(self, singleShot=True, interval=3000, timeout=self.bar.hide)
        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(4)
        lay.addWidget(self.btn)
        lay.addWidget(self.bar)
        self._show_level()

    def _open(self) -> None:
        self.bar.setValue(round(VolumeControl.level * 100))
        self.bar.show()
        self._fold.start()

    def set_level(self, v: float) -> None:
        VolumeControl.level = max(0.0, min(1.0, v))
        self._fold.start()
        self._show_level()
        self.changed.emit(VolumeControl.level)

    def _show_level(self) -> None:
        self.btn.setIcon(self._icon("volume-x" if not VolumeControl.level else "volume-2", "#C9C2E0", 18))
        self.btn.setToolTip(tr('Volume: {0}%').format(round(VolumeControl.level * 100)))

    def wheelEvent(self, ev):  # noqa: N802 (Qt API)
        self.set_level(VolumeControl.level + (0.05 if ev.angleDelta().y() > 0 else -0.05))
        self.bar.setValue(round(VolumeControl.level * 100))
        self.bar.show()
        ev.accept()


class _VideoStage(QWidget):
    """The preview's video, with the volume over its bottom left corner: faint, bright under the mouse; a click
    opens the bar, which folds a few seconds after the mouse leaves. Drawn in a graphics scene, so the volume
    really sits over the picture (a QVideoWidget is its own window on Windows and would hide it)."""

    def __init__(self, volume: "VolumeControl", parent=None):
        from PySide6.QtGui import QColor
        from PySide6.QtMultimediaWidgets import QGraphicsVideoItem
        from PySide6.QtWidgets import QFrame, QGraphicsOpacityEffect, QGraphicsScene, QGraphicsView

        super().__init__(parent)
        self.setMinimumHeight(180)
        self.view = QGraphicsView(self)
        self.view.setFrameShape(QFrame.NoFrame)
        self.view.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.view.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.view.setBackgroundBrush(QColor("#000000"))
        self.scene = QGraphicsScene(self.view)
        self.view.setScene(self.scene)
        self.item = QGraphicsVideoItem()
        self.item.setAspectRatioMode(Qt.KeepAspectRatio)
        self.scene.addItem(self.item)
        self.volume = volume
        volume.setParent(self)
        volume.setObjectName("VideoVolume")
        volume.setStyleSheet("#VideoVolume { background: rgba(10, 6, 24, 150); border-radius: 10px; }")
        volume.setAttribute(Qt.WA_StyledBackground)
        self._fx = QGraphicsOpacityEffect(volume)
        self._fx.setOpacity(0.45)  # faint over the picture; bright under the mouse
        volume.setGraphicsEffect(self._fx)
        volume.installEventFilter(self)
        volume.bar.rangeChanged.connect(lambda *_: self._place())
        volume._fold.setInterval(2500)
        volume.show()  # (moving it here hid it)

    def eventFilter(self, obj, ev):  # noqa: N802 (Qt API)
        from PySide6.QtCore import QEvent

        if obj is self.volume:
            if ev.type() == QEvent.Enter:
                self._fx.setOpacity(1.0)
                self.volume._fold.stop()  # open while the mouse is on it
            elif ev.type() == QEvent.Leave:
                self._fx.setOpacity(0.45)
                if self.volume.bar.isVisible():
                    self.volume._fold.start()  # folds a few seconds after the mouse leaves
            elif ev.type() in (QEvent.Show, QEvent.Hide, QEvent.LayoutRequest, QEvent.Resize):
                self._place()
        return False

    def _place(self) -> None:
        v = self.volume
        v.adjustSize()
        v.move(8, self.height() - v.height() - 8)  # bottom left: the bar opens to the right, over the picture
        v.raise_()

    def resizeEvent(self, e) -> None:
        super().resizeEvent(e)
        self.view.setGeometry(self.rect())
        from PySide6.QtCore import QRectF, QSizeF

        self.item.setSize(QSizeF(self.width(), self.height()))
        self.scene.setSceneRect(QRectF(0, 0, self.width(), self.height()))
        self._place()


class YoutubePreview(QWidget):
    _ready = Signal(str, str, str)  # url, file, error
    on_start = None  # set by the window: a preview starting pauses the player in the menu (never two sounds)
    _all: "weakref.WeakSet"

    @staticmethod
    def stop_all() -> None:
        """The player in the menu started: every preview playing stops."""
        for p in list(getattr(YoutubePreview, "_all", ())):
            if p.playing:
                p.stop()
    changed = Signal()  # loading started/ended or playing started/stopped (rows' own play buttons follow it)

    def __init__(self, video: bool = True, parent=None):
        super().__init__(parent)
        import weakref

        if not hasattr(YoutubePreview, "_all"):
            YoutubePreview._all = weakref.WeakSet()
        YoutubePreview._all.add(self)
        self.video = video
        self.url = ""
        self.fetch = preview_clip  # replaced in tests
        self._dir = ""
        self._files: dict[str, str] = {}
        self._flight: set[str] = set()  # pieces being fetched now
        self._want = ""  # the piece the user asked to play (it plays as soon as it arrives)
        self.player = self.out = self.screen = None
        self.place_screen = None  # where the picture goes (Vídeos: in the column that scrolls); none: above the buttons
        self.play_text = "▶ Ver prévia (30 s)" if video else "▶ Ouvir prévia (30 s)"
        self.play_btn = QPushButton(self.play_text)
        self.play_btn.setToolTip(tr("Baixa só um trecho de 30 s em uma pasta temporária e toca aqui no programa"))
        self.play_btn.clicked.connect(self.toggle)
        self.yt_btn = QPushButton(tr("Abrir no YouTube"))
        self.yt_btn.clicked.connect(lambda: self.url and QDesktopServices.openUrl(QUrl(self.url)))
        self.status = _SaysWhenFull("")
        self.status.setObjectName("Muted")
        row = QHBoxLayout()
        row.setContentsMargins(0, 0, 0, 0)
        row.addWidget(self.play_btn)
        row.addWidget(self.yt_btn)
        self.volume = VolumeControl()  # audio: beside the buttons, like the player's; video: over the picture
        self._gain = 1.0  # the piece's own loudness evened out (as the player does): every preview as loud
        self.volume.changed.connect(lambda v: self.out is not None and self.out.setVolume(v * self._gain))
        if not video:
            row.addWidget(self.volume)
        row.addStretch(1)
        self.row = row  # (Vídeos puts "Usar arquivo do PC" here)
        self.status.setWordWrap(True)
        self.lay = QVBoxLayout(self)
        self.lay.setContentsMargins(0, 0, 0, 0)
        self.lay.addLayout(row)
        self.status.hide()  # only while there is something to say: no empty line under the buttons
        self.lay.addWidget(self.status)  # its own line: beside the buttons it went under them in the narrow panel
        self._ready.connect(self._got)
        from PySide6.QtCore import QTimer

        self._spin = QTimer(self)  # a turning wheel on the button while the piece is found and fetched
        self._spin.setInterval(90)
        self._spin_i = 0
        self._spin.timeout.connect(self._spin_step)
        self._tries: dict[str, int] = {}
        self.set_url("")

    _WHEEL = "⠋⠙⠹⠸⠼⠴⠦⠧⠇⠏"

    def _spin_step(self) -> None:
        self._spin_i = (self._spin_i + 1) % len(self._WHEEL)
        self.play_btn.setText(tr('{0}  Carregando a prévia…').format(self._WHEEL[self._spin_i]))

    def _loading(self, on: bool) -> None:
        if on:
            self._spin_step()
            self._spin.start()
        else:
            self._spin.stop()
            self._state()
        self.changed.emit()

    @property
    def loading(self) -> bool:
        return bool(self._want)

    @property
    def playing(self) -> bool:
        return bool(self.player and self.player.isPlaying())

    def set_url(self, url: str) -> None:
        if url != self.url:
            self.stop()
            self.status.setText("")
            if self._want:  # another video chosen while loading: the wheel stops
                self._want = ""
                self._loading(False)
        self.url = url
        self.play_btn.setEnabled(bool(url))
        self.yt_btn.setEnabled(bool(url))
        if url and self.fetch is preview_clip:  # fetched ahead (after a short pause): the click then plays at once
            from PySide6.QtCore import QTimer

            QTimer.singleShot(600, lambda u=url: self.url == u and self._start(u))

    def toggle(self) -> None:
        if self._want:  # already loading: the wheel turns, a second click changes nothing
            return
        if self.player and self.player.isPlaying():
            self.stop()
            return
        if not self.url:
            return
        if self.url in self._files:
            self._play(self._files[self.url])
            return
        self._want = self.url
        self._loading(True)
        self.status.setText(tr("Buscando o trecho no YouTube (alguns segundos)…"))
        self._start(self.url)

    def _start(self, url: str) -> None:
        if url in self._files or url in self._flight:
            return
        self._flight.add(url)
        if not self._dir:
            import atexit

            self._dir = tempfile.mkdtemp(prefix="shum-preview-")
            atexit.register(shutil.rmtree, self._dir, True)
        sub = tempfile.mkdtemp(dir=self._dir)
        video, fetch = self.video, self.fetch

        def work():
            try:
                self._ready.emit(url, fetch(url, sub, video), "")
            except Exception as e:  # network, removed video, missing FFmpeg: shown to the user
                self._ready.emit(url, "", str(e) or type(e).__name__)

        threading.Thread(target=work, daemon=True).start()

    def _got(self, url: str, path: str, err: str) -> None:
        self._flight.discard(url)
        asked = url == self._want == self.url
        if err and asked and self._tries.get(url, 0) < 2:  # YouTube refuses now and then: try again by itself
            self._tries[url] = self._tries.get(url, 0) + 1
            self._start(url)
            return
        if asked:
            self._want = ""
            self._loading(False)
        if err:
            if asked:
                self.status.setText(tr('Prévia indisponível agora ({0}). Tente de novo ou abra no YouTube.').format(err[:100]))
            return
        self._files[url] = path
        while len(self._files) > 6:  # temporary pieces: only the last few stay on disk
            old = next(iter(self._files))
            try:
                shutil.rmtree(os.path.dirname(self._files.pop(old)), True)
            except OSError:
                pass
        if asked:
            self._play(path)

    def _play(self, path: str) -> None:
        from PySide6.QtMultimedia import QAudioOutput, QMediaPlayer

        if self.player is None:
            self.player, self.out = QMediaPlayer(self), QAudioOutput(self)
            self.out.setVolume(VolumeControl.level)
            self.player.setAudioOutput(self.out)
            self.player.playbackStateChanged.connect(self._state)
            if self.video:
                self.screen = _VideoStage(self.volume, self)
                (self.place_screen or (lambda w: self.lay.insertWidget(0, w)))(self.screen)
                self.player.setVideoOutput(self.screen.item)
        if self.screen:
            self.screen.show()
        self.player.setSource(QUrl.fromLocalFile(path))
        from ..core import tools
        from ..media.loudness import loudness, scale

        ff = tools.find_ffmpeg()  # the piece is on disk: measured in a tenth of a second
        self._gain = scale(loudness([path], ff, seconds=10) if ff else None, scale(-9.0))
        self.out.setVolume(VolumeControl.level * self._gain)
        if YoutubePreview.on_start:
            YoutubePreview.on_start()
        self.player.play()
        self.status.setText("")  # the button already says it is playing (it turns into "Parar")

    def _state(self, *_):
        playing = bool(self.player and self.player.isPlaying())
        self.play_btn.setText(tr("■ Parar prévia") if playing else tr(self.play_text))
        self.changed.emit()

    def stop(self) -> None:
        if self.player:
            self.player.stop()
        self.changed.emit()
        if self.screen:
            self.screen.hide()

    def cleanup(self) -> None:
        self.stop()
        if self.player:
            self.player.setSource(QUrl())
        if self._dir:
            shutil.rmtree(self._dir, ignore_errors=True)
            self._dir, self._files = "", {}

    def hideEvent(self, ev):
        self.stop()
        super().hideEvent(ev)
