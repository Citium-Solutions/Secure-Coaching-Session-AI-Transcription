"""Tests for 1.0.3 and later: explanations, wizard pages, recent languages, retention helper, estimates, consent layout."""
import _paths  # noqa: F401  first: the app's path, the models, and a safety net for real sessions
import os, sys, json, tempfile, time
os.environ["QT_QPA_PLATFORM"] = "offscreen"; os.environ["PCT_DATA_DIR"] = tempfile.mkdtemp()
from PySide6.QtWidgets import QApplication
from PySide6.QtCore import Qt
app = QApplication([])
from pct import paths, machine as M, explain, retention_rules as R, jobs, power, engine as E, audio as A, __version__
from pct.ui import theme
theme.apply(app)
from pct.ui.vault_dialogs import SetupDialog, language_combo
from pct.ui.explain_view import ExplainDialog, RetentionHelpDialog
from pct.ui.new_session import NewSessionDialog
from pct.vault import Vault

# --- machine estimates
assert M.describe_range(8.2, 12.4) == "about 8 to 10 minutes", M.describe_range(8.2, 12.4)
print("ranges:", M.describe_range(8.2, 12.4), "|", M.describe_range(22, 38), "|", M.describe_range(70, 130), "|", M.describe_range(3, 3.4))
lo, hi = M.minutes_per_hour("whisper-turbo", 6.5)
assert 20 < lo < 25 and 35 < hi < 37, (lo, hi)
f16 = {"ram_gb": 15.7}; f8 = {"ram_gb": 7.8}; f4 = {"ram_gb": 3.9}
r16 = M.recommend(f16, 2.0, True); r8 = M.recommend(f8, 2.0, True); r4 = M.recommend(f4, 2.0, False)
assert r16["whisper-large-v3"][0] and r16["translate"][0] and not r16["whisper-small"][0]
assert not r8["whisper-large-v3"][0] and r8["translate"][0]
assert r4["whisper-small"][0] and not r4["whisper-large-v3"][0] and not r4["translate"][0]
assert M.recommend(f16, 20.0, False)["whisper-small"][0], "slow computer should get Light"
print("recommend 16GB:", {k: v[0] for k, v in r16.items()}, "| 8GB:", {k: v[0] for k, v in r8.items()}, "| 4GB:", {k: v[0] for k, v in r4.items()})
print("memory:", M.memory_verdict(3.9)[0], M.memory_verdict(5.8)[0], M.memory_verdict(7.8)[0], M.memory_verdict(15.7)[0])
st = {}; M.learn(st, "whisper-turbo", 600, 3600); M.learn(st, "whisper-turbo", 1200, 3600)
assert abs(st["speed"]["whisper-turbo"] - (0.6 * (600 / 3600) + 0.4 * (1200 / 3600))) < 1e-3
est = M.estimate_job_minutes("whisper-turbo", 3600, True, st)
print("learned estimate for an hour:", M.describe_range(*est))
f = M.facts("/tmp"); print("facts:", {k: (round(v, 1) if isinstance(v, float) else v) for k, v in f.items()})
assert f["ram_gb"] and f["threads"]

# --- eta text
j = jobs.Job("transcribe", "x", "Transcribing", None); j.started_at = time.monotonic() - 60; j.progress = 0.25
print("eta at 25% after 60 s:", jobs.eta_text(j)); assert "3 minutes left" in jobs.eta_text(j)
j2 = jobs.Job("transcribe", "x", "Transcribing", None); j2.started_at = time.monotonic() - 2; j2.progress = 0.02; j2.estimate = (10, 15)
print("eta from estimate:", jobs.eta_text(j2)); assert jobs.eta_text(j2) == "about 10 to 15 minutes left"
battery = power.on_battery()
if power.IS_WIN:
    assert battery in (True, False, None), battery   # Windows reads the real power state
else:
    assert battery is None, battery                  # elsewhere it's always unknown

# --- explanations
for s in explain.SECTIONS:
    h = explain.to_html(s, heading=True); assert s["title"].replace("'", "&#x27;") in h, s["key"]
print("sections:", [s["tab"] for s in explain.SECTIONS])
assert "not legal advice" in explain.to_html(explain.RETENTION)

# --- retention helper rules
print("notes uk/[eu,us]:", len(R.notes("uk", ["eu", "us", "uk"])), "| suggest:", R.suggest(["reflection"]), R.suggest(["mentor", "reflection"])[0], R.suggest(["icf", "mentor"])[0], R.suggest([])[0])
assert R.suggest(["reflection"])[0] == 30 and R.suggest(["mentor", "reflection"])[0] == 90 and R.suggest(["icf"])[0] == 365

