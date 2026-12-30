"""'Central de tarefas': what is running now, the saved import queue (resumable after closing the app)
and the reports of automatic mode."""

from __future__ import annotations

from ..i18n import tr, tr_live

import html
import shutil
import time
from pathlib import Path

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QFrame, QHBoxLayout, QLabel, QListWidget, QListWidgetItem, QProgressBar, QPushButton, QScrollArea, QSplitter,
    QTabWidget, QTextBrowser, QVBoxLayout, QWidget,
)

from ..core.config import app_data_dir
from ..core.paths import format_size
from ..importers.batch import STATE_PT
from .design import icon_pixmap, tc
from .theme import color

# rough sizes used only for the warning before a big batch (real songs: 5–60 MB, videos 480p: 10–25 MB plus
# the 720p download used to sync it)
PER_SONG = 60 * 1024 * 1024
PER_VIDEO = 150 * 1024 * 1024


def reports_dir() -> Path:
    return app_data_dir() / "relatorios"


def save_report(text: str, prefix: str = "automatico") -> str:
    d = reports_dir()
    try:
        d.mkdir(parents=True, exist_ok=True)
        p = d / time.strftime(f"{prefix}-%Y%m%d-%H%M%S.txt")
        n = 2
        while p.exists():
            p = d / time.strftime(f"{prefix}-%Y%m%d-%H%M%S-{n}.txt")
            n += 1
        p.write_text(text, encoding="utf-8")
        return str(p)
    except OSError:
        return ""


def auto_space_note(songs: int, video: bool, temp_path: str = "") -> str:
    """How much temporary space a batch needs at most, and how much there is (§19)."""
    need = PER_SONG + (PER_VIDEO if video else 0)  # one song at a time: its files are removed after
    import tempfile
    where = temp_path if temp_path and Path(temp_path).is_dir() else tempfile.gettempdir()
    try:
        free = shutil.disk_usage(where).free
    except OSError:
        return tr("Espaço temporário: até {0} por vez.").format(format_size(need))
    txt = (tr("Espaço temporário: até {0} por vez (as músicas são processadas uma de cada vez); livre em {1}: {2}.").format(format_size(need), where, format_size(free)))
    if free < need * 2:
        txt += " ATENÇÃO: pouco espaço livre."
    return txt


KINDS = [  # (type label, colour token, Lucide icon, words that identify it in the task description)
    ("Download", "wave", "download", ("baix", "instal", "download", "pesquis", "lendo", "procur")),
    ("Conversão", "sakura", "square-play", ("convert", "compr", "vídeo", "video", "amostr", "export")),
    ("IA", "violet", "sparkles", ("ia", "chartgen", "gerand", "complet", "dificuldade")),
]


def task_kind(what: str) -> tuple[str, str, str]:
    w = what.lower()
    for label, tok, ic, words in KINDS:
        if any(k in w.split() if len(k) <= 2 else k in w for k in words):
            return label, tok, ic
    return "Tarefa", "primary2", "activity"


# a first guess (seconds) for a task never seen before; after that the program uses how long it really took
FIRST_GUESS = {"Download": 30, "Conversão": 90, "IA": 300, "Tarefa": 15}
QUICK = ("procur", "pesquis", "conferindo", "lendo", "abrindo", "montando", "busc", "charts", "letra")  # a few seconds


def first_guess(what: str) -> float:
    return 5.0 if task_family(what).startswith(QUICK) else FIRST_GUESS.get(task_kind(what)[0], 15)


def task_family(what: str) -> str:
    """The kind of task, without the song's name and counts: "Baixando e instalando: X" → "baixando e instalando"."""
    import re

    w = re.sub(r"\(.*?\)|\d+", "", what.split(":")[0]).strip(" .…").lower()
    # the name of the anime or song is not the kind of task: with it, nothing learnt was ever used again
    w = re.sub(r"^(procurando (?:as músicas|as charts|outra chart|versões dubladas)|charts|conferindo o áudio) de\b.*$",
               r"\1", w)
    return w or "tarefa"


