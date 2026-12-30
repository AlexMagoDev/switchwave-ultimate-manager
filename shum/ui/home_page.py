"""Início: welcome over the hero art, four quick actions and a preview of the real library."""

from __future__ import annotations

from ..i18n import tr, tr_live

import os

from PySide6.QtCore import QObject, QPointF, QRectF, QRunnable, QSize, Qt, QThreadPool, QTimer, Signal
from PySide6.QtGui import QColor, QImage, QLinearGradient, QPainter, QPainterPath, QPen, QPixmap
from PySide6.QtWidgets import (
    QApplication, QButtonGroup, QFrame, QGridLayout, QHBoxLayout, QLabel, QPushButton, QScrollArea, QSizePolicy, QVBoxLayout,
    QWidget,
)

from .design import icon, icon_pixmap, tc

GROUPS = [("all", "Todas"), ("anime", "Anime"), ("rock", "Rock"), ("pop", "Pop"), ("other", "Outros")]
GROUP_TIPS = {
    "anime": "Gênero do song.ini com “anime”, J-Rock, J-Pop ou outro gênero japonês (J-…), ou álbum com “anime”",
    "rock": "Gênero do song.ini com rock, metal, punk, grunge ou hardcore",
    "pop": "Gênero do song.ini com pop (exceto J-Pop, que conta como Anime)",
    "other": "Os demais gêneros e as músicas sem gênero no song.ini",
}
_ROCK = ("rock", "metal", "punk", "grunge", "hardcore", "emo")


def genre_group(song: dict) -> str:
    """Real metadata only (what is written in song.ini)."""
    from ..library.anime import looks_anime

    g = (song.get("genre") or "").strip().lower()
    if looks_anime(song):
        return "anime"
    if any(k in g for k in _ROCK):
        return "rock"
    if "pop" in g:
        return "pop"
    return "other"


# ---------------------------------------------------------------- covers: loaded off the UI thread, cached


class _CoverSignals(QObject):
    loaded = Signal(str, QImage)


class _CoverJob(QRunnable):
    def __init__(self, path: str, size: int, sig: _CoverSignals):
        super().__init__()
        self.path, self.size, self.sig = path, size, sig

    def run(self):
        img = QImage(self.path)
        if not img.isNull():
            img = img.scaled(self.size, self.size, Qt.KeepAspectRatioByExpanding, Qt.SmoothTransformation)
        self.sig.loaded.emit(self.path, img)


class CoverCache(QObject):
    """Thumbnails of album art, read in a thread pool; keeps at most `limit` images in memory."""

    ready = Signal(str)

    def __init__(self, size: int = 320, limit: int = 400):
        super().__init__()
        self.size, self.limit = size, limit
        self.images: dict[str, QImage] = {}
        self._pending: set[str] = set()
        self._sig = _CoverSignals()
        self._sig.loaded.connect(self._done)
        self.pool = QThreadPool(self)
        self.pool.setMaxThreadCount(2)

    def get(self, path: str) -> QImage | None:
        if path in self.images:
            return self.images[path]
        if path not in self._pending:
            self._pending.add(path)
            self.pool.start(_CoverJob(path, self.size, self._sig))
        return None

    def _done(self, path: str, img: QImage) -> None:
        self._pending.discard(path)
        if len(self.images) >= self.limit:
            self.images.pop(next(iter(self.images)))
        self.images[path] = img
        self.ready.emit(path)


def cover_path(song: dict) -> str:
    """The song's picture; with none in its folder, the cover drawn by the program (never an empty square)."""
    if song.get("cover_file"):
        return os.path.join(song["folder"], song["cover_file"])
    from .song_cell import stand_in_cover

    return stand_in_cover(song.get("name") or song.get("folder_name", ""))


# ---------------------------------------------------------------- pieces


