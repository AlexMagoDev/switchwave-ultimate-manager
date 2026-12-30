"""SwitchWave design system: tokens (colour, type, spacing, radius, motion), bundled assets, fonts and icons.

Every page takes its look from here and from `theme.stylesheet`, so the whole app shares one identity.
Assets live in shum/assets (works from the source code and from the PyInstaller folder)."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path

ASSETS = Path(__file__).resolve().parents[1] / "assets"

# ---------------------------------------------------------------- tokens

COLORS = {
    "dark": {
        "bg": "#121124",          # main background (never pure black)
        "sidebar": "#1A162C",
        "surface": "#282045",     # cards
        "surface2": "#302544",    # raised surfaces, hover
        "border": "#40364F",
        "primary": "#5B20BB",
        "primary2": "#9553DE",
        "violet": "#A855F7",
        "sakura": "#FF65B3",
        "magenta": "#DC45C8",
        "wave": "#35C9EB",
        "text": "#F5F2FC",
        "text2": "#B9B0CE",
        "disabled": "#777187",
        "success": "#4ADE80",
        "warning": "#FBBF24",
        "error": "#F87171",
        "spotify": "#1ED760",
    },
    "gray": {  # the dark theme with neutral grey backgrounds (same accents and texts)
        "bg": "#3A3A42",          # a medium grey (the old one was nearly black)
        "sidebar": "#32323A",
        "surface": "#4A4A54",
        "surface2": "#55555F",
        "border": "#6A6A76",
        "primary": "#5B20BB",
        "primary2": "#9553DE",
        "violet": "#A855F7",
        "sakura": "#FF65B3",
        "magenta": "#DC45C8",
        "wave": "#35C9EB",
        "text": "#FFFFFF",
        "text2": "#CFCFD8",
        "disabled": "#9494A0",
        "success": "#4ADE80",
        "warning": "#FBBF24",
        "error": "#FCA5A5",  # lighter: readable on the grey cards
        "spotify": "#1ED760",
    },
    "light": {
        "bg": "#E9E9EC",          # a neutral off-white (not glaring); cards lighter, with a border and shadow
        "sidebar": "#DEDEE3",
        "surface": "#F7F7F9",
        "surface2": "#E2E2E7",
        "border": "#C4C4CD",
        "primary": "#5B20BB",
        "primary2": "#7C3AED",
        "violet": "#8B3FE0",
        "sakura": "#D63F8C",
        "magenta": "#B4329F",
        "wave": "#0E8FB0",
        "text": "#17171D",
        "text2": "#45454F",
        "disabled": "#6B6B76",
        "success": "#15803D",
        "warning": "#B45309",
        "error": "#C62828",
        "spotify": "#1A9E4A",
    },
}

FONT_FAMILY = "Inter"
FONT_FALLBACK = "Segoe UI"
TYPE = {  # px at 100 % Windows scale; Qt scales them with the DPI
    "display": 38, "page": 28, "section": 22, "card": 16, "body": 14, "small": 12,
}
SPACE = {"xs": 4, "sm": 8, "md": 12, "lg": 16, "xl": 24, "xxl": 32}
RADIUS = {"sm": 6, "md": 8, "lg": 12, "xl": 16}
MOTION_MS = {"fast": 120, "normal": 160, "slow": 200}
SIDEBAR = {"ratio": 0.18, "min": 244, "max": 300, "collapsed": 76}


def palette(theme: str) -> dict[str, str]:
    return COLORS.get(theme, COLORS["dark"])


def tc(theme: str, key: str) -> str:
    return palette(theme)[key]


# ---------------------------------------------------------------- assets


def asset(*parts: str) -> str:
    return str(ASSETS.joinpath(*parts))


_fonts_loaded: list[str] = []


def load_fonts() -> str:
    """Registers the bundled Inter (SIL OFL); returns the family to use."""
    from PySide6.QtGui import QFontDatabase

    if not _fonts_loaded:
        for f in sorted((ASSETS / "fonts").glob("Inter-*.ttf")):
            if QFontDatabase.addApplicationFont(str(f)) >= 0:
                _fonts_loaded.append(f.name)
    return FONT_FAMILY if _fonts_loaded else FONT_FALLBACK


@lru_cache(maxsize=512)
def _svg(name: str) -> bytes:
    return (ASSETS / "icons" / f"{name}.svg").read_bytes()


@lru_cache(maxsize=512)
def icon_pixmap(name: str, color: str, size: int = 20, ratio: float = 1.0, stroke: float = 0.0):
    """A Lucide SVG drawn in one colour (`currentColor` replaced), crisp on high-DPI screens."""
    from PySide6.QtCore import QByteArray, Qt
    from PySide6.QtGui import QPainter, QPixmap
    from PySide6.QtSvg import QSvgRenderer

    data = _svg(name).replace(b"currentColor", color.encode())
    if stroke:
        data = data.replace(b'stroke-width="2"', f'stroke-width="{stroke}"'.encode())
    if b'fill="none"' not in data and b"stroke=" not in data:  # filled icons (no outline)
        data = data.replace(b"<svg ", f'<svg fill="{color}" '.encode(), 1)
    px = max(1, round(size * ratio))
    pm = QPixmap(px, px)
    pm.fill(Qt.transparent)
    r = QSvgRenderer(QByteArray(data))
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing)
    r.render(p)
    p.end()
    pm.setDevicePixelRatio(ratio)
    return pm


def anime_color(theme: str) -> str:
    """The anime's name, a little brighter than the text around it: lists and cards."""
    return {"light": "#6D28D9", "gray": "#DCC6FF"}.get(theme, "#C4A1FF")


def icon(name: str, color: str, size: int = 20, active: str | None = None):
    """QIcon with an optional colour for the checked/selected state."""
    from PySide6.QtGui import QGuiApplication, QIcon

    ratio = QGuiApplication.instance().devicePixelRatio() if QGuiApplication.instance() else 1.0
    ic = QIcon()
    ic.addPixmap(icon_pixmap(name, color, size, ratio), QIcon.Normal, QIcon.Off)
    if active:
        ic.addPixmap(icon_pixmap(name, active, size, ratio), QIcon.Normal, QIcon.On)
        ic.addPixmap(icon_pixmap(name, active, size, ratio), QIcon.Active, QIcon.On)
    return ic


def app_icon():
    from PySide6.QtGui import QIcon

    return QIcon(asset("img", "switchwave.ico"))

# the heart (favourite) everywhere: player, song cards, lists — one pink in every theme
HEART = "#EC4899"
HEART_ON = "#F472B6"
