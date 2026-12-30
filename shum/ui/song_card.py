"""Song information card, drawn after the user's reference picture ("foto 2"): big rounded cover with heart and
⋮ buttons on it, title, artist, album, a thin line, duration, date added and a status pill, the four colored
difficulty tiles with a round check, one purple gradient button and dark outlined buttons. The same card is used
for any song in the program: the Biblioteca side panel and the side panel opened by a double click (or a click
on the player's cover/title) in every other tab."""

from __future__ import annotations

from ..i18n import tr, tr_live

import html

from PySide6.QtCore import QPoint, QPointF, QRectF, QSize, Qt, Signal
from PySide6.QtGui import QColor, QPainter, QPainterPath, QPen, QPixmap
from PySide6.QtWidgets import (
    QBoxLayout, QFrame, QHBoxLayout, QLabel, QLayout, QMenu, QPushButton, QScrollArea, QSizePolicy, QVBoxLayout, QWidget,
)

from .design import HEART, HEART_ON
from .design import icon, icon_pixmap

# the reference picture's colors: tinted dark tile, bright border/text, filled round check
DIFFS = [("E", "Easy", "#34D399", "#0E2F27"), ("M", "Medium", "#FACC15", "#2E2A10"),
         ("H", "Hard", "#F472B6", "#33142A"), ("X", "Expert", "#A78BFA", "#251B45")]
CARD_COVER = 300  # bigger than the 272 before; the card keeps its old width, so the cover is ~290 in practice
CARD_W = 340  # narrow (the list beside it keeps its room), just wide enough for the status and the buttons
BTN_H = 36  # every button of the card, the halves of the video button included
PANEL_W = CARD_W  # the panel is exactly the card's width: what sits under it (other charts, buttons) lines up
C = {"bg1": "#231B3D", "bg2": "#17122B", "border": "#33295A", "text": "#F4F1FF", "muted": "#B8B0D6",
     "icon": "#A99FD0", "line": "#2E2650", "btn": "#272042", "btn_border": "#3B3266", "btn_hover": "#322A55",
     "ok": "#34D399", "ok_bg": "#0F3A2C", "bad": "#F87171", "bad_bg": "#3A1620", "off": "#5F5880",
     "off_bg": "#1C1733", "p1": "#6D28D9", "p2": "#A855F7", "anime": "#C4A1FF"}

SECONDARY = (f"QPushButton {{ background: {C['btn']}; color: {C['text']}; border: 1px solid {C['btn_border']};"
             f" border-radius: 10px; font-size: 14px; padding: 0 14px; }}"
             f"QPushButton:hover {{ background: {C['btn_hover']}; }}"
             f"QPushButton:pressed {{ background: {C['bg2']}; }}")
PRIMARY = (f"QPushButton {{ background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 {C['p1']}, stop:1 {C['p2']});"
           f" color: #FFFFFF; border: none; border-radius: 10px; font-size: 14px; font-weight: 600; padding: 0 14px; }}"
           f"QPushButton:hover {{ background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #7C3AED, stop:1 #C084FC); }}")
# "danger": always the last button, red (Excluir chart); "done": a fact, not an action (Vídeo instalado ✓)
DANGER = ("QPushButton { background: #3A1220; color: #FCA5A5; border: 1px solid #F87171; border-radius: 10px;"
          " font-size: 14px; font-weight: 600; padding: 0 14px; }"
          "QPushButton:hover { background: #551A2E; color: #FFFFFF; }")
DONE = ("QPushButton { background: #0E2F27; color: #6EE7B7; border: 1px solid #34D399; border-radius: 10px;"
        " font-size: 14px; font-weight: 600; padding: 0 14px; }")
_DARK = (dict(C), list(DIFFS), SECONDARY, PRIMARY, DANGER, DONE)
LIGHT = {"bg1": "#F7F7F9", "bg2": "#EFEFF2", "border": "#CDCDD5", "text": "#17171D", "muted": "#45454F",
         "icon": "#5E5E70", "line": "#E0E0E6", "btn": "#EDEDF1", "btn_border": "#C4C4CD", "btn_hover": "#E2E2E8",
         "ok": "#047857", "ok_bg": "#D5F3E5", "bad": "#B91C1C", "bad_bg": "#FCE1E4", "off": "#9A90B8",
         "off_bg": "#ECECF0", "anime": "#6D28D9"}


