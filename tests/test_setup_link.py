"""Setup can close the app for an update: the app answers Setup's message, and closes only when nothing would be lost."""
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

# 2b. With a window open in front of the app it stays open, whatever was typed there. The unlock window is
#     the exception: there is nothing to lose in it.
win.show()
form = QDialog(win)
form.setModal(True)
form.show()
spin(0.3)
assert ask() == setup_link.IN_USE
spin(0.5)
assert win.isVisible() and form.isVisible() and Win.closed == 1
form.closes_for_setup = True
assert ask() == setup_link.CLOSING
spin(5, until=lambda: not win.isVisible())
assert Win.closed == 2 and not form.isVisible()
print("2b. a window open: answers IN_USE and stays open; the unlock window closes OK")

# 3. Before the link existed (or if something else carried the title), the message gets 0, Windows'
#    default for a message nobody handles. Setup takes that as "not answering" and asks the coach.
app.removeNativeEventFilter(link._filter)
assert ask() == 0
print("3. without the link: answers 0, which Setup takes as not answering OK")

# 4. The app's own window, with a real vault: a line being edited is saved, the vault is locked, and an open
#    consent record or a running job keeps it open.
from PySide6.QtWidgets import QPlainTextEdit  # noqa: E402
from pct import paths, store as S  # noqa: E402
from pct.ui import theme  # noqa: E402
from pct.ui.dialogs import ConsentDialog  # noqa: E402
from pct.ui.main_window import MainWindow  # noqa: E402
from pct.ui.transcript_model import TEXT  # noqa: E402
from pct.ui.vault_dialogs import UnlockDialog  # noqa: E402
from pct.vault import Vault  # noqa: E402

theme.apply(app)
app.setQuitOnLastWindowClosed(False)
vault = Vault(paths.vault_dir())
vault.create("setup link passphrase")
store = S.Store(vault)
meta = S.new_meta(label="Example session", language="en", duration=10.0, status="ready", tracks=[{"name": "mix"}],
                  speakers={"S1": "Coach", "S2": "Client"}, session_date="2026-12-11")
store.create(meta)
store.save_transcript(meta["id"], {"segments": [{"start": 0.0, "end": 2.0, "text": "Before", "speaker": "S1"}]})
main = MainWindow(vault, dict(paths.load_settings(), explainer_seen="x", check_updates=False))
main.start()
main.show()
main.open_session(meta["id"])
spin(0.5)
real = setup_link.Link(main.runner.busy)
consent = ConsentDialog(meta, main)
consent.setModal(True)
consent.show()
spin(0.3)
assert real.answer() == setup_link.IN_USE and main.isVisible()
consent.reject()
main.runner.busy, keep = (lambda: True), main.runner.busy
assert setup_link.Link(main.runner.busy).answer() == setup_link.BUSY
main.runner.busy = keep
table = main.view.table
table.setCurrentIndex(main.view.model.index(0, TEXT))
table.edit(main.view.model.index(0, TEXT))
editor = table.findChild(QPlainTextEdit)
assert editor is not None, "the line is being edited"
editor.setPlainText("Typed and not yet saved")
assert real.answer() == setup_link.CLOSING
spin(5, until=lambda: not main.isVisible())
assert not main.isVisible() and not vault.unlocked, "closed, with the vault locked"
assert UnlockDialog.closes_for_setup
vault.unlock("setup link passphrase")
saved = store.load_transcript(meta["id"])["segments"][0]["text"]
assert saved == "Typed and not yet saved", saved
print("4. the app itself: an edited line is saved, the vault is locked; a form or a job keeps it open OK")

print("test_setup_link.py OK")
