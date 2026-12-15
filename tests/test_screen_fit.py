import _paths  # noqa: F401  first: the app's path, the models, and a safety net for real sessions
"""Small screens: every window fits above the taskbar, and the buttons and status bar outside its scrolling area
stay in view. Checked on the space Windows Sandbox leaves (1214 x 603) and a 1920 x 1080 laptop at 150% (1280 x 672)."""
import importlib.machinery
import importlib.util
import json
import os
import tempfile

os.environ["QT_QPA_PLATFORM"] = "offscreen"; os.environ["PCT_DATA_DIR"] = tempfile.mkdtemp()
# Offscreen, Qt finds no fonts on Windows and text comes out about a quarter shorter than on screen, which would
# hide the problem this tests. Windows' own fonts give the real sizes.
_fonts = os.path.join(os.environ.get("WINDIR", r"C:\Windows"), "Fonts")
if os.name == "nt" and os.path.isdir(_fonts):
    os.environ.setdefault("QT_QPA_FONTDIR", _fonts)
import numpy as np  # noqa: E402
from PySide6.QtCore import QPoint, QRect  # noqa: E402
from PySide6.QtWidgets import (QAbstractScrollArea, QAbstractSpinBox, QApplication, QComboBox, QLabel,  # noqa: E402
                               QLineEdit, QPushButton, QScrollArea, QStackedWidget, QStatusBar, QWidget)

app = QApplication([])
from pct import paths, store as S, transcript as T  # noqa: E402
from pct.engine import Models  # noqa: E402
from pct.ui import dialogs, explain_view, new_session, screen_fit, theme, vault_dialogs  # noqa: E402
from pct.ui import main_window as MW  # noqa: E402
from pct.vault import Vault  # noqa: E402

theme.apply(app)
dialogs.firewall_rule_present = lambda: False       # the privacy check asks Windows; not in a test

en = json.load(open(str(_paths.DATA / "en_dialogue_truth.json"), encoding="utf-8"))
segs = T.renumber([{"start": t["start"], "end": t["end"], "speaker": "S1" if t["role"] == "coach" else "S2",
                    "text": t["text"]} for t in en])
v = Vault(paths.vault_dir()); v.create("test passphrase"); st = S.Store(v)
meta = S.new_meta(label="Test session", language="en", duration=100.5, status="ready", tracks=[{"name": "mix"}],
                  speakers={"S1": "Coach", "S2": "Client"}, session_date="2026-12-12", model="whisper-turbo")
st.create(meta); st.write_audio(meta["id"], "mix", np.zeros(16000, np.float32)); st.save_transcript(meta["id"], {"segments": segs})
s = paths.load_settings()
loader = importlib.machinery.SourceFileLoader("mm", str(_paths.APP / "model_manager.pyw"))
spec = importlib.util.spec_from_loader("mm", loader); mm = importlib.util.module_from_spec(spec); loader.exec_module(mm)


def main_window():
    if not v.unlocked:                              # closing a main window locks the vault
        v.unlock("test passphrase")
    w = MW.MainWindow(v, s)
    w.start()                                       # reads the session list (from the throwaway folder)
    w.open_session(meta["id"])                      # an open session
    assert w.stack.currentWidget() is w.view
    return w


def new_session_page(notices: bool = True):
    """The main window as it opens: the empty session page. With both of its notices (what's new, and no speech
    model yet), it is at its tallest."""
    if not v.unlocked:
        v.unlock("test passphrase")
    w = MW.MainWindow(v, s)
    w.start()
    assert w.stack.currentWidget() is w.new_page
    w.new_page.news.setVisible(notices)
    w.new_page.no_model.setVisible(notices)
    return w


WINDOWS = [
    ("first-run", lambda: vault_dialogs.SetupDialog(Vault(paths.vault_dir().parent / "fresh"), s)),
    ("unlock", lambda: vault_dialogs.UnlockDialog(v)),
    ("new passphrase", lambda: vault_dialogs.NewPassphraseDialog(v)),
    ("main window", main_window),
    ("main window, new session", new_session_page),
    ("model manager", lambda: mm.ModelManager()),
    ("explanations", lambda: explain_view.ExplainDialog()),
    ("retention help", lambda: explain_view.RetentionHelpDialog(s)),
    ("new session", lambda: new_session.NewSessionDialog(s, Models())),
    ("settings", lambda: dialogs.SettingsDialog(s, v, Models())),
    ("privacy check", lambda: dialogs.PrivacyDialog(v, Models())),
    ("about", lambda: dialogs.AboutDialog()),
    ("files for ICF", lambda: dialogs.IcfDialog(dict(meta), segs, s, True)),
    ("other formats", lambda: dialogs.ExportDialog(dict(meta), segs, s, True)),
    ("anonymised copy", lambda: dialogs.AnonymiseDialog(segs)),
    ("speakers", lambda: dialogs.SpeakersDialog(dict(meta), segs)),
    ("name and label", lambda: dialogs.NameDialog(dict(meta))),
    ("consent", lambda: dialogs.ConsentDialog(dict(meta))),
    ("consent, from Files for ICF", lambda: dialogs.ConsentDialog(dict(meta), for_icf=True)),
]