class TaskTimes:
    """How long each kind of task took on this PC (a running average), kept in task_times.json."""

    _data: dict[str, float] | None = None

    @classmethod
    def _path(cls):
        from ..core.config import app_data_dir

        return app_data_dir() / "task_times.json"

    @classmethod
    def get(cls, family: str) -> float:
        if cls._data is None:
            import json

            try:
                cls._data = {k: float(v) for k, v in json.loads(cls._path().read_text(encoding="utf-8")).items()}
            except (OSError, ValueError, AttributeError):
                cls._data = {}
        return cls._data.get(family, 0.0)

    @classmethod
    def add(cls, family: str, seconds: float) -> None:
        import json

        old = cls.get(family)
        cls._data[family] = old * 0.6 + seconds * 0.4 if old else seconds
        try:
            cls._path().write_text(json.dumps(cls._data, ensure_ascii=False), encoding="utf-8")
        except OSError:
            pass


class Clock:
    """The time left of one task, always going down: the real pace when the task tells how far it is, else how
    long the same kind of task took before on this PC (TaskTimes), else a first guess. A sooner end is followed at
    once; with a later one the same countdown runs slower. It never counts up. Used by the Central's rows and by each tab's progress line."""

    def __init__(self):
        self.started = time.monotonic()
        self.left: float | None = None  # what was said last, at self.seen
        self.seen = self.started
        self.what = ""
        self.count = 0  # how many items the task has, when it tells

    def restart(self, what: str) -> None:
        self.finished()
        self.started, self.left, self.what = time.monotonic(), None, what
        self.seen = self.started
        self.count = 0

    def finished(self) -> None:
        """The task ended: how long it took teaches the next countdown of its kind."""
        took = time.monotonic() - self.started
        if self.what and took > 0.2:  # the quick ones too: a search of 2 s was still announced as minutes
            family = task_family(self.what)
            if self.count > 1:
                TaskTimes.add(family + " (cada)", took / self.count)
            else:
                TaskTimes.add(family, took)
        self.what = ""

    def text(self, frac: float = 0.0, count: int = 0) -> str:
        """frac: how far it is (0: it does not tell); count: how many items it has."""
        self.count = max(self.count, count)
        now = time.monotonic()
        elapsed = now - self.started
        known, want = self._expected(), 0.0
        if frac >= 0.02 and elapsed > 3:
            # the real pace counts more the further it is: the quick items often come first, and a pace taken from
            # them alone promised a few seconds and then grew
            pace = elapsed / frac
            rest = 1 - frac
            if task_family(self.what).startswith("procurando"):
                rest **= 0.5  # the songs left for the end are the ones hard to find: each takes longer
            want = (pace * frac + known * (1 - frac) if self.count > 1 else pace) * rest
        else:
            want = max(0.0, known - elapsed)
        if self.left is None or want < self.left:
            self.left = want
        else:  # later than it was said: the countdown runs slower instead of going back up
            step = now - self.seen
            self.left = max(0.0, self.left - step * max(0.15, min(1.0, self.left / want if want else 1.0)))
        self.seen = now
        if self.left < 1:
            return tr("Tempo estimado: {0}").format(tr("terminando…"))
        m, s = divmod(int(self.left), 60)
        return tr("Tempo estimado: {0}").format(tr("faltam {0}").format(f"{m} min {s:02d} s" if m else f"{s} s"))

    def _expected(self) -> float:
        family = task_family(self.what)
        each = TaskTimes.get(family + " (cada)") if self.count > 1 else 0.0
        if not each and self.count > 1 and family.startswith("procurando"):
            each = 1.2  # songs looked for in the charts' site, the first time on this PC
        return each * self.count or TaskTimes.get(family) or first_guess(self.what)


class EtaLabel(QLabel):
    """A tab's countdown, beside its progress bar and before Cancelar: follows `page.busy` and `page.bar` once a
    second (a new task, a new clock), hidden while the tab is idle."""

    def __init__(self, page):
        super().__init__("")
        from PySide6.QtCore import QTimer

        self.setObjectName("Muted")
        self.page, self.clock = page, Clock()
        self.hide()
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.tick)
        self.timer.start(1000)

    def tick(self) -> None:
        busy = getattr(self.page, "busy", "")
        busy = busy if isinstance(busy, str) else ("Trabalhando" if busy else "")
        bar = getattr(self.page, "bar", None)
        if not busy or bar is None or not bar.isVisible():
            if self.clock.what:
                self.clock.finished()
            self.setVisible(False)
            return
        if busy != self.clock.what:
            self.clock.restart(busy)
        span = bar.maximum() - bar.minimum()
        frac = (bar.value() - bar.minimum()) / span if span > 0 else 0.0
        self.setText(self.clock.text(frac, max(0, span)))
        self.setVisible(True)