def use_theme(theme: str) -> None:
    """The card's own colours follow the theme (light: dark text on light surfaces). Called before cards are built;
    changing the theme reopens the program, so nothing already on screen keeps the old colours."""
    global SECONDARY, PRIMARY, DANGER, DONE
    c, diffs, SECONDARY, PRIMARY, DANGER, DONE = _DARK
    C.clear()
    C.update(c)
    DIFFS[:] = diffs
    if theme == "gray":  # neutral greys like the page (no purple tint), the same light texts
        C.update({"bg1": "#4A4A54", "bg2": "#3F3F48", "border": "#62626E", "line": "#55555F", "btn": "#55555F",
                  "btn_border": "#6A6A76", "btn_hover": "#60606B", "off_bg": "#43434C", "muted": "#D2D2DA",
                  "icon": "#C4C4CE", "text": "#FFFFFF", "anime": "#DCC6FF"})
        SECONDARY = (f"QPushButton {{ background: {C['btn']}; color: {C['text']}; border: 1px solid {C['btn_border']};"
                     f" border-radius: 10px; font-size: 14px; padding: 0 14px; }}"
                     f"QPushButton:hover {{ background: {C['btn_hover']}; }}"
                     f"QPushButton:pressed {{ background: {C['bg2']}; }}")
        return
    if theme != "light":
        return
    C.update(LIGHT)
    DIFFS[:] = [("E", "Easy", "#047857", "#D5F3E5"), ("M", "Medium", "#A16207", "#FBF1C7"),
                ("H", "Hard", "#BE185D", "#FCE4F1"), ("X", "Expert", "#6D28D9", "#EDE4FD")]
    SECONDARY = (f"QPushButton {{ background: {C['btn']}; color: {C['text']}; border: 1px solid {C['btn_border']};"
                 f" border-radius: 10px; font-size: 14px; padding: 0 14px; }}"
                 f"QPushButton:hover {{ background: {C['btn_hover']}; }}"
                 f"QPushButton:pressed {{ background: {C['line']}; }}")
    DANGER = ("QPushButton { background: #FCE1E4; color: #B91C1C; border: 1px solid #F87171; border-radius: 10px;"
              " font-size: 14px; font-weight: 600; padding: 0 14px; }"
              "QPushButton:hover { background: #FBCFD4; }")
    DONE = ("QPushButton { background: #D5F3E5; color: #047857; border: 1px solid #34D399; border-radius: 10px;"
            " font-size: 14px; font-weight: 600; padding: 0 14px; }")


ROUND = ("QPushButton { background: rgba(10,8,20,0.55); border: none; border-radius: 17px; }"
         "QPushButton:hover { background: rgba(10,8,20,0.8); }")


