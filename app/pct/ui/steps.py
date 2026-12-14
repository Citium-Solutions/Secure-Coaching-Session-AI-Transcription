"""The five steps of working on a session, shown as a row you can click: transcribe, check and correct,
translate, anonymised copy (optional) and share files."""

from __future__ import annotations

from PySide6.QtCore import QRectF, Qt, Signal
from PySide6.QtGui import QColor, QFont, QPainter, QPen, QPixmap
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QSizePolicy, QVBoxLayout, QWidget

from . import theme

DONE, TODO, WORKING, OPTIONAL, SKIP, PROBLEM = "done", "todo", "working", "optional", "skip", "problem"


def _badge(n: int, state: str, selected: bool, size: int = 26) -> QPixmap:
    dpr = 2
    pm = QPixmap(size * dpr, size * dpr)
    pm.setDevicePixelRatio(dpr)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing)
    r = QRectF(1.5, 1.5, size - 3, size - 3)
    accent, line, muted = QColor(theme.ACCENT), QColor("#C9D0D9"), QColor(theme.MUTED)
    if state == DONE:
        p.setPen(Qt.NoPen)
        p.setBrush(accent)
        p.drawEllipse(r)
        pen = QPen(QColor("white"), 2.2)
        pen.setCapStyle(Qt.RoundCap)
        p.setPen(pen)
        s = size / 26
        p.drawLine(int(8 * s), int(13.5 * s), int(11.5 * s), int(17 * s))
        p.drawLine(int(11.5 * s), int(17 * s), int(18.5 * s), int(9.5 * s))
    else:
        if state == PROBLEM:
            colour = QColor(theme.WARN)
        elif selected or state == WORKING:
            colour = accent
        else:
            colour = line
        pen = QPen(colour, 2)
        if state in (OPTIONAL, SKIP):
            pen.setStyle(Qt.DashLine)
        p.setPen(pen)
        p.setBrush(QColor(theme.ACCENT_SOFT) if selected else QColor("white"))
        p.drawEllipse(r)
        f = QFont(theme.base_font())
        f.setBold(True)
        f.setPixelSize(int(size * 0.5))
        p.setFont(f)
        p.setPen(accent if (selected or state == WORKING) else muted)
        p.drawText(r, Qt.AlignCenter, str(n))
    p.end()
    return pm


class StepItem(QFrame):
    clicked = Signal()

    def __init__(self, n: int, title: str):
        super().__init__()
        self.n = n
        self.setObjectName("StepItem")
        self.setCursor(Qt.PointingHandCursor)
        self.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Fixed)
        lay = QHBoxLayout(self)
        lay.setContentsMargins(8, 6, 12, 6)
        lay.setSpacing(8)
        self.badge = QLabel()
        self.badge.setFixedSize(26, 26)
        lay.addWidget(self.badge, 0, Qt.AlignTop)
        col = QVBoxLayout()
        col.setSpacing(0)
        self.title = QLabel(title)
        tf = QFont(theme.base_font())
        tf.setBold(True)
        self.title.setFont(tf)
        self.status = QLabel("")
        self.status.setObjectName("Small")
        col.addWidget(self.title)
        col.addWidget(self.status)
        lay.addLayout(col)
        self.state, self.selected = TODO, False

    def set_state(self, state: str, status: str, selected: bool, enabled: bool = True) -> None:
        self.state, self.selected = state, selected
        self.badge.setPixmap(_badge(self.n, state, selected))
        self.status.setText(status)
        self.setEnabled(enabled)
        ink = theme.INK if enabled and state != SKIP else theme.MUTED
        self.title.setStyleSheet(f"color: {ink};")
        self.status.setStyleSheet(f"color: {theme.WARN if state == PROBLEM else theme.MUTED}; font-size: 9pt;")
        self.setStyleSheet(f"QFrame#StepItem {{ border-radius: 10px; background: "
                           f"{theme.ACCENT_SOFT if selected else 'transparent'}; }}"
                           "QFrame#StepItem:hover { background: #EEF3F2; }" if not selected else
                           f"QFrame#StepItem {{ border-radius: 10px; background: {theme.ACCENT_SOFT}; }}")

    def mouseReleaseEvent(self, ev):
        if ev.button() == Qt.LeftButton and self.isEnabled():
            self.clicked.emit()
        super().mouseReleaseEvent(ev)


class StepBar(QWidget):
    """1 Transcribe — 2 Check and correct — 3 Translate — 4 Anonymised copy — 5 Share files."""

    step_clicked = Signal(int)
    TITLES = ["Transcribe", "Check and correct", "Translate", "Anonymised copy", "Share files"]

    def __init__(self):
        super().__init__()
        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)
        self.items: list[StepItem] = []
        for i, t in enumerate(self.TITLES):
            if i:
                line = QFrame()
                line.setFixedHeight(2)
                line.setMinimumWidth(10)
                line.setStyleSheet("background: #DDE2E8;")
                lay.addWidget(line, 1, Qt.AlignVCenter)
            it = StepItem(i + 1, t)
            it.clicked.connect(lambda i=i: self.step_clicked.emit(i))
            self.items.append(it)
            lay.addWidget(it)
        self.current = 0

    def set_step(self, i: int, state: str, status: str, enabled: bool = True) -> None:
        self.items[i].set_state(state, status, i == self.current, enabled)

    def select(self, i: int) -> None:
        self.current = i
        for k, it in enumerate(self.items):
            it.set_state(it.state, it.status.text(), k == i, it.isEnabled())
