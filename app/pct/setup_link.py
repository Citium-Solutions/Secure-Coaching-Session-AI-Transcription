"""Lets Setup close the app for an update: answers Setup's "please close" message, but only when nothing is lost by it.

Setup cannot replace the app's files while the app is open. Rather than ask the coach to close it,
Setup sends the app a Windows message (QUIT_MESSAGE, registered by name, so both sides agree on
its number) and reads the answer:

    CLOSING  nothing is running or half-done: the app saves, locks the vault and quits
    BUSY     a transcription, translation, export or download is running: the app stays open, Setup waits
    IN_USE   a window is open in front of the app, perhaps half filled in: the app stays open, Setup waits

Setup never ends the app itself. The app writes encrypted files, and ending it half-way could
damage a session. An app that does not answer (a version from before this module, or one that is
stuck) gets the old "please close the app" message in Setup. The model manager uses this too.
"""
import sys

from PySide6.QtCore import QAbstractNativeEventFilter, QTimer
from PySide6.QtWidgets import QApplication, QDialog, QWidget

from . import APP_ID

QUIT_MESSAGE = f"{APP_ID}.QuitForSetup"     # the same names are in installer/setup/setup.nsi
BEACON = f"{APP_ID}.SetupLink"              # a hidden window with this title: how Setup finds a program it can ask
CLOSING = 1
BUSY = 2
IN_USE = 3


class Link:
    """What Setup can ask of this program. `busy` says whether a job is running; set it once the window exists."""

    def __init__(self, busy=None):
        self.busy = busy or (lambda: False)
        self._filter = None
        self._beacon = None

    def install(self, app: QApplication) -> None:
        if sys.platform != "win32":
            return
        self._filter = _Filter(self)
        app.installNativeEventFilter(self._filter)
        # Setup sends its message to this window. It exists from the first dialog to the last, whatever the
        # program is showing, and is never visible. The filter above sees the message whichever window it goes to.
        self._beacon = QWidget()
        self._beacon.setWindowTitle(BEACON)
        self._beacon.winId()

    def answer(self) -> int:
        """Setup asked. Says whether the app is closing, and starts closing once Setup has its answer."""
        if self.busy():
            return BUSY
        w = QApplication.activeModalWidget()
        if w is not None and not getattr(w, "closes_for_setup", False):
            return IN_USE       # the consent record, the first-run screens with the recovery key, a question...
        QTimer.singleShot(0, close_everything)
        return CLOSING


class _Filter(QAbstractNativeEventFilter):
    def __init__(self, link: Link):
        super().__init__()
        import ctypes
        self.link = link
        self.message = ctypes.windll.user32.RegisterWindowMessageW(QUIT_MESSAGE)

    def nativeEventFilter(self, event_type, message):
        import ctypes.wintypes
        msg = ctypes.wintypes.MSG.from_address(int(message))
        if msg.message != self.message:
            return False, 0
        return True, self.link.answer()


def close_everything() -> None:
    """Closes the program the way the coach would: dialogs first, then the window, which locks the vault."""
    app = QApplication.instance()
    if app.focusWidget() is not None:
        app.focusWidget().clearFocus()      # a line of the transcript being edited: this keeps what was typed
    for w in app.topLevelWidgets():
        if isinstance(w, QDialog) and w.isVisible():
            w.reject()
    for w in app.topLevelWidgets():
        if w.isVisible():
            w.close()
    if not any(w.isVisible() for w in app.topLevelWidgets()):
        app.quit()


def install(app: QApplication, busy=None) -> Link:
    link = Link(busy)
    link.install(app)
    return link
