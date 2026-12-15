"""Colours, fonts, icons and the style sheet."""

from __future__ import annotations

import sys

from PySide6.QtCore import QByteArray, QRectF, Qt
from PySide6.QtGui import QColor, QFont, QIcon, QPainter, QPalette, QPixmap
from PySide6.QtSvg import QSvgRenderer

INK = "#1B2430"
MUTED = "#5B6472"
LINE = "#E2E6EC"
BG = "#FFFFFF"
SIDEBAR = "#F4F6F9"
ACCENT = "#22645F"
ACCENT_HOVER = "#1B524E"
ACCENT_SOFT = "#E6F1EF"
COACH = "#22645F"
CLIENT = "#6A4C9C"
OTHER = "#8A5A12"
WARN_BG, WARN = "#FFF6E5", "#8A5300"
BAD_BG, BAD = "#FDECEC", "#A1251B"
GOOD_BG, GOOD = "#EAF5EC", "#1F6B2C"
INFO_BG, INFO = "#EEF3FB", "#24497A"

SPEAKER_COLOURS = {"Coach": COACH, "Client": CLIENT}


def speaker_colour(label: str) -> str:
    return SPEAKER_COLOURS.get(label, OTHER)


def base_font() -> QFont:
    f = QFont("Segoe UI" if sys.platform == "win32" else "DejaVu Sans")
    f.setPointSizeF(10.0)
    return f


