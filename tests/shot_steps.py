import _paths  # noqa: F401  first: the app's path, the models, and a safety net for real sessions
import os, sys, json, tempfile
os.environ["QT_QPA_PLATFORM"] = "offscreen"; os.environ["PCT_DATA_DIR"] = tempfile.mkdtemp()
from pct import offline; offline.enable()
from PySide6.QtWidgets import QApplication
from PySide6.QtCore import Qt, QPoint
from PySide6.QtTest import QTest
app = QApplication([])
from pct.ui import theme; theme.apply(app)
from pct import paths, store as S, transcript as T
from pct.vault import Vault
import pct.ui.main_window as MW
from pct.ui.dialogs import NameDialog
import numpy as np
truth = json.load(open(str(_paths.DATA / "el_dialogue_truth.json"), encoding="utf-8")) if os.path.exists(str(_paths.DATA / "el_dialogue_truth.json")) else None
en = json.load(open(str(_paths.DATA / "en_dialogue_truth.json")))
words = []
for t in en:
    toks = t["text"].split(); dur = (t["end"] - t["start"]) / max(1, len(toks))
    for i, w in enumerate(toks):
        words.append({"start": t["start"] + i * dur, "end": t["start"] + (i + 1) * dur - 0.02, "text": " " + w, "speaker": "S1" if t["role"] == "coach" else "S2"})
segs = T.build_turns(words)
v = Vault(paths.vault_dir()); v.create("shot passphrase"); st = S.Store(v)
out = tempfile.mkdtemp()
m1 = S.new_meta(label="MK session 3", tag="For my PCC application", language="en", duration=100.5, status="ready",
                tracks=[{"name": "mix"}], speakers={"S1": "Coach", "S2": "Client"}, session_date="2026-12-12", model="whisper-turbo")
st.create(m1); st.write_audio(m1["id"], "mix", np.zeros(int(100.5 * 16000), np.float32)); st.save_transcript(m1["id"], {"segments": segs})
m2 = S.new_meta(label="Session 25 Oct 2026", language="en", duration=2113.0, status="ready", tracks=[{"name": "mix"}],
                speakers={"S1": "Coach", "S2": "Client"}, session_date="2026-10-25", reviewed=True)
st.create(m2); st.save_transcript(m2["id"], {"segments": segs})
for n in ("Transcript.docx", "Recording.mp3"):
    open(os.path.join(out, n), "w").write("x")
m2["exports"] = [{"path": os.path.join(out, "Transcript.docx"), "kind": "icf", "at": "2026-12-13T10:00:00"},
                 {"path": os.path.join(out, "Recording.mp3"), "kind": "icf", "at": "2026-12-13T10:00:00"}]
st.save_meta(m2)
s = paths.load_settings(); s["explainer_seen"] = "1.0.5"
win = MW.MainWindow(v, s); win.start(); win.resize(1280, 820); win.show(); app.processEvents()
win.open_session(m1["id"]); app.processEvents(); win.view.table.resizeRowsToContents(); app.processEvents()
# hover a line to show the pencil
idx = win.view.model.index(2, 2); r = win.view.table.visualRect(idx)
QTest.mouseMove(win.view.table.viewport(), r.center()); app.processEvents()
win.grab().save(str(_paths.SHOTS / "30_steps_check.png"))
win.open_session(m2["id"]); app.processEvents(); win.view.table.resizeRowsToContents(); app.processEvents()
win.grab().save(str(_paths.SHOTS / "31_steps_share.png"))
win.view.show_step(3); app.processEvents(); win.grab().save(str(_paths.SHOTS / "32_steps_anon.png"))
d = NameDialog(dict(m1)); d.show(); app.processEvents(); d.grab().save(str(_paths.SHOTS / "33_name_label.png"))
print("steps for m1:", [(it.state, it.status.text()) for it in win.view.steps.items])