class QuickCard(QFrame):
    clicked = Signal()

    def __init__(self, theme: str, icon_name: str, tint: str, title: str, text: str, tip: str):
        super().__init__()
        self.setObjectName("QuickCard")
        self.setCursor(Qt.PointingHandCursor)
        self.setFocusPolicy(Qt.StrongFocus)
        self.setToolTip(tip)
        self.setAccessibleName(title)
        self.setAccessibleDescription(text)
        badge = QLabel()
        badge.setFixedSize(44, 44)
        badge.setAlignment(Qt.AlignCenter)
        badge.setStyleSheet(f"background: {tint}; border-radius: 10px;")
        fg = "#FFFFFF"  # a plain music-list icon on green (no brand logo in the program)
        badge.setPixmap(icon_pixmap(icon_name, fg, 22, self.devicePixelRatioF()))
        t = QLabel(title)
        t.setObjectName("QuickTitle")
        d = QLabel(text)
        d.setObjectName("QuickText")
        arrow = QLabel()
        arrow.setPixmap(icon_pixmap("chevron-right", tc(theme, "text2"), 18, self.devicePixelRatioF()))
        col = QVBoxLayout()  # icon beside the words: a big card that is not tall
        col.setSpacing(2)
        col.addWidget(t)
        col.addWidget(d)
        row = QHBoxLayout(self)
        row.setContentsMargins(16, 14, 14, 14)
        row.setSpacing(14)
        row.addWidget(badge, 0, Qt.AlignVCenter)
        row.addLayout(col, 1)
        arrow.hide()  # the whole card is the button: the row stays inside the page on narrow windows
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)

    def mouseReleaseEvent(self, ev):
        if ev.button() == Qt.LeftButton and self.rect().contains(ev.position().toPoint()):
            self.clicked.emit()
        super().mouseReleaseEvent(ev)

    def keyPressEvent(self, ev):
        if ev.key() in (Qt.Key_Return, Qt.Key_Enter, Qt.Key_Space):
            self.clicked.emit()
            return
        super().keyPressEvent(ev)


class CoverView(QWidget):
    """Square album art with rounded corners and a status badge (icon + tooltip text, not colour alone)."""

    def __init__(self, theme: str):
        super().__init__()
        self.theme = theme
        self.image: QImage | None = None
        self.badge = ""  # "ok" | "erro" | ""
        self.hover = False
        self.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Fixed)

    def paintEvent(self, ev):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setRenderHint(QPainter.SmoothPixmapTransform)
        r = QRectF(self.rect())
        path = QPainterPath()
        path.addRoundedRect(r, 10, 10)
        p.setClipPath(path)
        if self.image is not None and not self.image.isNull():
            img = self.image
            s = min(img.width(), img.height())
            src = QRectF((img.width() - s) / 2, (img.height() - s) / 2, s, s)
            p.drawImage(r, img, src)
        else:  # default art in the SwitchWave colours
            g = QLinearGradient(0, 0, r.width(), r.height())
            g.setColorAt(0, QColor(tc(self.theme, "surface2")))
            g.setColorAt(1, QColor(tc(self.theme, "primary")))
            p.fillRect(r, g)
            size = int(r.width() * 0.34)
            pm = icon_pixmap("music", "#E9DDFB", size, self.devicePixelRatioF(), 1.5)
            p.drawPixmap(int((r.width() - size) / 2), int((r.height() - size) / 2), pm)
        if self.hover:
            p.fillRect(r, QColor(255, 255, 255, 18))
        p.setClipping(False)
        if self.badge:
            d = 26
            x, y = r.width() - d - 8, r.height() - d - 8
            col = QColor(tc(self.theme, "success" if self.badge == "ok" else "error"))
            p.setPen(Qt.NoPen)
            p.setBrush(col)
            p.drawEllipse(QRectF(x, y, d, d))
            pm = icon_pixmap("check" if self.badge == "ok" else "circle-alert", "#FFFFFF", 16,
                             self.devicePixelRatioF(), 2.5)
            p.drawPixmap(int(x + 5), int(y + 5), pm)


