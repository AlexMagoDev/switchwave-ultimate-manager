"""'Histórico': every batch of changes the program made, and the files of each (read only, no undo)."""

from __future__ import annotations

from ..i18n import tr, tr_live

import html
from datetime import datetime
from pathlib import Path

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QAbstractItemView, QHBoxLayout, QHeaderView, QLabel, QMessageBox, QPushButton, QSplitter, QTableWidget,
    QTableWidgetItem, QTextBrowser, QVBoxLayout, QWidget,
)

from ..core.safewrite import Journal
from .widgets import sortable


class HistoryPage(QWidget):
    restored = Signal()

    def __init__(self, journal: Journal):
        super().__init__()
        self.journal = journal
        self.batches = []
        title = QLabel(tr("Histórico"))
        title.setObjectName("PageTitle")
        note = QLabel(tr("Tudo o que o programa mudou nas suas músicas. Clique numa linha para ver os arquivos."))
        note.setObjectName("Muted")
        note.setWordWrap(True)
        self.table = QTableWidget(0, 4)
        sortable(self.table, lambda: [self.batches])
        self.table.setHorizontalHeaderLabels([tr_live(c) for c in ("Data", "Descrição", "Arquivos", "Situação")])
        self.table.verticalHeader().hide()
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SingleSelection)
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.Interactive)
        for col, w in enumerate((150, 400, 80, 100)):
            self.table.setColumnWidth(col, w)
        from .widgets import FitColumns

        self._fit = FitColumns(self.table, {1: 1}, minimum=200)  # Descrição takes what is left: no sideways bar
        self.table.setWordWrap(False)
        self.table.setTextElideMode(Qt.ElideRight)  # a long description ends in "…"; the whole one is in its tip
        self.table.itemSelectionChanged.connect(self._details)
        self.details = QTextBrowser()
        split = QSplitter(Qt.Vertical)
        split.addWidget(self.table)
        split.addWidget(self.details)
        split.setStretchFactor(0, 3)  # the list gets most of the room; what changed, below it
        split.setStretchFactor(1, 1)
        split.setSizes([600, 200])
        lay = QVBoxLayout(self)
        lay.setContentsMargins(40, 14, 40, 8)
        lay.addWidget(title)
        lay.addWidget(note)
        self._head = (lay, title, note)
        lay.addWidget(split, 1)
        self.refresh()

    def embed(self) -> None:
        """Shown as a tab of another page: no title of its own, one short line, no page margins."""
        lay, title, note = self._head
        lay.setContentsMargins(0, 8, 0, 0)
        title.hide()
        note.setText(tr("Tudo o que o programa mudou. Clique numa linha para ver os arquivos."))

    def refresh(self) -> None:
        self.batches = self.journal.batches()
        self.table.setRowCount(len(self.batches))
        for r, b in enumerate(self.batches):
            state = tr("Feito") + (f" · {b.failed} falha(s)" if b.failed else "")
            vals = (datetime.fromtimestamp(b.created).strftime("%d/%m/%Y %H:%M"), b.description, str(b.count), state)
            for c, v in enumerate(vals):
                it = QTableWidgetItem(v)
                it.setToolTip(v)
                self.table.setItem(r, c, it)
        self.details.setHtml(tr("<p>Escolha uma linha para ver os arquivos mudados.</p>") if self.batches else
                             tr("<p>Nenhuma alteração feita ainda.</p>"))

    def _selected(self):
        rows = self.table.selectionModel().selectedRows()
        return self.batches[rows[0].row()] if rows else None

    def _details(self) -> None:
        b = self._selected()
        if not b:
            return
        e = html.escape
        items = "".join(
            f"<li>{e(Path(c['file']).parent.name)}/{e(Path(c['file']).name)} — {e(c['description'])}</li>"
            for c in self.journal.changes(b.id))
        self.details.setHtml(f"<b>{e(b.description)}</b><ul>{items}</ul>")
