"""Qt style sheets of the SwitchWave design system (dark by default, light optional).

Colours come from `design.COLORS`; `PALETTES`/`color()` keep the short keys the pages already use
(erro/aviso/info/ok/muted…)."""

from __future__ import annotations

from .design import COLORS, FONT_FALLBACK, FONT_FAMILY, RADIUS, TYPE, asset


def _rgba(hex_color: str, alpha: float) -> str:
    h = hex_color.lstrip("#")
    r, g, b = int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)
    return f"rgba({r}, {g}, {b}, {int(alpha * 255)})"


def _solid(hex_color: str, alpha: float, under: str) -> str:
    """The colour `hex_color` at `alpha` over `under`, as one solid colour: what is behind never shows through."""
    a, b = hex_color.lstrip("#"), under.lstrip("#")
    mix = [round(int(a[i:i + 2], 16) * alpha + int(b[i:i + 2], 16) * (1 - alpha)) for i in (0, 2, 4)]
    return "#" + "".join(f"{v:02X}" for v in mix)


def _legacy(c: dict) -> dict:
    return {
        "bg": c["bg"], "panel": c["surface"], "panel2": c["surface2"], "text": c["text"], "muted": c["text2"],
        "accent": c["violet"], "accent2": c["sakura"], "border": c["border"], "sel": c["primary"],
        "erro": c["error"], "aviso": c["warning"], "info": c["wave"], "ok": c["success"],
    }


PALETTES = {name: _legacy(c) for name, c in COLORS.items()}


def color(theme: str, key: str) -> str:
    return PALETTES.get(theme, PALETTES["dark"])[key]


def _chevron(name: str, color_hex: str) -> str:
    """Path of a Lucide chevron in one colour, drawn a little bolder than the other icons so the arrows of the
    columns, the lists and the folded help stand out (style sheets need a file)."""
    import tempfile
    from pathlib import Path

    folder = Path(tempfile.gettempdir()) / "SwitchWave-ui"  # always the same path: the style sheet stays equal
    folder.mkdir(exist_ok=True)
    dest = folder / f"{name}-{color_hex.lstrip('#')}-b.svg"
    if not dest.exists():
        svg = Path(asset("icons", f"{name}.svg")).read_bytes().replace(b"currentColor", color_hex.encode())
        dest.write_bytes(svg.replace(b'stroke-width="2"', b'stroke-width="2.8"'))
    return dest.as_posix()