def check_badge(color: str, size: int = 20, ratio: float = 1.0) -> QPixmap:
    """A filled circle with a dark check mark (the tiles of the reference picture)."""
    px = round(size * ratio)
    pm = QPixmap(px, px)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing)
    p.setPen(Qt.NoPen)
    p.setBrush(QColor(color))
    p.drawEllipse(QRectF(0, 0, px, px))
    p.setPen(QPen(QColor("#15112A"), px * 0.13, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
    path = QPainterPath(QPointF(px * 0.28, px * 0.52))
    path.lineTo(px * 0.44, px * 0.67)
    path.lineTo(px * 0.73, px * 0.36)
    p.drawPath(path)
    p.end()
    pm.setDevicePixelRatio(ratio)
    return pm


def info_from_song(s: dict, added: str = "") -> dict:
    """A library song (scanner dict) in the card's terms."""
    import os

    from ..generate.chartgen import is_ai_song

    ms = s.get("length_ms") or 0
    cover = os.path.join(s["folder"], s["cover_file"]) if s.get("cover_file") else ""
    worst = [i for i in s.get("issues") or [] if i.get("severity") == "erro"]
    return {"name": s.get("name") or s.get("folder_name", ""), "artist": s.get("artist", ""),
            "album": s.get("album", ""), "length": f"{ms // 60000}:{ms // 1000 % 60:02d}" if ms else "",
            "added": added, "status": "Instalado", "ok": not worst, "diffs": s.get("guitar_diffs", ""),
            "ai": is_ai_song(s),
            "cover_path": cover, "video": bool(s.get("video_file")), "lyrics": bool(s.get("lyric_count")),
            "problems": [i["message"] for i in worst], "folder": s.get("folder", ""), "song": s}


class DiffTile(QFrame):
    def __init__(self, label: str, color: str, bg: str, parent=None):
        super().__init__(parent)
        self.label, self.color, self.bg = label, color, bg
        self.setMinimumHeight(50)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(4, 6, 4, 6)
        lay.setSpacing(4)
        self.name = QLabel(label)
        self.name.setAlignment(Qt.AlignCenter)
        self.mark = QLabel()
        self.mark.setAlignment(Qt.AlignCenter)
        lay.addWidget(self.name)
        lay.addWidget(self.mark)
        self.has = False

    def set_has(self, has: bool) -> None:
        self.has = has
        col = self.color if has else C["off"]
        self.setStyleSheet(f"DiffTile {{ background: {self.bg if has else C['off_bg']}; border: 1px solid "
                           f"{col if has else C['line']}; border-radius: 10px; }}"
                           f"QLabel {{ background: transparent; border: none; color: {col}; font-weight: 600;"
                           f" font-size: 13px; }}")
        if has:
            self.mark.setPixmap(check_badge(self.color, 20, self.devicePixelRatioF()))
        else:
            self.mark.setPixmap(QPixmap())
            self.mark.setText("—")
        self.setToolTip(f"{self.label}: {'tem' if has else 'não tem'}")


class SongCard(QFrame):
    artist_clicked = Signal(str)
    anime_clicked = Signal(str, str, str)  # anime, and the song (title, artist) to be found in it
    album_clicked = Signal(str, str)  # album, artist: every song of that album
    fav_toggled = Signal(bool)

    MAX_BUTTONS = 4  # the rest go to the ⋮ menu on the cover
    MIN_COVER = 160  # below this the card turns compact: small cover beside the title
    SMALL_COVER = 104
    COVER_STEPS = (CARD_COVER, 216, 160)  # the cover takes one of these sizes, never one in between
    SIDE_COL = 44  # the × ♥ ⋮ column at the right edge (never over the cover)

    def __init__(self, theme: str, parent=None):
        super().__init__(parent)
        self.theme = theme
        self.setObjectName("SongCard")
        self.setStyleSheet(
            f"QFrame#SongCard {{ background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 {C['bg1']},"
            f" stop:1 {C['bg2']}); border: 1px solid {C['border']}; border-radius: 18px; }}"
            f"QFrame#SongCard QLabel {{ background: transparent; color: {C['text']}; font-size: 14px; }}")
        self.info: dict = {}
        self._pix: QPixmap | None = None
        self._acts: list[tuple] = []
        self._shown = self.MAX_BUTTONS
        self._room: tuple[int, int] | None = None  # (width, height) the card must fit in, without scrolling
        self._compact = False
        self.cover_cap, self.width_cap = CARD_COVER, CARD_W  # smaller in Explorar and Modo Anime (set_small)
        self.cover = QLabel()
        self.cover.setFixedSize(CARD_COVER, CARD_COVER)
        self.cover.setAlignment(Qt.AlignCenter)
        self.cover.setAccessibleName(tr("Capa da música"))
        self.cover.setCursor(Qt.PointingHandCursor)
        self.cover.setToolTip(tr("Clique para ver a capa grande"))
        self.cover.installEventFilter(self)  # a click opens the cover big (CoverView)
        from .widgets import CircleButton, close_button

        # the right column, top to bottom: × ♥ ⋮ (painted round and smooth, in the card's own colours)
        self.fav = CircleButton(34, hover=C["btn"], parent=self)
        self.more = CircleButton(34, hover=C["btn"], parent=self)
        for b, ic, tip in ((self.fav, "heart", "Marcar como favorita"), (self.more, "ellipsis-vertical", "Mais opções")):
            b.setIcon(icon(ic, C["text"], 20))
            b.setIconSize(QSize(20, 20))
            b.setToolTip(tr(tip))
        self.fav.clicked.connect(self._fav)
        self.fav.setIconSize(QSize(22, 22))
        self.close_btn = close_button(26, tr("Fechar as informações"), self)  # the program's one ×
        self.close_btn.hide()
        self.more_menu = QMenu(self.more)
        self.more.setMenu(self.more_menu)
        self.title = QLabel()
        self.title.setWordWrap(True)
        self.title.setTextFormat(Qt.PlainText)
        self._title_css = f"font-weight: 700; color: {C['text']};"
        self.title.setStyleSheet("font-size: 22px; " + self._title_css)
        self.artist = QLabel()
        self.artist.setTextFormat(Qt.RichText)
        self.artist.setTextInteractionFlags(Qt.LinksAccessibleByMouse)
        self.artist.linkActivated.connect(lambda _: self.artist_clicked.emit(self.info.get("artist", "")))
        self.anime = QLabel()  # from which anime the song is, over the artist, a little brighter; one line too
        self.anime.setStyleSheet(f"color: {C['anime']}; font-weight: 600;")
        self.anime.setWordWrap(True)
        self.anime.setTextFormat(Qt.PlainText)
        self.anime.setCursor(Qt.PointingHandCursor)
        self.anime.installEventFilter(self)  # a click opens it in Modo Anime; underlined under the mouse
        self.album = QLabel()  # one line: the end becomes "…" (the whole text in the tooltip)
        self.album.setTextFormat(Qt.RichText)
        self.album.setTextInteractionFlags(Qt.LinksAccessibleByMouse)
        self.album.linkActivated.connect(lambda _: self.album_clicked.emit(
            self.info.get("album_name") or self.info.get("album", ""), self.info.get("artist", "")))
        self.length = QLabel()
        self.added = QLabel()
        self.status = QLabel()
        self.status.setTextFormat(Qt.RichText)
        self.problems = QLabel()
        self.problems.setWordWrap(True)
        self.problems.setTextFormat(Qt.RichText)  # escaped text
        self.problems.setStyleSheet(f"color: {C['bad']};")
        self.tiles = QHBoxLayout()
        self.tiles.setSpacing(8)
        self.tile_w: dict[str, DiffTile] = {}
        for code, label, col, bg in DIFFS:
            t = DiffTile(label, col, bg)
            self.tile_w[code] = t
            self.tiles.addWidget(t, 1)
        self.actions = QVBoxLayout()
        self.actions.setSpacing(8)

        def line(ic: str, w: QLabel, tint: str = "icon") -> QHBoxLayout:
            row = QHBoxLayout()
            row.setSpacing(10)
            lab = QLabel()
            lab.setPixmap(icon_pixmap(ic, C[tint], 18, self.devicePixelRatioF()))
            lab.setFixedSize(20, 20)
            lab.setAlignment(Qt.AlignCenter)
            row.addWidget(lab, 0, Qt.AlignVCenter)  # the symbol level with its text
            w.setAlignment(Qt.AlignLeft | Qt.AlignVCenter)
            row.addWidget(w, 1, Qt.AlignVCenter)
            w._row_icon = lab  # hidden together with the text
            return row

        lay = QVBoxLayout(self)
        lay.setContentsMargins(14, 14, 14, 16)
        lay.setSpacing(8)
        self.head = QBoxLayout(QBoxLayout.TopToBottom)  # cover over the title; side by side when compact
        self.head.setSpacing(12)
        self.head.addWidget(self.cover, 0, Qt.AlignHCenter)
        text = QVBoxLayout()
        text.setSpacing(8)
        self.title.setAlignment(Qt.AlignLeft | Qt.AlignTop)  # its first line level with the cover's top
        text.addWidget(self.title)
        text.addLayout(line("tv", self.anime, "anime"))
        text.addLayout(line("user", self.artist))  # a person: who sings it
        text.addLayout(line("disc-3", self.album))  # a record: the album (or the anime)
        text.addStretch(1)  # all packed at the top, right beside the cover (no gap after the title)
        self.head.addLayout(text, 1)
        self._text_col = text
        lay.addLayout(self.head)
        sep = QFrame()
        sep.setFixedHeight(1)
        sep.setStyleSheet(f"background: {C['line']}; border: none;")
        lay.addSpacing(2)
        lay.addWidget(sep)
        lay.addSpacing(2)
        lay.addLayout(line("clock", self.length))
        lay.addLayout(line("calendar", self.added))
        lay.addLayout(line("download", self.status))
        lay.addWidget(self.problems)
        lay.addSpacing(6)
        lay.addLayout(self.tiles)
        lay.addSpacing(6)
        lay.addLayout(self.actions)
        lay.addStretch(1)
        self.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Maximum)
        self.setFixedWidth(CARD_W)  # the same card everywhere

    # ------------------------------------------------------------ content

    def show_info(self, info: dict, actions: list[tuple] = (), cover: QPixmap | None = None) -> None:
        """info: name, artist, album (album_name: the clickable part), length, added, status, ok, diffs (None =
        no tiles), cover_path, fav (None = no heart), problems. actions: (label, icon, callback, kind), kind
        "primary" or "": the first ones become buttons, the rest go to the ⋮ menu."""
        self.info = info
        pix = cover if cover is not None else (QPixmap(info["cover_path"]) if info.get("cover_path") else None)
        self._paint_cover(pix)
        self.fav.setVisible(info.get("fav") is not None)
        self._fav_icon()
        self.title.setText(info.get("name") or "—")
        anime = info.get("anime")
        if anime is None and SongCard.anime_of is not None:
            anime = SongCard.anime_of(self, info)  # known now, or later through set_anime()
        self.set_anime(anime or "", fit=False)
        a = info.get("artist", "")
        self._artist_text(10 ** 4)
        self.artist.setToolTip(tr("Ver todas as charts de {0}").format(a) if a else "")
        self.artist.setCursor(Qt.PointingHandCursor if a else Qt.ArrowCursor)
        for w, key, prefix in ((self.album, "album", ""), (self.length, "length", "Duração: "),
                               (self.added, "added", "Adicionada em: ")):
            v = info.get(key, "")
            w.setText(html.escape((tr(prefix) if prefix else "") + v))
            if w is self.album and v:
                name = info.get("album_name", v)
                if name and info.get("album_link", True):
                    w.setCursor(Qt.PointingHandCursor)
                self._album_text(10 ** 4)  # the real width comes in _pin_text (one line, "…" at the end)
                w.setToolTip((tr("Ver todas as músicas do álbum {0}\n").format(name) if name else "") + v)
            w.setVisible(bool(v))
            w._row_icon.setVisible(bool(v))
        st = info.get("status", "")
        good = info.get("ok", True)
        fg, bg = (C["ok"], C["ok_bg"]) if good else (C["bad"], C["bad_bg"])
        # Qt rich text has no rounded spans: the pill is a padded table cell
        main, _, rest = st.partition(" · ")  # "Não instalada · 60% de confiança": the second part under it
        self.status.setText(f"<table cellspacing=0 cellpadding=0><tr><td>{tr('Status:')}&nbsp;&nbsp;</td>"
                            f"<td style='background:{bg}; color:{fg}; padding:1px 9px; font-weight:600'>"
                            f"{html.escape(main)}"
                            + (f"<span style='color:{C.get('info', '#35C9EB')}'> ({html.escape(tr('gerado com IA'))})</span>"
                               if info.get("ai") else "") + "</td></tr>"
                            + (f"<tr><td></td><td style='color:{C['muted']}; padding-top:3px'>{html.escape(rest)}</td></tr>"
                               if rest else "")
                            + "</table>" if st else "")
        self.status.setToolTip(st)
        self.status.setVisible(bool(st))
        self.status._row_icon.setVisible(bool(st))
        probs = info.get("problems") or []
        self.problems.setText("<br>".join(html.escape(p) for p in probs[:3]))
        self.problems.setVisible(bool(probs))
        diffs = info.get("diffs")
        for code, *_ in DIFFS:
            t = self.tile_w[code]
            t.setVisible(diffs is not None)
            t.set_has(diffs is not None and code in diffs)
        self._acts = list(actions)
        self._build_buttons(self.MAX_BUTTONS)
        self._refit()

    anime_of = None  # set by the window: (card, info) → the song's anime, "" when it has none or is not known yet

    def set_anime(self, name: str, fit: bool = True) -> None:
        self.info["anime"] = name
        self.anime.setText(name)
        self.anime.setToolTip(tr("Ver as músicas de {0} no Modo Anime").format(name) if name else "")
        self.anime.setVisible(bool(name))
        self.anime._row_icon.setVisible(bool(name))
        if fit:
            self._refit()

    def _build_buttons(self, n: int) -> None:
        """The first n actions as buttons, the rest in the ⋮ menu."""
        self._shown = n
        while self.actions.count():
            it = self.actions.takeAt(0)
            if it.widget():
                it.widget().hide()
                it.widget().deleteLater()
        self._play_btn = None
        free = [a for a in self._acts if a[3] != "danger"]
        shown, rest = free[:n] + [a for a in self._acts if a[3] == "danger"], free[n:]  # danger: always, last
        for label, ic, cb, kind in shown:
            label = tr_live(label)
            b = QPushButton(("  " + label) if ic else label)  # a little air between icon and text
            b.setFixedHeight(BTN_H)
            b.setProperty("card_btn", True)  # all as wide as the card, never wider (a long label is shortened)
            b.setMinimumWidth(0)
            b.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Fixed)
            b.setToolTip(label)
            fg = {"danger": "#FCA5A5", "done": "#34D399"}.get(kind, "#FFFFFF")
            if C["text"] != _DARK[0]["text"] and kind != "primary":  # light theme: icons as dark as the text
                fg = {"danger": C["bad"], "done": C["ok"]}.get(kind, C["text"])
            if ic:
                b.setIcon(icon(ic, fg, 18))
            b.setStyleSheet({"primary": PRIMARY, "danger": DANGER, "done": DONE}.get(kind, SECONDARY))
            if kind == "busy":  # the task runs: a turning ring in the button (Baixando vídeo…)
                from .widgets import set_button_busy

                b.setStyleSheet(SECONDARY)
                set_button_busy(b, label)
            if cb is None:
                b.setProperty("nohand", True)  # nothing to click
                b.setCursor(Qt.ArrowCursor)
                b.setFocusPolicy(Qt.NoFocus)
            else:
                b.setCursor(Qt.PointingHandCursor)
                if ic == "play":  # the card's song already in the player: Pausar / Continuar, never from the start
                    b.clicked.connect(lambda _=False, cb=cb: SongCard.toggle_player()
                                      if getattr(self, "_playing", False) and SongCard.toggle_player else cb())
                else:
                    b.clicked.connect(cb)
            if ic == "play":
                self._play_btn = (b, label, fg)
            if ic == "video" and cb is not None and SongCard.video_quality is not None:
                b = self._video_split(b)  # "Adicionar vídeo" | "480p Boa ▾": one button, two halves
            self.actions.addWidget(b)
            b.show()  # counted by fit() right away (a new child would only show after the next layout pass)
        self.set_playing(getattr(self, "_playing", False))
        self.more_menu.clear()
        for label, ic, cb, _kind in rest:
            self.more_menu.addAction(icon(ic or "music", C["text"], 16), tr_live(label), cb)
        self.more.setVisible(bool(rest))
        self._place_overlay()

    # (labels, index of the chosen one, choose(index)): the video quality of Início / Vídeos e Compressão
    video_quality = None

    def _video_split(self, main: QPushButton) -> QWidget:
        """The video button in two halves, in the same space: the left one downloads in the quality already
        chosen (Início / Vídeos e Compressão), the right one shows that quality and opens the list to change it."""
        labels, now, choose = SongCard.video_quality()
        box = QWidget()
        row = QHBoxLayout(box)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(0)
        main.setStyleSheet(SECONDARY + "QPushButton { border-top-right-radius: 0; border-bottom-right-radius: 0; }")
        q = QPushButton(labels[now].split()[0] if 0 <= now < len(labels) else "Qualidade")
        q.setFixedHeight(BTN_H)
        q.setCursor(Qt.PointingHandCursor)
        q.setToolTip(tr("Qualidade do vídeo (clique para trocar)"))
        q.setIcon(icon("chevron-down", C["icon"], 14))  # (a drawn arrow: the ▾ character is missing in some fonts)
        q.setLayoutDirection(Qt.RightToLeft)  # the arrow after the text
        q.setStyleSheet(SECONDARY + "QPushButton { border-top-left-radius: 0; border-bottom-left-radius: 0;"
                        f" border-left: 1px solid {C['btn_border']}; color: {C['icon']}; padding: 0 10px; }}"
                        "QPushButton::menu-indicator { image: none; width: 0; }")
        menu = QMenu(q)
        for i, text in enumerate(labels):
            a = menu.addAction(("✓  " if i == now else "     ") + text)
            a.triggered.connect(lambda _=False, i=i: (choose(i), q.setText(labels[i].split()[0]),
                                                      self._build_buttons(self._shown)))
        q.setMenu(menu)
        row.addWidget(main, 1)
        row.addWidget(q, 0)
        box.setFixedHeight(BTN_H)
        return box

    toggle_player = None  # set by the window: pauses or goes on with the song in the player

    def set_playing(self, on: bool, paused: bool = False) -> None:
        """The card's song is in the player: its "Ouvir" button becomes "Pausar" (paused: "Continuar")."""
        self._playing = on
        pb = getattr(self, "_play_btn", None)
        if not pb:
            return
        b, label, fg = pb
        try:
            b.setText("  " + (tr("Continuar") if on and paused else tr("Pausar") if on else label))
            b.setIcon(icon("pause" if on and not paused else "play", fg, 18))
        except RuntimeError:
            pass

    def fit(self, width: int, height: int) -> None:
        """Makes the whole card fit in width × height (no scroll bar): narrower card, smaller cover and, when
        still short, fewer buttons (the others stay in the ⋮ menu)."""
        if getattr(self, "_fitting", False):  # showing a new button may resize the box: no loop
            return
        self._fitting = True
        try:
            self._fit(width, height)
        finally:
            self._fitting = False

    def _fit(self, width: int, height: int) -> None:
        # one card for every window size (the windowed one): cover beside the title, × ♥ ⋮ on the
        # right; only when the room is short, fewer buttons (the rest in ⋮) and then fewer lines. Never a scroll bar.
        self._room = (width, height)
        cw = max(260, min(width, self.width_cap))
        self.setFixedWidth(cw)
        self._set_compact(True)
        self._size_cover(self.SMALL_COVER)
        self._pin_text(cw - 30 - self.SMALL_COVER - 12 - (self.SIDE_COL - 8))  # 30: margins and the 1 px border
        has_added = bool(self.info.get("added"))
        self.added.setVisible(has_added)
        self.added._row_icon.setVisible(has_added)
        free = sum(a[3] != "danger" for a in self._acts)
        for n in range(min(self.MAX_BUTTONS, max(free, 1)), 0, -1):  # fewer buttons until it fits (rest in ⋮)
            if n != self._shown:
                self._build_buttons(n)
            if self._measure(cw) <= height - 4:
                break
        if self._measure(cw) > height - 4:  # still short: the date goes (it is in the list too)
            self.added.hide()
            self.added._row_icon.hide()

    def overflow(self) -> int:
        """The card's real height when even the compact card is taller than its room (0 when it fits)."""
        if not self._room:
            return 0
        need = self._measure(self.width())
        return need if need > self._room[1] else 0

    def _album_text(self, tw: int) -> None:
        v = self.info.get("album", "")
        name = self.info.get("album_name", v)
        short = self.album.fontMetrics().elidedText(v, Qt.ElideRight, max(40, tw))
        if not (name and self.info.get("album_link", True)):
            self.album.setText(html.escape(short))
            return
        head = short[:len(name)] if short.startswith(name[:1]) else short  # the album name may itself be cut
        self.album.setText(tr("<a href='#' style='color:{0}; text-decoration:none'>{1}</a><span style='color:{2}'>{3}</span>").format(C['text'], html.escape(head), C['muted'], html.escape(short[len(head):])))

    def _artist_text(self, room: int) -> None:
        a = self.info.get("artist", "")
        short = self.artist.fontMetrics().elidedText(a, Qt.ElideRight, room)
        self.artist.setText(f"<a href='#' style='color:{C['text']}; text-decoration:none'>{html.escape(short)}</a>"
                            if a else "—")

    def _pin_text(self, tw: int) -> None:
        """Wrapped labels get the height of their real width (Qt's guess depends on the last layout: the card
        would grow and shrink by itself)."""
        if self.info.get("album"):
            self._album_text(tw - 30)  # minus its icon
        for lab in (self.title, self.anime, self.album):
            lab.setMinimumHeight(0)  # the song before may have had a taller text: heightForWidth would keep it
        room = max(40, tw - 30)  # beside the symbol
        self._artist_text(room)
        name = self.info.get("anime") or ""
        if name:  # up to two lines, then "…"
            self.anime.setText(name)
            two, cut = 2 * self.anime.fontMetrics().lineSpacing() + 2, name
            while self.anime.heightForWidth(room) > two and len(cut) > 1:
                cut = cut[:-1].rstrip()
                self.anime.setText(cut + "…")
            self.anime.setFixedHeight(max(20, self.anime.heightForWidth(room)))
        for lab in (self.title, self.album):
            h = lab.heightForWidth(tw) if lab.wordWrap() else -1  # margins included
            if h > 0:
                lab.setFixedHeight(h)
            else:
                lab.setMinimumHeight(0)
                lab.setMaximumHeight(16777215)

    def eventFilter(self, obj, ev) -> bool:  # noqa: N802 (Qt API)
        from PySide6.QtCore import QEvent

        if obj is self.cover and ev.type() == QEvent.MouseButtonRelease and ev.button() == Qt.LeftButton:
            self.open_cover()
            return True
        if obj is self.anime:
            if ev.type() == QEvent.MouseButtonRelease and ev.button() == Qt.LeftButton and self.info.get("anime"):
                self.anime_clicked.emit(self.info["anime"], self.info.get("name", ""), self.info.get("artist", ""))
                return True
            if ev.type() in (QEvent.Enter, QEvent.Leave):
                f = self.anime.font()
                f.setUnderline(ev.type() == QEvent.Enter)
                self.anime.setFont(f)
        return super().eventFilter(obj, ev)

    def open_cover(self):
        """The cover, big, over the blurred window (only when the song has a picture)."""
        if self._pix is None or self._pix.isNull():
            return None
        from .cover_view import CoverView

        return CoverView(self.window(), self._pix, self.title.text(), self.info.get("artist", ""),
                         getattr(self, "_want_url", ""))

    def set_closable(self, on_close) -> None:
        self.close_btn.clicked.connect(on_close)
        self.close_btn.show()

    def resizeEvent(self, e) -> None:
        super().resizeEvent(e)
        self.close_btn.move(self.width() - 34, 6)
        self.close_btn.raise_()
        self._place_overlay()

    def _measure(self, cw: int) -> int:
        lay = self.layout()
        lay.invalidate()
        return lay.totalHeightForWidth(cw) if lay.hasHeightForWidth() else lay.totalSizeHint().height()

    def _set_compact(self, on: bool) -> None:
        if on == self._compact:
            return
        self._compact = on
        self.head.setDirection(QBoxLayout.LeftToRight if on else QBoxLayout.TopToBottom)
        self.head.setAlignment(self.cover, (Qt.AlignTop | Qt.AlignLeft) if on else Qt.AlignHCenter)
        self.head.setAlignment(self._text_col, Qt.AlignTop)
        self.title.setStyleSheet(("font-size: 18px; " if on else "font-size: 22px; ") + self._title_css)
        self.layout().setSpacing(5 if on else 8)
        self.head.setContentsMargins(0, 0, self.SIDE_COL - 8 if on else 0, 0)  # text clear of the ♥ ⋮ column
        self.title.setContentsMargins(0, 0, 0, 0)
        self.actions.setSpacing(6 if on else 8)

    def _size_cover(self, side: int) -> None:
        if side != self.cover.width():
            self.cover.setFixedSize(side, side)
            self._paint_cover(self._pix)
            self._place_overlay()

    def _refit(self) -> None:
        box = self.parentWidget()
        while box is not None and not isinstance(box, CardBox):
            box = box.parentWidget()
        if box is not None:
            box._refit(force=True)  # new content: the box decides again whether it must scroll
        elif self._room:
            self.fit(*self._room)

    def button_labels(self) -> list[str]:
        return [self.actions.itemAt(i).widget().text().strip() for i in range(self.actions.count())]

    def _paint_cover(self, pix: QPixmap | None) -> None:
        from .song_cell import rounded

        self._pix = pix
        side = self.cover.width()
        if pix is not None and not pix.isNull():
            self.cover.setPixmap(rounded(pix, side, 16))
            self.cover.setStyleSheet("background: transparent;")
        else:
            self.cover.setPixmap(icon_pixmap("music", C["icon"], 72, self.devicePixelRatioF()))
            self.cover.setStyleSheet(f"background: {C['btn']}; border-radius: 16px;")

    def set_cover(self, pix: QPixmap | None) -> None:
        """A cover that arrived from the internet (UrlImages)."""
        if pix is not None and not pix.isNull():
            self._paint_cover(pix)

    def _place_overlay(self) -> None:
        """The right column, top to bottom: × (when closable), ♥, ⋮; all centred on one line, clear of the cover."""
        mid = self.width() - 8 - 17
        y = 10
        for b in (self.close_btn, self.fav, self.more):
            if b.isHidden():
                continue
            b.move(mid - b.width() // 2, y)
            b.raise_()
            y += b.height() + 6

    def _fav_icon(self) -> None:
        on = bool(self.info.get("fav"))
        self.fav.setIcon(icon("heart-filled" if on else "heart", HEART_ON if on else HEART, 24))
        self.fav.setToolTip(tr("Tirar das favoritas" if on else "Marcar como favorita"))

    def _fav(self) -> None:
        from .widgets import pulse

        pulse(self.fav, burst=not self.info.get("fav"))
        self.info["fav"] = not self.info.get("fav")
        self._fav_icon()
        self.fav_toggled.emit(bool(self.info["fav"]))


class CardBox(QWidget):
    """Holds a card and keeps it whole in the space it gets (resizing the window refits it); never scrolls."""

    def __init__(self, card: SongCard, parent=None):
        super().__init__(parent)
        self.card = card
        self._last: tuple[int, int] | None = None
        # a window too short even for the compact card: the card keeps its size and the box scrolls (nothing is
        # squeezed on top of something else); any taller window shows it whole, without a scroll bar
        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setFrameShape(QFrame.NoFrame)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.scroll.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)  # a card never scrolls: it gives up lines
        self.scroll.setStyleSheet("QScrollArea { background: transparent; }")
        inner = QWidget()
        inner.setStyleSheet("background: transparent;")
        il = QVBoxLayout(inner)
        il.setContentsMargins(0, 0, 0, 0)
        il.addWidget(card, 0, Qt.AlignHCenter | Qt.AlignTop)
        il.addStretch(1)
        self.scroll.setWidget(inner)
        self.scroll.viewport().setAutoFillBackground(False)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSizeConstraint(QLayout.SetNoConstraint)  # a short panel shrinks the card, not the window
        lay.addWidget(self.scroll)
        self.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Maximum)  # as tall as the whole card, never more
        self.setMinimumWidth(260)
        self._full_h = 420

    # the hint is the card with everything shown (not its current, maybe shortened, height): a window that grows
    # gives the card its lines back
    def sizeHint(self) -> QSize:  # noqa: N802 (Qt API)
        return QSize(PANEL_W - 10, self._full_h)

    whole = False  # True in a column that scrolls (Vídeos): the card is never shortened, the column scrolls instead

    def minimumSizeHint(self) -> QSize:  # noqa: N802 (Qt API)
        return QSize(260, self._full_h if self.whole else 0)

    def hasHeightForWidth(self) -> bool:  # noqa: N802 (Qt API): the card's wrapped text must not move the panel
        return False

    def _refit(self, force: bool = False) -> None:
        if force:
            self._last = None
        if getattr(self, "_due", False):
            return
        from PySide6.QtCore import QTimer

        self._due = True  # after the layout settled: sizes seen mid-layout are not the final ones (the card would
        QTimer.singleShot(0, self._do_refit)  # keep the small window's shape after going full screen)

    def _do_refit(self) -> None:
        self._due = False
        w, h = self.width(), self.height()
        if self._last == (w, h) or w <= 0 or h <= 0:
            return
        self._last = (w, h)
        card = self.card
        card.setMinimumHeight(0)
        card.setMaximumHeight(16777215)
        card.fit(w, 10 ** 5)
        full = card._measure(card.width()) + 8
        if full != self._full_h:
            self._full_h = full
            self.updateGeometry()
        card.fit(w, h)

    def resizeEvent(self, e) -> None:
        super().resizeEvent(e)
        self._refit()

    def showEvent(self, e) -> None:
        super().showEvent(e)
        self._refit()


