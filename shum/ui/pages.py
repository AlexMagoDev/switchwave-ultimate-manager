"""Dashboard, Configurações and the pages of later stages."""

from __future__ import annotations

from datetime import datetime

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QCheckBox, QComboBox, QFileDialog, QFormLayout, QFrame, QGridLayout, QGroupBox, QHBoxLayout, QLabel, QLineEdit, QListWidget,
    QMessageBox, QProgressBar, QPushButton, QScrollArea, QSpinBox, QStackedWidget, QVBoxLayout, QWidget,
)

from pathlib import Path

from ..core.config import Settings
from ..i18n import language, localized_asset, tr, tr_live
from ..core.paths import format_size


def _title(text: str) -> QLabel:
    t = QLabel(tr_live(text))
    t.setObjectName("PageTitle")
    return t


class Card(QFrame):
    clicked = Signal(str)

    def __init__(self, label: str, code: str = ""):
        super().__init__()
        self.setObjectName("Card")
        self.code = code
        if code:
            self.setCursor(Qt.PointingHandCursor)
            self.setToolTip(tr("Clique para ver estas músicas na biblioteca"))
        self.value = QLabel("—")
        self.value.setObjectName("CardValue")
        lab = QLabel(label)
        lab.setObjectName("CardLabel")
        lab.setWordWrap(True)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(16, 12, 16, 12)
        lay.addWidget(self.value)
        lay.addWidget(lab)

    def mousePressEvent(self, ev):
        if self.code and ev.button() == Qt.LeftButton:
            self.clicked.emit(self.code)
        super().mousePressEvent(ev)


