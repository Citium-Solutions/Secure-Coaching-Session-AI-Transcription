import _paths  # noqa: F401  first: the app's path, the models, and a safety net for real sessions
_paths.skip_unless_models("vad", "speakers")
import os, sys, json, tempfile, time
os.environ["QT_QPA_PLATFORM"] = "offscreen"
os.environ["PCT_DATA_DIR"] = tempfile.mkdtemp()
from pct import offline; offline.enable()
from PySide6.QtWidgets import QApplication
app = QApplication([])
from pct.ui import theme; theme.apply(app)
from pct import engine as E, paths, store as S, transcript as T
from pct.vault import Vault
import pct.ui.main_window as MW, pct.ui.common as C
MW.ask = lambda *a, **k: True; MW.tell = lambda *a, **k: print("TELL:", a[1:3])
truth = {n: json.load(open(f"{_paths.DATA}/{n}_truth.json", encoding="utf-8")) for n in ("en_dialogue", "el_dialogue")}
EN = {"el": ["Good evening Maria. What would you like to discuss today?"]}
def fake_words(self, sm, key, language, quality, speaker, progress, cancel, task="transcribe"):
    tr = truth["el_dialogue" if language == "el" else "en_dialogue"]
    out = []
    for t in tr:
        if speaker and task == "transcribe" and t["role"] != {"S1": "coach", "S2": "client"}[speaker]: continue
        # map to original times: only words inside the SpeechMap's spans
        inside = any(o <= t["start"] + 0.2 and t["end"] - 0.2 <= o + l for o, l in zip(sm.orig, sm.lens))
        if not inside: continue
        text = t["text"] if task == "transcribe" else "[EN] " + t["text"][:20]
        toks = text.split(); d = (t["end"] - t["start"]) / len(toks)
        for i, w in enumerate(toks):
            out.append({"start": t["start"] + i*d, "end": t["start"] + (i+.8)*d, "text": " " + w, "speaker": speaker or "", "p": .9})
        if progress: progress(0.5)
    return out
E.Transcriber._words = fake_words
v = Vault(paths.vault_dir()); v.create("integration passphrase")
win = MW.MainWindow(v, paths.load_settings()); win.start(); win.show()
def wait():
    t0 = time.time()
    while win.runner.busy() and time.time() - t0 < 120: app.processEvents(); time.sleep(0.02)
    app.processEvents()
for name, lang in (("en_dialogue", "en"), ("el_dialogue", "el")):
    files = [("mix", f"{_paths.DATA}/{name}.m4a")]
    meta = S.new_meta(label=name, language=lang, quality="standard", num_speakers=2, mode="single", status="queued",
                      tracks=[{"name": "mix"}], source_files=[files[0][1]], consent={"recording": True, "transcription": True, "purposes": ["icf"], "icf_release": True})
    win.store.create(meta); win.sessions.insert(0, meta); win.current_id = meta["id"]; win._fill_list()
    win._run_transcription(meta, files=files); win.open_session(meta["id"]); wait()
    m = win._meta_for(meta["id"]); win.view.save_now(); tr = win.store.load_transcript(meta["id"])
    labels = [m["speakers"][s["speaker"]] for s in tr["segments"]]
    want = ["Coach" if t["role"] == "coach" else "Client" for t in truth[name]]
    print(name, m["status"], len(tr["segments"]), "lines; labels right:", labels == want, "| view rows:", win.view.model.rowCount())
# Greek session open: translate (Whisper translate path, large-v3 has translates=True)
win.translate(None); wait()
segs = win.view.segments
print("translated lines:", sum(1 for s in segs if s.get("translation")), "of", len(segs), "| english column:", win.view.model.columnCount() == 4)
# edit a line -> stale flag
idx = win.view.model.index(0, 2); win.view.model.setData(idx, segs[0]["text"] + " διόρθωση")
print("stale after edit:", T.translation_stale(segs[0]))
win.view.save_now()
# review flags, then ICF checks and exports
win.view.reviewed.setChecked(True); win.view.en_reviewed.setChecked(True)
out = tempfile.mkdtemp()
spec = {"folder": out, "files": {"docx": "Transcript20261213.docx", "en_docx": "TranscriptEnglish20261213.docx", "bi_docx": "TranscriptBilingual20261213.docx", "txt": "Transcript20261213.txt", "mp3": "Recording20261213.mp3"}, "timestamps": True, "header": True, "note": True}
win._run_export(win._meta_for(win.current_id), segs, spec); wait()
print("exported:", sorted(os.listdir(out)))
from docx import Document
d = Document(os.path.join(out, "Transcript20261213.docx"))
print("docx first lines:", [p.text for p in d.paragraphs[:6]])
print(open(os.path.join(out, "Transcript20261213.txt"), encoding="utf-8").read().splitlines()[:6])
from pct import export as X, audio as A
print("mp3 probe:", A.probe(os.path.join(out, "Recording20261213.mp3")))
for c in X.icf_checks(win._meta_for(win.current_id), segs, include_english=True, audio_available=True, audio_mb=0.4): print(" ", c["level"], c["text"][:90])
# delete audio, then delete session
win.delete_audio(); print("audio after delete:", win.store.has_audio(win._meta_for(win.current_id)))
sid = win.current_id; win.delete_session(); print("session gone:", not (win.store.sessions_root / sid).exists(), "remaining:", len(win.sessions))
# retranscribe the English session
win.list.setCurrentRow(0); app.processEvents()
print("open:", win.view.meta.get("label"))
win.retranscribe({"language": "en", "quality": "standard", "num_speakers": 2}); wait()
print("after retranscribe:", win._meta_for(win.current_id)["status"], len(win.view.segments))
# cancel test: start and cancel immediately
m = win._meta_for(win.current_id); win._run_transcription(m, redo={"language": "en", "quality": "standard", "num_speakers": 2})
job = win.runner.pending_for(m["id"]); win.runner.cancel(job); wait()
print("after cancel:", win._meta_for(m["id"])["status"], "|", win._meta_for(m["id"])["error"][:50])
win.close(); print("ok")
