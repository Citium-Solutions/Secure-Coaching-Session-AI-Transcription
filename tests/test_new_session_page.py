import _paths  # noqa: F401  first: the app's path, the models, and a safety net for real sessions
"""The empty session page in place of a home page: New session is first in the list, it leads back from any session
(saving corrections first), searching keeps it, recordings can be dropped on the page, and the add-a-recording window
can open with them already chosen."""
import json
import os
import tempfile
from pathlib import Path

os.environ["QT_QPA_PLATFORM"] = "offscreen"; os.environ["PCT_DATA_DIR"] = tempfile.mkdtemp()
from pct import offline  # noqa: E402

offline.enable()
from PySide6.QtCore import QMimeData, QPointF, Qt, QUrl  # noqa: E402
from PySide6.QtGui import QDragEnterEvent, QDropEvent  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

app = QApplication([])
from pct import audio as A, paths, store as S, transcript as T  # noqa: E402
from pct.engine import Models  # noqa: E402
from pct.ui import main_window as MW, theme  # noqa: E402
from pct.ui.new_session import NewSessionDialog, coach_first  # noqa: E402
from pct.ui.new_session_page import NewSessionPage, recordings_in  # noqa: E402
from pct.vault import Vault  # noqa: E402

theme.apply(app)
v = Vault(paths.vault_dir()); v.create("new session passphrase"); st = S.Store(v)
truth = json.load(open(str(_paths.DATA / "en_dialogue_truth.json"), encoding="utf-8"))
segs = T.renumber([{"start": t["start"], "end": t["end"], "speaker": "S1" if t["role"] == "coach" else "S2",
                    "text": t["text"]} for t in truth])
m = S.new_meta(label="Session 25 Oct 2026", language="en", duration=100.5, status="ready", tracks=[{"name": "mix"}],
               speakers={"S1": "Coach", "S2": "Client"}, session_date="2026-10-25")
mix = str(_paths.DATA / "en_dialogue.m4a")
st.create(m); st.write_audio(m["id"], "mix", A.decode(mix)); st.save_transcript(m["id"], {"segments": segs})
s = paths.load_settings()
win = MW.MainWindow(v, s); win.start(); win.resize(1280, 820); win.show(); app.processEvents()


def click(row: int) -> None:
    rect = win.list.visualItemRect(win.list.item(row))
    QTest.mouseClick(win.list.viewport(), Qt.LeftButton, Qt.NoModifier, rect.center()); app.processEvents()


# 1. The app opens on the empty session page, with New session first in the list and highlighted.
assert win.stack.currentWidget() is win.new_page and win.current_id is None
assert win.list.item(0).data(Qt.UserRole) is None and win.list.currentItem() is win.list.item(0)
assert win.list.count() == 2, win.list.count()
print("1 the app opens on the empty session page, with New session highlighted")

# 2. A session opens; New session leads back, and a correction made just before is saved.
click(1)
assert win.stack.currentWidget() is win.view and win.current_id == m["id"]
win.view.segments[0]["text"] = "Corrected on the way out."
win.view._dirty = True
click(0)
assert win.stack.currentWidget() is win.new_page and win.current_id is None
assert win.list.currentItem() is win.list.item(0)
assert st.load_transcript(m["id"])["segments"][0]["text"] == "Corrected on the way out.", "the correction is saved"
click(1)
assert win.stack.currentWidget() is win.view
print("2 New session leads back from a session, and the session's correction is saved first")

# 3. Searching keeps New session at the top.
win.search.setText("nothing matches this"); app.processEvents()
assert win.list.count() == 1 and win.list.item(0).data(Qt.UserRole) is None
win.search.setText(""); app.processEvents()
assert win.list.count() == 2
print("3 searching keeps New session first")

# 4. Deleting the open session goes back to the empty session page.
MW.ask = lambda *a, **k: True
win.delete_session(); app.processEvents()
assert win.stack.currentWidget() is win.new_page and win.current_id is None and win.list.count() == 1
print("4 deleting the open session goes back to the empty session page")

# 5. Dropping: only recordings count, in the order they were dropped.
coach, client = str(_paths.DATA / "en_dialogue_coach.m4a"), str(_paths.DATA / "en_dialogue_client.m4a")
urls = [QUrl.fromLocalFile(str(_paths.DATA / "en_dialogue_truth.json")), QUrl.fromLocalFile(coach),
        QUrl("https://example.com/talk.mp3"), QUrl.fromLocalFile(client)]
