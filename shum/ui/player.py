"""Small player at the bottom of the side menu: plays a library song's audio tracks together (read-only)."""

from __future__ import annotations

from ..i18n import tr, tr_live

import os
from pathlib import Path

from PySide6.QtCore import QSize, Qt, QTimer, QUrl, Signal
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QPushButton, QSlider, QStyle, QVBoxLayout

from .design import HEART, HEART_ON
from .design import icon, tc

SKIP = {"crowd", "preview"}  # crowd noise and store previews are not the song


def song_tracks(song: dict) -> list[Path]:
    """The audio files of a scanned song that make up the music (all stems are played together)."""
    folder = Path(song.get("folder", ""))
    return [folder / a for a in song.get("audio_files", []) if Path(a).stem.lower() not in SKIP and (folder / a).is_file()]


def clock(ms: int) -> str:
    s = max(0, ms) // 1000
    return f"{s // 60}:{s % 60:02d}"


COVER = 300  # largest cover side; the real side follows the menu width (see _fit_cover)


REPEAT_TIPS = {"off": "Repetir: desligado", "all": "Repetir a lista", "one": "Repetir esta música"}


class ClickSlider(QSlider):
    """A click anywhere on the bar jumps there (and the handle can still be dragged from that point)."""

    def mousePressEvent(self, e) -> None:  # noqa: N802 (Qt API)
        if e.button() == Qt.LeftButton and self.maximum() > self.minimum():
            handle = 12
            if self.orientation() == Qt.Vertical:  # standing (the collapsed menu's volume): the top is 100 %
                y = int(e.position().y()) - handle // 2
                v = QStyle.sliderValueFromPosition(self.minimum(), self.maximum(), y, max(1, self.height() - handle),
                                                   True)
            else:
                x = int(e.position().x()) - handle // 2
                v = QStyle.sliderValueFromPosition(self.minimum(), self.maximum(), x, max(1, self.width() - handle))
            self.setValue(v)
            self.sliderMoved.emit(v)
        super().mousePressEvent(e)


