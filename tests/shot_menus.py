"""Screenshots of the main window with its menu bar, each menu opened, and Settings."""
import _paths  # noqa: F401  first: the app's path, the models, and a safety net for real sessions
import os, sys, json, tempfile
os.environ["QT_QPA_PLATFORM"] = "offscreen"; os.environ["PCT_DATA_DIR"] = tempfile.mkdtemp()
from pct import offline; offline.enable()
from PySide6.QtWidgets import QApplication
from PySide6.QtGui import QPainter, QPixmap
from PySide6.QtCore import QPoint
app = QApplication([])
from pct.ui import theme; theme.apply(app)
from pct import paths, store as S, transcript as T
from pct.vault import Vault
import pct.ui.main_window as MW
from pct.ui.dialogs import SettingsDialog
import numpy as np
OUT = str(_paths.SHOTS)
en = json.load(open(str(_paths.DATA / "en_dialogue_truth.json")))
words = []
for t in en:
    toks = t["text"].split(); dur = (t["end"] - t["start"]) / max(1, len(toks))
    for i, w in enumerate(toks):
        words.append({"start": t["start"] + i * dur, "end": t["start"] + (i + 1) * dur - 0.02, "text": " " + w,
                      "speaker": "S1" if t["role"] == "coach" else "S2"})
segs = T.build_turns(words)
v = Vault(paths.vault_dir()); v.create("shot passphrase"); st = S.Store(v)
m1 = S.new_meta(label="MK session 3", tag="For my PCC application", language="el", duration=100.5, status="ready",
                tracks=[{"name": "mix"}], speakers={"S1": "Coach", "S2": "Client"}, session_date="2026-12-12",
                model="whisper-turbo")
st.create(m1); st.write_audio(m1["id"], "mix", np.zeros(int(100.5 * 16000), np.float32))
st.save_transcript(m1["id"], {"segments": segs})
s = paths.load_settings(); s["explainer_seen"] = __import__("pct").__version__; s["recent_languages"] = ["el", "en"]
win = MW.MainWindow(v, s); win.start(); win.resize(1280, 820); win.show(); app.processEvents()
win.grab().save(f"{OUT}/10_home.png")
# Session menu with nothing open: everything disabled
win._fill_session_menu()
print("no session:", [(a.text(), a.isEnabled()) for a in win.session_menu.actions() if a.text()])
win.open_session(m1["id"]); app.processEvents(); win.view.table.resizeRowsToContents(); app.processEvents()
win._fill_session_menu()
print("session open:", [(a.text(), a.isEnabled()) for a in win.session_menu.actions() if a.text()])

def shot_menu(name, title):
    """The window with one menu open, drawn together (offscreen popups are separate windows)."""
    mb = win.menuBar()
    act = next(a for a in mb.actions() if a.text().replace("&", "") == title)
    menu = act.menu()
    menu.aboutToShow.emit()
    geo = mb.actionGeometry(act)
    menu.adjustSize()
    base = win.grab()
    p = QPainter(base)
    p.drawPixmap(geo.bottomLeft() + QPoint(0, 1), menu.grab())
    p.end()
    base.copy(0, 0, 760, 470).save(f"{OUT}/{name}.png")

for i, t in enumerate(["File", "Session", "Tools", "Help"]):
    shot_menu(f"2{i}_menu_{t.lower()}", t)
d = SettingsDialog(s, v, win.models, win); d.show(); app.processEvents(); d.grab().save(f"{OUT}/30_settings.png")
print("footer:", win.view.talk_text.text())
print("ok")