STYLE = f"""
* {{ color: {INK}; }}
QMainWindow, QDialog, QWidget#Page {{ background: {BG}; }}
QWidget#Sidebar {{ background: {SIDEBAR}; border-right: 1px solid {LINE}; }}
QLabel#AppTitle {{ font-size: 11.5pt; font-weight: 600; }}
QLabel#AppSub {{ color: {MUTED}; font-size: 8.5pt; }}
QLabel#H1 {{ font-size: 16pt; font-weight: 600; }}
QLabel#H2 {{ font-size: 12pt; font-weight: 600; }}
QLabel#Muted, QLabel[muted="true"] {{ color: {MUTED}; }}
QLabel#Small {{ color: {MUTED}; font-size: 8.5pt; }}
QFrame#Card {{ background: {BG}; border: 1px solid {LINE}; border-radius: 10px; }}
QFrame#SoftCard {{ background: {SIDEBAR}; border: 1px solid {LINE}; border-radius: 10px; }}
QFrame#Rule {{ background: {LINE}; max-height: 1px; min-height: 1px; border: none; }}
QPushButton {{
    background: {BG}; border: 1px solid #C9D0D9; border-radius: 7px; padding: 6px 14px; min-height: 18px;
}}
QPushButton:hover {{ background: #F3F5F8; border-color: #AEB7C3; }}
QPushButton:pressed {{ background: #E9ECF1; }}
QPushButton:disabled {{ color: #9AA2AE; border-color: {LINE}; background: #FAFBFC; }}
QPushButton#Primary {{ background: {ACCENT}; border: 1px solid {ACCENT}; color: white; font-weight: 600; }}
QPushButton#Primary:hover {{ background: {ACCENT_HOVER}; border-color: {ACCENT_HOVER}; }}
QPushButton#Primary:disabled {{ background: #9FBDB9; border-color: #9FBDB9; color: white; }}
QPushButton#Danger {{ color: {BAD}; }}
QPushButton#Flat, QToolButton {{ background: transparent; border: 1px solid transparent; border-radius: 7px; padding: 5px 8px; }}
QPushButton#Flat:hover, QToolButton:hover {{ background: #EEF1F5; border-color: {LINE}; }}
QToolButton:checked {{ background: {ACCENT_SOFT}; border-color: #B8D6D2; }}
QToolButton::menu-indicator {{ image: none; width: 0; }}
QLineEdit, QPlainTextEdit, QTextEdit, QComboBox, QSpinBox, QDateEdit {{
    background: white; border: 1px solid #C9D0D9; border-radius: 7px; padding: 5px 8px;
    selection-background-color: #CFE5E2; selection-color: {INK};
}}
QLineEdit:focus, QPlainTextEdit:focus, QTextEdit:focus, QComboBox:focus, QSpinBox:focus, QDateEdit:focus {{
    border: 1px solid {ACCENT};
}}
QComboBox QAbstractItemView {{ border: 1px solid {LINE}; selection-background-color: {ACCENT_SOFT}; }}
QCheckBox, QRadioButton {{ spacing: 8px; }}
QListWidget#SessionList {{ background: transparent; border: none; outline: none; }}
QListWidget#SessionList::item {{ border-radius: 8px; margin: 1px 0; }}
QListWidget#SessionList::item:selected {{ background: #E3ECEB; }}
QListWidget#SessionList::item:hover:!selected {{ background: #EBEEF2; }}
QFrame#DropZone {{ background: #F7FAF9; border: 2px dashed #A9C4C0; border-radius: 12px; }}
QFrame#DropZone[dragging="true"] {{ background: {ACCENT_SOFT}; border-color: {ACCENT}; }}
QFrame#FileRow {{ background: white; border: 1px solid {LINE}; border-radius: 8px; }}
QFrame#EmptyTable {{ background: white; border: 1px solid {LINE}; border-radius: 10px; }}
QWidget#EmptyTableHead {{ background: {SIDEBAR}; border-bottom: 1px solid {LINE}; border-top-left-radius: 10px; border-top-right-radius: 10px; }}
QLabel#EmptyTableHeadText {{ color: {MUTED}; font-weight: 600; }}
QTableView {{
    border: 1px solid {LINE}; border-radius: 10px; gridline-color: transparent; background: white;
    selection-background-color: #E3EFED; selection-color: {INK}; alternate-background-color: #FAFBFC;
}}
QTableView::item {{ padding: 7px 8px; border-bottom: 1px solid #F0F2F5; }}
QHeaderView::section {{
    background: {SIDEBAR}; border: none; border-bottom: 1px solid {LINE}; padding: 6px 8px;
    color: {MUTED}; font-weight: 600;
}}
QProgressBar {{ border: none; background: #E7EBF0; border-radius: 4px; height: 8px; text-align: center; color: transparent; }}
QProgressBar::chunk {{ background: {ACCENT}; border-radius: 4px; }}
QSlider::groove:horizontal {{ height: 4px; background: #DDE2E8; border-radius: 2px; }}
QSlider::sub-page:horizontal {{ background: {ACCENT}; border-radius: 2px; }}
QSlider::handle:horizontal {{ background: white; border: 2px solid {ACCENT}; width: 12px; height: 12px; margin: -6px 0; border-radius: 7px; }}
QTabWidget::pane {{ border: 1px solid {LINE}; border-radius: 8px; top: -1px; }}
QTabBar::tab {{ padding: 7px 14px; border: none; color: {MUTED}; }}
QTabBar::tab:selected {{ color: {INK}; border-bottom: 2px solid {ACCENT}; font-weight: 600; }}
QStatusBar {{ background: {SIDEBAR}; border-top: 1px solid {LINE}; color: {MUTED}; }}
QScrollArea {{ border: none; background: transparent; }}
QPushButton#Chip {{ background: {ACCENT_SOFT}; color: {ACCENT}; border: none; border-radius: 12px; padding: 4px 11px;
    font-size: 9pt; }}
QPushButton#Chip:hover {{ background: #D5E8E4; }}
QScrollBar:vertical {{ background: transparent; width: 12px; margin: 2px 2px 2px 0; }}
QScrollBar:horizontal {{ background: transparent; height: 12px; margin: 0 2px 2px 2px; }}
QScrollBar::handle:vertical {{ background: #C9D0D9; border-radius: 4px; min-height: 32px; margin: 0 2px; }}
QScrollBar::handle:horizontal {{ background: #C9D0D9; border-radius: 4px; min-width: 32px; margin: 2px 0; }}
QScrollBar::handle:hover {{ background: #AEB7C3; }}
QScrollBar::add-line, QScrollBar::sub-line {{ width: 0; height: 0; border: none; background: none; }}
QScrollBar::add-page, QScrollBar::sub-page {{ background: none; }}
QToolTip {{ background: {INK}; color: white; border: none; padding: 6px 8px; border-radius: 6px; }}
QMenu {{ background: white; border: 1px solid {LINE}; padding: 4px; border-radius: 8px; }}
QMenu::item {{ padding: 6px 18px; border-radius: 6px; }}
QMenu::item:selected {{ background: {ACCENT_SOFT}; }}
QMenu::item:disabled {{ color: #A3AAB4; }}
QMenu::separator {{ height: 1px; background: {LINE}; margin: 4px 10px; }}
QMenuBar {{ background: {BG}; border-bottom: 1px solid {LINE}; padding: 2px 6px; }}
QMenuBar::item {{ background: transparent; color: {INK}; padding: 5px 10px; border-radius: 6px; }}
QMenuBar::item:selected, QMenuBar::item:pressed {{ background: {ACCENT_SOFT}; }}
"""


