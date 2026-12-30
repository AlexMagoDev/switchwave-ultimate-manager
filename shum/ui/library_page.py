"""'Minha biblioteca': searchable, filterable list with per-song diagnosis."""

from __future__ import annotations

from ..i18n import Shown, tr, tr_live

import html
import os
from pathlib import Path

from PySide6.QtCore import QAbstractTableModel, QModelIndex, QRectF, QSize, QSortFilterProxyModel, Qt, Signal
from PySide6.QtGui import QColor, QFont, QPainter, QPainterPath, QPen, QPixmap
from PySide6.QtWidgets import (
    QAbstractItemView, QButtonGroup, QComboBox, QFrame, QHBoxLayout, QHeaderView, QLabel, QLineEdit, QListView,
    QMenu, QProgressBar, QPushButton, QSplitter, QStackedLayout, QStackedWidget, QStyle, QStyledItemDelegate,
    QTableView, QTextBrowser, QVBoxLayout, QWidget,
)

from .design import HEART, HEART_ON
from ..core.paths import format_size
from ..formats.summary import DIFF_LETTERS
from ..library.issues import ISSUES, SEVERITY_ORDER
from ..matching.normalize import fold, found_in
from ..formats.songini import ANIME_KEY, ANIME_KNOWN
from .design import anime_color, icon, icon_pixmap, tc
from .song_card import PANEL_W, CardBox, SongCard, info_from_song
from .widgets import FlowLayout, MultiCombo, over_text, video_button
from .home_page import GROUPS, CoverCache, cover_path, genre_group
from .theme import color

COLUMNS = ("", "", "Título", "Artista", "Álbum", "Duração", "Status", "Dificuldades", "Tamanho", "Ano",
           "Anime")
DIFF_COLORS = {"E": "success", "M": "warning", "H": "error", "X": "violet"}
SEV_LABEL = Shown({"erro": "Erro", "aviso": "Atenção", "info": "OK", "": "OK"})


def _worst(song: dict) -> str:
    sev = [i["severity"] for i in song["issues"]]
    return min(sev, key=lambda s: SEVERITY_ORDER[s]) if sev else ""


class SongModel(QAbstractTableModel):
    def __init__(self, theme: str):
        super().__init__()
        self.songs: list[dict] = []
        self.theme = theme
        self._covers: dict[str, QPixmap | None] = {}
        self.favorites: set[str] = set()

    def is_fav(self, s: dict) -> bool:
        return s.get("folder_name", "") in self.favorites

    def toggle_fav(self, row: int) -> bool:
        s = self.songs[row]
        (self.favorites.discard if self.is_fav(s) else self.favorites.add)(s["folder_name"])
        self.dataChanged.emit(self.index(row, 0), self.index(row, 0))
        return self.is_fav(s)

    anime: set[str] = frozenset()  # folders of the anime charts
    names: dict[str, str] = {}  # folder → its anime ("": nobody knows; missing: never asked)
    other_names = staticmethod(lambda anime: [])  # set by the window: the anime's names in other languages
    known = None  # set by the window: what was answered before about a chart (naming.AnimeNamer.known)

    def _anime_names(self) -> dict[str, str]:
        from ..anime.naming import from_siblings

        out, mine = {}, [s for s in self.songs if s["folder"] in self.anime]
        for s in self.songs:
            ini = s.get("ini_values") or {}
            name = ini.get(ANIME_KEY) or ini.get(ANIME_KNOWN)
            if not name and self.known is not None and s["folder"] in self.anime:
                name = self.known(s["name"], s["artist"], s.get("album", ""))
            if name is not None:
                out[s["folder"]] = name
        out.update(from_siblings(mine, out))
        return out

    def set_songs(self, songs: list[dict]) -> None:
        from ..library.anime import anime_folders

        self.beginResetModel()
        self.songs = songs
        self.anime = anime_folders(songs)
        self.names = self._anime_names()
        other: dict[str, str] = {}
        for s in songs:
            s["_anime_name"] = name = self.names.get(s["folder"], "")
            if name and name not in other:
                other[name] = " ".join((name, *self.other_names(name)))
            s["_anime_search"] = other.get(name, "")  # (the other tabs search by it too)
            try:  # "Data de adição": when the folder was created (editing a song does not change it)
                st = os.stat(s["folder"])
                s["_added"] = getattr(st, "st_birthtime", st.st_ctime)
            except (OSError, KeyError):
                s["_added"] = 0.0
            s["_search"] = fold(" ".join((s["name"], s["artist"], s.get("original_name", ""),
                                          s.get("original_artist", ""), s["album"], s["folder_name"], s["charter"],
                                          s["_anime_search"])))
            s["_codes"] = {i["code"] for i in s["issues"]}
            s["_worst"] = _worst(s)
        self._covers.clear()
        self.endResetModel()

    def learn(self, folder: str, name: str) -> None:
        """The anime of a chart, found just now: shown in its column and searched by."""
        self.names[folder] = name
        r = next((i for i, s in enumerate(self.songs) if s["folder"] == folder), -1)
        if name and r >= 0:
            self.songs[r]["_anime_name"] = name
            self.songs[r]["_anime_search"] = " ".join((name, *self.other_names(name)))
            self.songs[r]["_search"] += " " + fold(self.songs[r]["_anime_search"])
            self.dataChanged.emit(self.index(r, 0), self.index(r, len(COLUMNS) - 1))

    def rowCount(self, parent=QModelIndex()):
        return 0 if parent.isValid() else len(self.songs)

    def columnCount(self, parent=QModelIndex()):
        return len(COLUMNS)

    def headerData(self, section, orientation, role=Qt.DisplayRole):
        if orientation == Qt.Horizontal and role == Qt.DisplayRole:
            return tr_live(COLUMNS[section])
        return None

    def _cover(self, s: dict) -> QPixmap | None:
        key = s["folder"]
        if key not in self._covers:
            pm = None
            if s["cover_file"]:
                p = QPixmap(os.path.join(s["folder"], s["cover_file"]))
                if not p.isNull():
                    pm = p.scaled(34, 34, Qt.KeepAspectRatioByExpanding, Qt.SmoothTransformation)
            if pm is None:  # no picture in the folder: the cover drawn by the program (never an empty square)
                from .song_cell import stand_in_cover

                drawn = QPixmap(stand_in_cover(s.get("name") or s.get("folder_name", "")))
                if not drawn.isNull():
                    pm = drawn.scaled(34, 34, Qt.KeepAspectRatioByExpanding, Qt.SmoothTransformation)
            self._covers[key] = pm
        return self._covers[key]

    def data(self, index, role=Qt.DisplayRole):
        if not index.isValid():
            return None
        s, c = self.songs[index.row()], index.column()
        if role == Qt.DecorationRole and c == 1:
            return self._cover(s)
        if role == Qt.DecorationRole and c == 5 and s["length_ms"]:
            return icon_pixmap("clock", tc(self.theme, "text2"), 14)
        if role == Qt.UserRole:  # sort key
            name = self.names.get(s["folder"], "").lower()
            return [int(self.is_fav(s)), s.get("_added", 0.0), s["name"].lower(), s["artist"].lower(),
                    s["album"].lower(), s["length_ms"], SEVERITY_ORDER.get(s["_worst"], 3), len(s["guitar_diffs"]),
                    s["total_size"], s["year"],
                    # by anime: the named ones, then the anime with no name yet, then the rest
                    f"{0 if name else 1 if s["folder"] in self.anime else 2} {name} {s["artist"].lower()}"][c]
        if role == Qt.UserRole + 1:
            return s
        if role == Qt.ToolTipRole:
            if c == 1:
                return None  # the cover plays when clicked: obvious, no tip
            if c in (0, 2):  # the whole name (a long one ends in "…"); the grid reads column 0
                return f"{s['name'] or s['folder_name']} — {s['artist'] or '—'}"
            if c == 6:
                return tr("Vídeo: {0} · Letra: {1}").format(tr("sim") if s['video_file'] else tr("não"),
                                                            tr("sim") if s['lyric_count'] else tr("não"))
            if c == 7:
                return "Guitarra: " + (", ".join({"E": "Easy", "M": "Medium", "H": "Hard", "X": "Expert"}[ch]
                                                 for ch in DIFF_LETTERS if ch in s["guitar_diffs"]) or "nenhuma")
        if c == 10 and role == Qt.ForegroundRole:
            return QColor(anime_color(self.theme))
        if role == Qt.TextAlignmentRole and c in (5, 8, 9):
            return int(Qt.AlignVCenter | Qt.AlignLeft)
        if role != Qt.DisplayRole:
            return None
        if c == 2:
            return s["name"] or s["folder_name"]
        if c == 3:
            return s["artist"]
        if c == 4:
            return s["album"]
        if c == 10:
            return self.names.get(s["folder"]) or ("—" if s["folder"] in self.anime else "")
        if c == 5:
            ms = s["length_ms"]
            return f"{ms // 60000}:{ms // 1000 % 60:02d}" if ms else "—"
        if c == 8:
            return format_size(s["total_size"])
        if c == 9:
            return s["year"]
        return None