class SongTile(QFrame):
    clicked = Signal(dict)

    def __init__(self, theme: str):
        super().__init__()
        self.setObjectName("SongTile")
        self.setCursor(Qt.PointingHandCursor)
        self.setFocusPolicy(Qt.StrongFocus)
        self.song: dict = {}
        self.cover = CoverView(theme)
        self.title = QLabel()
        self.title.setObjectName("TileTitle")
        self.sub = QLabel()
        self.sub.setObjectName("TileSub")
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(4)
        lay.addWidget(self.cover)
        lay.addSpacing(6)
        lay.addWidget(self.title)
        lay.addWidget(self.sub)

    def set_song(self, song: dict, width: int, image: QImage | None) -> None:
        self.song = song
        self.setFixedWidth(width)
        self.cover.setFixedSize(width, width)
        self.cover.image = image
        worst = song.get("_worst") or ""
        if not worst:
            sev = [i.get("severity") for i in song.get("issues") or ()]
            worst = "erro" if "erro" in sev else ""
        self.cover.badge = "erro" if worst == "erro" else "ok"
        name = song.get("name") or song.get("folder_name", "")
        artist = song.get("artist") or "Artista desconhecido"
        fm = self.title.fontMetrics()
        self.title.setText(fm.elidedText(name, Qt.ElideRight, width))
        self.sub.setText(self.sub.fontMetrics().elidedText(artist, Qt.ElideRight, width))
        facts = ["O jogo rejeita esta música (veja o diagnóstico)" if self.cover.badge == "erro" else "Pronta para jogar",
                 "com vídeo" if song.get("video_file") else "sem vídeo",
                 "com letra" if song.get("lyric_count") else "sem letra"]
        if song.get("guitar_diffs"):
            facts.append(f"dificuldades {song['guitar_diffs']}")
        orig = song.get("original_name")
        self.setToolTip(f"<b>{name}</b> — {artist}" + (f"<br>{orig}" if orig and orig != name else "") +
                        "<br>" + " · ".join(facts))
        self.setAccessibleName(f"{name}, {artist}. {facts[0]}")
        self.cover.update()

    def enterEvent(self, ev):
        self.cover.hover = True
        self.cover.update()
        super().enterEvent(ev)

    def leaveEvent(self, ev):
        self.cover.hover = False
        self.cover.update()
        super().leaveEvent(ev)

    def mouseReleaseEvent(self, ev):
        if ev.button() == Qt.LeftButton and self.rect().contains(ev.position().toPoint()):
            self.clicked.emit(self.song)
        super().mouseReleaseEvent(ev)

    def keyPressEvent(self, ev):
        if ev.key() in (Qt.Key_Return, Qt.Key_Enter, Qt.Key_Space):
            self.clicked.emit(self.song)
            return
        super().keyPressEvent(ev)