def apply(app) -> None:
    app.setStyle("Fusion")
    app.setFont(base_font())
    pal = app.palette()
    pal.setColor(QPalette.Window, QColor(BG))
    pal.setColor(QPalette.Base, QColor("white"))
    pal.setColor(QPalette.Text, QColor(INK))
    pal.setColor(QPalette.WindowText, QColor(INK))
    pal.setColor(QPalette.ButtonText, QColor(INK))
    pal.setColor(QPalette.Highlight, QColor("#CFE5E2"))
    pal.setColor(QPalette.HighlightedText, QColor(INK))
    pal.setColor(QPalette.PlaceholderText, QColor("#8A93A0"))
    pal.setColor(QPalette.Link, QColor(ACCENT))
    pal.setColor(QPalette.LinkVisited, QColor(ACCENT))
    app.setPalette(pal)
    app.setStyleSheet(STYLE)


# --------------------------------------------------------------------------- icons (drawn, no files)

_P = 'fill="none" stroke="{c}" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"'
ICONS = {
    "play": '<path d="M8 5.5v13l10.5-6.5z" fill="{c}"/>',
    "pause": '<rect x="7" y="5.5" width="3.6" height="13" rx="1" fill="{c}"/><rect x="13.4" y="5.5" width="3.6" height="13" rx="1" fill="{c}"/>',
    "back": f'<path {_P} d="M11 7 6 12l5 5M18 7l-5 5 5 5"/>',
    "fwd": f'<path {_P} d="m13 7 5 5-5 5M6 7l5 5-5 5"/>',
    "swap": f'<path {_P} d="M7 7h11l-3-3M17 17H6l3 3"/>',
    "translate": f'<path {_P} d="M4 6h9M8.5 4v2M6 6c.8 3.2 3 5.6 6 7M11 6c-.8 3.5-3.2 6.2-6.5 7.5M13 20l3.5-8 3.5 8M14.2 17.3h4.6"/>',
    "export": f'<path {_P} d="M12 4v11M7.5 8.5 12 4l4.5 4.5M5 14v5h14v-5"/>',
    "shield": f'<path {_P} d="M12 3.5 5 6v5.5c0 4.2 2.9 7.6 7 9 4.1-1.4 7-4.8 7-9V6z"/><path {_P} d="m9 12 2.2 2.2L15.5 10"/>',
    "lock": f'<rect {_P} x="5" y="10.5" width="14" height="9.5" rx="2"/><path {_P} d="M8 10.5V8a4 4 0 0 1 8 0v2.5"/>',
    "plus": f'<path {_P} d="M12 5v14M5 12h14"/>',
    "search": f'<circle {_P} cx="11" cy="11" r="6"/><path {_P} d="m20 20-4.5-4.5"/>',
    "settings": f'<circle {_P} cx="12" cy="12" r="3"/><path {_P} d="M12 3v2.5M12 18.5V21M3 12h2.5M18.5 12H21M5.6 5.6l1.8 1.8M16.6 16.6l1.8 1.8M5.6 18.4l1.8-1.8M16.6 7.4l1.8-1.8"/>',
    "trash": f'<path {_P} d="M5 7h14M10 7V5h4v2M7 7l1 13h8l1-13"/>',
    "check": f'<path {_P} d="m5 12.5 4.5 4.5L19 7.5"/>',
    "warn": f'<path {_P} d="M12 4 3 19.5h18z"/><path {_P} d="M12 10v4.5M12 17.2v.1"/>',
    "info": f'<circle {_P} cx="12" cy="12" r="8.5"/><path {_P} d="M12 11v5.5M12 7.8v.1"/>',
    "cross": f'<path {_P} d="M7 7l10 10M17 7 7 17"/>',
    "mask": f'<path {_P} d="M3.5 9.5c2.5-1.8 14.5-1.8 17 0 .3 4-2.2 6.5-5 6.5-1.6 0-2.4-1.5-3.5-1.5S10.1 16 8.5 16c-2.8 0-5.3-2.5-5-6.5z"/>',
    "badge": f'<circle {_P} cx="12" cy="9" r="5"/><path {_P} d="m9 13.5-1.5 7 4.5-2.5 4.5 2.5-1.5-7"/>',
    "more": '<circle cx="6" cy="12" r="1.6" fill="{c}"/><circle cx="12" cy="12" r="1.6" fill="{c}"/><circle cx="18" cy="12" r="1.6" fill="{c}"/>',
    "people": f'<circle {_P} cx="9" cy="9" r="3.2"/><path {_P} d="M3.5 19c.6-3 2.8-4.8 5.5-4.8s4.9 1.8 5.5 4.8"/><circle {_P} cx="16.5" cy="8" r="2.6"/><path {_P} d="M16 13.2c2.3.1 4 1.6 4.5 4.3"/>',
    "folder": f'<path {_P} d="M3.5 6.5h6l2 2h9v10h-17z"/>',
    "doc": f'<path {_P} d="M6.5 3.5h7l4 4v13h-11z"/><path {_P} d="M13.5 3.5v4h4M9 12h6M9 15.5h6"/>',
    "edit": f'<path {_P} d="M5 19l1-4L15.5 5.5a2.1 2.1 0 0 1 3 3L9 18z"/><path {_P} d="M13.5 7.5l3 3"/>',
    "tag": f'<path {_P} d="M4 4.5h7.5L20 13l-7 7-8.5-8.5z"/><circle cx="8.5" cy="8.5" r="1.4" fill="{{c}}"/>',
    "unlock": f'<rect {_P} x="5" y="10.5" width="14" height="9.5" rx="2"/><path {_P} d="M8 10.5V8a4 4 0 0 1 7.8-1.3"/>',
    "upload": f'<path {_P} d="M12 15V4.5M7.5 9 12 4.5 16.5 9"/><path {_P} d="M4.5 14.5v3a2 2 0 0 0 2 2h11a2 2 0 0 0 2-2v-3"/>',
}


