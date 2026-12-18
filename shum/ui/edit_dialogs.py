"""Metadata editing and the Japanese-title fix: preview first, write only on confirmation."""

from __future__ import annotations

from ..i18n import tr, tr_live

import html

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QAbstractItemView, QDialog, QDialogButtonBox, QFormLayout, QHeaderView, QLabel, QLineEdit, QTableWidget,
    QTableWidgetItem, QTextBrowser, QVBoxLayout,
)

from ..library.edit import EDITABLE, LABELS_PT, IniPlan, plan_ini_edit, plan_title_fix
from ..matching.japanese import ORIGINAL_ARTIST_KEY, ORIGINAL_NAME_KEY, ROMAJI_SOURCE_KEY, needs_fix


def plans_html(plans: list[IniPlan], simulate: bool) -> str:
    e = html.escape
    rows = []
    for p in plans:
        if p.error:
            rows.append(f"<tr><td>{e(p.song_label)}</td><td colspan=3 style='color:#ff5d5d'>{e(p.error)}</td></tr>")
        for k, v in p.changes.items():
            rows.append(f"<tr><td>{e(p.song_label)}</td><td>{e(LABELS_PT.get(k, k))}</td>"
                        f"<td>{e(p.old_values.get(k, '') or '—')}</td><td><b>{e(v)}</b></td></tr>")
    head = ("<p><b>Modo de simulação ligado:</b> nada será gravado.</p>" if simulate else
            "<p>Só o song.ini é alterado; pastas não são renomeadas.</p>")
    created = sum(1 for p in plans if p.changes and p.old_sha1 is None)
    if created:
        head += f"<p>{created} música(s) não têm song.ini: um novo será criado.</p>"
    return head + (tr("<table cellpadding=4><tr><th align=left>Música</th><th align=left>Campo</th>"
                   "<th align=left>Atual</th><th align=left>Novo</th></tr>") + "".join(rows) + "</table>")


class ConfirmDialog(QDialog):
    def __init__(self, parent, title: str, plans: list[IniPlan], simulate: bool):
        super().__init__(parent)
        self.setWindowTitle(title)
        self.resize(760, 460)
        view = QTextBrowser()
        view.setHtml(plans_html(plans, simulate))
        n = sum(1 for p in plans if p.changes and not p.error)
        buttons = QDialogButtonBox()
        ok = buttons.addButton(("Simular" if simulate else "Aplicar") + f" ({n})", QDialogButtonBox.AcceptRole)
        ok.setObjectName("Primary")
        ok.setEnabled(n > 0)
        buttons.addButton(tr("Cancelar"), QDialogButtonBox.RejectRole)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        lay = QVBoxLayout(self)
        lay.addWidget(view)
        lay.addWidget(buttons)


class EditMetadataDialog(QDialog):
    def __init__(self, parent, song: dict):
        super().__init__(parent)
        self.song = song
        self.setWindowTitle(tr("Editar metadados"))
        self.fields: dict[str, QLineEdit] = {}
        form = QFormLayout()
        current = {"name": song["name"], "artist": song["artist"], "album": song["album"], "year": song["year"],
                   "genre": song["genre"], "charter": song["charter"]}
        for k in EDITABLE:
            w = QLineEdit(current[k])
            self.fields[k] = w
            form.addRow(LABELS_PT[k], w)
        info = QLabel(tr("Você verá uma prévia antes de gravar."))
        info.setObjectName("Muted")
        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.button(QDialogButtonBox.Ok).setText(tr("Ver prévia"))
        buttons.button(QDialogButtonBox.Cancel).setText(tr("Cancelar"))
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        lay = QVBoxLayout(self)
        lay.addWidget(QLabel(f"<b>{html.escape(song['folder_name'])}</b>"))
        lay.addLayout(form)
        lay.addWidget(info)
        lay.addWidget(buttons)
        self.resize(520, 0)

    def plan(self) -> IniPlan:
        changes = {k: w.text().strip() for k, w in self.fields.items()}
        current = {"name": self.song["name"], "artist": self.song["artist"], "album": self.song["album"],
                   "year": self.song["year"], "genre": self.song["genre"], "charter": self.song["charter"]}
        return plan_ini_edit(self.song["folder"], {k: v for k, v in changes.items() if v != current[k]})


class TitleFixDialog(QDialog):
    """Lists songs whose title the game would show as '?', with the proposed in-game name
    in an editable cell (automatic romaji can be wrong)."""

    COLS = ("Pasta", "Título original", "Nome no jogo", "Artista original", "Artista no jogo", "Observação")

    def __init__(self, parent, songs: list[dict]):
        super().__init__(parent)
        self.setWindowTitle(tr("Tornar títulos legíveis no jogo"))
        self.resize(1100, 560)
        self.rows: list[tuple[dict, IniPlan]] = []
        for s in songs:
            p = plan_title_fix(s)
            if p and p.changes:
                self.rows.append((s, p))
        self.table = QTableWidget(len(self.rows), len(self.COLS))
        self.table.setHorizontalHeaderLabels([tr_live(c) for c in self.COLS])
        self.table.verticalHeader().hide()
        self.table.setSelectionMode(QAbstractItemView.NoSelection)
        for r, (s, p) in enumerate(self.rows):
            vals = [s["folder_name"], p.changes.get(ORIGINAL_NAME_KEY, s["name"]), p.changes.get("name", s["name"]),
                    p.changes.get(ORIGINAL_ARTIST_KEY, s["artist"]), p.changes.get("artist", s["artist"]), p.note]
            for c, v in enumerate(vals):
                it = QTableWidgetItem(v)
                if c not in (2, 4):
                    it.setFlags(it.flags() & ~Qt.ItemIsEditable)
                self.table.setItem(r, c, it)
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        intro = QLabel(
            tr("O Switch Hero mostra kanji e kana como '?'. O nome em romaji vai para o campo exibido pelo jogo e o "
            "original fica guardado no song.ini, para o programa continuar encontrando vídeos, letras e charts. "
            "Pastas não são renomeadas (suas pontuações continuam valendo). Clique duas vezes em "
            "'Nome no jogo' para corrigir. Romaji automático pode errar: confira.")
        )
        intro.setWordWrap(True)
        if not self.rows:
            intro.setText(tr("Nenhuma das músicas escolhidas precisa de correção (ou já foram corrigidas)."))
        buttons = QDialogButtonBox()
        ok = buttons.addButton(tr('Ver prévia ({0})').format(len(self.rows)), QDialogButtonBox.AcceptRole)
        ok.setEnabled(bool(self.rows))
        buttons.addButton(tr("Cancelar"), QDialogButtonBox.RejectRole)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        lay = QVBoxLayout(self)
        lay.addWidget(intro)
        lay.addWidget(self.table, 1)
        lay.addWidget(buttons)

    def plans(self) -> list[IniPlan]:
        out = []
        for r, (s, p) in enumerate(self.rows):
            changes = dict(p.changes)
            edited = False
            for col, key in ((2, "name"), (4, "artist")):
                text = self.table.item(r, col).text().strip()
                if key in changes and text != changes[key]:
                    changes[key], edited = text, True
            if edited:
                changes[ROMAJI_SOURCE_KEY] = "manual"
            bad = [changes[k] for k in ("name", "artist") if k in changes and (not changes[k] or needs_fix(changes[k]))]
            plan = plan_ini_edit(s["folder"], changes, p.note)
            if bad:
                plan.error = "o nome no jogo ainda tem caracteres que o jogo não mostra (ou está vazio)"
            out.append(plan)
        return out