class MiniPlayer(QFrame):
    stopped = Signal()  # stop button, end of the song, or another song replaced it
    started = Signal()  # the sound really began (the loading wait is over)
    paused_changed = Signal(bool)  # True: paused, False: playing again (the open card's button follows it)
    wants = Signal(int)  # index in self.queue of the previous/next song (MainWindow plays it)
    info_requested = Signal()  # click on the cover or the title: the song's card
    fav_clicked = Signal()  # the heart beside the cover
    _level = Signal(int, float)  # (which start, volume factor): the track's loudness, measured in the background

    def __init__(self, theme: str):
        super().__init__()
        self.setObjectName("Card")
        self.theme = theme
        self.players: list = []
        self.outputs: list = []
        self.queue: list[dict] = []  # the library list the song was started from ([] for previews)
        self.index = -1
        self.shuffle = False
        self.repeat = "off"
        self.title = QLabel("")
        self.title.setObjectName("Muted")
        self.title.setWordWrap(True)
        self.title.setAlignment(Qt.AlignCenter)
        self.title.setMaximumHeight(40)  # two lines at most
        self.cover = QLabel()
        self.cover.setFixedSize(72, 72)
        self.cover.setAlignment(Qt.AlignCenter)
        self._pix: QPixmap | None = None
        self.cover.setStyleSheet(f"background: {tc(theme, 'surface2')}; border-radius: 10px;")
        self.cover.setAccessibleName(tr("Capa da música tocando"))
        p, p2, txt, mut = tc(theme, "primary"), tc(theme, "violet"), tc(theme, "text"), tc(theme, "text2")
        from .widgets import CircleButton, close_button

        self.play_btn = CircleButton(46, border=p2, hover_border=txt, ring=2, grad=(p2, p))  # smooth edge
        self.play_btn.setObjectName("PlayRound")
        self.play_btn.setIconSize(QSize(20, 20))
        self.play_btn.clicked.connect(self.toggle)

        def flat(name: str, tip: str, slot) -> QPushButton:
            b = CircleButton(32, hover=tc(theme, "surface2"))
            b.setObjectName("PlayerBtn")
            b.setIcon(icon(name, mut, 18))
            b.setIconSize(QSize(18, 18))
            b.setToolTip(tr_live(tip))
            b.setAccessibleName(tr_live(tip))
            b.clicked.connect(slot)
            return b

        self.shuffle_btn = flat("shuffle", "Ordem aleatória", self._toggle_shuffle)
        self.prev_btn = flat("skip-back", "Música anterior", self.prev_song)
        self.next_btn = flat("skip-forward", "Próxima música", self.next_song)
        self.repeat_btn = flat("repeat", REPEAT_TIPS["off"], self._cycle_repeat)
        self.seek = ClickSlider(Qt.Horizontal)
        self.seek.setAccessibleName(tr("Posição da música"))
        self.seek.setCursor(Qt.PointingHandCursor)
        self.seek.setStyleSheet(
            f"QSlider::groove:horizontal {{ height: 5px; background: {tc(theme, 'surface2')}; border-radius: 2px; }}"
            f"QSlider::sub-page:horizontal {{ border-radius: 2px; background: qlineargradient(x1:0, y1:0, x2:1, y2:0,"
            f" stop:0 {p}, stop:1 {p2}); }}"
            f"QSlider::handle:horizontal {{ width: 12px; height: 12px; margin: -4px 0; border-radius: 6px;"
            f" background: {tc(theme, 'wave')}; }}")
        self.seek.sliderMoved.connect(self._seek)
        self.time = QLabel("0:00 / 0:00")
        self.time.setObjectName("Muted")
        self.time.setAlignment(Qt.AlignRight)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(8, 6, 8, 8)
        lay.setSpacing(4)
        # big cover on top, then title, seek bar, the time under it on the right, and the controls row
        self.close_btn = close_button(26, tr("Fechar o player (para a música)"))  # the program's one ×
        self.close_btn.clicked.connect(self.stop)
        self.fav_btn = flat("heart", "Favoritar", self._fav_click)  # beside the cover's top-left corner
        self.fav_btn.setFixedSize(26, 26)  # the same size as the × on the other side
        self.fav_btn.setIconSize(QSize(18, 18))
        self._fav_on = False
        head = QHBoxLayout()
        head.setSpacing(4)
        head.addWidget(self.fav_btn, 0, Qt.AlignTop)  # both on the cover's top line, same distance from it
        head.addWidget(self.cover, 1, Qt.AlignHCenter | Qt.AlignTop)
        head.addWidget(self.close_btn, 0, Qt.AlignTop)
        lay.addLayout(head)
        lay.addWidget(self.title)
        self.current: dict = {}
        for w in (self.cover, self.title):
            w.setCursor(Qt.PointingHandCursor)
            w.setToolTip(tr("Ver as informações da música" if w is self.title else
                         "Clique para ver a capa grande"))
            w.installEventFilter(self)
        lay.addWidget(self.seek)
        # volume: a button left of the time; a click opens a slider (0-100 %), the wheel over it changes it too
        self.volume = 1.0
        self._muted_at = 0.0
        self.vol_btn = flat("volume-2", "Volume", self._open_volume)
        self.vol_btn.setFixedSize(26, 26)
        self.vol_btn.installEventFilter(self)
        # a click turns the time line into the volume bar, inside the player; it folds back 3 s after the last touch
        self.vol_bar = ClickSlider(Qt.Horizontal)
        self.vol_bar.setRange(0, 100)
        self.vol_bar.setValue(100)
        self.vol_bar.setAccessibleName(tr("Volume"))
        self.vol_bar.setStyleSheet(self.seek.styleSheet())
        self.vol_bar.valueChanged.connect(lambda v: self.set_volume(v / 100, from_bar=True))
        self.vol_bar.sliderReleased.connect(lambda: self._vol_fold.start(700))  # set: the bar goes soon after
        self.vol_bar.hide()
        from PySide6.QtCore import QTimer

        self._vol_fold = QTimer(self, singleShot=True, interval=3000, timeout=self._fold_volume)
        trow = QHBoxLayout()
        self._trow = trow
        trow.setContentsMargins(0, 0, 0, 0)
        trow.addWidget(self.vol_btn)
        trow.addWidget(self.vol_bar, 1)
        trow.addWidget(self.time, 1)
        lay.addLayout(trow)
        row = QHBoxLayout()
        row.setSpacing(2)
        for i, b in enumerate((self.shuffle_btn, self.prev_btn, self.play_btn, self.next_btn, self.repeat_btn)):
            if i:
                row.addStretch(1)
            row.addWidget(b, 0, Qt.AlignVCenter)
        lay.addLayout(row)
        self._set_icon(False)
        self._update_nav()
        self.hide()

    def set_fav(self, on: bool, enabled: bool = True) -> None:
        self._fav_on = on
        self.fav_btn.setEnabled(enabled)
        self._fav_on = on
        self.fav_btn.setIcon(icon("heart-filled" if on else "heart", HEART_ON if on else HEART, 24))  # the same pink as the cards, every theme
        self.fav_btn.setToolTip(tr("Tirar das favoritas" if on else
                                "Favoritar (músicas fora da biblioteca vão para Biblioteca › Favoritos não instalados)"))

    def _fav_click(self) -> None:
        from .widgets import pulse

        pulse(self.fav_btn, burst=not getattr(self, "_fav_on", False))
        self.fav_clicked.emit()

    def _open_volume(self) -> None:
        if getattr(self, "_compact_nav", False):  # the narrow strip: a standing bar beside the button
            self._volume_popup()
            return
        if not self.vol_bar.isVisible():  # first click: the bar (the time hides meanwhile)
            self.time.hide()
            self.vol_bar.show()
        else:  # the bar is open: the icon is the mute switch
            self._toggle_mute()
        self._vol_fold.start(2000)  # untouched: closes by itself in 2 s

    def _volume_popup(self) -> None:
        """Collapsed menu: a small standing volume bar opens right of the button (a click outside closes it)."""
        from PySide6.QtCore import QPoint
        from PySide6.QtWidgets import QFrame, QVBoxLayout

        pop = getattr(self, "_vol_pop", None)
        if pop is None:
            pop = self._vol_pop = QFrame(self, Qt.Popup | Qt.FramelessWindowHint)
            pop.setObjectName("VolPop")
            pop.setStyleSheet(f"#VolPop {{ background: {tc(self.theme, 'surface')}; border: 1px solid "
                              f"{tc(self.theme, 'border')}; border-radius: 10px; }}")
            pl = QVBoxLayout(pop)
            pl.setContentsMargins(8, 10, 8, 10)
            bar = self._vol_pop_bar = ClickSlider(Qt.Vertical)
            bar.setRange(0, 100)
            bar.setFixedHeight(120)
            bar.setAccessibleName(tr("Volume"))
            bar.valueChanged.connect(lambda v: self.set_volume(v / 100))
            pl.addWidget(bar, 0, Qt.AlignHCenter)
        self._vol_pop_bar.blockSignals(True)
        self._vol_pop_bar.setValue(round(self.volume * 100))
        self._vol_pop_bar.blockSignals(False)
        pop.adjustSize()
        at = self.vol_btn.mapToGlobal(QPoint(self.vol_btn.width() + 10, (self.vol_btn.height() - pop.height()) // 2))
        pop.move(at)
        pop.show()

    def _fold_volume(self) -> None:
        if self.vol_bar.isSliderDown():
            self._vol_fold.start()
            return
        self.vol_bar.hide()
        self.time.setVisible(not getattr(self, "_compact_nav", False))  # never over the play button in the strip

    def _toggle_mute(self) -> None:
        if self.volume:
            self._muted_at, v = self.volume, 0.0
        else:
            v = self._muted_at or 1.0
        self.set_volume(v)

    def set_volume(self, v: float, from_bar: bool = False) -> None:
        """0..1 for every track playing (the stems keep their own balance)."""
        self.volume = max(0.0, min(1.0, v))
        if not from_bar:
            self.vol_bar.blockSignals(True)
            self.vol_bar.setValue(round(self.volume * 100))
            self.vol_bar.blockSignals(False)
        if self.vol_bar.isVisible():
            self._vol_fold.start(700 if from_bar else 2000)  # a click or the wheel on the bar: it folds right after
        for out in self.outputs:
            out.setVolume(getattr(out, "_base", 1.0) * self.volume)
        self.vol_btn.setIcon(icon("volume-x" if not self.volume else "volume-2", tc(self.theme, "text2"), 18))
        self.vol_btn.setToolTip(tr('Volume: {0}%').format(round(self.volume * 100)))

    def eventFilter(self, obj, ev):
        from PySide6.QtCore import QEvent

        if obj is getattr(self, "vol_btn", None) and ev.type() == QEvent.Wheel:  # the wheel: 5 % a step
            self.set_volume(self.volume + (0.05 if ev.angleDelta().y() > 0 else -0.05))
            return True

        if obj is self.cover and ev.type() == QEvent.MouseButtonRelease and self._pix is not None:
            self.open_cover()  # one click: the cover big, over the blurred window (like the song card)
            return True
        if obj in (self.cover, self.title) and ev.type() == QEvent.MouseButtonRelease and self.players:
            self.info_requested.emit()
            return True
        return super().eventFilter(obj, ev)

    def open_cover(self):
        from .cover_view import CoverView

        if self._pix is None or self._pix.isNull():
            return None
        name = self.current.get("name") or self.current.get("folder_name", "")
        artist = self.current.get("artist", "")
        if not name:  # a streamed preview: "Prévia · Título — Artista"
            text = self.title.toolTip().split("·", 1)[-1].strip()
            name, _, artist = text.partition(" — ")
        return CoverView(self.window(), self._pix, name.strip(), artist.strip(), self.current.get("cover", ""))

    def set_compact(self, on: bool) -> None:
        """Collapsed side menu: only the play button stays."""
        self._compact_nav = on
        if on:
            self.vol_bar.hide()  # the volume needs the open menu: only the play button stays in the strip
        for w in (self.title, self.seek, self.time, self.cover, self.shuffle_btn, self.prev_btn, self.next_btn,
                  self.repeat_btn, self.close_btn, self.fav_btn):
            w.setVisible(not on)
        self.vol_btn.show()  # the strip too: right above the play button (a click opens a standing bar beside it)
        self._trow.setAlignment(self.vol_btn, Qt.AlignHCenter if on else Qt.AlignLeft)
        self.layout().setContentsMargins(*((2, 6, 2, 6) if on else (8, 6, 8, 8)))  # the play button fits whole

    def _set_icon(self, playing: bool) -> None:
        tip = "Pausar" if playing else "Tocar"
        self.play_btn.setIcon(icon("pause" if playing else "play", "#FFFFFF", 20))
        self.play_btn.setAccessibleName(tip)

    def set_cover(self, pix: QPixmap | None) -> None:
        if pix is not None and not pix.isNull():
            self._pix = pix
            self.cover.clear()
            self.fit_cover()

    def cover_side(self) -> int:
        """As wide as the menu allows, but only with the height the menu items leave free (they never squeeze).
        In a short window the menu's logo steps aside while a song plays, so the cover stays big."""
        side = min(COVER, self.width() - 84)  # room for the ♥ and the × beside the cover
        nav = self.parentWidget()
        if nav is None or nav.layout() is None:
            return side
        rows = [b.geometry().bottom() for b in getattr(nav, "buttons", {}).values() if b.isVisibleTo(nav)]
        if rows:  # what is left under the last row (the rows never move), minus the player's other lines
            ver = getattr(nav, "version", None)
            low = nav.height() - nav.layout().contentsMargins().bottom() - (ver.height() + 4 if ver is not None else 0)
            space = low - max(rows) - 8 - (self.full_height(nav.width()) - max(48, min(COVER, nav.width() - 108)))
        else:
            needed = nav.layout().minimumSize().height() - self.cover.height()  # the menu without the cover
            space = nav.height() - needed - 8
        logo = getattr(nav, "logo", None)
        if logo is not None and getattr(self, "_hid_logo", False):  # the logo always stays:
            logo.show()                                             # the cover gets smaller instead
            self._hid_logo = False
        side = min(side, space)  # as big as the room left; a really short window: no cover, the rows never move
        self.cover.setVisible(side >= 48 and not getattr(self, "_compact_nav", False))  # too short: no cover
        return max(48, side)

    def full_side(self) -> int:
        return min(COVER, self.width() - 84)

    def full_height(self, menu_w: int) -> int:
        """Its height open in a menu `menu_w` wide (cover, title, bar, time and buttons), also while it is only
        the play button in the strip."""
        lay = self.layout()
        m = lay.contentsMargins()
        side = max(48, min(COVER, menu_w - 24 - 84))
        title = 2 * self.title.fontMetrics().lineSpacing() + 4
        rows = side + title + self.seek.sizeHint().height() + 26 + self.play_btn.sizeHint().height()
        return rows + m.top() + m.bottom() + 4 * lay.spacing() + 16

    def _give_logo_back(self) -> None:
        if getattr(self, "_hid_logo", False) and self.parentWidget() is not None:
            self.parentWidget().logo.show()
            self._hid_logo = False

    def fit_cover(self) -> None:
        side = self.cover_side()
        if side == self.cover.width() and (self._pix is None) == (self.cover.pixmap().isNull()):
            return
        self.cover.setFixedSize(side, side)
        if self._pix is not None:
            from .song_cell import rounded

            self.cover.setPixmap(rounded(self._pix, side, 12))

    def resizeEvent(self, ev):
        super().resizeEvent(ev)
        self.fit_cover()
        if self.title.toolTip() and self.title.isVisible():  # the "…" measured again for the new width
            self._show_title(self.title.toolTip())

    def showEvent(self, ev):
        super().showEvent(ev)
        self._nav_density()
        self.fit_cover()

    def hideEvent(self, ev):
        super().hideEvent(ev)
        self._nav_density()

    def _nav_density(self) -> None:
        """The side menu measures itself once, after the player settles (several shows/hides in a row: one)."""
        if getattr(self, "_density_due", False):
            return
        self._density_due = True

        def run():
            self._density_due = False
            nav = self.parentWidget()
            if nav is not None and hasattr(nav, "update_density"):
                nav.update_density()

        QTimer.singleShot(0, run)

    def _state(self, st) -> None:
        from PySide6.QtMultimedia import QMediaPlayer

        self._set_icon(st == QMediaPlayer.PlayingState)
        if st in (QMediaPlayer.PlayingState, QMediaPlayer.PausedState):
            self.paused_changed.emit(st == QMediaPlayer.PausedState)
        if st == QMediaPlayer.PlayingState:
            self.started.emit()

    def _status(self, st) -> None:
        from PySide6.QtMultimedia import QMediaPlayer

        if st == QMediaPlayer.EndOfMedia:
            if self.repeat == "one":
                self._seek(0)
                for p in self.players:
                    p.play()
            elif not self.next_song(at_end=True):
                self.stop()

    # ------------------------------------------------------------ list (previous / next / shuffle / repeat)

    def set_queue(self, songs: list[dict], current: dict) -> None:
        """The list a library song was started from; previous/next walk it. [] turns the buttons off."""
        self.queue = list(songs)
        self.index = next((i for i, s in enumerate(self.queue) if s.get("folder") == current.get("folder")), -1)
        if self.index < 0:
            self.queue, self.index = [], -1
        self._update_nav()

    def _update_nav(self) -> None:
        has = len(self.queue) > 1
        for b in (self.prev_btn, self.next_btn, self.shuffle_btn):
            b.setEnabled(has)
        hint = "" if has else tr(" (toque uma música da biblioteca para usar a lista)")
        self.prev_btn.setToolTip(tr("Música anterior") + hint)
        self.next_btn.setToolTip(tr("Próxima música") + hint)

    def _toggle_shuffle(self) -> None:
        self.shuffle = not self.shuffle
        on = tc(self.theme, "wave") if self.shuffle else tc(self.theme, "text2")
        self.shuffle_btn.setIcon(icon("shuffle", on, 18))
        self.shuffle_btn.setToolTip(tr("Ordem aleatória: ligada" if self.shuffle else "Ordem aleatória"))

    def _cycle_repeat(self) -> None:
        self.repeat = {"off": "all", "all": "one", "one": "off"}[self.repeat]
        col = tc(self.theme, "text2") if self.repeat == "off" else tc(self.theme, "wave")
        self.repeat_btn.setIcon(icon("repeat-1" if self.repeat == "one" else "repeat", col, 18))
        self.repeat_btn.setToolTip(REPEAT_TIPS[self.repeat])

    def next_song(self, at_end: bool = False) -> bool:
        if len(self.queue) < 2:
            return False
        if self.shuffle:
            import random

            i = random.choice([k for k in range(len(self.queue)) if k != self.index])
        else:
            i = self.index + 1
            if i >= len(self.queue):
                if at_end and self.repeat != "all":
                    return False
                i = 0
        self.index = i
        self.wants.emit(i)
        return True

    def prev_song(self) -> None:
        if self.players and self.players[0].position() > 3000:  # like any player: first back to the start
            self._seek(0)
            return
        if len(self.queue) < 2:
            return
        self.index = (self.index - 1) % len(self.queue)
        self.wants.emit(self.index)

    def play_song(self, song: dict) -> str:
        """Starts the song; returns an error message in Portuguese, or "" when it plays."""
        from PySide6.QtMultimedia import QAudioOutput, QMediaPlayer

        tracks = song_tracks(song)
        if not tracks:
            return tr("Esta música não tem arquivo de áudio para tocar.")
        self.stop(swap=True)  # the next song replaces it: the player stays open
        most = 1.0 / max(1, len(tracks)) ** 0.5  # many stems summed would clip
        for t in tracks:
            out = QAudioOutput(self)
            out._base = most
            p = QMediaPlayer(self)
            p.setAudioOutput(out)
            p.setSource(QUrl.fromLocalFile(str(t)))
            self.players.append(p)
            self.outputs.append(out)
        main = self.players[0]
        main.durationChanged.connect(lambda d: self.seek.setRange(0, max(p.duration() for p in self.players)))
        main.positionChanged.connect(self._moved)
        main.playbackStateChanged.connect(self._state)
        main.mediaStatusChanged.connect(self._status)
        name = song.get("name") or song.get("folder_name", "")
        artist = song.get("artist", "")
        self._show_title(f"{name} — {artist}" if artist else name)
        self.show()
        self._even_out([str(t) for t in tracks], most)  # starts it, at its loudness
        return ""

    def _even_out(self, sources: list[str], most: float) -> None:
        """Every track at about the same loudness: measured in the background (once per track, a fraction of a
        second), then it starts already at its volume (never silent first: the sound came seconds late). A turning
        ring on the play button until the sound really plays."""
        import threading

        from ..core import tools
        from ..media.loudness import known, loudness, scale

        self._start_no = getattr(self, "_start_no", 0) + 1
        no = self._start_no
        if not getattr(self, "_level_wired", False):
            self._level.connect(self._set_level)
            self._level_wired = True
        self._waiting(True)
        # an online preview: 10 s are enough (the first link of a session took 2 s for 30 s) and a bit more patience;
        # no answer in time: a preview's usual loudness (they are all loud), never the full volume
        online = any(s.startswith(("http:", "https:")) for s in sources)
        guess = scale(-9.0, most) if online else most
        secs = 10 if online else 15
        had = known(sources, secs)
        if had is not None:  # measured before (most charts: the library is measured in the background): at once
            self._set_level(no, scale(had, guess))
            return
        QTimer.singleShot(2500 if online else 1200, lambda: self._set_level(no, guess))

        def work():
            ff = tools.find_ffmpeg()
            got = loudness(sources, ff, seconds=secs) if ff else None
            self._level.emit(no, scale(got, guess))
        threading.Thread(target=work, daemon=True).start()

    def _set_level(self, no: int, factor: float) -> None:
        if no != getattr(self, "_start_no", 0) or getattr(self, "_level_set", 0) == no:
            return  # an older track's answer, or already set
        self._level_set = no
        for out in self.outputs:
            if factor >= 0:
                out._base = factor
            out.setVolume(out._base * self.volume)
        for p in self.players:
            p.play()

    def _waiting(self, on: bool) -> None:
        """The turning ring over the play button: from the click until the time really moves."""
        ring = getattr(self, "_ring", None)
        if ring is None:
            from .widgets import Spinner

            ring = self._ring = Spinner("#FFFFFF", 28, self.play_btn)
            ring.setAttribute(Qt.WA_TransparentForMouseEvents)  # the button under it still takes the click
        ring.move((self.play_btn.width() - ring.width()) // 2, (self.play_btn.height() - ring.height()) // 2)
        ring.set_running(on)
        self.play_btn.setIconSize(QSize(0, 0) if on else QSize(20, 20))  # the ring alone while it waits

    def _show_title(self, text: str) -> None:
        """Two lines at most: a long name ends in "…" instead of being cut in half (the whole name is the tip)."""
        self.title.setToolTip(text)
        fm = self.title.fontMetrics()
        w = max(120, self.title.width() - 4)
        two = 2 * fm.lineSpacing()
        self.title.setMaximumHeight(two + 4)  # two lines of this font at this screen size, whatever the scale
        from PySide6.QtCore import QRect

        room = w * 2
        shown = text
        while room > 40:  # measured as the label wraps it: shorter until it fits in two lines
            shown = fm.elidedText(text, Qt.ElideRight, room)
            if fm.boundingRect(QRect(0, 0, w, 10 * two), Qt.TextWordWrap | Qt.AlignHCenter, shown).height() <= two:
                break
            room -= fm.averageCharWidth() * 2
        self.title.setText(shown)

    def play_url(self, url: str, title: str) -> None:
        """A streamed preview (nothing is saved)."""
        from PySide6.QtMultimedia import QAudioOutput, QMediaPlayer

        self.stop(swap=True)  # the next song replaces it: the player stays open
        out = QAudioOutput(self)
        out._base = 1.0
        p = QMediaPlayer(self)
        p.setAudioOutput(out)
        p.setSource(QUrl.fromLocalFile(url) if os.path.isfile(url) else QUrl(url))  # a YouTube clip is a file
        self.players, self.outputs = [p], [out]
        p.durationChanged.connect(lambda d: self.seek.setRange(0, d))
        p.positionChanged.connect(self._moved)
        p.playbackStateChanged.connect(self._state)
        p.mediaStatusChanged.connect(self._status)  # the list (set by whoever asked) stays: next/previous work
        self._show_title(tr('Prévia · {0}').format(title))
        self.show()
        self._even_out([url], 1.0)  # starts it, at its loudness

    def toggle(self) -> None:
        if not self.players:
            return
        from PySide6.QtMultimedia import QMediaPlayer

        playing = self.players[0].playbackState() == QMediaPlayer.PlayingState
        for p in self.players:
            p.pause() if playing else p.play()

    def stop(self, swap: bool = False) -> None:
        """swap: another song starts right away, so the player is not hidden and shown again (each time the side
        menu had to measure and restyle itself: on slower PCs a list of previews froze the window)."""
        was = bool(self.players)
        for p in self.players:
            p.stop()
            p.setSource(QUrl())  # lets go of the file now (deleteLater alone kept it open: Excluir chart failed)
            p.deleteLater()
        for o in self.outputs:
            o.deleteLater()
        self.players, self.outputs = [], []
        if getattr(self, "_ring", None) is not None:
            self._waiting(False)
        self._set_icon(False)
        self.cover.clear()  # the next song brings its own cover (never the last one's)
        self._pix = None
        if not swap:
            self._give_logo_back()
            self.hide()
        if was:
            self.stopped.emit()

    def _seek(self, ms: int) -> None:
        for p in self.players:
            p.setPosition(ms)

    def _moved(self, ms: int) -> None:
        if ms > 0 and getattr(self, "_ring", None) is not None and self._ring.isVisible():
            self._waiting(False)  # the sound really plays now
        if not self.seek.isSliderDown():
            self.seek.setValue(ms)
        total = self.seek.maximum()
        self.time.setText(f"{clock(ms)} / {clock(total)}" if total > 0 else clock(ms))
        for p in self.players[1:]:  # keep the stems together
            if abs(p.position() - ms) > 120:
                p.setPosition(ms)
