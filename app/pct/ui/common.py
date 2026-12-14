"""Small building blocks shared by the screens."""

from __future__ import annotations

from PySide6.QtCore import QEvent, QSize, Qt, QTimer, Signal
from PySide6.QtWidgets import (QCheckBox, QFrame, QHBoxLayout, QLabel, QMessageBox, QPushButton, QScrollArea,
                               QSizePolicy, QStackedWidget, QVBoxLayout, QWidget)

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


def _smallest_height(w: QWidget, width: int) -> int:
    """The least height w's contents fit in at this width: all their wrapped text showing, and anything that can
    shrink (a table or a list) at its smallest. For a stack of pages, that of the page showing."""
    if isinstance(w, QStackedWidget):
        w = w.currentWidget()
        if w is None:
            return 0
    lay = w.layout()
    if lay is None:
        return max(w.minimumHeight(), w.minimumSizeHint().height())
    need = lay.totalMinimumHeightForWidth(width) if lay.hasHeightForWidth() else lay.totalMinimumSize().height()
    return max(w.minimumHeight(), need)


class _ScrollArea(QScrollArea):
    """Scrolls only when the window is too short for even the smallest size of its contents; until then they
    fill it and shrink, as if there were no scrolling area. And it asks for all the room they'd like, so the
    window opens at its usual size. (A plain QScrollArea starts scrolling as soon as its contents can't have
    their preferred height, and asks for no more than about 24 lines.)"""

    def __init__(self, inner: QWidget, horizontal: bool):
        super().__init__()
        self.setFrameShape(QFrame.NoFrame)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarAsNeeded if horizontal else Qt.ScrollBarAlwaysOff)
        self.setWidgetResizable(False)                 # this class sizes the contents itself, in _fit
        self.setWidget(inner)
        inner.installEventFilter(self)
        if isinstance(inner, QStackedWidget):
            inner.currentChanged.connect(lambda _: self._fit_soon())
        self._waiting = False

    def sizeHint(self) -> QSize:
        inner = self.widget()
        hint = inner.sizeHint()
        if inner.hasHeightForWidth():                  # wrapped text: its height depends on its width
            hint.setHeight(max(hint.height(), inner.heightForWidth(hint.width())))
        return hint

    def eventFilter(self, obj, event):
        if obj is self.widget() and event.type() == QEvent.Type.LayoutRequest:
            self._fit_soon()                           # the contents changed: check the room again
        return super().eventFilter(obj, event)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._fit()

    def _fit_soon(self) -> None:
        if not self._waiting:
            self._waiting = True
            QTimer.singleShot(0, self._fit)

    def _fit(self) -> None:
        self._waiting = False
        inner = self.widget()
        if inner is None:
            return
        room = self.maximumViewportSize()             # the room inside, without scroll bars
        width = room.width()
        need = _smallest_height(inner, width)
        if need > room.height():                       # it will scroll: leave room for the scroll bar
            width -= self.verticalScrollBar().sizeHint().width()
            need = _smallest_height(inner, width)
        if self.horizontalScrollBarPolicy() != Qt.ScrollBarAlwaysOff:
            width = max(width, inner.minimumSizeHint().width())
        inner.resize(width, max(need, room.height()))


def scroll_area(inner: QWidget, horizontal: bool = False) -> QScrollArea:
    """A frameless area that scrolls `inner` only when the window is too short for it: on a small screen, or with
    larger text. When there's room, `inner` fills it and shrinks to fit, so nothing changes."""
    return _ScrollArea(inner, horizontal)


def scrolling_body(window: QWidget, margins=(26, 22, 26, 20), spacing: int = 10) -> tuple[QVBoxLayout, QVBoxLayout]:
    """A dialog's layout whose contents scroll when the window is too short for them, above a row that always
    stays in view. Returns (body, outer): add the contents to body, and the buttons to outer."""
    outer = QVBoxLayout(window)
    outer.setContentsMargins(*margins)
    outer.setSpacing(spacing)
    inner = QWidget()
    body = QVBoxLayout(inner)
    body.setContentsMargins(0, 0, 0, 0)
    body.setSpacing(spacing)
    outer.addWidget(scroll_area(inner), 1)
    return body, outer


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
