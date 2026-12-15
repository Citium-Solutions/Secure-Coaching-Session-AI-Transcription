"""Every menu command runs (dialogs answered at once), and the session menu follows the open session."""
import _paths  # noqa: F401  first: the app's path, the models, and a safety net for real sessions
import os, json, tempfile
os.environ["QT_QPA_PLATFORM"] = "offscreen"; os.environ["PCT_DATA_DIR"] = tempfile.mkdtemp()
from pct import offline; offline.enable()
from PySide6.QtWidgets import QApplication, QDialog, QMessageBox
app = QApplication([])
from pct.ui import theme; theme.apply(app)
from pct import paths, store as S, transcript as T
from pct.vault import Vault
import pct.ui.main_window as MW
import pct.ui.dialogs as D
import numpy as np
opened = []
QDialog.exec = lambda self: (opened.append(type(self).__name__), 0)[1]
QMessageBox.exec = lambda self: (opened.append("QMessageBox:" + self.windowTitle()), 0)[1]
D.open_model_manager = lambda: opened.append("model manager")
MW.open_model_manager = D.open_model_manager
urls = []
MW.QDesktopServices.openUrl = staticmethod(lambda u: urls.append(u.toString()) or True)
en = json.load(open(str(_paths.DATA / "en_dialogue_truth.json")))
words = []
for t in en:
    toks = t["text"].split(); dur = (t["end"] - t["start"]) / max(1, len(toks))
    for i, w in enumerate(toks):
        words.append({"start": t["start"] + i * dur, "end": t["start"] + (i + 1) * dur - 0.02, "text": " " + w,
                      "speaker": "S1" if t["role"] == "coach" else "S2"})
v = Vault(paths.vault_dir()); v.create("menu passphrase"); st = S.Store(v)
m1 = S.new_meta(label="Greek session", language="el", duration=100.5, status="ready", tracks=[{"name": "mix"}],
                speakers={"S1": "Coach", "S2": "Client"}, session_date="2026-12-12", model="whisper-turbo")
st.create(m1); st.write_audio(m1["id"], "mix", np.zeros(int(100.5 * 16000), np.float32))
st.save_transcript(m1["id"], {"segments": T.build_turns(words)})
m2 = S.new_meta(label="English session", language="en", duration=100.5, status="ready", tracks=[{"name": "mix"}],
                speakers={"S1": "Coach", "S2": "Client"}, session_date="2026-12-11")
st.create(m2); st.save_transcript(m2["id"], {"segments": T.build_turns(words)})
s = paths.load_settings(); s["explainer_seen"] = "x"
win = MW.MainWindow(v, s); win.start(); win.show(); app.processEvents()

menus = {a.text().replace("&", ""): a.menu() for a in win.menuBar().actions()}
assert list(menus) == ["Session", "Tools", "Help"], list(menus)          # no File menu: Session holds it all
shortcuts = {a.text().replace("&", ""): a.shortcut().toString() for m in menus.values() for a in m.actions() if not a.shortcut().isEmpty()}
assert shortcuts == {"New session": "Ctrl+N", "Lock": "Ctrl+L", "Settings...": "Ctrl+,", "Guide": "F1"}, shortcuts
print("shortcuts:", shortcuts)

# Nothing open: every session command is off, except New session, Lock and Exit, which always work.
ALWAYS = ("New session", "Lock", "Exit")
menus["Session"].aboutToShow.emit()
state = {a.text().replace("&", ""): a.isEnabled() for a in menus["Session"].actions() if a.text()}
assert all(on == (t in ALWAYS) for t, on in state.items()), state

def run(menu, title):
    menus[menu].aboutToShow.emit()
    act = next(a for a in menus[menu].actions() if a.text().replace("&", "") == title)
    assert act.isEnabled(), f"{menu} > {title} is off"
    opened.clear(); urls.clear()
    act.trigger(); app.processEvents()
    return list(opened), list(urls)

win.open_session(m1["id"]); app.processEvents()
titles = [a.text().replace("&", "") for a in menus["Session"].actions() if a.text()]
menus["Session"].aboutToShow.emit()
titles = [a.text().replace("&", "") for a in menus["Session"].actions() if a.text() and a.text().replace("&", "") not in ALWAYS]
assert "Translate to English" in titles, titles
for t in titles:
    got = run("Session", t)
    job = win.runner.pending_for(m1["id"])
    print(f"Session > {t}: {got[0] or ('started: ' + job.title if job else '')}")
    assert got[0] or job, f"Session > {t} did nothing"
    if job:
        win.runner.cancel(job); win.runner.wait_all(60000); app.processEvents()
for menu, t in [("Tools", "Settings..."), ("Tools", "Speech models..."), ("Tools", "Privacy check..."),
                ("Help", "How the app protects your sessions..."), ("Help", "ICF and the law..."),
                ("Help", "About Secure Coaching Session AI Transcription"),
                ("Help", "Guide")]:
    got = run(menu, t)
    print(f"{menu} > {t}: {got}")
    assert got[0] or got[1], f"{menu} > {t} did nothing"

# Session > New session leads to the empty session page.
run("Session", "New session")
assert win.stack.currentWidget() is win.new_page and win.current_id is None
print("Session > New session: the empty session page")

# An English session has nothing to translate: the command is left out.
win.open_session(m2["id"]); app.processEvents()
menus["Session"].aboutToShow.emit()
titles = [a.text().replace("&", "") for a in menus["Session"].actions() if a.text()]
assert not any(t.startswith("Translate") for t in titles), titles
# The sidebar keeps only Lock among the old buttons.
from PySide6.QtWidgets import QPushButton
side = [b.text() for b in win.findChildren(QPushButton) if b.window() is win and b.isVisible()]
assert "Settings" not in side and "Privacy" not in side and "About and licences" not in side and "Lock" in side, side
help_items = [a.text().replace("&", "") for a in menus["Help"].actions() if a.text()]
assert not any("problem" in t.lower() for t in help_items), help_items
print("help menu:", help_items)
print("MENU TESTS OK")
