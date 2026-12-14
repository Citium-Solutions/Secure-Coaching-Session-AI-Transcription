"""The Citium Solutions logo, in its full colours, and the author's credit.

resources/citium-logo-colour.svg is the supplied logo with its empty artboard cropped and its
style classes written out as plain fills, because Qt's SVG renderer supports CSS only in part.
The artwork itself is unchanged. It is always shown on a white or light background.
"""

from __future__ import annotations

from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QPainter
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtWidgets import QHBoxLayout, QLabel, QVBoxLayout, QWidget

from .. import AUTHOR, WEBSITE, WEBSITE_URL, paths

LOGO = paths.app_dir() / "pct" / "resources" / "citium-logo-colour.svg"


class CitiumLogo(QWidget):
    """The logo, drawn from its vector file at whatever size and screen scaling it is shown."""

    def __init__(self, height: int, parent=None):
        super().__init__(parent)
        self.renderer = QSvgRenderer(str(LOGO))
        box = self.renderer.viewBoxF()
        ratio = box.width() / box.height() if box.height() else 2.13
        self.setFixedSize(round(height * ratio), height)
        self.setAccessibleName("Citium Solutions logo")

    def paintEvent(self, _event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setRenderHint(QPainter.SmoothPixmapTransform)
        self.renderer.render(p, QRectF(self.rect()))


def _link() -> QLabel:
    link = QLabel(f"<a href='{WEBSITE_URL}'>{WEBSITE}</a>")
    link.setTextFormat(Qt.RichText)
    link.setOpenExternalLinks(True)          # opens in the browser; the app itself stays offline
    link.setToolTip("Opens in your web browser")
    return link


def credit_row(logo_height: int = 60) -> QWidget:
    """The logo, with 'Created by Panos Malakoudis' and a link to the website beside it."""
    w = QWidget()
    row = QHBoxLayout(w)
    row.setContentsMargins(0, 0, 0, 0)
    row.setSpacing(18)
    row.addWidget(CitiumLogo(logo_height), 0, Qt.AlignVCenter)
    col = QVBoxLayout()
    col.setSpacing(2)
    col.addStretch(1)
    by = QLabel(f"Created by {AUTHOR}")
    by.setObjectName("H2")
    col.addWidget(by)
    col.addWidget(_link())
    col.addStretch(1)
    row.addLayout(col, 1)
    return w


def credit_stack(logo_height: int = 50) -> QWidget:
    """'Created by Panos Malakoudis' above the logo, centred: for narrow windows."""
    w = QWidget()
    col = QVBoxLayout(w)
    col.setContentsMargins(0, 0, 0, 0)
    col.setSpacing(6)
    by = QLabel(f"Created by {AUTHOR}")
    by.setObjectName("Small")
    by.setAlignment(Qt.AlignHCenter)
    col.addWidget(by)
    col.addWidget(CitiumLogo(logo_height), 0, Qt.AlignHCenter)
    return w
