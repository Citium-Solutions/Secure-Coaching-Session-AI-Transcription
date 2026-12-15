"""Regression test: after the app locks and unlocks, a finished session must open when clicked."""
import _paths  # noqa: F401  first: the app's path, the models, and a safety net for real sessions
import os, sys, json, tempfile, time
os.environ["QT_QPA_PLATFORM"] = "offscreen"; os.environ["PCT_DATA_DIR"] = tempfile.mkdtemp()
from pct import offline; offline.enable()
from PySide6.QtWidgets import QApplication
from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
app = QApplication([])
from pct.ui import theme; theme.apply(app)
from pct import paths, store as S, audio as A, transcript as T
from pct.vault import Vault
import pct.ui.main_window as MW

v = Vault(paths.vault_dir()); v.create("lock click passphrase")
st = S.Store(v)
truth = json.load(open(str(_paths.DATA / "en_dialogue_truth.json")))
segs = T.renumber([{"start": t["start"], "end": t["end"], "speaker": "S1" if t["role"] == "coach" else "S2", "text": t["text"]} for t in truth])
m = S.new_meta(label="Session 25 Oct 2026", language="en", duration=100.5, status="ready", tracks=[{"name": "mix"}],
               speakers={"S1": "Coach", "S2": "Client"}, session_date="2026-10-25")
st.create(m); st.write_audio(m["id"], "mix", A.decode(str(_paths.DATA / "en_dialogue.m4a"))); st.save_transcript(m["id"], {"segments": segs})

class FakeUnlock:
    def __init__(self, vault, *a, **k): self.vault = vault
    def setWindowIcon(self, *_): pass
    def exec(self):
        self.vault.unlock(passphrase="lock click passphrase"); return True
MW.UnlockDialog = FakeUnlock

win = MW.MainWindow(v, paths.load_settings()); win.start(); win.resize(1280, 820); win.show(); app.processEvents()
def click_first():
    it = win.list.item(1); rect = win.list.visualItemRect(it)          # the first session: New session is row 0
    QTest.mouseClick(win.list.viewport(), Qt.LeftButton, Qt.NoModifier, rect.center()); app.processEvents()
assert win.stack.currentWidget() is win.new_page
click_first(); assert win.stack.currentWidget() is win.view and win.current_id == m["id"], "first click opens"
# The app locks itself (for example when a transcription finishes after 15 minutes without use), then unlocks.
win.lock(auto=True); app.processEvents()
print("after unlock:", "session" if win.stack.currentWidget() is win.view else "new session page", "| current item:", win.list.currentItem() is not None)
assert win.stack.currentWidget() is win.view and win.current_id == m["id"], "returns to the session after unlocking"
assert len(win.view.segments) == 16
# The 1.0.2 situation: another page shows while the list still highlights the session. A click must open it.
win.stack.setCurrentWidget(win.new_page); app.processEvents()
assert win.list.currentItem() is not None
click_first()
assert win.stack.currentWidget() is win.view, "clicking the highlighted session opens it"
# Lock with no session open: the empty session page after unlocking, New session highlighted, and a click still
# opens the session.
win.current_id = None; win.stack.setCurrentWidget(win.new_page); win.lock(); app.processEvents()
assert win.stack.currentWidget() is win.new_page and win.list.currentItem() is win.list.item(0)
click_first(); assert win.stack.currentWidget() is win.view
print("LOCK/CLICK TEST OK")