def icon(name: str, colour: str = INK, size: int = 20) -> QIcon:
    body = ICONS[name].replace("{c}", colour)
    svg = f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24">{body}</svg>'
    renderer = QSvgRenderer(QByteArray(svg.encode()))
    ic = QIcon()
    for scale in (1, 2):
        pm = QPixmap(size * scale, size * scale)
        pm.fill(Qt.transparent)
        p = QPainter(pm)
        p.setRenderHint(QPainter.Antialiasing)
        renderer.render(p, QRectF(0, 0, size * scale, size * scale))
        p.end()
        pm.setDevicePixelRatio(scale)
        ic.addPixmap(pm)
    return ic


def app_icon() -> QIcon:
    """The app's own mark: a speech bubble with a keyhole, drawn in the accent colour."""
    svg = (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64">'
           f'<rect x="2" y="2" width="60" height="60" rx="14" fill="{ACCENT}"/>'
           f'<path d="M16 18h32a4 4 0 0 1 4 4v17a4 4 0 0 1-4 4H30l-9 7v-7h-5a4 4 0 0 1-4-4V22a4 4 0 0 1 4-4z" fill="white"/>'
           f'<circle cx="32" cy="28" r="4.2" fill="{ACCENT}"/><path d="M30.2 30.5h3.6l1.2 7h-6z" fill="{ACCENT}"/></svg>')
    renderer = QSvgRenderer(QByteArray(svg.encode()))
    ic = QIcon()
    for s in (16, 24, 32, 48, 64, 128, 256):
        pm = QPixmap(s, s)
        pm.fill(Qt.transparent)
        p = QPainter(pm)
        p.setRenderHint(QPainter.Antialiasing)
        renderer.render(p, QRectF(0, 0, s, s))
        p.end()
        ic.addPixmap(pm)
    return ic