def scrolls(widget) -> bool:
    """True if the widget is inside a scrolling area, where it may be scrolled out of view on purpose."""
    p = widget.parentWidget()
    while p is not None and not p.isWindow():
        if isinstance(p, QAbstractScrollArea):
            return True
        p = p.parentWidget()
    return False


def in_list_or_table(widget) -> bool:
    """True inside a table, list or text box, which lay out their own contents."""
    p = widget.parentWidget()
    while p is not None and not p.isWindow():
        if isinstance(p, QAbstractScrollArea) and not isinstance(p, QScrollArea):
            return True
        p = p.parentWidget()
    return False


def squeezed(window) -> list:
    """Parts given less height than they need, anywhere in the window, scrolling areas included: Qt squeezes them
    to make room, and their contents are cut off."""
    out = []
    for c in window.findChildren(QWidget):
        if (not c.isVisibleTo(window) or c.isWindow() or in_list_or_table(c)
                or isinstance(c.parentWidget(), (QLineEdit, QComboBox, QAbstractSpinBox))):
            continue                 # (text boxes and drop-down lists size their own small inner parts)
        need = c.minimumSizeHint().height()
        if isinstance(c, QStackedWidget):  # a stack of pages needs what the page showing needs, not its biggest page
            need = c.currentWidget().minimumSizeHint().height() if c.currentWidget() is not None else 0
        if isinstance(c, QLabel) and c.wordWrap():
            need = max(need, c.heightForWidth(c.width()))
        if c.height() + 1 < need:
            text = c.text()[:40] if isinstance(c, (QLabel, QPushButton)) else c.objectName()
            out.append((type(c).__name__, text, c.height(), need))
    return out


frame = screen_fit.TYPICAL_FRAME
problems = []
for space in (QRect(0, 0, 1214, 603), QRect(0, 0, 1280, 672)):
    size = f"{space.width()} x {space.height()}"
    for name, make in WINDOWS:
        w = make()
        screen_fit.fit_to_screen(w, space)
        w.show(); app.processEvents()
        if (w.width() + frame.left() + frame.right() > space.width()
                or w.height() + frame.top() + frame.bottom() > space.height()):
            problems.append((size, name, "too big", w.width(), w.height()))
        must_show = [b for b in w.findChildren(QPushButton) if b.isVisibleTo(w) and not scrolls(b)]
        must_show += [b for b in w.findChildren(QStatusBar) if b.isVisibleTo(w)]
        for b in must_show:
            top = b.mapTo(w, QPoint(0, 0)).y()
            if top < 0 or top + b.height() > w.height():
                problems.append((size, name, "out of view", b.text() if isinstance(b, QPushButton) else "status bar"))
        problems += [(size, name, "cut off") + c for c in squeezed(w)]
        w.close(); w.deleteLater(); app.processEvents()
    print(f"{size}: checked {len(WINDOWS)} windows")
assert not problems, "\n".join(map(str, problems))
print("every window fits, nothing is cut off, and the buttons are in view")

# On a 1920 x 1080 laptop at 150%, an open session needs no scrolling: the transcript table shrinks to fit instead.
w = main_window()
screen_fit.fit_to_screen(w, QRect(0, 0, 1280, 672)); w.show(); app.processEvents()
page = next(sa for sa in w.findChildren(QAbstractScrollArea) if getattr(sa, "widget", lambda: None)() is w.stack)
assert page.verticalScrollBar().maximum() == 0, ("the session page scrolls", page.verticalScrollBar().maximum())
print("open session on a 1280 x 672 screen: no scrolling, transcript table", w.view.table.height(), "px high")
w.close()
# The empty session page, without notices, doesn't scroll there either.
w = new_session_page(notices=False)
screen_fit.fit_to_screen(w, QRect(0, 0, 1280, 672)); w.show(); app.processEvents()
page = next(sa for sa in w.findChildren(QAbstractScrollArea) if getattr(sa, "widget", lambda: None)() is w.stack)
assert page.verticalScrollBar().maximum() == 0, ("the empty session page scrolls", page.verticalScrollBar().maximum())
print("empty session page on a 1280 x 672 screen: no scrolling")
w.close()

# A window that ends up partly off the screen is moved back on.
d = dialogs.AboutDialog(); d.show(); app.processEvents()
d.move(900, 500)
space = QRect(0, 0, 1214, 603)
assert screen_fit.keep_on_screen(d, space)
assert space.contains(d.frameGeometry()), d.frameGeometry()
d.close()

# Installed, it fits every window as it opens, using the screen it opens on.
screen_fit.install(app)
big = dialogs.ConsentDialog(dict(meta)); big.setMinimumSize(2000, 2000); big.show(); app.processEvents()
room = big.screen().availableGeometry()
assert big.width() < room.width() and big.height() < room.height(), (big.size(), room)
print("windows opened later fit too:", big.width(), "x", big.height(), "on", room.width(), "x", room.height())
big.close()
print("test_screen_fit OK")