PILLS = [("", "Todas"), ("fav", "Favoritas"), ("wish", "Favoritos não instalados"), ("novideo", "Sem vídeo"),
         ("nolyrics", "Sem letra"), ("anime", "Anime")]


def pill_ok(pill: str, s: dict, model) -> bool:
    return pill != "wish" and (not pill or (pill == "fav" and model.is_fav(s)) or (pill == "novideo" and not s["video_file"])
            or (pill == "nolyrics" and not s["lyric_count"])
            or (pill == "anime" and s["folder"] in model.anime))


def _many(v) -> frozenset:
    return v if isinstance(v, frozenset) else frozenset([v])


class SongFilter(QSortFilterProxyModel):
    def __init__(self):
        super().__init__()
        self.text = ""
        self.code = ""
        self.group = ""
        self.artist = ""
        self.diff = ""
        self.pill = ""  # "", "fav", "novideo", "nolyrics": the chips above the list
        self.setSortRole(Qt.UserRole)

    def set_filter(self, text: str, code: str, group: str = "", artist: str = "", diff: str = "",
                   pill: str = "") -> None:
        before = self.text

        def put():
            self.text, self.code, self.group = fold(text.strip()), code, group
            self.artist, self.diff, self.pill = artist, diff, pill

        if hasattr(self, "beginFilterChange"):  # Qt >= 6.10
            self.beginFilterChange()
            put()
            self.endFilterChange(QSortFilterProxyModel.Direction.Rows)
        else:
            put()
            self.invalidateRowsFilter()
        if self.sortColumn() >= 0 and self.text != before:
            self.invalidate()  # a search: the closest songs first (lessThan). sort() does nothing for the same column

    def lessThan(self, left, right):  # noqa: N802 (Qt API)
        if self.text:  # searching: exactly as typed, then as a whole word, then starting with it; then the order
            from ..matching.normalize import closeness

            songs = self.sourceModel().songs
            a, b = (closeness(self.text, (s["name"] or s.get("folder_name", ""), s["artist"], s.get("_anime_search", "")))
                    for s in (songs[left.row()], songs[right.row()]))
            if a != b:
                return (a > b) if self.sortOrder() == Qt.DescendingOrder else (a < b)
        return super().lessThan(left, right)

    def filterAcceptsRow(self, row, parent):
        m = self.sourceModel()
        s = m.songs[row]
        if not pill_ok(self.pill, s, m):
            return False
        # each filter may hold several ticked options (a frozenset): a song passes if it matches any of them
        if self.artist and s["artist"] not in _many(self.artist):
            return False
        if self.diff and not any(d in s["guitar_diffs"] for d in _many(self.diff)):
            return False
        if self.code and not any((s["_worst"] == "erro") if c == "sev:erro" else c in s["_codes"]
                                 for c in _many(self.code)):
            return False
        if self.group and genre_group(s) not in _many(self.group):
            return False
        return found_in(self.text, s["_search"]) if self.text else True


def draw_play(p: QPainter, cx: float, cy: float, d: float, strong: bool, ratio: float = 1.0) -> None:
    """The round purple play button drawn on a cover (a click on it plays the song)."""
    from PySide6.QtGui import QLinearGradient

    rect = QRectF(cx - d / 2, cy - d / 2, d, d)
    g = QLinearGradient(rect.topLeft(), rect.bottomRight())  # same purple as the card's main button
    g.setColorAt(0, QColor("#8B5CF6" if strong else "#7C3AED"))
    g.setColorAt(1, QColor("#C084FC" if strong else "#A855F7"))
    p.setPen(QPen(QColor(255, 255, 255, 70), 1))
    p.setBrush(g)
    p.drawEllipse(rect.adjusted(0.5, 0.5, -0.5, -0.5))
    s = int(d * 0.42)
    p.drawPixmap(int(cx - s / 2 + d * 0.04), int(cy - s / 2), icon_pixmap("play", "#FFFFFF", s, ratio, 2.5))


class GridDelegate(QStyledItemDelegate):
    """Grid mode: cover, title, artist and a status badge; covers come from a shared async cache."""

    TILE = 168

    def __init__(self, theme: str, covers: CoverCache, view: QListView):
        super().__init__(view)
        self.theme, self.covers, self.view = theme, covers, view

    cell_w = TILE + 16  # widened by GridView so the columns fill the row

    def sizeHint(self, option, index):
        return QSize(self.cell_w, self.TILE + 62)

    on_play = None  # LibraryPage: a click on the cover's play button

    def play_rect(self, r) -> QRectF:
        x, y, t = r.x() + (r.width() - self.TILE) // 2, r.y() + 6, self.TILE
        return QRectF(x + 8, y + t - 50, 42, 42)

    def editorEvent(self, ev, model, option, index):
        from PySide6.QtCore import QEvent

        if (ev.type() == QEvent.MouseButtonRelease and ev.button() == Qt.LeftButton and self.on_play
                and self.play_rect(option.rect).contains(ev.position())):
            s = index.data(Qt.UserRole + 1)
            if s:
                self.on_play(s)
                return True
        return super().editorEvent(ev, model, option, index)

    def paint(self, p: QPainter, option, index):
        s = index.data(Qt.UserRole + 1)
        if not s:
            return
        p.save()
        p.setRenderHint(QPainter.Antialiasing)
        p.setRenderHint(QPainter.SmoothPixmapTransform)
        r = option.rect
        x, y, t = r.x() + (r.width() - self.TILE) // 2, r.y() + 6, self.TILE
        sel = bool(option.state & QStyle.State_Selected)
        hover = bool(option.state & QStyle.State_MouseOver)
        if sel or hover:
            bg = QColor(tc(self.theme, "primary" if sel else "surface2"))
            bg.setAlpha(120 if sel else 150)
            p.setPen(Qt.NoPen)
            p.setBrush(bg)
            p.drawRoundedRect(QRectF(r.adjusted(2, 0, -2, -2)), 12, 12)
        if option.state & QStyle.State_HasFocus:  # keyboard position, also when not selected
            p.setPen(QColor(tc(self.theme, "violet")))
            p.setBrush(Qt.NoBrush)
            p.drawRoundedRect(QRectF(r.adjusted(2, 0, -3, -3)), 12, 12)
        cover = QRectF(x, y, t, t)
        path = QPainterPath()
        path.addRoundedRect(cover, 10, 10)
        p.setClipPath(path)
        cp = cover_path(s)  # (a drawn cover when the folder has none)
        img = self.covers.get(cp) if cp else None
        if img is not None and not img.isNull():
            side = min(img.width(), img.height())
            p.drawImage(cover, img, QRectF((img.width() - side) / 2, (img.height() - side) / 2, side, side))
        else:
            p.fillRect(cover, QColor(tc(self.theme, "surface2")))
            size = int(t * 0.34)
            p.drawPixmap(int(x + (t - size) / 2), int(y + (t - size) / 2),
                         icon_pixmap("music", tc(self.theme, "text2"), size, self.view.devicePixelRatioF(), 1.5))
        p.setClipping(False)
        if hover or sel:  # play straight from the cover
            pr = self.play_rect(r)
            draw_play(p, pr.center().x(), pr.center().y(), pr.width(), hover, self.view.devicePixelRatioF())
        bad = s.get("_worst") == "erro"
        d = 24
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(tc(self.theme, "error" if bad else "success")))
        p.drawEllipse(QRectF(x + t - d - 6, y + t - d - 6, d, d))
        p.drawPixmap(int(x + t - d - 2), int(y + t - d - 2),
                     icon_pixmap("circle-alert" if bad else "check", "#FFFFFF", 16, self.view.devicePixelRatioF(), 2.5))
        f = QFont(option.font)
        f.setWeight(QFont.DemiBold)
        p.setFont(f)
        p.setPen(QColor(tc(self.theme, "text")))
        title = p.fontMetrics().elidedText(s["name"] or s["folder_name"], Qt.ElideRight, t)
        p.drawText(QRectF(x, y + t + 8, t, 20), Qt.AlignLeft | Qt.AlignVCenter, title)
        f.setWeight(QFont.Normal)
        p.setFont(f)
        p.setPen(QColor(tc(self.theme, "text2")))
        sub = p.fontMetrics().elidedText(s["artist"] or "—", Qt.ElideRight, t)
        p.drawText(QRectF(x, y + t + 28, t, 20), Qt.AlignLeft | Qt.AlignVCenter, sub)
        p.restore()