settings = paths.load_settings()
assert settings["recent_languages"] == [] and settings["check_updates"] is True, settings
# --- settings from earlier versions: the languages the coach ticked start the list of recent ones
paths.settings_path().write_text(json.dumps({"default_language": "el", "retention_audio_days": 60}))
s2 = paths.load_settings(); assert s2["recent_languages"] == ["el"] and "default_language" not in s2, s2
paths.settings_path().write_text(json.dumps({"session_languages": ["en", "el"], "last_language": "el"}))
s2 = paths.load_settings(); assert s2["recent_languages"] == ["el", "en"], s2
paths.remember_language(s2, "fr"); assert s2["recent_languages"] == ["fr", "el", "en"] and s2["last_language"] == "fr"
paths.remember_language(s2, "auto"); assert s2["last_language"] == "fr"
for code in ("de", "it", "es", "pt", "el"):
    paths.remember_language(s2, code)
assert s2["recent_languages"] == ["el", "pt", "es", "it", "de", "fr"], s2["recent_languages"]
paths.save_settings(s2)
assert "session_languages" not in json.loads(paths.settings_path().read_text())
paths.settings_path().unlink()

# --- language combo
c = language_combo("en", allow_auto=True, preferred=["el", "en"])
print("combo first items:", [c.itemText(i) for i in range(4)])
assert c.itemData(0) == "el" and c.itemData(1) == "en" and c.currentData() == "en"

# --- wizard: 7 pages, explanation pages, prefs saved
v = Vault(paths.vault_dir())
w = SetupDialog(v, settings); w.resize(700, 640); w.show(); app.processEvents()
titles = []
for i in range(4):
    assert w.stack.currentIndex() == i; titles.append(w.step.text()); w._next(); app.processEvents()
assert w.stack.currentIndex() == SetupDialog.PASS and not w.next.isEnabled()
w.p1.setText("a test passphrase for the wizard"); w.p2.setText("a test passphrase for the wizard"); assert w.next.isEnabled(); w._next()
assert w.stack.currentIndex() == SetupDialog.KEY and not w.next.isEnabled() and not w.back.isVisible()
w.key_ok.setChecked(True); w._next(); assert w.stack.currentIndex() == SetupDialog.PREFS and w.next.text() == "Finish"
w._back(); assert w.stack.currentIndex() == SetupDialog.KEY; w._next()
assert not hasattr(w, "langs") and w.updates.isChecked()
w.updates.setChecked(False)
w.ret.setCurrentIndex(w.ret.findData(180)); w._next()
saved = paths.load_settings()
print("wizard steps:", titles, "| saved:", saved["recent_languages"], saved["retention_audio_days"], saved["explainer_seen"])
assert saved["recent_languages"] == [] and saved["retention_audio_days"] == 180 and saved["explainer_seen"] == __version__
assert saved["check_updates"] is False

# --- retention help dialog
rh = RetentionHelpDialog(saved); rh.coach.setCurrentIndex(rh.coach.findData("uk")); rh.client["eu"].setChecked(True); rh.purpose["mentor"].setChecked(True)
app.processEvents(); assert rh.suggested == 90 and rh.use.text() == "Use 90 days", rh.use.text()
rh._use(); assert rh.days == 90 and saved["coach_region"] == "uk" and "client_regions" not in saved
ed = ExplainDialog(None, "sources"); assert ed.tabs.currentIndex() == 3 and ed.tabs.count() == 5

# --- consent page: ICF permission sits right under 'An ICF credential application', and nothing forces the page wide
os.environ.pop("PCT_MODELS_DIR")
m = E.Models(str(_paths.MODELS))
ns = NewSessionDialog(dict(saved, recent_languages=["el", "en"], last_language="en"), m); ns.resize(680, 640); ns.show(); app.processEvents()
pl = ns.purpose["icf"].parentWidget().layout()
idx_icf = pl.indexOf(ns.purpose["icf"]); idx_box = pl.indexOf(ns.icf_box); idx_other = pl.indexOf(ns.purpose["other"])
assert idx_box == idx_icf + 1 and idx_other == idx_box + 1, (idx_icf, idx_box, idx_other)
ns.purpose["icf"].setChecked(True); app.processEvents()
page = ns.stack.widget(0).widget()
print("consent page min width:", page.minimumSizeHint().width(), "| viewport:", ns.stack.widget(0).viewport().width())
assert page.minimumSizeHint().width() <= ns.stack.widget(0).viewport().width() + 2
ns.c_record.setChecked(True); ns.c_transcribe.setChecked(True); assert not ns.next.isEnabled()
ns.c_icf.text.clicked.emit(); assert ns.c_icf.isChecked() and ns.next.isEnabled()   # clicking the words ticks the box
ns._next(); assert ns.lang.currentData() == "en" and ns.lang.itemData(0) == "el"
ns.f_single.path = str(_paths.DATA / "en_dialogue.m4a"); ns.f_single.info = A.probe(ns.f_single.path); ns._update()
print("eta line (no data yet):", ns.eta.text()[:80])
ns.settings["speed"] = {"whisper-turbo": 0.3}; ns._update(); print("eta line (learned):", ns.eta.text()[:80])
if _paths.has_models("whisper-turbo"):     # the estimate needs the Standard model to be installed
    assert ns.eta.text().startswith("On this computer this takes about")
print("V103 TESTS OK")