def stylesheet(name: str) -> str:
    c = COLORS.get(name, COLORS["dark"])
    # Qt draws its "up-arrow" for A→Z: shown as a chevron pointing down (first click), up for Z→A
    down, up = _chevron("chevron-up", c["primary2"]), _chevron("chevron-down", c["primary2"])
    # a button that undoes: background, border, text, background under the mouse
    undo = {"light": ("#FDE7EF", "#BE1D5C", "#9D174D", "#FBD3E1"),
            "gray": ("#5E3F4B", "#F0508C", "#FFD0E0", "#6E4A58")}.get(name, ("#3D1730", "#EE4785", "#FBA9C9", "#501E3E"))
    combo = _chevron("chevron-down", c["text2"])
    dark = name != "light"
    r = RADIUS
    t = TYPE
    # solid (the same tone as before over the page): lists, tables, cards and fields never show what is behind
    surface = _solid(c["surface"], 0.55 if dark else 1.0, c["bg"])
    surface_hi = _solid(c["surface2"], 0.85 if dark else 1.0, c["bg"])
    field = _solid(c["surface"], 0.65 if dark else 1.0, c["bg"])
    sel = _rgba(c["primary"], 0.55 if dark else 0.18)
    box_edge = _solid(c["text2"], 0.75, c["surface"])  # tick boxes stand out on every theme (≥ 3:1)
    check = asset("icons", "check-white.svg").replace(chr(92), "/")
    grad = f"qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 {c['primary']}, stop:1 {c['primary2']})"
    smooth = _rgba(c["primary2"], 0.7)  # a drawn (anti-aliased) edge hides the stepped corners of the rounded fill
    # buttons stand out from the page: lighter on top, a darker lip at the bottom (QSS has no box-shadow)
    raised = (f"qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 {_rgba(c['surface2'], 1.0)}, "
              f"stop:1 {_rgba(c['surface2'], 0.75 if dark else 0.9)})")
    raised_hover = (f"qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 {_rgba(c['primary2'], 0.30)}, "
                    f"stop:1 {_rgba(c['surface2'], 1.0)})")
    edge_hi = _rgba("#FFFFFF", 0.14 if dark else 0.9)
    edge_lo = _rgba("#000000", 0.45 if dark else 0.18)
    grad_hover = f"qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 {c['primary2']}, stop:1 {c['primary']})"  # white text stays ≥4.5:1
    return f"""
    * {{ font-family: '{FONT_FAMILY}', '{FONT_FALLBACK}'; }}
    QWidget {{ color: {c['text']}; font-size: {t['body']}px; }}
    QMainWindow, QDialog, QMessageBox, QFileDialog {{ background: {c['bg']}; }}
    QWidget#MainArea, QStackedWidget, QScrollArea, QScrollArea > QWidget > QWidget {{ background: transparent; }}
    QToolTip {{ background: {c['surface2']}; color: {c['text']}; border: 1px solid {c['border']};
               border-radius: {r['sm']}px; padding: 5px 8px; }}

    /* ---------- sidebar */
    QFrame#Sidebar {{ background: {c['sidebar']}; border-right: 1px solid {_rgba(c['border'], 0.7)}; }}
    QFrame#Sidebar QLabel {{ background: transparent; }}
    QLabel#NavSection {{ color: {c['text2']}; font-size: {t['small']}px; font-weight: 600; padding: 2px 14px; }}
    QFrame#NavLine {{ background: {_rgba(c['border'], 0.8)}; max-height: 1px; min-height: 1px; border: none; }}
    QPushButton#NavItem {{ background: transparent; border: 1px solid transparent; border-radius: {r['md']}px; color: {c['text2']};
                          text-align: left; padding: 9px 12px; font-size: {t['body'] + 1}px; font-weight: 500; }}
    QPushButton#NavItem:hover {{ background: {_rgba(c['surface2'], 0.75)}; color: {c['text']}; }}
    QPushButton#NavItem:checked {{ background: {grad}; color: #FFFFFF; border: 1px solid {smooth}; }}
    QPushButton#NavItem:focus {{ border: 1px solid {c['violet']}; }}
    QListWidget#SettingsNav {{ background: transparent; border: none; outline: none; }}
    QListWidget#SettingsNav::item {{ padding: 9px 12px; border-radius: {r['md']}px; color: {c['text2']}; }}
    QListWidget#SettingsNav::item:hover {{ background: {_rgba(c['surface2'], 0.75)}; color: {c['text']}; }}
    QListWidget#SettingsNav::item:selected {{ background: {grad}; color: #FFFFFF; }}
    QPushButton#Collapse {{ background: transparent; border: none; border-radius: {r['md']}px; padding: 6px; }}
    QPushButton#Collapse:hover {{ background: {_rgba(c['surface2'], 0.75)}; }}
    QPushButton#PinMenu {{ background: {_rgba(c['surface2'], 0.55)}; border: 1px solid {_rgba(c['border'], 0.9)};
        border-radius: {r['md']}px; padding: 6px 10px; color: {c['text']}; font-weight: 600; }}
    QPushButton#PinMenu:hover {{ background: {_rgba(c['surface2'], 0.95)}; border-color: {c['violet']}; }}

    /* ---------- top bar and task bar */
    QLineEdit#GlobalSearch {{ background: {_rgba(c['surface'], 0.6 if dark else 1.0)}; border: 1px solid {_rgba(c['border'], 0.9)};
                             border-radius: 14px; padding: 6px 14px; font-size: {t['body'] + 1}px; }}
    QLineEdit#GlobalSearch:focus {{ border-color: {c['primary2']}; }}
    QFrame#TaskBar {{ background: {_rgba(c['surface'], 0.6 if dark else 1.0)}; border: 1px solid {_rgba(c['border'], 0.9)};
                     border-radius: {r['lg'] + 2}px; }}
    QFrame#TaskBar:hover {{ border-color: {c['primary2']}; }}
    QFrame#TaskBar QLabel {{ background: transparent; }}
    QLabel#TaskIcon {{ background: {_rgba(c['primary'], 0.35)}; border-radius: {r['md']}px; }}
    QProgressBar#TaskProgress {{ background: {_rgba(c['border'], 0.6)}; border: none; border-radius: 4px; max-height: 8px; min-height: 8px; }}
    QProgressBar#TaskProgress::chunk {{ background: {grad}; border-radius: 4px; }}

    /* ---------- home */
    QLabel#Display {{ font-size: {t['display']}px; font-weight: 700; background: transparent; }}
    QLabel#Lead {{ font-size: {t['body'] + 2}px; color: {c['text2']}; background: transparent; }}
    QLabel#SectionTitle {{ font-size: {t['section'] + 2}px; font-weight: 700; background: transparent; }}
    QFrame#QuickCard {{ background: {_rgba(c['surface'], 0.62 if dark else 1.0)}; border: 1px solid {_rgba(c['border'], 0.95)};
                       border-radius: {r['lg']}px; }}
    QFrame#QuickCard:hover {{ background: {_rgba(c['surface2'], 0.9 if dark else 1.0)}; border-color: {c['primary2']}; }}
    QFrame#QuickCard QLabel {{ background: transparent; }}
    QLabel#QuickTitle {{ font-size: {t['card'] + 1}px; font-weight: 600; }}
    QLabel#QuickText {{ color: {c['text2']}; font-size: {t['body'] - 1}px; }}
    QFrame#SongTile QLabel {{ background: transparent; }}
    QLabel#TileTitle {{ font-size: {t['body'] + 1}px; font-weight: 600; }}
    QLabel#TileSub {{ color: {c['text2']}; font-size: {t['body'] - 1}px; }}
    QFrame#Segmented {{ background: {_rgba(c['surface'], 0.6 if dark else 1.0)}; border: 1px solid {_rgba(c['border'], 0.9)};
                       border-radius: {r['lg']}px; }}
    QPushButton#Chip {{ background: transparent; border: none; border-radius: {r['md']}px; padding: 6px 18px; color: {c['text2']}; font-weight: 500;
        border: 1px solid transparent; }}
    QPushButton#Chip:hover {{ color: {c['text']}; }}
    QPushButton#Chip:checked {{ background: {grad}; color: #FFFFFF; border: 1px solid {smooth}; }}
    QPushButton#Link {{ background: transparent; border: none; color: {c['violet'] if dark else c['primary']}; padding: 4px 2px; font-weight: 600; }}
    QPushButton#Link:hover {{ color: {c['sakura']}; }}
    QFrame#Callout {{ background: {_rgba(c['surface'], 0.6 if dark else 1.0)}; border: 1px solid {_rgba(c['border'], 0.9)};
                     border-radius: {r['lg']}px; }}
    QFrame#Callout QLabel {{ background: transparent; }}

    /* ---------- generic page parts (all pages) */
    QLabel#PageTitle {{ font-size: {t['page']}px; font-weight: 700; background: transparent; }}
    QLabel#Muted {{ color: {c['text2']}; background: transparent; }}
    QLabel {{ background: transparent; }}
    QFrame#Card {{ background: {surface}; border: 1px solid {_rgba(c['border'], 0.9)}; border-radius: {r['lg']}px; }}
    QFrame#Card:hover {{ border-color: {_rgba(c['primary2'], 0.8)}; }}
    QFrame#Card QLabel {{ background: transparent; }}
    QLabel#CardValue {{ font-size: {t['section'] + 4}px; font-weight: 700; }}
    QLabel#CardLabel {{ color: {c['text2']}; }}

    QPushButton {{ background: {raised}; border: 1px solid {c['border']}; border-top-color: {edge_hi};
                  border-bottom: {2 if dark else 1}px solid {edge_lo}; border-radius: {r['md']}px;
                  padding: 8px 16px; color: {c['text']}; font-weight: 500; }}
    QPushButton:hover {{ border-color: {c['primary2']}; border-bottom-color: {c['primary']}; background: {raised_hover}; }}
    QPushButton:pressed {{ background: {_rgba(c['primary'], 0.45)}; }}
    QPushButton:focus {{ border-color: {c['violet']}; }}
    QPushButton:disabled {{ color: {c['disabled']}; border-color: {_rgba(c['border'], 0.5)};
                           background: {_rgba(c['surface'], 0.35) if dark else c['surface2']}; }}
    QPushButton#Primary {{ background: {grad}; color: #FFFFFF; border: 1px solid {smooth}; border-bottom: 2px solid {edge_lo};
                          font-weight: 600; }}
    QPushButton#Primary:hover {{ background: {grad_hover}; }}
    QPushButton#Primary:pressed {{ background: {c['primary']}; }}
    QPushButton#Primary:disabled {{ background: {_rgba(c['surface2'], 0.6)}; color: {c['disabled']}; }}
    QPushButton#Primary[undo="true"] {{ background: {undo[0]}; color: {undo[2]}; border: 1px solid {undo[1]}; }}
    QPushButton#Primary[undo="true"]:hover {{ background: {undo[3]}; }}
    QPushButton#Ghost {{ background: transparent; border: 1px solid transparent; color: {c['text2']}; font-weight: 500; }}
    QPushButton#Ghost:hover {{ background: {_rgba(c['surface2'], 0.7)}; border-color: {c['border']}; color: {c['text']}; }}
    QPushButton#Ghost:disabled {{ background: transparent; border-color: transparent; color: {c['disabled']}; }}
    QToolButton {{ background: transparent; border: none; border-radius: {r['sm']}px; padding: 4px; }}
    QToolButton:hover {{ background: {_rgba(c['surface2'], 0.9)}; }}

    QLineEdit, QComboBox, QSpinBox, QDoubleSpinBox, QPlainTextEdit, QTextEdit {{
        background: {field}; border: 1px solid {c['border']}; border-radius: {r['md']}px; padding: 7px 10px;
        selection-background-color: {c['primary2']}; selection-color: #FFFFFF; }}
    QLineEdit:hover, QComboBox:hover, QSpinBox:hover {{ border-color: {_rgba(c['primary2'], 0.7)}; }}
    QLineEdit:focus, QComboBox:focus, QSpinBox:focus, QDoubleSpinBox:focus, QPlainTextEdit:focus, QTextEdit:focus {{
        border-color: {c['violet']}; }}
    QLineEdit:disabled, QComboBox:disabled, QSpinBox:disabled {{ color: {c['disabled']}; background: {_rgba(c['surface'], 0.3)}; }}
    QComboBox::drop-down {{ border: none; width: 28px; }}
    QComboBox::down-arrow {{ image: url("{combo}"); width: 16px; height: 16px; }}
    QComboBox QAbstractItemView {{ background: {c['surface']}; border: 1px solid {c['border']}; border-radius: {r['md']}px;
                                  selection-background-color: {c['primary']}; selection-color: #FFFFFF; outline: 0; padding: 4px; }}
    QCheckBox, QRadioButton {{ background: transparent; spacing: 8px; }}
    QCheckBox::indicator, QRadioButton::indicator, QTableView::indicator, QListView::indicator,
    QTreeView::indicator {{ width: 18px; height: 18px; border: 2px solid {box_edge}; background: {field}; }}
    QCheckBox::indicator, QTableView::indicator, QListView::indicator, QTreeView::indicator {{ border-radius: 6px; }}
    QRadioButton::indicator {{ border-radius: 11px; }}
    QTableView::indicator {{ margin-right: 6px; }}
    QCheckBox::indicator:hover, QRadioButton::indicator:hover, QTableView::indicator:hover, QListView::indicator:hover,
    QTreeView::indicator:hover {{ border-color: {c['violet']}; }}
    QCheckBox::indicator:checked, QRadioButton::indicator:checked, QTableView::indicator:checked,
    QListView::indicator:checked, QTreeView::indicator:checked {{
        background: qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 {c['primary2']}, stop:1 {c['violet']});
        border-color: {c['violet']}; }}
    QCheckBox::indicator:checked, QTableView::indicator:checked, QListView::indicator:checked,
    QTreeView::indicator:checked {{ image: url({check}); }}
    QCheckBox:disabled, QRadioButton:disabled {{ color: {c['disabled']}; }}

    QTableView, QTableWidget, QListWidget, QListView, QTreeView, QTreeWidget {{
        background: {surface}; alternate-background-color: {_rgba(c['surface2'], 0.35 if dark else 0.6)};
        border: 1px solid {_rgba(c['border'], 0.9)}; border-radius: {r['lg']}px; gridline-color: transparent;
        selection-background-color: {sel}; selection-color: {c['text']}; outline: 0; }}
    QTableView::item, QListWidget::item, QTreeView::item {{ padding: 4px; }}
    QListWidget::item:hover, QTreeView::item:hover {{ background: {_rgba(c['surface2'], 0.6)}; }}
    QTableView::item:hover:!selected {{ background: transparent; }}
    QTableView::item:selected, QListWidget::item:selected, QTreeView::item:selected {{ background: {sel}; }}
    QHeaderView {{ background: transparent; }}
    QHeaderView::section {{ background: transparent; color: {c['text2']}; border: none;
                           border-bottom: 1px solid {_rgba(c['border'], 0.9)}; padding: 8px 22px 8px 6px; font-weight: 600; }}
    QHeaderView::down-arrow {{ image: url("{down}"); width: 18px; height: 18px; subcontrol-position: center right;
        padding-right: 6px; }}
    QHeaderView::up-arrow {{ image: url("{up}"); width: 18px; height: 18px; subcontrol-position: center right;
        padding-right: 6px; }}
    QTableCornerButton::section {{ background: transparent; border: none; }}
    QTextBrowser {{ background: {surface}; border: 1px solid {_rgba(c['border'], 0.9)}; border-radius: {r['lg']}px; padding: 10px; }}

    QProgressBar {{ background: {_rgba(c['border'], 0.6)}; border: none; border-radius: 6px; min-height: 12px; max-height: 14px;
                   text-align: center; color: {c['text']}; font-size: {t['small']}px; }}
    QProgressBar::chunk {{ background: {grad}; border-radius: 6px; }}

    /* every part of the bar styled (border, arrows): a bar left partly unstyled falls back to the plain grey
       system one with arrows on some PCs */
    QScrollBar {{ border: none; }}
    QScrollBar::up-arrow, QScrollBar::down-arrow, QScrollBar::left-arrow, QScrollBar::right-arrow {{
        width: 0; height: 0; border: none; background: none; }}
    QScrollBar:vertical {{ background: transparent; width: 10px; margin: 2px; }}
    QScrollBar::handle:vertical {{ background: {_rgba(c['border'], 0.9)}; border-radius: 3px; min-height: 36px; }}
    QScrollBar::handle:vertical:hover {{ background: {c['primary2']}; }}
    QScrollBar:horizontal {{ background: transparent; height: 10px; margin: 2px; }}
    QScrollBar::handle:horizontal {{ background: {_rgba(c['border'], 0.9)}; border-radius: 3px; min-width: 36px; }}
    QScrollBar::handle:horizontal:hover {{ background: {c['primary2']}; }}
    QScrollBar::add-line, QScrollBar::sub-line, QScrollBar::add-page, QScrollBar::sub-page {{ height: 0; width: 0; background: none;
        border: none; }}
    QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{ subcontrol-origin: margin; height: 0; }}
    QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal {{ subcontrol-origin: margin; width: 0; }}
    QSplitter::handle {{ background: transparent; }}

    QGroupBox {{ background: {_rgba(c['surface'], 0.35 if dark else 1.0)}; border: 1px solid {_rgba(c['border'], 0.9)};
                border-radius: {r['lg']}px; margin-top: 16px; padding: 14px 12px 12px 12px; }}
    QGroupBox::title {{ subcontrol-origin: margin; left: 14px; padding: 0 6px; color: {c['text2']}; font-weight: 600; }}
    QTabWidget::pane {{ border: none; border-top: 1px solid {_rgba(c['border'], 0.9)}; top: -1px; }}
    QTabWidget::tab-bar {{ left: 0px; }}
    QTabBar::tab {{ background: transparent; color: {c['text2']}; padding: 8px 16px; border: none; margin-right: 4px; }}
    QTabBar::tab:selected {{ color: {c['text']}; border-bottom: 2px solid {c['violet']}; }}
    QTabBar::tab:hover {{ color: {c['text']}; }}
    QMenu {{ background: {c['surface']}; border: 1px solid {c['border']}; border-radius: {r['md']}px; padding: 6px; }}
    QMenu::item {{ padding: 7px 18px; border-radius: {r['sm']}px; }}
    QMenu::item:selected {{ background: {c['primary']}; color: #FFFFFF; }}
    QMenu::separator {{ height: 1px; background: {c['border']}; margin: 4px 8px; }}
    /* keyboard focus must always be visible (§24) */
    QFrame#QuickCard:focus, QFrame#SongTile:focus, QFrame#TaskBar:focus {{ border: 1px solid {c['violet']}; }}
    QPushButton#Chip:focus, QPushButton#Link:focus, QPushButton#Collapse:focus, QPushButton#PinMenu:focus {{ border: 1px solid {c['violet']}; }}
    QCheckBox::indicator:focus, QRadioButton::indicator:focus {{ border-color: {c['violet']}; }}
    QMessageBox QLabel {{ font-size: {t['body']}px; }}
    """
