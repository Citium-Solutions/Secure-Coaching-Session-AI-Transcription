import _paths  # noqa: F401  first: the app's path, the models, and a safety net for real sessions
"""Files for ICF, when no written permission for ICF assessment is recorded: the check says where the consent record
is, and a button opens it. Once the permission is saved there, the check passes without leaving the window, and the
update is saved and noted in the session's history, as from the Session menu."""
import json
import os
import tempfile

os.environ["QT_QPA_PLATFORM"] = "offscreen"; os.environ["PCT_DATA_DIR"] = tempfile.mkdtemp()
from pct import offline  # noqa: E402

offline.enable()
from PySide6.QtWidgets import QApplication  # noqa: E402

app = QApplication([])
from pct import audio as A, export, paths, store as S, transcript as T  # noqa: E402
from pct.ui import dialogs as DL, main_window as MW, theme  # noqa: E402
from pct.vault import Vault  # noqa: E402

theme.apply(app)
v = Vault(paths.vault_dir()); v.create("icf consent passphrase"); st = S.Store(v)
truth = json.load(open(str(_paths.DATA / "en_dialogue_truth.json"), encoding="utf-8"))
segs = T.renumber([{"start": t["start"], "end": t["end"], "speaker": "S1" if t["role"] == "coach" else "S2",
                    "text": t["text"]} for t in truth])
no_permission = {"recording": True, "transcription": True, "purposes": ["reflection"], "icf_release": False,
                 "where_kept": "", "date": "2026-10-25"}
s = paths.load_settings()


def tick_and_save(self):
    """The consent record, as if the coach ticked the ICF use and the written permission, then chose Save."""
    self.purp["icf"].setChecked(True); self.icf.setChecked(True); self._ok()
    return True


# 1. The check says where the consent record is, and is marked as put right there.
meta = S.new_meta(label="Session 25 Oct 2026", language="en", duration=100.5, status="ready",
                  tracks=[{"name": "mix"}], speakers={"S1": "Coach", "S2": "Client"}, session_date="2026-10-25",
                  consent=dict(no_permission))
check = next(c for c in export.icf_checks(meta, segs, include_english=False, audio_available=True, audio_mb=0.8)
             if "written permission" in c["text"])
assert check["level"] == "fail" and check["fix"] == "consent", check
assert "(Session > Consent record)" in check["text"], check["text"]
print("1 the check says where the consent record is")

# 2. Without a way to save the consent record, the window doesn't offer to update it.
d = DL.IcfDialog(meta, segs, s, True)
assert d.consent_btn is None
print("2 no button where the update couldn't be saved")

# 3. With one: the button is there. Cancelling changes nothing; saving the permission passes the check here and now.
saved = []
d = DL.IcfDialog(meta, segs, s, True, on_consent_saved=saved.append)
assert d.consent_btn is not None and d.consent_btn.text() == "Update the consent record..."
DL.ConsentDialog.exec = lambda self: False
d.consent_btn.click(); app.processEvents()
assert not saved and meta["consent"]["icf_release"] is False and d.consent_btn is not None
DL.ConsentDialog.exec = tick_and_save
d.consent_btn.click(); app.processEvents()
assert saved == [meta] and meta["consent"]["icf_release"] is True
assert d.consent_btn is None, "the button goes once the permission is recorded"
ok = [r for r in d.results if "written permission" in r["text"]]
assert ok and ok[0]["level"] == "ok", ok
print("3 cancelling changes nothing; saving the permission passes the check without leaving the window")

# 4. From the app: the update is saved in the vault and noted in the session's history.
m = S.new_meta(label="Session 26 Oct 2026", language="en", duration=100.5, status="ready", tracks=[{"name": "mix"}],
               speakers={"S1": "Coach", "S2": "Client"}, session_date="2026-10-26", consent=dict(no_permission))
st.create(m); st.write_audio(m["id"], "mix", A.decode(str(_paths.DATA / "en_dialogue.m4a")))
st.save_transcript(m["id"], {"segments": segs})
win = MW.MainWindow(v, s); win.start(); win.resize(1280, 820); win.show(); app.processEvents()
win.open_session(m["id"]); app.processEvents()
seen = []


def use_the_button(self):
    """Files for ICF, as if the coach used the button, then closed the window without saving files."""
    seen.append(self.consent_btn is not None)
    self.consent_btn.click(); app.processEvents()
    seen.append(self.consent_btn is None)
    return False


DL.IcfDialog.exec = use_the_button
win.icf_files(); app.processEvents()
assert seen == [True, True], seen
stored = st.load_meta(m["id"])
assert stored["consent"]["icf_release"] is True and "icf" in stored["consent"]["purposes"], stored["consent"]
assert stored["events"][-1]["what"] == "Consent record updated", stored["events"][-1]
print("4 from the app, the update is saved and noted in the session's history")
print("test_icf_consent OK")
