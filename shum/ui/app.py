"""Main window."""

from __future__ import annotations

from ..i18n import tr, tr_live

import html
import os
import re
import tempfile
import urllib.parse
import shutil
import time
from html import escape as html_escape
import sys
import threading
import traceback
from pathlib import Path

from PySide6.QtCore import QObject, QPoint, QSize, Qt, QThread, QTimer, Signal, Slot
from PySide6.QtGui import QColor, QCursor, QKeySequence, QPalette, QPixmap, QShortcut
from PySide6.QtWidgets import (
    QApplication, QFileDialog, QFrame, QHBoxLayout, QLabel, QMainWindow, QMessageBox,
    QStackedWidget, QVBoxLayout, QWidget,
)

from .. import APP_NAME, __version__
from ..core.config import Settings, app_data_dir
from ..core.paths import format_size
from ..export.sync import ExportResult, export_report, plan_export, run_export
from ..export.targets import FolderTarget, FtpTarget
from ..library.repair import apply_overlap_fix, plan_overlap_fix
from ..core.safewrite import Journal
from ..db.catalog import Catalog
from ..library.edit import apply_plans
from ..library.scanner import scan_library, scan_one
from ..importers.batch import (auto_choose, auto_report, PENDING, FAILED, IN_LIBRARY, INSTALLED, QUEUED, ImportItem, check_library, describe_install,
                               find_all, install_item)
from ..importers.queue import ImportQueue
from ..importers.spotify import KIND_PT, SpotifyClient, SpotifyError
from ..importers.spotify_public import read_public, track_cover
from ..providers.http import HttpError, get_bytes
from .tasks_page import TasksPage, auto_space_note, save_report
from ..core import tools
from .export_page import ExportPage
from .tools_page import ToolsPage
from .generate_page import GeneratePage
from ..generate.fill import apply_fill, plan_fill
from ..generate.chartgen import (ChartgenError, add_cover, chartgen_info_html, find_chartgen, has_nvidia,
                                 install_generated, is_youtube, run_chartgen)
from ..install.package import install_package
from ..matching.finder import FOUND, MISSING, REVIEW, ChartFinder
from ..providers.cache import WebCache
from ..providers.chorus import ChorusEncore
from ..providers.local import LocalLibrary
from ..providers.musicbrainz import MusicBrainz
from ..anime.naming import AnimeNamer
from ..anime.sources import (AniList, AnimeThemes, AnisongDB, ChorusCharts, Jikan, Kitsu, Wikidata, find_themes,
                             parse_anisong, suggest_name, theme_query)
from .anime_page import AnimePage
from .widgets import Toast, over_text, set_button_busy, task_sound
from .import_page import ImportPage, Job, choose_file, load_file_items
from .lyrics_page import LyricsPage
from .videos_page import VideosPage
from ..lyrics.lrclib import LrcLib
from ..lyrics.pipeline import apply_lyrics, find_lyrics, plan_lyrics
from ..media import ffmpeg as ffmpeg_mod
from ..media import pipeline as vpipe
from ..media.encode import preset as vpipe_preset
from ..media.video_search import download_video, find_videos
from ..matching.identify import parse_track
from ..matching.rank import detect_versions
from .edit_dialogs import AnimeLastView, ConfirmDialog, EditMetadataDialog, TitleFixDialog
from .history_page import HistoryPage
from .library_page import LibraryPage
from .pages import DashboardPage, PlannedPage, SettingsPage
from .search_page import InstallWorker, SearchPage, SearchWorker, new_work_dir, remove_work_dir
from .design import SIDEBAR, app_icon, load_fonts, palette
from .home_page import HomePage
from ..explore import random_playlist, to_import_items
from ..providers.base import ChartResult
from ..providers.preview import find_preview, search_tracks, without_charts
from .genre_covers import GenreCovers
from .player import COVER as PLAYER_COVER, MiniPlayer
from .song_cell import UrlImages, play_key
from .shell import GlobalSearch, MainArea, NavBar, NoticeBell, TaskBar, fade_in, round_button
from .theme import stylesheet


class _NavShadow(QWidget):
    """A soft shadow on the right of the side menu while it lies over the page (so it reads as on top)."""

    def __init__(self, parent):
        super().__init__(parent)
        self.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.hide()

    def paintEvent(self, _):
        from PySide6.QtGui import QLinearGradient, QPainter

        p = QPainter(self)
        g = QLinearGradient(0, 0, self.width(), 0)
        g.setColorAt(0.0, QColor(0, 0, 0, 120))
        g.setColorAt(1.0, QColor(0, 0, 0, 0))
        p.fillRect(self.rect(), g)


class _NavFloat(QObject):
    """The side menu as in Windows' own apps (NavigationView, compact mode): a strip of icons beside the pages;
    with the mouse over it, after a short pause, it slides open OVER the page (the page never moves) and slides
    back when the mouse leaves. "Fixar menu aberto" keeps it open beside the pages (saved). A window under 1000 px
    always gets the strip."""

    OPEN_MS, CLOSE_MS = 140, 300  # pauses: a mouse only crossing the strip opens nothing

    def __init__(self, win, slot):
        super().__init__(win)
        from PySide6.QtCore import QEasingCurve, QEvent, QVariantAnimation

        self.win, self.slot, self.open_, self.hold = win, slot, False, False
        self._events = (QEvent.Enter, QEvent.Leave, QEvent.Resize, QEvent.Move)
        self.shadow = _NavShadow(slot.parentWidget())
        self.anim = QVariantAnimation(self, duration=170, easingCurve=QEasingCurve.OutCubic)
        self.anim.valueChanged.connect(lambda v: self.place(int(v)))
        self.anim.finished.connect(self._done)
        self.t_open = QTimer(self, singleShot=True, interval=self.OPEN_MS, timeout=lambda: self.show_open(True))
        self.t_close = QTimer(self, singleShot=True, interval=self.CLOSE_MS, timeout=lambda: self.show_open(False))
        win.nav.installEventFilter(self)
        slot.installEventFilter(self)
        win.nav.pin_clicked.connect(self.toggle_pin)
        win.nav.currentRowChanged.connect(lambda _: self.open_ and self.show_open(False, force=True))
        win.nav.set_pinned(bool(win.settings.menu_pinned))
        # an open drop-down menu (Ações em massa…) holds the mouse: the strip never hears it arrive. While one is
        # open, a light look every 150 ms: the mouse on the strip closes that menu and opens the side menu
        self._popup_watch = QTimer(self, interval=150, timeout=self._mouse_under_popup)
        self._popup_watch.start()

    def _mouse_under_popup(self) -> None:
        from PySide6.QtWidgets import QMenu

        pop = QApplication.activePopupWidget()
        if not isinstance(pop, QMenu) or self.open_ or self.pinned():
            return
        nav = self.win.nav
        if nav.isVisible() and nav.rect().contains(nav.mapFromGlobal(QCursor.pos())):
            pop.close()
            self.show_open(True, force=True)

    def widths(self) -> tuple[int, int]:
        full = max(SIDEBAR["min"], min(SIDEBAR["max"], int(self.win.width() * SIDEBAR["ratio"])))
        return SIDEBAR["collapsed"], full

    def pinned(self) -> bool:
        return bool(self.win.settings.menu_pinned) and self.win.width() >= 1000

    def fit(self) -> None:
        rail, full = self.widths()
        pinned = self.pinned()
        nav = self.win.nav
        nav.full_w = full
        if self.slot.width() != (full if pinned else rail):
            self.slot.setFixedWidth(full if pinned else rail)
        if pinned and self.open_:
            self.open_ = False
            self.anim.stop()
        want = not (pinned or self.open_)
        if nav.collapsed != want:
            nav.set_collapsed(want)
        if self.anim.state() != self.anim.State.Running:
            self.place(full if not want else rail)

    def place(self, w: int) -> None:
        nav, s = self.win.nav, self.slot
        if nav.width() != w or nav.height() != s.height():
            nav.setFixedSize(w, s.height())
        if nav.pos() != s.pos():
            nav.move(s.pos())
        floating = w > s.width()
        self.shadow.setVisible(floating)
        if floating:
            self.shadow.setGeometry(s.x() + w, s.y(), 16, s.height())
            self.shadow.raise_()
        nav.raise_()

    def show_open(self, on: bool, force: bool = False) -> None:
        if on == self.open_ or self.pinned():
            return
        nav = self.win.nav
        if on and not force and not self.hold and not nav.rect().contains(nav.mapFromGlobal(QCursor.pos())):
            return  # the mouse only crossed it
        if not on and not force and (self.hold or nav.rect().contains(nav.mapFromGlobal(QCursor.pos()))):
            return  # the mouse is still on it (or the tutorial shows it)
        rail, full = self.widths()
        self.open_ = on
        nav.sliding = True
        if on:
            nav.frozen = True  # the rows keep the spacing of the strip: the icons do not jump when it opens
            nav.set_collapsed(False)
        if nav.player is not None:  # only the play button while it slides (the whole player squeezed looked broken)
            nav.player.set_compact(True)
        nav.pin_btn.hide()  # "Fixar menu aberto" cut in half while it slides: shown once it is open (room kept)
        self.anim.stop()
        self.anim.setStartValue(nav.width())
        self.anim.setEndValue(full if on else rail)
        self.anim.start()

    def _done(self) -> None:
        nav = self.win.nav
        nav.sliding = False
        if not self.open_ and not self.pinned():
            nav.set_collapsed(True)
        else:
            if nav.player is not None:
                nav.player.set_compact(False)  # open: now the whole player, at its width
            nav.pin_btn.show()
        if not self.open_:
            nav.frozen = False
        self.fit()
        nav.update_logo()
        QTimer.singleShot(30, nav.update_density)  # once the player has folded or opened (its size settled)
        if nav.player and nav.player.isVisible():
            nav.player.fit_cover()

    def toggle_pin(self) -> None:
        s = self.win.settings
        s.menu_pinned = not s.menu_pinned
        s.save()
        self.win.nav.set_pinned(s.menu_pinned)
        self.win.nav.frozen = False  # pinned or let go: the spacing is measured again for what is shown now
        if not s.menu_pinned:  # let go with the mouse on it: it stays open over the page until the mouse leaves
            self.open_ = True
        self.fit()
        self.win.nav.update_logo()

    def eventFilter(self, obj, ev):  # noqa: N802 (Qt API)
        t = ev.type()
        if t not in self._events:
            return False
        if obj is self.slot and t in (self._events[2], self._events[3]):
            self.fit()
        elif obj is self.win.nav and not self.pinned():
            if t == self._events[0]:  # Enter
                self.t_close.stop()
                if not self.open_:
                    self.t_open.start()
            elif t == self._events[1]:  # Leave
                self.t_open.stop()
                if self.open_:
                    self.t_close.start()
        return False


class _PanelRoom(QObject):
    """With the window's song card open on the right, the current tab's right margin shrinks so its lists reach
    the card (the tab's own 40 px plus the card's margin left an empty strip); back when the card closes."""

    def __init__(self, win):
        super().__init__(win)
        from PySide6.QtCore import QEvent

        self.win, self._orig, self._events = win, {}, (QEvent.Show, QEvent.Hide)
        win.song_panel.installEventFilter(self)
        win.stack.currentChanged.connect(lambda _: self.fit())

    def eventFilter(self, obj, ev):  # noqa: N802 (Qt API)
        if ev.type() in self._events:
            self.fit()
        return False

    def fit(self) -> None:
        on, cur = self.win.song_panel.isVisible(), self.win.stack.currentWidget()
        for i in range(self.win.stack.count()):
            page = self.win.stack.widget(i)
            lay = page.layout()
            if lay is None:
                continue
            m = lay.contentsMargins()
            orig = self._orig.setdefault(id(page), m.right())
            want = min(orig, 6) if on and page is cur else orig
            if m.right() != want:
                lay.setContentsMargins(m.left(), m.top(), want, m.bottom())


class _Relay(QObject):
    """Runs a callback on the interface thread, whatever thread asks for it.

    A job's `step` is connected to wrap() with Qt.DirectConnection: several songs are worked on in threads of their own,
    and without it their steps waited for the job's own thread, busy until the very end (nothing moved on screen)."""
    fire = Signal(object, object)

    def __init__(self):
        super().__init__()
        self.fire.connect(self._run)

    @Slot(object, object)
    def _run(self, fn, arg):
        fn(arg)

    def wrap(self, fn):
        return lambda arg=None: self.fire.emit(fn, arg)


class ScanWorker(QObject):
    progress = Signal(int, str)
    done = Signal(dict)
    failed = Signal(str)

    def __init__(self, catalog: Catalog, root: str, large_video_mb: int):
        super().__init__()
        self.catalog, self.root, self.large_video_mb = catalog, root, large_video_mb
        self._cancel = threading.Event()

    def cancel(self) -> None:
        self._cancel.set()

    def run(self) -> None:
        try:
            res = scan_library(self.root, self.catalog.signatures(self.root), self.large_video_mb,
                               progress=self.progress.emit, cancel=self._cancel.is_set)
            info = self.catalog.apply_scan(res)
            info["cancelled"] = res.cancelled
            self.done.emit(info)
        except Exception as e:  # reported to the user in plain words, never crashes the app
            from .import_page import log_error, plain_error

            log_error(traceback.format_exc())
            self.failed.emit(plain_error(e))


PLANNED = [
]


# tasks that download or install something: when the line is empty after one of them, a sound and a notice
DOWNLOAD_JOBS = re.compile(r"Instalando|Gerando a chart|Preparando o vídeo|Vídeos:|Comprimindo|Abrindo o pacote|"
                           r"Preparando o chartgen|Amostras|Modo automático|Automático")



def default_library() -> Path:
    """Documentos\\SwitchWave\\Charts: outside the program folder, so a new version (a new zip) keeps the charts.
    Someone who already has the older Documentos\\SwitchWave\\Músicas keeps it (nothing is renamed or moved)."""
    if os.environ.get("SHUM_DEFAULT_LIBRARY"):
        return Path(os.environ["SHUM_DEFAULT_LIBRARY"])
    from PySide6.QtCore import QStandardPaths

    docs = QStandardPaths.writableLocation(QStandardPaths.DocumentsLocation) or str(Path.home() / "Documents")
    old, new = Path(docs) / "SwitchWave" / "Músicas", Path(docs) / "SwitchWave" / "Charts"
    return old if old.is_dir() and not new.is_dir() else new