def embed_card(theme: str, details: QWidget) -> tuple[QWidget, SongCard]:
    """Puts a card where a tab's details text sits (same panel, same place). With one song selected the tab shows
    the card instead of the text; with several, the text (its summary) comes back."""
    from PySide6.QtWidgets import QSplitter

    card = SongCard(theme)
    box = CardBox(card)
    parent = details.parentWidget()
    if isinstance(parent, QSplitter):
        parent.insertWidget(parent.indexOf(details), box)
    else:
        lay = parent.layout()
        lay.insertWidget(lay.indexOf(details), box, 0)  # its own height: what follows sits right under it
        # what is left of the height goes to the bottom (an expanding spacer that only takes it when nothing in
        # the column stretches): the card stays on the list's top line, never pushed down to the middle
        lay.addStretch(0)
    box.hide()
    return box, card


class SongPanel(QWidget):
    """The card on the right side of the window (double click on a song in any tab), in place of the tab's
    own details panel; × closes it and gives the tab its panel back."""
    closed = Signal()

    def __init__(self, theme: str, parent=None):
        super().__init__(parent)
        self.setFixedWidth(PANEL_W + 18)  # + its right margin
        self.card = SongCard(theme)
        self.card.set_closable(self.close_panel)  # the × inside the card, on its right column
        scroll = CardBox(self.card)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 8, 16, 0)
        lay.setSpacing(2)
        lay.addWidget(scroll, 1, Qt.AlignTop)  # on the list's top line (never centred in the leftover height)
        self.hide()

    def align_to(self, y: int) -> None:
        """The card starts on the same line as the tab's list beside it."""
        lay = self.layout()
        m = lay.contentsMargins()
        need = lay.sizeHint().height() - m.top()  # the card whole: up as much as needed when it would not fit
        top = max(0, min(y, self.height() - need))
        if m.top() != top:
            lay.setContentsMargins(m.left(), top, m.right(), m.bottom())

    def close_panel(self) -> None:
        self.hide()
        self.closed.emit()
