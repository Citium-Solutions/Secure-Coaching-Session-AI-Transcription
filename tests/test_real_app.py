import _paths  # noqa: F401  first: the app's path, the models, and a safety net for real sessions
_paths.skip_unless_models("whisper-turbo", "translate", "vad", "speakers")
import os, sys, json, tempfile, time
os.environ["QT_QPA_PLATFORM"] = "offscreen"
os.environ["PCT_DATA_DIR"] = tempfile.mkdtemp()
from pct import offline; offline.enable()
from PySide6.QtWidgets import QApplication
app = QApplication([])
from pct.ui import theme; theme.apply(app)
from pct import paths, store as S, transcript as T, export as X
from pct.vault import Vault
import pct.ui.main_window as MW
MW.ask = lambda *a, **k: False if "Open the folder" in str(a) else True; MW.tell = lambda *a, **k: print("TELL:", a[1:3])
v = Vault(paths.vault_dir()); v.create("integration passphrase")
win = MW.MainWindow(v, paths.load_settings()); win.start(); win.show()
def wait():
    t0 = time.time()
    while win.runner.busy() and time.time() - t0 < 900: app.processEvents(); time.sleep(0.05)
    app.processEvents(); return time.time() - t0
for name, lang, q in (("en_dialogue", "en", "standard"), ("el_dialogue", "el", "accurate")):
    files = [("mix", f"{_paths.DATA}/{name}.m4a")]
    meta = S.new_meta(label=name, language=lang, quality=q, num_speakers=2, mode="single", status="queued", tracks=[{"name": "mix"}],
                      source_files=[files[0][1]], consent={"recording": True, "transcription": True, "purposes": ["icf"], "icf_release": True})
    win.store.create(meta); win.sessions.insert(0, meta); win.current_id = meta["id"]; win._fill_list()
    win._run_transcription(meta, files=files); win.open_session(meta["id"]); el = wait()
    m = win._meta_for(meta["id"]); tr = win.store.load_transcript(meta["id"])
    print(f"{name}: {m['status']} in {el:.0f}s, model {m['model']}, {len(tr['segments'])} lines, view rows {win.view.model.rowCount()}")
    for s in tr["segments"][:3]: print("   ", T.format_ts(s["start"]), m["speakers"][s["speaker"]], s["text"][:80])
# Greek session is open: correct a word, then translate with the text model
win.view.model.setData(win.view.model.index(0, 2), win.view.segments[0]["text"].replace("Δύο", "Καλησπέρα"))
win.view.save_now()
win.translate(None); el = wait()
segs = win.view.segments
print(f"translate: {sum(1 for s in segs if s.get('translation'))}/{len(segs)} lines in {el:.0f}s via {win._meta_for(win.current_id)['translation']['model']}")
for s in segs[:3]: print("    EN:", s["translation"][:90])
win.view.reviewed.setChecked(True); win.view.en_reviewed.setChecked(True)
out = tempfile.mkdtemp()
win._run_export(win._meta_for(win.current_id), segs, {"folder": out, "files": {"docx": "T.docx", "en_docx": "TE.docx", "bi_docx": "TB.docx", "mp3": "R.mp3"}, "timestamps": True, "header": False, "note": False}); wait()
print("exported:", sorted(os.listdir(out)))
from docx import Document
print("EN docx:", [p.text for p in Document(os.path.join(out, "TE.docx")).paragraphs[:3]])
print("stored transcript has translations:", sum(1 for s in win.store.load_transcript(win.current_id)["segments"] if s.get("translation")))
win.close(); print("ok")