class MainWindow(QMainWindow):
    import_anime = Signal(object)  # a song of the playlist whose anime was just recognised
    anime_songs_ready = Signal()
    card_anime = Signal(object, object, str)  # a card, the info it showed and the anime found
    card_probed = Signal(str)  # the card's charts folder, or ""
    gpus_found = Signal(str, str)  # graphics card kind and name (background)
    preview_found = Signal(object, str)  # preview dict (or None), title — from a background thread
    tracks_found = Signal(str, object)  # "search"/"gen", Deezer tracks (songs with or without chart)
    updates_found = Signal(list)  # keys of programs with a newer official release (from a background thread)
    app_update = Signal(str, object, bool)  # SwitchWave's own update: what happened, its data, asked by a click

    def __init__(self, settings: Settings, providers=None):
        super().__init__()
        # building every page: the app-wide hand-cursor filter would see 60,000+ events (half a second of the
        # opening); it is off meanwhile and does its work once at the end
        hand = getattr(QApplication.instance(), "_hand", None)
        if hand is not None:
            QApplication.instance().removeEventFilter(hand)
        try:
            self._build(settings, providers)
        finally:
            if hand is not None:
                QApplication.instance().installEventFilter(hand)
                hand.polish_all(self)

    def _build(self, settings: Settings, providers=None) -> None:
        self.settings = settings
        self._lib_seen = settings.library_path
        from ..i18n import set_language

        set_language(settings.language or "pt")  # before any screen is built: every text comes in this language
        from .widgets import translate_on_display

        translate_on_display()  # and whatever is set without tr() is translated when shown
        self.quiet = False  # tests: no modal result boxes
        self.gpu = None  # (kind, card name) of the graphics card, found in the background
        self.setWindowTitle(f"{APP_NAME} {__version__}")
        # 1440 × 860 (the size it opens with): a widescreen shape, the player's
        # cover always shown; never more than the screen leaves free (a small monitor still fits the window)
        area = self.screen().availableGeometry() if self.screen() else None
        free_w, free = (area.width() - 20, area.height() - 40) if area else (1440, 860)
        self.setMinimumSize(max(1024, min(1440, free_w)), max(600, min(860, free)))
        self.setWindowIcon(app_icon())
        self.resize(1440, 860)
        self.catalog = Catalog(app_data_dir() / "catalog.sqlite3")
        self.catalog.game = settings.game or "switch"
        self.journal = Journal(app_data_dir())
        self._thread: QThread | None = None
        self._worker: ScanWorker | None = None
        self._search_thread: QThread | None = None
        self._search_worker: SearchWorker | None = None
        self._install_thread: QThread | None = None
        self._install_worker: InstallWorker | None = None
        self._work_dir = ""
        self.last_install = None  # tests
        self.last_package = None  # tests
        self.last_job_error = ""
        self.relay = _Relay()

        self.dashboard = DashboardPage()
        self.library = LibraryPage(settings.theme)
        self._look = settings.theme  # the theme every screen is built in (changes only by a restart)
        self.settings_page = SettingsPage(settings)
        self.history = HistoryPage(self.journal)
        self.webcache = WebCache(app_data_dir() / "webcache.sqlite3")
        QTimer.singleShot(0, lambda: self.stack.currentChanged.connect(lambda _: self._fill_shelf()))
        self.chorus = ChorusEncore()
        self.lrclib = LrcLib(self.webcache)  # replaced by a fake in tests
        if providers is None:
            # Explorar: 100 per page, then pages 2, 3…
            providers = [ChorusEncore(per_page=100),
                         LocalLibrary(lambda: self.catalog.songs(self.root) if self.root else [])]
        self.chart_sources = [p for p in providers if p.can_download]
        self.search = SearchPage(settings.theme, providers)
        self.importer = ImportPage(settings.theme)
        self.queue = ImportQueue(app_data_dir() / "fila_importacao.json")
        self.auto_options = {"all_difficulties": True}
        self.last_auto_report = ""
        self.tasks = TasksPage(settings.theme, self.queue)
        self.history.embed()  # the history (with undo) lives in the Central de Downloads, as its last tab
        self.tasks.tabs.addTab(self.history, tr("Histórico"))
        self.genpage = GeneratePage(settings.theme)
        self.genpage.parts.generate.connect(self.gen_parts)
        self.genpage.parts.cancel.connect(self.cancel_job)
        self.genpage.play_requested.connect(self.play_song)  # the ▶ in Completar dificuldades
        self.genpage.parts.play_requested.connect(self.play_song)  # and in Gerar outros instrumentos
        self.videos = VideosPage(settings.theme)
        self.lyricspage = LyricsPage(settings.theme)
        self.exportpage = ExportPage(settings.theme, settings)
        tools.add_to_path()
        self.toolspage = ToolsPage(settings.theme)
        self.last_tool = None  # tests: (key, path or error)
        self.last_export = None  # tests: (plan, result, report)
        self.last_repair = None  # tests
        self.animepage = AnimePage(settings.theme)
        self.anilist = AniList(self.webcache)  # tests replace these
        self.anisong = AnisongDB(self.webcache)
        self.namer = AnimeNamer(self.webcache, anilist=self.anilist)
        from ..anime.songs import AnimeSongs

        self.namer.local = AnimeSongs(app_data_dir() / "anime_songs.json")
        if "PYTEST_CURRENT_TEST" not in os.environ:
            def warm(local=self.namer.local):  # read now, so that the library and a playlist do not wait for them later
                from ..matching.japanese import auto_romaji

                local.ready()
                auto_romaji("あ")
            threading.Thread(target=warm, daemon=True).start()
        self.library.model.known = self.namer.known
        self.library.model.other_names = self.namer.local.other_names
        self.import_anime.connect(lambda it: self.importer.set_anime(it))
        self.anime_songs_ready.connect(self._import_animes)
        from .song_card import SongCard

        SongCard.anime_of = self._card_anime
        self.card_anime.connect(self._card_anime_found)
        self.anime_sources = [self.anisong, AnimeThemes(self.webcache), Jikan(self.webcache), Wikidata(self.webcache),
                              ChorusCharts(self.chorus)]
        self._job_thread: QThread | None = None
        self._job_queue: list[tuple] = []  # tasks waiting for the running one (FIFO)
        self._job: Job | None = None
        self._job_page = None
        self.home = HomePage(settings.theme)
        self._greet(settings)
        self.dashboard.set_heading(tr("Diagnóstico da biblioteca"))
        # (stack page, menu text, Lucide icon, section): row number = index in the stack
        nav_items = [
            (self.home, "Início", "house", ""), (self.library, "Biblioteca", "music", ""),
            (self.search, "Explorar", "search", ""), (self.importer, "Importar Playlist", "list-music", ""),
            (self.animepage, "Modo Anime", "tv", ""), (self.genpage, "Gerar Chart (IA)", "sparkles", ""),
            (self.videos, "Vídeos e Compressão", "square-play", "Ferramentas"),
            (self.lyricspage, "Letras Sincronizadas", "mic-vocal", ""),
            (self.tasks, "Central de Downloads", "download", ""),
            (self.dashboard, "Diagnóstico", "activity", ""),
            (self.toolspage, "Programas extras", "layout-grid", "bottom"),
            (self.settings_page, "Configurações", "settings", "bottom"),
            # (Histórico is a tab of the Central de Downloads; Exportar was taken out of the menu)
        ]
        self.stack = QStackedWidget()
        self.nav = NavBar(settings.theme)
        from .. import AUTHOR

        self.nav.version.setText(tr('v{0} · {1}').format(__version__, AUTHOR))  # the signature, always seen
        self.player = self.nav.player = MiniPlayer(settings.theme)
        self.nav.lay.insertWidget(self.nav.lay.count() - 1, self.player)  # just above the footer
        bottom_started = False
        nav_items = [(pg, tr_live(t), ic, tr_live(sec) if sec not in ("", "bottom") else sec) for pg, t, ic, sec in nav_items]
        for row, (page, text, ic, section) in enumerate(nav_items):
            self.stack.addWidget(page)
            if section == "bottom":
                if not bottom_started:
                    self.nav.add_section("", bottom=True)
                    bottom_started = True
            elif section:
                self.nav.add_section(section)
            self.nav.add_item(row, text, ic, bottom=section == "bottom")
        self.nav.currentRowChanged.connect(self._show_page)
        self.nav.reload_requested.connect(self._nav_reload)

        self.top_search = GlobalSearch(settings.theme)
        self.top_search.library.connect(self.search_library)
        self.top_search.online.connect(self.search_online)
        self.top_search.anime.connect(self.search_anime)
        self.back_btn = round_button(settings.theme, "chevron-left", tr("Voltar (a página, busca ou lista anterior)"))
        self.fwd_btn = round_button(settings.theme, "chevron-right", tr("Avançar"))
        self.back_btn.clicked.connect(lambda: self._walk(-1))
        self.fwd_btn.clicked.connect(lambda: self._walk(1))
        self.reload_btn = round_button(settings.theme, "refresh-cw", tr("Atualizar esta página (F5)"))
        self.reload_btn.clicked.connect(self.refresh_page)
        QShortcut(QKeySequence("F5"), self, activated=self.refresh_page)
        # one trail for the whole program, like a browser: every tab opened and every search or list made in it
        self._nav: list[tuple] = [(max(0, self.stack.currentIndex()), None)]  # (page row, state or None)
        self._nav_i = 0
        self._walking = False
        self.bell = NoticeBell(settings.theme)
        self.help_btn = round_button(settings.theme, "circle-help", tr("Ajuda: abre o manual do programa"))
        self.help_btn.setStyleSheet(self.bell.styleSheet())
        self.help_btn.clicked.connect(self.show_manual)
        top = QHBoxLayout()
        top.setContentsMargins(40, 20, 40, 4)
        top.setSpacing(10)
        top.addWidget(self.back_btn)
        top.addWidget(self.fwd_btn)
        top.addWidget(self.reload_btn)
        top.addSpacing(8)
        self.top_search.setMaximumWidth(620)  # a search box, not a wall: the top stays light
        top.addWidget(self.top_search, 3)
        top.addStretch(1)
        from .theme import color
        top.addWidget(self.bell)
        top.addWidget(self.help_btn)
        self._update_walk()
        self.taskbar = TaskBar(settings.theme)
        self.taskbar.clicked.connect(lambda: self.go(self.tasks))
        self.taskbar.cancel.connect(self.cancel_task)
        self.taskbar.clear_done.connect(self._clear_done_tasks)
        self.taskbar.min_btn.clicked.connect(lambda: setattr(self, "_auto_min", False))  # the person's choice
        self.taskbar.mini.clicked.connect(lambda: setattr(self, "_auto_min", False))
        self.taskbar.hide()  # shown while a task runs
        self.main_area = MainArea(settings.theme)
        ml = QVBoxLayout(self.main_area)
        ml.setContentsMargins(0, 0, 0, 0)
        ml.setSpacing(0)
        ml.addLayout(top)
        from .song_card import CARD_COVER, SongPanel

        # the song card opened by a double click: on the right, in place of the tab's own details panel
        self.song_panel = self.info_dialog = SongPanel(settings.theme)
        self.card_art = UrlImages(0, keep=12)  # originals (memory only, the last 12): the card rounds them itself and the big cover needs every pixel
        self.song_panel.card.artist_clicked.connect(self.artist_charts)
        self.song_panel.card.album_clicked.connect(self.album_songs)
        self.song_panel.card.anime_clicked.connect(self.anime_of_song)
        self.song_panel.closed.connect(self._restore_side)
        self._hidden_side = None
        body = QHBoxLayout()
        body.setContentsMargins(0, 0, 0, 0)
        body.setSpacing(0)
        body.addWidget(self.stack, 1)
        body.addWidget(self.song_panel)
        ml.addLayout(body, 1)
        self._panel_room = _PanelRoom(self)  # the card's side: the tab's lists grow up to it (no empty strip)
        bar_row = QHBoxLayout()
        bar_row.setContentsMargins(36, 6, 36, 14)
        bar_row.addWidget(self.taskbar)
        ml.addLayout(bar_row)
        self.home.hero_changed.connect(self._hero_changed)

        central = QWidget()
        cl = QHBoxLayout(central)
        cl.setContentsMargins(0, 0, 0, 0)
        cl.setSpacing(0)
        self.nav_slot = QWidget()  # the menu's room beside the pages; the menu itself lies on it (and over the
        cl.addWidget(self.nav_slot)  # page when it opens under the mouse)
        cl.addWidget(self.main_area, 1)
        self.setCentralWidget(central)
        self.nav.setParent(central)
        self._nav_float = _NavFloat(self, self.nav_slot)
        QShortcut(QKeySequence("Ctrl+K"), self, activated=self.focus_search)
        self._task_timer = QTimer(self)
        self._task_timer.setInterval(300)
        self._task_timer.timeout.connect(self._tick_tasks)
        self._attach_banners()
        self._attach_countdowns()
        QTimer.singleShot(2500, self._first_tour)  # the first time: the guided tour, once the window is up
        self.tasks.cancel_requested.connect(self.cancel_task)
        self._task_timer.start()
        self.top_search.setFocus()
        self.updates_found.connect(self._auto_update_tools)
        self.home.update_requested.connect(self.update_tools)
        if not self.quiet:
            QTimer.singleShot(4000, self.check_tool_updates)  # start where typing is useful (the placeholder stays visible)
            QTimer.singleShot(0, lambda: self.quiet or "PYTEST_CURRENT_TEST" in os.environ
                              or self.genre_covers.start(self.search.provider("chorus")))
        self.home.quick.connect(self.open_quick)
        self.home.open_library.connect(lambda: self.go(self.library))
        self.home.song_clicked.connect(self.open_song)
        self.home.playlist_requested.connect(self.explore_playlist)
        self.genre_covers = GenreCovers()
        for genre, b in self.home.genre_buttons + self.search.genre_buttons:
            self.genre_covers.add(genre, b)
        self.home.choose_library.connect(self.choose_library)
        self.home.card_button.connect(self._card_button)
        self.home.scan_requested.connect(lambda: self.start_scan(loud=True))
        self.library.scan_requested.connect(lambda: self.start_scan(loud=True))
        self.home.setup.game_chosen.connect(self.set_game)
        self.home.setup.language_chosen.connect(self.set_language_choice)
        self.home.setup.choose_folder.connect(self.choose_library)
        self.home.setup.install.connect(self.install_tool)
        self.home.setup.finished.connect(lambda: self._setup_done(True))

        self.dashboard.scan_requested.connect(lambda: self.start_scan(loud=True))
        self.dashboard.cancel_requested.connect(self.cancel_scan)
        self.dashboard.choose_library.connect(self.choose_library)
        self.dashboard.open_filter.connect(self.open_library_filter)
        self.settings_page.saved.connect(self.apply_settings)
        self.settings_page.setup_requested.connect(lambda: (self._setup_done(False), self.go(self.home)))
        self.settings_page.tour_requested.connect(self.start_tour)
        self.settings_page.update_requested.connect(lambda: self.check_app_update(manual=True))
        self.app_update.connect(self._app_update_step)
        self._app_update_busy = False
        self._app_update_ready = None  # the new version's folder, waiting for a restart (or for the closing)
        self.library.edit_requested.connect(self.edit_song)
        self.library.titlefix_requested.connect(self.fix_titles)
        self.library.animelast_requested.connect(self.anime_last)
        self.library.lyrics_requested.connect(self.library_lyrics)
        self.library.cancel_btn.clicked.connect(self.cancel_job)
        self.history.restored.connect(self.start_scan)
        self.search.search_requested.connect(self.run_search)
        self.search.search_requested.connect(lambda text, _ids: self._page_push(self.search, ("q", text)))
        self.search.page_requested.connect(self.run_search)
        self.search.install_requested.connect(self.install_result)
        self.search.playlist_requested.connect(self.explore_playlist)
        self.search.preview_requested.connect(lambda r: self.preview_result(r, entries=[
            (play_key(x.name, x.artist), lambda x=x: self.preview_result(x, queued=True)) for x in self.search.results]))
        self.preview_found.connect(self._preview_found)
        self.tracks_found.connect(self._tracks_found)
        self.search.install_many.connect(self.install_many)
        self.search.uncharted.generate_many.connect(self.send_to_generator)
        for tbl in (self.search.uncharted, self.genpage.tracks, self.library.wish):  # searched right there
            tbl.find_many.connect(lambda pairs, tbl=tbl: self.find_charts_here(tbl, pairs))
            tbl.install.connect(self.install_result)
        # one song: "Gerar" on its row; several: tick them and "Gerar as marcadas" (one after another)
        self.genpage.tracks.generate.connect(lambda t, a: self.gen_precheck([(t, a)]))
        self.genpage.tracks.generate_many.connect(self.gen_precheck)  # every audio checked first, then generated
        for page in (self.library, self.search, self.importer):
            page.video_requested.connect(self.download_video_for)
            if hasattr(page, "video_shown"):
                page.video_shown.connect(self.show_video_of)
        self.importer.video_of = lambda name: next(
            (s for s in self._library_songs() if s["folder_name"] == name), None)
        self.search.uncharted.preview.connect(lambda t: self._preview_track(t, self.search.uncharted.tracks))
        self.search.uncharted.generate.connect(lambda t, a: self.send_to_generator([(t, a)]))
        self.genpage.tracks.preview.connect(lambda t: self._preview_track(t, self.genpage.tracks.tracks))
        self.genpage.picker.play.connect(lambda t: self._preview_track(t, [r.track for r in self.genpage.picker.rows
                                                                          if r.isVisible() and r.track]))
        self.genpage.track_search.connect(lambda text: self.find_tracks("gen", text))
        self.genpage.cg_yt_btn.clicked.connect(self.gen_button)
        self.playing_key = ""
        self._preview_wait: tuple[str, str] = ("", "")  # key, cover url of the preview being looked up
        self.player_art = UrlImages(PLAYER_COVER, 10)
        self.player.stopped.connect(lambda: self._now_playing(""))
        self.search.cancel_requested.connect(self.cancel_install)
        self.search.package_btn.clicked.connect(lambda: self.install_local_package())
        self.importer.read_btn.clicked.connect(self.import_spotify)
        self.importer.anime_requested.connect(self.anime_of_song)
        self.importer.list_set.connect(self._import_animes)
        self.importer.link.returnPressed.connect(self.import_spotify)
        self.importer.file_btn.clicked.connect(self.import_file)
        self.importer.find_btn.clicked.connect(self.import_find)
        self.importer.install_btn.clicked.connect(self.import_install)
        self.importer.cancel_btn.clicked.connect(self.cancel_job)
        self.importer.auto_btn.clicked.connect(self.import_auto)
        self.importer.related_btn.clicked.connect(self.import_related)
        self.search.related_requested.connect(self.search_related)
        self.importer.resume_btn.clicked.connect(self.import_resume)
        self.importer.show_resume(self.queue.pending())
        self.tasks.resume_btn.clicked.connect(self.import_resume)
        self.genpage.preview_btn.clicked.connect(self.gen_preview)
        self.genpage.table.itemSelectionChanged.connect(self.gen_preview)  # click a song: its notes show at once
        self.genpage.fill_btn.clicked.connect(lambda: self.gen_fill(self.genpage.marked()))
        self.genpage.cancel_btn.clicked.connect(self.cancel_job)
        self._refresh_chartgen()
        self.genpage.cg_folder_btn.clicked.connect(lambda: self.gen_choose_chartgen())
        self.genpage.cg_audio_btn.clicked.connect(self.gen_add_file)
        self.genpage.cg_link_field.returnPressed.connect(self.gen_add_link)
        self.genpage.cg_cpu.setChecked(False)  # the card when there is one, else the processor: never asked
        (self.genpage.cg_fast if settings.chartgen_mode == "fast" else self.genpage.cg_normal).setChecked(True)
        self.genpage.cg_video.setChecked(settings.chartgen_video)
        self.genpage.cg_parts.setChecked(settings.chartgen_parts)
        self.genpage.cg_parts.toggled.connect(self._save_gen_parts)
        self.genpage.cg_video.toggled.connect(self._save_gen_video)
        self.importer.ai_note.clicked.connect(self.import_to_generator)
        self.importer.generate_missing.connect(self.send_to_generator)
        self.importer.candidate_preview.connect(self.preview_result)
        self.importer.candidate_info.connect(lambda r: r is not None and self.show_result_info(r, exact=True))
        self.toast = Toast(self, settings.theme)
        self.toast.shown.connect(self.bell.add)
        self.importer.notice.connect(self.toast.show_message)
        self.importer.preview_requested.connect(self.preview_import)
        self.importer.set_spotify_info(settings.spotify_client_id if settings.spotify_use_login else "", SpotifyClient("").connected)
        self.videos.find_btn.clicked.connect(self.videos_find)
        self.videos.use_btn.clicked.connect(lambda: self.videos_use())
        self.videos.link_chosen.connect(self.videos_use_link)
        self.videos.search_wanted.connect(lambda f: not self.quiet and self.videos_find())
        self.videos.auto_btn.clicked.connect(  # 2 in 1: download, or shrink when they all have a video already
            lambda: self.videos_compress() if self.videos.converting() else self.videos_auto())
        self.videos.compress_btn.clicked.connect(self.videos_compress)
        self.videos.file_btn.clicked.connect(self.videos_file)
        self.videos.cancel_btn.clicked.connect(self.cancel_job)
        self.videos.samples_btn.clicked.connect(self.videos_samples)
        self.videos.load_options(settings.video_preset, settings.video_custom, settings.video_max_mb,
                                 settings.video_two_pass)
        self.videos.options_changed = self._save_video_options
        self._wire_quality_button()
        self.animepage.find_btn.clicked.connect(lambda: self.anime_find_charts(again=True))
        self.lyricspage.find_btn.clicked.connect(lambda: self.run_lyrics(self.lyricspage.selected(), self.lyricspage))
        self.lyricspage.file_btn.clicked.connect(lambda: self.lyrics_import_file())
        self.lyricspage.del_btn.clicked.connect(lambda: self.delete_lyrics(self.lyricspage.selected()))
        self.lyricspage.all_missing_btn.clicked.connect(
            lambda: self.run_lyrics(self.lyricspage.missing(), self.lyricspage))
        self.lyricspage.cancel_btn.clicked.connect(self.cancel_job)
        self.animepage.search_btn.clicked.connect(self.anime_search)
        self.animepage.version.currentIndexChanged.connect(lambda _: self.anime_version())
        self.animepage.query.returnPressed.connect(self.anime_search)
        self.animepage.anime_list.currentRowChanged.connect(lambda _: self.anime_load())
        self.animepage.send_btn.clicked.connect(self.anime_send)
        self.animepage.import_btn.clicked.connect(self.anime_to_import)
        self.animepage.cancel_btn.clicked.connect(self.cancel_job)
        self.animepage.generate_requested.connect(self.send_to_generator)
        self.animepage.preview_requested.connect(self._anime_preview)
        def cover_lookup(n, a):  # Deezer first (small, fast), then iTunes/MusicBrainz (anime songs are often there)
            if self.quiet:
                return ""
            from ..providers.preview import find_hd_cover

            return (find_preview(n, a) or {}).get("cover", "") or find_hd_cover(n, a, deadline=8)

        self.animepage.cover_lookup = cover_lookup
        self.search.cover_lookup = self.animepage.cover_lookup
        self.animepage.library_cover = self._library_cover
        self.animepage._cover_got.connect(  # the open card gets the song's cover as soon as the list finds it
            lambda g, r, u: self.animepage.table.currentRow() == r and self.song_panel.isVisible()
            and self._late_card_cover(u))
        self.search.artist_requested.connect(self.artist_charts)
        self.videos.folder_requested.connect(self.videos_choose_folder)
        self.videos.folder_reset.connect(lambda: self._set_videos_folder(""))
        self._last_random = None
        self.importer.again_btn.clicked.connect(lambda: self._last_random and self.explore_playlist(*self._last_random))
        self.importer.artist_requested.connect(self.artist_charts)
        self.exportpage.compare_btn.clicked.connect(self.export_compare)
        self.exportpage.export_btn.clicked.connect(self.export_run)
        self.exportpage.cancel_btn.clicked.connect(self.cancel_job)
        self.library.selection_changed.connect(self.exportpage.set_selection_count)
        self.library.repair_requested.connect(self.repair_song)
        self.library.play_requested.connect(self.play_from_library)
        self.videos.play_requested.connect(self.play_song)
        self.library.artist_requested.connect(self.artist_charts)
        self.library.album_requested.connect(self.album_songs)
        self.library.videos_requested.connect(self.bulk_videos)
        self.library.compress_requested.connect(self.bulk_compress)
        self.library.bulk_open.connect(self.bulk_open)
        self.library.delete_requested.connect(self.delete_chart)
        self.library.card.album_clicked.connect(self.album_songs)
        self.library.card.anime_clicked.connect(self.anime_of_song)
        self.library.fill_requested.connect(self.gen_fill)
        self.library.regen_requested.connect(self.regen_ai)
        self.library.info_requested.connect(self.show_library_info)
        self._wire_song_info()
        self.library.set_favorites(self.settings.favorites)
        self._show_wishlist()
        self.library.favorite_toggled.connect(self._favorite)
        self.player.wants.connect(lambda i: self._play_queued(self.player.queue[i]))
        self.player.started.connect(lambda: self._busy(False))
        from .song_card import SongCard

        SongCard.toggle_player = self.player.toggle
        self.player.paused_changed.connect(self._cards_paused)
        from .yt_preview import YoutubePreview

        # never two sounds at once: a video preview pauses the player, the player playing again stops the preview
        YoutubePreview.on_start = lambda: (self.player.players and self.player.players[0].isPlaying()
                                           and self.player.toggle())
        self.player.paused_changed.connect(lambda paused: paused or YoutubePreview.stop_all())
        self.player.stopped.connect(lambda: self._busy(False))
        self.player.fav_clicked.connect(self._player_fav)
        w = self.library.wish  # Biblioteca › Favoritos não instalados
        w.preview.connect(lambda t: self._preview_track(t, self.library.wish.tracks))
        w.generate.connect(lambda t, a: self.send_to_generator([(t, a)]))
        w.generate_many.connect(self.send_to_generator)
        w.opened.connect(self.show_track_info)
        self.search.uncharted.opened.connect(self.show_track_info)
        self.toolspage.install_requested.connect(lambda k: self.install_tool(k))
        self.toolspage.cancel_btn.clicked.connect(self.cancel_job)
        settings.chartgen_cpu_only = False  # never the user's choice: the processor only when there is no card
        self.toolspage.cpu.setChecked(False)
        self.genpage.cg_install_btn.clicked.connect(lambda: self.install_tool("chartgen"))
        self.genpage.cg_amd_btn.clicked.connect(self.chartgen_amd)
        self.genpage.cg_out_btn.clicked.connect(self.gen_choose_out)
        if settings.chartgen_out and Path(settings.chartgen_out).is_dir():
            self.genpage.set_out(settings.chartgen_out)
        self.gpus_found.connect(self._gpus_found)
        QTimer.singleShot(3000, lambda: self.quiet or threading.Thread(
            target=lambda: self.gpus_found.emit(*tools.gpu_kind(tools.detect_gpus())), daemon=True).start())
        self.refresh_tools()
        self.nav.setCurrentRow(0)
        self.refresh()
        add_shadows(self)

    # ------------------------------------------------------------ editing

    def edit_song(self, song: dict) -> None:
        dlg = EditMetadataDialog(self, song)
        if dlg.exec():
            self.confirm_and_apply([dlg.plan()], f"Metadados: {song['folder_name']}")

    def repair_song(self, song: dict) -> None:
        plan = plan_overlap_fix(song["folder"])
        self.last_repair = plan
        if plan.error:
            if not self.quiet:
                self.inform(tr("Consertar chart"), plan.error)
            return
        simulate = self.settings.simulation
        msg = tr("{0}\n\n{1}").format(song['folder_name'], plan.describe())
        if simulate:
            msg += "\n\nModo de simulação: nada será gravado."
        if not self.quiet and QMessageBox.question(self, tr("Consertar chart"), tr_live(msg)) != QMessageBox.Yes:
            return
        try:
            apply_overlap_fix(self.journal, self.root, plan, simulate)
        except (SafeWriteError, OSError) as e:
            if not self.quiet:
                QMessageBox.warning(self, tr("Consertar chart"), tr_live(tr('Nada foi gravado: {0}').format(e)))
            return
        self.history.refresh()
        if not simulate:
            self.start_scan()

    def fix_titles(self, songs: list[dict]) -> None:
        dlg = TitleFixDialog(self, songs)
        if dlg.exec():
            self.confirm_and_apply(dlg.plans(), f"Títulos legíveis no jogo ({len(dlg.rows)} músicas)")

    def anime_last(self, songs: list[dict]) -> None:
        """Opens inside the library, in place of the list; it is one more step for the arrow Voltar."""
        lib = self.library
        view = AnimeLastView(songs, self.settings.simulation, self.settings.theme, bool(self._card), self.namer,
                             getattr(self, "playing_key", ""))
        view.name_found.connect(self.library.model.learn)
        view.names_requested.connect(self._anime_names)
        view.play_requested.connect(self.play_from_library)
        view.apply_requested.connect(self._anime_apply)
        view.closed.connect(self._anime_close)
        lib.show_anime(view)
        if hasattr(self, "_nav") and not self._walking:
            self._nav_push((self.stack.indexOf(lib), ("anime",)))

    def _anime_apply(self) -> None:
        plans = self.library.anime_view.plans()  # the screen itself is the preview
        text = plans and self.library.anime_view.changed()[0][1]
        self.library.anime_view.on.clear()  # done: the screen comes back with the new labels and nothing ticked
        self.apply(plans, f"Animes na lista do jogo ({len(plans)} charts)",
                         tr("As escolhidas voltaram para o meio das outras.")
                         if self._card and not text else
                         tr("Pronto: o cartão SD já está atualizado, não precisa copiar nada. No Windows, use “Ejetar” antes "
                            "de tirar o cartão. No jogo do Switch, aperte ZR até aparecer “por ARTISTA”.") if self._card else
                         tr("Falta levar para o Switch: copie as pastas dos animes escolhidos para o cartão SD, no mesmo "
                            "lugar, e aceite substituir (nada fica duplicado). No jogo do Switch, aperte ZR até aparecer “por "
                            "ARTISTA”."))
        if self.library.anime_view is not None and self._thread is None:  # nothing was written: the ticks go all the same
            self.library.anime_view._fill()

    def _anime_names(self) -> None:
        """The anime's name after the titles, or out of them; the order of the game's list stays."""
        plans, out = self.library.anime_view.name_plans(), self.library.anime_view.renamed()[1]
        self.library.anime_view.on.clear()  # done: the screen comes back with the new labels and nothing ticked
        self.apply(plans, f"Nome do anime no título ({len(plans)} charts)",
                   tr("Pronto: o nome do anime saiu do título.") if out else
                   tr("Pronto: no jogo do Switch, o nome do anime aparece ao lado do título."))
        if self.library.anime_view is not None and self._thread is None:
            self.library.anime_view._fill()

    def _card_anime(self, card, info: dict) -> str:
        """The anime of the song in any card: known already, or looked for in the background when the song may be
        anime (a chart of another genre is not asked about) and shown as soon as it comes."""
        from ..library.anime import looks_anime

        s, model = info.get("song"), self.library.model
        title, artist = info.get("name", ""), info.get("artist", "")
        if s:
            name = model.names.get(s.get("folder"))
            if name is not None or s.get("folder") not in model.anime:
                return name or ""
            album = s.get("album", "")
        else:
            album, genre = info.get("album_name") or "", info.get("genre") or ""
            if genre and not looks_anime({"name": title, "artist": artist, "album": album, "genre": genre}):
                return ""
            name = self.namer.known(title, artist, album)
            if name is not None:
                return name
        if title and artist and not self.quiet and "PYTEST_CURRENT_TEST" not in os.environ:
            def look():
                try:
                    self.card_anime.emit(card, info, self.namer.find(title, artist, album, 2))
                except Exception:  # noqa: BLE001 - offline, or the window closed: the card stays without it
                    pass
            threading.Thread(target=look, daemon=True).start()
        return ""

    def _card_anime_found(self, card, info: dict, name: str) -> None:
        folder = (info.get("song") or {}).get("folder")
        if folder:
            self.library.model.learn(folder, name)
        try:
            if name and card.info is info:  # still the same song
                card.set_anime(name)
        except RuntimeError:
            pass

    def _anime_close(self) -> None:
        if self._nav[self._nav_i][1] == ("anime",) and self._nav_i > 0:
            self._walk(-1)
        self.library.close_anime()

    def confirm_and_apply(self, plans, description: str) -> None:
        if ConfirmDialog(self, tr("Prévia das alterações"), plans, self.settings.simulation).exec():
            self.apply(plans, description)

    def _veiled(self, count: int, work):
        """Many files (a card is slow): done off the window's thread, under "Gravando…", so nothing freezes."""
        if self.quiet or count < 4:
            return work()
        from PySide6.QtCore import QEventLoop

        from .cover_view import BusyVeil

        out: dict = {}

        def run():
            try:
                out["rep"] = work()
            except BaseException as e:  # noqa: BLE001 - raised again in the window's thread
                out["error"] = e

        veil = BusyVeil(self, tr("Gravando…"))
        t = threading.Thread(target=run)
        t.start()
        while t.is_alive():
            QApplication.processEvents(QEventLoop.ExcludeUserInputEvents, 30)
            t.join(0.01)
        veil.close()
        if "error" in out:
            raise out["error"]
        return out["rep"]

    def apply(self, plans, description: str, next_step: str = ""):
        """Write the approved plans (or simulate), report, then refresh the catalog."""
        rep = self._veiled(len(plans), lambda root=self.root: apply_plans(
            self.journal, root, plans, description, simulate=self.settings.simulation))
        lines = [f"{'Simuladas' if rep.simulated else 'Aplicadas'}: {len(rep.applied)}"]
        if rep.failed:
            lines += ["", "Falharam (arquivo original intacto):"] + rep.failed[:20]
        if rep.skipped:
            lines += ["", "Ignoradas:"] + rep.skipped[:20]
        if next_step and rep.applied and not rep.simulated:
            lines += ["", next_step]
        box = QMessageBox.warning if rep.failed else QMessageBox.information
        if not self.quiet:
            box(self, "Resultado", "\n".join(lines))
        self.history.refresh()
        if rep.applied and not rep.simulated:
            self.start_scan()
        return rep

    # ------------------------------------------------------------ search & install

    def run_search(self, text: str, ids: list[str], page: int = 1) -> None:
        if self._search_thread:
            return
        import re

        m = re.match(r"^\s*(filme|s[ée]rie|seriado|novela|movie|series|pel[ií]cula|serie)\s+(.+)$", text, re.I)
        if m:  # "filme <nome>", "série <nome>": the songs of that soundtrack (only when asked like this)
            self._soundtrack_search(m.group(2).strip(), ids)
            return
        providers = [p for p in self.search.providers if p.id in ids]
        self.search.search_started(ids)
        if page == 1 and not self.quiet:  # Deezer at the same time as the charts, not after them
            from concurrent.futures import ThreadPoolExecutor

            pool = ThreadPoolExecutor(1)
            self._early_tracks = (text, pool.submit(search_tracks, text, 25))
            pool.shutdown(wait=False)
        self._search_thread = QThread(self)
        mb = MusicBrainz(self.webcache) if self.settings.use_musicbrainz else None
        self._search_worker = SearchWorker(providers, text, mb, page)
        early = getattr(self, "_early_tracks", None)
        if page == 1 and early and early[0] == text:
            self._search_worker.tracks = early[1]
        self._search_worker.moveToThread(self._search_thread)
        self._search_thread.started.connect(self._search_worker.run)
        self._search_worker.response.connect(self.search.provider_answered)
        self._search_worker.done.connect(self.relay.wrap(lambda out: self._search_done(text, out, page)))
        self._search_cancelled = False
        self._search_args = (text, page)
        self._search_thread.start()

    def _soundtrack_search(self, name: str, ids: list[str]) -> None:
        from ..providers.musicbrainz import MusicBrainz, soundtrack_tracks

        self.search.search_started(ids)

        def work():
            try:
                found = soundtrack_tracks(MusicBrainz(self.webcache), name, limit=30)
            except (HttpError, OSError, ValueError):
                found = []
            self.tracks_found.emit("soundtrack", [name, found])

        threading.Thread(target=work, daemon=True).start()

    def cancel_search(self) -> None:
        """The Central's "Cancelar" on a search: the page stops waiting now; the answers that still come are
        dropped."""
        if self._search_thread and not getattr(self, "_search_cancelled", False):
            self._search_cancelled = True
            text, page = getattr(self, "_search_args", ("", 1))
            self.search.search_finished(text, [], [], page)

    def _search_done(self, text: str, responses: list, page: int = 1) -> None:
        alt = self._search_worker.alt if self._search_worker else []
        if self._search_thread:
            self._search_thread.quit()
            self._search_thread.wait()
        self._search_thread = self._search_worker = None
        if getattr(self, "_search_cancelled", False):
            self._search_cancelled = False
            return
        self.search.search_finished(text, responses, alt, page)
        if page == 1:
            self.find_tracks("search", text)  # songs no source has a chart for, shown under the results

    def install_many(self, results: list) -> None:
        """Songs ticked in Explorar: installed together through Importar playlist, like a playlist."""
        if not results:
            return
        self.load_import(to_import_items(results, "Explorar — marcadas"), "Explorar — marcadas", auto_find=False)
        self.import_install()

    def bulk_open(self, kind: str, songs: list[dict]) -> None:
        """Biblioteca → Ações em massa: nothing starts; the tab of that job opens with only these songs ticked
        and highlighted, and the person sets it up there (quality, alphabet…) and clicks its button."""
        if kind == "compress":
            return self.bulk_compress(songs)
        page, say = {"videos": (self.videos, "Escolha a qualidade e clique em “Baixar marcadas”."),
                     "lyrics": (self.lyricspage, "Clique em “Baixar letra das selecionadas”."),
                     "fill": (self.genpage, "Clique em “Completar dificuldades das marcadas”.")}[kind]
        self.go(page)
        self._fresh(page)
        folders = [s["folder"] for s in songs]
        n = page.mark_folders(folders, show="none") if page is self.videos else page.mark_folders(folders)
        if n:
            self.toast.show_message(tr("{0} música(s) marcada(s).").format(n) + " " + tr(say))
        else:
            self.toast.show_message(tr("Essas músicas não estão na pasta que esta aba lê (a pasta da biblioteca muda em Configurações)."))

    def bulk_videos(self, songs: list[dict]) -> None:
        """Biblioteca → Ações em massa → Baixar vídeos: the songs are ticked in Vídeos and the search starts."""
        self.go(self.videos)
        if not (self._fresh(self.videos) or self.videos.mark_folders)([s["folder"] for s in songs]):
            self.toast.show_message(tr("Essas músicas não estão na pasta que a aba Vídeos lê (a pasta da biblioteca muda em Configurações)."))
            return
        self.videos_auto()

    def show_video_of(self, folder: str) -> None:
        """Vídeo instalado ✓: "Substituir vídeo?"; yes opens the Vídeos tab with the 5 best videos found (open one in
        the browser, use it, or paste a YouTube link)."""
        if folder and not os.path.isabs(folder):
            folder = os.path.join(self.root, folder)
        if not self.quiet and QMessageBox.question(
                self, tr("Vídeo instalado"), tr("Esta música já tem vídeo. Substituir o vídeo?\n\nVocê vê os vídeos "
                "encontrados, pode abrir cada um no navegador e escolher, ou colar um link do YouTube.")) \
                != QMessageBox.Yes:
            return
        self.go(self.videos)
        if not (self._fresh(self.videos) or self.videos.focus_folder)(folder, mark=True):
            self.toast.show_message(tr("Essa música não está na pasta que a aba Vídeos lê (a pasta da biblioteca muda em Configurações)."))
            return
        self.videos.replacing.add(folder)  # asked to change the video: now the videos found are listed
        self.videos._show_details()
        self.videos_find()

    def download_video_for(self, folder: str) -> None:
        """"Adicionar vídeo" / red "Baixar vídeo", anywhere: no question, no change of tab. The usual search runs and
        the best video is downloaded and applied; the button turns into a ring meanwhile. When no video is clearly
        the song's, the Vídeos tab opens with the ones found so the user picks one (nothing wrong is applied)."""
        if folder and not os.path.isabs(folder):
            folder = os.path.join(self.root, folder)
        s = next((x for x in (self._fresh(self.videos) or self.videos.songs) if x["folder"] == folder), None)
        if s is None:
            self.toast.show_message(tr("Essa música não está na pasta que a aba Vídeos lê (a pasta da biblioteca muda em Configurações)."))
            return
        if not self._video_root_ok() or not self.need_tools(["ffmpeg", "deno"], lambda: self.download_video_for(folder)):
            return
        name = s.get("name") or s["folder_name"]
        busy = tr("Baixando vídeo…")
        self._video_busy(folder, busy)
        self.toast.show_message(tr('Baixando vídeo de “{0}”…').format(name))
        preset, trim = self.videos.chosen_preset(), self.videos.trim.isChecked()

        def work(job):
            job.video_kind = "auto"
            return self._auto_video(job, s, preset, trim, min_score=70)

        def done(res):
            msg, wrote = res
            self._video_busy(folder, "")
            self.videos.messages[folder] = msg
            self._video_finish(wrote)
            if wrote:
                self.toast.show_message(tr('Vídeo instalado: “{0}”.').format(name), folder=folder)
            else:
                # not sure of any video: the user decides now, the parecidos to pick from or a link to paste
                self.go(self.videos)
                (self._fresh(self.videos) or self.videos.focus_folder)(folder, mark=True)
                self.videos.link.setFocus()
                why = (f"<b>Não achei com certeza o clipe de “{name}”.</b>" if msg.startswith("Vídeo não aplicado: nenhum")
                       else f"<b>{html.escape(msg.removeprefix('Vídeo falhou: '))}</b>")  # the real reason
                self.toast.show_message(why + tr(" Escolha um dos vídeos parecidos à direita ou cole o link do YouTube "
                                        "no campo."), 20)

        self.start_job("Vídeos:", work, 0, self._video_stage, done, self.videos)

    def _video_busy(self, folder: str, what: str) -> None:
        """The ring on every button that downloads this song's video (card, Importar, Explorar)."""
        from .widgets import set_button_busy

        self.library.set_working(folder, what)
        for page in (self.importer, self.search):
            btn = getattr(page, "video_btn", None)
            if btn is not None and (what or getattr(btn, "_busy_timer", None)):
                set_button_busy(btn, what)

    def find_tracks(self, where: str, text: str) -> None:
        """Deezer's song search (only the typed text is sent), in the background."""
        early = getattr(self, "_early_tracks", None)
        self._early_tracks = None

        def work():
            try:
                if where == "search" and early and early[0] == text:  # already asked with the chart search
                    found = early[1].result(timeout=30)
                else:
                    found = search_tracks(text, limit=40 if where == "gen" else 25)
            except (HttpError, OSError, TimeoutError):
                found = []
            self.tracks_found.emit(where, found)

        if where == "gen":
            self.genpage.track_btn.setEnabled(False)
        threading.Thread(target=work, daemon=True).start()

    def _tracks_found(self, where: str, tracks: list) -> None:
        if where == "soundtrack":  # the songs of a movie's or series' soundtrack: charts above, the others below
            name, tracks = tracks
            self.search.search_finished(name, [], [], 1)
            self.search.status.setText(f"Trilha sonora de <b>{html.escape(name)}</b> (MusicBrainz): "
                                       f"{len(tracks)} músicas" if tracks else
                                       f"Nenhuma trilha sonora encontrada para <b>{html.escape(name)}</b>.")
            self._find_nochart(self.search.set_uncharted(tracks))
            return
        if where == "search":
            rows = self.search.set_uncharted(without_charts(tracks, [r for r in self.search.results
                                                                     if id(r) not in self.search.nochart]))
            self._find_nochart(rows)
            from ..matching.normalize import fold

            typed = self.search._last[0]
            guess = f"{tracks[0]['artist']} {tracks[0]['title']}" if tracks else ""
            from rapidfuzz import fuzz

            # a typo (with or without results): the most common real song that matches what was typed
            if guess and fold(guess) != fold(typed) and (
                    not self.search.results or fuzz.token_set_ratio(fold(typed), fold(guess)) < 90):
                self.search.set_suggestion(guess)
        else:
            self._gen_uncharted(tracks)

    @staticmethod
    def _song_key(artist: str, title: str) -> str:
        """Artist + title for "is it in the library": an AI chart is saved as "Name [chartgen]" and is the same song."""
        from ..matching.normalize import match_key

        return match_key(artist or "") + " — " + match_key(re.sub(r"\s*\[[^\]]*\]\s*$", "", title or ""))

    def _library_copies(self) -> dict[str, tuple[str, bool]]:
        """key -> (folder, made by the AI) of every song of the library (original and in-game names)."""
        out = {}
        for s in getattr(self.search, "library_songs", {}).values():
            ini = s.get("ini_values") or {}
            ai = bool(ini.get("shum_generated_diffs")) or "chartgen" in (ini.get("charter") or "").lower()
            for a, n in ((s.get("artist"), s.get("name")), (s.get("original_artist"), s.get("original_name")),
                         (ini.get("shum_source_artist"), ini.get("shum_source_title"))):
                if n:
                    out.setdefault(self._song_key(a, n), (s.get("folder", ""), ai))
        return out

    def _gen_uncharted(self, tracks: list) -> None:
        self.__gen_uncharted(tracks)

    def __gen_uncharted(self, tracks: list) -> None:
        """Gerar Chart's search: only the songs no source has a chart for (every source asked, in the background);
        the others can be downloaded instead."""

        picker = self.genpage.picker
        found = len(tracks)
        lib = self._library_copies()
        keep = []
        for t in tracks:  # in the library with a chart made by people: it has a chart, it leaves the list
            folder, ai = lib.get(self._song_key(t["artist"], t["title"]), ("", False))
            if folder and not ai:
                continue
            if folder:  # made by the AI before: stays, with a tag (it can be made again: new or in its place)
                t = {**t, "ai_done": folder}
            keep.append(t)
        tracks = keep
        if self.quiet or not tracks:
            self.genpage.track_btn.setEnabled(True)
            picker.set_tracks(tracks)
            if not tracks and not self.quiet:
                self.toast.show_message(tr("Todas as músicas desta busca já estão na sua biblioteca." if found
                                           else "Nenhuma música encontrada com esse texto."))
            return
        from rapidfuzz import fuzz

        from ..matching.finder import MISSING
        from ..matching.normalize import fold

        # the closest to what was typed first (title and artist); Deezer's order breaks the ties
        typed = fold(self.genpage.track_query.text())
        order = sorted(range(len(tracks)), key=lambda i: -max(
            fuzz.token_set_ratio(typed, fold(f"{tracks[i]['artist']} {tracks[i]['title']}")),
            fuzz.ratio(typed, fold(tracks[i]["title"]))))
        tracks = [tracks[i] for i in order][:40]
        want = picker.MAX  # 10 songs, each one CONFIRMED to have no chart: nothing shown and then taken away
        picker.set_tracks([])
        picker.empty.setText(tr("Procurando músicas sem chart…"))
        picker.empty.show()
        items = [ImportItem(parse_track(t["title"], [t["artist"]] if t["artist"] else [])) for t in tracks]
        finder = self.finder()
        sure: set[int] = set()  # no source has a chart (a source that could not answer: not sure, not shown)

        def work(job):
            # the closest ones first, a few at a time; it stops as soon as 10 songs without a chart are confirmed
            from concurrent.futures import ThreadPoolExecutor

            def one(k):
                if not job.cancelled():
                    items[k].set_find(finder.find(items[k].query, job.cancelled))
                    job.step.emit(k)

            with ThreadPoolExecutor(6) as pool:
                for start in range(0, len(items), 6):
                    if job.cancelled() or sum(1 for it in items if it.find is not None
                                              and it.find.status == MISSING) >= want:
                        break
                    list(pool.map(one, range(start, min(len(items), start + 6))))

        def step(k):
            it = items[k]
            if it.find is not None and it.find.status == MISSING:
                sure.add(k)
                picker.set_tracks([tracks[i] for i in sorted(sure)][:want])  # in order of closeness

        def done(_):
            self.genpage.track_btn.setEnabled(True)
            if not any(it.find is not None and it.find.status == MISSING for it in items):  # the real answers
                picker.empty.setText(tr("Todas as músicas desta busca já têm chart: baixe pelo Explorar."))
                picker.empty.show()

        self._start_side("Conferindo quais músicas não têm chart…", work, step, done, self.genpage)

    def _find_nochart(self, rows: list) -> None:
        """The songs of an Explorar search no chart came for: every source is asked in the background, and each
        row turns into its chart (to install) or "Sem chart" (for the AI), in the same list."""
        from ..matching.finder import FOUND, REVIEW

        if not rows:
            return
        if self.quiet:
            for r in rows:
                self.search.resolve_nochart(r, None)
            return
        items = [ImportItem(parse_track(r.name, [r.artist] if r.artist else [])) for r in rows]
        finder = self.finder()

        def work(job):  # 6 at a time: each takes about 2 s, mostly waiting on the network
            find_all(items, finder, progress=lambda k, it: job.step.emit(k), cancel=job.cancelled, workers=6)

        def show(k):
            fr = items[k].find
            ok = fr is not None and fr.status in (FOUND, REVIEW) and fr.best is not None
            self.search.resolve_nochart(rows[k], fr.best if ok else None)

        def end(_):
            for k, it in enumerate(items):
                if it.find is None:
                    self.search.resolve_nochart(rows[k], None)

        self._start_side("Procurando charts das outras músicas:", work, show, end, self.search)

    def _preview_track(self, t: dict, tracks: list | None = None, queued: bool = False) -> None:
        entries = [(play_key(x["title"], x["artist"]), lambda x=x: self._preview_track(x, queued=True))
                   for x in tracks or []]
        self.preview_result(ChartResult(provider="preview", id="", name=t["title"], artist=t["artist"],
                                        art_url=t.get("cover", "")), queued=queued, entries=entries)

    def find_charts_here(self, table, pairs: list) -> None:
        """"Procurar chart online" in a "sem chart" list: every source is searched in the background and the answer
        shows in that list's "Chart online" column, with "Instalar chart" when one is found. No change of page."""
        from ..matching.finder import FOUND, REVIEW

        if not pairs:
            return
        for t, a in pairs:
            table.set_status(t, a, "Procurando…")
        items = [ImportItem(parse_track(t, [a] if a else [])) for t, a in pairs]
        finder = self.finder()

        def work(job):
            find_all(items, finder, progress=lambda k, it: job.step.emit(k), cancel=job.cancelled)

        def step(k):
            it, (t, a) = items[k], pairs[k]
            fr = it.find
            if fr is not None and fr.status in (FOUND, REVIEW) and fr.best is not None:
                table.set_status(t, a, "✓ Chart encontrada" + (" (confira)" if fr.status == REVIEW else ""), fr.best)
            else:
                table.set_status(t, a, "Nenhuma chart online")

        def done(_):
            n = sum(1 for it in items if it.find is not None and it.find.status in (FOUND, REVIEW))
            self.toast.show_message(f"Procura terminada: {n} de {len(items)} com chart online." if n else
                                    "Nenhuma das marcadas tem chart online: dá para gerar com IA.")

        self.start_job("Procurando charts:", work, len(items), step, done)

    def find_charts_for(self, pairs: list) -> None:
        """Songs ticked in a "sem chart" list: opened in Importar playlist and looked up in every source."""
        if not pairs:
            return
        items = [ImportItem(parse_track(t, [a] if a else [])) for t, a in pairs]
        self.load_import(items, "Procurar chart online")  # it looks them up on its own

    # ------------------------------------------------------------ hearts on songs not installed (wishlist)
    def is_wished(self, name: str, artist: str) -> bool:
        key = play_key(name, artist)
        return any(play_key(w.get("title", ""), w.get("artist", "")) == key for w in self.settings.wishlist)

    def set_wished(self, name: str, artist: str, on: bool, cover: str = "", album: str = "") -> None:
        key = play_key(name, artist)
        rest = [w for w in self.settings.wishlist if play_key(w.get("title", ""), w.get("artist", "")) != key]
        if on:
            rest.append({"title": name, "artist": artist, "cover": cover, "album": album})
        self.settings.wishlist = rest
        self.settings.save()
        self._show_wishlist()
        self._player_heart()

    def _show_wishlist(self) -> None:
        """Biblioteca › Favoritos não instalados: the hearts whose song is not in the library (yet)."""
        self.library.set_wishlist([w for w in self.settings.wishlist
                                   if not self._library_copy(w.get("title", ""), w.get("artist", ""))])

    def _player_heart(self) -> None:
        cur = self.player.current or {}
        name, artist = cur.get("name") or cur.get("folder_name", ""), cur.get("artist", "")
        if cur.get("folder_name"):
            on = cur["folder_name"] in self.library.model.favorites
        else:
            on = bool(name) and self.is_wished(name, artist)
        self.player.set_fav(on, bool(name))
        from .song_card import SongCard

        for card in self.findChildren(SongCard):  # every open card of this song (Biblioteca's, the side one) at once
            info = getattr(card, "info", None) or {}
            same = (cur.get("folder_name") and info.get("_folder_name") == cur.get("folder_name")) or (
                not cur.get("folder_name") and name and play_key(info.get("name", ""), info.get("artist", ""))
                == play_key(name, artist))
            if same and info.get("fav") is not None and bool(info["fav"]) != on:
                info["fav"] = on
                card._fav_icon()

    def _player_fav(self) -> None:
        """The heart beside the player's cover: a library song goes to Favoritas, any other to the wishlist."""
        cur = self.player.current or {}
        name, artist = cur.get("name") or cur.get("folder_name", ""), cur.get("artist", "")
        if not name:
            return
        if cur.get("folder_name"):
            folder = cur["folder_name"]
            self._fav_from_card(folder, folder not in self.library.model.favorites)
            self._player_heart()
        else:
            self.set_wished(name, artist, not self.is_wished(name, artist), cur.get("cover", ""))

    def find_one_online(self, name: str, artist: str) -> None:
        """The card's "Procurar chart online": every source is asked (only title and artist are sent); a chart
        found opens in the card with "Instalar na biblioteca", else a notice suggests the AI."""
        def work(job):
            job.step.emit(("stage", f"Procurando chart online de {name}…"))
            return self.finder().find(parse_track(name, [artist] if artist else []), job.cancelled)

        def done(res):
            from ..matching.finder import FOUND, REVIEW

            human = [c for c in (res.candidates if res else []) if "chartgen" not in (c.charter or "").lower()]
            if res and res.status in (FOUND, REVIEW) and human:
                self.show_result_info(human[0])
                self.toast.show_message(tr('<b>Chart encontrada</b><br>{0}: use “Instalar na biblioteca” no cartão.').format(html.escape(name)))
            else:
                self.toast.show_message(tr('<b>Chart online não encontrada!</b><br>{0}: tente criar com IA!').format(html.escape(name)))

        self.start_job(f"Procurando chart online de {name}…", work, 0, None, done, page=self.animepage)

    def _late_card_cover(self, url: str) -> None:
        from ..providers.preview import hd_cover

        url = hd_cover(url)
        card = self.song_panel.card
        card._want_url = url
        self.card_art.attach(card, url)

    def _play_queued(self, item: dict) -> None:
        """Next/previous/shuffle: a library song, or a preview of the list it was started from."""
        if item.get("_play"):
            item["_play"]()
        else:
            self.play_song(item, queue=True)

    def _anime_preview(self, name: str, artist: str, queued: bool = False) -> None:
        an = self.animepage
        entries = [] if queued or not an.current else [
            (play_key(n, a), lambda n=n, a=a: self._anime_preview(n, a, True))
            for n, a in ((t.title or t.title_native, ", ".join(t.artists[:1])) for t in an.current.themes)]
        self.preview_result(ChartResult(provider="preview", id="", name=name, artist=artist), queued=queued,
                            entries=entries)

    def explore_playlist(self, name: str, filters: dict) -> None:
        """A genre or random playlist from Chorus Encore, opened in "Importar playlist" ready to install."""
        p = self.search.provider("chorus")
        if not p:
            return
        self.go(self.search)  # the progress shows there
        f = dict(filters)
        size, rnd = f.pop("size", 25), f.pop("random", False)
        f = {k: v for k, v in f.items() if v}
        f.setdefault("instrument", "guitar")  # the game plays the guitar: only charts that have it

        def work(job):
            res = random_playlist(p.advanced, size, **f) if rnd else p.advanced(1, size, **f)[0]
            return f"{len(res)} músicas encontradas", res

        def done(result):
            from .genre_covers import GenreCard

            GenreCard.stop_all()  # the clicked genre cover shows its picture again
            if isinstance(result, Exception):
                self.toast.show_message(tr('“{0}” deu erro: o Chorus Encore não respondeu.').format(name))
                if not self.quiet:
                    QMessageBox.warning(self, tr_live(name), tr_live(tr('O Chorus Encore não respondeu: {0}').format(result)))
                return
            if not isinstance(result, tuple):
                return
            if result[1]:
                self.toast.show_message(tr('“{0}” pronta: {1} músicas.').format(name, len(result[1])))
            if not result[1]:
                if not self.quiet:
                    self.inform(name, tr("Nenhuma música combina com esses filtros."))
                return
            self.load_import(to_import_items(result[1], f"Chorus Encore — {name}"), name, auto_find=False)
            # genre playlists too: "Atualizar" draws other charts of the same genre (random pages of Encore)
            self._last_random = (name, {**filters, "random": True})
            self.importer.again_btn.show()

        if not self.start_job(f"Montando {name}…", work, 0, None, done, page=self.search):
            from .genre_covers import GenreCard

            GenreCard.stop_all()  # another task in the way: nothing is loading

    def album_songs(self, album: str, artist: str = "") -> None:
        """Click on an album: all its songs (Deezer's catalog) in "Importar playlist", where the charts are looked
        up, each one can be heard, marked, installed or sent to the AI generator."""
        from ..providers.preview import album_tracks

        album = album.strip()
        if not album:
            return
        self.go(self.importer)

        def work(job):
            res = album_tracks(album, artist)
            return f"{len(res[2])} músicas no álbum", res

        def done(result):
            if isinstance(result, Exception):
                self.toast.show_message(tr('Não consegui abrir o álbum “{0}”: {1}').format(album, result))
                return
            if not isinstance(result, tuple):
                return
            title, who, tracks = result[1]
            if not tracks:
                self.toast.show_message(tr('Não achei o álbum “{0}” no catálogo do Deezer.').format(album))
                return
            items = []
            for t in tracks:
                q = parse_track(t["title"], [t["artist"]] if t["artist"] else [], t["album"], t["seconds"] * 1000,
                                t.get("isrc", ""))
                q.art_url = t["cover"]
                items.append(ImportItem(q))
            self.load_import(items, f"Álbum — {who + ' - ' if who else ''}{title}")

        self.start_job(f"Montando o álbum {album}…", work, 0, None, done, page=self.importer)

    def artist_charts(self, artist: str) -> None:
        """Click on an artist: every chart of that exact artist name in Chorus Encore, shown in Explorar."""
        p = self.search.provider("chorus")
        if not p or not artist:
            return
        self.go(self.search)

        def work(job):
            res, found = p.advanced(1, 50, artist=artist, artist_exact=True)
            page = 2
            while len(res) < min(found, 200) and not job.cancelled():
                more = p.advanced(page, 50, artist=artist, artist_exact=True)[0]
                if not more:
                    break
                res += more
                page += 1
            return res, found

        def done(result):
            if isinstance(result, Exception):
                if not self.quiet:
                    QMessageBox.warning(self, tr("Explorar"), tr_live(tr('O Chorus Encore não respondeu: {0}').format(result)))
                return
            self.search.show_artist(artist, *result)

        self.start_job(f"Charts de {artist}…", work, 0, None, done, page=self.search)

    def install_result(self, r) -> None:
        self._offer_folder()
        if not self.root or not Path(self.root).is_dir():
            QMessageBox.warning(self, tr("Biblioteca"), tr("Escolha primeiro a pasta da biblioteca (Dashboard ou Configurações)."))
            return
        if self._install_thread:
            return
        p = self.search.provider(r.provider)
        if not p or not p.can_download:
            return
        msg = (f"Instalar “{r.artist} - {r.name}”" + (f" (charter: {r.charter})" if r.charter else "") +
               tr(" de {0}?\n\nO pacote é baixado para uma pasta temporária, conferido com as regras do Switch Hero e copiado para uma pasta NOVA na biblioteca; nenhuma pasta existente é alterada. Programas ou scripts dentro do pacote nunca são copiados nem executados.").format(p.name))
        if r.has_video:
            msg += "\n\nO vídeo de fundo não é baixado agora: ele será adicionado depois, já comprimido."
        if self.settings.simulation:
            msg += "\n\nModo de simulação ligado: o pacote é baixado e conferido, mas nada é gravado na biblioteca."
        # no question first: the button turns and the song is installed; the rules stay the same
        self.__dict__.setdefault("_seen_notes", set()).add("install")  # answered yes: not asked again this session
        self._work_dir = new_work_dir(self.settings.temp_path)
        self._start_install(p, r, allow_duplicate=False)

    def install_local_package(self, path: str = "") -> None:
        """A song or pack the user downloaded (.sng, .zip, .7z, .rar or a folder)."""
        if not self.root or not Path(self.root).is_dir():
            QMessageBox.warning(self, tr("Biblioteca"), tr("Escolha primeiro a pasta da biblioteca (Dashboard ou Configurações)."))
            return
        path = path or self.search.choose_package()
        if not path:
            return
        if Path(path).suffix.lower() in (".7z", ".rar") and not tools.find_7zip() and not self.quiet:
            ask = QMessageBox.question(self, tr("7-Zip"), tr("Para abrir .7z e .rar com segurança o melhor é o 7-Zip (cerca de "
                                       "2 MB). Instalar agora?\n\nNão = tentar com o descompactador do Windows."),
                                       QMessageBox.Yes | QMessageBox.No | QMessageBox.Cancel)
            if ask == QMessageBox.Cancel:
                return
            if ask == QMessageBox.Yes:
                self.install_tool("7zip", then=lambda: self.install_local_package(path), confirmed=True)
                return
        name = Path(path).name
        simulate = self.settings.simulation
        msg = (f"Instalar as músicas de “{name}”?\n\nO pacote é aberto em uma pasta temporária; programas e scripts "
               "não são extraídos nem executados. Cada música é conferida com as regras do Switch Hero e vai para "
               "uma pasta NOVA; charts que já estão na biblioteca são puladas. Vídeos ficam para depois, comprimidos.")
        if simulate:
            msg += "\n\nModo de simulação ligado: nada é gravado na biblioteca."
        if not self.quiet and QMessageBox.question(self, tr("Instalar pacote"), tr_live(msg)) != QMessageBox.Yes:
            return
        known = {s["chart_md5"]: s["folder_name"] for s in self.catalog.songs(self.root) if s.get("chart_md5")}
        root, journal = self.root, self.journal
        temp = self.settings.temp_path if self.settings.temp_path and Path(self.settings.temp_path).is_dir() else None

        def work(job):
            return install_package(journal, root, path, f"arquivo {name}", known, simulate=simulate,
                                   staging_parent=temp, progress=lambda n, t, label: job.step.emit((n, t, label)),
                                   cancel=job.cancelled)

        def step(info):
            n, t, label = info
            self.search.bar.setRange(0, t)
            self.search.bar.setValue(n)
            self.search.bar.setFormat(tr('Instalando {0} de {1}: {2}').format(n + 1, t, label))

        def done(songs):
            self.last_package = songs
            self.history.refresh()
            ok = [s for s in songs if s.result.ok]
            lines = [tr("{0} de {1} música(s) ").format(len(ok), len(songs)) + (tr("seriam instaladas (simulação).") if simulate
                                                             else "instaladas."), ""]
            for s in songs:
                r = s.result
                lines.append(("✔ " if r.ok else "✘ ") + s.label + ("" if r.ok else f" — {r.error}"))
            skipped = [x for s in songs for x in s.result.skipped]
            if skipped:
                lines += ["", "Não copiados:"] + skipped[:15] + ([f"… e mais {len(skipped) - 15}"] if len(skipped) > 15 else [])
            self.search.status.setText(html_escape(lines[0]))
            if not self.quiet:
                self.inform(tr("Instalar pacote"), "\n".join(lines))
            if ok and not simulate:
                self.start_scan()

        self.start_job("Abrindo o pacote…", work, 0, step, done, self.search)

    def _start_install(self, provider, r, allow_duplicate: bool) -> None:
        known = {s["chart_md5"]: s["folder_name"] for s in self.catalog.songs(self.root) if s.get("chart_md5")}
        self._install_thread = QThread(self)
        self._install_worker = InstallWorker(provider, r, self._work_dir, self.journal, self.root, known,
                                             self.settings.simulation, allow_duplicate)
        self._install_worker.moveToThread(self._install_thread)
        self._install_thread.started.connect(self._install_worker.run)
        self._install_worker.progress.connect(self.search.install_progress)
        self._install_worker.done.connect(self._install_done)
        self._install_worker.failed.connect(self._install_failed)
        self.search.install_started()
        self._install_thread.start()
        self._install_started = time.monotonic()
        task_sound(self, "start")

    def cancel_install(self) -> None:
        if self._install_worker:
            self._install_worker.cancel()

    def _stop_install_thread(self):
        w = self._install_worker
        if self._install_thread:
            self._install_thread.quit()
            self._install_thread.wait()
        self._install_thread = self._install_worker = None
        return w

    def _install_done(self, res) -> None:
        task_sound(self, "end", getattr(self, "_install_started", None))
        w = self._stop_install_thread()
        self.last_install = res
        if not res.ok and res.duplicate_of and not w.allow_duplicate and not self.quiet:
            ask = (tr("Este mesmo chart já está na biblioteca, na pasta “{0}”.\n\nInstalar outra cópia mesmo assim? (Ela ficaria em uma pasta separada; nada é apagado.)").format(res.duplicate_of[0]))
            if QMessageBox.question(self, tr("Chart repetido"), tr_live(ask), QMessageBox.Yes | QMessageBox.No,
                                    QMessageBox.No) == QMessageBox.Yes:
                self._start_install(w.provider, w.result, allow_duplicate=True)  # package already downloaded
                return
        remove_work_dir(self._work_dir)
        self._work_dir = ""
        self.search.install_finished()
        self.history.refresh()
        if res.ok:
            name = Path(res.folder).name
            lines = [("Simulação: seria instalada" if res.simulated else "Instalada") + tr(" na pasta “{0}”.").format(name),
                     "", "Arquivos: " + ", ".join(res.files)]
            if res.skipped:
                lines += ["", "Não copiados:"] + res.skipped
            if res.warnings:
                lines += ["", "Avisos:"] + res.warnings
            if not self.quiet:  # a short notice, not a window to close
                self.toast.show_message(("Simulação: seria instalada" if res.simulated else "Instalada") + f": {name}",
                                        folder="" if res.simulated else res.folder)
            if not res.simulated:
                self._last_saved = res.folder
            if not res.simulated:
                self.start_scan()
        elif not self.quiet:
            if "5 trastes" in (res.error or "") and self._try_other_chart(w.result):
                return  # that package has no guitar the game plays: another chart of the song is tried
            QMessageBox.warning(self, tr("Instalação"), tr_live(tr('A música não foi instalada.\n\n{0}\n\nNenhum arquivo da biblioteca foi alterado.').format(res.error)))

    def _try_other_chart(self, r) -> bool:
        """The chart had no playable 5-fret track (only drums, for example): looks for the same song once more
        and installs the next chart that lists guitar (at most 3 tries per song). False: nothing to try."""
        if r is None:
            return False
        key = play_key(r.name, r.artist)
        tried = self.__dict__.setdefault("_alt_tried", {}).setdefault(key, set())
        tried.add((r.provider, r.id))
        if len(tried) > 3:
            return False
        self.toast.show_message(tr('<b>{0}</b><br>Essa chart não tem guitarra jogável no Switch Hero. Procurando outra chart da mesma música…').format(html.escape(r.name)))

        def work(job):
            job.step.emit(("stage", f"Procurando outra chart de {r.name}…"))
            return self.finder().find(parse_track(r.name, [r.artist] if r.artist else []), job.cancelled).candidates

        def done(cands):
            nxt = next((c for c in cands or [] if (c.provider, c.id) not in tried and c.guitar), None)
            if nxt is None:
                self.inform(tr("Instalação"), tr('{0}: nenhuma outra chart com guitarra jogável foi encontrada. Nenhum arquivo da biblioteca foi alterado.').format(r.name))
                return
            self.install_result(nxt)

        return bool(self.start_job(f"Procurando outra chart de {r.name}…", work, 0, None, done))

    def _install_failed(self, msg: str) -> None:
        self._stop_install_thread()
        remove_work_dir(self._work_dir)
        self._work_dir = ""
        self.search.install_finished()
        self.last_install = msg
        if "cancelado" not in msg:
            with open(app_data_dir() / "erros.log", "a", encoding="utf-8") as f:
                f.write(msg + "\n")
        if not self.quiet:
            QMessageBox.warning(self, tr("Instalação"), tr_live(tr('A música não foi instalada.\n\n{0}\n\nNenhum arquivo da biblioteca foi alterado.').format(msg)))

    # ------------------------------------------------------------ playlist import

    # Searches only read the internet: they run beside a long download/conversion instead of waiting behind it.
    SIDE_JOBS = ("Procurando o anime", "Procurando as músicas de", "Procurando o áudio oficial", "Procurando vídeos",
                 "Montando ", "Charts de ", "Buscando áudios")

    def start_job(self, what: str, fn, total: int, on_step, on_done, page=None, text_is_error: bool = False) -> bool:
        side_page = page or self.importer
        if self._job_thread and what.startswith(self.SIDE_JOBS) and side_page is not self._job_page                 and not getattr(side_page, "busy", ""):
            return self._start_side(what, fn, on_step, on_done, side_page)
        ai = ("Gerando a chart", "Preparando o chartgen", "Conferindo o áudio")
        if self._job_thread and str(self._job_what).startswith(ai) and not what.startswith(ai[:2]):
            # the AI takes many minutes: downloads, conversions, lyrics… run beside it in their own thread
            return self._start_side(what, fn, on_step, on_done, side_page)
        if self._job_thread:  # one at a time: the next waits in "Na fila" and starts by itself
            self._job_queue.append((what, fn, total, on_step, on_done, page, text_is_error))
            self.tasks.set_waiting([q[0] for q in self._job_queue])
            return True
        self._job_page = page or self.importer
        self._job_what = what
        self._job_spec = (what, fn, total, on_step, on_done, page, text_is_error)  # (to run it again after an update)
        if DOWNLOAD_JOBS.match(what):
            self._downloaded = True  # a sound and a notice when the line of tasks is empty again
        self._job_text_is_error = text_is_error  # only workers that report failure as a plain message
        self._job_page.set_busy(what, total)
        self.tasks.set_running(what)
        self._job_thread = QThread(self)
        self._job = Job(fn)
        self._job.moveToThread(self._job_thread)
        self._job_thread.started.connect(self._job.run)
        self._job_stage = ""
        self._job.step.connect(self.relay.wrap(self._remember_stage), Qt.DirectConnection)  # the Central de Tarefas shows what it does now
        if on_step:
            self._job.step.connect(self.relay.wrap(on_step), Qt.DirectConnection)
        self._job.done.connect(self.relay.wrap(lambda result: (self._job_history(result), self._stop_job(),
                                                               self._end_sound(), on_done(result))))
        self._job.failed.connect(self.relay.wrap(self._job_failed))
        self._job_thread.start()
        # lyrics and the video search of one song come back almost at once: no sounds, no bar for them
        silent = self._job_page is self.lyricspage or what.startswith(self.QUIET_JOBS)
        self._silent_job = silent
        if silent:
            if self._job_page is self.lyricspage:  # lyrics: only the new start sound (they end almost at once)
                task_sound(self, "start")
            self._task_sound_at = time.monotonic() + 3600  # (the notices' chime waits too, until it ends)
        else:
            task_sound(self, "start")  # two soft notes going up: it began (once, when several start together)
        self._job_started = time.monotonic()
        QTimer.singleShot(0, self._tick_tasks)  # the bar's time counts from now, not from the next look at the tasks
        return True

    def _remember_stage(self, item) -> None:
        if isinstance(item, tuple) and len(item) == 2 and item[0] == "stage" and isinstance(item[1], str):
            self._job_stage = item[1].strip()

    def _start_side(self, what: str, fn, on_step, on_done, page) -> bool:
        """A read-only search in its own thread while the main task keeps going."""
        thread, job = QThread(self), Job(fn)
        self._side = getattr(self, "_side", [])
        entry = (thread, job, what, page)
        self._side.append(entry)
        page.set_busy(what, 0)
        job.moveToThread(thread)
        thread.started.connect(job.run)
        if on_step:
            job.step.connect(self.relay.wrap(on_step), Qt.DirectConnection)

        def finish(result=None, error: str = "") -> None:
            thread.quit()
            thread.wait()
            if entry in self._side:
                self._side.remove(entry)
            main = self._job_thread is not None and getattr(self, "_job_page", None) is page
            page.set_busy(self._job_what if main else "")  # the page's own task, if any, still shows
            if error:
                self.tasks.add_history(what, False, error)
                self.last_job_error = error
                if not self.quiet:
                    QMessageBox.warning(self, tr("Tarefa"), tr_live(error))
            else:
                on_done(result)

        job.done.connect(self.relay.wrap(lambda r: finish(r)))
        job.failed.connect(self.relay.wrap(lambda m: finish(error=m)))
        thread.start()
        return True

    def _stop_job(self) -> None:
        if self._job_thread:
            self._job_thread.quit()
            self._job_thread.wait()
        self._job_thread = self._job = None
        self.tasks.set_running("")
        if self._job_page:
            self._job_page.set_busy("")
        if self._job_queue:
            nxt = self._job_queue.pop(0)
            self.tasks.set_waiting([q[0] for q in self._job_queue])
            QTimer.singleShot(0, lambda: self.start_job(*nxt))
        elif getattr(self, "_downloaded", False):
            QTimer.singleShot(0, self._maybe_all_done)  # after on_done, which may chain videos and lyrics

    def _maybe_all_done(self) -> None:
        if self._job_thread is None and not self._job_queue and getattr(self, "_downloaded", False):
            self._downloaded = False
            self.all_done()

    def all_done(self, text: str = "Tudo pronto: terminei os downloads e instalações que você pediu.") -> None:
        """Basic system sound plus a phone-style notice at the top that goes away by itself."""
        self.last_notice = text
        if self.quiet:
            return
        self._beep()
        folder, self._last_saved = getattr(self, "_last_saved", ""), ""  # once: a later program install has none
        self.toast.show_message(text, folder=folder)

    def _explained(self, what: str) -> bool:
        """The long explanation (temporary folder, rules, undo) is asked once per session; later it is skipped."""
        seen = self.__dict__.setdefault("_seen_notes", set())
        if what in seen:
            return True
        seen.add(what)
        return False

    def inform(self, title: str, text: str, sound: bool = False, folder: str = "") -> None:
        """A finished task or a short note: an in-app notice from the top that fades away (no window to close)."""
        self.last_notice = f"{title}: {text}"
        if self.quiet:
            return
        if sound:
            self._beep()
        title = tr_live(title)
        lines = [tr_live(x) for x in text.split("\n") if x.strip()]
        body = "<br>".join(html.escape(x) for x in lines[:6]) + ("<br>…" if len(lines) > 6 else "")
        self.toast.show_message(tr('<b>{0}</b><br>{1}').format(html.escape(title), body), 6 + min(4, len(lines)), folder)

    def _beep(self) -> None:
        """Nothing: the notice that comes with it plays its own chime (no double sound)."""

    def cancel_job(self) -> None:
        """A page's own Cancelar stops that page's work (also a search running beside a download) on the first
        click; elsewhere (the Central de Downloads) the running task."""
        btn = self.sender()
        page = next((self.stack.widget(i) for i in range(self.stack.count())
                     if getattr(self.stack.widget(i), "cancel_btn", None) is btn), None) if btn else None
        if page is not None and self._cancel_page(page):
            return
        if self._job:
            self._cancel_running()

    QUIET_JOBS = ("Procurando vídeos",)  # quick ones: no sound and no progress bar
    READ_ONLY = ("Procurando", "Pesquisando", "Buscando", "Conferindo", "Montando ", "Charts de ")

    def _cancel_running(self) -> None:
        """Cancelar. A search (it only reads) lets go at once: the screen is free, the next task starts and the
        answers still on the way are thrown away when they come. A task that writes stops at its next safe
        point, as before (never half a file)."""
        job, thread = self._job, self._job_thread
        if job is None:
            return
        job.cancel()
        if not str(getattr(self, "_job_what", "")).startswith(self.READ_ONLY) or thread is None:
            return
        for sig in (job.done, job.failed, job.step):
            try:
                sig.disconnect()
            except (RuntimeError, TypeError):
                pass
        orphans = self.__dict__.setdefault("_orphans", [])
        orphans.append((thread, job))  # kept alive until its thread ends by itself
        job.done.connect(lambda *_: thread.quit())
        job.failed.connect(lambda *_: thread.quit())
        thread.finished.connect(lambda: (thread, job) in orphans and orphans.remove((thread, job)))
        self.tasks.add_history(getattr(self, "_job_what", "") or "Tarefa", False, "Cancelada pelo usuário")
        self._job_thread = self._job = None  # (so _stop_job does not wait for it)
        self._silent_job = False
        self._stop_job()

    def _cancel_page(self, page) -> bool:
        """Stops everything of this page: its running task, its side searches and what waits in the queue."""
        hit = False
        for entry in list(getattr(self, "_side", [])):
            if entry[3] is page:
                entry[1].cancel()
                hit = True
        before = len(self._job_queue)
        self._job_queue = [q for q in self._job_queue if (q[5] or self.importer) is not page]
        if len(self._job_queue) != before:
            self.tasks.set_waiting([q[0] for q in self._job_queue])
            hit = True
        if self._job is not None and self._job_page is page:
            self._cancel_running()
            hit = True
        return hit

    def _job_history(self, result) -> None:
        # Failure arrives as an Exception (tools) or, for jobs started with text_is_error, a message (Spotify).
        # A (message, wrote) pair (videos, lyrics) finished and its message says what happened. Runs before
        # _stop_job, while the job still knows whether it was cancelled.
        what = getattr(self, "_job_what", "") or "Tarefa"
        if self._job is not None and self._job.cancelled():
            self.tasks.add_history(what, False, "Cancelada pelo usuário")
        elif isinstance(result, tuple) and len(result) == 2 and isinstance(result[0], str):
            self.tasks.add_history(what, True, result[0])
        else:
            err = isinstance(result, Exception) or getattr(self, "_job_text_is_error", False) and isinstance(result, str) and bool(result)
            self.tasks.add_history(what, not err, str(result) if err else "")

    def _end_sound(self) -> None:
        if getattr(self, "_silent_job", False):
            self._silent_job = False
            self._task_sound_at = time.monotonic()  # the notice of the result comes right after: no chime either
        else:
            task_sound(self, "end", getattr(self, "_job_started", None))  # only after 3 s or more

    def _job_failed(self, msg: str) -> None:
        self._end_sound()
        page = self._job_page
        what = getattr(self, "_job_what", "") or "Tarefa"
        spec = getattr(self, "_job_spec", None)
        self.tasks.add_history(what, False, msg)
        self._stop_job()
        if msg != "Cancelado" and self._update_and_retry(msg, spec):
            if page:
                page.fill()
            return
        if page:
            page.fill()
        self.last_job_error = msg
        if getattr(self, "_gen_chain", False) and what.startswith("Gerando a chart"):
            # step 2's list: a song that failed is skipped; Cancelar stops the list
            if "Cancelado" not in msg and self.genpage.next_pending(getattr(self, "_chain_name", "")):
                self.toast.show_message(tr('Não deu para gerar esta música ({0}). Indo para a próxima da lista…').format(msg[:80]))
                QTimer.singleShot(0, self.gen_from_youtube)
                return
            self._gen_chain = self._chain_cpu = False
        if msg == "Cancelado":  # the user's own click: no error box
            self.toast.show_message(tr('{0}: cancelado.').format(what))
        elif not self.quiet:
            QMessageBox.warning(self, tr("Tarefa"), tr_live(msg))

    def finder(self) -> ChartFinder:
        mb = MusicBrainz(self.webcache) if self.settings.use_musicbrainz else None
        finder = ChartFinder(self.chart_sources, mb, self.webcache)
        if "PYTEST_CURRENT_TEST" not in os.environ:  # (the tests never ask the internet)
            finder.anime = self.namer.names_for
            finder.shelf = self.anime_shelf()
            finder.anime_here = self.namer.local.ready
        return finder

    def anime_shelf(self):
        """The Japanese charts kept on this PC (providers.shelf); None without Chorus Encore among the sources."""
        if not hasattr(self, "_shelf"):
            from ..core.config import app_data_dir
            from ..providers.shelf import AnimeShelf

            source = next((p for p in self.chart_sources if hasattr(p, "advanced")), None)
            self._shelf = AnimeShelf(app_data_dir() / "charts_japan.json", source) if source else None
        return self._shelf

    def _fill_shelf(self) -> None:
        """Importar, Modo Anime or Biblioteca opened: the lists kept on this PC (the songs of the anime; the Japanese
        charts) are brought or renewed in the background, giving way to any search."""
        page = self.stack.currentWidget()
        if page not in (self.importer, self.animepage, self.library) or self.quiet or "PYTEST_CURRENT_TEST" in os.environ:
            return
        self.namer.local.refresh(self.anime_songs_ready.emit)
        if page is not self.library and self.anime_shelf():
            self.anime_shelf().refresh(lambda: bool(self._job_thread))

    def _import_animes(self) -> None:
        """Which songs of the playlist are from an anime, with a chart or without: in the background, from the list
        kept on this PC (nothing is asked to any site)."""
        import copy

        from ..matching.japanese import has_japanese

        items = self.importer.items
        if not items or not self.namer.local.ready():
            return

        def look():
            # the ones in our letters first: the first Japanese one may wait for its dictionary to load
            for it in sorted(items, key=lambda x: has_japanese(" ".join((x.query.title, *x.query.artists)))):
                if not any(x is it for x in self.importer.items):
                    return  # another playlist (the same songs may be in a new list: ordered again, resumed)
                if it.query.official.get("anime_name"):
                    continue
                q = copy.deepcopy(it.query)  # (the search may be using the song's own names now)
                self.namer.names_for(q)
                if q.official.get("anime_name"):
                    it.query.official["anime_name"] = q.official["anime_name"]
                    try:
                        self.import_anime.emit(it)
                    except RuntimeError:
                        return  # the window closed
        threading.Thread(target=look, daemon=True).start()

    def _library_cover(self, folder_name: str) -> str:
        """The cover file of a library song (by folder name), or "" when it has none."""
        s = next((x for x in self._library_songs() if x["folder_name"] == folder_name), None)
        if not s or not s.get("cover_file"):
            return ""
        p = Path(self.root) / folder_name / s["cover_file"]
        return str(p) if p.is_file() else ""

    def _library_songs(self) -> list[dict]:
        return self.catalog.songs(self.root) if self.root else []

    def _save_queue(self, *_):
        if self.importer.items:
            try:
                self.queue.save(self.importer.list_name, self.importer.items)
            except OSError:
                pass  # the queue is a convenience; never stop the work for it

    def import_resume(self) -> None:
        got = self.queue.load()
        if not got:
            self.importer.show_resume(0)
            return
        name, items, _ = got
        self.load_import(items, name, auto_find=False)

    def load_import(self, items: list[ImportItem], name: str, auto_find: bool = True, cover: bytes = b"") -> None:
        check_library(items, self._library_songs())
        self.importer.again_btn.hide()  # only an Explorar playlist can be drawn again
        self.importer.set_items(items, name)
        self._page_push(self.importer, ("list", self.importer.items, name, cover))
        self.importer.set_cover(cover)
        if not self.quiet:  # tests stay offline
            self.importer.fetch_covers(self._query_cover)
        self.importer.show_resume(0)
        self._save_queue()
        self.nav.setCurrentRow(self.stack.indexOf(self.importer))
        if items:  # the first song chosen, its card open on the right
            self.importer.table.selectRow(0)
            self._import_card()
        if auto_find:
            self.import_find()

    def import_file(self, path: str = "") -> None:
        path = path or choose_file(self)
        if not path:
            return
        try:
            items = load_file_items(path)
        except (ValueError, OSError) as e:
            QMessageBox.warning(self, tr("Importar lista"), tr_live(tr('Não consegui ler a lista.\n\n{0}').format(e)))
            return
        if not items:
            self.inform(tr("Importar lista"), tr("A lista não tem músicas."))
            return
        self.load_import(items, Path(path).name)

    spotify_public = staticmethod(read_public)  # replaced by a fake in tests
    track_cover = staticmethod(track_cover)

    @staticmethod
    def _query_cover(q) -> str:
        """A song of the import list without a picture: Spotify's when it came from there, else the Deezer cover
        found by title and artist (only those are sent)."""
        if q.link:
            url = track_cover(q.link)
            if url:
                return url
        artist = q.artists[0] if q.artists else ""
        try:  # Deezer first (small, fast), then iTunes/MusicBrainz, as in Modo Anime and Explorar
            from ..providers.preview import find_hd_cover

            return (find_preview(q.title, artist) or {}).get("cover", "") or find_hd_cover(q.title, artist, deadline=8)
        except Exception:  # noqa: BLE001 (no cover: the drawn one stays)
            return ""

    def import_spotify(self) -> None:
        link = self.importer.link.text().strip()
        if not link:
            return
        cid = ""  # no Spotify login: only what the public page shows (the first 100 songs of a playlist)
        client = SpotifyClient(cid)
        public = self.spotify_public

        def read(job):
            """Public page first (no login, no account involved). The user's own login only when they turned
            it on in Settings and the page cannot give the whole list (private playlist, more than 100 songs).
            A Deezer link is read from Deezer's public API (no login, no 100-song limit)."""
            from ..importers.deezer import deezer_link, read_deezer
            from ..importers.youtube import read_youtube, youtube_link

            for is_it, reader in ((deezer_link, read_deezer), (youtube_link, read_youtube)):
                if is_it(link):
                    try:
                        return reader(link)
                    except SpotifyError as e:
                        return str(e)
            try:
                pl = public(link)
            except SpotifyError as e:
                if not cid:
                    return str(e)
                pl = None
            if pl is not None and not (pl.truncated and cid):
                return pl
            try:
                if not client.connected:
                    client.login(cancel=job.cancelled)
                return client.read(link, progress=lambda n, t: job.step.emit((n, t)), cancel=job.cancelled)
            except (SpotifyError, HttpError) as e:
                return pl if pl is not None else str(e)

        def with_cover(pl):
            # Only Spotify's own image servers, at most 2 MB; a missing cover never stops the import.
            host = urllib.parse.urlparse(pl.cover_url).hostname or ""
            if pl.cover_url.startswith("https://") and (host.endswith(".spotifycdn.com") or host.endswith(".scdn.co")
                                                        or host.endswith(".dzcdn.net") or host == "i.ytimg.com"):
                try:
                    pl.cover = get_bytes(pl.cover_url, max_bytes=2 * 1024 * 1024)
                except (HttpError, OSError):
                    pass
            return pl

        def step(nt):
            n, t = nt
            self.importer.bar.setRange(0, t)
            self.importer.bar.setValue(n)

        def done(pl):
            self.importer.set_spotify_info(cid, client.connected)
            if isinstance(pl, str):
                self.last_job_error = pl
                self.importer.summary.setText(pl)
                if not self.quiet:
                    QMessageBox.warning(self, tr("Spotify"), tr_live(pl))
                return
            msg = (f"Spotify ({KIND_PT.get(pl.kind, pl.kind)}): {pl.name}" +
                   (f" ({pl.skipped} itens que não são músicas ignorados)" if pl.skipped else ""))
            if pl.truncated:
                msg += " (as 100 primeiras músicas)"
            self.load_import([ImportItem(q) for q in pl.tracks], msg, cover=pl.cover)

        def work(job):
            pl = read(job)
            return pl if isinstance(pl, str) else with_cover(pl)

        self.start_job("Lendo o Spotify…", work, 0, step, done, text_is_error=True)

    # ------------------------------------------------------------ export to the Switch (§21)

    def _export_target(self):
        kind, d = self.exportpage.destination()
        s = self.settings
        s.export_mode = kind
        if kind == "ftp":
            s.export_ftp_host, s.export_ftp_port = d
            s.save()
            host, port = d
            return lambda: FtpTarget(host, port)
        if kind == "clonehero":
            s.export_ch_path = self.exportpage.path.text().strip()
        else:
            s.export_path = self.exportpage.path.text().strip()
        s.save()
        songs_dir = d.songs
        return lambda: FolderTarget(songs_dir)

    def _export_songs(self) -> list[dict]:
        if self.exportpage.scope.currentData() == "selected":
            return self.library.selected_songs()
        return self._library_songs()

    def export_compare(self) -> None:
        if not self._library_ok():
            return
        songs = self._export_songs()
        if not songs:
            return
        make, root = self._export_target(), self.root

        def work(job):
            target = make()
            try:
                return plan_export(target, songs, root, lambda n, t: job.step.emit((n, t)), job.cancelled)
            finally:
                target.close()

        def step(v):
            self.exportpage.bar.setRange(0, v[1])
            self.exportpage.bar.setValue(v[0])

        def done(plan):
            self.exportpage.show_plan(plan)
            self.last_export = (plan, None, "")

        self.start_job("Comparando com o destino…", work, len(songs), step, done, self.exportpage)

    def export_run(self) -> None:
        plan = self.exportpage.plan
        if not plan or plan.error or not plan.file_count:
            return
        simulate = self.settings.simulation
        msg = (tr("{0}\n\nDestino: {1}\n\nNada é apagado. Arquivos substituídos no destino ganham antes uma cópia de segurança no PC. Se o cartão sair ou o Wi-Fi cair, a exportação para sem deixar arquivo pela metade com nome final; é só exportar de novo para continuar.").format(plan.summary(), plan.target))
        if simulate:
            msg += "\n\nModo de simulação: nada será copiado; só o relatório."
        if not self.quiet and QMessageBox.question(self, tr_live(self.exportpage.title.text()), tr_live(msg)) != QMessageBox.Yes:
            return
        make = self._export_target()
        backup = app_data_dir() / "backups_exportacao" / time.strftime("%Y%m%d-%H%M%S")

        def work(job):
            if simulate:
                return ExportResult(finished=time.time())
            target = make()
            try:
                return run_export(target, plan, backup,
                                  lambda done, total, name: job.step.emit((done, total, name)), job.cancelled)
            finally:
                target.close()

        def step(v):
            done, total, name = v
            bar = self.exportpage.bar
            bar.setRange(0, 1000)
            bar.setValue(int(done * 1000 / total) if total else 0)
            bar.setFormat(tr('{0} — {1} de {2}').format(name, format_size(done), format_size(total)))

        def done(res):
            report = export_report(plan, res, simulate)
            path = save_report(report, "exportacao")
            self.last_export = (plan, res, report)
            self.tasks.refresh()
            first = ("Simulação concluída" if simulate else
                     "Exportação interrompida" if res.interrupted else
                     "Exportação cancelada" if res.cancelled else "Exportação concluída")
            self.exportpage.summary.setText(tr("{0}: {1} arquivos de {2} músicas copiados.").format(first, res.copied, len(res.songs_done))
                                            + (tr(" {0} com falha.").format(len(res.failed)) if res.failed else ""))
            self.exportpage.plan = None
            self.exportpage._update_buttons()
            if not self.quiet:
                box = QMessageBox(QMessageBox.Warning if res.interrupted or res.failed else QMessageBox.Information,
                                  self.exportpage.title.text(), first + (tr(". Relatório salvo em {0}.").format(path) if path else "."),
                                  parent=self)
                box.setDetailedText(report)
                box.exec()

        self.start_job("Exportando…", work, 0, step, done, self.exportpage)

    # ------------------------------------------------------------ chart generation (§11)

    # ------------------------------------------------------------ external programs

    def refresh_tools(self) -> None:
        status = tools.status(self.settings.chartgen_path)
        self.toolspage.set_status(status)
        self.home.setup.setVisible(not self.settings.setup_done)
        self.home.setup.show_state(self.settings.game, self.root, status, self.settings.language)
        self._show_card()

    def check_tool_updates(self) -> None:
        """Once per start, in the background; offline it says nothing."""
        threading.Thread(target=lambda: self.updates_found.emit(tools.check_updates()), daemon=True).start()

    def _auto_update_tools(self, keys: list) -> None:
        """On every start, in the background: a newer official version of a program this app installed (FFmpeg,
        Deno, 7-Zip, yt-dlp) is installed by itself, with the same SHA-256 check (no question asked)."""
        self.home.show_updates([])
        if keys and not self.quiet:
            self.update_tools(list(keys))

    TOOL_HINTS = {"ytdlp": ("yt-dlp", "yt_dlp", "sign in to confirm", "unable to extract", "nsig extraction",
                            "requested format is not available", "http error 403: forbidden"),
                  "ffmpeg": ("ffmpeg exited", "ffprobe failed", "ffmpeg falhou", "unknown encoder"),
                  "deno": ("deno exited", "no javascript runtime", "js runtime"),
                  "7zip": ("7-zip falhou", "7z exited", "unsupported compression method")}

    def _update_and_retry(self, msg: str, spec) -> bool:
        """An error that comes from one of the extra programs: its newest official version is installed and the
        task runs once more (an old yt-dlp is the usual cause when YouTube changes). True when it does so."""
        low = (msg or "").lower()
        # (also the copies that came inside the zip: the newer one is installed beside them and is used first)
        keys = [k for k, words in self.TOOL_HINTS.items() if any(w in low for w in words)]
        if not keys or not spec or self.quiet or getattr(self, "_retried", None) == spec[0]:
            return False
        self._retried = spec[0]
        names = ", ".join({"ytdlp": "yt-dlp", "ffmpeg": "FFmpeg", "deno": "Deno", "7zip": "7-Zip"}[k] for k in keys)
        self.toast.show_message(tr('Deu erro; atualizando {0} para a versão mais nova e tentando de novo…').format(names))

        def again():
            self.start_job(*spec)

        def chain(rest):
            if rest:
                self.install_tool(rest[0], then=lambda: chain(rest[1:]), confirmed=True, update=True)
            else:
                QTimer.singleShot(0, again)

        chain(keys)
        return True

    def update_tools(self, keys: list) -> None:
        # one after the other (one job at a time); each keeps the SHA-256 check of a normal install
        if keys:
            self.install_tool(keys[0], then=lambda: self.update_tools(keys[1:]), confirmed=True, update=True)
        else:
            self.home.show_updates([])

    def set_language_choice(self, lang: str, tour: bool = False) -> None:
        """Primeiros passos (or the tour's first step) › Idioma: saved; another language reopens the program, so
        every screen changes (after asking). From the tour, the new copy starts the tour again in the new language."""
        from ..i18n import language

        self.settings.language = lang
        self.settings.save()
        self.settings_page.language.setCurrentIndex(max(0, self.settings_page.language.findData(lang)))
        if lang != language() and not self.quiet and not (self._job or self._install_worker):
            if self.ask_restart():
                if tour:
                    os.environ["SHUM_TOUR"] = "1"
                self._restart()
                os.environ.pop("SHUM_TOUR", None)  # (still open: the restart did not happen)
                return
        self.refresh_tools()

    def ask_restart(self) -> bool:
        """A setting that only applies after a restart (language, theme, size of the screens): says so, with
        Reiniciar agora / Depois. Depois keeps it saved for the next start."""
        box = QMessageBox(self)
        box.setIcon(QMessageBox.Question)
        box.setWindowTitle(tr("Reiniciar o programa"))
        box.setText(tr("Esta mudança só vale depois que o SwitchWave reiniciar."))
        box.setInformativeText(tr("Ele fecha e abre de novo sozinho, em poucos segundos. Se escolher <b>Depois</b>, "
                                  "a mudança fica salva e vale na próxima vez que o programa for aberto."))
        now = box.addButton(tr("Reiniciar agora"), QMessageBox.AcceptRole)
        box.addButton(tr("Depois"), QMessageBox.RejectRole)
        box.setDefaultButton(now)
        box.exec()
        if box.clickedButton() is now:
            return True
        self.toast.show_message(tr("Mudança salva: ela vale quando o programa for aberto de novo."))
        return False

    def set_game(self, game: str) -> None:
        self.settings.game = game
        self.settings.save()
        self.settings_page.game.setCurrentIndex(self.settings_page.game.findData(game))
        self.catalog.game = game
        if (game == "clonehero") != (self.exportpage.mode.currentData() == "clonehero"):
            self.exportpage.mode.setCurrentIndex(self.exportpage.mode.findData("clonehero" if game == "clonehero" else "folder"))
        self.refresh()

    def _setup_done(self, done: bool) -> None:
        self.settings.setup_done = done
        self.settings.save()
        self.refresh_tools()
        if done and not self.settings.tour_done:  # the first steps just finished: now the guided tour
            QTimer.singleShot(800, self._first_tour)

    def need_tools(self, keys: list[str], then=None) -> bool:
        """True when every program is there. Otherwise offers the one-click install (then runs `then`)."""
        infos = {t.key: t for t in tools.status(self.settings.chartgen_path)}
        missing = [k for k in keys if not infos[k].found]
        if not missing:
            return True
        if self.quiet:  # tests: let the feature report its own error
            return True
        names = " e ".join(infos[k].name for k in missing)
        # the generator's size is told only when it fails for lack of disk space
        sizes = "; ".join(f"{infos[k].name}: {infos[k].size}" for k in missing if k != "chartgen")
        purpose = "; ".join(infos[k].purpose for k in missing)
        if QMessageBox.question(self, tr("Programa necessário"),
                                tr_live(tr('Para isto o programa precisa de {0} ({1}).\n\nBaixar e instalar agora? ({2}; do GitHub oficial, conferido, só na pasta deste programa, sem mexer no Windows.)').format(names, purpose, sizes))) != QMessageBox.Yes:
            return False
        self.install_tool(missing[0], then=(lambda: self.need_tools(keys, then) and then and then())
                          if len(missing) > 1 or then else None, confirmed=True)
        return False

    def install_tool(self, key: str, then=None, confirmed: bool = False, update: bool = False) -> None:
        info = next(t for t in tools.status(self.settings.chartgen_path) if t.key == key)
        if info.found and not update:
            self.refresh_tools()
            return
        cpu = False  # the installer picks NVIDIA, AMD or the processor by what the PC has
        if not confirmed and not self.quiet:
            extra = (" Baixa o Python e o PyTorch certo para este PC "
                     f"({'só CPU' if cpu else 'placa NVIDIA, AMD recente ou CPU, conforme o que houver'}), sem abrir "
                     "janelas: o progresso aparece aqui. Pode levar alguns minutos."
                     if key == "chartgen" else "")
            if QMessageBox.question(self, tr("Programas extras"),
                                    tr_live(f"Instalar {info.name}" + (f" ({info.size})" if key != "chartgen" else "")
                                    + f"?\n\n{info.purpose}. "
                                    + ("Vem dos sites oficiais (python.org, pytorch.org e PyPI)" if key == "chartgen"
                                       else "Vem do GitHub oficial do projeto e fica só na pasta deste programa")
                                    + "." + extra)) != QMessageBox.Yes:
                return
        fn = tools.INSTALLERS[key]

        def work(job):
            def prog(done, total, what):
                job.step.emit((done, total, what))
            try:
                if key == "chartgen":
                    return fn(prog, job.cancelled, cpu_only=cpu)
                return fn(prog, job.cancelled)
            except (tools.ToolError, OSError) as e:
                return e

        began = time.monotonic()

        def step(v):
            done, total, what = v
            bar = self.toolspage.bar
            bar.setRange(0, 1000 if total else 0)
            if total:
                bar.setValue(int(done * 1000 / total))
            if total == 1000 and key == "chartgen":  # the whole install, as an estimate (pip tells no progress)
                pct = done / 10
                left = (time.monotonic() - began) * (1000 - done) / done if done >= 30 else 0
                when = (tr(" · faltam cerca de {0} min").format(max(1, round(left / 60))) if left >= 60 else
                        tr(" · falta menos de 1 min") if left else "")
                bar.setFormat(f"{tr_live(what).rstrip('…')} — {pct:.0f}%{when}")
            else:
                bar.setFormat(f"{tr_live(what)} — {format_size(done)}" +
                              (tr(" de {0}").format(format_size(total)) if total else ""))

        def done(res):
            ok = not isinstance(res, Exception)
            self.last_tool = (key, str(res))
            if ok and key == "chartgen":
                self.settings.chartgen_path = str(res)
                self.settings.chartgen_cpu_only = cpu
                self.settings.save()
            self.refresh_tools()
            self._refresh_chartgen()
            text = f"{info.name} instalado." if ok else f"{info.name} não foi instalado: {res}"
            low = str(res).lower()
            if not ok and key == "chartgen" and (getattr(res, "errno", 0) == 28 or any(w in low for w in (
                    "no space left", "not enough space", "espaço insuficiente", "não há espaço", "disk full"))):
                text += "\n\nFalta espaço no disco: o gerador precisa de cerca de 5,5 GB livres (3 GB na " \
                        "instalação e mais 2,5 GB no primeiro uso)."
            self.toolspage.status.setText(text)
            if not ok and update:  # the copy that was there goes on working: no window, and what waits for it goes on
                self.tasks.add_history(f"Atualizando {info.name}", False, str(res))
                if then:
                    then()
            elif not ok and "cancelad" in low:  # the user's own click
                self.toast.show_message(tr('{0}: cancelado.').format(info.name))
            elif not ok and not self.quiet:  # never "done" when it did not reach the end: the error and a retry
                if self._retry_box("Programas extras", text):
                    QTimer.singleShot(0, lambda: self.install_tool(key, then, confirmed=True, update=update))
            elif ok and then:
                then()

        self.nav.setCurrentRow(self.stack.indexOf(self.toolspage)) if not then else None
        self._last_saved = ""  # a program, not a song: its notice has no "Abrir pasta"
        self.start_job(f"Instalando {info.name}…", work, 0, step, done, self.toolspage)

    def _refresh_chartgen(self) -> None:
        if not find_chartgen(self.settings.chartgen_path) and tools.find_chartgen_folder():
            self.settings.chartgen_path = tools.find_chartgen_folder()
        cg = find_chartgen(self.settings.chartgen_path)
        self.genpage.set_chartgen_info(tr_live(chartgen_info_html(self.settings)), bool(cg))
        if self.gpu is not None:
            self.genpage.set_gpu(*self.gpu, bool(cg and cg.python_amd))

    def gen_choose_out(self, folder: str | None = None) -> None:
        """Salvar em: the library, or another folder the user picks (""/None from the menu)."""
        if folder is None:
            from PySide6.QtWidgets import QMenu

            menu = QMenu(self)
            lib = menu.addAction(tr("Biblioteca (aparece no jogo)"))
            other = menu.addAction(tr("Outra pasta…"))
            b = self.genpage.cg_out_btn
            got = menu.exec(b.mapToGlobal(b.rect().bottomLeft()))
            if got is lib:
                folder = ""
            elif got is other:
                folder = QFileDialog.getExistingDirectory(self, tr("Salvar as charts geradas em"))
                if not folder:
                    return
            else:
                return
        self.genpage.set_out(folder)
        self.settings.chartgen_out = folder
        if not self.quiet:
            self.settings.save()

    def _gpus_found(self, kind: str, name: str) -> None:
        self.gpu = (kind, name)
        self._refresh_chartgen()

    def _retry_box(self, title: str, text: str) -> bool:
        """An installation that failed says so, with "Tentar de novo" (it goes on from where it stopped)."""
        box = QMessageBox(QMessageBox.Warning, title, text, parent=self)
        again = box.addButton(tr("Tentar de novo"), QMessageBox.AcceptRole)
        box.addButton(tr("Fechar"), QMessageBox.RejectRole)
        box.setDefaultButton(again)
        box.exec()
        return box.clickedButton() is again

    def chartgen_amd(self, again: bool = False, then=None) -> None:
        """Prepares chartgen for an AMD card (AMD's ROCm PyTorch in its own environment). then: what runs after
        (the song that was waiting): on success on the card, on failure on the processor, with no question."""
        cg = find_chartgen(self.settings.chartgen_path)
        if not cg:
            return
        if not again and not self.quiet and QMessageBox.question(
                self, tr("Placa AMD"),
                tr("Preparar o chartgen para gerar na placa AMD?\n\nBaixa o PyTorch da AMD (ROCm 7.2.1, do "
                "site oficial da AMD) e, se faltar, o Python 3.12 (python.org, com a assinatura conferida), num "
                "ambiente próprio dentro da pasta do chartgen. Nada do sistema é alterado. Precisa do driver da AMD "
                "26.2.2 ou mais novo; se a placa não for aceita, o chartgen continua usando a CPU.")) != QMessageBox.Yes:
            return

        def work(job):
            try:
                return tools.install_chartgen_amd(str(cg.folder), lambda d, t, w: job.step.emit((d, t, w)),
                                                  job.cancelled)
            except tools.ToolError as e:
                return e

        self._prep = (time.monotonic(), 900.0, "Preparando a placa de vídeo…")  # ~13 min measured + a little air

        def step(v):
            done, total, what = v
            t0, est, _w = self._prep
            if total and done > total * 0.15:  # the real pace may only bring the end nearer
                est = min(est, (time.monotonic() - t0) / (done / total) * 1.1)
            self._prep = (t0, est, what)
            bar = self.genpage.bar if hasattr(self.genpage, "bar") else None
            if bar is not None:
                bar.setRange(0, 1000 if total else 0)
                if total:
                    bar.setValue(int(done * 1000 / total))
                bar.setFormat(tr_live(what))

        def done(res):
            self._prep = None
            self._refresh_chartgen()
            ok = not isinstance(res, Exception)
            text = "Pronto: o chartgen agora gera na placa AMD." if ok else f"A placa AMD não foi preparada: {res}"
            self.last_tool = ("chartgen-amd", str(res))
            if then is not None:  # a song was waiting: it goes on by itself (the processor if the card failed)
                self._amd_failed = not ok
                self.toast.show_message(tr("Placa de vídeo pronta. Gerando a música agora…" if ok else
                                        "A placa de vídeo não aceitou a IA; gerando com o processador (mais lento)…"))
                QTimer.singleShot(0, then)
                return
            if not self.quiet:
                if ok:
                    QMessageBox.information(self, tr("Placa AMD"), tr_live(text))
                elif self._retry_box("Placa AMD", text):
                    QTimer.singleShot(0, lambda: self.chartgen_amd(again=True))

        self.start_job("Preparando o chartgen para a placa AMD…", work, 0, step, done, self.genpage)

    def gen_choose_chartgen(self, folder: str = "") -> None:
        folder = folder or QFileDialog.getExistingDirectory(self, tr("Pasta onde o chartgen foi instalado"))
        if not folder:
            return
        if not find_chartgen(folder):
            if not self.quiet:
                QMessageBox.warning(self, tr("chartgen"), tr("Não encontrei o chartgen instalado nessa pasta (procuro "
                                    "chartgen\\__main__.py e .venv\\Scripts\\python.exe). Rode o install.bat dele primeiro."))
            return
        self.settings.chartgen_path = folder
        self.settings.save()
        self._refresh_chartgen()

    def import_to_generator(self) -> None:
        it = self.importer.selected()
        if not it:
            return
        self.send_to_generator([(it.query.title, ", ".join(it.query.artists))])

    def _ask_generate(self, items: list) -> list[tuple[str, str]]:
        """Marked songs with no chart anywhere, before a download: "Colocar na fila para gerar com IA?" in a
        window listing them (box, player, title, artist). Returns the (title, artist) chosen; [] for none."""
        if not items or self.quiet:
            return []
        from PySide6.QtWidgets import QDialog, QPushButton

        from .song_cell import UnchartedTable

        n = len(items)
        dlg = QDialog(self)
        dlg.setWindowTitle(tr("Músicas sem chart"))
        dlg.resize(760, 460)
        lay = QVBoxLayout(dlg)
        head = QLabel(tr('Das selecionadas, <b>{0}</b> {1} chart em nenhuma fonte. Colocar na fila para gerar com IA?').format(n, 'não têm' if n > 1 else 'não tem'))
        head.setWordWrap(True)
        head.setStyleSheet("font-size: 15px;")
        lay.addWidget(head)
        table = UnchartedTable(self.settings.theme, "", "Gerar", "Gerar as selecionadas")
        for b in (table.many_btn, table.find_btn, table.all_btn, table.del_btn, table.heading):
            b.hide()
        table.table.setColumnHidden(4, True)
        table.table.setColumnHidden(5, True)
        table.set_tracks([{"title": it.query.title, "artist": ", ".join(it.query.artists),
                           "cover": getattr(it.query, "art_url", ""), "seconds": it.query.duration_ms // 1000}
                          for it in items])
        table.preview.connect(lambda t: self._preview_track(t, table.tracks))
        lay.addWidget(table, 1)
        box = QHBoxLayout()  # left to right, the order the user reads: select, generate, none
        box.addStretch(1)
        all_btn, go, no = (QPushButton(t) for t in ("Selecionar tudo", "Gerar as selecionadas", "Não gerar nada"))
        go.setObjectName("Primary")
        for b in (all_btn, go, no):
            box.addWidget(b)
        lay.addLayout(box)
        self._fill_track_info(dlg, table)

        def update(*_):
            k = len(table.checked())
            all_btn.setText(tr("Desmarcar" if k == n else "Selecionar tudo"))
            go.setEnabled(bool(k))
            go.setText(tr("Gerar as selecionadas") + (f" ({k})" if k else ""))

        all_btn.clicked.connect(lambda: (table._toggle_all(), update()))
        table.table.itemChanged.connect(update)
        go.clicked.connect(dlg.accept)
        no.clicked.connect(dlg.reject)
        update()
        self._gen_dialog, self._gen_table = dlg, table  # the player marks the song playing here too
        try:
            if dlg.exec() != QDialog.Accepted:
                return []
            return table.checked()
        finally:
            self._gen_table = None

    def _fill_track_info(self, dlg, table) -> None:
        """Cover and length of each song of the "sem chart" window, looked up in the background (only the title and
        artist are sent; a result counts only when its title is the same song). No length found: no column."""
        from concurrent.futures import ThreadPoolExecutor

        from ..providers.preview import song_facts

        def one(t):
            if t.get("cover") and t.get("seconds"):
                return t
            try:
                return song_facts(t["title"], t["artist"])
            except Exception:  # offline or refused: the row just stays as it is
                pass
            return None

        pool = ThreadPoolExecutor(4)
        futs = [pool.submit(one, t) for t in table.tracks]
        pool.shutdown(wait=False)
        timer = QTimer(dlg, interval=200)

        def check():
            for row, f in enumerate(futs):
                if f is None or not f.done():
                    continue
                futs[row] = None
                r, t = f.result(), table.tracks[row] if row < len(table.tracks) else None
                if not r or t is None:
                    continue
                cell = table.table.cellWidget(row, 0)
                if r.get("cover") and not t.get("cover") and cell is not None:
                    t["cover"] = r["cover"]
                    table.art.attach(cell, r["cover"], t.get("title", ""))
                if r.get("seconds") and not t.get("seconds"):
                    t["seconds"] = secs = int(r["seconds"])
                    if table.table.item(row, 3) is not None:
                        table.table.item(row, 3).setText(f"{secs // 60}:{secs % 60:02d}")
            if all(f is None for f in futs):
                timer.stop()
                table.table.setColumnHidden(3, not any(t.get("seconds") for t in table.tracks))

        timer.timeout.connect(check)
        timer.start()

    def send_to_generator(self, songs: list, go: bool = True) -> None:
        """Songs without chart (Importar playlist / Modo Anime) wait in the generator's list."""
        from .song_cell import is_stand_in

        if songs:  # they show in the generator's one list, newest on top and the first one chosen
            covers = {it.query.title: it.query.art_url for it in list(self.importer.items) + list(self.animepage.items)
                      if it and getattr(it.query, "art_url", "")}
            for t in (self.animepage.current.themes if self.animepage.current else []):
                shown = self.animepage.cover_of(t)  # the one on screen now: the real cover comes after the search began
                if shown and not is_stand_in(shown):
                    covers[t.title or t.title_native] = shown
            covers = {k: u for k, u in covers.items() if not is_stand_in(u)}  # a drawn one is no cover: it is looked for
            secs = {it.query.title: it.query.duration_ms // 1000 for it in list(self.importer.items)
                    if it and it.query.duration_ms}
            shows = {it.query.title: it.query.official["anime_name"] for it in list(self.importer.items) + list(self.animepage.items)
                     if it and it.query.official.get("anime_name")}
            new = [{"title": t, "artist": a, "cover": covers.get(t, ""), "seconds": secs.get(t, 0), "anime": shows.get(t, "")}
                   for t, a in songs]
            keys = {(t["title"], t["artist"]) for t in new}
            self.genpage.tracks.set_tracks(new + [t for t in self.genpage.tracks.tracks
                                                  if (t["title"], t["artist"]) not in keys])
            self.genpage.tracks.check_first()
            self.genpage.prefill(new[0]["title"], new[0]["artist"], 0, new[0]["cover"])
            self.importer.mark_generator({t for t, _ in songs}, "Na fila do Gerador IA")
            if go:
                self.nav.setCurrentRow(self.stack.indexOf(self.genpage))
            self._fill_gen_lengths()

    def _fill_gen_lengths(self) -> None:
        """Songs of the list to generate with no length or cover (Modo Anime gives neither): Deezer's, in the
        background (only title and artist are sent). The length also tells the official audio apart."""
        if self.quiet:
            return
        todo = [dict(t) for t in self.genpage.tracks.tracks if not t.get("audio")
                and (not t.get("seconds") or not t.get("cover"))]
        if not todo:
            return

        def work(job):
            from ..providers.preview import song_facts

            out = {}
            for t in todo:
                if job.cancelled():
                    break
                try:
                    facts = song_facts(t["title"], t["artist"])
                except Exception:  # noqa: BLE001 - that one stays without
                    continue
                if facts:
                    out[(t["title"], t["artist"])] = facts
            return out

        def done(out):
            changed = False
            for t in self.genpage.tracks.tracks:
                x = (out or {}).get((t["title"], t["artist"]))
                if x:
                    t["seconds"] = t.get("seconds") or x.get("seconds") or 0
                    t["cover"] = t.get("cover") or x.get("cover") or ""
                    changed = True
            if changed:
                marked = set(self.genpage.tracks.checked())
                self.genpage.tracks.set_tracks(self.genpage.tracks.tracks)
                for r, t in enumerate(self.genpage.tracks.tracks):
                    if (t["title"], t["artist"]) in marked:
                        self.genpage.tracks.table.item(r, self.genpage.tracks.CHECK).setCheckState(Qt.Checked)
                if self.genpage.cg_orig[0]:
                    t = next((x for x in self.genpage.tracks.tracks
                              if (x["title"], x["artist"]) == self.genpage.cg_orig), {})
                    self.genpage.cg_seconds = self.genpage.cg_seconds or int(t.get("seconds") or 0)
                    self.genpage.cg_cover = self.genpage.cg_cover or t.get("cover") or ""

        self._start_side("Buscando a duração das músicas…", work, None, done, self.genpage)

    def gen_from_audio(self, audio: str = "") -> None:
        if not self.need_tools(["chartgen"], lambda: self.gen_from_audio(audio)):
            return
        cg = find_chartgen(self.settings.chartgen_path)
        if not cg or not self._library_ok():
            return
        audio = audio or QFileDialog.getOpenFileName(self, tr("Áudio da música completa"), "",
                                                     "Áudio (*.mp3 *.ogg *.opus *.flac *.wav *.m4a)")[0]
        if not audio:
            return
        youtube = is_youtube(audio)
        name = self.genpage.cg_name.text().strip() or ("" if youtube else Path(audio).stem)
        if not name:
            return
        artist = self.genpage.cg_artist.text().strip()
        source = self.genpage.search_names()  # the real names: kept in song.ini, the cover is found by them
        cpu, fast = self.genpage.cg_cpu.isChecked(), self.genpage.cg_fast.isChecked()
        mode = "fast" if fast else "normal"
        if cpu != self.settings.chartgen_cpu_only or mode != self.settings.chartgen_mode:
            self.settings.chartgen_cpu_only, self.settings.chartgen_mode = cpu, mode
            if not self.quiet:
                self.settings.save()
        if getattr(self, "_gen_chain", False) and getattr(self, "_chain_cpu", False):
            cpu = True  # the answer given for the first song of the list holds for the rest
        gpu = "" if cpu else ("placa AMD" if cg.python_amd else "placa NVIDIA" if has_nvidia() else "")
        kind, card = getattr(self, "gpu", None) or ("", "")
        if not cpu and not gpu and kind == "amd" and not getattr(self, "_amd_failed", False):
            # a card that does it in minutes, not prepared yet: prepared now (once), then this song is generated -
            # no question; a ~13-minute setup beats ~20 minutes of processor for every song
            self.chartgen_amd(again=True, then=lambda a=audio: self.gen_from_audio(a))
            return
        simulate = self.settings.simulation
        msg = (tr("Gerar a chart de “{0}{1}” com IA?\n\n").format(artist + ' - ' if artist else '', name)
               + ("Leva poucos minutos." if gpu else "Leva uns 20 minutos.")
               + tr(" Nada da sua biblioteca é apagado."))
        if simulate:
            msg += "\n\nModo de simulação: a chart é gerada e conferida, mas não é instalada."
        left = self.genpage.pending.count()
        chain = getattr(self, "_gen_chain", False)
        if youtube and left > 1 and not chain:
            msg += f"\n\nDepois, as outras {left - 1} músicas da lista são geradas sozinhas, uma por vez."
        if not chain and not self.quiet:  # no question: the click is the order; the ring and the time left show it
            self.toast.show_message(f"Gerando a chart de “{artist + ' - ' if artist else ''}{name}”. "
                                    + ("Leva poucos minutos." if gpu else "Leva uns 20 minutos."))
        self._gen_chain = left > 1 and (youtube or bool(getattr(self, "_gen_audio", None)))  # the rest follows
        self._chain_name = name
        known = {s["chart_md5"]: s["folder_name"] for s in self._library_songs() if s.get("chart_md5")}
        root, journal, economy = self.root, self.journal, self.settings.economy
        parts = self.genpage.cg_parts.isChecked()
        part_notes: list[str] = []
        temp = self.settings.temp_path if self.settings.temp_path and Path(self.settings.temp_path).is_dir() else None
        anime = next((t.get("anime", "") for t in self.genpage.tracks.tracks
                      if (t["title"], t["artist"]) in ((name, artist), tuple(source))), "")
        cover = self.genpage.cg_cover  # the one shown when the song was chosen ("" → looked up by name)
        out_root = self.genpage.out_dir if self.genpage.out_dir and Path(self.genpage.out_dir).is_dir() else root
        mine = {self._song_key(artist, name), self._song_key(source[1], source[0]) if source[0] else ""}
        into = next((f for (n, a), f in getattr(self, "_gen_replace", {}).items()
                     if self._song_key(a, n) in mine and Path(f).is_dir()), "")  # "Gerar e substituir a existente"
        if into:
            out_root = root  # the old folder is in the library

        from ..generate.chartgen import game_name

        def work(job):
            out = tempfile.mkdtemp(prefix="shum-chartgen-", dir=temp)
            try:
                # saved in letters the game can draw (the real names stay in song.ini, `source`)
                name_, artist_ = game_name(name), game_name(artist, MusicBrainz(self.webcache).artist_aliases)
                song = run_chartgen(cg, audio, out, name_, artist_, cpu_only=cpu, economy=economy, fast=fast,
                                    cancel=job.cancelled, stage=lambda k: job.step.emit(("cg", k)))
                # new folders end in "IA Chartgen" (chartgen's own "[chartgen]" suffix is swapped); folders that
                # already exist are never renamed (the game's scores depend on the name)
                label = re.sub(r"\s*\[chartgen\]\s*$", "", song.name, flags=re.I).strip() + " IA Chartgen"
                add_cover(song, cover, source[0] or name, source[1] if source[0] else artist, audio=audio)
                mark = ""
                if parts:  # bass and keys: more chartgen runs on the separated instruments
                    from ..generate.extra_parts import add_parts

                    part_notes.extend(add_parts(cg, song, name_, artist_, run_chartgen, cpu_only=cpu, economy=economy,
                                                cancel=job.cancelled, temp=temp))
                    mark = "".join(f";{p}:EMHX" for p, word in (("Bass", "baixo"), ("Keys", "teclado"))
                                   if any(re.match(re.escape(tr(word)) + r": \d+ ", n) for n in part_notes))
                from ..providers.preview import find_genre

                real = (source[0] or name, source[1] if source[0] else artist)
                try:
                    show = anime or self.namer.find(*real)
                except Exception:  # noqa: BLE001 - only a detail of the card
                    show = ""
                return install_generated(journal, out_root, song, label, known, simulate, mark, source, into,
                                         find_genre(*real), show)
            finally:
                shutil.rmtree(out, ignore_errors=True)

        def step(v):
            if isinstance(v, tuple) and v[0] == "cg":
                self._gen_stage = (v[1], time.monotonic())

        def done(res):
            self.last_generated = res
            eta, self._gen_eta = self._gen_eta, None
            if res.ok and eta:  # how long the whole run really took here: the next estimate starts from it
                from .tasks_page import TaskTimes

                TaskTimes.add(learn_key, (time.monotonic() - eta[0] - (25 if youtube else 0)) / max(60, secs))
            if into:  # used once: the next time asks again
                self._gen_replace = {k: f for k, f in self._gen_replace.items() if f != into}
            self.history.refresh()
            if res.ok:
                text = ("Simulação: seria instalada" if res.simulated else "Chart gerada e instalada") + f" em “{Path(res.folder).name}”."
                if res.warnings:
                    text += "\nAvisos: " + "; ".join(res.warnings)
                if part_notes:
                    text += "\nBaixo e teclado: " + "; ".join(part_notes)
                if not res.simulated:
                    self.genpage.done_pending(name)
                    self.importer.mark_generator({name}, "Chart gerada com IA (está na Biblioteca)")
                    if self.genpage.cg_video.isChecked():  # once the scan knows the new song, its video
                        self._after_scan = lambda f=res.folder: self.download_video_for(f)
                        text += "\nO vídeo vai ser baixado agora (Vídeos e Compressão)."
                    self.start_scan()
            else:
                text = tr("A chart gerada não foi instalada: {0}").format(res.error)
            self.genpage.status.setText(text.split("\n")[0])
            if getattr(self, "_gen_chain", False):
                # next song of the list: the finished one already left it; a failed one is skipped
                more = self.genpage.pending.count() > 0 if res.ok else self.genpage.next_pending(name)
                self.toast.show_message(text.split("\n")[0] + (" Gerando a próxima da lista…" if more else ""),
                                        folder=res.folder if res.ok and not res.simulated else "")
                if more:
                    QTimer.singleShot(0, self.gen_from_youtube)
                else:
                    self._gen_chain = self._chain_cpu = False
                return
            if not self.quiet:
                self.inform(tr("Gerar com IA"), text, folder=res.folder if res.ok and not res.simulated else "")

        # the time it may take sits beside its bar in the Central de Downloads (chartgen gives no progress)
        # the time left, counted down while it runs and corrected at each of chartgen's 6 steps (measured on an
        # RX 9060 XT: ~100 s a song; a CPU takes ~15-25 min)
        # worked out BEFORE it starts, from this computer: card or processor (and how many cores), quality mode,
        # extra parts and the song's length; a little above, so it counts down and ends early, never climbs
        secs = self.genpage.cg_seconds or 210
        # the whole run at once (all 6 steps): first from how long it really took on this PC before (seconds of
        # work per second of song, for this card/processor, mode and extra parts), else from a first guess
        from .tasks_page import TaskTimes

        learn_key = f"chartgen:{'gpu' if gpu else 'cpu'}:{'fast' if fast else 'normal'}:{'parts' if parts else 'solo'}"
        learnt = TaskTimes.get(learn_key)
        if learnt:
            total = learnt * max(60, secs) * 1.08 + (25 if youtube else 0)
        else:
            base = 130 if gpu else 1200 * min(2.0, max(0.5, 8 / (os.cpu_count() or 8)))
            total = (base * (0.6 if fast else 1) * max(0.6, min(2.0, secs / 210)) * (2.5 if parts else 1)
                     + (25 if youtube else 0)) * 1.2
        self._gen_eta, self._gen_said, self._gen_parts = (time.monotonic(), total), None, bool(parts)
        self._gen_stage = (0, time.monotonic())
        self._job_note = ""
        self.start_job("Gerando a chart com o chartgen…", work, 0, step, done, self.genpage)

    # share of the whole run done when chartgen starts each step (its "[k/6]"), from the measured run
    GEN_STEPS = {0: 0.0, 1: 0.02, 2: 0.10, 3: 0.11, 4: 0.92, 5: 0.93, 6: 0.98}

    def _gen_left(self) -> str:
        """The time left of the whole generation, every step of it together: one countdown that never goes up and never
        jumps (a sooner end makes it run faster, a later one slower)."""
        eta = getattr(self, "_gen_eta", None)
        if not eta:
            return ""
        t0, total = eta
        now = time.monotonic()
        spent = now - t0
        frac = self.GEN_STEPS.get(getattr(self, "_gen_stage", (0, t0))[0], 0.0)
        if frac >= 0.9 and spent > 5 and not self._gen_parts:  # the long step is over: the real pace brings the end nearer
            # (with bass and keys the same steps run again for each of them: nothing is near the end yet)
            total = min(total, spent / frac * 1.05)
        want = max(0.0, total - spent)
        said, seen = getattr(self, "_gen_said", None) or (want, now)
        step = now - seen
        left = max(want, said - step * 4) if want < said else said - step * max(0.15, said / want if want else 1.0)
        self._gen_said = (max(0.0, left), now)
        if left < 5:
            return tr("Tempo estimado: {0}").format(tr("terminando…"))
        m, sec = divmod(int(left), 60)
        return tr("Tempo estimado: {0}").format(tr("faltam {0}").format(f"{m} min {sec:02d} s" if m else f"{sec} s"))

    def pick_youtube_audio(self, name: str, artist: str, cands: list, sure: bool, box=None, step: str = "",
                           last: bool = True):
        """The uploads found, each one can be heard (30 s) before choosing. Returns (choice, candidate):
        choice is "use", "file", "skip" or "". box: the pre-check's one window, shown song after song (the page
        inside it changes; the window never closes and opens again)."""
        from PySide6.QtCore import QEventLoop
        from PySide6.QtWidgets import (QDialog, QDialogButtonBox, QHBoxLayout, QLabel, QListWidget, QListWidgetItem,
                                       QVBoxLayout)

        from .yt_preview import YoutubePreview

        wizard = box is not None
        if not wizard:
            box = QDialog(self)
            box.setWindowTitle(tr("Gerar com IA — escolha o áudio"))
            box.resize(680, 720)
            QVBoxLayout(box).setContentsMargins(0, 0, 0, 0)
        old = getattr(box, "holder", None)
        if old is not None:
            old.hide()
            old.deleteLater()
        box.holder = QWidget()
        box.layout().addWidget(box.holder)
        lay = QVBoxLayout(box.holder)
        if step:
            st = QLabel(step)
            st.setObjectName("Muted")
            lay.addWidget(st)
        song = f"{artist} - {name}" if artist else name
        head = QLabel((f"<b>Achei o áudio oficial de “{html.escape(song)}”.</b> Confira ouvindo a prévia e clique em "
                       "<b>Usar este áudio</b>." if sure else
                       f"<b>Não achei um áudio que seja com certeza “{html.escape(song)}”.</b> Estes têm o título "
                       "parecido: selecione um, ouça a prévia de 30 s e use o que for a música certa.") if cands else
                      f"<b>Nada encontrado no YouTube para “{html.escape(song)}”.</b> Cole o link do vídeo certo abaixo ou "
                      "escolha um arquivo seu.")
        head.setWordWrap(True)
        lay.addWidget(head)
        from .song_cell import SongCell

        lst = QListWidget()
        pv = YoutubePreview(video=True)  # the button below: 30 s of the video itself, with its sound
        pa = YoutubePreview(video=False)  # the ▶ of each row: only the sound, as the preview did before
        pa.play_btn.hide()
        pa.yt_btn.hide()  # its status line stays (loading, playing, unavailable)
        cells = []

        def row_play(it):
            lst.setCurrentItem(it)  # the row's song in both previews
            pv.stop()
            pa.toggle()

        def follow():  # the row being heard shows the wheel while loading and ■ while playing
            cur = lst.currentItem()
            for it, cell in cells:
                mine = it is cur
                cell.set_loading(mine and pa.loading)
                cell.set_playing(mine and pa.playing)

        for c in cands:
            m = int(c.duration)
            it = QListWidgetItem()
            tip = ", ".join(c.reasons) + f"\n{c.url}"
            it.setToolTip(tip)
            it.setData(Qt.UserRole, c)
            row = QWidget()
            row.setToolTip(tip)
            rl = QHBoxLayout(row)
            rl.setContentsMargins(4, 2, 4, 2)
            cell = SongCell(self.settings.theme, "Ouvir só o som (30 s) desta versão", with_cover=False, size=28)
            cell.play.connect(lambda it=it: row_play(it))
            rl.addWidget(cell)
            text = QLabel(f"{html.escape(c.title)}<br><span style='opacity:.75'>{html.escape(c.channel)}  ·  "
                          f"{m // 60}:{m % 60:02d}" + (f"  ·  {c.score}%" if c.score else "") + "</span>")
            text.setTextFormat(Qt.RichText)
            text.setWordWrap(True)  # long titles go to a second line instead of being cut at the right
            rl.addWidget(text, 1)
            lst.addItem(it)
            it.setSizeHint(row.sizeHint())
            lst.setItemWidget(it, row)
            cells.append((it, cell))
        lst.setVisible(bool(cands))
        lay.addWidget(lst, 1)

        def fit_rows():  # measured once shown: before, the program's font was not applied yet and lines were cut
            w = lst.viewport().width()
            for i in range(lst.count()):
                row = lst.itemWidget(lst.item(i))
                h = row.layout().heightForWidth(w) if row.layout().hasHeightForWidth() else -1
                lst.item(i).setSizeHint(QSize(w, max(h, row.sizeHint().height()) + 4))
        QTimer.singleShot(0, fit_rows)
        lay.addWidget(pa)
        lay.addWidget(pv)
        pa.changed.connect(follow)
        pv.play_btn.clicked.connect(lambda: (pa.stop(), pa.status.setText("")))  # the video starts: the sound stops

        def row_status():  # only one "Tocando a prévia" line at a time
            if pa.loading or pa.playing:
                pv.status.setText("")
        pa.changed.connect(row_status)

        def chosen(cur, _p):
            url = cur.data(Qt.UserRole).url if cur else ""
            pa.set_url(url)
            pv.set_url(url)
            follow()
        lst.currentItemChanged.connect(chosen)
        lst.itemDoubleClicked.connect(lambda _it: pv.toggle())
        if cands:
            lst.setCurrentRow(0)
        # a song only on a secondary channel: the user pastes its link, hears it and uses it
        from PySide6.QtWidgets import QHBoxLayout, QLineEdit, QPushButton

        use = QPushButton("Usar este áudio" if not wizard else "Usar e começar a gerar" if last else
                          "Usar e ir para a próxima")
        use.setEnabled(bool(cands))
        use.setObjectName("Primary")

        link_row = QHBoxLayout()
        link = QLineEdit()
        link.setPlaceholderText(tr("Ou cole aqui o link do YouTube da música certa (qualquer canal)"))
        link.setClearButtonEnabled(True)
        use_link = QPushButton(tr("Usar este link"))
        use_link.setEnabled(False)
        link_row.addWidget(link, 1)
        link_row.addWidget(use_link)
        lay.insertLayout(lay.indexOf(pa), link_row)
        yt = re.compile(r"^https?://(www\.|m\.|music\.)?(youtube\.com/(watch\?(.*&)?v=|shorts/|live/)|youtu\.be/)"
                        r"[\w-]{11}")

        def link_changed(text: str) -> None:
            ok = bool(yt.match(text.strip()))
            use_link.setEnabled(ok)
            link.setToolTip(tr("" if ok or not text.strip() else "Isto não parece um link de vídeo do YouTube"))
            if ok:
                pv.set_url(text.strip())  # hear (or watch) it before using
                pa.set_url(text.strip())

        link.textChanged.connect(link_changed)
        use_link.clicked.connect(lambda: (picked.append(use_link), box.accept()))
        own = QPushButton(tr("Usar arquivo do PC…"))
        skip = QPushButton(tr("Pular esta música" if wizard else "Pular para a próxima da lista"))
        skip.setVisible(wizard or self.genpage.pending.count() > 1)
        cancel = QPushButton(tr("Cancelar"))
        picked = []
        btns = QHBoxLayout()  # all on the left, in reading order (the dialog box put them right and left)
        loop = QEventLoop()
        for b in (use, own, skip, cancel):
            btns.addWidget(b)
            if b is not cancel:
                b.clicked.connect(lambda _=False, b=b: (picked.append(b), loop.quit() if wizard else box.accept()))
        cancel.clicked.connect(box.reject)
        btns.addStretch(1)
        lay.addLayout(btns)
        self.audio_dialog = box
        if wizard:
            box.rejected.connect(loop.quit)
            box.show()
            loop.exec()
            box.rejected.disconnect(loop.quit)
        else:
            box.exec()
        pv.cleanup()
        pa.cleanup()
        b = picked[0] if picked else None
        cur = lst.currentItem()
        if b is use_link:
            from types import SimpleNamespace

            return "use", SimpleNamespace(url=link.text().strip())
        if b is use and cur is not None:
            return "use", cur.data(Qt.UserRole)
        return {own: "file", skip: "skip"}.get(b, ""), None

    def gen_from_youtube(self, human_checked: bool = False) -> None:
        """Finds the official upload of the song (Topic / Official Audio, right length) for chartgen to download.
        Nothing clear enough: asks for a file of the user's own instead. First, a chart made by people for the same
        song is looked for: when there is one, the user may install it instead (nothing is said when there is none)."""
        name, artist = self.genpage.search_names()  # the song's real names (the edited ones only name the chart)
        if not name or not self.need_tools(["chartgen"], lambda: self.gen_from_youtube(human_checked)) \
                or not self._library_ok():
            return
        chosen = getattr(self, "_gen_audio", {}).pop((name, artist), None)
        if chosen:  # already checked before the list started: straight to generating
            return self.gen_from_audio(chosen)
        secs = self.genpage.cg_seconds
        check_human = not human_checked and not self.quiet
        finder = self.finder() if check_human else None

        def work(job):
            from ..media.video_search import find_audio
            from ..providers.preview import song_facts

            if finder is not None:
                job.step.emit(("stage", f"Procurando chart feita por pessoas para {name}…"))
                try:
                    from ..matching.finder import FOUND, REVIEW

                    q = parse_track(name, [artist] if artist else [])
                    if "TV Size" not in q.versions and not 0 < secs <= 125:
                        q.only = "full"  # a chart of the TV cut is not the song that is about to be made
                    res = finder.find(q, job.cancelled)
                    human = [r for r in res.candidates if "chartgen" not in (r.charter or "").lower()]
                    if res.status == FOUND and human:
                        return "human", human[0]
                except Exception:  # noqa: BLE001 (no answer: the AI path goes on as before)
                    pass
                job.step.emit(("stage", f"Procurando o áudio de {name} no YouTube…"))

            seconds, facts = secs, None
            try:  # the length (metadata only) tells the full song from cuts and other versions
                facts = song_facts(name, artist)
                seconds = seconds or (facts or {}).get("seconds", 0)
            except (HttpError, OSError):
                pass
            also = (facts or {}).get("title", "")
            cands = find_audio(name, artist, seconds, also=also)
            if cands:  # the search can list a video YouTube no longer plays: the next good one then
                from ..media.video_search import playable

                for i, c in enumerate(cands[:4]):
                    if playable(c.url):
                        return cands[i:], seconds, True
                return cands[4:], seconds, False  # none of the best plays now: the user listens and picks
            from ..media.video_search import similar_audio

            return similar_audio(name, artist, seconds, also=also), seconds, False  # the user listens and picks

        def done(res):
            chain = getattr(self, "_gen_chain", False)
            if isinstance(res, Exception) or not isinstance(res, tuple):
                if chain and self.genpage.next_pending(name):  # one failed search does not stop the list
                    QTimer.singleShot(0, self.gen_from_youtube)
                    return
                self._gen_chain = False
                if not self.quiet:
                    QMessageBox.warning(self, tr("Gerar com IA"), tr_live(tr('A busca no YouTube falhou: {0}').format(res)))
                return
            if res[0] == "human":
                r = res[1]
                p = self.search.provider(r.provider)
                if p is None or not p.can_download:
                    QTimer.singleShot(0, lambda: self.gen_from_youtube(True))
                    return
                who = f" (charter: {r.charter})" if r.charter else ""
                ans = QMessageBox.question(
                    self, tr("Já existe uma chart feita por pessoas"),
                    tr_live(tr('Encontrei uma chart feita por pessoas para “{0} - {1}”{2}, em {3}.\n\nPrefere usar essa chart em vez de criar uma com IA?\n\nSim: ela é baixada e instalada.\nNão: a chart é criada com IA (chartgen).').format(r.artist, r.name, who, p.name)))
                if ans == QMessageBox.Yes:
                    self._gen_chain = False
                    self.install_result(r)
                else:
                    QTimer.singleShot(0, lambda: self.gen_from_youtube(True))
                return
            cands, seconds, sure = res
            self.last_audio_pick = cands[0] if cands else None
            self.last_audio_list = (cands, sure)
            if self.quiet:
                return
            if sure and cands and seconds:  # official upload, length checked: no question
                return self.gen_from_audio(cands[0].url)
            choice, pick = self.pick_youtube_audio(name, artist, cands, sure)
            if not choice:
                self._gen_chain = False  # Cancelar stops the list
            if choice == "use":
                self.gen_from_audio(pick.url)
            elif choice == "file":
                self.gen_from_audio()
            elif choice == "skip" and self.genpage.next_pending(name):
                QTimer.singleShot(0, self.gen_from_youtube)

        self.start_job("Procurando chart de pessoas e o áudio no YouTube…" if check_human else
                       "Procurando o áudio oficial no YouTube…", work, 0, None, done, self.genpage)

    def gen_add_file(self) -> None:
        """"Gerar de um arquivo de áudio no PC": the file joins the list (its name can be edited there)."""
        path = QFileDialog.getOpenFileName(self, tr("Áudio da música"), "", "Áudio (*.mp3 *.ogg *.opus *.flac *.wav *.m4a "
                                           "*.aac *.wma *.aiff *.aif *.webm *.mka);;Todos os arquivos (*)")[0]
        if path:
            stem = Path(path).stem
            artist, _, title = stem.partition(" - ") if " - " in stem else ("", "", stem)
            self.genpage.add_track({"title": title.strip() or stem, "artist": artist.strip(), "audio": path})

    def gen_add_link(self) -> None:
        """"Gerar de um vídeo do YouTube": the pasted link joins the list with the video's title."""
        link = self.genpage.cg_link_field.text().strip()
        if not is_youtube(link):
            self.toast.show_message(tr("Isso não parece um link do YouTube."))
            return
        self.genpage.cg_link_field.clear()
        self.genpage.cg_link_field.hide()

        def work(job):
            from ..providers.http import get_json

            try:
                doc = get_json("https://www.youtube.com/oembed?format=json&url=" + urllib.parse.quote(link, safe=""),
                               timeout=8)
            except Exception:  # noqa: BLE001 - no title: the user types one
                doc = {}
            return doc if isinstance(doc, dict) else {}

        def done(doc):
            title = str(doc.get("title") or "Música do YouTube")
            artist = re.sub(r"\s*-\s*Topic$", "", str(doc.get("author_name") or ""))
            if " - " in title:
                artist, title = [x.strip() for x in title.split(" - ", 1)]
            self.genpage.add_track({"title": title, "artist": artist, "audio": link,
                                    "cover": doc.get("thumbnail_url") or ""})

        self._start_side("Lendo o link do YouTube…", work, None, done, self.genpage)

    def gen_button(self) -> None:
        """Step 3's button: the ticked songs of the list (several: checked first), else the song filled in."""
        marked = self.genpage.tracks.checked()
        if marked:
            return self.gen_precheck(marked)
        self.gen_from_youtube()

    def _ask_remake(self, songs: list[tuple[str, str]]) -> list[tuple[str, str]]:
        """A song whose chart the AI already made: a new one from scratch (another folder, another video if wanted)
        or made again in place of the old one (backed up, the History undoes it). Cancelar leaves it out."""
        lib = self._library_copies()
        self.__dict__.setdefault("_gen_replace", {})
        out = []
        for name, artist in songs:
            folder, ai = lib.get(self._song_key(artist, name), ("", False))
            if not (folder and ai) or self.quiet:
                out.append((name, artist))
                continue
            box = QMessageBox(self)
            box.setWindowTitle(tr("Gerar com IA"))
            box.setText(tr("Você já gerou a chart de “{0}” com IA (pasta “{1}”). O que fazer?").format(
                f"{artist} - {name}" if artist else name, Path(folder).name))
            box.setInformativeText(tr("Substituir troca a chart, a música e a capa dessa pasta pelas novas. O nome da "
                                      "pasta não muda."))
            new = box.addButton(tr("Gerar uma nova do zero"), QMessageBox.AcceptRole)
            new.setToolTip(tr("Fica em outra pasta; a antiga continua. Na conferência você pode escolher outro vídeo."))
            rep = box.addButton(tr("Gerar e substituir a existente"), QMessageBox.AcceptRole)
            see = box.addButton(tr("Abrir pasta"), QMessageBox.ActionRole)
            see.setToolTip(tr("Abre a pasta da chart que você já gerou"))
            box.addButton(tr("Cancelar"), QMessageBox.RejectRole)
            box.exec()
            while box.clickedButton() is see:  # opening the folder does not answer the question
                from PySide6.QtCore import QUrl
                from PySide6.QtGui import QDesktopServices

                QDesktopServices.openUrl(QUrl.fromLocalFile(folder))
                box.exec()
            if box.clickedButton() is rep:
                self._gen_replace[(name, artist)] = folder
            elif box.clickedButton() is new:
                self._gen_replace.pop((name, artist), None)
            else:
                continue
            self.__dict__.setdefault("_gen_choose", set()).add((name, artist))  # this time the audio is picked
            out.append((name, artist))
        return out

    def gen_parts(self, songs: list[dict], which: tuple) -> None:
        """Gerar outros instrumentos: one song at a time, the parts chosen; each change goes through the journal."""
        if not songs or not self.need_tools(["chartgen"], lambda: self.gen_parts(songs, which)) or not self._library_ok():
            return
        from ..generate.chartgen import find_chartgen, run_chartgen
        from ..generate.extra_parts import NAMES_PT, add_parts_to_song

        cg = find_chartgen(self.settings.chartgen_path)
        if cg is None:
            return
        root, journal, economy = self.root, self.journal, self.settings.economy
        temp = self.settings.temp_path if self.settings.temp_path and Path(self.settings.temp_path).is_dir() else None
        cpu = self.genpage.cg_cpu.isChecked()  # the same choice as Gerar com IA (card when there is one)
        parts = ", ".join(tr(NAMES_PT[w]) for w in which)

        def work(job):
            out = []
            for k, s in enumerate(songs):
                if job.cancelled():
                    break
                name = s.get("name") or s.get("folder_name", "")
                job.step.emit(("stage", tr("{0}: gerando {1} ({2} de {3})").format(name, parts, k + 1, len(songs))))
                try:
                    notes, _batch = add_parts_to_song(cg, journal, root, s["folder"], name, s.get("artist", ""),
                                                      run_chartgen, which, cpu_only=cpu, economy=economy,
                                                      cancel=job.cancelled, temp=temp)
                except Exception as e:  # noqa: BLE001 - one song failing never stops the others
                    if "Cancelado" in str(e):
                        break
                    notes = [str(e)]
                out.append(f"{name}: " + "; ".join(notes))
            return out

        def done(lines):
            self.history.refresh()
            self.start_scan()  # the new parts show in the list and in the library
            if lines and not self.quiet:
                self.inform(tr("Gerar outros instrumentos"), "\n".join(lines))

        def step(v):  # what it is doing now, beside the bar of the tab
            if isinstance(v, tuple) and v[0] == "stage":
                self.genpage.parts.status.setText(tr_live(v[1]))

        self.start_job("Gerando outros instrumentos com IA…", work, 0, step, done, self.genpage.parts)

    def gen_precheck(self, songs: list[tuple[str, str]]) -> None:
        """Several songs: first the YouTube audio of every one is found (quickly, nothing downloaded). The sure ones
        (official upload, right length) go without a question; the doubtful ones are shown one after another in one
        window (Próxima, Próxima…). Only then the downloads and the generation start, one song at a time."""
        songs = list(dict.fromkeys(songs))
        # no generator yet: a window offers to install it, then the same songs go on
        if not songs or not self.need_tools(["chartgen"], lambda: self.gen_precheck(songs)) or not self._library_ok():
            return
        songs = self._ask_remake(songs)
        if not songs:
            return
        self._gen_checking = getattr(self, "_gen_checking", set()) | set(songs)  # their buttons: "Conferindo…"
        self.__dict__.setdefault("_gen_audio", {})
        tracks = {(t["title"], t["artist"]): t for t in self.genpage.tracks.tracks}
        known = {k: int(t.get("seconds") or 0) for k, t in tracks.items()}
        given = {k: tracks[k]["audio"] for k in songs if tracks.get(k, {}).get("audio")}  # a file / a link pasted

        def work(job):
            from ..media.video_search import find_audio, similar_audio
            from ..providers.preview import song_facts

            out = []
            for k, (name, artist) in enumerate(songs):
                if job.cancelled():
                    break
                job.step.emit(k)
                if (name, artist) in given:
                    from types import SimpleNamespace

                    out.append((name, artist, [SimpleNamespace(url=given[(name, artist)])], True))
                    continue
                secs = known.get((name, artist), 0)
                try:
                    facts = song_facts(name, artist) or {}
                    secs, also = secs or facts.get("seconds", 0), facts.get("title", "")
                    cands = find_audio(name, artist, secs, also=also)
                    sure = bool(cands) and bool(secs)
                    if not cands:
                        cands = similar_audio(name, artist, secs, also=also)
                        # the first of the similar ones is plainly it (95 %+, well ahead of the second, the same
                        # length when the length is known): no question, like an official upload
                        if cands:
                            top = cands[0]
                            gap = top.score - (cands[1].score if len(cands) > 1 else 0)
                            same_len = not secs or not top.duration or abs(top.duration - secs) <= 4
                            sure = top.score >= 95 and gap >= 5 and same_len
                except (HttpError, OSError):
                    cands, sure = [], False
                out.append((name, artist, cands, sure))
            return out

        def done(found):
            self._gen_checking -= set(songs)
            if isinstance(found, Exception) or not found or len(found) < len(songs):
                return  # cancelled
            chosen: dict = {}
            # made again (the audio may have been the wrong one): the choice is always shown, even when sure
            again = getattr(self, "_gen_choose", set())
            doubt = [f for f in found if not f[3] or (f[0], f[1]) in again]
            self._gen_choose = again - {(f[0], f[1]) for f in found}
            for name, artist, cands, sure in found:
                if sure:
                    chosen[(name, artist)] = cands[0].url
            if doubt and not self.quiet:
                from PySide6.QtWidgets import QDialog, QVBoxLayout

                box = QDialog(self)
                box.setWindowTitle(tr("Gerar com IA — conferir os áudios"))
                box.resize(680, 720)
                box.setModal(True)
                QVBoxLayout(box).setContentsMargins(0, 0, 0, 0)
                ok = len(found) - len(doubt)
                for i, (name, artist, cands, sure_one) in enumerate(doubt):
                    head = tr("Conferindo {0} de {1}").format(i + 1, len(doubt)) + (
                        " · " + tr("{0} já confirmada sozinha" if ok == 1 else "{0} já confirmadas sozinhas").format(ok)
                        if ok else "")
                    choice, pick = self.pick_youtube_audio(name, artist, cands, sure_one, box, head, i == len(doubt) - 1)
                    if not choice:  # Cancelar (or the window closed): nothing starts
                        box.close()
                        return
                    if choice == "use":
                        chosen[(name, artist)] = pick.url
                    elif choice == "file":
                        path = QFileDialog.getOpenFileName(box, tr('Áudio de {0}').format(name), "",
                                                           "Áudio (*.mp3 *.ogg *.opus *.flac *.wav *.m4a)")[0]
                        if path:
                            chosen[(name, artist)] = path
                box.close()
            todo = [(n, a) for n, a, _c, _s in found if (n, a) in chosen]
            if not todo:
                return
            self._gen_audio.update(chosen)
            generating = any(str(w).startswith("Gerando") for w in [getattr(self, "_job_what", "")]
                             if self._job_thread is not None) or any(
                str(q[0]).startswith("Gerando") for q in getattr(self, "_job_queue", []) if q)
            # a chart is being made (or the list already has songs waiting): these wait their turn in the same list,
            # never clearing it (a second "Gerar" while the first was still being checked lost the first)
            generating = generating or (getattr(self, "_gen_chain", False) and self.genpage.pending.count() > 0)
            if generating:
                self.genpage.add_pending(todo, fill=False)
                self.toast.show_message(tr('{0} música{1} conferida{2}: entra{3} na fila depois da que está sendo gerada.').format(len(todo), 's' if len(todo) != 1 else '', 's' if len(todo) != 1 else '', 'm' if len(todo) != 1 else ''))
                return
            self._gen_chain = True  # no question: the click was the order; the rest go alone
            self.genpage.pending.clear()
            self.genpage.add_pending(todo)  # the first is filled in
            t = tracks.get(todo[0], {})
            self.genpage.cg_seconds, self.genpage.cg_cover = int(t.get("seconds") or 0), t.get("cover") or ""
            self.gen_from_youtube(True)

        self._start_side(f"Conferindo o áudio de {len(songs)} música{'s' if len(songs) != 1 else ''}…",
                         work, None, done, self.genpage)

    def regen_ai(self, s: dict) -> None:
        """The song card's "Gerar de novo escolhendo o áudio" (a chart the AI made): the same question as a second
        Gerar (a new one, or in place of the old one), then the audio is always picked by hand this time."""
        ini = s.get("ini_values") or {}
        name = ini.get("shum_source_title") or re.sub(r"\s*\[chartgen\]\s*$", "", s.get("name") or "", flags=re.I)
        artist = ini.get("shum_source_artist") or s.get("artist", "")
        if not name:
            return
        self.go(self.genpage)
        self.genpage.tabs.setCurrentIndex(0)
        self.gen_precheck([(name.strip(), artist.strip())])

    def gen_preview(self) -> None:
        sel = self.genpage.selected()
        if len(sel) != 1:
            return
        s = sel[0]
        self.genpage.show_plan(s, plan_fill(s["folder"], "".join(self.settings.wanted_difficulties) or "EMHX"))

    def gen_fill(self, songs: list[dict]) -> None:
        if not songs or not self._library_ok():
            return
        wanted = "".join(self.settings.wanted_difficulties) or "EMHX"
        simulate = self.settings.simulation
        # no question: nothing that exists changes (checked before writing) and it can be undone in the Histórico
        for s in songs:
            self.library.set_working(s["folder"], "Gerando dificuldades…")
        self.toast.show_message(f"Gerando as dificuldades que faltam em {len(songs)} música{'s' if len(songs) != 1 else ''}…"
                                + (" (modo de simulação)" if simulate else ""))
        root, journal = self.root, self.journal
        results: dict[str, str] = {}
        self.last_fill = results
        started = time.monotonic()  # the card's button turns for 5 s at least: a 1-second job looked like nothing

        def work(job):
            wrote = 0
            for s in songs:
                if job.cancelled():
                    break
                name = s["name"] or s["folder_name"]
                job.step.emit(("stage", f"Gerando {name}…"))
                try:
                    plan = plan_fill(s["folder"], wanted)
                    if plan.error:
                        m = f"Pulada: {plan.error}"
                    else:
                        apply_fill(journal, root, plan, f"Completar dificuldades: {s['folder_name']}", simulate)
                        m = ("Simulação: " if simulate else "Completada: ") + plan.describe()
                        wrote += 0 if simulate else 1
                except Exception as e:  # noqa: BLE001 - one song never stops the others
                    m = f"Falhou: {e}"
                results[s["folder"]] = m
                self.genpage.messages[s["folder"]] = m
                job.step.emit(("row", s["folder"]))
            return wrote

        def step(ev):
            kind, val = ev
            if kind == "stage":
                self.genpage.bar.setFormat(tr('{0} (%v de %m)').format(val))
            else:
                self.genpage.bar.setValue(self.genpage.bar.value() + 1)

        def done(wrote):
            def finish():
                for s in songs:
                    self.library.set_working(s["folder"], "")
                self.genpage.fill()
                self.history.refresh()
                ok = sum(1 for m in results.values() if m.startswith(("Completada", "Simulação")))
                self.genpage.status.setText(tr('{0} de {1} completadas').format(ok, len(results)))
                self.toast.show_message(tr('Dificuldades geradas: {0} de {1} música{2}.').format(ok, len(results), 's' if len(results) != 1 else ''))
                if wrote:
                    self.start_scan()

            wait = 0 if self.quiet else max(0.0, 5.0 - (time.monotonic() - started))
            QTimer.singleShot(int(wait * 1000), finish)  # the ring keeps turning until 5 s, then the notice

        self.start_job("Completando dificuldades:", work, len(songs), step, done, self.genpage)

    # ------------------------------------------------------------ anime mode

    def anime_search(self) -> None:
        text = self.animepage.query.text().strip()
        if not text:
            return
        if self.animepage.busy.startswith("Instalando"):
            self.toast.show_message(tr("Espere terminar a instalação para fazer outra busca."))
            return
        self._page_push(self.animepage, ("q", text))
        if self.animepage.busy:  # a new search: the old one (or a season's search) stops first
            self._cancel_page(self.animepage)
            QTimer.singleShot(150, self.anime_search)
            return
        want = getattr(self, "_anime_want", None)
        if want and want[0].strip() != text:  # another search was made meanwhile
            want = self._anime_want = None
        client = self.anilist
        songdb = self.anisong if self.anisong in self.anime_sources else None

        def done(res):
            animes, counts, guess, at = res
            lst = self.animepage.anime_list
            lst.blockSignals(True)  # (filling the list must not open seasons one by one)
            self.animepage.set_animes(animes, counts=counts)
            self.animepage.set_suggestion(guess)
            if animes:
                # the first of the list, or the season with the song that was clicked
                lst.setCurrentRow(next((i for i, a in enumerate(self.animepage.animes) if a.id == at), 0))
            lst.blockSignals(False)
            if animes:
                self.anime_load()

        def work(job):
            from concurrent.futures import ThreadPoolExecutor

            with ThreadPoolExecutor(2) as pool:  # the song list for every season comes in the same time
                rows = pool.submit(songdb.rows, text) if songdb else None
                try:
                    animes = client.search(text)
                except (HttpError, OSError):  # AniList down or slow: plan B, MyAnimeList's own search
                    animes = []
                    for backup in (Kitsu(self.webcache), *(x for x in self.anime_sources if hasattr(x, "search"))):
                        try:
                            animes = backup.search(text)
                            break
                        except (HttpError, OSError):
                            continue
                try:
                    rows = rows.result() if rows else None
                except (HttpError, OSError):
                    rows = None
            if not animes and (name := self.namer.local.match_name(text)):  # typed without its apostrophes and accents
                try:
                    animes = client.search(name)
                    rows = songdb.rows(name) if songdb and animes else rows
                except (HttpError, OSError):
                    pass
            if not animes:  # misspelt name: offer the closest one ("você quis dizer…?")
                return animes, None, suggest_name(client, text), None
            if rows is None:
                return animes, None, "", None
            counts = {a.id: len({(t.kind, t.sequence, t.key()) for t in
                                 (parse_anisong(r) for r in AnisongDB.of(rows, a)) if t}) for a in animes}
            at = None
            if want:
                from ..anime.naming import find_song
                from .anime_page import chronological

                songs = [(t, a.id) for a in chronological(animes) for r in AnisongDB.of(rows, a) if (t := parse_anisong(r))]
                i = find_song([t for t, _ in songs], *want[1:])
                at = songs[i][1] if i is not None else None
            return animes, counts, "", at

        self.start_job("Procurando o anime…", work, 0, None, done, self.animepage)

    def anime_load(self) -> None:
        anime = self.animepage.chosen_anime()
        if anime is None:
            return
        if self.animepage.busy.startswith("Instalando"):  # songs of this season are being installed: wait
            self.toast.show_message(tr("Espere terminar a instalação desta temporada para abrir outra."))
            return
        if self.animepage.busy:  # another season was clicked: what was running stops, then this one opens
            self._cancel_page(self.animepage)
            QTimer.singleShot(150, lambda a=anime: self.animepage.chosen_anime() is a and self.anime_load())
            return
        sources = list(self.anime_sources)
        seen = self.__dict__.setdefault("_anime_seen", {})  # anime id -> its songs, while the program is open
        if anime.id in seen:  # opened before: its songs (and charts, covers) come back at once, no new search
            seen[anime.id] = seen.pop(anime.id)  # (the newest last: the oldest leave first)
            self.animepage.set_themes(seen[anime.id])
            self._anime_song_row()
            self.anime_find_charts()  # only what was left unsearched (a search stopped half way) is searched
            return

        def work(job):
            return find_themes(anime, sources, cancel=job.cancelled)

        self.animepage.set_themes(None)
        def done(tl):
            if self.animepage.chosen_anime() is not anime or isinstance(tl, Exception):
                return  # another season was clicked meanwhile (this one was stopped)
            if tl is not None and tl.themes:
                seen[anime.id] = tl
                from .song_cell import keep_newest

                keep_newest(seen, 40)  # the last 40 seasons/films opened stay (the older ones are searched again)
            self.animepage.set_themes(tl)
            self._anime_song_row()
            self.anime_find_charts()  # clicking a season or film searches its charts at once

        self.start_job(f"Procurando as músicas de {anime.title}…", work, 0, None, done, self.animepage)

    def _anime_song_row(self) -> None:
        """The song whose anime was clicked in a card: selected in the season just opened."""
        want, self._anime_want = getattr(self, "_anime_want", None), None
        tl = self.animepage.current
        if not want or not tl:
            return
        from PySide6.QtWidgets import QAbstractItemView

        from ..anime.naming import find_song

        row = find_song(tl.themes, *want[1:])
        if row is not None:
            self.animepage.table.selectRow(row)
            self.animepage.table.scrollToItem(self.animepage.table.item(row, 0), QAbstractItemView.ScrollHint.PositionAtCenter)

    def _anime_items(self, themes) -> list:
        from .song_cell import is_stand_in

        tl = self.animepage.current
        tv, both = self.animepage.tv_size(), self.animepage.any_version()
        items = [ImportItem(theme_query(t, tl.anime, tv, both)) for t in themes]
        for it, t in zip(items, themes):  # the covers the anime list already found
            shown = self.animepage.cover_of(t)
            it.query.art_url = it.query.art_url or ("" if is_stand_in(shown) else shown)
        return items

    def anime_version(self) -> None:
        """Full, TV Size or both chosen: the open season's charts are looked for again in that version."""
        if not self.animepage.current:
            return
        if self.animepage.busy.startswith("Instalando"):
            self.toast.show_message(tr("Espere terminar a instalação para trocar a versão."))
            return
        if self.animepage.busy:
            self._cancel_page(self.animepage)
            QTimer.singleShot(150, self.anime_version)
            return
        self.anime_find_charts()

    def anime_find_charts(self, again: bool = False) -> None:
        """Searches the chart of every song of the open season/film, right in the Anime tab. again: the
        "Procurar charts" button: every song is searched once more."""
        tl = self.animepage.current
        if not tl or not tl.themes:
            return
        marked = {id(t) for t in self.animepage.checked_themes()} if again else set()
        old = self.animepage.items if len(self.animepage.items) == len(tl.themes) else []
        kept = self.__dict__.setdefault("_anime_items_seen", {})  # this season's search, kept: never searched twice
        key = (tl.anime.id, self.animepage.tv_size(), self.animepage.any_version())
        items = kept.get(key) if not again and len(kept.get(key) or ()) == len(tl.themes) else None
        items = items or self._anime_items(tl.themes)
        kept.pop(key, None)
        kept[key] = items  # (the newest last)
        from .song_cell import keep_newest

        keep_newest(kept, 40)
        if marked and old:  # "Procurar chart" with songs marked: only those are searched again
            items = [it if id(t) in marked or not old[r] else old[r] for r, (it, t) in enumerate(zip(items, tl.themes))]
        check_library(items, self._library_songs())
        self.animepage.items = items
        for row, it in enumerate(items):
            self.animepage.set_chart(row, it if it.state != PENDING else None)
        todo = [i for i, it in enumerate(items) if it.state == PENDING]
        if not todo:
            return
        finder = self.finder()
        finder.mb = None  # its names take seconds each: left to the quiet search after this one (_second_search)

        def work(job):
            find_all([items[i] for i in todo], finder, progress=lambda k, it: job.step.emit(todo[k]),
                     cancel=job.cancelled)

        def step(row):
            if self.animepage.items is items:  # still the same season on screen
                self.animepage.bar.setValue(self.animepage.bar.value() + 1)
                self.animepage.set_chart(row, items[row])

        def done(_):
            if self.animepage.items is items:
                for row in todo:
                    self.animepage.set_chart(row, items[row])
                self._second_search(items, todo, lambda r: self.animepage.items is items and
                                    self.animepage.set_chart(r, items[r]), self.animepage)

        self.start_job(f"Charts de {tl.anime.title}:", work, len(todo), step, done, self.animepage)

    def _second_search(self, items, rows, show, page) -> None:
        """A song a source did not answer for in time (slow or busy) is searched once more, quietly in the
        background: a chart that exists is not left as "não encontrada" because of one slow answer."""
        from ..matching.finder import MISSING

        again = [r for r in rows if r < len(items) and items[r].state == MISSING]
        if not again or self.quiet:
            return
        finder = self.finder()

        def work(job):
            find_all([items[r] for r in again], finder, progress=lambda k, it: job.step.emit(again[k]),
                     cancel=job.cancelled)

        thread, job = QThread(self), Job(work)  # its own thread: never waits for nor blocks another task
        job.moveToThread(thread)
        thread.started.connect(job.run)
        job.step.connect(self.relay.wrap(show), Qt.DirectConnection)

        def end(*_):
            thread.quit()
            thread.wait()
            for r in again:
                show(r)
            self.__dict__.setdefault("_quiet_jobs", []).remove((thread, job))

        job.done.connect(self.relay.wrap(end))
        job.failed.connect(self.relay.wrap(end))
        self.__dict__.setdefault("_quiet_jobs", []).append((thread, job))
        thread.start()

    def anime_to_import(self) -> None:
        """The marked songs (all of them when none is marked) go to Importar playlist as a list, nothing installed."""
        tl = self.animepage.current
        if not tl or not tl.themes:
            return
        marked = {id(t) for t in self.animepage.checked_themes()}
        rows = [r for r, t in enumerate(tl.themes) if not marked or id(t) in marked]
        have = self.animepage.items if len(self.animepage.items) == len(tl.themes) else []
        items = [have[r] if have and have[r] else self._anime_items([tl.themes[r]])[0] for r in rows]
        searched = all(it.state != PENDING for it in items)
        self.load_import(items, f"Anime: {tl.anime.title} ({len(items)} músicas)", auto_find=not searched)

    def anime_send(self) -> None:
        """Instala as marcadas com chart encontrada (a fila de instalação é a do Importar playlist)."""
        tl = self.animepage.current
        rows = self.animepage.found_rows()
        if not tl:
            return
        marked = {id(t) for t in self.animepage.checked_themes()}
        gen = self._ask_generate([it for r, it in enumerate(self.animepage.items)
                                  if it and it.state == MISSING and id(tl.themes[r]) in marked])
        if gen:
            self.send_to_generator(gen, go=not rows)
            if not rows:
                self.gen_precheck(gen)
                return
            self._gen_after_install = gen
        if not rows:
            return
        self._offer_folder()
        if not self.root or not Path(self.root).is_dir():
            return
        for r in rows:
            self.animepage.items[r].checked = True
        self._install_rows(rows, False, self.importer.with_lyrics.isChecked(), items=self.animepage.items,
                           page=self.animepage)

    def import_find(self, after=None, only_pending: bool = False, rows: list[int] | None = None) -> None:
        """rows: only these songs of the list (the card's "Procurar charts desta música")."""
        items = self.importer.items
        todo = [i for i, it in enumerate(items) if it.state not in (IN_LIBRARY, INSTALLED)
                and (not only_pending or it.state == PENDING) and (rows is None or i in rows)]
        if not todo:
            if after:
                after()
            return
        finder = self.finder()
        if len(todo) > 5:
            finder.mb = None  # its names take seconds each: left to the quiet search after this one (_second_search)
        sub = [items[i] for i in todo]

        def work(job):
            find_all(sub, finder, progress=lambda k, it: job.step.emit(todo[k]), cancel=job.cancelled, workers=6)

        def step(row):
            self.importer.bar.setValue(self.importer.bar.value() + 1)
            self.importer.refresh_row(row)
            if self.importer.items is items and self.importer.selected() is items[row]:
                self._import_card()  # its card too: it said "Nenhuma fonte tem a chart" until clicked again
            self._save_queue()

        def done(_):
            self.importer.fill()
            self._save_queue()
            if self.importer.items is items:  # the ones not found: once more, quietly in the background
                self._second_search(items, todo, lambda r: self.importer.items is items and
                                    r < len(items) and (self.importer.refresh_row(r), self._save_queue()), None)
            if after:
                after()

        self.start_job("Procurando charts:", work, len(todo), step, done)

    def import_related(self) -> None:
        """"Encontrar músicas relacionadas": grows the list up to 100 songs, only when asked."""
        from ..matching.identify import parse_track
        from ..matching.normalize import match_key
        from ..providers.preview import related_tracks

        items = self.importer.items
        seeds = self.importer.related_seeds()  # the ticked (or selected) songs: their artists and similar ones
        room = 25
        if not seeds:
            return
        artists = [a for it in seeds for a in it.query.artists[:1]]
        have = {(match_key(it.query.title), match_key(it.query.artists[0] if it.query.artists else ""))
                for it in items}

        def work(job):
            return related_tracks(artists, have, room, cancel=job.cancelled)

        def done(found):
            if self.importer.items is not items or not found:
                if not found and not self.quiet:
                    self.toast.show_message(tr("Nenhuma música relacionada encontrada agora."))
                return
            new = []
            for t in found:
                q = parse_track(t["title"], [t["artist"]], t["album"], t["seconds"] * 1000)
                q.art_url = t["cover"]
                new.append(ImportItem(q))
            check_library(new, self._library_songs())
            self.importer.set_items(items + new, self.importer.list_name)
            self._page_push(self.importer, ("list", self.importer.items, self.importer.list_name, b""))
            self._save_queue()
            self.import_find(only_pending=True)

        self.start_job("Procurando músicas relacionadas…", work, 0, None, done)

    def search_related(self, seeds: list) -> None:
        """Explorar's "Encontrar músicas relacionadas": songs of the same and similar artists (Deezer), shown like a
        search: the ones some source has a chart for go up to the charts, the others stay in the list below."""
        from ..matching.normalize import match_key
        from ..providers.preview import related_tracks

        artists = [r.artist for r in seeds if r.artist]
        if not artists:
            return
        have = {(match_key(r.name), match_key(r.artist)) for r in self.search.results}

        def work(job):
            return related_tracks(artists, have, 25, cancel=job.cancelled)

        def done(found):
            if not found:
                if not self.quiet:
                    self.toast.show_message(tr("Nenhuma música relacionada encontrada agora."))
                return
            self.search.results = []
            self.search.alts = {}
            self.search._fill()
            self.search.status.setText(tr("Músicas relacionadas a: <b>") + html.escape(", ".join(
                dict.fromkeys(artists))) + "</b>")
            self._find_nochart(self.search.set_uncharted(found))

        self.start_job("Procurando músicas relacionadas…", work, 0, None, done)

    def import_auto(self) -> None:
        """Modo Automático (§18): search what is missing, install the clear matches with video and lyrics,
        leave doubtful ones for the user, and end with a report."""
        if not self.root or not Path(self.root).is_dir():
            QMessageBox.warning(self, tr("Biblioteca"), tr("Escolha primeiro a pasta da biblioteca (Dashboard ou Configurações)."))
            return
        items = self.importer.items
        if not items or self.importer.busy:
            return
        opts = dict(self.auto_options)
        opts["video"] = self.importer.with_video.isChecked()
        if opts["video"] and not self.need_tools(["ffmpeg", "deno"], self.import_auto):
            return
        opts["lyrics"] = self.importer.with_lyrics.isChecked()
        opts["simulation"] = self.settings.simulation
        todo = sum(1 for it in items if it.state not in (IN_LIBRARY, INSTALLED))
        if not todo:
            if not self.quiet:
                self.inform(tr("Modo automático"), tr("Todas as músicas da lista já estão na biblioteca."))
            return
        if not self.quiet:
            got = self.importer.ask_auto_options(todo, opts, self.videos.chosen_preset().label,
                                                 auto_space_note(todo, opts["video"], self.settings.temp_path))
            if got is None:
                return
            opts.update(got)
            self.auto_options.update({k: v for k, v in got.items() if k == "all_difficulties"})
        started = time.time()
        notes: dict[int, str] = {}

        def finish():
            report = auto_report(self.importer.list_name, items, notes,
                                 {"Todas as 4 dificuldades": opts.get("all_difficulties"),
                                  "Videoclipe": opts["video"], "Letras sincronizadas": opts["lyrics"],
                                  "Ignorar já instaladas": True, "simulation": opts["simulation"]},
                                 started, time.time())
            self.last_auto_report = report
            path = save_report(report)
            self.tasks.refresh()
            if not self.quiet:
                box = QMessageBox(self)
                box.setWindowTitle(tr("Modo automático — relatório"))
                box.setText(report.split("\n\n", 1)[0] + tr("\n\nRelatório completo abaixo e na Central de tarefas.")
                            + (f"\nSalvo em: {path}" if path else ""))
                box.setDetailedText(report)
                box.exec()

        def install_phase():
            for i, it in enumerate(items):
                n = auto_choose(it, bool(opts.get("all_difficulties")))
                if n:
                    notes[i] = n
            self.importer.fill()
            rows = [i for i, it in enumerate(items) if it.checked and it.chosen]
            if not rows:
                finish()
                return
            self._install_rows(rows, opts["video"], opts["lyrics"], after=finish)

        self.import_find(after=install_phase, only_pending=True)

    def import_install(self) -> None:
        self._offer_folder()
        if not self.root or not Path(self.root).is_dir():
            QMessageBox.warning(self, tr("Biblioteca"), tr("Escolha primeiro a pasta da biblioteca (Dashboard ou Configurações)."))
            return
        rows = [i for i, it in enumerate(self.importer.items) if it.checked and it.chosen]
        gen = self._ask_generate([it for it in self.importer.items if it.checked and it.state == MISSING])
        if gen:
            self.send_to_generator(gen, go=not rows)
            if not rows:
                self.gen_precheck(gen)
                return
        if not rows:
            return
        if gen:
            self._gen_after_install = gen  # generated once the downloads end (one thing at a time on the card)
        with_video = self.importer.with_video.isChecked()
        with_lyrics = self.importer.with_lyrics.isChecked()
        if with_video and not self.need_tools(["ffmpeg", "deno"], self.import_install):
            return
        msg = (f"Instalar {len(rows)} música(s) na biblioteca?\n\nCada uma é baixada sem vídeo, conferida com as "
               "regras do Switch Hero e copiada para uma pasta nova. Programas ou scripts nunca são copiados. "
               "Se uma falhar, as outras continuam.")
        if with_video:
            msg += ("\n\nDepois de cada instalação o videoclipe é procurado e aplicado só quando é claramente o da "
                    f"música e sincroniza com o áudio ({self.videos.chosen_preset().label}); senão fica para escolher "
                    "na Central de vídeos.")
        if with_lyrics:
            msg += ("\n\nSe o chart vier sem letra, a letra sincronizada é procurada no LRCLIB e gravada no chart "
                    "(em romaji/pinyin quando é japonês ou chinês).")
        if self.settings.simulation:
            msg += "\n\nModo de simulação ligado: nada será gravado na biblioteca."
        self.__dict__.setdefault("_seen_notes", set()).add("install")  # answered yes: not asked again this session
        self._install_rows(rows, with_video, with_lyrics)

    def _install_rows(self, rows: list[int], with_video: bool, with_lyrics: bool, after=None, items=None,
                      page=None) -> None:
        """Installs these rows of Importar playlist, or of another page's own list (items + page: Modo Anime)."""
        page = page or self.importer
        items = self.importer.items if items is None else items
        own = page is self.importer

        def show(i):
            if own:
                self.importer.refresh_row(i)
            elif i < len(items) and page.items is items:  # (another season opened meanwhile: not its rows)
                page.set_chart(i, items[i])

        for i in rows:
            items[i].state, items[i].message = QUEUED, ""
            show(i)
        known = {s["chart_md5"]: s["folder_name"] for s in self._library_songs() if s.get("chart_md5")}
        root, simulate, temp = self.root, self.settings.simulation, self.settings.temp_path
        providers = {p.id: p for p in self.chart_sources}
        journal = self.journal
        preset, trim = self.videos.chosen_preset(), self.videos.trim.isChecked()

        def work(job):
            ok = 0
            for i in rows:
                if job.cancelled():
                    break
                it = items[i]
                p = providers.get(it.chosen.provider)
                job.step.emit(("stage", f"Instalando {it.query.title}…"))
                try:
                    if not p:
                        raise ValueError("fonte sem download")
                    res = install_item(it, p, journal, root, known, simulate, temp, cancel=job.cancelled)
                except Exception as e:  # noqa: BLE001 - one song failing never stops the others
                    it.state, it.message = FAILED, str(e) or type(e).__name__
                else:
                    if res.ok:
                        it.state, it.checked = INSTALLED, False
                        it.installed_folder = Path(res.folder).name
                        it.installed_path = res.folder
                        it.message = describe_install(res)
                        if res.chart_md5 and not res.simulated:
                            known[res.chart_md5] = it.installed_folder
                        ok += 1
                        if with_video and not job.cancelled():
                            if res.simulated:
                                it.video = "Simulação: o vídeo seria procurado depois da instalação"
                            else:
                                job.step.emit(("stage", f"Vídeo de {it.query.title}…"))
                                try:
                                    s = scan_one(root, res.folder)
                                except OSError as e:
                                    it.video = f"Vídeo falhou: {e}"
                                else:
                                    it.video, _ = self._auto_video(job, s, preset, trim, it.query.titles)
                        if with_lyrics and not job.cancelled():
                            if res.simulated:
                                it.lyrics = "Simulação: a letra seria procurada depois da instalação"
                            else:
                                job.step.emit(("stage", f"Letra de {it.query.title}…"))
                                try:
                                    s = scan_one(root, res.folder)
                                except OSError as e:
                                    it.lyrics = f"Letra falhou: {e}"
                                else:
                                    it.lyrics, _ = self._add_lyrics(job, s, it.query.titles)
                    elif res.duplicate_of:
                        it.state, it.checked = IN_LIBRARY, False
                        it.library_folder = res.duplicate_of[0]
                        it.message = "O mesmo chart já está na biblioteca"
                    else:
                        it.state, it.message = FAILED, res.error
                job.step.emit(i)
            return ok

        def step(ev):
            if isinstance(ev, tuple):
                page.bar.setFormat(tr('{0} (%v de %m)').format(ev[1]))
                return
            page.bar.setValue(page.bar.value() + 1)
            show(ev)
            if own:
                self._save_queue()
            it = items[ev] if ev < len(items) else None
            if it is not None and it.state == INSTALLED and not simulate:
                self.start_scan()  # each song shows as installed at once (card, library, player), not at the end

        def done(ok):
            for i, it in enumerate(items):
                if it.state == QUEUED:
                    it.state = it.find.status if it.find else PENDING
                if not own:
                    show(i)
            page.fill()
            if own:
                self._save_queue()
            self.history.refresh()
            if ok and not simulate:
                self.start_scan()
            if after:
                after()
            gen = self.__dict__.pop("_gen_after_install", None)
            if gen:  # the songs without chart chosen before the download: generated now
                self.gen_precheck(gen)

        self.start_job("Instalando:", work, len(rows), step, done, page)

    # ------------------------------------------------------------ lyrics

    def _add_lyrics(self, job, s: dict, extra_titles=(), mode: str = "game", found=None) -> tuple[str, bool]:
        """Find synced lyrics (or use `found`, e.g. a .lrc file) and write them into the chart.
        Worker thread; never raises. Existing lyrics are always preserved."""
        if s.get("lyric_count"):
            return "O chart já tem letra (preservada)", False
        try:
            if found is None:
                found, why = find_lyrics(s, self.lrclib, extra_titles, cancel=job.cancelled, mode=mode)
                if not found:
                    return f"Desculpe, não achamos a letra: {why}", False  # (goes to "Com erro")
            plan = plan_lyrics(s, found)
            self.lyricspage.previews[s["folder"]] = [ln.text for ln in found.lines if ln.text][:6]
            bid = apply_lyrics(self.journal, self.root, plan, found, f"Letra: {s['folder_name']}",
                               self.settings.simulation)
        except Exception as e:  # noqa: BLE001 - one song failing never stops the others
            return f"Letra falhou: {e}", False
        what = (tr("{0} palavras em {1} frases, {2}, romanização {3}").format(plan.words, plan.phrases, found.source, found.romanized))
        if self.settings.simulation:
            return f"Simulação: a letra seria adicionada ({what})", False
        return f"Letra adicionada ({what}) [lote {bid}]", True

    def library_lyrics(self, songs: list[dict]) -> None:
        self.run_lyrics(songs, self.library)

    def lyrics_import_file(self, path: str = "") -> None:
        sel = self.lyricspage._highlighted() or self.lyricspage.selected()  # the song in focus
        if len(sel) != 1 or not self._library_ok():
            return
        s = sel[0]
        if s.get("lyric_count"):
            self.inform(tr("Letras"), tr("Esta música já tem letra no chart; ela é preservada."))
            return
        path = path or self.lyricspage.choose_file()
        if not path:
            return
        from ..lyrics.pipeline import lyrics_from_file

        try:
            found = lyrics_from_file(path, self.lyricspage.chosen_mode())
        except (OSError, ValueError, SafeWriteError) as e:
            QMessageBox.warning(self, tr("Letras"), tr_live(tr('Não consegui usar o arquivo.\n\n{0}').format(e)))
            return

        def work(job):
            return self._add_lyrics(job, s, found=found)

        def done(res):
            self.lyricspage.messages[s["folder"]] = res[0]
            self.lyricspage.fill()
            self.history.refresh()
            if res[1]:
                self.start_scan()

        self.start_job("Gravando a letra…", work, 0, None, done, self.lyricspage)

    def run_lyrics(self, songs: list[dict], page) -> None:
        if not songs or not self._library_ok():
            return
        mode = self.lyricspage.chosen_mode()
        todo = [s for s in songs if not s.get("lyric_count")]
        if not todo:
            self.inform(tr("Letras"), tr("As músicas escolhidas já têm letra no chart."))
            return
        # no question: the click is the order (only the same recording's lyrics are used)
        self._task_sound_at = time.monotonic() + 5  # quick: only the new start sound, not the notices' chime
        self.toast.show_message(tr("Baixando a letra de {0} música{1}…").format(len(todo), 's' if len(todo) != 1 else '')
                                + (" (modo de simulação)" if self.settings.simulation else ""))
        results: dict[str, str] = {}
        self.last_lyrics = results

        def work(job):
            wrote = 0
            for s in todo:
                if job.cancelled():
                    break
                job.step.emit(("stage", f"Letra de {s['name'] or s['folder_name']}…"))
                m, w = self._add_lyrics(job, s, mode=mode)
                results[s["folder"]] = m
                self.lyricspage.messages[s["folder"]] = m
                wrote += w
                job.step.emit(("row", s["folder"]))
            return wrote

        def step(ev):
            kind, val = ev
            if kind == "stage":
                page.bar.setFormat(tr('{0} (%v de %m)').format(val))
            else:
                page.bar.setValue(page.bar.value() + 1)

        def done(wrote):
            self.lyricspage.fill()
            self.history.refresh()
            if wrote and not self.settings.simulation:
                self.start_scan()
            if not self.quiet:
                # in plain words: what worked, what did not and why (it is never the program's fault when the
                # lyrics site has no lyrics for a song); the ones without lyrics are in "Com erro"
                names = {s["folder"]: s["name"] or s["folder_name"] for s in todo}
                ok = [names[f] for f, m in results.items() if m.startswith(("Letra adicionada", "Simulação"))]
                bad = [(names[f], m.split(": ", 1)[-1]) for f, m in results.items()
                       if not m.startswith(("Letra adicionada", "Simulação", "O chart já tem"))]
                n = len(todo)
                head = (tr("Pronto: letra adicionada em {0} música(s).").format(n) if len(ok) == n else
                        tr("Nenhuma letra foi adicionada.") if not ok else
                        tr("Letra adicionada em {0} de {1} músicas.").format(len(ok), n))
                lines = [f"✓ {x}" for x in ok[:12]] + [f"✗ {x} — {tr_live(why)}" for x, why in bad[:12]]
                tail = ("\n\n" + tr("Não é um erro do programa: o site de letras (LRCLIB) não tem a letra certa "
                                      "dessas músicas. Elas ficam em “Com erro”.") if bad else "")
                self.inform(tr("Letras"), head + ("\n\n" + "\n".join(lines) if lines else "") + tail)

        self.start_job("Letras:", work, len(todo), step, done, page)

    def delete_lyrics(self, songs: list[dict]) -> None:
        """Takes the lyrics out of the chosen songs' charts (notes untouched), each with a backup."""
        from ..lyrics.pipeline import remove_lyrics

        todo = [s for s in songs if s.get("lyric_count")]
        if not todo:
            self.toast.show_message(tr("Selecione na lista as músicas com letra que quer limpar."))
            return
        if not self._library_ok():
            return
        if not self.quiet and QMessageBox.question(
                self, tr("Excluir letras"), tr_live(tr('Tirar a letra de {0} música{1}?\n\nAs notas não mudam.').format(len(todo), 's' if len(todo) != 1 else ''))) != QMessageBox.Yes:
            return
        root, journal, sim = self.root, self.journal, self.settings.simulation

        def work(job):
            done_n, errs = 0, []
            for s in todo:
                if job.cancelled():
                    break
                try:
                    if remove_lyrics(journal, root, s, sim) or sim:
                        done_n += 1
                        self.lyricspage.messages[s["folder"]] = "Letra excluída"
                except Exception as e:  # noqa: BLE001 - one song failing never stops the others
                    errs.append(f"{s['name'] or s['folder_name']}: {e}")
                job.step.emit(("row", s["folder"]))
            return done_n, errs

        def done(res):
            n, errs = res
            self.history.refresh()
            if n and not sim:
                self.start_scan()
            self.lyricspage.fill()
            self.inform(tr("Letras"), (tr("Letra excluída de {0} música(s).").format(n) if not sim else "Simulação: nada foi apagado.")
                        + ("\n" + "\n".join(errs[:6]) if errs else ""))

        self.start_job("Excluindo letras:", work, len(todo), lambda ev: self.lyricspage.bar.setValue(
            self.lyricspage.bar.value() + 1), done, self.lyricspage)

    # ------------------------------------------------------------ videos

    video_search = staticmethod(find_videos)  # replaced by fakes in tests
    video_download = staticmethod(download_video)

    @staticmethod
    def _video_names(s: dict) -> tuple[list[str], list[str], bool]:
        names = []
        for n in (s.get("original_name"), s["name"]):
            if n:
                t = parse_track(n).titles[0]
                if t not in names:
                    names.append(t)
        artists = [a for a in dict.fromkeys((s.get("original_artist") or s["artist"], s["artist"])) if a]
        short = "TV Size" in detect_versions(s["name"]) or 0 < (s.get("length_ms") or 0) < 110000
        return names or [s["folder_name"]], artists, short

    @property
    def video_root(self) -> str:
        """The folder the Videos page reads and writes: its own folder when chosen, else the library."""
        return self.root  # one folder for every tab: the library chosen in Configurações

    def _library_ok(self) -> bool:
        if not self.root or not Path(self.root).is_dir():
            QMessageBox.warning(self, tr("Biblioteca"), tr("Escolha primeiro a pasta da biblioteca."))
            return False
        return True

    def _video_root_ok(self) -> bool:
        if not self.video_root or not Path(self.video_root).is_dir():
            QMessageBox.warning(self, tr("Vídeos"), tr("Escolha primeiro a pasta das músicas (biblioteca ou pasta dos vídeos)."))
            return False
        return True

    def videos_choose_folder(self) -> None:
        d = QFileDialog.getExistingDirectory(self, tr("Pasta de músicas para os vídeos"), self.video_root or "")
        if d:
            self._set_videos_folder(d)

    def _set_videos_folder(self, path: str) -> None:
        """Saves the folder of the Videos page and reads it (scan only reads)."""
        self.settings.videos_path = str(Path(path)) if path and Path(path) != Path(self.root or ".") else ""
        self.settings.save()
        self.refresh()
        self._fresh(self.videos)  # its own list, now
        if self.video_root and self.video_root != self.root and not self.catalog.songs(self.video_root):
            self.start_scan(self.video_root)

    def _video_finish(self, any_written: bool) -> None:
        if not any_written:
            self._downloaded = False  # no "Tudo pronto" over the real message: no video was saved
            self._last_saved = ""
        self._fresh(self.videos)
        self.videos.fill()
        self.history.refresh()
        if any_written and not self.settings.simulation:
            self.start_scan(self.video_root)

    def _apply_prepared(self, prep, description: str) -> str:
        try:
            bid = vpipe.apply_video(self.journal, self.video_root, prep, description, self.settings.simulation)
        finally:
            prep.cleanup()
        size = format_size(prep.size)
        if self.settings.simulation:
            return f"Simulação: seria aplicado ({size}, {prep.height}p). " + "; ".join(prep.notes)
        return f"Vídeo aplicado ({size}, {prep.height}p). " + "; ".join(prep.notes) + (f" [lote {bid}]" if bid else "")

    def videos_find(self) -> None:
        s = self.videos.current()
        if not s or not self.need_tools(["deno"], self.videos_find):
            return
        names, artists, short = self._video_names(s)
        audio_s = (s.get("length_ms") or 0) / 1000

        extra = {"kind": self.videos.kind.currentData()} if self.videos.kind.currentData() != "auto" else {}

        def work(job):
            return self.video_search(names, artists, audio_s, short, **extra)

        def done(cands):
            self.videos.candidates[s["folder"]] = cands
            if not cands:
                self.videos.messages[s["folder"]] = "Nenhum vídeo encontrado"
            self.videos.fill()

        self.start_job("Procurando vídeos…", work, 0, None, done, self.videos)

    def _download_and_apply(self, job, s: dict, cand, preset, trim: bool) -> tuple[str, bool]:
        work = vpipe.new_work_dir(self.settings.temp_path)
        try:
            name = s.get("name") or s.get("folder_name", "")
            job.step.emit(("stage", f"Baixando o vídeo de {name}…"))
            shown = [-1]

            def got(done_b: int, total_b: int) -> None:  # a real percentage (picture and sound come one after other)
                if total_b > 0 and int(done_b * 100 / total_b) != shown[0]:
                    shown[0] = int(done_b * 100 / total_b)
                    job.step.emit(("stage", tr("Baixando o vídeo de {0}… {1}% ({2} de {3} MB)").format(
                        name, shown[0], f"{done_b / 1e6:.1f}", f"{total_b / 1e6:.1f}")))
            pic, snd = self.video_download(cand, work, max(preset.height, 480), progress=got,
                                           cancel=job.cancelled)
            prep = vpipe.prepare(s, pic, snd, preset, work, f"YouTube: {cand.title}", trim, job.cancelled,
                                 stage=lambda t: job.step.emit(("stage", f"{name}: {t}")))
            # 99% or more by name, title and length: it is the song's video, applied even when the sound match is
            # unsure (a live intro, a longer ending); below that an unsure match waits for the user
            if (prep.sync is not None and not prep.sync.reliable and getattr(job, "strict", False)
                    and getattr(cand, "score", 0) < 99):
                prep.cleanup()
                return (f"Não aplicado: sincronização {prep.sync.label} — o vídeo pode ser de outra versão. "
                        "Veja os vídeos encontrados e escolha um."), False
            return self._apply_prepared(prep, f"Vídeo: {s['folder_name']}"), not self.settings.simulation
        finally:
            vpipe.cleanup_dir(work)

    def videos_use_link(self, text: str) -> None:
        from ..media.video_search import from_link

        cand = from_link(text)
        if cand is None:
            self.toast.show_message(tr("Isso não parece um link do YouTube (ex.: https://www.youtube.com/watch?v=…)."))
            return
        self.videos.link.clear()
        self.videos_use(cand)

    def videos_use(self, cand=None) -> None:
        s, cand = self.videos.current(), cand or self.videos.chosen_candidate()
        if not s or not cand or not self._video_root_ok() or not self.need_tools(["ffmpeg", "deno"], self.videos_use):
            return
        preset, trim = self.videos.chosen_preset(), self.videos.trim.isChecked()

        def work(job):
            return self._download_and_apply(job, s, cand, preset, trim)

        def done(res):
            msg, wrote = res
            self.videos.messages[s["folder"]] = msg
            if wrote:  # installed: the card shows it and the list of videos goes away
                self.videos.replacing.discard(s["folder"])
                self.videos.candidates.pop(s["folder"], None)
                self.videos._linked.pop(s["folder"], None)
                s["video_file"] = s.get("video_file") or "video.webm"  # at once; the scan right after has the real one
            self._video_finish(wrote)
            if wrote and self.videos.current() is not None and self.videos.current()["folder"] == s["folder"]:
                self._library_card(self.videos, [self.videos.current()])  # the card says "Vídeo instalado" now
                self.videos._show_details()

        self.start_job("Preparando o vídeo…", work, 0, self._video_stage, done, self.videos)

    def _video_stage(self, ev) -> None:
        kind, val = ev
        if kind == "stage":
            self.videos.bar.setFormat(tr_live(val))
            self.videos.busy_text.setText(tr_live(val))
        elif kind == "row":
            self.videos.bar.setValue(self.videos.bar.value() + 1)
            self.videos.fill()

    def videos_file(self) -> None:
        s = self.videos.current()
        if not s or not self._video_root_ok() or not self.need_tools(["ffmpeg"]):
            return
        path = self.videos.choose_file()
        if not path:
            return
        preset, trim = self.videos.chosen_preset(), self.videos.trim.isChecked()

        def work(job):
            w = vpipe.new_work_dir(self.settings.temp_path)
            try:
                prep = vpipe.prepare(s, path, path, preset, w, Path(path).name, trim, job.cancelled,
                                     stage=lambda t: job.step.emit(("stage", t)))
                return self._apply_prepared(prep, f"Vídeo: {s['folder_name']}"), True
            finally:
                vpipe.cleanup_dir(w)

        def done(res):
            self.videos.messages[s["folder"]] = res[0]
            self._video_finish(res[1])

        self.start_job("Preparando o vídeo…", work, 0, self._video_stage, done, self.videos)

    def _auto_video(self, job, s: dict, preset, trim: bool, extra_names=(), min_score: int = 85) -> tuple[str, bool]:
        """Find the song's video and apply it only when it is clearly right and syncs reliably.
        Runs in a worker thread; never raises (the message says what happened)."""
        strict = getattr(job, "strict", False)
        job.strict = True
        try:
            names, artists, short = self._video_names(s)
            for n in extra_names:
                if n and n not in names:
                    names.append(n)
            kind = getattr(job, "video_kind", "auto")
            cands = self.video_search(names, artists, (s.get("length_ms") or 0) / 1000, short,
                                      **({"kind": kind} if kind != "auto" else {}))
            self.videos.candidates[s["folder"]] = cands
            best = cands[0] if cands else None
            if not best or best.score < min_score:
                return ("Vídeo não aplicado: nenhum vídeo claramente certo"
                        + (f" (melhor: {best.score}%)" if best else "")
                        + tr("; escolha na Central de vídeos")), False
            return self._download_and_apply(job, s, best, preset, trim)
        except Exception as e:  # noqa: BLE001 - one song failing never stops the others
            return f"Vídeo falhou: {e}", False
        finally:
            job.strict = strict

    def videos_auto(self) -> None:
        songs = self.videos.selected()
        if not songs or not self._video_root_ok() or not self.need_tools(["ffmpeg", "deno"], self.videos_auto):
            return
        todo = [s for s in songs if not s.get("video_file")]
        if not todo:
            self.inform(tr("Vídeos"), tr("As músicas selecionadas já têm vídeo. "
                                                    "Use “Comprimir vídeo atual” para reduzir o tamanho."))
            return
        preset, trim = self.videos.chosen_preset(), self.videos.trim.isChecked()
        # no question: the click is the order. Only a video clearly of the song is applied; the others keep the
        # videos found for the user to pick
        self.toast.show_message(tr("Baixando vídeo de {0} música{1}…").format(len(todo), 's' if len(todo) != 1 else '')
                                + (" (modo de simulação: nada será gravado)" if self.settings.simulation else ""))
        messages = self.videos.messages
        kind = self.videos.kind.currentData()

        def work(job):
            job.video_kind = kind
            wrote = False
            for s in todo:
                if job.cancelled():
                    break
                m, w = self._auto_video(job, s, preset, trim)
                messages[s["folder"]] = m
                wrote = wrote or w
                job.step.emit(("row", s["folder"]))
            return wrote

        self.start_job("Vídeos:", work, len(todo), self._video_stage, self._video_finish, self.videos)

    def _save_gen_parts(self, on: bool) -> None:
        if on and not self.quiet and not getattr(self, "_parts_warned", False):
            self._parts_warned = True
            self.toast.show_message(tr("Baixo e teclado: cada música leva 2 a 3 vezes mais tempo."))
        self.settings.chartgen_parts = on
        if not self.quiet:
            self.settings.save()

    def _save_gen_video(self, on: bool) -> None:
        self.settings.chartgen_video = on
        if not self.quiet:
            self.settings.save()

    def _wire_quality_button(self) -> None:
        """Início's "Vídeo: 480p" button and the Vídeos quality are one choice: changing one changes the other."""
        from PySide6.QtWidgets import QMenu

        btn, combo = self.home.quality_btn, self.videos.preset
        menu = QMenu(btn)
        for i in range(combo.count()):
            menu.addAction(combo.itemText(i), lambda i=i: self._pick_quality(i))
        btn.setMenu(menu)

        def show(*_):
            label = combo.currentText().rstrip("…")
            if combo.currentData() == "custom":
                label = f"{self.videos.custom_h.value()}p (personalizado)"
            btn.setText(f"{label.split(' (')[0] if combo.currentData() != 'custom' else label}")
        combo.currentIndexChanged.connect(show)
        self.videos.custom_h.valueChanged.connect(show)
        show()
        from .song_card import SongCard

        def quality():  # the card's video button: the same choice, short names ("480p Boa")
            n = combo.count() - (1 if combo.itemData(combo.count() - 1) == "custom" else 0)
            labels = [combo.itemText(i).split(" (")[0].replace(" · ", " ") for i in range(n)]
            return labels, combo.currentIndex(), lambda i: combo.setCurrentIndex(i)

        SongCard.video_quality = quality

    def _pick_quality(self, i: int) -> None:
        self.videos.preset.setCurrentIndex(i)
        if self.videos.preset.currentData() == "custom":
            self.go(self.videos)  # the custom numbers are typed there
        self.toast.show_message(tr('Qualidade do vídeo: {0} — vale para todo “Baixar vídeo” do programa.').format(self.videos.preset.currentText()))

    def _save_video_options(self) -> None:
        v = self.videos
        self.settings.video_preset = v.preset.currentData()
        self.settings.video_custom = [v.custom_h.value(), v.custom_k.value(), v.custom_f.value()]
        self.settings.video_max_mb = v.max_mb.value()
        self.settings.video_two_pass = v.two_pass.isChecked()
        if not self.quiet:
            self.settings.save()

    def videos_samples(self) -> None:
        s = self.videos.current()
        if not s or not self._video_root_ok() or not self.need_tools(["ffmpeg", "deno"], self.videos_samples):
            return
        cand = None if s.get("video_file") else self.videos.chosen_candidate()
        if not s.get("video_file") and not cand:
            return
        opts = self.videos.chosen_preset()
        presets = [vpipe_preset(pid).with_options(opts.max_mb, opts.two_pass) for pid in vpipe.SAMPLE_PRESETS]
        names = ", ".join(vpipe.sample_folder_name(s, p) for p in presets)
        msg = (tr("Criar 3 amostras de “{0}” (360p, 480p e 720p)?\n\nCada uma vira uma música separada na biblioteca, com o nome marcado “[amostra …]”:\n{1}\n\nA música original não muda. Toque as três no console, escolha a qualidade e depois restaure este lote no Histórico para apagar as amostras.").format(s['name'] or s['folder_name'], names))
        if self.settings.simulation:
            msg += "\n\nModo de simulação: nada será gravado."
        if not self.quiet and QMessageBox.question(self, tr("Amostras de vídeo"), tr_live(msg)) != QMessageBox.Yes:
            return

        def work(job):
            w = vpipe.new_work_dir(self.settings.temp_path)
            try:
                if cand:
                    job.step.emit(("stage", "Baixando o vídeo (720p)…"))
                    pic, snd = self.video_download(cand, w, 720, cancel=job.cancelled)
                    preps = []
                    for p in presets:
                        d = os.path.join(w, p.id)
                        os.makedirs(d, exist_ok=True)
                        preps.append(vpipe.prepare(s, pic, snd, p, d, cand.title, self.videos.trim.isChecked(),
                                                   job.cancelled, stage=lambda t, p=p: job.step.emit(
                                                       ("stage", f"{p.label}: {t}"))))
                else:
                    preps = vpipe.make_samples(s, presets, w, job.cancelled,
                                               stage=lambda t: job.step.emit(("stage", t)))
                bid, folders = vpipe.apply_samples(self.journal, self.video_root, s, preps, presets,
                                                   self.settings.simulation)
                sizes = ", ".join(f"{p.height}p {format_size(x.size)}" for p, x in zip(presets, preps))
                lowres = [p.height for p, x in zip(presets, preps) if x.height < p.height]
                note = (f" O vídeo de origem tem menos que {min(lowres)}p, então as amostras maiores não ficam "
                        "melhores (nunca ampliamos).") if lowres else ""
                pre = "Simulação: seriam criadas" if self.settings.simulation else "Amostras criadas"
                return f"{pre} ({sizes}).{note}" + (f" [lote {bid}]" if bid else ""), bool(bid)
            finally:
                vpipe.cleanup_dir(w)

        def done(res):
            self.videos.messages[s["folder"]] = res[0]
            self._video_finish(res[1])
            if not self.quiet:
                self.inform(tr("Amostras de vídeo"), res[0])

        self.start_job("Amostras…", work, 0, self._video_stage, done, self.videos)

    def videos_compress(self) -> None:
        songs = self.videos.convert_targets()
        if not songs or not self._video_root_ok() or not self.need_tools(["ffmpeg"], self.videos_compress):
            return
        preset = self.videos.chosen_preset()
        up = self.videos.grows()  # "Converter para tamanho maior": a higher quality than the videos have
        from ..media.encode import estimate_bytes

        now = sum(s.get("video_size", 0) for s in songs)
        raw = [estimate_bytes(preset, (s.get("length_ms") or 0) / 1000 + 4) for s in songs]
        guess = sum(raw) if up else sum(min(s.get("video_size", 0), g) for s, g in zip(songs, raw))
        n = len(songs)
        diff = (f"+{format_size(max(0, guess - now))}" if up else f"economia de {format_size(max(0, now - guess))}")
        msg = (f"Converter {n} vídeo{'s' if n != 1 else ''} para {preset.label}?\n\n"
               f"{format_size(now)} → cerca de {format_size(guess)} ({diff})")
        if self.settings.simulation:
            msg += "\n\nModo de simulação: nada será gravado."
        if not self.quiet and QMessageBox.question(self, tr("Converter vídeos"), tr_live(msg)) != QMessageBox.Yes:
            return
        messages = self.videos.messages
        report = {"before": 0, "after": 0, "done": 0, "skipped": 0, "failed": 0}
        self.last_compress_report = report

        def work(job):
            wrote = False
            for s in songs:
                if job.cancelled():
                    break
                w = vpipe.new_work_dir(self.settings.temp_path)
                try:
                    job.step.emit(("stage", f"Convertendo o vídeo de {s['name'] or s['folder_name']}…"))
                    prep = vpipe.compress_existing(s, preset, w, job.cancelled)
                    if not up and prep.size >= s.get("video_size", 0) and s["video_file"].lower() == "video.webm":
                        prep.cleanup()
                        messages[s["folder"]] = "Não aplicado: o vídeo atual já é menor que o comprimido"
                        report["skipped"] += 1
                    else:
                        report["before"] += s.get("video_size", 0)
                        report["after"] += prep.size
                        report["done"] += 1
                        messages[s["folder"]] = "Comprimido. " + self._apply_prepared(prep, f"Comprimir vídeo: {s['folder_name']}")
                        wrote = wrote or not self.settings.simulation
                except Exception as e:  # noqa: BLE001
                    messages[s["folder"]] = f"Falhou: {e}"
                    report["failed"] += 1
                finally:
                    vpipe.cleanup_dir(w)
                job.step.emit(("row", s["folder"]))
            return wrote

        def done(wrote):
            self._video_finish(wrote)
            r = report
            text = (tr("{0} vídeo(s) comprimido(s): {1} → {2}, economia de {3}.").format(r['done'], format_size(r['before']), format_size(r['after']), format_size(max(0, r['before'] - r['after']))))
            if r["skipped"]:
                text += f"\n{r['skipped']} já eram menores e ficaram como estavam."
            if r["failed"]:
                text += f"\n{r['failed']} falharam (veja a coluna Situação)."
            if self.settings.simulation:
                text = "Simulação — nada foi gravado.\n" + text
            r["text"] = text
            if not self.quiet:
                self.inform(tr("Relatório de compressão"), text)

        self.start_job("Comprimindo:", work, len(songs), self._video_stage, done, self.videos)

    # ------------------------------------------------------------ the console's card in the PC

    _card = _card_found = _card_ignored = ""  # charts folder: in use, in the PC, and left aside by the user
    _card_probing = False
    _card_box = None

    def _watch_card(self) -> None:
        """Looks for the card now and every 3 seconds, off the window's thread. Only looks: writes nothing."""
        if self.quiet or "PYTEST_CURRENT_TEST" in os.environ:
            return
        from ..core.card import find_card

        def look():
            if not self._card_probing:
                self._card_probing = True
                threading.Thread(target=lambda: self.card_probed.emit(find_card()), daemon=True).start()

        self.card_probed.connect(self._card_state)
        self._card_state(find_card())
        self._card_timer = QTimer(self)
        self._card_timer.setInterval(3000)
        self._card_timer.timeout.connect(look)
        self._card_timer.start()

    def _card_state(self, songs: str) -> None:
        """songs: the charts folder of the card in the PC, or "". The library follows it, never in mid-task."""
        self._card_probing = False
        if (self.settings.game or "switch") != "switch":
            songs = ""
        changed, self._card_found = songs != self._card_found, songs
        if not songs:
            self._card_ignored = ""
        want = "" if songs == self._card_ignored else songs
        if want != self._card and not (self._job or self._install_worker or self._thread):
            self._use_card(want)
        elif changed:
            self._show_card()

    def _use_card(self, songs: str) -> None:
        """The card becomes the library (or, with "", the PC's folder does again)."""
        self._card = songs
        if songs:
            self._card_ignored = ""
            Path(songs).mkdir(exist_ok=True)  # the game is there with no charts yet
            if self._card_box is not None:
                self._card_box.reject()  # it was asking for the card
        if self.library.anime_view is not None:
            self._after_scan = self._reopen_anime
        self.refresh()
        if Path(self.root).is_dir():
            self.start_scan()
        if not self.quiet:
            if songs:
                self.toast.show_message(tr("<b>Cartão SD conectado</b><br>O programa achou as músicas do Switch em {0} e "
                                           "já está usando essa pasta.").format(songs), 10)
            else:
                self.toast.show_message(tr("O programa voltou a usar a pasta do PC: {0}").format(self.root), 8)

    def _reopen_anime(self) -> None:
        if self.library.anime_view is not None:
            walking, self._walking = self._walking, True  # the same step for the arrow Voltar
            self.library.open_anime(set())
            self._walking = walking

    def _show_card(self) -> None:
        drive = Path(self._card or self._card_found).drive
        on = (self.settings.game or "switch") == "switch"
        self.home.show_card(on, drive, bool(self._card))
        self.settings_page.show_card(on, self._card)

    def _card_button(self) -> None:
        """Início: use the PC's folder, use the card, or (no card) choose a folder."""
        if self._card:
            self._leave_card()
        elif self._card_found:
            self._card_ignored = ""
            self._card_state(self._card_found)
        else:
            self.choose_library()

    def _leave_card(self) -> None:
        self._card_ignored = self._card_found
        self._card_state(self._card_found)

    def _ask_folder(self) -> bool:
        """Before asking for a folder of the PC: the card is the easier way. Closes by itself when it is inserted."""
        if self.quiet or (self.settings.game or "switch") != "switch":
            return True
        box = self._card_box = QMessageBox(self)
        box.setWindowTitle(tr("Onde ficam as músicas"))
        box.setText(tr("<b>Recomendado: coloque o cartão SD do Switch no PC.</b>"))
        box.setInformativeText(tr("O programa acha as músicas sozinho e salva direto no cartão: você não precisa copiar "
                                  "nada depois.<br><br>Se preferir, escolha uma pasta do PC. Aí, no fim, copie as "
                                  "pastas para <b>switch › switch-hero › songs</b> no cartão (Ctrl+C e Ctrl+V)."))
        card = box.addButton(tr("Usar o cartão SD"), QMessageBox.ActionRole) if self._card_found else None
        pc = box.addButton(tr("Escolher pasta do PC"), QMessageBox.AcceptRole)
        box.addButton(tr("Cancelar"), QMessageBox.RejectRole)
        box.exec()
        self._card_box = None
        if card is not None and box.clickedButton() is card:
            self._card_ignored = ""
            self._card_state(self._card_found)
        return box.clickedButton() is pc

    def _pick_folder(self, path: str) -> None:
        """The folder chosen by hand: the card's own (kept as the card, whatever its letter) or one of the PC."""
        from ..core.card import songs_of_pick

        songs = songs_of_pick(path)
        if songs:
            self.settings.library_path = self._lib_seen
            self._card_ignored = ""
            self._card_found = songs
        else:
            self.settings.library_path = str(Path(path)) if path else ""
            self._card, self._card_ignored = "", self._card_found
        self._lib_seen = self.settings.library_path
        self.settings.save()
        self.settings_page.library.setText(self.settings.library_path)
        if songs and self._card != songs:
            self._use_card(songs)

    @property
    def root(self) -> str:
        """The library: the console's card when it is in the PC, else the folder the user chose or, until then, the
        program's own Músicas folder."""
        if self._card:
            return self._card
        if self.settings.library_path:
            return str(Path(self.settings.library_path))
        d = default_library()
        try:
            d.mkdir(parents=True, exist_ok=True)
        except OSError:
            return ""
        return str(d)

    def _offer_folder(self) -> None:
        """First download without a chosen folder: the notice says where it goes and lets the user pick another."""
        if self.settings.library_path or self.quiet or getattr(self, "_offered_folder", False):
            return
        self._offered_folder = True
        self.toast.show_message(tr('Salvando em {0}').format(self.root), seconds=12, action=("Escolher pasta", self.choose_library))

    def refresh(self) -> None:
        self.refresh_tools()
        self.videos.set_folder(self.video_root, self.video_root == self.root)
        self.dashboard.set_library(self.root)
        self.exportpage.library_root = self.root or ""
        self.exportpage._dest_changed()
        if self.root:
            self.dashboard.set_stats(self.catalog.stats(self.root))
            songs = self.catalog.songs(self.root)
            by_folder = {x["folder"]: x for x in songs}
            recent = [by_folder[f] for f in self.catalog.recent_folders(self.root) if f in by_folder]
            self.home.set_library(self.root, songs, recent)
            self.library.set_songs(songs)
            if not self._card:  # (it reads every audio file: slow on a card, and it could not be ejected meanwhile)
                self._warm_volumes(songs)
            self._show_wishlist()  # a heart whose song got installed leaves that list
            self.search.set_library(songs)
            # the big lists (1,000+ rows each) are rebuilt when their tab is opened, not all at once after every
            # scan: that froze the window for seconds while the library was read
            self._stale = {
                self.videos: lambda: self.videos.set_songs(
                    songs if self.video_root == self.root else self.catalog.songs(self.video_root),
                    self.settings.large_video_mb)}
            self._fresh(self.stack.currentWidget())
            QTimer.singleShot(2000, lambda: self._fresh(self.videos))  # a moment later, not during the scan's end
            from ..generate import chartgen as _cg

            _cg.AI_FOLDERS = {s.get("folder_name", "").lower() for s in songs if _cg.is_ai_song(s)}
            self.lyricspage.set_songs(songs)
            self.genpage.set_songs(songs)
            self.genpage.parts.set_songs(songs)
            self._recheck_lists(songs)
            self._ai_history()
        else:
            self._stale = {}
            self.lyricspage.set_songs([])
            self.genpage.set_songs([])
            self.home.set_library("", [], [])
            self.dashboard.set_stats(None)
            self.library.set_songs([])
            self.search.set_library([])
            self.videos.set_songs([], self.settings.large_video_mb)

    def apply_settings(self, s: Settings) -> None:
        # the theme the screens were built in; never read it from self.settings: the Settings page edits that same
        # object before saving, so the old theme was already gone and a change looked like no change (no restart)
        old_theme = getattr(self, "_look", None) or getattr(self, "settings", s).theme
        old_lib = self._lib_seen  # (the Settings page edits this same object before saving)
        self.settings = s
        if old_lib != s.library_path:
            self._pick_folder(s.library_path)
        busy = bool(self._job or self._install_worker)  # a library scan is not a reason: it is read-only, stops
        from ..i18n import language

        new_look = (old_theme != s.theme or (s.language or "pt") != language() or (s.ui_scale or 0) != RUNNING_SCALE[0]) \
            and not self.quiet and self.isVisible()
        if new_look and not busy and self.ask_restart():
            # every screen keeps colours from when it was built: a clean restart, at once, with no slow repaint of
            # the old screens first (that froze the window for seconds)
            from .cover_view import BusyVeil

            BusyVeil(self, tr("Reiniciando o programa…"))
            QTimer.singleShot(60, self._restart)
            return
        if new_look and busy:  # a task is running: nothing is half-repainted (that mixed two themes); next start is whole
            self.toast.show_message(tr("<b>Tema salvo</b><br>Há uma tarefa em andamento: o tema novo vale inteiro "
                                    "quando o programa for aberto de novo."), 10)
        self.catalog.game = s.game or "switch"
        if not new_look:
            apply_look(QApplication.instance(), s.theme)
            self._look = s.theme
        look = old_theme if new_look else s.theme  # until the restart, the screens keep the theme they were built in
        from .greetings import greeting, is_feminine

        shown = self.home.title.text()
        if (s.greeting_gender == "f") != is_feminine(shown):  # Frases do Início changed
            self.home.title.setText(greeting(False, "", s.greeting_gender))
        self.library.theme = self.library.model.theme = self.search.theme = self.importer.theme = look
        self.videos.theme = look
        self.importer.set_spotify_info(s.spotify_client_id if s.spotify_use_login else "", SpotifyClient("").connected)
        self.refresh()
        if old_lib is not None and old_lib != s.library_path and self.root and Path(self.root).is_dir():
            self._after_scan = self._library_found  # when it is read: how many songs it has, in a window
            self.start_scan()  # another library folder: only its songs, read now in the background
        if self.video_root and self.video_root != self.root and not self.catalog.songs(self.video_root):
            self.start_scan(self.video_root)  # the Videos page's own folder: read it once (read-only)

    def _recheck_lists(self, songs: list[dict]) -> None:
        """After a scan: the songs just downloaded or generated show as in the library in Modo Anime and Importar
        Playlist too, without searching again."""
        anime = self.animepage
        if anime.items and anime.current and len(anime.items) == len(anime.current.themes):
            before = [it.state for it in anime.items]
            check_library([it for it in anime.items if it.state not in (IN_LIBRARY, INSTALLED)], songs)
            for row, it in enumerate(anime.items):
                if it.state != before[row] or it.state in (IN_LIBRARY, INSTALLED):
                    anime.set_chart(row, it if it.state != PENDING else None)
        if self.importer.items:
            check_library([it for it in self.importer.items if it.state not in (IN_LIBRARY, INSTALLED)], songs)
            self.importer.fill()

    def _library_found(self) -> None:
        """After choosing another music folder in Configurações: how many songs were found there."""
        if self.quiet:
            return
        n = len(self.catalog.songs(self.root))
        box = QMessageBox(self)
        box.setWindowTitle(tr("Pasta das músicas"))
        if n:
            box.setIcon(QMessageBox.Information)
            box.setText(tr("1 música encontrada nesta pasta.") if n == 1
                        else tr("{0} músicas encontradas nesta pasta.").format(f"{n:,}".replace(",", ".")))
        else:
            box.setIcon(QMessageBox.Warning)
            box.setText(tr("Nenhuma música encontrada nesta pasta."))
            box.setInformativeText(tr("Escolha a pasta Songs do jogo: a que tem uma pasta para cada música."))
        box.setInformativeText(box.informativeText() or self.root)
        box.exec()

    def _restart(self) -> None:

        if self._job or self._install_worker:  # never cut a running task
            self.toast.show_message(tr("Tema salvo: ele vale por inteiro quando o programa for aberto de novo."))
            return
        self._outro_done = True  # a restart is not a goodbye: no closing animation
        if self._app_update_ready is not None:  # a new version is waiting: this restart installs it too
            from ..core import selfupdate

            if selfupdate.apply(Path(self._app_update_ready[1]), os.getpid(), restart=True, spawn=spawn_detached):
                self._app_update_ready = None
                self.close()
                return
        srv = getattr(QApplication.instance(), "_sw_server", None)
        if srv is not None:
            srv.close()  # else the new copy finds this one still listening, brings it to the front and quits
        if getattr(sys, "frozen", False):
            ok = spawn_detached([sys.executable, *sys.argv[1:]], str(Path(sys.executable).parent))
        else:
            ok = spawn_detached([sys.executable, "-m", "shum"], str(Path(__file__).resolve().parents[2]))
        if ok:
            self.close()
        else:
            if srv is not None:
                srv.listen(srv.serverName() or f"SwitchWave-{__import__('getpass').getuser()}")
            self.toast.show_message(tr("Feche e abra o programa para o tema novo valer em todas as telas."))

    def choose_library(self) -> None:
        if not self._ask_folder():
            return
        start = self.settings.library_path or self.root
        ch = Path.home() / "Documents" / "Clone Hero" / "Songs"
        if not start and self.settings.game == "clonehero" and ch.is_dir():  # Clone Hero's default, when present
            start = str(ch)
        d = QFileDialog.getExistingDirectory(self, tr("Escolha a pasta das músicas"), start)
        if d:
            self._pick_folder(d)
            self.refresh()
            self.start_scan()  # the new folder is read at once, in the background

    # ------------------------------------------------------------ shell: navigation, search, task bar

    def _page_push(self, page, state) -> None:
        """One more step of the trail (a playlist pasted, a search made): Voltar goes back to it, across tabs."""
        if getattr(self, "_restoring", False) or not hasattr(self, "_nav"):
            return
        row = self.stack.indexOf(page)
        cur = self._nav[self._nav_i]
        if cur[0] == row and cur[1] is not None and cur[1][:2] == state[:2]:
            return  # the same search again
        if cur == (row, None):  # the tab just opened: its first search takes that step's place
            self._nav[self._nav_i] = (row, state)
            self._update_walk()
            return
        self._nav_push((row, state))

    def _nav_push(self, entry: tuple) -> None:
        del self._nav[self._nav_i + 1:]
        self._nav.append(entry)
        del self._nav[:-200]  # a long session: the oldest steps go
        self._nav_i = len(self._nav) - 1
        self._update_walk()

    def _update_walk(self) -> None:
        if not hasattr(self, "_nav"):
            return
        self.back_btn.setEnabled(self._nav_i > 0 or bool(getattr(self, "_undo_reset", None)))
        self.fwd_btn.setEnabled(self._nav_i < len(self._nav) - 1)

    def _walk(self, step: int) -> None:
        undo = getattr(self, "_undo_reset", None)
        if step < 0 and undo and undo[0] is self.stack.currentWidget():
            self._undo_reset = None  # "Voltar" right after a reload: the search that was there comes back
            page, texts = undo
            for le, text in texts.items():
                try:
                    le.setText(text)
                except RuntimeError:
                    pass
            if page is self.search and self.search.query.text().strip():
                self.search._search()
            elif page is self.animepage and self.animepage.query.text().strip():
                self.anime_search()
            return
        if not 0 <= self._nav_i + step < len(self._nav):
            return
        self._nav_i += step
        row, state = self._nav[self._nav_i]
        page = self.stack.widget(row)
        self._restoring = self._walking = True
        try:
            if self.stack.currentIndex() != row:  # back (or on) to the tab of that step
                self.nav.setCurrentRow(row)
            if page is self.library:  # its list, or "Juntar animes…" in its place
                self.library.close_anime()
                if state == ("anime",):
                    self.library._anime_last()
            elif state is None:
                pass  # just the tab
            elif state[0] == "list":
                _k, items, name, cover = state
                self.importer.set_items(items, name)
                self.importer.set_cover(cover)
                self._save_queue()
                if items:
                    self.importer.table.selectRow(0)
                    self._import_card()
            elif page is self.search:
                self.search.query.setText(state[1])
                self.search._search()
            elif page is self.animepage:
                self.animepage.query.setText(state[1])
                self.anime_search()
        finally:
            self._restoring = self._walking = False
        self._update_walk()

    def show_manual(self) -> None:
        """The "?" button: a short help (what the program does, each tab, contact and support), not the manual."""
        from PySide6.QtWidgets import QDialog, QTextBrowser, QVBoxLayout

        from ..i18n import localized_asset
        from .pages import md_html, open_support_link

        dlg = QDialog(self)
        dlg.setWindowTitle(tr("Ajuda — SwitchWave"))
        dlg.resize(720, 640)
        view = QTextBrowser(dlg)
        view.setOpenLinks(False)  # the PIX key is copied, the site opens in the browser
        view.anchorClicked.connect(lambda u: open_support_link(self, u.toString()))
        view.setStyleSheet("QTextBrowser { font-size: 15px; padding: 10px; }")
        try:
            view.setHtml(md_html(Path(localized_asset("ajuda.md")).read_text(encoding="utf-8")))
        except OSError:
            view.setPlainText("A ajuda não foi encontrada. Escreva para alexmagodev@gmail.com.")
        QVBoxLayout(dlg).addWidget(view)
        self.manual = dlg
        if not self.quiet:
            dlg.show()

    def _fresh(self, page) -> None:
        """A tab whose list is out of date gets the library's new state now (it is the one on screen)."""
        fill = getattr(self, "_stale", {}).pop(page, None)
        if fill is not None:
            fill()

    def _show_page(self, row: int) -> None:
        page = self.stack.widget(row)
        if page is None:
            return
        self._fresh(page)
        if hasattr(self, "_nav") and not self._walking and self._nav[self._nav_i][0] != row:
            self._nav_push((row, None))
        if self.song_panel.isVisible() and self.stack.currentIndex() != row:
            self.song_panel.close_panel()  # the card belongs to the tab it was opened in
        if page is self.library and self.stack.currentIndex() != row:
            self.library.close_anime()  # coming from another tab: the list
        self.stack.setCurrentIndex(row)
        self._update_walk()  # the arrows walk this tab's own history
        self.top_search.setVisible(page is self.home)  # the other tabs have their own search field
        if page is self.importer and self.importer.selected() is not None:
            QTimer.singleShot(0, self._import_card)  # its card shows its own selected song (never another tab's)
        elif page is self.search and self.search.table.selectedIndexes():
            QTimer.singleShot(0, self._search_card)
        self.main_area.set_hero(page is self.home)
        if page is self.home:
            self.home._emit_hero()
        elif not self.quiet:
            fade_in(page)

    def _hero_changed(self, y: int, scroll: int) -> None:
        top = self.home.viewport().mapTo(self.main_area, QPoint(0, 0)).y()
        self.main_area.set_hero(self.stack.currentWidget() is self.home, top + y, scroll)

    def fit_sidebar(self) -> None:
        # the strip of icons, or the open menu when it is pinned (_NavFloat)
        if getattr(self, "_nav_float", None) is not None:
            self._nav_float.fit()

    def resizeEvent(self, ev):
        super().resizeEvent(ev)
        self.fit_sidebar()
        QTimer.singleShot(0, self._align_panel)

    def focus_search(self) -> None:
        self.top_search.setFocus(Qt.ShortcutFocusReason)
        self.top_search.selectAll()

    def go(self, page) -> None:
        self.nav.setCurrentRow(self.stack.indexOf(page))

    def search_library(self, q: str) -> None:
        self.library.show_filter("")
        self.library.search.setText(q)
        self.go(self.library)

    def search_online(self, q: str) -> None:
        self.search.query.setText(q)
        self.go(self.search)
        self.search._search()

    def anime_of_song(self, anime: str, title: str, artist: str) -> None:
        """The anime's name clicked in a card: Modo Anime searches it, opens the season (or film) that has this song
        and selects the song there."""
        self._anime_want = (anime, title, artist)
        self.search_anime(anime)

    def search_anime(self, q: str) -> None:
        self.animepage.query.setText(q)
        self.go(self.animepage)
        self.anime_search()

    def open_quick(self, key: str) -> None:
        page, field = {"add": (self.search, self.search.query), "spotify": (self.importer, self.importer.link),
                       "generate": (self.genpage, None), "videos": (self.videos, None)}[key]
        self.go(page)
        if field is not None:
            field.setFocus()

    def open_song(self, song: dict) -> None:
        self.go(self.library)
        self.library.focus_song(song)
        self.play_from_library(song)

    def _all_cards(self) -> list:
        cards = [self.song_panel.card]
        for page in (self.library, self.search, self.importer, self.animepage, self.videos, self.lyricspage,
                     self.genpage):
            c = getattr(page, "card", None)
            if c is not None:
                cards.append(c)
        return cards

    def _warm_volumes(self, songs: list[dict]) -> None:
        """Every chart of the library measured in the background (low priority, once; kept on disk), so a click on
        play starts the sound at once, at the same loudness as the others."""
        if "PYTEST_CURRENT_TEST" in os.environ:
            return
        import threading

        from ..core import tools
        from ..media.loudness import warm
        from .player import song_tracks

        def run():  # (listing the files reads the disk too: all of it off the window's thread)
            warm([[str(t) for t in song_tracks(s)] for s in list(songs)], tools.find_ffmpeg())
        threading.Thread(target=run, daemon=True).start()

    def _cards_paused(self, paused: bool) -> None:
        """The player paused or went on: the open card of its song says "Continuar" or "Pausar"."""
        key = getattr(self, "playing_key", "")
        for card in self._all_cards():
            i = getattr(card, "info", None) or {}
            if key and play_key(i.get("name", ""), i.get("artist", "")) == key:
                card.set_playing(True, paused)

    def _now_playing(self, key: str, cover_url: str = "", cover_path: str = "") -> None:
        """Highlights the playing song in Explorar and Importar and shows its cover in the player."""
        self.playing_key = key
        self._player_heart()
        self.search.set_playing(key)
        self.importer.set_playing(key)
        self.animepage.set_playing(key)
        self.videos.set_playing(key)
        self.genpage.tracks.set_playing(key)
        self.genpage.set_playing(key)
        if self.library.anime_view is not None:
            self.library.anime_view.set_playing(key)
        if getattr(self, "_gen_table", None) is not None:  # the open "Músicas sem chart" window
            try:
                self._gen_table.set_playing(key)
            except RuntimeError:
                self._gen_table = None
        for card in self._all_cards():  # the open card of that song: "Tocando agora"
            i = getattr(card, "info", None) or {}
            card.set_playing(bool(key) and play_key(i.get("name", ""), i.get("artist", "")) == key)
        self.player._want_url = "" if cover_path else cover_url
        if cover_path:
            self.player.set_cover(QPixmap(cover_path))
        elif key:  # the song's cover; none or one that does not load: the cover drawn for it (as in the lists)
            shown = self.player.title.toolTip().split("·", 1)[-1].split("—", 1)[0].strip()
            self.player_art.attach(self.player, cover_url, shown or key.split("|", 1)[0])

    def preview_result(self, r, queued: bool = False, entries: list | None = None, auto: bool | None = None) -> None:
        """Play a result before downloading: the library's own files, or a 30 s preview streamed from Deezer.
        The button of the song that is playing stops it. entries ([(key, play)]) is the list on screen, which
        previous/next/shuffle then walk; queued = asked by those buttons (the list stays)."""
        key = play_key(r.name, r.artist)
        if not queued:
            if key == self.playing_key and self.player.players:
                self.player.stop()
                return
            self.player.set_queue([{"folder": k, "_play": f} for k, f in entries or []], {"folder": key})
        self._preview_queued = queued
        self._preview_auto = queued if auto is None else auto  # walked to by the list (not clicked): may skip on
        if not self._preview_auto:
            self._preview_skips = 0
        if r.provider == "local" and r.local_folder:
            from ..library.scanner import AUDIO_EXTS, COVER_NAMES

            folder = Path(r.local_folder)
            files = [f.name for f in folder.iterdir() if f.suffix.lower() in AUDIO_EXTS] if folder.is_dir() else []
            cover = next((c for c in COVER_NAMES if (folder / c).is_file()), "")
            self.play_song({"folder": str(folder), "name": r.name, "artist": r.artist, "audio_files": files,
                            "cover_file": cover}, key, queue=bool(self.player.queue))
            return
        title = f"{r.name} — {r.artist}" if r.artist else r.name
        self._busy(True)
        self.player.title.setText(tr('Procurando prévia · {0}').format(title))
        self.player.show()
        self._preview_wait = (key, r.art_url or "")
        self._preview_len = r.length_ms or 0  # the chart's length: the preview must be the same version

        def work():
            try:
                found = find_preview(r.name, r.artist, length_ms=r.length_ms or 0)
                if not found and not self.quiet:  # Deezer has no preview: 30 s of the song from YouTube
                    from ..media.video_search import youtube_preview

                    found = youtube_preview(r.name, r.artist, r.length_ms or 0)
                self.preview_found.emit(found, title)
            except Exception:  # noqa: BLE001 - shown as "no preview"
                self.preview_found.emit(None, title)

        threading.Thread(target=work, daemon=True).start()

    def preview_import(self, it, queued: bool = False) -> None:
        """A song of the import list: the library copy when there is one, else a preview. Previous/next walk the
        import list."""
        artist = it.query.artists[0] if it.query.artists else ""
        key = play_key(it.query.title, artist)
        if not queued:
            if key == self.playing_key and self.player.players:
                self.player.stop()
                return
            self.player.set_queue([{"folder": play_key(x.query.title, x.query.artists[0] if x.query.artists else ""),
                                    "_play": lambda x=x: self.preview_import(x, True)} for x in self.importer.items],
                                  {"folder": key})
        folder = it.library_folder or it.installed_folder
        if folder:
            song = next((s for s in self._library_songs() if s["folder_name"] == folder), None)
            if song:
                self.play_song(song, key, queue=bool(self.player.queue))
                return
        art = it.chosen.art_url if it.chosen else ""
        n = (it.chosen.length_ms if it.chosen else 0) or it.query.duration_ms or 0
        self.preview_result(ChartResult(provider="preview", id="", name=it.query.title, artist=artist, art_url=art,
                                        length_ms=n), queued=True, auto=queued)

    def _preview_found(self, found, title: str) -> None:
        if found:
            key, art = self._preview_wait
            self.player.play_url(found["url"], title)
            self._busy(True)  # the stream loads: wheel until the sound starts
            name, _, artist = title.partition(" — ")
            self.player.current = {"name": name, "artist": artist, "cover": art or found.get("cover", "")}
            self._now_playing(key, art or found.get("cover", ""))
            from ..providers.preview import other_version

            want = getattr(self, "_preview_len", 0)
            if other_version(found, want):  # the user heard a different song than the chart: say so
                f = lambda ms: f"{ms // 60000}:{ms // 1000 % 60:02d}"  # noqa: E731
                self.toast.show_message(
                    tr('<b>A prévia pode ser de outra versão</b><br>Prévia do Deezer: {0} · chart: {1}. Confira também o nome do chart e o charter antes de instalar.').format(f(found['duration_ms']), f(want)))
        else:
            from .song_cell import SongCell

            SongCell.no_preview_for_loading()  # the clicked play turns into a muted red ×
            self._busy(False)
            skip = getattr(self, "_preview_auto", False) and getattr(self, "_preview_skips", 0) < len(self.player.queue)
            self.toast.show_message(
                tr("<span style='font-size:17px; font-weight:700; color:#FCA5A5'>Sem prévia</span><br><span style='font-size:15px'>{0} não tem prévia de 30 s disponível").format(html.escape(title))
                + (tr(": indo para a próxima da lista.") if skip else ".") + "</span>", 10)
            if skip:  # the list was playing on by itself: one song without a preview never stops the playlist
                self._preview_skips = getattr(self, "_preview_skips", 0) + 1
                self.player.title.setText(tr('Sem prévia · {0} · próxima…').format(title))
                if self.player.next_song(at_end=True):
                    return
            self.player.title.setText(tr('Sem prévia · {0}').format(title))
            self._now_playing(self.playing_key if self.player.players else "")  # stops the loading wheels
            # the song the user clicked has no preview: the player just stops (never jumps on by itself)
            self._preview_skips = 0
            return
        self._preview_skips = 0

    # ------------------------------------------------------------ song card (double click anywhere, player)

    def _wire_song_info(self) -> None:
        """Clicking a song shows its card in the tab's own side panel (where the details text was); no double
        click and no second panel."""
        from .song_card import embed_card

        s, imp, an, gp = self.search, self.importer, self.animepage, self.genpage
        from PySide6.QtWidgets import QSplitter

        from .widgets import MarginAligner

        for page in (s, imp, self.videos, self.lyricspage):
            page.card_box, page.card = embed_card(self.settings.theme, page.details)
            page.card.artist_clicked.connect(self.artist_charts)
            page.card.album_clicked.connect(self.album_songs)
            page.card.anime_clicked.connect(self.anime_of_song)
            page.card_box.whole = page is self.videos  # its column scrolls: the card stays whole above the preview
            side = page.card_box.parentWidget()
            if not isinstance(side, QSplitter):  # the card on the list's top line (Vídeos too)
                page._side_align = MarginAligner(page.table, side)
        s.table.itemSelectionChanged.connect(self._search_card)
        imp.table.itemSelectionChanged.connect(self._import_card)
        imp.cands.currentItemChanged.connect(  # an option of "Outras opções encontradas": its own card
            lambda cur, _p: cur is not None and cur.data(Qt.UserRole) is not None
            and self.show_result_info(cur.data(Qt.UserRole), exact=True))
        self.videos.table.itemSelectionChanged.connect(lambda: self._library_card(self.videos, [self.videos.current()]
                                                                                  if self.videos.current() else []))
        self.lyricspage.table.itemSelectionChanged.connect(
            lambda: self._library_card(self.lyricspage, self.lyricspage.selected()))
        self.player.info_requested.connect(self.show_player_info)
        # Gerar Chart (IA): a click on a song shows its card beside the list (the window's side panel)
        gp.table.itemSelectionChanged.connect(
            lambda: len(sel := gp.selected()) == 1 and self.show_library_info(sel[0]))
        gp.hist.itemSelectionChanged.connect(
            lambda: (r := gp.hist.currentRow()) in range(len(gp.generated)) and self.show_library_info(gp.generated[r]))
        # Modo Anime: a click on a song shows its card (the window's side panel)
        an.table.itemSelectionChanged.connect(
            lambda: an.current and (r := an.table.currentRow()) in range(len(an.current.themes))
            and self.show_theme_info(an.current.themes[r]))
        # a click on the artist in any list: every chart of that artist (Explorar)
        for tbl, col in ((an.table, 5), (self.videos.table, 1), (self.lyricspage.table, 1), (s.uncharted.table, 2)):
            tbl.cellClicked.connect(lambda r, c, tbl=tbl, col=col: c == col and over_text(tbl, tbl.model().index(r, c))
                                    and self._artist_cell(tbl, r, c))  # only on the name itself

    def _card_off(self, page, many: bool) -> None:
        page.card_box.hide()
        if many:  # several songs: the tab's summary text
            page.details.show()

    def _search_card(self) -> None:
        if self.stack.currentWidget() is not self.search:
            return  # filled while on another tab: its card waits (opened when the tab is shown)
        rows = {i.row() for i in self.search.table.selectedIndexes()}
        if len(rows) == 1 and (r := rows.pop()) < len(self.search.results):
            self.show_result_info(self.search.results[r])
            self.search.show_alts(self.search.results[r])
        else:
            self._card_off(self.search, len(rows) > 1)
            self.search.show_alts(None)

    def _import_card(self) -> None:
        if self.stack.currentWidget() is not self.importer:
            return  # a playlist read while on another tab: never puts its card in that tab
        it = self.importer.selected()
        if it is not None:
            self.show_import_info(it)
        else:
            self._card_off(self.importer, False)

    def _library_card(self, page, songs: list) -> None:
        songs = [x for x in songs if x]
        if len(songs) == 1:
            self.show_library_info(songs[0])
        else:
            self._card_off(page, len(songs) > 1)

    def _artist_cell(self, tbl, row: int, col: int) -> None:
        it = tbl.item(row, col)
        a = it.text().split(",")[0].strip() if it else ""
        if a and a != "—":
            self.artist_charts(a)

    def _side_of(self, page):
        """The tab's own details panel, which the song card replaces while it is open."""
        if page is self.genpage:
            return None  # the Gerador's text and note drawing explain the song: they stay beside the card
        for name in ("right", "side", "details"):
            w = getattr(page, name, None)
            if isinstance(w, QWidget) and w.isVisible():
                return w
        return None

    def _restore_side(self) -> None:
        page = self.stack.currentWidget()
        if hasattr(page, "fit_to_card"):
            page.fit_to_card(None)  # no card: the boxes take the tab's height again
        if self._hidden_side is not None:
            self._hidden_side.show()
            self._hidden_side = None

    def _warm_preview(self, info: dict, actions: list) -> None:
        """A song not in the library, with "Ouvir prévia": its 30 s preview link is looked up now, so the click
        plays at once (only title and artist go to Deezer, as when clicking; library songs are never sent)."""
        name, artist = info.get("name", ""), info.get("artist", "")
        if self.quiet or not name or not any(str(a[0]).startswith("Ouvir prévia") for a in actions):
            return
        if self._library_copy(name, artist):
            return

        def work():
            try:
                find_preview(name, artist)  # fills the 20-minute cache
            except Exception:  # noqa: BLE001 (the click looks it up again)
                pass

        threading.Thread(target=work, daemon=True).start()

    def _align_panel(self) -> None:
        """The window's card starts on the line of the tab's list (its table), like every box beside it."""
        page = self.stack.currentWidget()
        own = page.card_anchor() if hasattr(page, "card_anchor") else None  # a tab that says where the card starts
        anchor = own if own is not None and own.isVisible() else next(
            (w for w in (getattr(page, n, None) for n in ("table", "grid", "list")) if isinstance(w, QWidget) and w.isVisible()),
            None)
        if anchor is not None and self.song_panel.isVisible():
            from PySide6.QtCore import QPoint

            self.song_panel.align_to(anchor.mapTo(self, QPoint(0, 0)).y() - self.song_panel.mapTo(self, QPoint(0, 0)).y())
            if hasattr(page, "fit_to_card"):  # the tab's boxes end where the card ends (measured once it is laid out)
                card = self.song_panel.card

                def fit():
                    if card.isVisible() and self.stack.currentWidget() is page:
                        page.fit_to_card(card.mapTo(self, QPoint(0, card.height())).y())
                QTimer.singleShot(60, fit)

    def _open_card(self, info: dict, actions: list, art_url: str = ""):
        from ..providers.preview import hd_cover
        from .song_card import CARD_COVER, CARD_W

        art_url = hd_cover(art_url)  # Deezer's 1000×1000 instead of the 250×250 thumbnail
        """Shows the card in the current tab's side panel; only a tab without one uses the window's panel."""
        page = self.stack.currentWidget()
        own = getattr(page, "card", None) if page is not self.library else None
        panel = self.song_panel
        card = own or panel.card
        try:
            card.fav_toggled.disconnect()
        except (RuntimeError, TypeError):
            pass
        self._warm_preview(info, actions)
        # one card everywhere: the Biblioteca's sizes and places, only the buttons change
        card.cover_cap, card.width_cap = CARD_COVER, CARD_W
        if own is None:
            panel.setFixedWidth(card.width_cap + 18)
        if info.get("fav") is None and info.get("name"):  # a song not installed: the heart keeps it in a list
            info["fav"] = self.is_wished(info["name"], info.get("artist", ""))
            card.fav_toggled.connect(lambda on, i=dict(info), u=art_url: self.set_wished(
                i["name"], i.get("artist", ""), on, u, i.get("album_name") or ""))
        if not art_url and not info.get("cover_path") and info.get("name"):  # no cover anywhere: a drawn one
            from .song_cell import stand_in_cover

            art_url = stand_in_cover(info["name"])
        card._want_url = art_url if art_url and not info.get("cover_path") else ""  # late covers of other songs: ignored
        card.show_info(info, actions, self.card_art.get(art_url) if art_url else None)
        card.set_playing(bool(self.playing_key) and bool(self.player.players)
                         and play_key(info.get("name", ""), info.get("artist", "")) == self.playing_key)
        if art_url and not info.get("cover_path"):
            self.card_art.attach(card, art_url)  # shows it as soon as it arrives
        self.last_card = info
        if own is not None:
            page.details.hide()
            page.card_box.show()
            right = getattr(page, "right", None)
            if right is not None and not right.isVisible():
                right.show()
            return card
        side = self._side_of(page)  # a tab without a details panel of its own
        if side is not None:
            side.hide()
            self._hidden_side = side
        panel.show()
        QTimer.singleShot(0, self._align_panel)
        QTimer.singleShot(120, self._align_panel)  # again once the narrower page has laid itself out
        return card

    def show_library_info(self, s: dict, reinstall: bool = False) -> None:
        """reinstall: opened from a list outside the Biblioteca (playlist, Explorar), so the card also offers
        "Reinstalar na biblioteca" with the choice of chart."""
        if self.stack.currentWidget() is self.library:
            self.library.open_card(s)  # the Biblioteca's own side panel is this card
            return
        import datetime

        from .song_card import info_from_song

        ts = s.get("_added")
        if not ts:
            try:
                st = os.stat(s["folder"])
                ts = getattr(st, "st_birthtime", st.st_ctime)
            except (OSError, KeyError):
                ts = 0
        info = info_from_song(s, datetime.datetime.fromtimestamp(ts).strftime("%d/%m/%Y") if ts else "")
        info["fav"] = s.get("folder_name") in self.library.model.favorites
        info["_folder_name"] = s.get("folder_name", "")  # the player's heart finds this card by it
        acts = self.library.card_actions(s)  # same actions as the Biblioteca panel
        if reinstall:
            acts = [("Reinstalar na biblioteca", "download", lambda: self.reinstall_choose(s), "primary")] + acts
        card = self._open_card(info, acts)
        card.fav_toggled.connect(lambda on, f=s.get("folder_name", ""): self._fav_from_card(f, on))

    def reinstall_choose(self, s: dict) -> None:
        """A song already in the library: looks up its charts (only title and artist are sent) and lets the
        user pick one, installed in a new folder (the current one is never changed or renamed)."""
        name, artist = s.get("name") or s.get("folder_name", ""), s.get("artist", "")

        def work(job):
            job.step.emit(("stage", f"Procurando charts de {name}…"))
            return self.finder().find(parse_track(name, [artist] if artist else []), job.cancelled).candidates

        def done(cands):
            if not cands:
                self.toast.show_message(tr('Nenhuma chart encontrada para {0}.').format(name))
                return
            labels = [f"{c.artist} - {c.name}" + (f" · charter: {c.charter}" if c.charter else "")
                      + f" · {c.provider}" + (f" · {c.confidence}%" if getattr(c, "confidence", 0) else "")
                      for c in cands]
            from PySide6.QtWidgets import QInputDialog

            pick, ok = QInputDialog.getItem(self, tr("Reinstalar na biblioteca"),
                                            tr("Qual chart instalar? Ela vai para uma pasta nova; a atual não muda."),
                                            labels, 0, False)
            if ok and pick in labels:
                self.install_result(cands[labels.index(pick)])

        self.start_job(f"Procurando charts de {name}…", work, 0, None, done)

    def delete_chart(self, s: dict) -> None:
        """Excluir chart: deletes the song's folder for good, only after one confirmation and only inside the
        library folder."""
        from ..core.paths import ensure_inside

        folder = Path(s.get("folder", ""))
        name = s.get("folder_name") or folder.name
        try:
            if not self.root or not folder.is_dir():
                raise ValueError("A pasta não existe mais.")
            target = ensure_inside(self.root, folder)  # never the library itself nor anything outside it
        except Exception as e:  # noqa: BLE001
            QMessageBox.warning(self, tr("Excluir chart"), tr_live(tr('Não dá para excluir esta pasta: {0}').format(e)))
            return
        if self.quiet:
            return
        first = QMessageBox(QMessageBox.Warning, "Excluir chart",
                            f"Excluir o chart “{name}”?\n\nA pasta inteira vai ser apagada do disco: chart, áudio, "
                            "vídeo e letra.\n\nIsto NÃO pode ser desfeito.", parent=self)
        go = first.addButton(tr("Sim, excluir"), QMessageBox.DestructiveRole)
        first.addButton(tr("Cancelar"), QMessageBox.RejectRole)
        first.exec()
        if first.clickedButton() is not go:
            return
        if self.settings.simulation:
            self.inform(tr("Excluir chart"), tr("Modo de simulação: nada foi apagado."))
            return
        cur = getattr(self.player, "current", None) or {}
        if cur.get("folder") and os.path.normcase(os.path.abspath(cur["folder"])) == \
                os.path.normcase(os.path.abspath(folder)):
            self.player.stop()  # the audio file would be in use
        err = None
        for _ in range(12):  # Windows frees a file only after the player is really gone: try again for ~3 s
            QApplication.processEvents()
            try:
                shutil.rmtree(target)
                err = None
                break
            except FileNotFoundError:
                err = None
                break
            except OSError as e:
                err = e
                time.sleep(0.25)
        if err is not None:
            QMessageBox.warning(self, tr("Excluir chart"), tr_live(tr('Não deu para apagar tudo: um arquivo da música ainda está aberto em outro programa. Feche-o e tente de novo.\n\n{0}').format(err)))
            self.start_scan()
            return
        self.tasks.add_history(f"Chart excluído: {name}", True, str(target))
        self.library.close_card()
        self.toast.show_message(tr('Chart “{0}” excluído.').format(name))
        self.start_scan()

    def _fav_from_card(self, folder: str, on: bool) -> None:
        m = self.library.model
        if (folder in m.favorites) != on:
            (m.favorites.add if on else m.favorites.discard)(folder)
            self._favorite(folder, on)
            self.library._apply()
        self._player_heart()  # the player's heart and the open card always agree

    def _library_copy(self, name: str, artist: str) -> dict | None:
        key = play_key(name, artist)
        return next((s for s in self._library_songs() if play_key(s.get("name", ""), s.get("artist", "")) == key), None)

    def show_result_info(self, r, exact: bool = False, extra: list | None = None) -> None:
        """exact: this very chart (an option of the import), even if the song is in the library."""
        local = self._library_copy(r.name, r.artist) if r.provider != "local" and not exact else None
        if r.provider == "local" or local:
            s = local or next((x for x in self._library_songs() if x["folder"] == r.local_folder), None)
            if s:
                return self.show_library_info(s, reinstall=True)
        ms = r.length_ms
        facts = [x for x in (r.album, r.year, f"charter: {r.charter}" if r.charter else "",
                             "com letra" if r.has_lyrics else "", "com vídeo" if r.has_video else "") if x]
        conf = getattr(r, "confidence", 0)
        info = {"name": r.name, "artist": r.artist, "album": " · ".join(facts), "album_name": r.album, "genre": r.genre, "added": "",
                "length": f"{ms // 60000}:{ms // 1000 % 60:02d}" if ms else "",
                "status": tr("Não instalada") + (tr(" · {0}% de confiança").format(conf) if conf else ""),
                "ok": True, "diffs": r.guitar, "cover_path": "", "fav": None, "problems": []}
        acts = [("Instalar na biblioteca", "download", lambda: self.install_result(r), "primary"),
                ("Ouvir prévia (30 s)", "play", lambda: self.preview_result(r), "")] + (extra or [])
        self._open_card(info, acts, r.art_url)

    def show_import_info(self, it) -> None:
        artist = it.query.artists[0] if it.query.artists else ""
        folder = it.library_folder or it.installed_folder  # "na biblioteca" / "instalada": that very folder
        local = next((s for s in self._library_songs() if folder and s.get("folder_name") == folder), None)             or self._library_copy(it.query.title, artist)
        if local:
            return self.show_library_info(local, reinstall=True)
        row = self.importer.items.index(it) if it in self.importer.items else -1
        find = [("Procurar charts desta música", "search",
                 lambda: self.import_find(rows=[row]), "")] if row >= 0 else []  # only this song
        from ..matching.finder import FOUND, REVIEW

        # a chart found for it (or the one chosen): its card. "Chart não encontrada": the song clicked itself, with
        # its own cover and artist, never the closest chart (another artist's song with the same name)
        best = it.chosen or (it.find.best if it.find and it.find.status in (FOUND, REVIEW) else None)
        if best:
            return self.show_result_info(best, extra=find)
        if row >= 0 and it.state == PENDING and not self.quiet and not self._job_thread:
            # not looked up yet: look for a chart (made by people) for this song now, then show it here
            self.import_find(rows=[row], after=lambda: self.importer.selected() is it and self.show_import_info(it))
        self.show_track_info({"title": it.query.title, "artist": artist, "cover": it.query.art_url,
                              "seconds": (it.query.duration_ms or 0) // 1000, "album": it.query.album}, find)

    def show_theme_info(self, t) -> None:
        name, artist = t.title or t.title_native, ", ".join(t.artists[:1])
        local = self._library_copy(name, artist)
        if local:
            return self.show_library_info(local)
        page = self.animepage
        row = next((r for r, x in enumerate(page.current.themes) if x is t), -1) if page.current else -1
        it = page.items[row] if 0 <= row < len(page.items) else None
        if it is not None and it.chosen:  # the search already found it: the card can install it
            # the card is the song clicked (its title, artist and anime, its cover), the chart found is its status
            r = it.chosen
            ms = r.length_ms
            conf = getattr(r, "confidence", 0)
            info = {"name": name, "artist": artist, "anime": t.anime, "album": t.label,
                    "album_link": False, "added": "", "length": f"{ms // 60000}:{ms // 1000 % 60:02d}" if ms else "",
                    "status": tr("Chart encontrada") + (tr(" · {0}% de confiança").format(conf) if conf else ""),
                    "ok": True, "diffs": r.guitar, "cover_path": "", "fav": None, "problems": []}
            acts = [("Instalar na biblioteca", "download", lambda: self.install_result(r), "primary"),
                    ("Ouvir prévia (30 s)", "play", lambda: self.animepage.preview_requested.emit(name, artist), "")]
            if page.only_short(it):
                info["status"] = tr("Só existe a TV Size")
                acts.append(("Gerar a completa com IA", "sparkles", lambda: self.send_to_generator([(name, artist)]), ""))
            return self._open_card(info, acts, self.animepage.cover_of(t) or r.art_url)
        info = {"name": name, "artist": artist, "anime": t.anime, "album": t.label,
                "album_link": False,
                "length": "", "added": "", "status": "Sem chart na biblioteca", "ok": True, "diffs": None,
                "cover_path": "", "fav": None, "problems": []}
        acts = [("Ouvir prévia (30 s)", "play", lambda: self.animepage.preview_requested.emit(name, artist), "primary"),
                ("Procurar chart online", "search", lambda: self.find_one_online(name, artist), ""),
                ("Gerar com IA", "sparkles", lambda: self.send_to_generator([(name, artist)]), "")]
        self._open_card(info, acts, self.animepage.cover_of(t))  # the song's cover, once the list found it

    def show_track_info(self, t: dict, extra: list | None = None) -> None:
        name, artist = t.get("title", ""), t.get("artist", "")
        local = self._library_copy(name, artist)
        if local:
            return self.show_library_info(local)
        secs = int(t.get("seconds") or 0)
        info = {"name": name, "artist": artist, "album": t.get("album", ""),
                "length": f"{secs // 60}:{secs % 60:02d}" if secs else "", "added": "",
                "status": "Nenhuma fonte tem a chart", "ok": False, "diffs": None, "cover_path": "", "fav": None,
                "problems": []}
        acts = [("Ouvir prévia (30 s)", "play", lambda: self._preview_track(t), "primary"),
                ("Gerar com IA", "sparkles", lambda: self.send_to_generator([(name, artist)]), "")] + (extra or [])
        self._open_card(info, acts, t.get("cover", ""))

    def show_player_info(self) -> None:
        cur = getattr(self.player, "current", None) or {}
        if cur.get("folder") and cur.get("audio_files") is not None and "issues" in cur:
            self.go(self.library)  # a library song: its card in the Biblioteca's panel
            return self.library.open_card(cur)
        if cur:
            self.show_track_info({"title": cur.get("name", ""), "artist": cur.get("artist", ""),
                                  "cover": cur.get("cover", ""), "seconds": 0})

    def _favorite(self, folder: str, on: bool) -> None:
        favs = [f for f in self.settings.favorites if f != folder] + ([folder] if on else [])
        self.settings.favorites = favs
        self.settings.save()

    def play_from_library(self, song: dict) -> None:
        """A library song: previous/next/shuffle then walk the list as it is shown (filters and order)."""
        self.play_song(song)
        if self.player.players:
            self.player.set_queue(self.library.visible_songs(), song)

    def _busy(self, on: bool) -> None:
        """The turning-wheel cursor while the program prepares something the user asked for (a song loading, a
        preview being looked for), so a wait never looks like a freeze. Ends when it is ready, failed, or after 20 s."""
        if on == getattr(self, "_busy_on", False):
            if on:
                self._busy_timer.start(20000)
            return
        self._busy_on = on
        if on:
            QApplication.setOverrideCursor(Qt.BusyCursor)
            if not hasattr(self, "_busy_timer"):
                self._busy_timer = QTimer(self, singleShot=True)
                self._busy_timer.timeout.connect(lambda: self._busy(False))
            self._busy_timer.start(20000)
        else:
            QApplication.restoreOverrideCursor()
            if hasattr(self, "_busy_timer"):
                self._busy_timer.stop()

    def play_song(self, song: dict, key: str = "", queue: bool = False) -> None:
        if not queue and self.player.players and self.playing_key and self.playing_key == (
                key or play_key(song.get("name") or song.get("folder_name", ""), song.get("artist", ""))):
            self.player.stop()  # "Tocando agora" clicked: stop
            return
        if not queue:  # played from a card or another tab: previous/next/shuffle walk the library
            page = self.stack.currentWidget()  # Vídeos / Letras: the list on screen, in its order
            lst = list(getattr(page, "rows", None) or []) if page in (self.videos, self.lyricspage) else []
            if not any(s.get("folder") == song.get("folder") for s in lst):
                lst = self.library.visible_songs()
            if not any(s.get("folder") == song.get("folder") for s in lst):
                lst = list(self.library.model.songs)
            self.player.set_queue(lst, song)
        QApplication.setOverrideCursor(Qt.BusyCursor)  # the files are opened now: wheel at once
        try:
            err = self.player.play_song(song)
        finally:
            QApplication.restoreOverrideCursor()
        if not err:
            self.player.current = song
            self._busy(True)  # until the sound starts
        if err:
            self._busy(False)
            if not self.quiet:
                self.inform(tr("Ouvir"), err)
            if queue and len(self.player.queue) > 1 and not self.player.shuffle:  # no audio: skip it
                QTimer.singleShot(0, self.player.next_song)
            return
        cover = Path(song.get("folder", "")) / song["cover_file"] if song.get("cover_file") else None
        self._now_playing(key or play_key(song.get("name") or song.get("folder_name", ""), song.get("artist", "")),
                          cover_path=str(cover) if cover and cover.is_file() else "")

    def live_tasks(self) -> list[dict]:
        # What is really running now; maximum 0 when the task gives no total.
        out = []
        if self._job_thread and self._job_page is not None:
            bar = getattr(self._job_page, "bar", None)
            what = getattr(self, "_job_what", "") or "Tarefa"
            known = bar is not None and bar.maximum() > bar.minimum()
            timed = what.startswith("Gerando a chart") and bool(self._gen_left())  # it brings its own time left
            out.append({"key": "job", "what": what, "timed": timed, "value": bar.value() - bar.minimum() if known else 0,
                        "maximum": bar.maximum() - bar.minimum() if known else 0, "cancellable": True,
                        "note": " · ".join(x for x in (getattr(self, "_job_stage", ""),
                                                       (self._gen_left() or getattr(self, "_job_note", ""))
                                                       if what.startswith("Gerando a chart")
                                                       else "") if x)})
        for song in self._gen_waiting():  # the next songs of the AI list: each waits its turn and can be cancelled
            n, a = song
            out.append({"key": "queued-gen:" + "\x1f".join(song),
                        "what": tr("Aguardando a vez: {0}").format(tr("Gerar com IA") + ": " + (f"{a} - {n}" if a else n)),
                        "value": 0, "maximum": 0, "cancellable": True})
        for i, q in enumerate(self._job_queue):  # waiting their turn: shown as running, and can be cancelled too
            out.append({"key": f"queued:{i}", "what": f"Aguardando a vez: {q[0]}", "value": 0, "maximum": 0,
                        "cancellable": True})
        for pos, t in enumerate((t for t in out if t["key"].startswith("queued")), 2):  # the order they will run in
            t["note"] = str(pos)
        if self._thread:
            out.append({"key": "scan", "what": "Escaneando a biblioteca", "value": 0, "maximum": 0,
                        "cancellable": True})
        if self._search_thread:
            out.append({"key": "search", "what": "Pesquisando charts", "value": 0, "maximum": 0, "cancellable": True})
        for i, (_t, _j, what, _p) in enumerate(getattr(self, "_side", [])):
            out.append({"key": f"side:{i}", "what": what, "value": 0, "maximum": 0, "cancellable": True})
        if self._install_thread:
            r = getattr(self._install_worker, "r", None) or getattr(self._install_worker, "result", None)
            name = " — ".join(x for x in (getattr(r, "name", ""), getattr(r, "artist", "")) if x)
            out.append({"key": "install", "what": f"Baixando e instalando: {name}" if name else
                        "Baixando e instalando música", "value": 0, "maximum": 0,
                        "cancellable": True})
        return out

    def task_snapshot(self) -> list[tuple[str, int, int]]:
        return [(t["what"], t["value"], t["maximum"]) for t in self.live_tasks()]

    def _first_tour(self) -> None:
        # after the first steps of the Início (game and music folder): the tour comes once those are done
        if "PYTEST_CURRENT_TEST" in os.environ:
            return  # automated tests: nobody is there to read it
        if not self.quiet and self.isVisible() and not self.settings.tour_done and self.settings.setup_done \
                and QApplication.activeModalWidget() is None:
            self.start_tour()

    def start_tour(self) -> None:
        """The guided tour (shum/ui/tour.py): one short step per tab; seen or skipped, it does not open by itself
        again (Configurações › Ver o tutorial de novo)."""
        from .tour import Tour, program_steps

        old = getattr(self, "_tour", None)
        try:
            if old is not None and old.isVisible():
                return
        except RuntimeError:  # the last tour closed and was deleted (Pular/Concluir): start a new one
            pass
        # a song playing is paused (the tutorial covers the player: its pause button cannot be clicked meanwhile)
        if self.player.players:
            from PySide6.QtMultimedia import QMediaPlayer

            if self.player.players[0].playbackState() == QMediaPlayer.PlayingState:
                self.player.toggle()
        self._tour = Tour(self, program_steps(self))
        self._tour.language_chosen.connect(lambda lang: self.set_language_choice(lang, tour=True))

        def done():
            if not self.settings.tour_done:
                self.settings.tour_done = True
                self.settings.save()

        self._tour.finished.connect(done)
        self._tour.start()

    def _attach_countdowns(self) -> None:
        """Every tab with a progress bar and Cancelar: the time left, counting down, right before Cancelar."""
        from PySide6.QtWidgets import QLayout

        from .tasks_page import EtaLabel

        pages = [self.stack.widget(i) for i in range(self.stack.count())]
        pages += [p for p in (getattr(self.genpage, "parts", None),) if p is not None]
        for page in pages:
            btn, bar = getattr(page, "cancel_btn", None), getattr(page, "bar", None)
            if page is self.tasks or btn is None or bar is None or btn.parentWidget() is None:
                continue
            lay = next((l for l in btn.parentWidget().findChildren(QLayout) if l.indexOf(btn) >= 0), None)
            if lay is None:
                continue
            page.eta = EtaLabel(page)
            lay.insertWidget(lay.indexOf(btn), page.eta)

    def _attach_banners(self) -> None:
        """Each tab gets a big "working…" ring under its title (BusyBanner), shown while that tab is busy."""
        from .theme import color
        from .widgets import BusyBanner

        self._banners = {}
        for i in range(self.stack.count()):
            w = self.stack.widget(i)
            lay = w.layout()
            if isinstance(lay, QHBoxLayout) and lay.count() and lay.itemAt(0).widget() is not None \
                    and lay.itemAt(0).widget().layout() is not None:
                lay = lay.itemAt(0).widget().layout()  # a page with a side panel: the banner goes over its body,
                # not beside it (beside, it squeezed the whole page while a video downloaded)
            if lay is None or not hasattr(lay, "insertWidget"):
                continue
            at = next((k + 1 for k in range(lay.count()) if isinstance(lay.itemAt(k).widget(), QLabel)
                       and lay.itemAt(k).widget().objectName() == "PageTitle"), 0)
            self._banners[w] = b = BusyBanner(color(self.settings.theme, "accent"))
            lay.insertWidget(at, b)
            if at:
                self._fold_help(lay.itemAt(at - 1).widget(), lay, w)

    SHORT_HELP = {  # the tab's how-to, short and always shown (no arrow to open it)
        "LyricsPage": "Baixa a letra para ela aparecer no jogo durante a música. Só entra quando combina com a música.",
        "TasksPage": "Uma tarefa por vez; ela continua enquanto você navega pelo programa.",
        "ExportPage": "Copia só o que é novo ou mudou. Nada é apagado no destino e as pontuações do jogo não são tocadas.",
        "ToolsPage": "Programas gratuitos que algumas funções usam. O que faltar é baixado do site oficial e instalado "
                     "com um clique, só para o SwitchWave.",
        "HistoryPage": "Tudo o que o programa mudou nas suas músicas. Clique numa linha para ver os arquivos.",
    }

    def _fold_help(self, title, lay, page=None) -> None:
        """The tab's how-to text (the grey line under its title): short and shown as it is, no arrow. In Modo
        Anime it goes inside the search field instead."""
        note = next((lay.itemAt(k).widget() for k in range(lay.count())
                     if isinstance(lay.itemAt(k).widget(), QLabel) and lay.itemAt(k).widget().objectName() == "Muted"
                     and not lay.itemAt(k).widget().property("keep_open")
                     and lay.itemAt(k).widget().text().strip()), None)
        if note is None or lay.indexOf(note) > lay.indexOf(title) + 3:  # only the line right under the title
            return
        if page is getattr(self, "animepage", None):
            note.hide()
            page.query.setPlaceholderText(tr("Digite o anime e escolha uma temporada (romaji, inglês, japonês…)"))
            return
        short = self.SHORT_HELP.get(type(page).__name__)
        if short:
            note.setText(tr(short))

    def _page_busy_text(self, w) -> str:
        if w is self.search and getattr(w, "_busy", False):
            return tr("Pesquisando charts")
        busy = getattr(w, "busy", "")
        busy = busy if isinstance(busy, str) else ("Trabalhando" if busy else "")
        bar = getattr(w, "bar", None)
        if busy and bar is not None and bar.maximum() > 0:
            busy = f"{busy.strip().rstrip(':…')} ({bar.value()} de {bar.maximum()})"
        prep = getattr(self, "_prep", None)
        if busy and w is getattr(self, "genpage", None) and prep:  # the card being prepared: step and time left
            t0, est, what = prep
            left = est - (time.monotonic() - t0)
            m, sec = divmod(int(max(0, left)), 60)
            return f"{what.rstrip('…')} (só na primeira vez) · Tempo estimado: " + (
                f"faltam {m} min {sec:02d} s" if left >= 15 else tr("quase pronto"))
        if busy and w is getattr(self, "genpage", None) and self._gen_left():  # the countdown, under the ring
            busy = f"{tr(busy.strip()).rstrip('…')} · {self._gen_left()}"
        return busy

    def _tick_tasks(self) -> None:
        if getattr(self, "_tour_bar", False):
            return  # the tutorial is showing an example of the footer bar: left as it is
        self._quick_bar()
        self._gen_marks()
        w = self.stack.currentWidget()
        own = w is self.toolspage or w is self.tasks  # (the Central itself: not twice; every other page shows it)
        if w in getattr(self, "_banners", {}):
            self._banners[w].set_running("")  # no turning ring under the title: the Central's bar below says it
        live = self.live_tasks()
        snap = (repr(live), len(self.tasks.history), own, w, int(time.monotonic()))  # each second: the time left
        if snap == getattr(self, "_last_tasks", None) and not self.tasks.isVisible():
            return  # nothing changed: repainting styles every 0.3 s slowed the whole window
        self._last_tasks = snap
        self.taskbar.show_tasks(live)
        lyrics_only = getattr(self, "_silent_job", False) and all(t["key"] == "job" for t in live)
        self.taskbar.setVisible(bool(live) and not own and not lyrics_only)  # the Central's bar, below; never twice
        self.taskbar.set_can_clear(bool(self.tasks.history))
        self.tasks.show_live(live)

    def _quick_bar(self) -> None:
        """A task shows first as the small turning ring in the corner; the whole bar opens only when it runs
        2 seconds or more (a search: half a second, there is nothing else to look at meanwhile). Minimized by the
        person: it stays so until they open it again."""
        tasks = self.live_tasks()
        live = bool(tasks)
        wait = 0.5 if any(str(t.get("what", "")).startswith("Procurando") for t in tasks) else 2.0
        bar = self.taskbar
        if not live:
            if getattr(self, "_auto_min", False) and bar.minimized:
                bar.set_minimized(False)  # the next task starts the same way
            self._live_since, self._auto_min = None, False
            return
        now = time.monotonic()
        if getattr(self, "_live_since", None) is None:
            self._live_since = now
            if not bar.minimized:
                bar.set_minimized(True)
                self._auto_min = True
                QTimer.singleShot(int(wait * 1000) + 30, self._quick_bar)  # opens on time even when the task sends no news meanwhile
        elif getattr(self, "_auto_min", False) and now - self._live_since >= wait:
            bar.set_minimized(False)
            self._auto_min = False

    def _clear_done_tasks(self) -> None:
        self.tasks.history.clear()
        self.tasks._fill_history()
        self.taskbar.set_can_clear(False)

    def _gen_marks(self) -> None:
        """Each "Gerar" button of the list says what its song is doing: Gerando…, Na fila or Conferindo…"""
        states = {k: "Conferindo…" for k in getattr(self, "_gen_checking", ())}
        waiting = self._gen_waiting()
        states.update({k: "Na fila" for k in waiting})
        if self._job_thread and getattr(self, "_job_what", "").startswith("Gerando a chart"):
            rows = [self.genpage.pending.item(i).data(Qt.UserRole) for i in range(self.genpage.pending.count())]
            states.update({k: "Gerando…" for k in rows if k not in waiting})
        self.genpage.tracks.mark_busy(states)

    def _gen_waiting(self) -> list[tuple]:
        """(title, artist) of the AI list that come after the chart being made now."""
        if not (getattr(self, "_gen_chain", False) and self._job_thread
                and getattr(self, "_job_what", "").startswith("Gerando a chart")):
            return []
        from ..matching.normalize import match_key

        now = match_key(self.genpage._orig_title(getattr(self, "_chain_name", "")))
        rows = [self.genpage.pending.item(i).data(Qt.UserRole) for i in range(self.genpage.pending.count())]
        return [r for r in rows if match_key(r[0]) != now]

    def cancel_task(self, key: str) -> None:
        kind, _, i = key.partition(":")
        if kind == "queued-gen":
            self.genpage.drop_pending(tuple(i.split("\x1f")))
            if not self._gen_waiting():
                self._gen_chain = False  # nothing left after this one
            return
        if kind == "queued" and i.isdigit() and int(i) < len(self._job_queue):
            self._job_queue.pop(int(i))
            self.tasks.set_waiting([q[0] for q in self._job_queue])
            return
        if kind == "side" and i.isdigit() and int(i) < len(getattr(self, "_side", [])):
            self._side[int(i)][1].cancel()
            return
        {"job": self.cancel_job, "scan": self.cancel_scan, "install": self.cancel_install,
         "search": self.cancel_search}.get(kind, lambda: None)()

    def open_library_filter(self, code: str) -> None:
        if code == "VIDEO_GRANDE":  # Diagnóstico → big videos: straight to where they can be made smaller
            big = [s for s in self._library_songs() if any(i["code"] == "VIDEO_GRANDE" for i in s.get("issues") or ())]
            return self.bulk_compress(big)
        # the other problems that a tab solves: that tab, already filtered on them
        where = {"SEM_VIDEO": (self.videos, "none"), "SEM_LETRA": (self.lyricspage, "none"),
                 "DIFICULDADES_INCOMPLETAS": (self.genpage, "missing")}.get(code)
        if where is not None:
            page, show = where
            self.go(page)
            if hasattr(page, "search"):
                page.search.clear()
            page.filter.setCurrentIndex(max(0, page.filter.findData(show)))
            if page is self.genpage:
                page.tabs.setCurrentIndex(1)  # Completar dificuldades
            return
        self.library.show_filter(code)
        self.go(self.library)

    def bulk_compress(self, songs: list[dict]) -> None:
        """The big videos ticked in Vídeos e Compressão: the user picks the quality and clicks Comprimir."""
        self.go(self.videos)
        n = (self._fresh(self.videos) or self.videos.mark_folders)([s["folder"] for s in songs if s.get("video_file")], show="fix")
        if n:
            self.toast.show_message(tr('{0} vídeo{1} grande{2} selecionado{3}: escolha a qualidade e clique em “Converter marcadas”.').format(n, 's' if n != 1 else '', 's' if n != 1 else '', 's' if n != 1 else ''))
        else:
            self.toast.show_message(tr("Nenhum vídeo grande nesta pasta."))

    def reset_page(self, page) -> None:
        """Refresh: only the search boxes are emptied; the lists and results stay (the same in every page: Modo Anime
        used to lose its whole search, Importar playlist did not). What was typed is kept for "Voltar"."""
        from PySide6.QtWidgets import QLineEdit

        if page is self.settings_page:
            return  # its fields are settings, not searches
        texts = {le: le.text() for le in page.findChildren(QLineEdit)
                 if le.text() and not le.isReadOnly() and le.isVisibleTo(page)}
        for le in texts:
            le.clear()
        if texts:
            self._undo_reset = (page, texts)

    def _nav_reload(self, row: int) -> None:
        """A double click on an item of the side menu: that page starts over, with a ring beside its name."""
        from .widgets import spin_icon

        page = self.stack.widget(row)
        if page is None:
            return
        self.nav.setCurrentRow(row)
        spin_icon(self.nav.buttons[row], 700)
        self.reset_page(page)
        self._clear_page_view(page)

    def _clear_page_view(self, page) -> None:
        if page is self.library:
            self.library.close_card()
            self.library.show_filter("")
        for name in ("table", "grid"):
            view = getattr(page, name, None)
            if view is not None and hasattr(view, "clearSelection"):
                view.clearSelection()
                if hasattr(view, "scrollToTop"):
                    view.scrollToTop()
        if page is self.videos:
            self.videos.marked.clear()
        if getattr(page, "card_box", None) is not None:
            self._card_off(page, False)
        if self.song_panel.isVisible():
            self.song_panel.hide()
            self._restore_side()

    def refresh_page(self) -> None:
        """F5 / the round arrow: the page starts over (no selection, no filter, no open card) and the library is
        read again, so a song just downloaded or a video just converted shows its new state everywhere."""
        from .cover_view import BusyVeil

        if getattr(self, "_veil", None) is not None:
            return  # already reloading
        self._veil = BusyVeil(self)  # the window blurred with "Carregando…" for a moment
        page = self.stack.currentWidget()

        def work():  # after the veil is on screen and turning, not before it is drawn
            self.reset_page(page)
            self._clear_page_view(page)
            if self._thread is None and self.root:
                # in the background: the page does not wait; on Biblioteca it says what changed (the rescan button)
                self.start_scan(loud=page is self.library)

        QTimer.singleShot(60, work)
        self._veil_waits_scan = False
        QTimer.singleShot(500, self._lift_veil)

    def _lift_veil(self) -> None:
        """Takes the "Recarregando…" veil away once the library is read (at least half a second, so it is seen)."""
        veil = getattr(self, "_veil", None)
        if veil is None:
            return
        if self._thread is not None and getattr(self, "_veil_waits_scan", False):
            QTimer.singleShot(150, self._lift_veil)
            return
        self._veil = None
        veil.close()

    def start_scan(self, root: str = "", loud: bool = False) -> None:
        """Reads the library again in the background; only changed folders are parsed (about 0.2 s for 1,300
        songs). loud: asked with a button, so the result shows in a notice; automatic scans are silent."""
        root = root or self.root
        if not root or not Path(root).is_dir():
            QMessageBox.warning(self, tr("Biblioteca"), tr("Escolha uma pasta de biblioteca que exista."))
            return
        self._scan_loud = loud or getattr(self, "_scan_loud", False)
        if self._thread:
            self._scan_again = root  # asked while one runs: one more right after (a change is never missed)
            return
        self.dashboard.scanning(True)
        self.home.set_scanning(True)
        set_button_busy(self.library.rescan_btn, "Escaneando…")  # in the background: every other button still works
        self._thread = QThread(self)
        self._worker = ScanWorker(self.catalog, root, self.settings.large_video_mb)
        self._worker.moveToThread(self._thread)
        self._thread.started.connect(self._worker.run)
        self._worker.progress.connect(self.dashboard.scan_progress)
        self._worker.done.connect(self._scan_done)
        self._worker.failed.connect(self._scan_failed)
        self._thread.start()

    def cancel_scan(self) -> None:
        if self._worker:
            self._worker.cancel()

    def _finish_thread(self) -> None:
        if self._thread:
            self._thread.quit()
            self._thread.wait()
        self._thread = self._worker = None
        self.dashboard.scanning(False)
        self.home.set_scanning(False)
        set_button_busy(self.library.rescan_btn)

    def _scan_done(self, info: dict) -> None:
        self._finish_thread()
        self.refresh()
        self._fill_missing_covers()
        self._after_library_changed()
        after, self._after_scan = getattr(self, "_after_scan", None), None
        if after:
            after()
        if getattr(self, "_scan_loud", False):
            n = len(self.library.model.songs)
            self.toast.show_message(tr('Biblioteca reescaneada: {0} música{1} encontrada{2}.').format(n, 's' if n != 1 else '', 's' if n != 1 else ''))
        self._scan_loud = False
        again, self._scan_again = getattr(self, "_scan_again", None), None
        if again:
            self.start_scan(again)

    def _fill_missing_covers(self) -> None:
        """Never a song without a cover: after each reading of the library, the songs with no album picture get
        one from Deezer/iTunes (only title and artist are sent), written as album.jpg through the Journal (undo
        in Histórico). Each song is tried once per session; the library is read again when any was added."""
        from ..generate.chartgen import cover_bytes, image_ext

        root = self.root
        if self.quiet or not root or self.settings.simulation or self._card:  # the card: only what the user asks for
            return
        tried = self.__dict__.setdefault("_cover_tried", set())
        todo = [dict(s) for s in self._library_songs() if not s.get("cover_file") and s.get("folder")
                and s["folder"] not in tried and (s.get("name") or s.get("folder_name"))][:200]
        for s in todo:  # a renamed or AI-generated song: looked up by its real names
            ini = s.get("ini_values") or {}
            if ini.get("shum_source_title"):
                s["name"], s["artist"] = ini["shum_source_title"], ini.get("shum_source_artist", s.get("artist", ""))
        if not todo or getattr(self, "_cover_thread", None):
            return
        tried.update(s["folder"] for s in todo)
        journal = self.journal

        def run():
            batch, added = None, 0
            for s in todo:
                data = cover_bytes("", s.get("name") or s.get("folder_name", ""), s.get("artist", ""))
                ext = image_ext(data)
                target = Path(s["folder"]) / f"album{ext}"
                if not ext or target.exists():
                    continue
                try:
                    batch = batch or journal.new_batch("Capas que faltavam", root)
                    journal.write(root, target, data, batch, f"Capa de {s.get('name') or s.get('folder_name')}",
                                  None, validate=lambda d: None if image_ext(d) else (_ for _ in ()).throw(
                                      ValueError("não é imagem")))
                    added += 1
                except Exception:  # noqa: BLE001 - that song stays without; the others go on
                    continue
            self.relay.wrap(lambda _=None: self._covers_added(added))()

        import threading

        self._cover_thread = threading.Thread(target=run, daemon=True)
        self._cover_thread.start()

    def _covers_added(self, n: int) -> None:
        self._cover_thread = None
        if n:
            self.toast.show_message(tr('{0} capa{1} que faltava{2} na biblioteca foi encontrada e adicionada.').format(n, 's' if n != 1 else '', 'm' if n != 1 else ''))
            self.start_scan()

    def _after_library_changed(self) -> None:
        """Right after the library was read again: the open card shows the song's new state (installed: open the
        folder, add a video…) and a 30 s preview of a song that is now installed goes on as the whole song."""
        page = self.stack.currentWidget()
        if page is not None:
            try:
                if page is self.importer and self.importer.card_box.isVisible():
                    self._import_card()
                elif page is self.search and self.search.card_box.isVisible():
                    self._search_card()
                elif page is self.animepage and self.song_panel.isVisible():
                    an = self.animepage
                    r = an.table.currentRow()
                    if an.current and r in range(len(an.current.themes)):
                        self.show_theme_info(an.current.themes[r])
            except (RuntimeError, AttributeError):
                pass
        key = self.playing_key
        if key and self.player.players and not self.player.current.get("folder"):
            local = next((x for x in self._library_songs()
                          if play_key(x.get("name") or x.get("folder_name", ""), x.get("artist", "")) == key), None)
            if local:
                at = self.player.players[0].position()
                self.playing_key = ""  # (the same key would read as "stop")
                self.play_song(local)
                if self.player.players:
                    QTimer.singleShot(300, lambda: self.player._seek(at))

    def _greet(self, settings) -> None:
        """"Bem-vindo!" the very first time; afterwards a different light joke at every start."""
        from .greetings import greeting

        text = greeting(not settings.opened_before, settings.last_greeting, settings.greeting_gender)
        self.home.title.setText(text)
        if not settings.opened_before or text != settings.last_greeting:
            settings.opened_before, settings.last_greeting = True, text
            try:
                settings.save()
            except OSError:
                pass

    def startup_checks(self) -> None:
        """Right after the opening: the library is read again by itself (no button to press), a vanished folder
        asks for a new one, and a damaged data file that was set aside is told once."""
        QTimer.singleShot(8000, self.check_app_update)  # a new SwitchWave on GitHub (once a day, in the background)
        from ..core.dbopen import DAMAGED, RESTORED

        if DAMAGED and not self.quiet:
            back = "e a última cópia boa foi recuperada" if set(DAMAGED) <= set(RESTORED) else "e um novo foi criado"
            self.inform(tr("Dados do programa"), tr('Um arquivo de dados do programa estava danificado (por exemplo, por falha no disco). Ele foi guardado ao lado com “danificado” no nome {0}. Suas músicas e os backups não foram afetados.').format(back))
        self._watch_card()
        if self._card:
            return  # already being read
        lib = self.settings.library_path or self.root
        if lib and not Path(lib).is_dir() and Path(lib).parent.parent.name.lower() == "switch":
            self.settings.library_path = self._lib_seen = ""  # it was the card, chosen in an older version
            self.settings.save()
            self.refresh()
            lib = self.root
        if lib and not Path(lib).is_dir():
            if not self.quiet:
                QMessageBox.information(self, tr("Biblioteca não encontrada"),
                                        tr_live(tr('A pasta da biblioteca não foi encontrada:\n{0}\n\nEla pode ter sido movida, renomeada ou excluída. Escolha a pasta de novo.').format(lib)))
                self.choose_library()
            return
        if lib:
            self.start_scan()

    def _ai_history(self) -> None:
        """Gerar Chart › Histórico: the AI charts of the open library plus every one installed before in any other
        library or version (the program's own record of writes keeps them); only folders that still exist."""
        import datetime

        page = self.genpage
        have = {g["folder"] for g in page.generated}
        extra = []
        try:
            batches = self.journal.batches()
        except Exception:  # noqa: BLE001 - the record unreadable: the open library's list stays
            return
        for b in batches:
            d = b.description or ""
            if not d.startswith("Instalar") or not ("chartgen" in d.lower() or "ia chartgen" in d.lower()):
                continue
            ch = self.journal.changes(b.id)
            folder = os.path.dirname(ch[0]["file"]) if ch else ""
            if not folder or folder in have or not os.path.isdir(folder):
                continue
            have.add(folder)
            base = os.path.basename(folder)
            artist, _, title = base.partition(" - ")
            title = re.sub(r"\s*(IA Chartgen|\[chartgen\])(\s*\(\d+\))?\s*$", "", title or base, flags=re.I)
            extra.append({"folder": folder, "folder_name": base, "name": title, "artist": artist if title else "",
                          "generated_at": datetime.datetime.fromtimestamp(b.created).strftime("%Y-%m-%d %H:%M")})
        if extra:
            page.set_generated(sorted(page.generated + extra, key=lambda g: g.get("generated_at") or "",
                                      reverse=True))

    def _scan_failed(self, tb: str) -> None:
        self._finish_thread()
        log = app_data_dir() / "erros.log"
        with open(log, "a", encoding="utf-8") as f:
            f.write(tb + "\n")
        self.toast.show_message(tr("O reescaneamento deu erro. Nenhum arquivo foi alterado."))
        QMessageBox.critical(self, tr("Erro no escaneamento"),
                             tr_live(tr('O escaneamento falhou. Nenhum arquivo da biblioteca foi alterado.\nDetalhes em: {0}').format(log)))

    # ------------------------------------------------------------ SwitchWave's own updates (core/selfupdate.py)

    def check_app_update(self, manual: bool = False) -> None:
        """Configurações › Buscar atualizações (manual) or by itself once a day when it opens: the latest version on
        the GitHub page; a newer one is downloaded (checked) in the background and installed on a restart."""
        from ..core import selfupdate

        if self.quiet or self._app_update_busy:
            return
        if self._app_update_ready is not None:
            if manual:
                self._offer_app_restart()
            return
        if not manual:
            import datetime

            today = datetime.date.today().isoformat()
            if not self.settings.update_auto or self.settings.update_checked == today or \
                    not selfupdate.can_update_itself():
                return
            self.settings.update_checked = today
            self.settings.save()
        self._app_update_busy = True
        if manual:
            self.toast.show_message(tr("Procurando uma versão nova do SwitchWave…"))

        def work():
            try:
                info = selfupdate.check(__version__)
            except Exception as e:  # noqa: BLE001 (no internet, GitHub refused...)
                self.app_update.emit("error", str(e), manual)
                return
            if info is None:
                self.app_update.emit("newest", None, manual)
                return
            if not selfupdate.can_update_itself():
                self.app_update.emit("manual_only", info, manual)
                return
            self.app_update.emit("found", info, manual)
            try:
                staged = selfupdate.download(info)
            except Exception as e:  # noqa: BLE001
                self.app_update.emit("error", str(e), manual)
                return
            self.app_update.emit("ready", (info, str(staged)), manual)
        threading.Thread(target=work, daemon=True).start()

    def _app_update_step(self, what: str, data, manual: bool) -> None:
        from ..core import selfupdate

        if what in ("error", "newest", "manual_only", "ready"):
            self._app_update_busy = False
        if what == "error":
            if manual:
                QMessageBox.warning(self, tr("Atualização do SwitchWave"),
                                    tr("Não deu para buscar a atualização: {0}").format(data))
        elif what == "newest":
            if manual:
                self.inform(tr("Atualização do SwitchWave"),
                            tr("Você já tem a versão mais nova ({0}).").format(__version__))
        elif what == "manual_only":
            if manual:
                box = QMessageBox(self)
                box.setWindowTitle(tr("Atualização do SwitchWave"))
                box.setText(tr("Há uma versão nova: {0}. Aberto pelo código, o programa não se atualiza sozinho: "
                               "baixe a versão nova na página do GitHub.").format(data["version"]))
                go = box.addButton(tr("Abrir a página"), QMessageBox.AcceptRole)
                box.addButton(tr("Depois"), QMessageBox.RejectRole)
                box.exec()
                if box.clickedButton() is go:
                    from PySide6.QtCore import QUrl
                    from PySide6.QtGui import QDesktopServices

                    QDesktopServices.openUrl(QUrl(selfupdate.PAGE))
        elif what == "found":
            self.toast.show_message(tr("<b>Versão nova: {0}</b><br>Baixando em segundo plano; você pode continuar "
                                       "usando o programa.").format(data["version"]), 8)
        elif what == "ready":
            info, staged = data
            self._app_update_ready = (info["version"], staged)
            self._offer_app_restart()

    def _offer_app_restart(self) -> None:
        from ..core import selfupdate

        version, staged = self._app_update_ready
        box = QMessageBox(self)
        box.setIcon(QMessageBox.Information)
        box.setWindowTitle(tr("Atualização do SwitchWave"))
        box.setText(tr("A versão {0} foi baixada e conferida. O programa reinicia para terminar a atualização.")
                    .format(version))
        box.setInformativeText(tr("Suas músicas e configurações não mudam. Se escolher <b>Depois</b>, a atualização "
                                  "é feita quando você fechar o programa."))
        now = box.addButton(tr("Reiniciar agora"), QMessageBox.AcceptRole)
        box.addButton(tr("Depois"), QMessageBox.RejectRole)
        box.setDefaultButton(now)
        box.exec()
        if box.clickedButton() is now:
            if self._job or self._install_worker:
                self.toast.show_message(tr("Há uma tarefa em andamento: a atualização é feita quando ela terminar e "
                                           "você fechar o programa."), 8)
                return
            if selfupdate.apply(Path(staged), os.getpid(), restart=True, spawn=spawn_detached):
                self._app_update_ready = None
                self._outro_done = True  # no goodbye animation: it comes back at once
                self.close()

    def closeEvent(self, ev):
        if self._app_update_ready is not None and not self.quiet:  # "Depois": installed now, opened next time
            from ..core import selfupdate

            if selfupdate.apply(Path(self._app_update_ready[1]), os.getpid(), restart=False, spawn=spawn_detached):
                self._app_update_ready = None
        outro = None
        if not self.quiet and self.isVisible() and not getattr(self, "_outro_done", False):
            try:  # the window is pictured now; the animation plays once everything below has stopped
                from .intro import Outro

                outro = Outro(self.grab(), self.frameGeometry())
            except Exception:
                outro = None
        self._outro_done = True
        self.player.stop() if self.player.players else None
        if outro is not None:  # the animation first: stopping the rest below takes a moment, the window is gone
            self.hide()
            outro.play(sound=True)
        self._stop_children()  # chartgen, yt-dlp, ffmpeg… started by the program: they stop with it
        if self._worker:
            self._worker.cancel()
            self._finish_thread()
        if self._install_worker:
            self._install_worker.cancel()
            self._stop_install_thread()
            remove_work_dir(self._work_dir)
        if self._search_thread:  # every source gives up within its timeout
            self._search_thread.quit()
            self._search_thread.wait()
        if self._job:
            self._job.cancel()
            self._stop_job()
        self.webcache.close()
        self.catalog.close()
        self.journal.close()
        super().closeEvent(ev)

    def _stop_children(self) -> None:
        """Every program this one started (chartgen generating, downloads, conversions) is stopped with it, and
        theirs too; only processes whose parent is this program are touched."""
        if self.quiet or sys.platform != "win32":
            return
        import subprocess

        try:
            r = subprocess.run(["powershell", "-NoProfile", "-Command",
                                f"(Get-CimInstance Win32_Process -Filter 'ParentProcessId={os.getpid()}').ProcessId"],
                               capture_output=True, text=True, timeout=8, creationflags=0x08000000)
            keep = {str(p) for p in SPARED}  # the new copy of a restart: it must outlive this one
            for pid in (r.stdout or "").split():
                if pid.isdigit() and pid not in keep:
                    subprocess.run(["taskkill", "/T", "/F", "/PID", pid], capture_output=True, timeout=8,
                                   creationflags=0x08000000)
        except (OSError, subprocess.SubprocessError):
            pass


def add_shadows(root) -> int:
    """A soft shadow behind the main buttons and the quick cards, so they stand out from the page.
    One effect per widget is costly, so never inside lists/tables (song rows) and only on these."""
    from PySide6.QtWidgets import QAbstractItemView, QAbstractScrollArea, QGraphicsDropShadowEffect, QPushButton
    from .home_page import QuickCard

    screen = QApplication.primaryScreen()
    if screen is not None and screen.devicePixelRatio() < 1:  # screens made smaller (Tamanho das telas): Qt draws
        return 0  # the shadow a pixel off, a dark notch at the corner of every button (and it costs time)
    n = 0
    for w in root.findChildren(QPushButton) + root.findChildren(QuickCard):
        if not (w.objectName() == "Primary" or isinstance(w, QuickCard)) or w.graphicsEffect() is not None:
            continue
        p = w.parentWidget()
        while p is not None and not isinstance(p, QAbstractItemView):
            p = p.parentWidget()
        if p is not None:
            continue
        fx = QGraphicsDropShadowEffect(w)
        fx.setBlurRadius(18 if isinstance(w, QuickCard) else 14)
        fx.setOffset(0, 3)
        fx.setColor(QColor(0, 0, 0, 110))
        w.setGraphicsEffect(fx)
        n += 1
    return n


from PySide6.QtWidgets import QProxyStyle, QStyle


class _FastTips(QProxyStyle):
    """Fusion, with the mouse tips showing almost at once (Qt waits ~0.7 s)."""

    def styleHint(self, hint, option=None, widget=None, data=None):
        if hint == QStyle.SH_ToolTip_WakeUpDelay:
            return 60
        if hint == QStyle.SH_ToolTip_FallAsleepDelay:
            return 2000
        return super().styleHint(hint, option, widget, data)


def apply_look(app: QApplication, theme: str) -> None:
    # Fusion + palette + style sheet: the same look on Windows 10 and 11, whatever the system theme.
    from PySide6.QtGui import QFont

    if not isinstance(app.style(), _FastTips):  # re-setting it restyles every widget again
        app.setStyle(_FastTips("Fusion"))
    from . import song_card

    song_card.use_theme(theme)  # the card's own colours (dark text on light surfaces in the light theme)
    app.setProperty("sw_theme", theme)  # (drawn pieces that follow the theme: the titles' line over a scroll bar)
    c = palette(theme)
    pal = QPalette()
    for role, key in ((QPalette.Window, "bg"), (QPalette.Base, "surface"), (QPalette.AlternateBase, "surface2"),
                      (QPalette.Button, "surface2"), (QPalette.ToolTipBase, "surface2"), (QPalette.Text, "text"),
                      (QPalette.WindowText, "text"), (QPalette.ButtonText, "text"), (QPalette.ToolTipText, "text"),
                      (QPalette.PlaceholderText, "disabled"), (QPalette.Highlight, "primary2"),
                      (QPalette.Link, "violet")):
        pal.setColor(role, QColor(c[key]))
    pal.setColor(QPalette.HighlightedText, QColor("#FFFFFF"))
    for role in (QPalette.Text, QPalette.WindowText, QPalette.ButtonText):
        pal.setColor(QPalette.Disabled, role, QColor(c["disabled"]))
    app.setPalette(pal)
    f = QFont(load_fonts())
    f.setPixelSize(14)
    if app.font() != f:
        app.setFont(f)
    css = stylesheet(theme)
    if app.styleSheet() != css:  # same look again: skip restyling every widget
        app.setStyleSheet(css)
    if not hasattr(app, "_hand"):
        from .widgets import HandCursor

        app._hand = HandCursor(app)  # pointing hand over anything clickable
        app.installEventFilter(app._hand)


def _windows_frame(win: QMainWindow, theme: str) -> None:
    # Dark title bar in the sidebar colour (Windows 10 2004+ / 11); ignored elsewhere.
    if os.name != "nt":
        return
    try:
        import ctypes

        hwnd = int(win.winId())
        dwm = ctypes.windll.dwmapi
        on = ctypes.c_int(0 if theme == "light" else 1)
        dwm.DwmSetWindowAttribute(hwnd, 20, ctypes.byref(on), ctypes.sizeof(on))  # immersive dark mode
        rgb = palette(theme)["sidebar"].lstrip("#")
        colorref = ctypes.c_int(int(rgb[4:6] + rgb[2:4] + rgb[0:2], 16))  # 0x00BBGGRR
        dwm.DwmSetWindowAttribute(hwnd, 35, ctypes.byref(colorref), ctypes.sizeof(colorref))  # caption (Win 11)
    except Exception:  # purely cosmetic
        pass


def _show_painted(win: QWidget, intro=None) -> None:
    """Shows the window only once its first screen is drawn: Windows fills a new window with white until then, a
    bright flash of almost a second. Meanwhile it is open but cloaked (kept off the screen by Windows itself)."""
    def cloak(on: bool) -> None:
        if os.name == "nt":
            try:
                import ctypes

                flag = ctypes.c_int(on)
                ctypes.windll.dwmapi.DwmSetWindowAttribute(ctypes.c_void_p(int(win.winId())), 13, ctypes.byref(flag), 4)
            except Exception:  # purely cosmetic
                pass

    from PySide6.QtCore import QEventLoop

    cloak(True)
    try:
        win.show()
        end = time.monotonic() + 3  # never kept hidden for longer, whatever happens
        while not win.windowHandle().isExposed() and time.monotonic() < end:
            QApplication.processEvents(QEventLoop.ExcludeUserInputEvents, 20)
        win.repaint()
    finally:
        if intro:
            intro.close()  # before the window appears: never the logo over the dark window
        cloak(False)


RUNNING_SCALE = [0]  # the Tamanho das telas choice this copy was started with (0 = automatic)


def _apply_scale() -> None:
    """Before the window exists: the chosen size of every screen (Qt can only take it at start). A restart's new copy
    reads it again, so the old copy's value is dropped first."""
    if os.environ.pop("SHUM_OWN_SCALE", None):
        os.environ.pop("QT_SCALE_FACTOR", None)
    from ..core.config import screen_fit_scale

    choice = Settings.load().ui_scale or 0
    pct = choice or screen_fit_scale()
    if pct != 100 and "QT_SCALE_FACTOR" not in os.environ and 50 <= pct <= 150:
        os.environ["QT_SCALE_FACTOR"] = str(pct / 100)
        os.environ["SHUM_OWN_SCALE"] = "1"
    RUNNING_SCALE[0] = choice


def run() -> int:
    from .design import asset
    from .taskbar import APP_ID, set_window_icon

    if os.name == "nt":  # own taskbar group and icon instead of Python's
        try:
            import ctypes

            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(APP_ID)
            # busy for over 5 s at the start: Windows would cover the see-through logo with its own opaque copy
            ctypes.windll.user32.DisableProcessWindowsGhosting()
        except Exception:
            pass
    if QApplication.instance() is None:
        _apply_scale()
    app = QApplication.instance() or QApplication(sys.argv)
    app.setApplicationName(APP_NAME)
    app.setWindowIcon(app_icon())
    _portuguese_buttons(app)
    from .widgets import ButtonRoom
    app._button_room = ButtonRoom(app)  # no button ever cuts its text (bold, checked, pressed)
    from .widgets import ShiftRangeCheck

    app._shift_check = ShiftRangeCheck(app)
    app.installEventFilter(app._shift_check)  # Shift + click ticks every checkbox in between, in every list
    from .widgets import FreeColumns

    app._free_columns = FreeColumns(app)
    app.installEventFilter(app._free_columns)  # every column of every list can be made wider or narrower
    server = _single_instance()
    if server is None:
        return 0  # SwitchWave is already open: its window came to the front
    app._sw_server = server  # closed by a restart (new theme), so the new copy does not see this one as "open"
    sys.setswitchinterval(0.0005)  # the window gets its turn 10x sooner while the library is read (it froze ~4 s)
    settings = Settings.load()
    apply_look(app, settings.theme)
    intro = None
    if settings.intro:
        from .intro import Intro

        intro = Intro()
        intro.play(sound=settings.intro_sound)
    win = MainWindow(settings)
    _windows_frame(win, settings.theme)
    set_window_icon(int(win.winId()), asset("img", "switchwave.ico"))
    _show_painted(win, intro)
    QTimer.singleShot(0, win.startup_checks)
    if os.environ.pop("SHUM_TOUR", None):  # the language was changed on the tour's first step: it starts again
        QTimer.singleShot(1500, win.start_tour)
    server.newConnection.connect(lambda: _bring_to_front(win, server))
    _hang_watch(app)
    _children_die_with_app()
    return app.exec()


def _portuguese_buttons(app) -> None:
    """Qt's own texts in the program's language: Sim/Não/Cancelar (or Sí/No/Cancelar) in the confirmation windows
    instead of Yes/No. English needs nothing."""
    from PySide6.QtCore import QLibraryInfo, QLocale, QTranslator

    lang = Settings.load().language or "pt"
    if lang == "en":
        return
    where = (QLocale(QLocale.Language.Spanish, QLocale.Country.Spain) if lang == "es"
             else QLocale(QLocale.Language.Portuguese, QLocale.Country.Brazil))
    qt_tr = QTranslator(app)
    if qt_tr.load(where, "qtbase", "_", QLibraryInfo.path(QLibraryInfo.LibraryPath.TranslationsPath)):
        app.installTranslator(qt_tr)


def _single_instance():
    """One SwitchWave at a time: two copies writing the same data files is how they get damaged. A second start
    only asks the open one to come to the front. Returns the listening server, or None when one is already open."""
    import getpass

    from PySide6.QtNetwork import QLocalServer, QLocalSocket

    name = f"SwitchWave-{getpass.getuser()}"
    probe = QLocalSocket()
    probe.connectToServer(name)
    if probe.waitForConnected(500):
        probe.write(b"show")
        probe.waitForBytesWritten(500)
        probe.disconnectFromServer()
        return None
    server = QLocalServer()
    server.setSocketOptions(QLocalServer.SocketOption.UserAccessOption)
    if not server.listen(name):
        QLocalServer.removeServer(name)  # a name left by a copy that was ended by force
        server.listen(name)
    return server


def _bring_to_front(win, server) -> None:
    sock = server.nextPendingConnection()
    if sock:
        sock.disconnectFromServer()
    if win.isMinimized():
        win.showNormal()
    win.show()
    win.raise_()
    win.activateWindow()


SPARED: set[int] = set()


def spawn_detached(args: list[str], cwd: str) -> bool:
    """Starts a program that outlives SwitchWave: the new copy of a restart (new theme). On Windows it leaves the
    job that closes SwitchWave's children with it (else the new copy died with the old one, and the theme never
    changed); chartgen, FFmpeg and yt-dlp still stay in that job."""
    import subprocess

    flags = 0
    if os.name == "nt":
        flags = 0x00000008 | 0x00000200  # DETACHED_PROCESS | CREATE_NEW_PROCESS_GROUP
    for extra in ((0x01000000,) if os.name == "nt" else ()) + (0,):  # CREATE_BREAKAWAY_FROM_JOB, then without
        try:
            p = subprocess.Popen(args, cwd=cwd, creationflags=flags | extra, close_fds=True,
                                 stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            SPARED.add(p.pid)  # closing this copy stops its children, never this one
            return True
        except OSError:
            continue
    return False


def _children_die_with_app() -> None:
    """Windows: every program SwitchWave starts (chartgen, FFmpeg, yt-dlp…) is closed by the system together with
    it, even when SwitchWave is ended by force; before, an AI generation could keep running alone for hours."""
    if os.name != "nt":
        return
    try:
        import ctypes
        from ctypes import wintypes

        class IoCounters(ctypes.Structure):
            _fields_ = [(n, ctypes.c_ulonglong) for n in ("r", "w", "o", "rb", "wb", "ob")]

        class Basic(ctypes.Structure):
            _fields_ = [("PerProcessUserTimeLimit", ctypes.c_int64), ("PerJobUserTimeLimit", ctypes.c_int64),
                        ("LimitFlags", wintypes.DWORD), ("MinimumWorkingSetSize", ctypes.c_size_t),
                        ("MaximumWorkingSetSize", ctypes.c_size_t), ("ActiveProcessLimit", wintypes.DWORD),
                        ("Affinity", ctypes.c_size_t), ("PriorityClass", wintypes.DWORD),
                        ("SchedulingClass", wintypes.DWORD)]

        class Extended(ctypes.Structure):
            _fields_ = [("Basic", Basic), ("Io", IoCounters), ("ProcessMemoryLimit", ctypes.c_size_t),
                        ("JobMemoryLimit", ctypes.c_size_t), ("PeakProcessMemoryUsed", ctypes.c_size_t),
                        ("PeakJobMemoryUsed", ctypes.c_size_t)]

        k32 = ctypes.WinDLL("kernel32", use_last_error=True)
        k32.CreateJobObjectW.restype = wintypes.HANDLE
        k32.GetCurrentProcess.restype = wintypes.HANDLE
        job = k32.CreateJobObjectW(None, None)
        info = Extended()
        info.Basic.LimitFlags = 0x2000 | 0x800  # KILL_ON_JOB_CLOSE | BREAKAWAY_OK (only the restart breaks away)
        if job and k32.SetInformationJobObject(wintypes.HANDLE(job), 9, ctypes.byref(info), ctypes.sizeof(info)) \
                and k32.AssignProcessToJobObject(wintypes.HANDLE(job), wintypes.HANDLE(k32.GetCurrentProcess())):
            QApplication.instance()._job_handle = job  # kept open while the app runs; closed by Windows at exit
    except Exception:  # noqa: BLE001 (older systems: the children are still closed on a normal exit)
        pass


def _hang_watch(app) -> None:
    """If the window stops answering for 15 s, where every part of the program was stuck is written to
    travamentos.log in the program's data folder (nothing is sent anywhere): the next freeze shows its cause."""
    import faulthandler
    import time

    from ..core.config import app_data_dir

    try:
        log = open(app_data_dir() / "travamentos.log", "a", encoding="utf-8")  # noqa: SIM115 (open while running)
    except OSError:
        return

    def beat():
        faulthandler.cancel_dump_traceback_later()
        log.write("")  # keeps the file handle alive with the app
        faulthandler.dump_traceback_later(15, repeat=False, file=log)

    log.write(f"\n=== aberto em {time.strftime('%d/%m/%Y %H:%M:%S')} (versão {__import__('shum').__version__}) ===\n")
    log.flush()
    app._hang_timer = QTimer(app)
    app._hang_timer.setInterval(3000)
    app._hang_timer.timeout.connect(beat)
    app._hang_timer.start()
    app.aboutToQuit.connect(faulthandler.cancel_dump_traceback_later)
    beat()
