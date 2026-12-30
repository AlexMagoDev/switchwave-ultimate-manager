"""The guided tour: the first time the program opens (and again from Configurações), one short step per tab.

Like the "product tours" of other programs: the window behind goes blurred and dark, only the area being
explained stays sharp (with a purple outline), and a small balloon beside it says what it is in one or two
sentences, with "Passo 3 de 11", Voltar / Próximo and Pular. The tour opens each tab by itself."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Callable

from PySide6.QtCore import QPoint, QRect, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QPainter, QPainterPath, QPen, QPixmap
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget

from ..i18n import LANGUAGES, language, tr


@dataclass
class Step:
    title: str
    text: str
    page: Callable[[], None] | None = None  # opens the tab this step talks about
    targets: Callable[[], list] | None = None  # the widgets lit up (their area together); none: centred
    glow: Callable[[], list] | None = None  # buttons pointed at: a bright outline turning around each one
    leave: Callable[[], None] | None = None  # undone when the step is left (e.g. the example songs go away)
    nav: Callable[[], object] | None = None  # the menu button of the step's tab: shown being clicked first
    more: Callable[[], list] | None = None  # other widgets lit on their own, apart from the main area
    exact: bool = False  # only the targets lit (a card beside a list), not the whole row from the page's margin


class Tour(QWidget):
    """A layer over the whole window. Esc or "Pular" ends it; `finished` says it ended (seen or skipped)."""

    finished = Signal()
    language_chosen = Signal(str)  # the first step's language buttons: the whole tour is read in the right one

    def __init__(self, window, steps: list[Step]):
        super().__init__(window)
        self.win, self.steps, self.i = window, steps, 0
        self._shot = QPixmap()
        self._hole = QRect()
        self.setAttribute(Qt.WA_DeleteOnClose)
        self.setFocusPolicy(Qt.StrongFocus)
        self.bubble = QFrame(self)
        self.bubble.setObjectName("TourBubble")
        self.bubble.setStyleSheet(
            "#TourBubble { background: #1E1838; border: 2px solid #8B5CF6; border-radius: 16px; }"
            "#TourBubble QLabel { background: transparent; border: none; }")
        self.count = QLabel()
        self.count.setStyleSheet("color: #A78BFA; font-weight: 600;")
        self.head = QLabel()
        self.head.setWordWrap(True)
        self.head.setStyleSheet("color: #FFFFFF; font-size: 18px; font-weight: 700;")
        self.where = QLabel()  # how to get there: "No menu: Letras Sincronizadas"
        self.where.setStyleSheet("color: #35C9EB; font-size: 13px;")
        self.where.setTextFormat(Qt.RichText)
        self.body = QLabel()
        self.body.setWordWrap(True)
        self.body.setTextFormat(Qt.RichText)
        self.body.setStyleSheet("color: #E6E1F5; font-size: 14px;")
        self.lang_row = QWidget()  # only on the first step
        lr = QHBoxLayout(self.lang_row)
        lr.setContentsMargins(0, 4, 0, 0)
        lr.setSpacing(6)
        self.lang_btns: dict[str, QPushButton] = {}
        for code, label in LANGUAGES.items():
            b = QPushButton(label)
            b.setObjectName("Chip")
            b.setCheckable(True)
            b.setAutoExclusive(True)
            b.setChecked(code == language())
            b.clicked.connect(lambda _=False, c=code: self.language_chosen.emit(c))
            self.lang_btns[code] = b
            lr.addWidget(b)
        lr.addStretch(1)
        self.skip_btn = QPushButton(tr("Pular tutorial"))
        self.skip_btn.setFlat(True)
        self.skip_btn.clicked.connect(self.finish)
        self.back_btn = QPushButton(tr("Voltar"))
        self.back_btn.clicked.connect(lambda: self.go(self.i - 1))
        self.next_btn = QPushButton(tr("Próximo"))
        self.next_btn.setObjectName("Primary")
        self.next_btn.clicked.connect(lambda: self.go(self.i + 1))
        row = QHBoxLayout()
        row.addWidget(self.skip_btn)
        row.addStretch(1)
        row.addWidget(self.back_btn)
        row.addWidget(self.next_btn)
        lay = QVBoxLayout(self.bubble)
        lay.setContentsMargins(20, 16, 20, 16)
        lay.setSpacing(8)
        lay.addWidget(self.count)
        lay.addWidget(self.head)
        lay.addWidget(self.where)
        lay.addWidget(self.body)
        lay.addWidget(self.lang_row)
        lay.addSpacing(4)
        lay.addLayout(row)
        self.bubble.setFixedWidth(400)
        self._angle = 0.0
        self._glow: list[QRect] = []
        self._tab = QRect()  # the step's menu button, kept sharp beside the lit area (where the page is)
        self._more: list[QRect] = []
        self._spin = QTimer(self, interval=33, timeout=self._turn)  # the turning outline, ~30 frames a second
        self._seq = 0  # a newer step cancels the waits of an older one
        self._ripple = None  # (centre, start time) of the "click" drawn on the menu button
        window.installEventFilter(self)

    # ------------------------------------------------------------ flow

    def start(self) -> None:
        self.setGeometry(self.win.rect())
        self.show()
        self.raise_()
        self.setFocus()
        self.go(0)

    def go(self, i: int) -> None:
        if i >= len(self.steps):
            return self.finish()
        self._leave()
        self.i = max(0, i)
        st = self.steps[self.i]
        self.bubble.hide()  # it comes back already at the next step's place, with its text (no jump)
        self._seq += 1
        seq = self._seq
        nav = st.nav() if st.nav else None
        if nav is not None and nav.isVisible() and not nav.isChecked():
            # first the click on its menu button (lit, the outline turning, a ripple), then the tab opens
            import time

            r = QRect(nav.mapTo(self.win, QPoint(0, 0)), nav.size())
            self._snapshot()
            self._hole = r.adjusted(-6, -6, 6, 6)
            self._tab = QRect()
            self._more = []
            self._glow = [r.adjusted(-3, -3, 3, 3)]
            self._ripple = (QRectF(r).center(), time.monotonic())
            self._spin.start()
            self.update()

            def then():
                if seq != self._seq:
                    return
                self._ripple = None
                self._glow = []
                if st.page:
                    st.page()
                QTimer.singleShot(180, lambda: seq == self._seq and self._capture())
            QTimer.singleShot(950, then)
            self._fill_text(st)
            return
        # the old lit areas closed first: the page changing behind them would show through for an instant
        self._hole, self._tab, self._more, self._glow = QRect(), QRect(), [], []
        self.repaint()
        if st.page:
            st.page()
        self._fill_text(st)
        QTimer.singleShot(180, lambda: seq == self._seq and self._capture())

    def _fill_text(self, st: Step) -> None:
        self.count.setText(tr("Passo {0} de {1}").format(self.i + 1, len(self.steps)))
        nav = st.nav() if st.nav else None
        name = (nav.accessibleName() or nav.text()).strip() if nav is not None else ""  # (icons only: no text)
        self.where.setText(tr("No menu: {0}").format(f"<b>{name}</b>") if name else "")
        self.where.setVisible(bool(name))
        self.head.setText(tr(st.title))
        self.body.setText(tr(st.text))
        self.lang_row.setVisible(self.i == 0)
        self.back_btn.setVisible(self.i > 0)
        last = self.i == len(self.steps) - 1
        self.next_btn.setText(tr("Concluir") if last else tr("Próximo"))
        self.skip_btn.setVisible(not last)

    def _leave(self) -> None:
        st = self.steps[self.i] if 0 <= self.i < len(self.steps) else None
        if st and st.leave:
            st.leave()
        self._glow = []
        self._spin.stop()

    def _turn(self) -> None:
        self._angle = (self._angle - 6) % 360
        self.update()

    def finish(self) -> None:
        self._leave()
        self.win.removeEventFilter(self)
        self.hide()
        self.finished.emit()
        self.close()

    # ------------------------------------------------------------ picture

    def _capture(self) -> None:
        """The window as it is now, blurred (scaled down and up again: soft and fast), and the lit area."""
        if not self.isVisible():
            return
        self._snapshot()
        self._hole = self._target_rect()
        st = self.steps[self.i]
        nav = st.nav() if st.nav else None
        self._tab = (QRect(nav.mapTo(self.win, QPoint(0, 0)), nav.size()).adjusted(-4, -4, 4, 4)
                     if nav is not None and nav.isVisible() else QRect())
        self._more = [QRect(w.mapTo(self.win, QPoint(0, 0)), w.size()).adjusted(-4, -4, 4, 4)
                      for w in (st.more() if st.more else []) if w is not None and w.isVisible()]
        self._glow = [QRect(w.mapTo(self.win, QPoint(0, 0)), w.size()).adjusted(-3, -3, 3, 3)
                      for w in (st.glow() if st.glow else []) if w is not None and w.isVisible()]
        self._spin.start()  # the light around the tutorial box always turns
        self._place_bubble()
        self.bubble.show()
        self.update()
        self.next_btn.setFocus()

    def _snapshot(self) -> None:
        self.setGeometry(self.win.rect())
        self.hide()
        shot = self.win.grab()
        self.show()
        self.raise_()
        small = shot.scaled(max(1, shot.width() // 10), max(1, shot.height() // 10), Qt.IgnoreAspectRatio,
                            Qt.SmoothTransformation)
        self._shot = small.scaled(shot.size(), Qt.IgnoreAspectRatio, Qt.SmoothTransformation)
        self._shot.setDevicePixelRatio(shot.devicePixelRatio())

    def _target_rect(self) -> QRect:
        st = self.steps[self.i]
        widgets = [w for w in (st.targets() if st.targets else []) if w is not None and w.isVisible()]
        rect = QRect()
        for w in widgets:
            r = QRect(w.mapTo(self.win, QPoint(0, 0)), w.size())
            rect = r if rect.isNull() else rect.united(r)
        if rect.isNull():
            return QRect()
        # the whole row, from the page's left margin: the numbered titles beside the buttons ("1 Escolha as
        # músicas") are lit too, never cut in half (the menu itself is not on a page: it stays as it is)
        page = getattr(self.win, "stack", None)
        page = page.currentWidget() if page is not None else None
        if page is not None and widgets and not st.exact and all(page.isAncestorOf(w) for w in widgets):
            lay = page.layout()
            left = page.mapTo(self.win, QPoint(lay.contentsMargins().left() if lay else 0, 0)).x()
            rect.setLeft(min(rect.left(), left))
            # and to the right: every button, text or field that starts inside these rows, whole (no "Excluir le…")
            from PySide6.QtWidgets import QAbstractButton, QComboBox, QLabel, QLineEdit

            for w in page.findChildren(QWidget):
                if not isinstance(w, (QAbstractButton, QLabel, QLineEdit, QComboBox)) or not w.isVisible():
                    continue
                r = QRect(w.mapTo(self.win, QPoint(0, 0)), w.size())
                if r.top() >= rect.top() - 4 and r.bottom() <= rect.bottom() + 4 and rect.left() <= r.left() < rect.right():
                    rect.setRight(max(rect.right(), r.right()))
        return rect.adjusted(-8, -8, 8, 8)

    def _place_bubble(self) -> None:
        self.bubble.adjustSize()
        bw, bh = self.bubble.width(), self.bubble.height()
        W, H, h, gap = self.width(), self.height(), self._hole, 18
        if h.isNull():  # nothing lit: in the middle
            self.bubble.move((W - bw) // 2, (H - bh) // 2)
            return
        def ys(y: int) -> int:  # moved up or down only as much as needed to stay inside the window
            return max(8, min(H - bh - 8, y))

        def xs(x: int) -> int:
            return max(8, min(W - bw - 8, x))

        spots = [QPoint(h.right() + gap, ys(h.top())), QPoint(xs(h.left()), h.bottom() + gap),
                 QPoint(h.left() - gap - bw, ys(h.top())), QPoint(xs(h.left()), h.top() - gap - bh)]
        for p in spots:  # beside it on the right, below, on the left, above: the first one that fits
            if p.x() >= 8 and p.y() >= 8 and p.x() + bw <= W - 8 and p.y() + bh <= H - 8:
                self.bubble.move(p)
                return
        if self._glow:  # a big area with glowing buttons: right under the buttons, where the eye already is
            g = self._glow[0]
            for r in self._glow[1:]:
                g = g.united(r)
            self.bubble.move(xs(g.left()), ys(g.bottom() + gap))
            return
        # a big area (a whole list): over it, at its bottom right
        self.bubble.move(max(8, min(W - bw - 8, h.right() - bw - 16)), max(8, min(H - bh - 8, h.bottom() - bh - 16)))

    def paintEvent(self, _) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        outside = QPainterPath()
        outside.addRect(QRectF(self.rect()))
        if not self._hole.isNull():
            hole = QPainterPath()
            hole.addRoundedRect(QRectF(self._hole), 12, 12)
            outside = outside.subtracted(hole)
        for r in [self._tab] + self._more:
            if not r.isNull():
                tab = QPainterPath()
                tab.addRoundedRect(QRectF(r), 10, 10)
                outside = outside.subtracted(tab)
        p.setClipPath(outside)
        if not self._shot.isNull():
            p.drawPixmap(0, 0, self._shot)
        p.fillRect(self.rect(), QColor(8, 6, 20, 150))  # darker too: the lit area stands out
        p.setClipping(False)
        if not self._hole.isNull():
            p.setPen(QPen(QColor("#8B5CF6"), 3))
            p.setBrush(Qt.NoBrush)
            p.drawRoundedRect(QRectF(self._hole), 12, 12)
        if self.bubble.isVisible():  # the same light turning around the tutorial's box, softer than on buttons
            from PySide6.QtGui import QConicalGradient

            b = QRectF(self.bubble.geometry()).adjusted(-3, -3, 3, 3)
            g = QConicalGradient(b.center(), self._angle)
            g.setColorAt(0.0, QColor(53, 201, 235, 150))
            g.setColorAt(0.15, QColor(236, 72, 153, 120))
            g.setColorAt(0.32, QColor(139, 92, 246, 0))
            g.setColorAt(1.0, QColor(53, 201, 235, 150))
            p.setPen(QPen(g, 3))
            p.setBrush(Qt.NoBrush)
            p.drawRoundedRect(b, 14, 14)
        for r in [self._tab] + self._more:
            if not r.isNull():
                p.setPen(QPen(QColor("#8B5CF6"), 2))
                p.setBrush(Qt.NoBrush)
                p.drawRoundedRect(QRectF(r), 10, 10)
        if self._ripple is not None:  # the "click": a soft circle growing and fading on the menu button
            import time

            c, t0 = self._ripple
            k = min(1.0, (time.monotonic() - t0) / 0.7)
            col = QColor(255, 255, 255, int(150 * (1 - k)))
            p.setPen(Qt.NoPen)
            p.setBrush(col)
            p.drawEllipse(c, 10 + 40 * k, 10 + 40 * k)
        for r in self._glow:  # a light running around the buttons: bright cyan and pink fading to nothing
            from PySide6.QtGui import QConicalGradient

            g = QConicalGradient(QRectF(r).center(), self._angle)
            g.setColorAt(0.0, QColor(53, 201, 235, 255))
            g.setColorAt(0.18, QColor(236, 72, 153, 230))
            g.setColorAt(0.35, QColor(139, 92, 246, 0))
            g.setColorAt(1.0, QColor(53, 201, 235, 255))
            p.setPen(QPen(g, 3))
            p.setBrush(Qt.NoBrush)
            p.drawRoundedRect(QRectF(r), r.height() / 2, r.height() / 2)

    # ------------------------------------------------------------ keys and window changes

    def keyPressEvent(self, ev) -> None:
        if ev.key() == Qt.Key_Escape:
            self.finish()
        elif ev.key() in (Qt.Key_Right, Qt.Key_Return, Qt.Key_Enter):
            self.go(self.i + 1)
        elif ev.key() == Qt.Key_Left and self.i > 0:
            self.go(self.i - 1)

    def mousePressEvent(self, ev) -> None:
        ev.accept()  # the window behind waits: the tour is read first (Pular ends it at any time)

    def eventFilter(self, obj, ev) -> bool:  # noqa: N802 (Qt API)
        from PySide6.QtCore import QEvent

        if obj is self.win and ev.type() == QEvent.Resize and self.isVisible():
            QTimer.singleShot(120, self._capture)
        return False


def program_steps(win) -> list[Step]:
    """The tour of SwitchWave: one step per tab, each pointing at what to click first."""
    def nav(p):
        return lambda: win.nav.buttons.get(win.stack.indexOf(p))

    def page(p, tab: int | None = None):
        def open_it():
            win.go(p)
            if tab is not None and hasattr(p, "tabs"):
                p.tabs.setCurrentIndex(tab)
        return open_it

    lib, gp = win.library, win.genpage
    demo = {"on": False}

    def library_page():
        win.go(lib)
        if not lib.model.songs:  # nothing in the library yet: example songs, only while this step is shown
            lib.set_songs(example_songs())
            demo["on"] = True

    def tasks_open():  # an example of the footer bar, so the step can point at it (gone when the step is left)
        page(win.tasks)()
        win._tour_bar = True
        win.taskbar.show_tasks([{"key": "tour", "what": tr("Baixando: Música de exemplo"), "value": 40,
                                 "maximum": 100, "cancellable": True}])
        win.taskbar.show()

    def tasks_leave():
        win._tour_bar = False
        win._last_tasks = None
        win.taskbar.hide()

    # every list of the tour shows a few example songs when it is empty (the person sees what it looks like);
    # they go away when the step is left, nothing is saved
    def examples(n: int, first: int = 1) -> list[dict]:  # first: another number, other covers on the next list
        return [{"title": tr("Música de exemplo {0}").format(i), "artist": tr("Artista de exemplo"),
                 "seconds": 180 + 17 * i, "cover": "", "album": tr("Álbum de exemplo")} for i in range(first, first + n)]

    def with_examples(p, fill, clear, tab=None):
        state = {"on": False}

        def open_it():
            page(p, tab)()
            state["on"] = bool(fill())

        def leave():
            if state["on"]:
                clear()
                state["on"] = False
        return open_it, leave

    def search_fill():
        if win.search.results:
            return False
        from ..providers.base import ChartResult

        win.search.results = [ChartResult(provider="chorus", id=f"exemplo-{i}", name=t["title"], artist=t["artist"],
                                          parts={"Guitar": "EMHX"}, length_ms=t["seconds"] * 1000, confidence=100)
                              for i, t in enumerate(examples(5))]
        win.search.nochart = {}
        win.search._fill()
        return True

    def search_clear():
        win.search.results = []
        win.search._fill()

    def import_fill():
        if win.importer.items:
            return False
        from ..importers.batch import ImportItem
        from ..matching.identify import parse_track

        win.importer.set_items([ImportItem(parse_track(t["title"], [t["artist"]], duration_ms=t["seconds"] * 1000))
                                for t in examples(5, 6)], tr("Playlist de exemplo"))
        return True

    def gen_fill():
        if gp.tracks.tracks or any(not r.isHidden() for r in gp.picker.rows):
            return False
        gp.picker.set_tracks(examples(6))
        gp.tracks.set_tracks(examples(2))
        return True

    def gen_clear():
        gp.picker.set_tracks([])
        gp.tracks.set_tracks([])

    shown = {}

    def songs_fill(p, *extra):
        def fill():
            if p.songs:
                return False
            shown.setdefault("songs", example_songs())
            p.set_songs(shown["songs"], *extra)
            return True
        return fill

    search_open, search_leave = with_examples(win.search, search_fill, search_clear)
    import_open, import_leave = with_examples(win.importer, import_fill, lambda: win.importer.set_items([], ""))
    gen_open, gen_leave = with_examples(gp, gen_fill, gen_clear, 0)
    videos_open, videos_leave = with_examples(win.videos, songs_fill(win.videos, 200),
                                              lambda: win.videos.set_songs([], 200))
    lyrics_open, lyrics_leave = with_examples(win.lyricspage, songs_fill(win.lyricspage),
                                              lambda: win.lyricspage.set_songs([]))

    def menu_open():  # the menu slides open and stays while this step is shown
        page(win.home)()
        fl = getattr(win, "_nav_float", None)
        if fl is not None:
            fl.hold = True
            fl.show_open(True, force=True)

    def menu_leave():
        fl = getattr(win, "_nav_float", None)
        if fl is not None:
            fl.hold = False
            fl.show_open(False, force=True)

    def library_leave():
        if demo["on"]:
            lib.set_songs([])
            demo["on"] = False

    def card_open():  # the first chart of the Biblioteca chosen: its card opens beside the covers
        library_page()
        lib.show_filter("")
        lib.table.selectRow(0)

    def card_leave():
        lib.close_card()
        library_leave()

    def card_buttons() -> list:
        from PySide6.QtWidgets import QPushButton

        return [b for b in lib.card.findChildren(QPushButton) if b.property("card_btn") and b.isVisible()]
    return [
        Step("Bem-vindo ao SwitchWave!",
             "Em um minuto você vê o que cada parte faz. Antes, escolha o idioma do programa:"),
        Step("O menu",
             "Cada página fica aqui do lado e cada uma faz uma função. O menu fica só com os ícones e abre sozinho "
             "quando você passa o mouse por cima; para deixá-lo sempre aberto, clique em <b>Fixar menu aberto</b>.",
             menu_open, lambda: [win.nav], glow=lambda: [win.nav.pin_btn], leave=menu_leave),
        Step("Início", "Um resumo da sua biblioteca, playlists por gênero e atalhos para o que você mais usa.",
             page(win.home), lambda: list(win.home.cards.values()), nav=nav(win.home)),
        Step("Cartão SD do Switch", "O jeito mais fácil: coloque o cartão SD do Switch no PC. O programa acha as músicas "
             "sozinho e tudo o que você baixar ou mudar já fica salvo nele, sem copiar nada depois. Se preferir, dá "
             "para usar uma pasta do PC e copiar para o cartão no fim.",
             page(win.home), lambda: [win.home.callout], nav=nav(win.home)),
        Step("Biblioteca", "Aqui ficam todas as músicas que você baixou e pode usar no jogo. Os botões em cima filtram entre favoritas, sem vídeo, sem letra e outros.",
             library_page, lambda: [lib.search, lib.grid if lib.grid.isVisible() else lib.table],
             glow=lambda: list(lib.pills.buttons()), leave=library_leave, nav=nav(lib)),
        Step("O cartão da chart", "Clique em qualquer capa para abrir o cartão dela. Em cima: capa, nome e artista; o "
             "<b>coração</b> marca como favorita e os <b>três pontinhos</b> trazem mais opções. Os quadradinhos "
             "coloridos são as dificuldades que ela tem. <b>Ouvir</b> toca no player e <b>Abrir pasta</b> mostra os "
             "arquivos. Os outros botões mudam conforme o que falta nela (vídeo, letra, dificuldades) e "
             "<b>Excluir chart</b> apaga tudo dela.",
             card_open, lambda: [lib.card_scroll], glow=card_buttons, leave=card_leave, nav=nav(lib), exact=True),
        Step("Explorar", "Aqui você descobre e baixa charts novas para o jogo. Digite um nome ou artista, clique em <b>Pesquisar</b> e instale as que quiser pelo botão <b>Instalar</b>.",
             search_open, lambda: [win.search.query, win.search.search_btn, win.search.table],
             glow=lambda: [win.search.search_btn], leave=search_leave, nav=nav(win.search)),
        Step("Importar Playlist", "Aqui você traz uma playlist inteira de uma vez. Cole o link e clique em <b>Importar</b>; depois, <b>Instalar marcadas</b> baixa tudo o que já tem chart pronta.",
             import_open, lambda: [win.importer.link, win.importer.read_btn, win.importer.table],
             glow=lambda: [win.importer.read_btn, win.importer.install_btn], leave=import_leave,
             nav=nav(win.importer)),
        Step("Gerar Chart (IA)", "Quando ninguém fez a chart ainda, a IA cria as notas para você. Busque pelo nome ou artista à esquerda, clique em <b>+</b> e depois em <b>Gerar</b>: quando terminar, ela já está na sua biblioteca.",
             gen_open, lambda: [gp.picker, gp.tracks], leave=gen_leave, nav=nav(gp)),
        Step("Vídeos e Compressão", "Aqui você baixa os vídeos que aparecem atrás das notas enquanto você toca. <b>1</b> escolha as músicas, <b>2</b> a qualidade e <b>3</b> clique em <b>Baixar marcadas</b>. Para comprimir vídeos grandes: volte na opção <b>1</b> e escolha o botão <b>Vídeos grandes</b>, <b>2</b> escolha a qualidade novamente e <b>3</b> clique em <b>Converter marcadas</b>.",
             videos_open, lambda: [win.videos.categories, win.videos.quality, win.videos.auto_btn], leave=videos_leave,
             nav=nav(win.videos)),
        Step("Letras Sincronizadas", "Aqui você coloca a letra que aparece na tela enquanto você toca. Marque as músicas <b>Sem letra</b> e clique em <b>Baixar letra</b>.",
             lyrics_open, lambda: [win.lyricspage.categories, win.lyricspage.find_btn], leave=lyrics_leave,
             nav=nav(win.lyricspage)),
        Step("Central de Downloads", "Aqui você vê tudo o que o programa está fazendo agora: cada download ou música sendo gerada aparece com uma barra e o tempo que falta, e o botão <b>Cancelar</b> finaliza a tarefa na hora. O que já terminou fica na aba <b>Concluídas</b>. Dica: a barra que aparece no rodapé quando o programa está fazendo algo também abre esta tela.",
             tasks_open, lambda: [win.tasks.tabs.tabBar()], leave=tasks_leave, nav=nav(win.tasks),
             more=lambda: [win.taskbar]),
        Step("Programas extras",
             "Programas gratuitos que o SwitchWave usa: <b>FFmpeg</b> converte e comprime os vídeos, <b>Deno</b> e "
             "<b>yt-dlp</b> baixam os vídeos, <b>7-Zip</b> abre pacotes .7z e .rar e o <b>chartgen</b> é o "
             "gerador com IA. São seguros: vêm do site oficial de cada projeto, são conferidos antes de instalar "
             "e ficam só na pasta do programa, sem mexer no Windows. Clique no botão <b>Instalar</b> de cada um, pois todos são imprescindíveis para o programa funcionar certinho.",
             page(win.toolspage), lambda: [w for pair in win.toolspage.rows.values() for w in pair],
             nav=nav(win.toolspage)),
        Step("Pronto!", "Para ver este tutorial de novo: <b>Configurações › Ver o tutorial de novo</b>.",
             page(win.home)),
    ]


def example_songs() -> list[dict]:
    """Six made-up songs (covers drawn by the program, in a temporary folder) so the tour can show what the
    Biblioteca looks like before anything is installed. Never written to the library."""
    import tempfile
    from pathlib import Path

    from ..generate.cover_art import generic_cover

    base = Path(tempfile.mkdtemp(prefix="sw-tour-"))
    out = []
    looks = [("EMHX", True, 40), ("EMHX", False, 0), ("MHX", True, 0), ("X", False, 25), ("EMHX", False, 60),
             ("HX", True, 12)]
    for i, (diffs, video, lyrics) in enumerate(looks, 1):
        name = tr("Música de exemplo {0}").format(i)
        folder = base / f"exemplo {i}"
        folder.mkdir()
        (folder / "album.jpg").write_bytes(generic_cover(name))
        out.append({
            "album": tr("Álbum de exemplo"), "artist": tr("Artista de exemplo"), "audio_files": [], "chart_md5": "",
            "chart_type": "chart", "charter": "", "cover_file": "album.jpg", "file_count": 1,
            "folder": str(folder), "folder_name": folder.name, "genre": "", "guitar_diffs": diffs,
            "ini_values": {}, "instruments": {"Guitar": diffs}, "issues": [], "length_ms": 180000 + i * 17000,
            "lyric_count": lyrics, "name": name, "original_artist": "", "original_name": "", "other_tracks": [],
            "other_videos": [], "parse_error": "", "rel_path": folder.name, "reused": False, "section_count": 0,
            "signature": "", "star_power": 0, "total_size": 0, "video_file": "video.webm" if video else "",
            "video_size": 0, "year": "",
        })
    return out
