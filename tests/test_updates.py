"""Check for updates: choosing the version to offer, the separate check program, and what the app shows."""
import _paths  # noqa: F401  first: the app's path, the models, and a safety net for real sessions
import os, sys, json, tempfile, time
from pathlib import Path
os.environ["QT_QPA_PLATFORM"] = "offscreen"; os.environ["PCT_DATA_DIR"] = tempfile.mkdtemp()
APP = str(_paths.APP)
sys.path.insert(0, APP)
from pct import versions as V, RELEASES_URL, __version__
D = tempfile.mkdtemp()

# --- versions
assert V.parse("1.0.8-alpha.1") < V.parse("1.0.8-alpha.2") < V.parse("1.0.8-beta.1") < V.parse("1.0.8-rc.1") < V.parse("1.0.8") < V.parse("v1.0.9")
assert V.parse("1.0.10") > V.parse("1.0.9") and V.parse("nightly") is None and V.parse("1.0") is None
assert V.label("1.0.8-alpha.2") == "1.0.8 (alpha 2)" and V.label("v1.1.0") == "1.1.0" and V.label("1.0.8-beta") == "1.0.8 (beta)"
rel = lambda tag, pre=False, draft=False: {"tag_name": tag, "prerelease": pre, "draft": draft,
                                           "html_url": f"{RELEASES_URL}/tag/{tag}", "published_at": "2026-12-20T10:00:00Z"}
pub = [rel("v1.0.8-alpha.1", True), rel("v1.0.8-alpha.2", True), rel("v1.0.9-alpha.1", True, draft=True), rel("notes"), rel("v1.0.7")]
assert V.newest(pub, "1.0.8-alpha.1")["tag_name"] == "v1.0.8-alpha.2"            # testers get the next test version
assert V.newest(pub, "1.0.8-alpha.2") is None                                     # drafts are never offered
assert V.newest(pub, "1.0.7") is None                                             # release users skip test versions
assert V.newest(pub + [rel("v1.0.8")], "1.0.7")["tag_name"] == "v1.0.8"
assert V.newest(pub + [rel("v1.0.8")], "1.0.8-alpha.2")["tag_name"] == "v1.0.8"   # and testers get the release
assert V.newest([rel("v1.0.9", pre=True)], "1.0.8") is None                       # marked pre-release on GitHub
assert V.newest([], "1.0.8") is None and V.newest("junk", "1.0.8") is None
print("versions OK")

# --- the separate check program, with a saved list of versions
import subprocess
def helper(listing):
    path = os.path.join(D, "releases.json"); open(path, "w").write(json.dumps(listing))
    env = dict(os.environ, PCT_UPDATES_URL=Path(path).as_uri())
    out = subprocess.run([sys.executable, os.path.join(APP, "check_updates.py")], capture_output=True, text=True, env=env, timeout=60)
    assert out.returncode == 0, out.stderr
    return json.loads(out.stdout.strip().splitlines()[-1])
# Whatever this version is: a test version is offered the far-future test version, a release the release.
from pct import PRERELEASE, version_label
future = [rel("v99.0.0-alpha.1", True), rel("v98.0.0"), rel("v0.0.1")]
WANT = "99.0.0-alpha.1" if PRERELEASE else "98.0.0"
r = helper(future); print("helper, newer version:", r)
assert r["status"] == "update" and r["version"] == WANT and r["prerelease"] == PRERELEASE and r["url"].startswith(RELEASES_URL + "/") and r["current"] == __version__
r = helper([rel("v0.0.1")]); print("helper, nothing newer:", r); assert r["status"] == "current"
r = helper([]); assert r["status"] == "current"
env = dict(os.environ, PCT_UPDATES_URL="file:///nonexistent/releases.json")
out = subprocess.run([sys.executable, os.path.join(APP, "check_updates.py")], capture_output=True, text=True, env=env, timeout=60)
r = json.loads(out.stdout); print("helper, unreachable:", r); assert r["status"] in ("offline", "error")

# --- the app's reading of the answer: only this app's download page is ever opened
from pct.ui.updates import read_answer
bad = read_answer(json.dumps({"status": "update", "version": "9.9.9", "url": "https://example.com/evil"}))
assert bad["url"] == RELEASES_URL, bad
assert read_answer("Traceback ...")["status"] == "error" and read_answer('{"status": "update"}')["status"] == "error"
assert read_answer('{"status": "weird"}')["status"] == "error"

# --- what the app shows
from PySide6.QtWidgets import QApplication, QMessageBox, QProgressDialog
app = QApplication([])
from pct.ui import theme; theme.apply(app)
from pct import paths
from pct.vault import Vault
import pct.ui.main_window as MW
shown = []
QMessageBox.exec = lambda self: (shown.append((self.windowTitle(), self.text())), QMessageBox.No)[1]
opened = []
MW.QDesktopServices.openUrl = staticmethod(lambda u: opened.append(u.toString()) or True)
v = Vault(paths.vault_dir()); v.create("update passphrase")
s = paths.load_settings(); s["explainer_seen"] = "x"
assert s["check_updates"] is True
win = MW.MainWindow(v, s); win.start(); win.resize(1280, 820); win.show(); app.processEvents()

def wait_answer(timeout=60):
    t0 = time.time()
    while win._update_check is not None and time.time() - t0 < timeout:
        app.processEvents(); time.sleep(0.05)
    app.processEvents()

open(os.path.join(D, "releases.json"), "w").write(json.dumps(future))
os.environ["PCT_UPDATES_URL"] = Path(D, "releases.json").as_uri()
win.check_for_updates(automatic=True); wait_answer()
assert win.update_box.isVisible() and V.label(WANT) in win.update_bar.text.text() and not shown, (shown, win.update_bar.text.text())
print("bar:", win.update_bar.text.text())
win.grab().save(str(_paths.SHOTS / "40_update_bar.png"))
win.update_bar._open.click(); assert opened[-1].startswith(RELEASES_URL + "/tag/"), opened
win.update_bar.dismissed.emit(); app.processEvents(); assert not win.update_box.isVisible()

# Help > Check for updates: the answer is always shown
menus = {a.text().replace("&", ""): a.menu() for a in win.menuBar().actions()}
act = next(a for a in menus["Help"].actions() if a.text().replace("&", "") == "Check for updates...")
act.trigger(); wait_answer()
print("manual, update:", shown[-1]); assert shown[-1][0] == "Check for updates" and f"{V.label(WANT)} is available" in shown[-1][1]
open(os.path.join(D, "releases.json"), "w").write(json.dumps([rel("v0.0.1")]))
act.trigger(); wait_answer()
print("manual, current:", shown[-1]); assert f"You have the latest version, {version_label()}." == shown[-1][1]
os.environ["PCT_UPDATES_URL"] = "file:///nonexistent/releases.json"
act.trigger(); wait_answer()
print("manual, offline:", shown[-1]); assert shown[-1][1].startswith("Couldn't check for updates")
n = len(shown)
win.check_for_updates(automatic=True); wait_answer(); assert len(shown) == n, "the start-up check stays quiet"
# Settings has the switch, and it is saved
from pct.ui.dialogs import SettingsDialog, PrivacyDialog
d = SettingsDialog(s, v, win.models, win); assert d.updates.isChecked(); d.updates.setChecked(False); d._ok()
assert paths.load_settings()["check_updates"] is False
pd = PrivacyDialog(v, win.models, win); app.processEvents()
print("UPDATE TESTS OK")
