import _paths  # noqa: F401  first: the app's path, the models, and a safety net for real sessions
_paths.skip_unless_models("vad", "speakers")
import os, sys, json, threading
import numpy as np
from pct import engine as E, audio as A, transcript as T

def fake_words(truth):
    def _words(self, sm, key, language, quality, speaker, progress, cancel, task="transcribe"):
        words = []
        for tr in truth:
            if speaker and tr["role"] != {"S1": "coach", "S2": "client"}[speaker]:
                continue
            toks = tr["text"].split(); dur = (tr["end"] - tr["start"]) / len(toks)
            for i, t in enumerate(toks):
                words.append({"start": tr["start"] + i * dur, "end": tr["start"] + (i + 0.8) * dur, "text": " " + t, "speaker": speaker or "", "p": 0.9})
        return words
    return _words

def run(name, tracks_mode=False):
    truth = json.load(open(f"{_paths.DATA}/{name}_truth.json", encoding="utf-8"))
    E.Transcriber._words = fake_words(truth)
    E.Models.asr_for = lambda self, q, l: "whisper-fake"
    tx = E.Transcriber(threads=2)
    if tracks_mode:
        tracks = [("coach", A.decode(f"{_paths.DATA}/{name}_coach.m4a")), ("client", A.decode(f"{_paths.DATA}/{name}_client.m4a"))]
    else:
        tracks = [("mix", A.decode(f"{_paths.DATA}/{name}.m4a"))]
    res = tx.transcribe(tracks, language="en", quality="standard", progress=lambda f, s: None, cancel=threading.Event())
    segs = res["segments"]
    labels = [res["speakers"][s["speaker"]] for s in segs]
    want = ["Coach" if t["role"] == "coach" else "Client" for t in truth]
    print(name, "tracks" if tracks_mode else "single", "lines", len(segs), "truth", len(truth), "labels match:", labels == want, "conf", round(res["coach_confidence"], 2), res["seconds"], "s")
    if labels != want: print(labels); print(want)
    print("  ", T.format_ts(segs[1]["start"]), labels[1], segs[1]["text"][:70])
    return res

run("en_dialogue"); run("en_dialogue", tracks_mode=True)