class TaskRow(QFrame):
    """One running task: type (icon + text, not colour alone), description, real progress, time left, cancel."""

    cancel = Signal(str)

    def __init__(self, theme: str, key: str):
        super().__init__()
        self.setObjectName("Card")
        self.theme, self.key = theme, key
        self.clock = Clock()
        self.icon = QLabel()
        self.icon.setFixedSize(38, 38)
        self.icon.setAlignment(Qt.AlignCenter)
        self.kind = QLabel()
        self.kind.setObjectName("Muted")
        self.what = QLabel()
        self.what.setStyleSheet("font-weight: 600;")
        self.bar = QProgressBar()
        self.bar.setTextVisible(False)
        self.pct = QLabel()
        self.pct.setMinimumWidth(48)
        self.pct.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        self.eta = QLabel()
        self.eta.setObjectName("Muted")
        self.cancel_btn = QPushButton(tr("Cancelar"))
        self.cancel_btn.clicked.connect(lambda: self.cancel.emit(self.key))
        text = QVBoxLayout()
        text.setSpacing(2)
        top = QHBoxLayout()
        top.addWidget(self.what, 1)
        top.addWidget(self.kind)
        text.addLayout(top)
        bar = QHBoxLayout()
        bar.addWidget(self.bar, 1)
        bar.addWidget(self.pct)
        text.addLayout(bar)
        text.addWidget(self.eta)
        lay = QHBoxLayout(self)
        lay.setContentsMargins(14, 10, 14, 10)
        lay.setSpacing(14)
        lay.addWidget(self.icon)
        lay.addLayout(text, 1)
        lay.addWidget(self.cancel_btn)

    def finished(self) -> None:
        if not str(self.key).startswith("queued"):
            self.clock.finished()

    def show_task(self, what: str, value: int, maximum: int, cancellable: bool, note: str = "",
                  timed: bool = False) -> None:
        """timed: the note already tells the time left (one countdown only, never two)."""
        if self.clock.what != what:  # a new task (or the next one in the same place): a new clock
            if str(self.key).startswith("queued"):
                self.clock = Clock()  # waiting its turn: no time is learnt from it
                self.clock.what = what
            else:
                self.clock.restart(what)
        label, tok, ic = task_kind(what)
        if getattr(self, "_tok", "") != tok:  # restyling every tick is expensive
            self._tok = tok
            self.icon.setStyleSheet(f"background: {tc(self.theme, tok)}; border-radius: 9px;")
            self.icon.setPixmap(icon_pixmap(ic, "#FFFFFF", 20, self.devicePixelRatioF()))
        self.kind.hide()  # a lone "IA" beside Cancelar said nothing: the type is the icon (and its tip)
        self.icon.setToolTip(tr_live(label))
        self.what.setText(tr_live(what))
        estimate, note = timed or "Tempo estimado" in note, tr_live(note)
        self.cancel_btn.setVisible(cancellable)
        waiting = str(getattr(self, "key", "")).startswith("queued")
        self.bar.setVisible(not waiting)  # waiting its turn: no moving bar, it is not running yet
        if waiting:
            self.pct.setText("")
            self.eta.setText(tr("{0}ª na ordem · começa quando a de cima terminar").format(note or "2"))
        elif maximum > 0:
            frac = min(value, maximum) / maximum
            self.bar.setRange(0, 1000)
            self.bar.setValue(int(frac * 1000))
            self.pct.setText(f"{int(frac * 100)}%")
            self.pct.setToolTip(tr('{0} de {1}').format(value, maximum))
            self.eta.setText(f"{self.clock.text(frac, maximum)} · {tr('{0} de {1}').format(value, maximum)}")
        else:  # no known total: indeterminate, no invented number
            self.bar.setRange(0, 0)
            self.pct.setText("")
            import re

            # "(1 de 2)" in the note: that much is done; otherwise how long this kind of task took before
            m = re.search(r"\((\d+) (?:de|of) (\d+)\)", note)
            frac = (int(m.group(1)) - 1) / int(m.group(2)) if m and int(m.group(2)) else 0.0
            left = self.clock.text(frac, maximum)
            self.eta.setText(note if estimate else f"{note} · {left}" if note else left)  # always a countdown


