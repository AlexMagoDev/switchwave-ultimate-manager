"""First steps on the start page: game, songs folder, extra programs. Every button calls the real feature."""

from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QFrame, QGridLayout, QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget

from ..i18n import LANGUAGES, language, tr, tr_live
from ..library.issues import GAMES
from .design import tc
from .widgets import set_step_done, step_label

# What each program is needed for (charts from Chorus Encore need none of them).
NEEDED_FOR = {
    "ffmpeg": "Necessário para baixar, converter e comprimir vídeos",
    "deno": "Necessário para baixar vídeos do YouTube",
    "7zip": "Necessário para instalar pacotes .7z e .rar",
    "chartgen": "Necessário para criar charts com IA",
}
USED_FOR = {
    "ffmpeg": "usado para baixar, converter e comprimir vídeos",
    "deno": "usado para baixar vídeos do YouTube",
    "7zip": "usado para instalar pacotes .7z e .rar",
    "chartgen": "usado para criar charts com IA",
}


class SetupSteps(QFrame):
    language_chosen = Signal(str)
    game_chosen = Signal(str)
    choose_folder = Signal()
    install = Signal(str)
    finished = Signal()

    def __init__(self, theme: str):
        super().__init__()
        self.setObjectName("Card")
        self.theme = theme
        self.setStyleSheet(f"QFrame#Card {{ background: {tc(theme, 'surface')}; }}")  # hides the art's edge
        lay = QVBoxLayout(self)
        lay.setContentsMargins(20, 14, 20, 14)
        lay.setSpacing(8)
        head = QLabel(tr("Primeiros passos"))
        head.setObjectName("SectionTitle")
        note = QLabel(tr("Quatro passos para o SwitchWave funcionar (dá para mudar depois em Configurações)."))
        note.setObjectName("Muted")
        top = QHBoxLayout()  # title and its note side by side: one line, no wrapping
        top.setSpacing(14)
        top.addWidget(head)
        top.addWidget(note, 0, Qt.AlignVCenter)
        top.addStretch(1)
        lay.addLayout(top)

        def line(label, *ws):  # a step: its label on the left, its controls right beside it
            r = QHBoxLayout()
            r.setSpacing(12)
            label.setMinimumWidth(330)  # longer in other languages: it grows, never cuts
            r.addWidget(label)
            for w in ws:
                if isinstance(w, QWidget):
                    r.addWidget(w, 0, Qt.AlignVCenter)
                else:
                    r.addLayout(w)
            r.addStretch(1)
            lay.addLayout(r)

        # 1 game
        self.steps = [step_label(theme, "1", tr("Idioma do programa")),
                      step_label(theme, "2", tr("Para qual jogo são as músicas?")),
                      step_label(theme, "3", tr("Pasta onde salvaremos as músicas")),
                      step_label(theme, "4", tr("Programas extras"))]
        # 1 language: the first thing, before anything else is read
        lrow = QHBoxLayout()
        self.lang_btns: dict[str, QPushButton] = {}
        for code, label in LANGUAGES.items():
            b = QPushButton(label)
            b.setObjectName("Chip")
            b.setCheckable(True)
            b.setAutoExclusive(True)
            b.clicked.connect(lambda _=False, c=code: self.language_chosen.emit(c))
            self.lang_btns[code] = b
            lrow.addWidget(b)
        lrow.addStretch(1)
        lseg = QFrame()
        lseg.setObjectName("Segmented")
        lseg.setLayout(lrow)
        line(self.steps[0], lseg)
        row = QHBoxLayout()
        self.game_btns: dict[str, QPushButton] = {}
        for key, name in GAMES.items():
            b = QPushButton(tr(name))
            b.setObjectName("Chip")
            b.setCheckable(True)
            b.setAutoExclusive(True)
            b.clicked.connect(lambda _=False, k=key: self.game_chosen.emit(k))
            self.game_btns[key] = b
            row.addWidget(b)
        row.addStretch(1)
        seg = QFrame()
        seg.setObjectName("Segmented")
        seg.setLayout(row)
        line(self.steps[1], seg)

        # 2 folder
        self.folder = QLabel("")
        self.folder_btn = QPushButton(tr("Escolher pasta…"))
        self.folder_btn.setObjectName("Primary")
        self.folder_btn.clicked.connect(self.choose_folder)
        line(self.steps[2], self.folder_btn, self.folder)
        self.card_tip = QLabel(tr("<b>Recomendado:</b> coloque o cartão SD do Switch no PC. O programa acha as músicas "
                                  "sozinho e salva direto nele, sem copiar nada depois."))
        self.card_tip.setWordWrap(True)
        lay.addWidget(self.card_tip)

        # 3 programs
        line(self.steps[3])
        self.tools = QGridLayout()
        self.tools.setHorizontalSpacing(14)
        self.tools.setVerticalSpacing(6)
        self.tool_rows: dict[str, tuple[QLabel, QPushButton]] = {}
        for i, (key, text) in enumerate(NEEDED_FOR.items()):
            name = QLabel()
            need = QLabel()
            btn = QPushButton(tr("Instalar"))
            btn.setObjectName("Primary")
            btn.clicked.connect(lambda _=False, k=key: self.install.emit(k))
            self.tools.addWidget(name, i, 0)
            self.tools.addWidget(btn, i, 1)
            self.tools.addWidget(need, i, 2)
            self.tool_rows[key] = (name, need, btn)
        self.tools.setColumnStretch(2, 1)
        box = QWidget()
        box.setLayout(self.tools)
        lay.addWidget(box)

        end = QHBoxLayout()
        self.done_btn = QPushButton(tr("Concluir"))
        self.done_btn.setObjectName("Primary")
        self.done_btn.clicked.connect(self.finished)
        self.done_hint = QLabel("")
        self.done_hint.setObjectName("Muted")
        end.addWidget(self.done_btn)
        end.addWidget(self.done_hint)
        end.addStretch(1)
        self.privacy = QLabel(tr("O SwitchWave não coleta os seus dados. <a href='privacidade'>Privacidade</a>"))
        self.privacy.setObjectName("Muted")
        self.privacy.linkActivated.connect(self._privacy)
        end.addWidget(self.privacy)
        lay.addLayout(end)

    def _privacy(self, _link: str) -> None:
        from .pages import show_privacy

        show_privacy(self)

    def show_card(self, on: bool, drive: str) -> None:
        self.card_tip.setVisible(on)
        if drive:
            self.folder.setText(f"<span style='color:{tc(self.theme, 'success')}'>✓ "
                                + tr("Cartão SD do Switch conectado ({0})").format(drive) + "</span>")

    def show_state(self, game: str, folder: str, tool_status: list, lang: str = "") -> None:
        for code, b in self.lang_btns.items():
            b.setChecked(code == (lang or language()))
        for key, b in self.game_btns.items():
            b.setChecked(key == game)
        ok, bad = tc(self.theme, "success"), tc(self.theme, "error")
        self.folder.setText(folder or f"<span style='color:{bad}'>{tr('Nenhuma pasta escolhida')}</span>")
        for t in tool_status:
            if t.key not in self.tool_rows:
                continue
            name, need, btn = self.tool_rows[t.key]
            name.setText(f"<b>{t.name}</b>")
            if t.found:  # icon + word, not only color
                need.setText(tr("<span style='color:{0}'>✓ {1}</span> — {2}").format(ok, tr('Instalado'), tr_live(USED_FOR[t.key])))
            else:
                need.setText(tr("<span style='color:{0}'>⚠ {1}</span>").format(bad, tr_live(NEEDED_FOR[t.key])))
            btn.setVisible(not t.found)
            self.tools.setColumnMinimumWidth(1, btn.sizeHint().width())  # texts stay aligned when one is installed
        known = [t for t in tool_status if t.key in self.tool_rows]
        for lab, done in zip(self.steps, (bool(lang), bool(game), bool(folder),
                                          bool(known) and all(t.found for t in known))):
            set_step_done(lab, done)
        ready = bool(game and folder)
        self.done_btn.setEnabled(ready)
        self.done_hint.setText("" if ready else tr("Escolha o jogo e a pasta para concluir."))
