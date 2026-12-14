import _paths  # noqa: F401  first: the app's path, the models, and a safety net for real sessions
_paths.skip_unless_models()
import os, sys, json, tempfile
os.environ["QT_QPA_PLATFORM"] = "offscreen"; os.environ["PCT_DATA_DIR"] = tempfile.mkdtemp()
from PySide6.QtWidgets import QApplication
app = QApplication([])
from pct import paths, engine as E, audio as A, store as S, transcript as T, anonymise
from pct.ui.new_session import NewSessionDialog
from pct.ui import dialogs as DL
from pct.vault import Vault
# pretend turbo + large are installed for the dialog
d = json.load(open(str(_paths.MODELS / "installed.json"))); d["whisper-turbo"] = {"kind": "asr", "folder": "vad"}; d["whisper-large-v3"] = {"kind": "asr", "folder": "vad", "translates": True}
m = E.Models(); m.catalog = d
settings = paths.load_settings()
dlg = NewSessionDialog(settings, m)
assert not dlg.next.isEnabled()
dlg.c_record.setChecked(True); dlg.c_transcribe.setChecked(True); dlg.purpose["icf"].setChecked(True)
assert not dlg.next.isEnabled(), "needs ICF written permission"
dlg.c_icf.setChecked(True); assert dlg.next.isEnabled(); dlg._next()
assert not dlg.next.isEnabled()
dlg.f_single.path = str(_paths.DATA / "el_dialogue.m4a"); dlg.f_single.info = A.probe(dlg.f_single.path); dlg._update()
dlg.lang.setCurrentIndex(dlg.lang.findData("el")); dlg.quality.setCurrentIndex(dlg.quality.findData("accurate")); dlg.name.setText("MK 3")
assert dlg.next.isEnabled(); dlg._next(); r = dlg.result_data
print("new session:", r["mode"], r["language"], r["quality"], r["num_speakers"], r["label"], r["consent"]["purposes"], r["consent"]["icf_release"], round(r["duration"], 1))
# tracks mode
dlg2 = NewSessionDialog(settings, m); dlg2.c_record.setChecked(True); dlg2.c_transcribe.setChecked(True); dlg2.purpose["mentor"].setChecked(True); dlg2._next()
dlg2.mode_tracks.setChecked(True); assert not dlg2.next.isEnabled()
for f, p in ((dlg2.f_coach, "en_dialogue_coach.m4a"), (dlg2.f_client, "en_dialogue_client.m4a")):
    f.path = str(_paths.DATA / p); f.info = A.probe(f.path)
dlg2._update(); dlg2._next(); print("tracks:", dlg2.result_data["mode"], [n for n, _ in dlg2.result_data["files"]], dlg2.result_data["consent"]["icf_release"])
# export dialog spec
truth = json.load(open(str(_paths.DATA / "en_dialogue_truth.json")))
segs = T.renumber([{"start": t["start"], "end": t["end"], "speaker": "S1" if t["role"] == "coach" else "S2", "text": t["text"]} for t in truth])
meta = S.new_meta(language="en", speakers={"S1": "Coach", "S2": "Client"}, session_date="2026-12-10", duration=100, reviewed=True)
ed = DL.ExportDialog(meta, segs, settings, True); ed.items["txt"].setChecked(True); ed.items["mp3"].setChecked(True); ed.folder.setText("/tmp"); ed._save()
print("export spec:", ed.spec["files"])
icf = DL.IcfDialog(meta, segs, settings, True); icf.folder.setText("/tmp")
import pct.ui.dialogs as dmod; dmod.ask = lambda *a, **k: True; icf._save(); print("icf spec:", icf.spec["files"], [r["level"] for r in icf.results])
an = DL.AnonymiseDialog(segs); print("anon suggestions:", [an.table.item(i, 0).text() for i in range(an.table.rowCount())])
an.new_term.setText("Friday"); an._add(); an._next(); out, n = anonymise.apply_to_segments(segs, an.rules, an.patterns); print("anon replaced:", n, "|", out[0]["text"][:60])
sp = DL.SpeakersDialog(dict(meta, speakers={"S1": "Coach", "S2": "Client"}), segs); sp.combos["S1"].setCurrentText("Client"); sp.combos["S2"].setCurrentText("Coach"); sp._ok(); print("speakers:", sp.meta["speakers"])
cd = DL.ConsentDialog(meta); cd.purp["icf"].setChecked(True); cd.icf.setChecked(True); cd.where.setText("signed form"); cd._ok(); print("consent:", meta["consent"])
v = Vault(paths.vault_dir()); v.create("dialog test passphrase")
st = DL.SettingsDialog(settings, v, m); st.ret_a.setCurrentIndex(st.ret_a.findData(30)); st._ok(); print("settings saved:", paths.load_settings()["retention_audio_days"])
print("ALL DIALOGS OK")