class TasksPage(QWidget):
    cancel_requested = Signal(str)  # task key from MainWindow.live_tasks()

    def __init__(self, theme: str, queue):
        super().__init__()
        self.theme = theme
        self.queue = queue
        self.history: list[tuple[str, bool, str, float]] = []  # (what, ok, detail, time) this session
        self.rows: dict[str, TaskRow] = {}
        title = QLabel(tr("Central de Downloads"))
        title.setObjectName("PageTitle")
        self.running = QLabel("")
        self.running.setWordWrap(True)
        self.queue_info = QLabel("")
        self.queue_info.setWordWrap(True)
        self.resume_btn = QPushButton(tr("Retomar a lista em “Importar Playlist”"))
        note = QLabel(tr("Uma tarefa roda por vez e continua enquanto você navega; se uma música falha, as outras "
                      "continuam. A lista de importação é salva a cada passo e pode ser retomada depois de fechar o "
                      "programa."))
        note.setObjectName("Muted")
        note.setWordWrap(True)

        # in progress
        self.live = QWidget()
        self.live_lay = QVBoxLayout(self.live)
        self.live_lay.setContentsMargins(0, 8, 0, 0)
        self.live_lay.setSpacing(10)
        self.live_lay.addWidget(self.running)
        self.live_lay.addStretch(1)
        # queue
        self.queued = QListWidget()
        qtab = QWidget()
        ql = QVBoxLayout(qtab)
        ql.setContentsMargins(0, 8, 0, 0)
        qrow = QHBoxLayout()
        qrow.addWidget(self.queue_info, 1)
        qrow.addWidget(self.resume_btn)
        ql.addLayout(qrow)
        ql.addWidget(self.queued, 1)
        # done / errors
        self.done_list = QListWidget()
        self.error_list = QListWidget()
        # reports
        self.reports = QListWidget()
        self.reports.setMaximumWidth(330)
        self.reports.currentRowChanged.connect(self._show)
        self.view = QTextBrowser()
        split = QSplitter()
        split.addWidget(self.reports)
        split.addWidget(self.view)
        split.setStretchFactor(1, 1)
        rtab = QWidget()
        rl = QVBoxLayout(rtab)
        rl.setContentsMargins(0, 8, 0, 0)
        where = QLabel(tr('Relatórios do Modo automático e das exportações, guardados em {0}.').format(
            str(reports_dir()).replace("\\", "\\\u200b")))  # a long folder path may break at its "\\"
        where.setObjectName("Muted")
        where.setWordWrap(True)
        rl.addWidget(where)
        rl.addWidget(split, 1)

        self.tabs = QTabWidget()
        self.tabs.setDocumentMode(True)
        self.tabs.tabBar().setDrawBase(False)  # no bright base line under the tabs
        for w, name in ((self.live, "Em andamento"), (qtab, "Na fila"), (self.done_list, "Concluídas"),
                        (self.error_list, "Com erro"), (rtab, "Relatórios")):
            self.tabs.addTab(w, tr(name))
        self.tabs.setTabVisible(1, False)  # waiting tasks show in "Em andamento" (with Cancelar)
        self.tabs.setTabVisible(4, False)  # (the reports had no use of their own)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(40, 14, 40, 8)
        lay.addWidget(title)
        lay.addWidget(note)
        lay.addWidget(self.tabs, 1)
        self._paths: list[Path] = []
        self.set_running("")
        self.refresh()

    # ------------------------------------------------------------ live tasks

    def set_waiting(self, whats: list[str]) -> None:
        """Tasks waiting for the running one; they start by themselves, in order."""
        self.waiting = list(whats)
        self.refresh()

    def set_running(self, what: str) -> None:
        self.running.setText("" if what else f"<span style='color:{color(self.theme, 'muted')}'>"
                                              f"{tr('Nenhuma tarefa em andamento.')}</span>")
        self.running.setVisible(not what)

    def show_live(self, tasks: list[dict]) -> None:
        """tasks: dicts with key, what, value, maximum, cancellable (from MainWindow.live_tasks)."""
        keys = {t["key"] for t in tasks}
        for k in list(self.rows):
            if k not in keys:
                row = self.rows.pop(k)
                row.finished()
                row.deleteLater()
        for t in tasks:
            row = self.rows.get(t["key"])
            if row is None:
                row = TaskRow(self.theme, t["key"])
                row.cancel.connect(self.cancel_requested)
                self.rows[t["key"]] = row
                self.live_lay.insertWidget(self.live_lay.count() - 1, row)
            row.show_task(t["what"], t["value"], t["maximum"], t["cancellable"], t.get("note", ""), t.get("timed", False))
        self.running.setVisible(not tasks)
        self._titles(len(tasks))

    def add_history(self, what: str, ok: bool, detail: str = "") -> None:
        self.history.insert(0, (what, ok, detail, time.time()))
        self._fill_history()

    def _fill_history(self) -> None:
        self.done_list.clear()
        self.error_list.clear()
        for what, ok, detail, t in self.history:
            when = time.strftime("%H:%M", time.localtime(t))
            item = QListWidgetItem(f"{when}  {tr('Concluída' if ok else 'Erro')} — {tr_live(what)}" +
                                   (f"\n{tr_live(detail.splitlines()[0][:200])}" if detail else ""))
            item.setToolTip(detail[:2000] if detail else what)
            (self.done_list if ok else self.error_list).addItem(item)
        for it in self._queue_items:
            from ..importers.batch import FAILED, INSTALLED

            if it.state in (INSTALLED, FAILED):
                text = tr("Importação — {0}").format(f"{it.query.title} ({', '.join(it.query.artists)})")
                if it.state == FAILED and it.message:
                    text += f"\n{it.message[:200]}"
                (self.done_list if it.state == INSTALLED else self.error_list).addItem(QListWidgetItem(text))
        self._titles()

    def _titles(self, live: int | None = None) -> None:
        if live is not None:
            self._live_n = live
        n = getattr(self, "_live_n", 0)
        for i, (name, count) in enumerate((("Em andamento", n), ("Na fila", self.queued.count()),
                                           ("Concluídas", self.done_list.count()),
                                           ("Com erro", self.error_list.count()))):
            text = f"{tr(name)} ({count})" if count else tr(name)
            if self.tabs.tabText(i) != text:  # called every 300 ms; avoid relayout
                self.tabs.setTabText(i, text)

    # ------------------------------------------------------------ saved queue and reports

    def refresh(self) -> None:
        from ..importers.batch import FAILED, IN_LIBRARY, INSTALLED

        got = self.queue.load()
        self._queue_items = []
        self.queued.clear()
        for i, w in enumerate(getattr(self, "waiting", []), 1):
            self.queued.addItem(tr('{0}. {1}  ·  começa quando a anterior terminar').format(i, w))
        if got and got[1]:
            name, items, _ = got
            self._queue_items = items
            count: dict[str, int] = {}
            for it in items:
                count[it.state] = count.get(it.state, 0) + 1
                if it.state not in (INSTALLED, FAILED, IN_LIBRARY):
                    self.queued.addItem(f"{it.query.title} — {', '.join(it.query.artists)}  ·  "
                                        f"{STATE_PT.get(it.state, it.state)}")
            parts = ", ".join(f"{v} {STATE_PT.get(k, k).lower()}" for k, v in count.items())
            pend = self.queue.pending()
            self.queue_info.setText(tr('Última lista: <b>{0}</b> — {1} músicas ({2}); {3} ainda por resolver.').format(html.escape(name), len(items), parts, pend))
            self.resume_btn.setEnabled(True)
        else:
            self.queue_info.setText(tr("Nenhuma lista de importação salva."))
            self.resume_btn.setEnabled(False)
        d = reports_dir()
        self._paths = sorted(d.glob("*.txt"), reverse=True)[:200] if d.is_dir() else []
        self.reports.clear()
        for p in self._paths:
            t = time.strftime("%d/%m/%Y %H:%M", time.localtime(p.stat().st_mtime))
            try:
                first = p.read_text(encoding="utf-8").splitlines()[0]
            except (OSError, IndexError):
                first = p.name
            self.reports.addItem(QListWidgetItem(f"{t}\n{first}"))
        if self._paths:
            self.reports.setCurrentRow(0)
        else:
            self.view.setPlainText(tr("Nenhum relatório ainda. Use “Modo automático” em Importar Playlist."))
        self._fill_history()

    def _show(self, row: int) -> None:
        if 0 <= row < len(self._paths):
            try:
                self.view.setPlainText(self._paths[row].read_text(encoding="utf-8"))
            except OSError as e:
                self.view.setPlainText(str(e))
