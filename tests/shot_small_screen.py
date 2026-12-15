import _paths  # noqa: F401  first: the app's path, the models, and a safety net for real sessions
"""Screenshots of the tallest windows on a small screen: the space Windows Sandbox leaves (1214 x 603), the size of
a 1366 x 768 laptop at 125%. Look at them after changing a window's layout: the buttons must be in view."""
import importlib.machinery
import importlib.util
import json
import os
import tempfile

os.environ["QT_QPA_PLATFORM"] = "offscreen"; os.environ["PCT_DATA_DIR"] = tempfile.mkdtemp()
_fonts = os.path.join(os.environ.get("WINDIR", r"C:\Windows"), "Fonts")
if os.name == "nt" and os.path.isdir(_fonts):
    os.environ.setdefault("QT_QPA_FONTDIR", _fonts)       # real text sizes (offscreen finds no fonts on Windows)
import numpy as np  # noqa: E402
from PySide6.QtCore import QRect  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

app = QApplication([])
from pct import paths, store as S, transcript as T  # noqa: E402
from pct.ui import dialogs, screen_fit, theme, vault_dialogs  # noqa: E402
from pct.ui import main_window as MW  # noqa: E402
from pct.vault import Vault  # noqa: E402

theme.apply(app)
SPACE = QRect(0, 0, 1214, 603)
en = json.load(open(str(_paths.DATA / "en_dialogue_truth.json"), encoding="utf-8"))
segs = T.renumber([{"start": t["start"], "end": t["end"], "speaker": "S1" if t["role"] == "coach" else "S2",
                    "text": t["text"]} for t in en])
v = Vault(paths.vault_dir()); v.create("shot passphrase"); st = S.Store(v)
meta = S.new_meta(label="MK session 3", language="en", duration=100.5, status="ready", tracks=[{"name": "mix"}],
                  speakers={"S1": "Coach", "S2": "Client"}, session_date="2026-12-12", model="whisper-turbo")
st.create(meta); st.write_audio(meta["id"], "mix", np.zeros(16000, np.float32)); st.save_transcript(meta["id"], {"segments": segs})
s = paths.load_settings(); s["explainer_seen"] = "1.0.5"


def shot(w, name):
    screen_fit.fit_to_screen(w, SPACE)
    w.show(); app.processEvents()
    w.grab().save(str(_paths.SHOTS / f"60_small_{name}.png"))
    print(f"60_small_{name}.png: {w.width()} x {w.height()}")


setup = vault_dialogs.SetupDialog(Vault(paths.vault_dir().parent / "fresh"), s)
shot(setup, "welcome")
setup.stack.setCurrentIndex(vault_dialogs.SetupDialog.PREFS); app.processEvents()
setup.grab().save(str(_paths.SHOTS / "60_small_preferences.png")); print("60_small_preferences.png")
setup.close()
win = MW.MainWindow(v, s); win.start()
shot(win, "new")                                # the empty session page
win.open_session(meta["id"]); app.processEvents()
win.grab().save(str(_paths.SHOTS / "60_small_session.png")); print("60_small_session.png")
win.close()
shot(dialogs.ConsentDialog(dict(meta)), "consent")
loader = importlib.machinery.SourceFileLoader("mm", str(_paths.APP / "model_manager.pyw"))
spec = importlib.util.spec_from_loader("mm", loader); mm = importlib.util.module_from_spec(spec); loader.exec_module(mm)
shot(mm.ModelManager(), "models")