class DashboardPage(QWidget):
    scan_requested = Signal()
    cancel_requested = Signal()
    choose_library = Signal()
    open_filter = Signal(str)

    CARDS = [
        ("total", "Músicas na biblioteca", "*"),
        ("size", "Espaço ocupado", ""),
        ("video_size", "Espaço ocupado por vídeos", ""),
        ("errors", "Com erro (o jogo rejeita)", "sev:erro"),
        ("DIFICULDADES_INCOMPLETAS", "Sem as 4 dificuldades na guitarra", "DIFICULDADES_INCOMPLETAS"),
        ("SEM_VIDEO", "Sem vídeo", "SEM_VIDEO"),
        ("SEM_LETRA", "Sem letra", "SEM_LETRA"),
        ("SEM_CAPA", "Sem capa", "SEM_CAPA"),
        ("VIDEO_GRANDE", "Vídeos grandes", "VIDEO_GRANDE"),
        ("DUPLICADA", "Possíveis duplicatas", "DUPLICADA"),
        ("METADADOS_INCOMPLETOS", "Metadados incompletos", "METADADOS_INCOMPLETOS"),
        ("TEXTO_NAO_ASCII", "Títulos que o jogo não exibe certo", "TEXTO_NAO_ASCII"),
    ]

    def __init__(self):
        super().__init__()
        self.subtitle = QLabel("")
        self.subtitle.setObjectName("Muted")
        self.subtitle.setWordWrap(True)
        self.scan_btn = QPushButton(tr("Escanear biblioteca"))
        self.scan_btn.setObjectName("Primary")
        self.scan_btn.clicked.connect(self.scan_requested)
        self.cancel_btn = QPushButton(tr("Cancelar"))
        self.cancel_btn.clicked.connect(self.cancel_requested)
        self.cancel_btn.hide()
        self.choose_btn = QPushButton(tr("Escolher pasta da biblioteca"))
        self.choose_btn.clicked.connect(self.choose_library)
        self.progress = QProgressBar()
        self.progress.hide()
        self.status = QLabel("")
        self.status.setObjectName("Muted")
        self.note = QLabel(
            tr("O escaneamento apenas lê os arquivos: nada na sua biblioteca é criado, alterado, renomeado ou apagado.")
        )
        self.note.setObjectName("Muted")
        self.note.setWordWrap(True)

        grid = QGridLayout()
        grid.setSpacing(12)
        self.cards: dict[str, Card] = {}
        for i, (key, label, code) in enumerate(self.CARDS):
            card = Card(tr(label), code)
            card.clicked.connect(self.open_filter)
            self.cards[key] = card
            grid.addWidget(card, i // 4, i % 4)

        buttons = QHBoxLayout()
        buttons.addWidget(self.scan_btn)
        buttons.addWidget(self.cancel_btn)
        buttons.addWidget(self.choose_btn)
        buttons.addStretch()
        lay = QVBoxLayout(self)
        lay.setContentsMargins(40, 14, 40, 8)
        lay.setSpacing(10)
        self.heading = _title("Diagnóstico da biblioteca")
        lay.addWidget(self.heading)
        lay.addWidget(self.subtitle)
        lay.addLayout(buttons)
        lay.addWidget(self.progress)
        lay.addWidget(self.status)
        lay.addLayout(grid)
        lay.addWidget(self.note)
        lay.addStretch()

    def set_heading(self, text: str) -> None:
        self.heading.setText(text)

    def set_library(self, path: str) -> None:
        self.subtitle.setText(tr("Biblioteca: {0}").format(path) if path else tr("Nenhuma pasta de biblioteca escolhida ainda."))
        self.scan_btn.setEnabled(bool(path))

    def set_stats(self, st: dict | None) -> None:
        if not st:
            for c in self.cards.values():
                c.value.setText("—")
            return
        self.cards["total"].value.setText(str(st["total"]))
        self.cards["size"].value.setText(format_size(st["size"]))
        self.cards["video_size"].value.setText(format_size(st["video_size"]))
        self.cards["errors"].value.setText(str(st["errors"]))
        for k, n in st["counts"].items():
            if k in self.cards:
                self.cards[k].value.setText(str(n))
        last = st.get("last_scan")
        if last:
            when = datetime.fromtimestamp(last["started"]).strftime("%d/%m/%Y %H:%M")
            extra = " (cancelado)" if last["cancelled"] else ""
            self.status.setText(
                tr('Último escaneamento: {0}{1} — {2} músicas, {3} lidas, {4} sem mudanças, {5} removidas do catálogo, {6:.1f} s').format(when, extra, last['found'], last['found'] - last['reused'], last['reused'], last['removed'], last['seconds'])
            )

    def scanning(self, on: bool) -> None:
        self.scan_btn.setEnabled(not on)
        self.choose_btn.setEnabled(not on)
        self.cancel_btn.setVisible(on)
        self.progress.setVisible(on)
        if on:
            self.progress.setRange(0, 0)
            self.status.setText(tr("Procurando músicas…"))

    def scan_progress(self, n: int, name: str) -> None:
        self.status.setText(tr('{0} músicas lidas — {1}').format(n, name))


def md_html(text: str) -> str:
    """The few Markdown forms of apoio.md and ajuda.md as rich text: headings, bold, lists, links; the PIX key
    becomes a "copiar:" link (a click copies it)."""
    import html as _html
    import re as _re

    from ..i18n import charts_wording, language

    text = charts_wording(language(), text)  # the help speaks of charts too, like every other screen
    paras = []
    for block in text.strip().split("\n\n"):
        lines = block.strip().split("\n")
        if all(x.startswith("- ") for x in lines):
            items = "".join(f"<li style='margin-bottom:4px'>{_inline(x[2:])}</li>" for x in lines)
            paras.append(f"<ul style='margin:0 0 10px 0'>{items}</ul>")
            continue
        t = _inline(" ".join(lines))
        pix = _re.fullmatch(r"<b>((?:Chave|Clave) PIX[^<]*|PIX key[^<]*):</b> ([\w.+-]+@[\w-]+\.[\w.]+)", t)
        if pix:  # the PIX key (any of the three languages): a click copies it
            label, k = pix.groups()
            t = (f"<span style='font-size:17px'><b>{label}:</b></span> "
                 f"<a href='copiar:{k}' style='font-size:17px'><b>{k}</b></a>")
        if t.startswith("### "):
            paras.append(f"<h3 style='margin:8px 0 6px 0'>{t[4:]}</h3>")
        elif t.startswith("# "):
            paras.append(f"<h2 style='margin:0 0 6px 0'>{t[2:]}</h2>")
        else:
            paras.append(f"<p style='margin:0 0 12px 0; line-height:140%'>{t}</p>")
    return "".join(paras)


def _inline(text: str) -> str:
    import html as _html
    import re as _re

    t = _re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", _html.escape(text.strip()))
    return _re.sub(r"\[(.+?)\]\((https://[^)\s]+)\)",  # opens the site; the same size as the PIX key
                   r"<a href='\2' style='font-size:17px'><b>\1</b></a>", t)


def open_support_link(widget, url: str) -> None:
    """PIX key: copied (with a notice); Buy Me a Coffee and other sites: opened in the browser."""
    from PySide6.QtCore import QUrl
    from PySide6.QtGui import QDesktopServices, QGuiApplication

    if url.startswith("copiar:"):
        QGuiApplication.clipboard().setText(url[len("copiar:"):])
        toast = getattr(widget.window().parent() or widget.window(), "toast", None) or getattr(widget.window(), "toast", None)
        if toast:
            toast.show_message(tr("Chave PIX copiada: {0}").format(url[len("copiar:"):]), 3)
    else:
        QDesktopServices.openUrl(QUrl(url))


def show_privacy(parent) -> None:
    """The privacy notice (shum/assets/privacidade.md, the same text linked from the README)."""
    from PySide6.QtWidgets import QDialog, QTextBrowser

    dlg = QDialog(parent.window())
    dlg.setAttribute(Qt.WA_DeleteOnClose)
    dlg.setWindowTitle(tr("Privacidade — SwitchWave"))
    dlg.resize(760, 680)
    view = QTextBrowser(dlg)
    view.setStyleSheet("QTextBrowser { font-size: 15px; padding: 10px; }")
    view.setHtml(md_html(Path(localized_asset("privacidade.md")).read_text(encoding="utf-8")))
    QVBoxLayout(dlg).addWidget(view)
    dlg.show()


class SettingsPage(QWidget):
    saved = Signal(Settings)
    setup_requested = Signal()
    tour_requested = Signal()  # "Ver o tutorial de novo"
    update_requested = Signal()  # "Buscar atualizações do programa"

    def __init__(self, settings: Settings):
        super().__init__()
        self.settings = settings
        self.library = QLineEdit(settings.library_path)
        browse = QPushButton(tr("Procurar…"))
        browse.clicked.connect(self._browse)
        row = QHBoxLayout()
        row.addWidget(self.library, 1)
        row.addWidget(browse)
        self.video_mb = QSpinBox()
        self.video_mb.setRange(1, 2000)
        self.video_mb.setSuffix(" MB")
        self.video_mb.setValue(settings.large_video_mb)
        self.simulation = QCheckBox(tr("Modo de simulação: mostrar o que seria feito, sem gravar nada"))
        self.simulation.setChecked(settings.simulation)
        self.theme = QComboBox()
        self.theme.addItem(tr("Escuro"), "dark")
        self.theme.addItem(tr("Cinza"), "gray")
        self.theme.addItem(tr("Claro"), "light")
        self.theme.setCurrentIndex(max(0, self.theme.findData(settings.theme)))
        self.theme.setToolTip(tr("Ao trocar o tema o programa reinicia sozinho, para todas as telas mudarem juntas."))

        box = QGroupBox(tr("Biblioteca"))
        form = QFormLayout(box)
        form.addRow(tr("Pasta das músicas"), row)
        self.card_note = QLabel()
        self.card_note.setObjectName("Muted")
        self.card_note.setWordWrap(True)
        form.addRow("", self.card_note)
        box_safe = QGroupBox(tr("Jogo e segurança"))
        form_safe = QFormLayout(box_safe)
        from ..library.issues import GAMES

        self.game = QComboBox()
        for key, name in GAMES.items():
            self.game.addItem(tr(name), key)
        self.game.setCurrentIndex(max(0, self.game.findData(settings.game)))
        self.game.setToolTip(tr("Muda os avisos da biblioteca e o destino da exportação"))
        form_safe.addRow(tr("Jogo"), self.game)
        self.show_setup = QPushButton(tr("Mostrar os primeiros passos no Início"))
        self.show_setup.clicked.connect(lambda: self.setup_requested.emit())
        form_safe.addRow("", self.show_setup)
        self.show_tour = QPushButton(tr("Ver o tutorial de novo"))
        self.show_tour.clicked.connect(lambda: self.tour_requested.emit())
        form_safe.addRow("", self.show_tour)
        self.update_btn = QPushButton(tr("Buscar atualizações do programa"))
        self.update_btn.setObjectName("Primary")
        self.update_btn.setToolTip(tr("Procura uma versão nova do SwitchWave na página oficial do GitHub e atualiza"))
        self.update_btn.clicked.connect(lambda: self.update_requested.emit())
        form_safe.addRow("", self.update_btn)
        self.update_auto = QCheckBox(tr("Procurar e baixar atualizações sozinho ao abrir o programa"))
        self.update_auto.setChecked(settings.update_auto)
        form_safe.addRow("", self.update_auto)
        self.simulation.setParent(self)  # the simulation mode left the screen (the user's choice): always off
        self.simulation.setChecked(False)
        self.simulation.hide()
        box_video = QGroupBox(tr("Vídeos e processamento"))
        form_video = QFormLayout(box_video)
        form_video.addRow(tr("Considerar vídeo grande acima de"), self.video_mb)
        box2 = QGroupBox(tr("Aparência"))
        form2 = QFormLayout(box2)
        from ..i18n import LANGUAGES

        self.language = QComboBox()
        for code, label in LANGUAGES.items():
            self.language.addItem(label, code)
        self.language.setCurrentIndex(max(0, self.language.findData(settings.language or "pt")))
        self.language.setToolTip(tr("Ao trocar o idioma o programa reinicia sozinho."))
        form2.addRow(tr("Idioma"), self.language)
        form2.addRow(tr("Tema"), self.theme)
        self.scale = QComboBox()
        from ..core.config import screen_fit_scale

        for pct, label in ((0, tr("Automático ({0}% nesta tela)").format(screen_fit_scale())),
                           (100, tr("Normal (100%)")), (90, tr("Menor (90%)")), (80, tr("Bem menor (80%)")),
                           (70, tr("Mínimo (70%)"))):
            self.scale.addItem(label, pct)
        self.scale.setCurrentIndex(max(0, self.scale.findData(settings.ui_scale)))
        self.scale.setToolTip(tr("Automático mede a sua tela e escolhe o tamanho que cabe melhor. Num monitor pequeno, "
                                 "um tamanho menor faz caber mais coisa em cada tela."))
        form2.addRow(tr("Tamanho das telas"), self.scale)
        self.gender = QComboBox()
        self.gender.addItem(tr("Masculino (Bem-vindo)"), "m")
        self.gender.addItem(tr("Feminino (Bem-vinda)"), "f")
        self.gender.setCurrentIndex(max(0, self.gender.findData(settings.greeting_gender)))
        self.gender.setToolTip(tr("As frases de boas-vindas do Início, no masculino ou no feminino."))
        form2.addRow(tr("Frases do Início"), self.gender)
        if language() == "en":  # English greetings have no gender
            form2.setRowVisible(self.gender, False)
        self.intro = QCheckBox(tr("Animação da palheta ao abrir o programa"))
        self.intro.setChecked(settings.intro)
        self.intro_sound = QCheckBox(tr("Solo de guitarra junto com a animação"))
        self.intro_sound.setChecked(settings.intro_sound)
        self.intro_sound.setEnabled(settings.intro)
        self.intro.toggled.connect(self.intro_sound.setEnabled)
        # which sounds the tasks make (start: going up, end: going down), with a button to hear them first
        self.sound_style = QComboBox()
        for key, label in (("suave", "Suave"), ("guitarra", "Guitarra"), ("sino", "Sino"), ("off", "Desligado")):
            self.sound_style.addItem(tr(label), key)
        self.sound_style.setCurrentIndex(max(0, self.sound_style.findData(
            settings.sound_style if settings.sounds else "off")))
        self.sound_style.setToolTip(tr("O som de quando uma tarefa ou download começa (sobe) e termina (desce)"))
        hear = QPushButton(tr("Ouvir"))
        hear.setToolTip(tr("Toca o som de começo e, logo depois, o de fim"))
        hear.clicked.connect(self._hear_sounds)
        self.sound_style.currentIndexChanged.connect(lambda _: hear.setEnabled(self.sound_style.currentData() != "off"))
        hear.setEnabled(self.sound_style.currentData() != "off")
        snd = QHBoxLayout()
        snd.addWidget(self.sound_style)
        snd.addWidget(hear)
        snd.addStretch(1)
        self.sounds = self.sound_style  # (older name)
        form2.addRow("", self.intro)
        form2.addRow("", self.intro_sound)
        form2.addRow(tr("Sons das tarefas"), snd)
        about = QGroupBox(tr("Sobre o SwitchWave"))
        al = QVBoxLayout(about)
        from .design import asset

        # the same text as the top of the README on GitHub (shum/assets/apoio.md)
        support = QLabel(md_html(Path(localized_asset("apoio.md")).read_text(encoding="utf-8")))
        support.setTextFormat(Qt.RichText)
        support.setOpenExternalLinks(False)
        support.linkActivated.connect(self._support_link)
        support.setWordWrap(True)
        support.setTextInteractionFlags(Qt.TextBrowserInteraction)  # links clickable, text selectable
        support.setStyleSheet("font-size: 15px;")
        al.addWidget(support)
        from .. import AUTHOR, OFFICIAL_PAGE, __version__

        # the signature: who made it and the one official page (copies from elsewhere may have been changed)
        sign = QLabel(tr("<b>SwitchWave {0}</b> · feito por <b>{1}</b><br>Página oficial: <a href='{2}'>{3}</a><br>"
                         "Baixe o SwitchWave só por essa página: cópias de outros lugares podem ter sido modificadas. "
                         "A atualização automática só aceita arquivos dela, conferidos.")
                      .format(__version__, AUTHOR, OFFICIAL_PAGE, OFFICIAL_PAGE.removeprefix("https://")))
        sign.setTextFormat(Qt.RichText)
        sign.setOpenExternalLinks(False)
        sign.linkActivated.connect(self._support_link)
        sign.setWordWrap(True)
        sign.setTextInteractionFlags(Qt.TextBrowserInteraction)
        sign.setStyleSheet("font-size: 14px; padding-top: 10px;")
        al.addWidget(sign)
        legal = QLabel(tr("<b>Aviso legal:</b> o SwitchWave é contra a pirataria. Ele não inclui nem distribui nenhum "
                          "conteúdo: é uma ferramenta para buscar, baixar e organizar charts que a comunidade publica em "
                          "fontes públicas. Cada pessoa é responsável pelo que baixa e deve respeitar os termos de cada "
                          "fonte e os direitos autorais. Projeto independente, sem ligação com nenhuma empresa, marca ou "
                          "serviço."))
        legal.setTextFormat(Qt.RichText)
        legal.setWordWrap(True)
        legal.setObjectName("Muted")
        legal.setStyleSheet("font-size: 13px; padding-top: 6px;")
        al.addWidget(legal)
        self.privacy = QLabel(tr("<b>Privacidade:</b> o SwitchWave não coleta os seus dados. <a href='privacidade'>Ver o que fica "
                                 "no seu computador e o que vai para a internet (LGPD)</a>"))
        self.privacy.setTextFormat(Qt.RichText)
        self.privacy.setWordWrap(True)
        self.privacy.setStyleSheet("font-size: 13px; padding-top: 6px;")
        self.privacy.linkActivated.connect(lambda _: show_privacy(self))
        al.addWidget(self.privacy)
        save = QPushButton(tr("Aplicar configurações"))
        save.setObjectName("Primary")
        save.clicked.connect(self._save)
        # Categories hold only settings that really exist; options of a page stay on that page.
        self.categories = QListWidget()
        self.categories.setObjectName("SettingsNav")
        self.categories.setFixedWidth(210)
        self.sections = QStackedWidget()
        for name, boxes, note in (
                (tr("Sobre o SwitchWave"), [about], ""),  # first, and where Configurações always opens
                (tr("Geral"), [box_safe], ""),
                (tr("Biblioteca"), [box], ""),
                (tr("Aparência"), [box2], ""),
                (tr("Vídeos e processamento"), [box_video],
                 tr("Formato e qualidade de cada conversão são escolhidos na tela Vídeos e Compressão. As conversões "
                    "se ajustam sozinhas: quando o PC está ocupado elas cedem a vez, e voltam à velocidade total "
                    "quando ele libera."))):
            self.categories.addItem(name)
            page = QWidget()
            pl = QVBoxLayout(page)
            pl.setContentsMargins(0, 0, 0, 0)
            for b in boxes:
                pl.addWidget(b)
            if note:
                n = QLabel(note)
                n.setObjectName("Muted")
                n.setWordWrap(True)
                pl.addWidget(n)
            pl.addStretch()
            scroll = QScrollArea()
            scroll.setWidgetResizable(True)
            scroll.setFrameShape(QFrame.NoFrame)
            scroll.setWidget(page)
            self.sections.addWidget(scroll)
        self.categories.currentRowChanged.connect(self.sections.setCurrentIndex)
        # nothing to apply in tr("Sobre o SwitchWave"): no button there
        self.categories.currentRowChanged.connect(
            lambda r: save.setVisible(r != 0))
        self.categories.setCurrentRow(0)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(40, 14, 40, 8)
        top = QHBoxLayout()  # the button beside the title: always in sight, whatever the category's length
        top.addWidget(_title(tr("Configurações")))
        top.addStretch(1)
        save.setToolTip(tr("Salva e aplica todas as categorias de uma vez"))
        top.addWidget(save)
        lay.addLayout(top)
        body = QHBoxLayout()
        body.setSpacing(24)
        body.addWidget(self.categories)
        body.addWidget(self.sections, 1)
        lay.addLayout(body, 1)

    def showEvent(self, e) -> None:  # noqa: N802 (Qt)
        super().showEvent(e)
        if not getattr(self, "_asked", False):  # opened from the menu: always "Sobre o SwitchWave"
            self.categories.setCurrentRow(0)
        self._asked = False

    def show_category(self, name: str) -> None:
        self._asked = not self.isVisible()  # another tab sent the user to a category: it stays open there
        for i in range(self.categories.count()):
            if self.categories.item(i).text() in (name, tr_live(name)):
                self.categories.setCurrentRow(i)

    def _support_link(self, url: str) -> None:
        open_support_link(self, url)

    def _hear_sounds(self) -> None:
        """Plays the chosen style's start sound, then its end sound (whatever is saved now)."""
        from PySide6.QtCore import QTimer, QUrl
        from PySide6.QtMultimedia import QSoundEffect

        from .design import asset

        style = self.sound_style.currentData()
        if style == "off":
            return
        suffix = "" if style == "suave" else f"_{style}"
        self._preview = []
        for i, kind in enumerate(("start", "end")):
            s = QSoundEffect(self)
            s.setSource(QUrl.fromLocalFile(asset("sounds", f"task_{kind}{suffix}.wav")))
            s.setVolume(0.55)
            self._preview.append(s)
            QTimer.singleShot(150 + 900 * i, s.play)

    def show_card(self, on: bool, songs: str) -> None:
        self.card_note.setVisible(on)
        self.card_note.setText(
            tr("✓ Cartão SD do Switch conectado: o programa está usando {0}. A pasta acima volta a valer quando ele "
               "for retirado.").format(songs) if songs else
            tr("Recomendado: coloque o cartão SD do Switch no PC. O programa acha as músicas sozinho e salva direto nele, "
               "sem copiar nada depois."))

    def _browse(self) -> None:
        d = QFileDialog.getExistingDirectory(self, tr("Escolha a pasta das músicas"), self.library.text())
        if d and d != self.library.text():
            self.library.setText(d)
            self._save()  # a new folder counts at once: it is read and the number of songs found is shown

    def _save(self) -> None:
        from pathlib import Path

        path = self.library.text().strip()
        if path and not Path(path).is_dir():
            QMessageBox.warning(self, tr("Pasta inválida"), tr("A pasta informada não existe."))
            return
        self.settings.library_path = str(Path(path)) if path else ""
        self.settings.large_video_mb = self.video_mb.value()
        self.settings.simulation = False
        self.settings.game = self.game.currentData()
        new_theme = self.settings.theme != self.theme.currentData()
        new_lang = (self.settings.language or "pt") != self.language.currentData()
        self.settings.language = self.language.currentData()
        new_theme = new_theme or new_lang  # either reopens the program, so every screen changes together
        self.settings.theme = self.theme.currentData()
        self.settings.ui_scale = self.scale.currentData() or 0
        self.settings.intro = self.intro.isChecked()
        self.settings.greeting_gender = self.gender.currentData()
        self.settings.intro_sound = self.intro_sound.isChecked()
        style = self.sound_style.currentData()
        self.settings.sounds = style != "off"
        self.settings.update_auto = self.update_auto.isChecked()
        if style != "off":
            self.settings.sound_style = style
        self.settings.save()
        self.saved.emit(self.settings)
        if not new_theme:  # a new theme reopens the program at once: no box to click in between
            QMessageBox.information(self, tr("Configurações"), tr("Configurações salvas."))


class PlannedPage(QWidget):
    """A section of a later stage: says so plainly, with no controls that pretend to work."""

    def __init__(self, title: str, stage: int, items: list[str]):
        super().__init__()
        lay = QVBoxLayout(self)
        lay.setContentsMargins(40, 14, 40, 8)
        lay.addWidget(_title(title))
        badge = QLabel(tr('Ainda não implementado — previsto para a Etapa {0} (ver ROADMAP.md).').format(stage))
        badge.setObjectName("Muted")
        lay.addWidget(badge)
        card = QFrame()
        card.setObjectName("Card")
        cl = QVBoxLayout(card)
        cl.setContentsMargins(18, 14, 18, 14)
        cl.addWidget(QLabel(tr("O que esta área vai fazer:")))
        for it in items:
            lab = QLabel("•  " + it)
            lab.setWordWrap(True)
            cl.addWidget(lab)
        lay.addWidget(card)
        lay.addStretch()
