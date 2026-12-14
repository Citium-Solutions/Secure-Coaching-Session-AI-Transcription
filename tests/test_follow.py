"""1.0.5: word highlighting while playing, following the playback, Ctrl+click to play a word, clearer labels."""
import _paths  # noqa: F401  first: the app's path, the models, and a safety net for real sessions
import os, sys, json, tempfile, time
os.environ["QT_QPA_PLATFORM"] = "offscreen"; os.environ["PCT_DATA_DIR"] = tempfile.mkdtemp()
from pct import offline; offline.enable()
from PySide6.QtWidgets import QApplication
from PySide6.QtCore import Qt, QPoint, QPointF, QEvent
from PySide6.QtGui import QWheelEvent, QMouseEvent
app = QApplication([])
from pct.ui import theme; theme.apply(app)
from pct import paths, store as S, audio as A, transcript as T, engine as E
from pct.vault import Vault
from pct.ui.session_view import SessionView
from pct.ui.transcript_model import TEXT, WORD_ROLE

# A long transcript made from real word timings (the English test dialogue, repeated to fill the screen).
truth = json.load(open(str(_paths.DATA / "en_dialogue_truth.json")))
words = []
off = 0.0
for rep in range(6):
    for t in truth:
        toks = t["text"].split()
        dur = (t["end"] - t["start"]) / max(1, len(toks))
        for i, w in enumerate(toks):
            words.append({"start": off + t["start"] + i * dur, "end": off + t["start"] + (i + 1) * dur - 0.02,
                          "text": " " + w, "speaker": "S1" if t["role"] == "coach" else "S2"})
    off += truth[-1]["end"] + 2
segs = T.build_turns(words)
assert all(T.word_spans(s) and len(T.word_spans(s)) == len(s["words"]) for s in segs)
v = Vault(paths.vault_dir()); v.create("follow test passphrase"); st = S.Store(v)
meta = S.new_meta(label="Follow test", language="en", duration=off, status="ready", tracks=[{"name": "mix"}],
                  speakers={"S1": "Coach", "S2": "Client"})
st.create(meta); st.save_transcript(meta["id"], {"segments": segs})
view = SessionView(st, E.Models()); view.resize(1100, 640); view.show()
import numpy as np
view.load(meta, {"segments": segs}, np.zeros(int(off * 16000), np.float32)); app.processEvents()
view.table.resizeRowsToContents(); app.processEvents()

# Pretend to play: the model marks the line and the word, and the view follows.
type(view.player).playing = property(lambda self: True)
row = 40; seg = view.segments[row]; w = seg["words"][3]
sb = view.table.verticalScrollBar(); assert sb.value() == 0
view._position(w[0] + 0.05); app.processEvents()
assert view.model.current_row == row, view.model.current_row
c0, c1 = view.model.current_word
print("playing word:", repr(seg["text"][c0:c1]), "| expected:", repr(w[2]))
assert seg["text"][c0:c1] == w[2]
idx = view.model.index(row, TEXT)
assert view.model.data(idx, WORD_ROLE) == (c0, c1)
rect = view.table.visualRect(idx); vp = view.table.viewport().height()
line = view.text_delegate.word_line(view.table, idx, (c0, c1))
word_top = rect.top() + line[0]
print(f"scrolled to {sb.value()} px; the word is {word_top} px from the top of a {vp} px view")
assert sb.value() > 0 and 0.12 * vp <= word_top <= 0.8 * vp
# Moving on a few words in the same line does not jump the page.
before = sb.value(); view._position(seg["words"][5][0] + 0.05); app.processEvents(); assert sb.value() == before
# Turning the mouse wheel means the coach is looking elsewhere: following pauses.
ev = QWheelEvent(QPointF(200, 200), QPointF(view.table.viewport().mapToGlobal(QPoint(200, 200))), QPoint(0, 0), QPoint(0, -120),
                 Qt.NoButton, Qt.NoModifier, Qt.NoScrollPhase, False)
QApplication.sendEvent(view.table.viewport(), ev); app.processEvents()
print("after the mouse wheel, Follow is", "on" if view.follow_btn.isChecked() else "off")
assert not view.follow_btn.isChecked()
moved = sb.value(); view._position(view.segments[60]["words"][0][0] + 0.05); app.processEvents()
assert sb.value() == moved, "does not follow while Follow is off"
# Ctrl+click on a word plays from that word.
played = []
view.player.play = lambda t=None: played.append(t)
target_row = view.model.current_row
idx = view.model.index(target_row, TEXT); rect = view.table.visualRect(idx)
spans = T.word_spans(view.segments[target_row]); k = 2
doc = view.text_delegate._doc(view.table.viewOptions() if hasattr(view.table, "viewOptions") else type("O", (), {"font": view.table.font()})(), idx, view.table.columnWidth(TEXT))
cur = __import__("PySide6.QtGui", fromlist=["QTextCursor"]).QTextCursor(doc); cur.setPosition(spans[k][0] + 1)
r = doc.documentLayout().blockBoundingRect(doc.findBlock(spans[k][0]))
x = doc.findBlock(spans[k][0]).layout().lineForTextPosition(spans[k][0] + 1 - doc.findBlock(spans[k][0]).position()).cursorToX(spans[k][0] + 1 - doc.findBlock(spans[k][0]).position())[0]
y = r.top() + doc.findBlock(spans[k][0]).layout().lineForTextPosition(spans[k][0] + 1).y() + 4
pt = QPointF(rect.left() + 8 + x, rect.top() + 7 + y)
for et in (QEvent.MouseButtonPress, QEvent.MouseButtonRelease):
    me = QMouseEvent(et, pt, QPointF(view.table.viewport().mapToGlobal(pt.toPoint())), Qt.LeftButton, Qt.LeftButton if et == QEvent.MouseButtonPress else Qt.NoButton, Qt.ControlModifier)
    QApplication.sendEvent(view.table.viewport(), me)
app.processEvents()
print("Ctrl+click played from", round(played[-1], 2) if played else None, "| word starts at", round(spans[k][2], 2))
assert played and abs(played[-1] - (spans[k][2] - 0.15)) < 0.01 and view.follow_btn.isChecked()
# Labels
print("stats:", view.talk_text.text())
assert view.talk_text.text().startswith("Share of the words spoken: Coach") and "Question" not in view.talk_text.text()
assert view.anon_btn.text() == "Make an anonymised copy..."
print("FOLLOW TEST OK")
