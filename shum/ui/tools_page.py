"""'Programas extras': which external programs were found, and one-click install for the missing ones."""

from __future__ import annotations

from ..i18n import tr, tr_live

import html

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QCheckBox, QGridLayout, QLabel, QProgressBar, QPushButton, QVBoxLayout, QWidget,
)

from ..core.tools import ToolInfo, tools_dir
from .theme import color


class ToolsPage(QWidget):
    install_requested = Signal(str)

    def _open_credits(self) -> None:
        """THIRD_PARTY_LICENSES.md (next to the program, or in the project folder when run from the code) in a window
        of the program (a .md file has no program to open it on many PCs); a button opens the licencas folder."""
        import sys
        from pathlib import Path

        from PySide6.QtCore import QUrl
        from PySide6.QtGui import QDesktopServices
        from PySide6.QtWidgets import QDialog, QHBoxLayout, QTextBrowser, QVBoxLayout

        base = Path(sys.executable).parent if getattr(sys, "frozen", False) else Path(__file__).resolve().parents[2]
        d = QDialog(self)
        d.setWindowTitle(tr("Créditos e licenças"))
        d.resize(820, 620)
        view = QTextBrowser()
        view.setOpenExternalLinks(True)
        try:
            view.setMarkdown((base / "THIRD_PARTY_LICENSES.md").read_text(encoding="utf-8"))
        except OSError:
            view.setPlainText(tr("O arquivo de créditos não foi encontrado na pasta do programa."))
        row = QHBoxLayout()
        folder = base / "licencas"
        if folder.is_dir():
            open_btn = QPushButton(tr("Abrir a pasta das licenças"))
            open_btn.clicked.connect(lambda: QDesktopServices.openUrl(QUrl.fromLocalFile(str(folder))))
            row.addWidget(open_btn)
        row.addStretch(1)
        close = QPushButton(tr("Fechar"))
        close.clicked.connect(d.accept)
        row.addWidget(close)
        lay = QVBoxLayout(d)
        lay.addWidget(view, 1)
        lay.addLayout(row)
        d.exec()

    def __init__(self, theme: str):
        super().__init__()
        self.theme = theme
        self.busy = ""
        title = QLabel(tr("Programas extras"))
        title.setObjectName("PageTitle")
        note = QLabel(tr('Algumas funções usam programas gratuitos de outros projetos. O programa procura cada um no seu computador; o que faltar é instalado com um clique, baixado do GitHub oficial do projeto, conferido pela soma SHA-256 publicada e guardado só na pasta deste programa (<i>{0}</i>), sem precisar de administrador e sem mudar nada no Windows. A versão completa (zip) já traz FFmpeg, Deno e 7-Zip. Sem eles, o resto do programa funciona normalmente.').format(html.escape(str(tools_dir()))))
        note.setObjectName("Muted")
        note.setWordWrap(True)
        self.grid = QGridLayout()
        self.grid.setColumnStretch(2, 1)
        self.rows: dict[str, tuple[QLabel, QPushButton]] = {}
        self.cpu = QCheckBox(tr("Gerador de charts IA só com o processador (sem placa de vídeo): bem mais lento"))
        self.bar = QProgressBar()
        self.bar.setVisible(False)
        self.cancel_btn = QPushButton(tr("Cancelar"))
        self.cancel_btn.setVisible(False)
        self.status = QLabel("")
        self.status.setWordWrap(True)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(40, 14, 40, 8)
        lay.addWidget(title)
        lay.addWidget(note)
        lay.addLayout(self.grid)
        self.cpu.hide()  # (no choice to make: the processor is used only on a PC with no graphics card)
        lay.addWidget(self.bar)
        lay.addWidget(self.cancel_btn, 0, Qt.AlignLeft)
        lay.addWidget(self.status)
        # credits: who made each part, with its license (the files travel with the program)
        credits = QLabel(tr("Créditos: feito com projetos de código aberto (Python, Qt, FFmpeg, yt-dlp, Deno, 7-Zip, chartgen de Ernest Sarna, fonte Inter e ícones Lucide). Autores e licenças: arquivo THIRD_PARTY_LICENSES.md e pasta licencas, junto do programa."))
        credits.setWordWrap(True)
        credits.setObjectName("Muted")
        lay.addWidget(credits)
        thanks = QLabel(tr("Inspirado no Switch Hero (projeto de código aberto de R-drg) e no Clone Hero. Obrigado aos seus criadores! O SwitchWave é independente, sem ligação com eles."))
        thanks.setWordWrap(True)
        thanks.setObjectName("Muted")
        lay.addWidget(thanks)
        lic_btn = QPushButton(tr("Ver créditos e licenças"))
        lic_btn.clicked.connect(self._open_credits)
        lay.addWidget(lic_btn, 0, Qt.AlignLeft)
        lay.addStretch(1)
        self.infos: list[ToolInfo] = []

    def set_status(self, infos: list[ToolInfo]) -> None:
        self.infos = infos
        for i, t in enumerate(infos):
            if t.key not in self.rows:
                name = QLabel(f"<b>{t.name}</b>")
                state = QLabel("")
                state.setWordWrap(True)
                btn = QPushButton(tr("Instalar"))
                btn.clicked.connect(lambda _=False, k=t.key: self.install_requested.emit(k))
                self.grid.addWidget(name, i, 0)
                self.grid.addWidget(btn, i, 1)
                self.grid.addWidget(state, i, 2)
                self.rows[t.key] = (state, btn)
            state, btn = self.rows[t.key]
            if t.found:
                state.setText(tr("<span style='color:{0}'>Pronto</span> — {1}.").format(color(self.theme, 'ok'), tr_live(t.purpose)))
                state.setToolTip(tr("Do próprio programa") if t.ours else tr("Encontrado em {0}").format(t.path))
                btn.setText(tr("Instalado"))
            else:
                state.setText(tr("<span style='color:{0}'>Não instalado</span> — {1}").format(color(self.theme, 'aviso'), tr_live(t.purpose)) + (f" ({t.size})." if t.key != "chartgen" else "."))  # size only on a disk-full error
                btn.setText(tr("Instalar"))
        self._update_buttons()

    def set_busy(self, what: str, total: int = 0) -> None:
        self.busy = what
        self.bar.setVisible(bool(what))
        self.cancel_btn.setVisible(bool(what))
        if what:
            self.bar.setRange(0, total)
            self.bar.setFormat(tr_live(what))
        self._update_buttons()

    def fill(self) -> None:
        self.set_status(self.infos)

    def _update_buttons(self) -> None:
        for t in self.infos:
            self.rows[t.key][1].setEnabled(not self.busy and not t.found)
        self.cpu.setEnabled(not self.busy)