found = recordings_in(urls)              # with forward slashes, as Qt's file chooser gives them too
assert [Path(f) for f in found] == [Path(coach), Path(client)], found
print("5 dropped recordings are recognised; other files and web links are not")

# 6. The add-a-recording window opens with them: one file for the whole session, two for coach and client.
models = Models()
d = NewSessionDialog(s, models, None, files=[mix])
assert d.mode_single.isChecked() and d.f_single.path == mix and d.f_single.info["duration"] > 90
d = NewSessionDialog(s, models, None, files=[coach, client])
assert d.mode_tracks.isChecked() and d.f_coach.path == coach and d.f_client.path == client
d = NewSessionDialog(s, models, None, files=[client, coach])    # as Windows may hand them over: by name
assert d.f_coach.path == coach and d.f_client.path == client, "the names say which is which"
assert coach_first(["a.m4a", "b.m4a"]) == ["a.m4a", "b.m4a"], "names that don't say keep their order"
d = NewSessionDialog(s, models, None, tracks=True)
assert d.mode_tracks.isChecked() and d.f_coach.path is None
print("6 the add-a-recording window opens with the files in the right boxes, or ready for separate files")

# 7. More than two files dropped: a plain message instead.
told = []
MW.tell = lambda parent, title, text, *a, **k: told.append(text)
win.models.asr_keys = lambda: ["whisper-turbo"]          # as if a speech model were installed
win.new_session(files=[mix, coach, client])
assert told and told[-1].startswith("Add one recording"), told
print("7 more than two files: a plain message")

# 7b. The page's buttons: Choose a recording... chooses the file, or the coach's and the client's, first, then goes on
# as if they had been dropped; the link under it opens the window ready for separate files; dropped recordings go
# straight to the window.
opened = []


class FakeDialog:
    def __init__(self, settings, models, parent=None, files=None, tracks=False):
        opened.append((files, tracks)); self.result_data = None

    def exec(self):
        return False                                     # as if cancelled


MW.NewSessionDialog = FakeDialog
MW.choose_recording_files = lambda parent: [mix]
win.new_page.choose.click(); app.processEvents()
assert opened[-1] == ([mix], False), opened
MW.choose_recording_files = lambda parent: [client, coach]    # both picked in the file chooser, with Ctrl
win.new_page.choose.click(); app.processEvents()
assert opened[-1] == ([client, coach], False), opened
MW.choose_recording_files = lambda parent: []          # the file chooser closed without a choice
win.new_page.choose.click(); app.processEvents()
assert len(opened) == 2, opened
win.new_page.tracks.click(); app.processEvents()
assert opened[-1] == (None, True), opened
win.new_page.files_dropped.emit([coach, client]); app.processEvents()
assert opened[-1] == ([coach, client], False), opened
print("7b Choose a recording... takes one file or both; separate files and dropped files open the window")

# 7c. Dragging over the page: a recording is accepted and lights up the drop zone, other files are not, and dropping
# the recording opens the window with it.


def mime(*files):
    md = QMimeData(); md.setUrls([QUrl.fromLocalFile(f) for f in files]); return md


page = win.new_page
md = mime(str(_paths.DATA / "en_dialogue_truth.json"))
enter = QDragEnterEvent(QPointF(50, 50), Qt.CopyAction, md, Qt.LeftButton, Qt.NoModifier)
QApplication.sendEvent(page, enter)
assert not enter.isAccepted() and not page.zone.property("dragging")
md = mime(coach)
enter = QDragEnterEvent(QPointF(50, 50), Qt.CopyAction, md, Qt.LeftButton, Qt.NoModifier)
QApplication.sendEvent(page, enter)
assert enter.isAccepted() and page.zone.property("dragging") is True
drop = QDropEvent(QPointF(50, 50), Qt.CopyAction, md, Qt.LeftButton, Qt.NoModifier)
QApplication.sendEvent(page, drop); app.processEvents()
assert drop.isAccepted() and page.zone.property("dragging") is False
assert [Path(f) for f in opened[-1][0]] == [Path(coach)] and opened[-1][1] is False, opened
print("7c a recording dragged over the page lights up the drop zone, other files don't, and dropping it opens the window")

# 8. The page says when no speech model is installed, and Lock is in the status bar.
page = NewSessionPage(Models())
assert page.no_model.isHidden() == bool(Models().asr_keys())
assert win.statusBar().isAncestorOf(win.lock_btn) and win.lock_btn.isVisibleTo(win)
print("8 the page warns when no speech model is installed, and Lock is in the status bar")
print("test_new_session_page OK")
