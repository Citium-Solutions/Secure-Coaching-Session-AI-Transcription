"""Small building blocks shared by the screens."""

from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (QCheckBox, QFrame, QHBoxLayout, QLabel, QMessageBox, QPushButton, QSizePolicy,
                               QVBoxLayout, QWidget)

from . import theme


def label(text: str = "", obj: str | None = None, wrap: bool = True, rich: bool = False) -> QLabel:
    lab = QLabel(text)
    if obj:
        lab.setObjectName(obj)
    lab.setWordWrap(wrap)
    lab.setTextFormat(Qt.RichText if rich else Qt.PlainText)
    if rich:
        lab.setOpenExternalLinks(False)
    return lab


def button(text: str, primary: bool = False, icon: str | None = None, obj: str | None = None,
           tip: str | None = None) -> QPushButton:
    b = QPushButton(text)
    if primary:
        b.setObjectName("Primary")
    elif obj:
        b.setObjectName(obj)
    if icon:
        b.setIcon(theme.icon(icon, "white" if primary else theme.INK, 18))
    if tip:
        b.setToolTip(tip)
    b.setCursor(Qt.PointingHandCursor)
    return b


def rule() -> QFrame:
    f = QFrame()
    f.setObjectName("Rule")
    return f


class Card(QFrame):
    def __init__(self, soft: bool = False, margins=(18, 16, 18, 16), spacing: int = 8):
        super().__init__()
        self.setObjectName("SoftCard" if soft else "Card")
        self.lay = QVBoxLayout(self)
        self.lay.setContentsMargins(*margins)
        self.lay.setSpacing(spacing)


LEVELS = {
    "ok": (theme.GOOD_BG, theme.GOOD, "check"),
    "warn": (theme.WARN_BG, theme.WARN, "warn"),
    "fail": (theme.BAD_BG, theme.BAD, "cross"),
    "info": (theme.INFO_BG, theme.INFO, "info"),
}


class Banner(QFrame):
    """A coloured message strip with optional buttons."""

    closed = Signal()

    def __init__(self, text: str = "", level: str = "info", buttons: list[QPushButton] | None = None,
                 closable: bool = False):
        super().__init__()
        bg, fg, ic = LEVELS[level]
        self.setStyleSheet(f"Banner {{ background: {bg}; border-radius: 9px; }} QLabel {{ color: {fg}; }}")
        lay = QHBoxLayout(self)
        lay.setContentsMargins(12, 9, 10, 9)
        lay.setSpacing(10)
        ic_lab = QLabel()
        ic_lab.setPixmap(theme.icon(ic, fg, 18).pixmap(18, 18))
        lay.addWidget(ic_lab, 0, Qt.AlignVCenter)
        self.text = label(text)
        self.text.setAlignment(Qt.AlignVCenter | Qt.AlignLeft)
        self.text.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Preferred)
        lay.addWidget(self.text, 1)
        for b in buttons or []:
            lay.addWidget(b, 0, Qt.AlignVCenter)
        if closable:
            x = QPushButton()
            x.setObjectName("Flat")
            x.setIcon(theme.icon("cross", fg, 16))
            x.setToolTip("Hide")
            x.clicked.connect(lambda: (self.hide(), self.closed.emit()))
            lay.addWidget(x, 0, Qt.AlignTop)

    def set_text(self, text: str) -> None:
        self.text.setText(text)


class CheckRow(QWidget):
    """An icon and a sentence, used for checklists."""

    def __init__(self, level: str, text: str):
        super().__init__()
        bg, fg, ic = LEVELS[level]
        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 3, 0, 3)
        lay.setSpacing(10)
        i = QLabel()
        i.setPixmap(theme.icon(ic, fg, 18).pixmap(18, 18))
        lay.addWidget(i, 0, Qt.AlignTop)
        t = label(text)
        lay.addWidget(t, 1)


class _ClickLabel(QLabel):
    clicked = Signal()

    def mouseReleaseEvent(self, ev):
        if ev.button() == Qt.LeftButton:
            self.clicked.emit()
        super().mouseReleaseEvent(ev)


class WrapCheck(QWidget):
    """A check box whose text wraps onto several lines (a plain QCheckBox never wraps, which can push a
    window wider than the screen). Clicking the text ticks the box, as with a normal check box."""

    toggled = Signal(bool)

    def __init__(self, text: str, checked: bool = False):
        super().__init__()
        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(8)
        self.box = QCheckBox()
        self.box.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Fixed)
        self.box.setChecked(checked)
        self.text = _ClickLabel(text)
        self.text.setWordWrap(True)
        self.text.setTextFormat(Qt.PlainText)
        self.text.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Preferred)
        self.text.setCursor(Qt.PointingHandCursor)
        lay.addWidget(self.box, 0, Qt.AlignTop)
        lay.addWidget(self.text, 1)
        self.box.toggled.connect(self.toggled.emit)
        self.text.clicked.connect(lambda: self.box.isEnabled() and self.box.toggle())

    def isChecked(self) -> bool:
        return self.box.isChecked()

    def setChecked(self, on: bool) -> None:
        self.box.setChecked(on)

    def setText(self, text: str) -> None:
        self.text.setText(text)


def vbox(*widgets, spacing: int = 8, margins=(0, 0, 0, 0)) -> QWidget:
    w = QWidget()
    lay = QVBoxLayout(w)
    lay.setContentsMargins(*margins)
    lay.setSpacing(spacing)
    for x in widgets:
        if isinstance(x, int):
            lay.addSpacing(x)
        elif x is None:
            lay.addStretch(1)
        else:
            lay.addWidget(x)
    return w


def hbox(*widgets, spacing: int = 8, margins=(0, 0, 0, 0)) -> QWidget:
    w = QWidget()
    lay = QHBoxLayout(w)
    lay.setContentsMargins(*margins)
    lay.setSpacing(spacing)
    for x in widgets:
        if isinstance(x, int):
            lay.addSpacing(x)
        elif x is None:
            lay.addStretch(1)
        else:
            lay.addWidget(x)
    return w


def ask(parent, title: str, text: str, yes: str = "Yes", no: str = "Cancel", danger: bool = False) -> bool:
    box = QMessageBox(parent)
    box.setWindowTitle(title)
    box.setText(text)
    box.setIcon(QMessageBox.Warning if danger else QMessageBox.Question)
    y = box.addButton(yes, QMessageBox.AcceptRole)
    box.addButton(no, QMessageBox.RejectRole)
    if danger:
        y.setObjectName("Danger")
    box.setDefaultButton(y if not danger else None)
    box.exec()
    return box.clickedButton() is y


def tell(parent, title: str, text: str, level: str = "info", details: str | None = None) -> None:
    box = QMessageBox(parent)
    box.setWindowTitle(title)
    box.setText(text)
    box.setIcon({"info": QMessageBox.Information, "warn": QMessageBox.Warning, "fail": QMessageBox.Critical}.get(level, QMessageBox.Information))
    if details:
        box.setDetailedText(details)
    box.exec()
