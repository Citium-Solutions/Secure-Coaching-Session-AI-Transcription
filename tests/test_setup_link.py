"""Setup can close the app for an update: the app answers Setup's message, and closes only when nothing is running."""
import _paths  # noqa: F401  first: the app's path, the models, and a safety net for real sessions
import ctypes
import os
import sys
import time

if sys.platform != "win32":
    print("SKIPPED: Windows only (Setup asks with a Windows message)")
    sys.exit(0)
os.environ["QT_QPA_PLATFORM"] = "windows"       # a real window, found by its title, as Setup finds it
from PySide6.QtWidgets import QApplication, QDialog, QMainWindow  # noqa: E402

app = QApplication([])
from pct import APP_NAME, setup_link  # noqa: E402

user32 = ctypes.windll.user32
user32.FindWindowW.restype = ctypes.c_void_p
user32.SendMessageTimeoutW.argtypes = [ctypes.c_void_p, ctypes.c_uint, ctypes.c_size_t, ctypes.c_size_t,
                                       ctypes.c_uint, ctypes.c_uint, ctypes.POINTER(ctypes.c_size_t)]
MESSAGE = user32.RegisterWindowMessageW(setup_link.QUIT_MESSAGE)
SMTO_ABORTIFHUNG = 2


class Win(QMainWindow):
    closed = 0

    def closeEvent(self, ev):
        Win.closed += 1
        ev.accept()


def ask(title=setup_link.BEACON) -> int:
    """What Setup does: finds the program's hidden window by its title and sends the message, waiting up to 5 seconds."""
    hwnd = user32.FindWindowW(None, title)
    assert hwnd, f"a window called {title!r} is found"
    assert not user32.IsWindowVisible(hwnd), "the hidden window is hidden"
    result = ctypes.c_size_t(0)
    ok = user32.SendMessageTimeoutW(hwnd, MESSAGE, 0, 0, SMTO_ABORTIFHUNG, 5000, ctypes.byref(result))
    assert ok, "the app answers in time"
    return result.value


def spin(seconds=0.5, until=lambda: False):
    end = time.time() + seconds
    while time.time() < end and not until():
        app.processEvents()
        time.sleep(0.02)


win = Win()
win.setWindowTitle(APP_NAME)
win.resize(400, 300)
win.show()
dlg = QDialog(win)
dlg.setWindowTitle("Consent record")
dlg.show()
spin(0.3)
busy = {"on": True}
link = setup_link.install(app, lambda: busy["on"])

# 1. In the middle of a job: it says so and stays open, dialog and all.
assert ask() == setup_link.BUSY
spin(0.5)
assert win.isVisible() and dlg.isVisible() and Win.closed == 0
print("1. busy: answers BUSY and stays open OK")

# 2. Idle: it says it is closing, then closes the dialog and the window (which, in the app, locks the vault).
busy["on"] = False
assert ask() == setup_link.CLOSING
spin(5, until=lambda: not win.isVisible())
assert Win.closed == 1 and not win.isVisible() and not dlg.isVisible()
print("2. idle: answers CLOSING, closes the dialog and the window OK")

# 3. Before the link existed (or if something else carried the title), the message gets 0, Windows'
#    default for a message nobody handles. Setup takes that as "not answering" and asks the coach.
app.removeNativeEventFilter(link._filter)
assert ask() == 0
print("3. without the link: answers 0, which Setup takes as not answering OK")

print("test_setup_link.py OK")
