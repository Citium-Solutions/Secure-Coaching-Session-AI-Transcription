"""Keeps every window on its screen: never taller or wider than the space above the taskbar."""

from __future__ import annotations

from PySide6.QtCore import QEvent, QMargins, QObject, QRect, Qt, QTimer
from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import QWidget

# Room for a window's title bar and borders before it first appears, while Windows hasn't said yet:
# a Windows 11 title bar is about 31 pixels high, and the borders are about 8.
TYPICAL_FRAME = QMargins(8, 31, 8, 8)


def _available(w: QWidget) -> QRect | None:
    screen = w.screen() or QGuiApplication.primaryScreen()
    return screen.availableGeometry() if screen is not None else None


def _frame(w: QWidget) -> QMargins:
    handle = w.windowHandle()
    m = handle.frameMargins() if handle is not None else QMargins()
    return m if m.top() > 0 else TYPICAL_FRAME


def fit_to_screen(w: QWidget, available: QRect | None = None) -> bool:
    """Make a window fit the space above the taskbar, title bar included, before it appears: lower a minimum
    size set in code if it's larger than that space, and shrink the window if needed.
    Returns True if it changed anything."""
    available = available or _available(w)
    if available is None:
        return False
    m = _frame(w)
    max_w = max(320, available.width() - m.left() - m.right())
    max_h = max(240, available.height() - m.top() - m.bottom())
    changed = False
    if w.minimumWidth() > max_w or w.minimumHeight() > max_h:
        w.setMinimumSize(min(w.minimumWidth(), max_w), min(w.minimumHeight(), max_h))
        changed = True
    if w.isMaximized() or w.isFullScreen():
        return changed
    width, height = min(w.width(), max_w), min(w.height(), max_h)
    if (width, height) != (w.width(), w.height()):
        w.resize(width, height)
        changed = True
    return changed


def keep_on_screen(w: QWidget, available: QRect | None = None) -> bool:
    """Once a window is showing, and its real frame is known: shrink it if it's still too big, and move it so
    that all of it is above the taskbar. Returns True if it changed anything."""
    if not w.isVisible() or w.isMaximized() or w.isFullScreen():
        return False
    available = available or _available(w)
    if available is None:
        return False
    changed = False
    fg = w.frameGeometry()
    extra_w, extra_h = max(0, fg.width() - available.width()), max(0, fg.height() - available.height())
    if extra_w or extra_h:
        w.setMinimumSize(min(w.minimumWidth(), w.width() - extra_w), min(w.minimumHeight(), w.height() - extra_h))
        w.resize(w.width() - extra_w, w.height() - extra_h)
        fg = w.frameGeometry()
        changed = True
    x = max(available.left(), min(fg.x(), available.right() + 1 - fg.width()))
    y = max(available.top(), min(fg.y(), available.bottom() + 1 - fg.height()))
    if (x, y) != (fg.x(), fg.y()):
        w.move(x, y)                 # for a window, move() places its frame's top-left corner
        changed = True
    return changed


def _keep_on_screen_later(w: QWidget) -> None:
    try:
        keep_on_screen(w)
    except RuntimeError:             # the window was closed and deleted in the meantime
        pass


class _Fitter(QObject):
    def eventFilter(self, obj, event):
        if (event.type() == QEvent.Type.Show and not event.spontaneous() and isinstance(obj, QWidget)
                and obj.isWindow() and obj.windowType() in (Qt.WindowType.Window, Qt.WindowType.Dialog)):
            fit_to_screen(obj)
            QTimer.singleShot(0, lambda w=obj: _keep_on_screen_later(w))
        return False


_fitter: _Fitter | None = None


def install(app) -> None:
    """Fit every window the app opens from now on. Called once, at start-up."""
    global _fitter
    if _fitter is None:
        _fitter = _Fitter(app)
        app.installEventFilter(_fitter)
