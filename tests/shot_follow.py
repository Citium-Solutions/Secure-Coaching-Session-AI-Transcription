import _paths  # noqa: F401  first: the app's path, the models, and a safety net for real sessions
import os, sys, json, tempfile
os.environ["QT_QPA_PLATFORM"] = "offscreen"; os.environ["PCT_DATA_DIR"] = tempfile.mkdtemp()
from pct import offline; offline.enable()
from PySide6.QtWidgets import QApplication
app = QApplication([])
from pct.ui import theme; theme.apply(app)
from pct import paths, store as S, transcript as T, engine as E
from pct.vault import Vault
import pct.ui.main_window as MW
import numpy as np
truth = json.load(open(str(_paths.DATA / "en_dialogue_truth.json")))
words, off = [], 0.0
for rep in range(3):
    for t in truth:
        toks = t["text"].split(); dur = (t["end"] - t["start"]) / max(1, len(toks))
        for i, w in enumerate(toks):
            words.append({"start": off + t["start"] + i * dur, "end": off + t["start"] + (i + 1) * dur - 0.02, "text": " " + w,
                          "speaker": "S1" if t["role"] == "coach" else "S2"})
    off += truth[-1]["end"] + 2
segs = T.build_turns(words)
v = Vault(paths.vault_dir()); v.create("shot passphrase"); st = S.Store(v)
meta = S.new_meta(label="JS session 2", language="en", duration=off, status="ready", tracks=[{"name": "mix"}],
                  speakers={"S1": "Coach", "S2": "Client"}, session_date="2026-12-12")
st.create(meta); st.write_audio(meta["id"], "mix", np.zeros(int(off * 16000), np.float32)); st.save_transcript(meta["id"], {"segments": segs})
s = paths.load_settings(); s["explainer_seen"] = "1.0.5"
win = MW.MainWindow(v, s); win.start(); win.resize(1280, 820); win.show(); app.processEvents()
win.open_session(meta["id"]); app.processEvents(); win.view.table.resizeRowsToContents()
type(win.view.player).playing = property(lambda self: True)
row = 21; w = win.view.segments[row]["words"][9]
win.view._position(w[0] + 0.05); app.processEvents()
win.grab().save(str(_paths.SHOTS / "20_follow.png")); print("saved")
