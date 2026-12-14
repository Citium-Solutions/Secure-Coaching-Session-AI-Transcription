"""Synthesise two short two-speaker coaching dialogues (English, Greek) for testing.

How the files in this folder were made: Piper TTS voices (a folder per voice, set PIPER_VOICES), two invented
people and an invented conversation, so no real client is in the tests. The separate coach and client tracks
were then saved as AAC .m4a, as Zoom gives them."""
import sys, json, numpy as np, sherpa_onnx as so, subprocess, wave, os
M = os.environ.get("PIPER_VOICES", "piper-voices")
import warnings; warnings.filterwarnings("ignore")
from piper import PiperVoice
class _A:  # mimic sherpa's result object
    def __init__(s, x, sr): s.samples, s.sample_rate = x, sr
class _T:
    def __init__(s, path): s.v = PiperVoice.load(path)
    def generate(s, text, sid=0, speed=1.0):
        ch = list(s.v.synthesize(text)); return _A(np.concatenate([c.audio_float_array for c in ch]), ch[0].sample_rate)
def tts(voice):
    d = f"{M}/{voice}"; onnx = [f for f in os.listdir(d) if f.endswith(".onnx")][0]
    return _T(f"{d}/{onnx}")
def resample(x, sr, to=16000):
    n = int(round(len(x) * to / sr)); return np.interp(np.linspace(0, len(x) - 1, n), np.arange(len(x)), x).astype(np.float32)
def shift_pitch(x, factor):
    # crude: resample to change pitch+speed, then that's fine for a distinct test voice
    return resample(x, 16000, int(16000 * factor))
EN = [("coach","Hello Sarah, it's good to see you again. What would you like to focus on in our time today?"),
("client","Thanks. I've been thinking about the new role. I was offered the team lead position last week, and I'm excited, but I'm also worried that I won't be able to keep my own projects going while managing four people."),
("coach","What makes this conversation important for you today?"),
("client","Because I have to give my answer by Friday. And if I'm honest, I keep going round in circles. One day I want it, the next day I don't."),
("coach","What would you like to have by the end of our session?"),
("client","A clear sense of what I actually want. Not what my manager wants, or what looks good on paper."),
("coach","How will you know you have that clarity?"),
("client","I think I'll feel calmer. Right now there's a knot in my stomach whenever I think about it."),
("coach","You mentioned a knot in your stomach. What is that knot telling you?"),
("client","That's a good question. Maybe it's telling me I'm scared of failing in front of people I respect."),
("coach","What does failing look like to you?"),
("client","It looks like the team missing a deadline because I couldn't make a decision fast enough."),
("coach","And what would success look like?"),
("client","Success would be the team trusting me, and me still having time for the work I love."),
("coach","What do you want to take away from today?"),
("client","I want to talk to my manager about keeping one project. That would make the decision much easier.")]
EL = [("coach","Καλησπέρα Μαρία. Τι θα ήθελες να συζητήσουμε σήμερα;"),
("client","Καλησπέρα. Θα ήθελα να μιλήσουμε για τη νέα μου θέση στη δουλειά. Μου πρότειναν να γίνω υπεύθυνη ομάδας και δεν ξέρω αν είμαι έτοιμη."),
("coach","Τι θα σε βοηθούσε να νιώσεις έτοιμη;"),
("client","Νομίζω ότι χρειάζομαι περισσότερη αυτοπεποίθηση. Φοβάμαι ότι θα κάνω λάθη μπροστά στους συναδέλφους μου."),
("coach","Τι σημαίνει για σένα ένα λάθος;"),
("client","Ότι δεν είμαι αρκετά καλή. Αλλά όταν το λέω δυνατά, καταλαβαίνω ότι δεν είναι αλήθεια."),
("coach","Τι παρατηρείς τώρα που το λες δυνατά;"),
("client","Παρατηρώ ότι είμαι πιο ήρεμη. Ίσως μπορώ να δοκιμάσω και να μάθω στην πορεία."),
("coach","Τι θα ήθελες να πάρεις μαζί σου από τη σημερινή συνάντηση;"),
("client","Θα μιλήσω με τον διευθυντή μου την Παρασκευή και θα πω ναι.")]
def build(lines, voices, name, pitch=None):
    engines = {r: tts(v) for r, v in voices.items()}
    rng = np.random.default_rng(1)
    mix, tracks, truth, t = [], {"coach": [], "client": []}, [], 0.0
    lead = np.zeros(int(16000 * 1.0), np.float32)
    mix.append(lead); [tracks[k].append(lead) for k in tracks]; t += 1.0
    for role, text in lines:
        a = engines[role].generate(text, sid=0, speed=1.0)
        x = resample(np.array(a.samples, np.float32), a.sample_rate)
        if pitch and role in pitch: x = shift_pitch(x, pitch[role])
        gap = np.zeros(int(16000 * rng.uniform(0.7, 1.3)), np.float32)
        truth.append(dict(role=role, start=round(t, 2), end=round(t + len(x) / 16000, 2), text=text))
        for k in tracks: tracks[k].append(x if k == role else np.zeros_like(x)); tracks[k].append(gap)
        mix += [x, gap]; t += (len(x) + len(gap)) / 16000
    def save(arr, fn):
        y = (np.clip(np.concatenate(arr), -1, 1) * 32767).astype(np.int16)
        with wave.open(fn, "wb") as w: w.setnchannels(1); w.setsampwidth(2); w.setframerate(16000); w.writeframes(y.tobytes())
    save(mix, f"{name}.wav"); save(tracks["coach"], f"{name}_coach.wav"); save(tracks["client"], f"{name}_client.wav")
    subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-i", f"{name}.wav", "-ar", "48000", "-ac", "2", "-c:a", "aac", "-b:a", "96k", f"{name}.m4a"], check=True)
    json.dump(truth, open(f"{name}_truth.json", "w"), ensure_ascii=False, indent=1)
    print(name, round(t, 1), "s")
build(EN, {"coach": "vits-piper-en_GB-alan-medium", "client": "vits-piper-en_US-amy-medium"}, "en_dialogue")
build(EL, {"coach": "vits-piper-el_GR-rapunzelina-low", "client": "vits-piper-el_GR-rapunzelina-low"}, "el_dialogue", pitch={"coach": 0.78})