class ListDelegate(QStyledItemDelegate):
    """List mode: the heart, the Vídeo/Letra/problem chips and the E M H X chips, drawn like small buttons."""

    def __init__(self, theme: str, parent=None):
        super().__init__(parent)
        self.theme = theme

    def _chip(self, p: QPainter, x: float, cy: float, text: str, fg: str, ic: str = "", check: str = "",
              dim: bool = False) -> float:
        f = QFont(p.font())
        f.setPixelSize(12)
        f.setBold(len(text) == 1)
        p.setFont(f)
        tw = p.fontMetrics().horizontalAdvance(text)
        w = 16 + tw + (18 if ic else 0) + (14 if check else 0)
        r = QRectF(x, cy - 12, w, 24)
        p.setPen(QColor(tc(self.theme, "border")))
        p.setBrush(QColor(tc(self.theme, "surface2" if not dim else "surface")))
        p.drawRoundedRect(r, 12, 12)
        tx = x + 8
        if ic:
            p.drawPixmap(int(tx), int(cy - 7), icon_pixmap(ic, fg, 14))
            tx += 18
        p.setPen(QColor(tc(self.theme, "disabled") if dim else (fg if len(text) == 1 else tc(self.theme, "text"))))
        p.drawText(QRectF(tx, cy - 12, tw + 2, 24), Qt.AlignVCenter | Qt.AlignLeft, text)
        if check:
            p.drawPixmap(int(tx + tw + 2), int(cy - 6), icon_pixmap("check", check, 12))
        return x + w + 6

    def helpEvent(self, ev, view, opt, index):
        if index.column() == 7:  # the four small squares in words
            from PySide6.QtWidgets import QToolTip

            s = index.data(Qt.UserRole + 1) or {}
            names = {"E": "Fácil", "M": "Médio", "H": "Difícil", "X": "Expert"}
            QToolTip.showText(ev.globalPos(), "  ".join(
                f"{tr(names[ch])} {'✓' if ch in s.get('guitar_diffs', '') else '—'}" for ch in DIFF_LETTERS), view)
            return True
        if index.column() == 0:  # list mode only: the heart says what a click does
            from PySide6.QtWidgets import QToolTip

            fav = index.model().sourceModel().is_fav(index.data(Qt.UserRole + 1))
            QToolTip.showText(ev.globalPos(), "Favorita: clique para tirar" if fav else "Marcar como favorita", view)
            return True
        return super().helpEvent(ev, view, opt, index)

    def paint(self, p: QPainter, opt, index) -> None:
        c = index.column()
        if c == 1:  # the cover, and the play button beside it (never over it): one click plays
            super().paint(p, opt, index)
            if opt.state & (QStyle.State_MouseOver | QStyle.State_Selected):
                p.save()
                p.setRenderHint(QPainter.Antialiasing)
                r = opt.rect
                draw_play(p, r.right() - 16, r.center().y(), 24, bool(opt.state & QStyle.State_MouseOver))
                p.restore()
            return
        if c not in (0, 6, 7):
            return super().paint(p, opt, index)
        s = index.data(Qt.UserRole + 1)
        self.initStyleOption(opt, index)
        opt.text = ""
        opt.icon = type(opt.icon)()
        opt.widget.style().drawControl(QStyle.CE_ItemViewItem, opt, p, opt.widget)  # background/selection only
        p.save()
        p.setRenderHint(QPainter.Antialiasing)
        r, cy = opt.rect, opt.rect.center().y()
        if c == 0:
            fav = index.model().sourceModel().is_fav(s) if hasattr(index.model(), "sourceModel") else False
            pm = icon_pixmap("heart-filled" if fav else "heart", HEART_ON if fav else tc(self.theme, "text2"), 18)
            p.drawPixmap(r.center().x() - 9, cy - 9, pm)
        elif c == 6:
            x = r.left() + 4
            if s["video_file"]:
                x = self._chip(p, x, cy, tr("Vídeo"), tc(self.theme, "success"), "video")
            if s["lyric_count"]:
                x = self._chip(p, x, cy, tr("Letra"), tc(self.theme, "text2"), "file-text")
        else:
            # E M H X as four small squares side by side: filled in the difficulty's colour when the chart has
            # it, faint when it does not (the tip under the mouse says each one in words)
            f = QFont(p.font())
            f.setPixelSize(11)
            f.setBold(True)
            p.setFont(f)
            x, side = r.left() + 4, 20
            for ch in DIFF_LETTERS:
                has = ch in s["guitar_diffs"]
                col = QColor(tc(self.theme, DIFF_COLORS[ch]))
                box = QRectF(x, cy - side / 2, side, side)
                fill = QColor(col)
                fill.setAlpha(70 if has else 0)
                p.setBrush(fill)
                edge = QColor(col if has else tc(self.theme, "border"))
                p.setPen(edge)
                p.drawRoundedRect(box, 5, 5)
                p.setPen(QColor(col if has else tc(self.theme, "disabled")))
                p.drawText(box, Qt.AlignCenter, ch)
                x += side + 3
        p.restore()