class GreetingTitle(QLabel):
    """ "Bem-vindo, <joke>": the part after the comma in a light purple-to-pink gradient with a soft glow, still
    bright enough to stand out from the art. The text shrinks to fit its width (one line)."""

    def __init__(self, text: str):
        super().__init__(text)
        self.setMinimumHeight(46)
        self.setMouseTracking(True)
        self._sparks: list[list[float]] = []  # x, y, age (0..1), size — small glints that follow the mouse
        self._tick = QTimer(self)
        self._tick.setInterval(33)  # runs only while a glint is alive: nothing costs anything when idle
        self._tick.timeout.connect(self._age)

    def mouseMoveEvent(self, ev):  # noqa: N802 (Qt API)
        import random

        pos = ev.position()
        if len(self._sparks) < 24 and random.random() < 0.6:
            self._sparks.append([pos.x() + random.uniform(-8, 8), pos.y() + random.uniform(-8, 8), 0.0,
                                 random.uniform(3, 6)])
            if not self._tick.isActive():
                self._tick.start()
        super().mouseMoveEvent(ev)

    def _age(self) -> None:
        for sp in self._sparks:
            sp[2] += 0.06
            sp[1] -= 0.4  # they float up a little while fading
        self._sparks = [sp for sp in self._sparks if sp[2] < 1]
        if not self._sparks:
            self._tick.stop()
        self.update()

    def paintEvent(self, _):  # noqa: N802 (Qt API)
        from PySide6.QtGui import QFont, QFontMetricsF

        text = self.text()
        head, sep, tail = text.partition(",")
        head += sep
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setRenderHint(QPainter.TextAntialiasing)
        f = QFont(self.font())
        f.setPixelSize(32)
        f.setWeight(QFont.Bold)
        while f.pixelSize() > 18 and QFontMetricsF(f).horizontalAdvance(text) > self.width() - 4:
            f.setPixelSize(f.pixelSize() - 1)
        p.setFont(f)
        fm = QFontMetricsF(f)
        y = (self.height() + fm.ascent() - fm.descent()) / 2
        light = QApplication.palette().window().color().lightness() > 150  # light theme: dark text, deeper gradient
        p.setPen(QApplication.palette().windowText().color() if light else QColor("#FFFFFF"))
        p.drawText(QPointF(0, y), head)
        if tail:
            x0 = fm.horizontalAdvance(head)
            w = fm.horizontalAdvance(tail)
            path = QPainterPath()
            path.addText(QPointF(x0, y), f, tail)
            for spread, alpha in ((6, 26), (3, 46)):  # the glow: the same letters, wider and faint, under them
                p.setPen(QPen(QColor(196, 120, 255, alpha), spread, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
                p.setBrush(Qt.NoBrush)
                p.drawPath(path)
            g = QLinearGradient(x0, 0, x0 + w, 0)
            g.setColorAt(0, QColor("#6D28D9" if light else "#F3E8FF"))
            g.setColorAt(0.45, QColor("#9333EA" if light else "#D8B4FE"))
            g.setColorAt(1, QColor("#BE185D" if light else "#F9A8D4"))
            p.setPen(Qt.NoPen)
            p.setBrush(g)
            p.drawPath(path)
        for x, yy, age, size in self._sparks:  # four-pointed glints, fading out
            r = size * (1 - age * 0.5)
            c = QColor("#C026D3" if light else "#FFF1FB")
            c.setAlphaF(max(0.0, 1 - age))
            star = QPainterPath()
            star.moveTo(x, yy - r)
            star.quadTo(x, yy, x + r, yy)
            star.quadTo(x, yy, x, yy + r)
            star.quadTo(x, yy, x - r, yy)
            star.quadTo(x, yy, x, yy - r)
            p.setPen(Qt.NoPen)
            p.setBrush(c)
            p.drawPath(star)
        p.end()


# ---------------------------------------------------------------- the page


class HomePage(QScrollArea):
    quick = Signal(str)  # add | spotify | generate | videos
    open_library = Signal()
    song_clicked = Signal(dict)
    choose_library = Signal()
    card_button = Signal()  # the card's notice: use the PC's folder, use the card, or choose a folder
    scan_requested = Signal()
    hero_changed = Signal(int, int)
    playlist_requested = Signal(str, dict)  # genre playlist from Encore, same as in Explorar
    update_requested = Signal(list)  # y where the art ends (page coordinates), scroll offset

    QUICK = [
        ("add", "plus", "primary2", "Adicionar Músicas", "Buscar e baixar",
         "Abre Explorar: busca no Chorus Encore e instala na biblioteca"),
        ("spotify", "list-music", "spotify", "Importar Playlist", "Spotify, Deezer, YouTube",
         "Abre Importar playlist: cole o link de uma playlist, álbum ou vídeo do Spotify, Deezer ou YouTube (sem login)"),
        ("generate", "sparkles", "violet", "Gerar Chart (IA)", "Criar com IA",
         "Abre o Gerador de charts IA"),
        ("videos", "square-play", "wave", "Vídeos", "Baixar e comprimir",
         "Abre a Central de vídeos e compressão"),
    ]

    POSTER = 1.45  # genre covers: height / width

    def __init__(self, theme: str):
        super().__init__()
        self.theme = theme
        self.setWidgetResizable(True)
        self.setFrameShape(QFrame.NoFrame)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.songs: list[dict] = []
        self.recent: list[dict] = []
        self.group = "all"
        self.library_path = ""
        self.covers = CoverCache()
        self.covers.ready.connect(self._cover_ready)
        self.tiles: list[SongTile] = []
        self._cols = 0

        body = QWidget()
        self.setWidget(body)
        self.lay = QVBoxLayout(body)
        self.lay.setContentsMargins(40, 26, 40, 20)
        self.lay.setSpacing(0)

        # hero text (the art itself is painted by the main area, behind this transparent page)
        self.title = GreetingTitle("Bem-vindo!")  # a different greeting at every start (greetings.py)
        self.title.setMaximumWidth(620)  # the art is the star: the guitarist and the sun stay free
        self.lead = QLabel(tr("Gerencie, adicione e personalize suas músicas para o Switch Hero."))
        self.lead.setObjectName("Lead")
        self.lead.setWordWrap(False)  # one line, never a word alone on a second one
        self.callout = QFrame()
        self.callout.setObjectName("Callout")
        self.callout.setMaximumWidth(720)
        self.callout_text = QLabel("")
        self.callout_text.setWordWrap(True)
        self.callout_btn = QPushButton("")
        self.callout_btn.setObjectName("Primary")
        self.callout_btn.clicked.connect(self.card_button)
        cl = QHBoxLayout(self.callout)
        cl.setContentsMargins(16, 12, 12, 12)
        cl.addWidget(self.callout_text, 1)
        cl.addWidget(self.callout_btn)
        self.hero = QWidget()
        hl = QVBoxLayout(self.hero)
        hl.setContentsMargins(0, 6, 0, 12)
        hl.setSpacing(8)
        hl.addWidget(self.title)
        hl.addWidget(self.lead)
        hl.addSpacing(6)
        self.rescan_btn = QPushButton(tr("Reescanear biblioteca"))
        self.rescan_btn.setIcon(icon("refresh-cw", tc(theme, "text"), 16))
        self.rescan_btn.setToolTip(tr("Lê a pasta de novo para achar músicas novas ou alteradas (só leitura)"))
        self.rescan_btn.clicked.connect(self.scan_requested)
        self.rescan_btn.hide()
        # the video quality used by every "Baixar vídeo" in the program (the same choice as in Vídeos)
        self.quality_btn = QPushButton(tr("Vídeo: —"))
        self.quality_btn.setIcon(icon("video", tc(theme, "text"), 18))
        self.quality_btn.setToolTip(tr("Qualidade dos vídeos baixados em qualquer lugar do programa.\n"
                                    "É a mesma escolha da aba Vídeos e Compressão: mudar aqui muda lá."))
        self.quality_btn.hide()
        for b in (self.rescan_btn, self.quality_btn):
            b.setIconSize(QSize(16, 16))
        # the library folder can always be changed from here
        self.folder_btn = QPushButton(tr("Pasta das músicas"))
        self.folder_btn.setIcon(icon("folder-open", tc(theme, "text"), 16))
        self.folder_btn.setToolTip(tr("Mudar a pasta onde as músicas ficam (a biblioteca é lida de novo, só leitura)"))
        self.folder_btn.clicked.connect(self.choose_library)
        self.folder_btn.setIconSize(QSize(16, 16))
        tools_row = QHBoxLayout()  # the library's tools, right under the greeting, at the top
        tools_row.setSpacing(8)
        tools_row.addWidget(self.rescan_btn)
        for b in (self.quality_btn, self.folder_btn):  # out of the home screen
            b.setParent(self)
            b.hide()
        tools_row.addStretch(1)
        hl.addLayout(tools_row)
        # quick actions: big cards in one row, the first thing under the greeting
        self.cards: dict[str, QuickCard] = {}
        from .widgets import FlowLayout

        self.quick_row = FlowLayout(spacing=14)  # narrow (the card open): a card goes to the next line, never cut
        for key, ic, tint, title, text, tip in self.QUICK:
            c = QuickCard(theme, ic, tc(theme, tint), tr_live(title), tr_live(text), tr_live(tip))
            c.clicked.connect(lambda k=key: self.quick.emit(k))
            self.cards[key] = c
            self.quick_row.addWidget(c, 1)
        hl.addWidget(self.callout)
        hl.addStretch(1)
        self.lay.addWidget(self.hero)
        from .setup_steps import SetupSteps

        self.updates = QFrame()  # "new versions of your programs", filled by show_updates
        self.updates.setObjectName("Callout")
        ul = QHBoxLayout(self.updates)
        ul.setContentsMargins(16, 10, 12, 10)
        self.updates_text = QLabel("")
        self.updates_text.setWordWrap(True)
        self.updates_btn = QPushButton(tr("Atualizar agora"))
        self.updates_btn.setObjectName("Primary")
        self.updates_btn.clicked.connect(lambda: self.update_requested.emit(self._updates))
        ul.addWidget(self.updates_text, 1)
        ul.addWidget(self.updates_btn)
        self._updates: list = []
        self.updates.hide()
        self.lay.addWidget(self.updates)
        self.lay.addSpacing(12)

        self.setup = SetupSteps(theme)
        self.setup.hide()
        self.lay.addWidget(self.setup)  # "Primeiros passos" above every button
        self.lay.addSpacing(12)
        self.lay.addLayout(self.quick_row)
        self.lay.addSpacing(24)

        # genre playlists (Chorus Encore): a shelf of whole covers, ‹ › turn the page
        from .genre_covers import GENRES, GenreCard
        from .shelf import PagedShelf

        ghead = QLabel(tr("Playlists por gênero"))
        ghead.setObjectName("SectionTitle")
        ghead.setToolTip(tr("Músicas do Chorus Encore. Abrem em Importar playlist, para baixar algumas ou todas."))
        self._ghead_row = QHBoxLayout()
        self._ghead_row.addWidget(ghead)
        self._ghead_row.addStretch(1)
        self.lay.addLayout(self._ghead_row)
        self.lay.addSpacing(12)
        self.genre_buttons = []
        cards = []
        for label, genre in GENRES:
            c = GenreCard(label, genre, 168)
            c.setFocusPolicy(Qt.TabFocus)
            c.clicked.connect(lambda _=False, l=label, g=genre: self.playlist_requested.emit(
                tr("Gênero: {0}").format(tr(l)), {"genre": g, "size": 100}))
            self.genre_buttons.append((genre, c))
            cards.append(c)

        def size_genre(c, side):  # posters, taller than wide (Apple TV)
            c.side, c.tall = side, int(side * self.POSTER)
            c.setFixedSize(side, c.tall + 4)
            return c.tall + 4

        self.genre_shelf = PagedShelf(size_genre, 92, 300, 18, self.POSTER, side_arrows=False)
        self.genre_shelf.set_items(cards)
        for b in (self.genre_shelf.prev, self.genre_shelf.next):  # ‹ › at the right of the title, covers from x 0
            b.setParent(None)
            self._ghead_row.addWidget(b)
        self.lay.addWidget(self.genre_shelf)
        self.lay.addSpacing(24)

        # library preview
        from .widgets import FlowLayout

        head = FlowLayout(spacing=12)  # narrow: the filters go below the title, never cut
        sec = QLabel(tr("Minha Biblioteca"))
        sec.setObjectName("SectionTitle")
        self.sec_note = QLabel(tr("Adicionadas recentemente"))
        self.sec_note.setObjectName("Muted")
        title_box = QWidget()  # the title and its note take the rest of the line: the filters at the right end
        tl = QHBoxLayout(title_box)
        tl.setContentsMargins(0, 0, 0, 0)
        tl.setSpacing(12)
        tl.addWidget(sec)
        tl.addWidget(self.sec_note, 0, Qt.AlignVCenter)
        tl.addStretch(1)
        head.addWidget(title_box, 1)

        seg = QFrame()
        seg.setObjectName("Segmented")
        sl = QHBoxLayout(seg)
        sl.setContentsMargins(4, 4, 4, 4)
        sl.setSpacing(2)
        self.chips = QButtonGroup(self)
        self.chip_btns: dict[str, QPushButton] = {}
        for key, label in GROUPS:
            b = QPushButton(tr(label))
            b.setObjectName("Chip")
            b.setCheckable(True)
            b.setCursor(Qt.PointingHandCursor)
            if key in GROUP_TIPS:
                b.setToolTip(tr(GROUP_TIPS[key]))
            b.clicked.connect(lambda _=False, k=key: self.set_group(k))
            self.chips.addButton(b)
            self.chip_btns[key] = b
            sl.addWidget(b)
        self.chip_btns["all"].setChecked(True)
        head.addWidget(seg)
        self._lib_head = head
        self.lay.addLayout(head)
        self.lay.addSpacing(12)

        def size_tile(t, side):
            t.set_song(t.song, side, t.cover.image)
            return side + 50  # cover + title + artist

        self.lib_shelf = PagedShelf(size_tile, 92, 300, 18, side_arrows=False)
        head.addSpacing(8)
        for b in (self.lib_shelf.prev, self.lib_shelf.next):
            b.setParent(None)
            head.addWidget(b)
        self.empty = QLabel("")
        self.empty.setObjectName("Muted")
        self.empty.setWordWrap(True)
        self.lay.addWidget(self.lib_shelf)
        self.lay.addWidget(self.empty)
        foot = QHBoxLayout()
        foot.setSpacing(8)
        foot.addStretch(1)
        self.all_btn = QPushButton(tr("Ver biblioteca completa"))
        self.all_btn.setObjectName("Link")
        self.all_btn.setCursor(Qt.PointingHandCursor)
        self.all_btn.setIcon(icon("chevron-right", tc(theme, "violet"), 16))
        self.all_btn.setLayoutDirection(Qt.RightToLeft)
        self.all_btn.clicked.connect(self.open_library)
        foot.addWidget(self.all_btn)
        self.lay.addSpacing(8)
        self.lay.addLayout(foot)
        self.lay.addStretch(1)

        self.verticalScrollBar().valueChanged.connect(lambda _: self._emit_hero())
        self.set_library("", [], [])

    # ------------------------------------------------------------ data

    def set_library(self, path: str, songs: list[dict], recent: list[dict]) -> None:
        self.library_path = path
        self.songs = songs
        self.recent = recent or songs
        self.rescan_btn.setVisible(False)  # moved to Biblioteca, beside the title (saves are read again by themselves)
        self.quality_btn.hide()
        self._fill()

    def set_scanning(self, on: bool) -> None:
        self.rescan_btn.setEnabled(not on)
        self.rescan_btn.setText(tr("Escaneando…" if on else "Reescanear biblioteca"))

    def show_card(self, on: bool, drive: str, used: bool) -> None:
        """The console's card: in use, in the PC but not used, or the advice to insert it."""
        if used:
            text = tr("<b>✓ Cartão SD do Switch conectado ({0})</b><br>Tudo já fica salvo nele. Para tirar, use "
                      "“Ejetar” no Windows.").format(drive)
            button = tr("Usar pasta do PC")
        elif drive:
            text = tr("<b>Cartão SD do Switch encontrado ({0})</b><br>Você está usando a pasta do PC.").format(drive)
            button = tr("Usar o cartão SD")
        else:
            text = tr("<b>Recomendado: coloque o cartão SD do Switch no PC</b><br>O programa acha as músicas e salva "
                      "direto nele.")
            button = tr("Escolher pasta do PC")
        self.callout_text.setText(text)
        self.callout_btn.setText(button)
        self.callout_btn.setObjectName("" if used else "Primary")
        self.callout_btn.style().unpolish(self.callout_btn)
        self.callout_btn.style().polish(self.callout_btn)
        self.callout.setVisible(on and not self.setup.isVisibleTo(self))  # Primeiros passos says it too
        self.setup.show_card(on, drive if used else "")

    def set_group(self, key: str) -> None:
        self.group = key
        self.chip_btns[key].setChecked(True)
        self._fill()

    def group_songs(self) -> list[dict]:
        pool = self.recent if self.group == "all" else [s for s in self.recent if genre_group(s) == self.group]
        return pool[:60]  # the shelf pages through the 60 most recent

    def visible_songs(self) -> list[dict]:
        """The songs whose covers are on screen now (the shelf's current page)."""
        return [t.song for t in self.lib_shelf.shown()]

    # ------------------------------------------------------------ layout

    def _fit(self) -> None:
        """Both shelves whole on screen, no scrolling: the covers get the height that is left."""
        # the page measured without its two rows: everything else (greeting, shortcuts, titles, link) as it is now
        self.widget().layout().activate()
        used = self.widget().sizeHint().height() - self.genre_shelf.sizeHint().height() \
            - self.lib_shelf.sizeHint().height() + 24
        left = self.viewport().height() - used
        # the height left is shared so both rows fill it: poster (x1.45 +4) and album cover (+50 for its two lines)
        side = int((left - 4 - 50) / (self.POSTER + 1))
        self.genre_shelf.set_cap(side)
        self.lib_shelf.set_cap(side)

    def _fill(self) -> None:
        songs = self.group_songs()
        while len(self.tiles) < len(songs):
            t = SongTile(self.theme)
            t.clicked.connect(self.song_clicked)
            self.tiles.append(t)
        for i, s in enumerate(songs):
            path = cover_path(s)
            t = self.tiles[i]
            t.song = s
            t.cover.image = self.covers.get(path) if path else None
        self.lib_shelf.set_items(self.tiles[:len(songs)])
        if not self.library_path or not self.songs:
            self.empty.setText(tr("Sua biblioteca aparece aqui depois do escaneamento."))
        elif not songs:
            self.empty.setText(tr("Nenhuma música da biblioteca está neste grupo. ") + GROUP_TIPS.get(self.group, ""))
        else:
            self.empty.setText("")
        self.empty.setVisible(bool(self.empty.text()))
        self.all_btn.setVisible(bool(self.songs))
        self.sec_note.setVisible(bool(songs))

    def _cover_ready(self, path: str) -> None:
        for t in self.tiles:
            if t.song and cover_path(t.song) == path:
                t.cover.image = self.covers.images.get(path)
                t.cover.update()

    def resizeEvent(self, ev):
        super().resizeEvent(ev)
        w = self.viewport().width()
        self.lay.setContentsMargins(40 if w > 1100 else 24, 26, 40 if w > 1100 else 24, 20)
        self._fit()  # cover size follows the window
        self._emit_hero()

    def showEvent(self, ev):
        super().showEvent(ev)
        self._emit_hero()

    def show_updates(self, keys: list) -> None:
        from ..core.tools import TOOLS

        self._updates = list(keys)
        names = ", ".join(TOOLS[k][0] for k in keys)
        self.updates_text.setText(tr('Há versão nova de: <b>{0}</b>. Atualizar evita que downloads de vídeo parem de funcionar. Vem do GitHub oficial, com o arquivo conferido.').format(names))
        self.updates.setVisible(bool(keys))

    def _emit_hero(self) -> None:
        y = self.hero.geometry().bottom()  # the first block below the hero (steps or quick cards) starts here
        self.hero_changed.emit(y + 40, self.verticalScrollBar().value())

    def sizeHint(self):
        return QSize(1100, 760)
