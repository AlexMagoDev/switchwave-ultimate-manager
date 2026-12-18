"""'Exportar para o Switch' (§21): compare first (always a simulation), then copy only what changed."""

from __future__ import annotations

from ..i18n import Shown, tr, tr_live

from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (
    QComboBox, QFileDialog, QHBoxLayout, QHeaderView, QLabel, QLineEdit, QProgressBar, QPushButton, QSpinBox,
    QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget,
)

from ..core.paths import format_size
from ..export.targets import find_cards, local_ip_hint, resolve_destination
from .theme import color
from .widgets import sortable

STATUS_PT = Shown({"nova": "Nova", "atualizar": "Atualizar", "igual": "Igual (pula)", "erro": "Não exporta"})


class ExportPage(QWidget):
    def __init__(self, theme: str, settings):
        super().__init__()
        self.theme = theme
        self.settings = settings
        self.busy = ""
        self.plan = None
        self.library_root = ""
        self.selection_count = 0
        self.title = title = QLabel(tr("Exportar para o Switch"))
        title.setObjectName("PageTitle")
        note = QLabel(tr("Primeiro o programa <b>compara</b> a biblioteca do PC com o destino (nada é copiado); depois "
                      "copia só músicas novas e arquivos que mudaram. Nada é apagado no destino. As configurações, "
                      "pontuações e o progresso do jogo ficam fora da pasta <i>songs</i> e nunca são tocados; os "
                      "nomes das pastas não mudam, então as pontuações continuam valendo."))
        note.setObjectName("Muted")
        note.setWordWrap(True)

        self.mode = QComboBox()
        self.mode.addItem(tr("Cartão microSD ou pasta de teste"), "folder")
        self.mode.addItem(tr("FTP do jogo (Wi-Fi, sem tirar o cartão)"), "ftp")
        self.mode.addItem(tr("Clone Hero no PC (pasta Songs)"), "clonehero")
        self._paths = {"folder": settings.export_path, "clonehero": settings.export_ch_path}
        self._last_mode = ""
        self.path = QLineEdit(settings.export_path)
        self.path.setPlaceholderText(tr("Ex.: E:\\  (o programa acha switch\\switch-hero\\songs)"))
        self.folder_btn = QPushButton(tr("Escolher pasta…"))
        self.cards = QComboBox()
        self.cards_btn = QPushButton(tr("Procurar cartão"))
        self.host = QLineEdit(settings.export_ftp_host)
        hint = local_ip_hint()
        self.host.setPlaceholderText(tr("Endereço mostrado no jogo, ex.: ") + (hint.rsplit(".", 1)[0] + ".20" if hint else
                                                                             "192.168.0.20"))
        self.port = QSpinBox()
        self.port.setRange(1, 65535)
        self.port.setValue(settings.export_ftp_port or 5000)
        self.dest_info = QLabel("")
        self.dest_info.setWordWrap(True)

        self.folder_row = QWidget()
        fr = QHBoxLayout(self.folder_row)
        fr.setContentsMargins(0, 0, 0, 0)
        fr.addWidget(QLabel(tr("Destino:")))
        fr.addWidget(self.path, 1)
        fr.addWidget(self.folder_btn)
        fr.addWidget(self.cards)
        fr.addWidget(self.cards_btn)
        self.ftp_row = QWidget()
        ftp = QHBoxLayout(self.ftp_row)
        ftp.setContentsMargins(0, 0, 0, 0)
        ftp.addWidget(QLabel(tr("Switch:")))
        ftp.addWidget(self.host, 1)
        ftp.addWidget(QLabel(tr("porta")))
        ftp.addWidget(self.port)
        ftp_note = QLabel(tr("No Switch Hero, abra o modo FTP: a tela mostra o endereço. PC e Switch na mesma rede. "
                          "Por FTP o problema do “bit de arquivo” não acontece."))
        ftp_note.setObjectName("Muted")
        ftp_note.setWordWrap(True)
        ftp.addWidget(ftp_note, 2)

        self.scope = QComboBox()
        self.scope.addItem(tr("Biblioteca completa"), "all")
        self.scope.addItem(tr("Só as selecionadas na Minha biblioteca"), "selected")
        self.compare_btn = QPushButton(tr("Comparar (simulação)"))
        self.compare_btn.setObjectName("Primary")
        self.export_btn = QPushButton(tr("Exportar"))
        self.cancel_btn = QPushButton(tr("Cancelar"))
        self.cancel_btn.setVisible(False)
        row = QHBoxLayout()
        row.addWidget(QLabel(tr("O que exportar:")))
        row.addWidget(self.scope)
        row.addStretch(1)
        row.addWidget(self.compare_btn)
        row.addWidget(self.export_btn)
        row.addWidget(self.cancel_btn)
        self.bar = QProgressBar()
        self.bar.setVisible(False)
        self.summary = QLabel("")
        self.summary.setWordWrap(True)
        self.table = QTableWidget(0, 4)
        sortable(self.table, lambda: [])
        self.table.setHorizontalHeaderLabels([tr_live(c) for c in ["Música", "Situação", "Arquivos a copiar", "Tamanho"]])
        self.table.horizontalHeader().setSectionResizeMode(0, QHeaderView.Stretch)
        self.table.verticalHeader().setVisible(False)
        self.table.setEditTriggers(QTableWidget.NoEditTriggers)
        self.table.setSelectionMode(QTableWidget.NoSelection)
        self.only_changes = QComboBox()
        self.only_changes.addItem(tr("Mostrar só o que muda"), "changes")
        self.only_changes.addItem(tr("Mostrar todas"), "all")
        self.only_changes.currentIndexChanged.connect(lambda _: self.show_plan(self.plan))

        lay = QVBoxLayout(self)
        lay.setContentsMargins(40, 14, 40, 8)
        lay.addWidget(title)
        lay.addWidget(note)
        mrow = QHBoxLayout()
        mrow.addWidget(QLabel(tr("Como:")))
        mrow.addWidget(self.mode)
        mrow.addStretch(1)
        lay.addLayout(mrow)
        lay.addWidget(self.folder_row)
        lay.addWidget(self.ftp_row)
        lay.addWidget(self.dest_info)
        lay.addLayout(row)
        lay.addWidget(self.bar)
        lay.addWidget(self.summary)
        lay.addWidget(self.only_changes, 0, Qt.AlignLeft)
        lay.addWidget(self.table, 1)

        i = self.mode.findData(settings.export_mode or "folder")
        self.mode.setCurrentIndex(max(0, i))
        self.mode.currentIndexChanged.connect(self._mode_changed)
        self.folder_btn.clicked.connect(self._choose)
        self.cards_btn.clicked.connect(self.refresh_cards)
        self.cards.activated.connect(self._card_chosen)
        self.path.textChanged.connect(self._dest_changed)
        self.host.textChanged.connect(self._dest_changed)
        self.port.valueChanged.connect(self._dest_changed)
        self.scope.currentIndexChanged.connect(self._dest_changed)
        self.refresh_cards()
        self._mode_changed()

    # ------------------------------------------------------------ destination

    def refresh_cards(self) -> None:
        self.cards.clear()
        found = find_cards()
        if not found:
            self.cards.addItem(tr("nenhum cartão encontrado"), "")
        for label, root in found:
            self.cards.addItem(label, str(root))

    def _card_chosen(self, _=None) -> None:
        root = self.cards.currentData()
        if root:
            self.path.setText(root)

    def _choose(self) -> None:
        ch = self.mode.currentData() == "clonehero"
        d = QFileDialog.getExistingDirectory(self, tr("Pasta do Clone Hero (ou a pasta Songs)" if ch else
                                             "Cartão do Switch (ou a pasta songs, ou uma pasta de teste)"),
                                             self.path.text())
        if d:
            self.path.setText(d)

    def _mode_changed(self, _=None) -> None:
        mode = self.mode.currentData()
        ftp, ch = mode == "ftp", mode == "clonehero"
        if self._last_mode in self._paths:  # each folder target keeps its own path
            self._paths[self._last_mode] = self.path.text()
        if mode in self._paths and mode != self._last_mode:
            default = Path.home() / "Documents" / "Clone Hero"
            self.path.setText(self._paths[mode] or (str(default) if ch and default.is_dir() else ""))
        self._last_mode = mode
        self.title.setText(tr("Exportar para o Clone Hero" if ch else "Exportar para o Switch"))
        self.path.setPlaceholderText(tr("Ex.: Documentos\\Clone Hero  (o programa usa a pasta Songs)" if ch else
                                     "Ex.: E:\\  (o programa acha switch\\switch-hero\\songs)"))
        self.cards.setVisible(not ch)
        self.cards_btn.setVisible(not ch)
        self.folder_row.setVisible(not ftp)
        self.ftp_row.setVisible(ftp)
        self._dest_changed()

    def destination(self):
        """('folder' | 'clonehero', Destination) or ('ftp', (host, port))."""
        mode = self.mode.currentData()
        if mode == "ftp":
            return "ftp", (self.host.text().strip(), self.port.value())
        return mode, resolve_destination(self.path.text().strip(), self.library_root,
                                         "clonehero" if mode == "clonehero" else "switch")

    def _dest_changed(self, _=None) -> None:
        self.plan = None
        self.table.setRowCount(0)
        self.summary.setText("")
        kind, d = self.destination()
        if kind != "ftp":
            if not self.path.text().strip():
                self.dest_info.setText("")
            elif d.error:
                self.dest_info.setText(tr("<span style='color:{0}'>{1}</span>").format(color(self.theme, 'erro'), d.error))
            else:
                c = color(self.theme, "ok" if d.is_card else "aviso")
                self.dest_info.setText(tr("<span style='color:{0}'>{1}</span>: {2}").format(c, d.note, d.songs))
        else:
            self.dest_info.setText(tr("" if d[0] else "Digite o endereço que o Switch Hero mostra no modo FTP."))
        self._update_buttons()

    def set_selection_count(self, n: int) -> None:
        self.selection_count = n
        self.scope.setItemText(1, tr('Só as selecionadas na Minha biblioteca ({0})').format(n))
        self._update_buttons()

    # ------------------------------------------------------------ plan

    def show_plan(self, plan) -> None:
        self.plan = plan
        if plan is None:
            self.table.setRowCount(0)
            self._update_buttons()
            return
        text = plan.summary()
        if plan.error:
            text = f"<span style='color:{color(self.theme, 'erro')}'>{plan.error}</span><br>" + text
        self.summary.setText(text)
        show_all = self.only_changes.currentData() == "all"
        rows = [s for s in plan.songs if show_all or s.status != "igual"]
        self.table.setRowCount(len(rows))
        for r, s in enumerate(rows):
            vals = [s.name, STATUS_PT.get(s.status, s.status) + (f" — {s.error}" if s.error else ""),
                    ", ".join(op.local.name for op in s.files), format_size(s.bytes) if s.files else ""]
            for c, v in enumerate(vals):
                it = QTableWidgetItem(v)
                if c == 1:
                    it.setForeground(QColor(color(self.theme, {"nova": "ok", "atualizar": "aviso",
                                                               "erro": "erro"}.get(s.status, "muted"))))
                    it.setToolTip(v)
                self.table.setItem(r, c, it)
        self._update_buttons()

    def set_busy(self, what: str, total: int = 0) -> None:
        self.busy = what
        self.bar.setVisible(False)  # the Central's bar below says it: never a second, bare bar on the page
        self.cancel_btn.setVisible(bool(what))
        if what:
            self.bar.setRange(0, total)
            self.bar.setValue(0)
            self.bar.setFormat(f"{tr_live(what)} %p%" if total else tr_live(what))
        self._update_buttons()

    def fill(self) -> None:
        self.show_plan(self.plan)

    def _update_buttons(self) -> None:
        idle = not self.busy
        kind, d = self.destination()
        dest_ok = bool(d[0]) if kind == "ftp" else not d.error and d.songs is not None
        scope_ok = self.scope.currentData() == "all" or self.selection_count > 0
        self.compare_btn.setEnabled(idle and dest_ok and scope_ok and bool(self.library_root))
        changes = bool(self.plan and not self.plan.error and self.plan.file_count)
        self.export_btn.setEnabled(idle and changes)
        self.mode.setEnabled(idle)
        self.scope.setEnabled(idle)