class GridView(QListView):
    """Icon grid whose cells stretch so the tiles fill the width instead of leaving a strip on the right."""

    def resizeEvent(self, ev):
        d, sp = self.itemDelegate(), self.spacing()
        if isinstance(d, GridDelegate):
            vw = self.viewport().width() - sp - 14  # room for the scroll bar, which may appear after this layout
            cols = max(1, vw // (d.TILE + 16 + sp))
            cell = vw // cols - sp
            if cell != d.cell_w:
                d.cell_w = cell
                self.scheduleDelayedItemsLayout()
        super().resizeEvent(ev)


class LibraryPage(QWidget):
    scan_requested = Signal()
    edit_requested = Signal(dict)
    titlefix_requested = Signal(list)
    animelast_requested = Signal(list)
    lyrics_requested = Signal(list)
    bulk_open = Signal(str, list)  # Ações em massa: (videos | lyrics | fill | compress, songs) → that tab, ticked
    selection_changed = Signal(int)
    repair_requested = Signal(dict)
    play_requested = Signal(dict)
    favorite_toggled = Signal(str, bool)  # folder name, now favourite
    artist_requested = Signal(str)  # the artist on the card: every chart of that artist
    album_requested = Signal(str, str)  # album, artist: every song of that album
    fill_requested = Signal(list)  # songs: create the missing difficulties
    regen_requested = Signal(dict)  # a chart the AI made: make it again, picking the audio by hand
    info_requested = Signal(dict)  # double click: the song's card
    video_requested = Signal(str)  # folder: download its video in the Vídeos tab
    video_shown = Signal(str)  # folder: "Vídeo instalado" opens the Vídeos tab with this song ticked
    videos_requested = Signal(list)  # songs: download their videos (bulk, from the filtered/selected list)
    delete_requested = Signal(dict)  # Excluir chart (after a double confirmation)
    compress_requested = Signal(list)  # songs: make their videos smaller (bulk)

    SORTS = [("Data de adição", 1), ("Artista", 3), ("Título", 2), ("Álbum", 4), ("Anime", 10), ("Duração", 5),
             ("Situação", 6), ("Favoritas", 0), ("Tamanho", 8), ("Ano", 9)]
    DESC_FIRST = (0, 1, 8)  # newest, favourites and biggest first

    def __init__(self, theme: str):
        super().__init__()
        self.theme = theme
        self.model = SongModel(theme)
        self.proxy = SongFilter()
        self.proxy.setSourceModel(self.model)
        self.covers = CoverCache(size=GridDelegate.TILE * 2, limit=150)  # ~68 MB at most, about 6 screens of tiles
        self.busy = ""
        self._selected: dict | None = None

        title = QLabel(tr("Minha Biblioteca"))
        title.setObjectName("PageTitle")
        self.counter = QLabel("")
        self.counter.setStyleSheet(f"background: {tc(theme, 'surface2')}; border: 1px solid {tc(theme, 'border')};"
                                   f" border-radius: 12px; padding: 3px 12px; color: {tc(theme, 'text2')};")
        self.search = QLineEdit(placeholderText=tr("Pesquisar por título, artista, anime, álbum, charter ou pasta…"))
        self.search.setClearButtonEnabled(True)
        self.search.addAction(icon("search", tc(theme, "text2"), 16), QLineEdit.LeadingPosition)
        self.filter = MultiCombo()
        self.filter.addItem(tr("Todas as situações"), "")
        self.filter.addItem(tr("Com erro (o jogo rejeita)"), "sev:erro")
        for code, (_, label) in ISSUES.items():
            self.filter.addItem(label, code)
        self.genre = MultiCombo()
        for key, label in GROUPS:
            self.genre.addItem(tr("Todos os gêneros") if key == "all" else tr(label), "" if key == "all" else key)
        self.genre.setToolTip(tr("Pelo gênero do song.ini (Anime inclui J-Rock e J-Pop)"))
        self.artist = MultiCombo()
        self.artist.addItem(tr("Todos os artistas"), "")
        self.artist.setToolTip(tr("Só as músicas destes artistas (marque um ou mais)"))
        self.diff = MultiCombo()
        self.diff.addItem(tr("Qualquer dificuldade"), "")
        for ch, name in (("E", "Easy"), ("M", "Medium"), ("H", "Hard"), ("X", "Expert")):
            self.diff.addItem(tr('Com {0}').format(name), ch)
        self.diff.setToolTip(tr("Só as músicas que têm uma destas dificuldades de guitarra (marque uma ou mais)"))
        self.sort = QComboBox()
        for label, col in self.SORTS:
            self.sort.addItem(tr('Ordenar por: {0}').format(tr_live(label)), col)
        self.desc = True
        self.order_btn = QPushButton()
        self.order_btn.setObjectName("Chip")
        self.order_btn.setIcon(icon("arrow-up-down", tc(theme, "text2"), 16))
        self.order_btn.setToolTip(tr("Inverter a ordem"))
        self.order_btn.setAccessibleName(tr("Inverter a ordem"))
        self.order_btn.clicked.connect(self._flip_order)
        self.search.textChanged.connect(self._apply)
        self.search.textChanged.connect(lambda _: (self.table.scrollToTop(), self.grid.scrollToTop()))
        for w in (self.filter, self.genre, self.artist, self.diff):
            w.currentIndexChanged.connect(self._apply)
        self.sort.currentIndexChanged.connect(lambda _: self._sort(reset=True))
        self.pills = QButtonGroup(self)
        self.pills.setExclusive(True)
        self.pill_btns: dict[str, QPushButton] = {}
        for code, label in PILLS:
            b = QPushButton(tr_live(label))
            b.setCheckable(True)
            b.setObjectName("Pill")
            b.setCursor(Qt.PointingHandCursor)
            if code == "fav":
                b.setIcon(icon("star", tc(theme, "warning"), 14))
            elif code == "wish":
                b.setIcon(icon("heart", HEART, 14))
                b.setToolTip(tr("Músicas com coração que ainda não estão na biblioteca: ouça, procure a chart ou gere com IA"))
            self.pills.addButton(b)
            self.pill_btns[code] = b
            b.clicked.connect(self._pill_clicked)
        self.pill_btns[""].setChecked(True)
        pv, pb = tc(theme, "violet"), tc(theme, "border")
        self.setStyleSheet(
            f"QPushButton#Pill {{ border: 1px solid {pb}; border-radius: 12px; padding: 4px 14px; min-height: 18px;"
            f" background: {tc(theme, 'surface')}; }}"
            f"QPushButton#Pill:hover {{ border-color: {pv}; }}"
            f"QPushButton#Pill:checked {{ background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 {tc(theme, 'primary')},"
            f" stop:1 {pv}); border-color: {pv}; color: #FFFFFF; }}")
        self.grid_btn = QPushButton()
        self.list_btn = QPushButton()
        for b, ic, tip in ((self.grid_btn, "layout-grid", "Ver em grade (capas)"), (self.list_btn, "list", "Ver em lista")):
            b.setCheckable(True)
            b.setIcon(icon(ic, tc(theme, "text2"), 18, active="#FFFFFF"))
            b.setToolTip(tip)
            b.setAccessibleName(tip)
            b.setObjectName("Chip")
        views = QButtonGroup(self)
        views.addButton(self.grid_btn)
        views.addButton(self.list_btn)
        seg = QFrame()
        seg.setObjectName("Segmented")
        sl = QHBoxLayout(seg)
        sl.setContentsMargins(3, 3, 3, 3)
        sl.setSpacing(2)
        sl.addWidget(self.grid_btn)
        sl.addWidget(self.list_btn)
        self.grid_btn.clicked.connect(lambda: self.set_view("grid"))
        self.list_btn.clicked.connect(lambda: self.set_view("list"))

        self.lyrics_btn = QPushButton(tr("Adicionar letras"))
        self.lyrics_btn.setToolTip(tr("Procura a letra sincronizada no LRCLIB e grava no chart (em romaji quando é japonês\n"
                                   "ou chinês). Usa as selecionadas, ou todas sem letra se nenhuma estiver selecionada.\n"
                                   "Só envia título, artista e duração."))
        self.lyrics_btn.clicked.connect(self._lyrics)
        self.bar = QProgressBar()
        self.bar.hide()
        self.cancel_btn = QPushButton(tr("Cancelar"))
        self.cancel_btn.hide()

        # list mode
        self.table = QTableView()
        self.table.setModel(self.proxy)
        self.table.setSortingEnabled(True)
        self.table.sortByColumn(1, Qt.DescendingOrder)
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.ExtendedSelection)
        self.table.setAlternatingRowColors(True)
        self.table.setShowGrid(False)
        self.table.setWordWrap(True)  # a long title: two lines in the row, never wider
        self.table.verticalHeader().hide()
        self.table.verticalHeader().setDefaultSectionSize(44)
        self.table.setIconSize(QSize(34, 34))
        h = self.table.horizontalHeader()
        h.setDefaultAlignment(Qt.AlignLeft | Qt.AlignVCenter)  # titles right above their column
        h.setSectionResizeMode(QHeaderView.Interactive)
        h.setMinimumSectionSize(36)
        for col, w in enumerate((38, 80, 220, 160, 170, 74, 150, 96, 80, 55, 150)):
            self.table.setColumnWidth(col, w)
        h.setSortIndicatorShown(True)  # click a title to sort A→Z / Z→A (the arrow shows which)
        from .widgets import FitColumns, _SortHints

        state = {"col": -1}
        h._sort_hints = _SortHints(h, state, (0, 1))  # the faint ⇅ on every title that sorts; full titles
        h.sortIndicatorChanged.connect(lambda col, _o: state.update(col=col))
        # sorted by a column with no title (the date added, chosen in "Ordenar por"): no arrow over the covers
        h.sortIndicatorChanged.connect(lambda col, _o: h.setSortIndicatorShown(col not in (0, 1)))
        h.setSortIndicatorShown(h.sortIndicatorSection() not in (0, 1))
        # Título, Artista and Álbum share what is left: every column in sight, no sideways bar (until dragged)
        self._fit = FitColumns(self.table, {2: 3, 3: 2, 4: 2, 10: 2}, minimum=90, drop=(4,))
        h.moveSection(10, 5)  # Anime right after Álbum
        self.table.setColumnHidden(8, True)  # Tamanho and Ano: still sortable, shown in the details
        self.table.setColumnHidden(9, True)
        self.table.setItemDelegate(ListDelegate(theme, self.table))
        self.table.setMouseTracking(True)
        self.table.clicked.connect(self._cell_clicked)
        p1, p2 = tc(theme, "primary"), tc(theme, "violet")
        self.table.setStyleSheet(
            f"QTableView::item:selected {{ background: {p1}; color: #FFFFFF;"
            f" border-top: 1px solid {p2}; border-bottom: 1px solid {p2}; }}")
        self.table.selectionModel().selectionChanged.connect(self._show_details)

        # grid mode: same proxy model, virtualised (uniform item sizes)
        self.grid = GridView()
        self.grid.setModel(self.proxy)
        self.grid.setViewMode(QListView.IconMode)
        self.grid.setResizeMode(QListView.Adjust)
        self.grid.setMovement(QListView.Static)
        self.grid.setUniformItemSizes(True)
        self.grid.setSpacing(6)
        self.grid.setMouseTracking(True)
        self.grid.setSelectionMode(QAbstractItemView.ExtendedSelection)
        self.grid.setSelectionBehavior(QAbstractItemView.SelectRows)  # a left click selects the song: its card
        self.grid.setSelectionModel(self.table.selectionModel())  # one selection for both views
        self.grid_delegate = GridDelegate(theme, self.covers, self.grid)
        self.grid_delegate.on_play = lambda s: self.play_requested.emit(s)
        self.grid.setItemDelegate(self.grid_delegate)
        # a solid background (the page's colour): a transparent grid let the previous screen (the wishlist table)
        # stay visible behind the covers on Windows
        self.grid.setStyleSheet(f"QListView {{ background: {tc(theme, 'bg')}; border: none; }}")
        self.grid.viewport().setAutoFillBackground(True)
        self.covers.ready.connect(lambda _: self.grid.viewport().update())
        for v in (self.table, self.grid):
            v.setContextMenuPolicy(Qt.CustomContextMenu)
            v.customContextMenuRequested.connect(lambda pos, view=v: self._context_menu(view, pos))
        self.views = QStackedWidget()
        self.views.addWidget(self.grid)
        self.views.addWidget(self.table)
        from .song_cell import UnchartedTable

        self.wish = UnchartedTable(theme, "Músicas com coração que ainda não estão na biblioteca. Clique em uma para "
                                          "ver o cartão; marque e procure a chart online ou gere com IA.")
        self.views.addWidget(self.wish)

        # details: only while something is selected
        self.details = QTextBrowser()
        self.details.setOpenExternalLinks(False)
        self.open_btn = QPushButton(tr("Abrir pasta"))
        self.open_btn.setIcon(icon("folder-open", tc(theme, "text"), 16))
        self.open_btn.setEnabled(False)
        self.open_btn.clicked.connect(self._open_folder)
        self.play_btn = QPushButton(tr("Ouvir"))
        self.play_btn.setIcon(icon("play", tc(theme, "text"), 16))
        self.play_btn.setEnabled(False)
        self.play_btn.clicked.connect(lambda: self._selected and self.play_requested.emit(self._selected))
        self.edit_btn = QPushButton(tr("Editar metadados"))
        self.edit_btn.setEnabled(False)
        self.edit_btn.clicked.connect(lambda: self._selected and self.edit_requested.emit(self._selected))
        self.repair_btn = QPushButton(tr("Consertar notas sobrepostas"))
        self.repair_btn.setToolTip(tr("O jogo rejeita um notes.mid com uma nota que começa antes da anterior (mesma "
                                   "altura) terminar.\nO conserto encerra a nota anterior nesse ponto; nenhuma nota "
                                   "é removida. Com prévia antes."))
        self.repair_btn.setVisible(False)
        self.repair_btn.clicked.connect(lambda: self._selected and self.repair_requested.emit(self._selected))
        self.side = QFrame()
        self.side.setFixedWidth(PANEL_W + 8)  # + its left margin
        rl = QVBoxLayout(self.side)
        rl.setContentsMargins(8, 6, 0, 0)  # 6: the grid's spacing above the first cover: the card's top is its top
        # one song: the card (cover, facts, difficulty tiles, actions); several: the short summary
        self.card = SongCard(theme)
        self.card.artist_clicked.connect(self.artist_requested)
        self.card.fav_toggled.connect(self._card_fav)
        self.card.set_closable(self.close_card)  # × on the card: the card starts level with the covers
        self.card_scroll = CardBox(self.card)  # the whole card, no scroll bar
        rl.addWidget(self.card_scroll, 1, Qt.AlignTop)  # on the grid's top line, never centred in the height
        rl.addWidget(self.details, 1)
        # the actions live on the card; these buttons keep the logic (the card's buttons click them)
        self.video_btn = video_button(theme)
        self.video_btn.clicked.connect(lambda: self._selected and self.video_requested.emit(self._selected["folder"]))
        keep = QWidget(self.side)  # never shown: these old buttons must not float over the card
        keep.hide()
        for b in (self.play_btn, self.edit_btn, self.repair_btn, self.open_btn, self.video_btn):
            b.setParent(keep)
            b.hide()
        self.side.hide()

        split = self.split = QSplitter()
        split.setChildrenCollapsible(False)
        split.addWidget(self.views)
        split.addWidget(self.side)
        split.setStretchFactor(0, 3)
        split.setStretchFactor(1, 1)
        split.setSizes([900, 380])

        tools = QHBoxLayout()
        tools.setSpacing(8)
        from PySide6.QtWidgets import QMenu

        self.bulk_btn = QPushButton(tr("Ações em massa"))
        self.bulk_btn.setIcon(icon("sparkles", tc(theme, "text"), 16))
        self.bulk_btn.setToolTip(tr("Para as músicas selecionadas (duas ou mais) ou, sem seleção, todas as que os "
                                 "filtros mostram."))
        self.bulk_menu = QMenu(self.bulk_btn)
        self.bulk_menu.aboutToShow.connect(self._fill_bulk_menu)
        self.bulk_btn.setMenu(self.bulk_menu)
        tools.addWidget(self.search, 1)
        # the less used filters (genre, artist, difficulty) wait behind one button, like Spotify or Apple Music
        self.filters_btn = QPushButton(tr("Filtros"))
        self.filters_btn.setObjectName("Ghost")
        self.filters_btn.setIcon(icon("sliders-horizontal", tc(theme, "text"), 16))
        self.filters_btn.setCheckable(True)
        self.filters_btn.setToolTip(tr("Gênero, artista e dificuldade"))
        tools.addWidget(self.filters_btn)
        tools.addWidget(self.bulk_btn)  # here, the pills below have room for one line
        tools.addWidget(self.lyrics_btn)
        self.lyrics_btn.hide()  # lives in "Ações em massa" now: fewer buttons on screen
        tools.addWidget(self.bar)
        tools.addWidget(self.cancel_btn)
        # the quick views as pills, and on the same line the bulk actions, saying what they act on
        self.filters_row = QWidget()
        pr = QHBoxLayout(self.filters_row)
        pr.setContentsMargins(0, 0, 0, 0)
        pr.setSpacing(16)
        pills = QWidget()
        fr = FlowLayout(pills, 10)  # wraps in narrow windows instead of cutting the labels
        pills.setContentsMargins(0, 3, 0, 0)  # level with the middle of the taller button beside them
        for b in self.pill_btns.values():
            fr.addWidget(b)
        pr.addWidget(pills, 1)
        # its own button, not an item of that menu: people have to find it. It also makes Japanese titles readable
        self.anime_btn = QPushButton(tr("Juntar animes no fim da lista"))
        self.anime_btn.setObjectName("Primary")
        self.anime_btn.setIcon(icon("list-music", "#FFFFFF", 16))
        self.anime_btn.setToolTip(tr("No jogo, os animes saem do meio das outras e ficam todos juntos no fim da lista."))
        self.anime_btn.clicked.connect(lambda: self._anime_last())
        pr.insertWidget(0, self.anime_btn, 0, Qt.AlignTop)  # first of the line, before the pills
        self.more_filters = QWidget()  # opened by "Filtros"
        mf = QHBoxLayout(self.more_filters)
        mf.setContentsMargins(0, 0, 0, 0)
        for w in (self.genre, self.artist, self.diff):
            w.setMinimumWidth(170)
            w.setMaximumWidth(230)
            mf.addWidget(w)
        self.filter.setParent(self)  # "Todas as situações": out of the screen (other tabs still open the library
        self.filter.hide()           # on a problem through it)
        clear = QPushButton(tr("Limpar filtros"))
        clear.setObjectName("Link")
        clear.clicked.connect(lambda: self.show_filter(""))
        mf.addWidget(clear)
        mf.addStretch(1)
        self.more_filters.hide()
        self.filters_btn.toggled.connect(self.more_filters.setVisible)

        self.body = QWidget()
        self.anime_view: QWidget | None = None  # "Juntar animes…" open in place of the list
        self.pages = QStackedLayout(self)
        self.pages.addWidget(self.body)
        lay = QVBoxLayout(self.body)
        lay.setContentsMargins(40, 14, 40, 8)
        lay.setSpacing(10)
        head = QHBoxLayout()
        head.setSpacing(10)
        head.addWidget(title)
        head.addWidget(self.counter, 0, Qt.AlignVCenter)
        # beside the title: what the program saves (charts, videos, lyrics) is read again by itself; this is for
        # songs copied to the folder by hand
        self.rescan_btn = QPushButton()  # an icon only: rarely needed
        self.rescan_btn.setObjectName("Chip")
        self.rescan_btn.setAccessibleName(tr("Reescanear biblioteca"))
        self.rescan_btn.setIcon(icon("refresh-cw", tc(theme, "text"), 16))
        self.rescan_btn.setToolTip(tr("Lê a pasta da biblioteca de novo (só leitura). O que o programa salva já aparece "
                                   "sozinho; use para músicas copiadas para a pasta por fora."))
        self.rescan_btn.clicked.connect(self.scan_requested)
        head.addStretch()
        self.rescan_btn.setParent(self)  # off screen: the round arrow (F5) at the top reads the library again
        self.rescan_btn.hide()
        head.addWidget(seg)
        head.addWidget(self.sort)
        head.addWidget(self.order_btn)
        lay.addLayout(head)
        lay.addLayout(tools)
        lay.addWidget(self.more_filters)
        lay.addWidget(self.filters_row)
        lay.addWidget(split, 1)
        self.details.setHtml(self._empty_html())
        self.set_view("grid")

    def show_anime(self, view: QWidget) -> None:
        self.close_anime()
        self.close_card()
        self.anime_view = view
        view.row.addWidget(self.side)  # the library's own card, with everything it does, beside this list
        self.side.layout().setContentsMargins(8, 0, 0, 0)
        view.chart_clicked.connect(lambda s: self._card_of(s["folder"]))
        self.pages.addWidget(view)
        self.pages.setCurrentWidget(view)

    def close_anime(self) -> None:
        """Back to the list of charts."""
        view, self.anime_view = self.anime_view, None
        if view is not None:
            view.stop()
            self.side.hide()
            self.split.addWidget(self.side)
            self.split.setSizes([900, 380])
            self.set_view(self.view_mode)  # (the card's top line)
            self.pages.setCurrentWidget(self.body)
            self.pages.removeWidget(view)
            view.hide()
            view.deleteLater()

    def _card_of(self, folder: str) -> None:
        """The card of a chart clicked in "Juntar animes" (it may be out of the library's own filters)."""
        s = next((s for s in self.model.songs if s["folder"] == folder), None)
        if s is None:
            self.close_card()
            return
        self._selected = s
        self.repair_btn.setVisible(self._can_repair(s))
        self.details.hide()
        self.card_scroll.show()
        self.side.show()
        self.anime_view.show_card_side(True, folder)
        self.show_card(s)

    # ------------------------------------------------------------ view and filters

    def set_view(self, mode: str) -> None:
        self.view_mode = mode
        (self.grid_btn if mode == "grid" else self.list_btn).setChecked(True)
        self.views.setCurrentWidget(self.grid if mode == "grid" else self.table)
        self.side.layout().setContentsMargins(8, 6 if mode == "grid" else 0, 0, 0)  # card top = first cover / table top

    def _flip_order(self) -> None:
        self.desc = not self.desc
        self._sort()

    def _sort(self, reset: bool = False) -> None:
        col = self.sort.currentData()
        if reset:
            self.desc = col in self.DESC_FIRST
        self.table.sortByColumn(col, Qt.DescendingOrder if self.desc else Qt.AscendingOrder)

    def _empty_html(self) -> str:
        return tr("<p style='color:{0}'>Selecione uma música para ver os detalhes.</p>").format(color(self.theme, 'muted'))

    def set_songs(self, songs: list[dict]) -> None:
        keep = (self._selected or {}).get("folder")  # the open card stays open, with the song's new state
        self.model.set_songs(songs)
        cur = self.artist.currentData()
        self.artist.blockSignals(True)
        self.artist.clear()
        self.artist.addItem(tr("Todos os artistas"), "")
        for a in sorted({s["artist"] for s in songs if s["artist"]}, key=str.lower):
            self.artist.addItem(a, a)
        self.artist.set_selected(cur or set())
        self.artist.blockSignals(False)
        self._apply()
        if self.anime_view is not None:  # its list and its card follow what changed (a chart deleted, edited…)
            self.anime_view.load(self.anime_rows())
            if keep:
                self._card_of(keep)
        elif keep:
            self.select_folder(keep)

    def select_folder(self, folder: str) -> bool:
        """Selects that song's row again (after a rescan) so its card shows what changed (Vídeo instalado ✓)."""
        for r in range(self.proxy.rowCount()):
            s = self.proxy.data(self.proxy.index(r, 0), Qt.UserRole + 1)
            if s and s.get("folder") == folder:
                self.table.selectRow(r)
                self._selected = s
                self.show_card(s)
                return True
        return False

    def set_favorites(self, folders) -> None:
        self.model.favorites = set(folders)
        self._apply()

    def _cell_clicked(self, idx) -> None:
        if idx.column() == 0:  # the heart
            src = self.proxy.mapToSource(idx)
            on = self.model.toggle_fav(src.row())
            self.favorite_toggled.emit(self.model.songs[src.row()]["folder_name"], on)
            self._apply()
        elif idx.column() == 1:  # the cover: listen
            self.play_requested.emit(self.model.songs[self.proxy.mapToSource(idx).row()])
        elif idx.column() in (3, 4) and over_text(self.table, idx):  # artist / album: only on the name itself
            s = self.model.songs[self.proxy.mapToSource(idx).row()]
            if idx.column() == 3 and s.get("artist"):
                self.artist_requested.emit(s["artist"])
            elif idx.column() == 4 and s.get("album"):
                self.album_requested.emit(s["album"], s.get("artist", ""))

    def bulk_targets(self) -> list[dict]:
        """The selected songs (two or more), else every song the filters show."""
        sel = self.selected_songs()
        return sel if len(sel) > 1 else self.visible_songs()

    def _fill_bulk_menu(self) -> None:
        m = self.bulk_menu
        m.clear()
        songs = self.bulk_targets()
        no_video = [s for s in songs if not s.get("video_file")]
        no_lyrics = [s for s in songs if not s.get("lyric_count")]
        partial = [s for s in songs if s.get("guitar_diffs") and s["guitar_diffs"] != "EMHX"]
        big = [s for s in songs if any(i["code"] == "VIDEO_GRANDE" for i in s.get("issues") or ())]
        for label, ic, todo, sig in ((tr("Baixar vídeos ({0} sem vídeo)").format(len(no_video)), "video", no_video,
                                      "videos"),
                                     (tr("Adicionar letras ({0} sem letra)").format(len(no_lyrics)), "mic-vocal", no_lyrics,
                                      "lyrics"),
                                     (tr("Gerar dificuldades que faltam ({0})").format(len(partial)), "sparkles", partial,
                                      "fill"),
                                     (tr("Comprimir vídeos grandes ({0})").format(len(big)), "video", big,
                                      "compress")):
            # nothing starts here: the tab of that job opens with only these songs ticked, to set it up there
            a = m.addAction(icon(ic, tc(self.theme, "text"), 16), label, lambda t=todo, k=sig: self.bulk_open.emit(k, t))
            a.setEnabled(bool(todo))
        m.addSeparator()
        m.addAction(tr('Selecionar todas as {0} filtradas').format(self.proxy.rowCount()), self.table.selectAll)
        # (no mouse tip on the menu: "N charts filtradas" only repeated its last line)

    def set_wishlist(self, tracks: list[dict]) -> None:
        self.wish.set_tracks(tracks)
        self._apply()

    def _pill_clicked(self) -> None:
        """Todas / Favoritas / Sem vídeo / Sem letra start from a clean list: every other filter is cleared."""
        for w in (self.genre, self.artist, self.diff, self.filter, self.search):
            w.blockSignals(True)
        self.search.clear()
        for w in (self.genre, self.artist, self.diff, self.filter):
            w.setCurrentIndex(0)
        for w in (self.genre, self.artist, self.diff, self.filter, self.search):
            w.blockSignals(False)
        self._apply()

    def show_filter(self, code: str) -> None:
        self.close_anime()
        i = self.filter.findData(code)
        self.search.clear()
        self.genre.setCurrentIndex(0)
        self.artist.setCurrentIndex(0)
        self.diff.setCurrentIndex(0)
        self.pill_btns[""].setChecked(True)
        self.filter.setCurrentIndex(max(i, 0))

    def visible_songs(self) -> list[dict]:
        """The songs in the order the list shows them (filters and sorting applied): the player's list."""
        return [self.proxy.data(self.proxy.index(r, 0), Qt.UserRole + 1) for r in range(self.proxy.rowCount())]

    def focus_song(self, song: dict) -> None:
        """Opened from the home page: show this song selected, with its details."""
        self.show_filter("")
        self.search.setText(song.get("name") or song.get("folder_name", ""))
        self._apply()
        for r in range(self.proxy.rowCount()):
            idx = self.proxy.index(r, 0)
            data = self.proxy.data(idx, Qt.UserRole + 1)
            if data and data.get("folder") == song.get("folder"):
                self.table.selectRow(r)
                self.table.scrollTo(idx)
                self.grid.scrollTo(idx)
                break

    def _apply(self) -> None:
        pill = next((c for c, b in self.pill_btns.items() if b.isChecked()), "")
        self.proxy.set_filter(self.search.text(), self.filter.currentData() or "", self.genre.currentData() or "",
                              self.artist.currentData() or "", self.diff.currentData() or "", pill)
        songs = self.model.songs
        on = sum(1 for w in (self.genre, self.artist, self.diff) if w.currentData())
        self.filters_btn.setText(tr("Filtros") + (f" ({on})" if on else ""))  # a filter in use never hides
        for code, label in PILLS:
            n = len(self.wish.tracks) if code == "wish" else sum(1 for s in songs if pill_ok(code, s, self.model))
            self.pill_btns[code].setText(f"{tr_live(label)} ({n:,})".replace(",", "."))
        if pill == "wish":
            self.views.setCurrentWidget(self.wish)
            self.wish.show()
        elif self.views.currentWidget() is self.wish:
            self.set_view(self.view_mode)
        shown, total = self.proxy.rowCount(), self.model.rowCount()
        n = f"{total:,}".replace(",", ".")
        self.counter.setText(tr("{0} músicas").format(n) if shown == total
                             else tr("{0} de {1} músicas").format(f"{shown:,}".replace(",", "."), n))

    def selected_songs(self) -> list[dict]:
        rows = self.table.selectionModel().selectedRows()
        return [self.proxy.data(r, Qt.UserRole + 1) for r in rows]

    def _show_details(self) -> None:
        rows = self.table.selectionModel().selectedRows()
        self.selection_changed.emit(len(rows))
        self.edit_btn.setEnabled(len(rows) == 1)
        self.play_btn.setEnabled(len(rows) == 1)
        self.side.setVisible(len(rows) == 1)  # one click on a song: its card on the right
        self.video_btn.hide()
        self.card_scroll.setVisible(len(rows) == 1)
        self.details.hide()
        if not rows:
            self._selected = None
            self.open_btn.setEnabled(False)
            self.repair_btn.setVisible(False)
            self.details.setHtml(self._empty_html())
            return
        if len(rows) > 1:
            songs = [self.proxy.data(r, Qt.UserRole + 1) for r in rows]
            size = sum(s["total_size"] for s in songs)
            self.details.setHtml(f"<h3>{len(songs)} músicas selecionadas</h3><p>Espaço: {format_size(size)}</p>"
                                 "<p>Em lote: <i>Corrigir títulos para o jogo</i> e <i>Adicionar letras</i> "
                                 "(botões no topo ou clique com o botão direito).</p>")
            self._selected = None
            self.open_btn.setEnabled(False)
            self.repair_btn.setVisible(False)
            return
        s = self.proxy.data(rows[0], Qt.UserRole + 1)
        self._selected = s
        self.repair_btn.setVisible(self._can_repair(s))
        self.open_btn.setEnabled(True)
        self.video_btn.setVisible(not s.get("video_file"))
        self.details.setHtml(self._song_html(s))
        self.show_card(s)

    def open_card(self, s: dict | None = None) -> None:
        """Double click: the song's card on the right (big cover, facts, difficulties, actions)."""
        if s is not None and s is not self._selected:
            rows = [r for r in range(self.proxy.rowCount()) if self.proxy.data(self.proxy.index(r, 0), Qt.UserRole + 1) is s]
            if rows:
                self.table.selectRow(rows[0])
            else:
                self.focus_song(s)
        self._show_details()

    def close_card(self) -> None:
        self.table.clearSelection()
        if self.anime_view is not None:
            self.anime_view.table.clearSelection()
            self._selected = None
            self.side.hide()
            self.anime_view.show_card_side(False)

    def set_working(self, folder: str, what: str = "") -> None:
        """A task runs for this song (what: "Baixando vídeo…"): its card button turns into a ring; "" when done."""
        work = self.__dict__.setdefault("working", {})
        key = (what.split()[0] if what else "")
        for k in [k for k in work if k[0] == folder and (not what or k[1] == key)]:
            del work[k]
        if what:
            work[(folder, key)] = what
        if self._selected and self._selected.get("folder") == folder:
            self.show_card(self._selected)

    def _busy(self, s: dict, kind: str) -> str:
        return self.__dict__.get("working", {}).get((s["folder"], kind), "")

    def card_actions(self, s: dict) -> list[tuple]:
        acts = [("Ouvir", "play", lambda: self.play_requested.emit(s), "primary"),
                ("Abrir pasta", "folder-open", lambda: self._open_folder(s), "")]
        if self._busy(s, "Baixando"):
            acts.append((self._busy(s, "Baixando"), "", None, "busy"))
        elif s.get("video_file"):
            acts.append(("Vídeo instalado", "check", lambda: self.video_shown.emit(s["folder"]), "done"))
        else:
            acts.append(("Adicionar vídeo", "video", lambda: self.video_requested.emit(s["folder"]), ""))
        if self._busy(s, "Gerando"):
            acts.append((self._busy(s, "Gerando"), "", None, "busy"))
        elif s.get("guitar_diffs") and s["guitar_diffs"] != "EMHX":
            acts.append(("Completar dificuldades com IA", "sparkles", lambda: self.fill_requested.emit([s]), ""))
        from ..generate.chartgen import is_ai_song

        if is_ai_song(s):  # the AI may have used the wrong audio: again, choosing it this time
            acts.append(("Gerar de novo escolhendo o áudio", "refresh-cw", lambda: self.regen_requested.emit(s), ""))
        if not s.get("lyric_count"):
            acts.append(("Adicionar letra", "mic-vocal", lambda: self.lyrics_requested.emit([s]), ""))
        if self._can_repair(s):
            acts.append(("Consertar notas sobrepostas", "activity", lambda: self.repair_requested.emit(s), ""))
        acts.append(("Editar metadados", "settings", lambda: self.edit_requested.emit(s), ""))
        acts.append(("Excluir chart", "trash-2", lambda: self.delete_requested.emit(s), "danger"))
        return acts

    def show_card(self, s: dict) -> None:
        import datetime

        added = datetime.datetime.fromtimestamp(s["_added"]).strftime("%d/%m/%Y") if s.get("_added") else ""
        info = info_from_song(s, added)
        info["fav"] = self.model.is_fav(s)
        info["_folder_name"] = s.get("folder_name", "")  # the player's heart finds this card by it
        self.card.show_info(info, self.card_actions(s))

    def _card_fav(self, on: bool) -> None:
        s = self._selected
        if s and self.model.is_fav(s) != on:
            row = self.model.songs.index(s)
            self.model.toggle_fav(row)
            self.favorite_toggled.emit(s["folder_name"], on)
            self._apply()

    @staticmethod
    def _can_repair(s: dict) -> bool:
        return any(i["code"] == "CHART_INVALIDO" and "sobreposto" in i["message"] for i in s["issues"])

    def _context_menu(self, view, pos) -> None:
        idx = view.indexAt(pos)
        if idx.isValid() and not view.selectionModel().isRowSelected(idx.row(), QModelIndex()):
            self.table.selectRow(idx.row())
        songs = self.selected_songs()
        if not songs:
            return
        m = QMenu(self)
        one = songs[0] if len(songs) == 1 else None
        if one:
            m.addAction(tr("Ouvir"), lambda: self.play_requested.emit(one))
            m.addAction(tr("Editar metadados…"), lambda: self.edit_requested.emit(one))
            m.addAction(tr("Abrir pasta no Explorer"), self._open_folder)
            if self._can_repair(one):
                m.addAction(tr("Consertar notas sobrepostas…"), lambda: self.repair_requested.emit(one))
            m.addSeparator()
        m.addAction(tr('Adicionar letras ({0})').format(len(songs)), self._lyrics)
        m.addAction(tr('Corrigir títulos para o jogo ({0})').format(len(songs)), self._title_fix)
        m.addAction(tr("Juntar no fim da lista do jogo…"), lambda: self._anime_last(True))
        m.exec(view.viewport().mapToGlobal(pos))

    def _song_html(self, s: dict) -> str:
        e = html.escape
        muted = color(self.theme, "muted")
        rows = [("Título original", s.get("original_name", "")), ("Artista original", s.get("original_artist", "")),
                ("Artista", s["artist"]), ("Álbum", s["album"]), ("Ano", s["year"]), ("Gênero", s["genre"]),
                ("Charter", s["charter"]),
                ("Geradas pelo programa", (s.get("ini_values") or {}).get("shum_generated_diffs", "")),
                ("Como foram geradas", (s.get("ini_values") or {}).get("shum_generated_by", "")),
                ("Duração", f"{s['length_ms'] // 60000}:{s['length_ms'] // 1000 % 60:02d}" if s["length_ms"] else ""),
                ("Chart", {"mid": "notes.mid", "chart": "notes.chart"}.get(s["chart_type"], "")),
                ("Instrumentos", ", ".join(f"{k} {v}" for k, v in s["instruments"].items())),
                ("Não jogáveis", ", ".join(s["other_tracks"])),
                ("Letra", f"{s['lyric_count']} sílabas" if s["lyric_count"] else "não"),
                ("Áudio", ", ".join(s["audio_files"])),
                ("Vídeo", f"{s['video_file']} ({format_size(s['video_size'])})" if s["video_file"] else "não"),
                ("Capa", s["cover_file"] or "não"),
                ("Tamanho", f"{format_size(s['total_size'])} em {s['file_count']} arquivos"),
                ("Pasta", s["rel_path"])]
        table = "".join(
            f"<tr><td style='color:{muted};padding-right:10px'>{tr_live(k)}</td><td>{e(str(v))}</td></tr>" for k, v in rows if v
        )
        issues = sorted(s["issues"], key=lambda i: SEVERITY_ORDER[i["severity"]])
        items = "".join(
            f"<li><span style='color:{color(self.theme, i['severity'])}'>{SEV_LABEL[i['severity']] if i['severity'] != 'info' else 'Info'}</span> — {e(i['message'])}</li>"
            for i in issues
        ) or "<li>Nenhum problema encontrado.</li>"
        return (f"<h2 style='margin-bottom:2px'>{e(s['name'] or s['folder_name'])}</h2>"
                f"<table>{table}</table><h3>Diagnóstico</h3><ul>{items}</ul>")

    def _title_fix(self) -> None:
        rows = self.table.selectionModel().selectedRows()
        songs = ([self.proxy.data(r, Qt.UserRole + 1) for r in rows] if rows else
                 [s for s in self.model.songs if "TEXTO_NAO_ASCII" in s["_codes"]])
        self.titlefix_requested.emit(songs)

    def _anime_last(self, asked: bool = False) -> None:
        """The charts picked by hand come ticked: asked for with the right button, or two or more selected (one alone
        may be just being looked at)."""
        sel = self.selected_songs()
        self.open_anime({s["folder"] for s in sel} if asked or len(sel) > 1 else set())

    def open_anime(self, picked: set[str]) -> None:
        self.animelast_requested.emit(self.anime_rows(picked))

    def anime_rows(self, picked: set[str] = frozenset()) -> list[dict]:
        """Every chart goes along: the anime are listed, the others are found by the search."""
        anime = self.model.anime
        names = self.model.names
        return [{**s, "_name": names.get(s["folder"]), "_picked": s["folder"] in picked, "_anime": s["folder"] in anime}
                for s in self.model.songs]

    def _lyrics(self) -> None:
        rows = self.table.selectionModel().selectedRows()
        songs = ([self.proxy.data(r, Qt.UserRole + 1) for r in rows] if rows else
                 [s for s in self.model.songs if not s["lyric_count"]])
        self.lyrics_requested.emit(songs)

    def set_busy(self, what: str, total: int = 0) -> None:
        self.busy = what
        self.bar.setVisible(False)  # the Central's bar below says it: never a second, bare bar on the page
        self.cancel_btn.setVisible(bool(what))
        self.lyrics_btn.setEnabled(not what)
        if what:
            self.bar.setRange(0, total)
            self.bar.setValue(0)
            self.bar.setFormat(f"{tr_live(what)} {tr('%v de %m')}" if total else tr_live(what))

    def fill(self) -> None:
        """Nothing to redraw here: the catalog refresh after a rescan updates the table."""

    def _open_folder(self, s: dict | None = None) -> None:
        s = s if isinstance(s, dict) else self._selected
        if s and Path(s["folder"]).is_dir():
            self.opened = s["folder"]
            if not getattr(self, "quiet_open", False):
                os.startfile(s["folder"])  # opens Explorer; read-only
