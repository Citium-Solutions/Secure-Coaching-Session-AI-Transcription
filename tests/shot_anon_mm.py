import _paths  # noqa: F401  first: the app's path, the models, and a safety net for real sessions
import os, sys, json, tempfile, shutil
os.environ["QT_QPA_PLATFORM"] = "offscreen"; os.environ["PCT_DATA_DIR"] = tempfile.mkdtemp()
_paths.skip_unless_models("whisper-turbo")
have = json.load(open(str(_paths.MODELS / "installed.json"))); have["whisper-turbo"]["pin"] = "hf:old@1234"
os.environ["PCT_MODELS_DIR"] = str(_paths.models_copy(have))
from PySide6.QtWidgets import QApplication
app = QApplication([])
from pct.ui import theme; theme.apply(app)
from pct import transcript as T, machine as M
M.load = lambda install_dir=None: {"probe_s": 2.4, "checked": "2026-12-13"}
from pct.ui.dialogs import AnonymiseDialog
truth = json.load(open(str(_paths.DATA / "en_dialogue_truth.json")))
segs = T.renumber([{"start": t["start"], "end": t["end"], "speaker": "S1", "text": t["text"]} for t in truth])
segs[3]["text"] += " Email me at sarah.jones@example.com if anything changes."
a = AnonymiseDialog(segs); a.resize(680, 700); a.show(); app.processEvents(); a.grab().save(str(_paths.SHOTS / "21_anonymise.png"))
import importlib.machinery, importlib.util
loader = importlib.machinery.SourceFileLoader("mm", str(_paths.APP / "model_manager.pyw"))
spec = importlib.util.spec_from_loader("mm", loader); mm = importlib.util.module_from_spec(spec); loader.exec_module(mm)
w = mm.ModelManager(); w.resize(720, 900); w.show(); app.processEvents(); w.grab().save(str(_paths.SHOTS / "22_model_update.png"))
print("update boxes visible:", [k for k, up in w.updates.items() if not up.holder.isHidden()], "| changes:", w._changes())
