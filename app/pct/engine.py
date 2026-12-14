"""Local speech recognition, speaker separation and translation.

Everything here runs on this computer's processor:
  * speech detection (Silero VAD) and speaker separation (pyannote segmentation
    with a speaker-embedding model) through sherpa-onnx;
  * transcription with OpenAI's Whisper models through faster-whisper
    (CTranslate2), with word-level timestamps;
  * English translation with a local translation model (CTranslate2), or with
    Whisper's own translate mode when that is the only option installed.
"""

from __future__ import annotations

import bisect
import re
import json
import os
import sys
import threading
import time
import types
from difflib import SequenceMatcher
from pathlib import Path

import numpy as np

from . import transcript as T
from .paths import models_dir

SR = 16000


class Cancelled(Exception):
    pass


class EngineError(Exception):
    pass


def _cpu_threads(setting: int = 0) -> int:
    """Threads for the speech models. Physical cores work best, and most PCs report two threads per core."""
    if setting and setting > 0:
        return int(setting)
    logical = os.cpu_count() or 4
    return max(2, min(8, logical // 2 if logical >= 4 else logical))


def _ensure_hf_stub() -> None:
    """faster-whisper imports huggingface_hub only to download models, which
    this app never does. A stand-in keeps that network library out of the app."""
    try:
        import huggingface_hub  # noqa: F401
    except ImportError:
        stub = types.ModuleType("huggingface_hub")

        def _no_downloads(*_a, **_k):
            raise EngineError("Models are installed by the setup program; the app does not download anything.")
        stub.snapshot_download = _no_downloads
        sys.modules["huggingface_hub"] = stub


# --------------------------------------------------------------------------- models on disk

class Models:
    """What the installer put in the models folder. See installer/models.json."""

    def __init__(self, root: Path | None = None):
        self.root = Path(root or models_dir())
        self.catalog = {}
        try:
            with open(self.root / "installed.json", "r", encoding="utf-8") as f:
                self.catalog = json.load(f)
        except (OSError, ValueError):
            self.catalog = {}

    def _dir(self, key: str) -> Path | None:
        entry = self.catalog.get(key)
        if not entry:
            return None
        p = self.root / entry["folder"]
        return p if p.exists() else None

    def entry(self, key: str) -> dict:
        return self.catalog.get(key, {})

    def asr_keys(self) -> list[str]:
        return [k for k, v in self.catalog.items() if v.get("kind") == "asr" and self._dir(k)]

    def has(self, key: str) -> bool:
        return self._dir(key) is not None

    def path(self, key: str) -> Path:
        p = self._dir(key)
        if p is None:
            raise EngineError(f"The {key} model is not installed. Open Models in Settings to add it.")
        return p

    def asr_for(self, quality: str, language: str) -> str:
        """Pick the Whisper model for a quality setting. English-only models are only used for English."""
        order = {
            "fast": ["whisper-small", "whisper-turbo", "whisper-large-v3"],
            "standard": ["whisper-turbo", "whisper-large-v3", "whisper-small"],
            "accurate": ["whisper-large-v3", "whisper-turbo", "whisper-small"],
        }.get(quality, ["whisper-turbo", "whisper-large-v3", "whisper-small"])
        for key in order:
            if self.has(key):
                return key
        raise EngineError("No speech model is installed. Run Setup again, or open Tools > Speech models.")

    def translation_option(self, language: str) -> str | None:
        """The best installed way to translate this language into English, or None."""
        if language == "en":
            return None
        mt = [k for k, v in self.catalog.items() if v.get("kind") == "mt" and self._dir(k)]
        for key in mt:
            langs = self.catalog[key].get("languages")
            if not langs or language in langs:
                return key
        for key in ("whisper-large-v3", "whisper-small"):
            if self.has(key) and self.catalog[key].get("translates"):
                return key
        return None


# --------------------------------------------------------------------------- speech detection

def speech_spans(pcm: np.ndarray, models: Models, threads: int = 1) -> list[tuple[float, float]]:
    import sherpa_onnx as so
    cfg = so.VadModelConfig(
        silero_vad=so.SileroVadModelConfig(
            model=str(models.path("vad") / "silero_vad.onnx"), threshold=0.45,
            min_silence_duration=0.35, min_speech_duration=0.15, max_speech_duration=29.0),
        sample_rate=SR, num_threads=1)
    vad = so.VoiceActivityDetector(cfg, buffer_size_in_seconds=120)
    spans: list[tuple[float, float]] = []
    win = 512

    def drain():
        while not vad.empty():
            seg = vad.front
            spans.append((seg.start / SR, (seg.start + len(seg.samples)) / SR))
            vad.pop()

    # The detector must be fed exactly one window at a time: larger blocks shift the times it reports.
    pcm = np.ascontiguousarray(pcm, dtype=np.float32)
    for i in range(0, len(pcm) - win + 1, win):
        vad.accept_waveform(pcm[i:i + win])
        drain()
    vad.flush()
    drain()
    # Keep a little real sound either side of each stretch of speech, and keep short pauses as they are.
    padded = []
    total = len(pcm) / SR
    for a, b in spans:
        a, b = max(0.0, a - 0.3), min(total, b + 0.3)
        if padded and a - padded[-1][1] < 1.0:
            padded[-1] = (padded[-1][0], b)
        else:
            padded.append((a, b))
    return padded


class SpeechMap:
    """Speech-only audio (silence removed) and a map back to the original times."""

    GAP = 0.5  # seconds of silence placed between speech pieces, so Whisper hears a clear break

    def __init__(self, pcm: np.ndarray, spans: list[tuple[float, float]]):
        parts, self.starts, self.orig, self.lens = [], [], [], []
        gap = np.zeros(int(self.GAP * SR), np.float32)
        pos = 0
        for a, b in spans:
            seg = pcm[int(a * SR):int(b * SR)]
            if len(seg) == 0:
                continue
            if parts:
                parts.append(gap)
                pos += len(gap)
            self.starts.append(pos / SR)
            self.orig.append(a)
            self.lens.append(len(seg) / SR)
            parts.append(seg)
            pos += len(seg)
        self.audio = np.concatenate(parts).astype(np.float32) if parts else np.zeros(0, np.float32)

    @property
    def duration(self) -> float:
        return len(self.audio) / SR

    def to_original(self, t: float) -> float:
        i = max(0, bisect.bisect_right(self.starts, t) - 1)
        if not self.starts:
            return t
        offset = t - self.starts[i]
        return self.orig[i] + min(max(offset, 0.0), self.lens[i])

    def _piece(self, t: float) -> int:
        """Which speech piece a moment belongs to. A moment in a gap goes to the nearer piece."""
        i = max(0, bisect.bisect_right(self.starts, t) - 1)
        end = self.starts[i] + self.lens[i]
        if t > end and i + 1 < len(self.starts) and (self.starts[i + 1] - t) < (t - end):
            return i + 1
        return i

    def span_to_original(self, a: float, b: float) -> tuple[float, float]:
        """Map a word's start and end back to the recording, keeping both inside the same piece.

        Whisper often places the first word of a piece slightly early, inside the gap before it;
        choosing the piece by the word's midpoint keeps that word with the speech it belongs to."""
        if not self.starts:
            return a, b
        i = self._piece((a + b) / 2)
        lo, hi = self.starts[i], self.starts[i] + self.lens[i]
        a2, b2 = min(max(a, lo), hi), min(max(b, lo), hi)
        return self.orig[i] + (a2 - lo), self.orig[i] + (b2 - lo)


# --------------------------------------------------------------------------- speakers

def diarise(pcm: np.ndarray, models: Models, num_speakers: int, threads: int,
            progress=None, cancel=None) -> list[tuple[float, float, int]]:
    import sherpa_onnx as so
    d = models.path("speakers")
    clustering = so.FastClusteringConfig(num_clusters=num_speakers) if num_speakers > 0 else \
        so.FastClusteringConfig(num_clusters=-1, threshold=0.6)
    cfg = so.OfflineSpeakerDiarizationConfig(
        segmentation=so.OfflineSpeakerSegmentationModelConfig(
            pyannote=so.OfflineSpeakerSegmentationPyannoteModelConfig(model=str(d / "segmentation.onnx")),
            num_threads=threads),
        embedding=so.SpeakerEmbeddingExtractorConfig(model=str(d / "embedding.onnx"), num_threads=threads),
        clustering=clustering, min_duration_on=0.2, min_duration_off=0.4)
    if not cfg.validate():
        raise EngineError("The speaker models are damaged. Reinstall them from Tools > Speech models.")
    sd = so.OfflineSpeakerDiarization(cfg)

    def cb(done, total):
        if progress and total:
            progress(done / total)
        return 1 if (cancel is not None and cancel.is_set()) else 0

    result = sd.process(pcm, callback=cb).sort_by_start_time()
    if cancel is not None and cancel.is_set():
        raise Cancelled
    return [(r.start, r.end, r.speaker) for r in result]


def assign_speakers(words: list[dict], turns: list[tuple[float, float, int]]) -> None:
    """Give each word the speaker whose turn overlaps it most (nearest turn if none)."""
    if not turns:
        for w in words:
            w["speaker"] = "S1"
        return
    starts = [t[0] for t in turns]
    prev = None
    for w in words:
        a, b = w["start"], w["end"]
        mid = (a + b) / 2
        i = bisect.bisect_right(starts, b)
        best, best_ov = None, 0.0
        for j in range(max(0, i - 6), min(len(turns), i + 1)):
            s, e, spk = turns[j]
            ov = min(b, e) - max(a, s)
            if ov > best_ov:
                best, best_ov = spk, ov
        if best is None:
            dist = [(min(abs(mid - s), abs(mid - e)), spk) for s, e, spk in turns[max(0, i - 3):i + 3]]
            near = min(dist) if dist else (99, None)
            best = near[1] if near[0] < 1.5 else (prev if prev is not None else turns[0][2])
        w["speaker"] = f"S{int(best) + 1}"
        prev = best
    # A single short word that disagrees with both neighbours is usually a boundary error.
    for k in range(1, len(words) - 1):
        a, w, c = words[k - 1], words[k], words[k + 1]
        if (a["speaker"] == c["speaker"] != w["speaker"] and w["end"] - w["start"] < 0.35
                and not a["text"].rstrip().endswith((".", "?", "!", ";")) and c["start"] - w["end"] < 0.3):
            w["speaker"] = a["speaker"]


def drop_bleed(segments: list[dict], loudness) -> list[dict]:
    """With one file per speaker, a voice can leak into the other microphone.
    Where two lines overlap in time and say the same thing, keep the louder one."""
    keep = []
    for s in segments:
        dup = False
        for o in segments:
            if o is s or o["speaker"] == s["speaker"]:
                continue
            ov = min(s["end"], o["end"]) - max(s["start"], o["start"])
            if ov <= 0 or ov < 0.5 * (s["end"] - s["start"]):
                continue
            sim = SequenceMatcher(None, s["text"].lower(), o["text"].lower()).ratio()
            if sim > 0.6 and loudness(s) < loudness(o):
                dup = True
                break
        if not dup:
            keep.append(s)
    return T.renumber(keep)


# --------------------------------------------------------------------------- transcription

class Transcriber:
    def __init__(self, models: Models | None = None, threads: int = 0):
        self.models = models or Models()
        self.threads = _cpu_threads(threads)
        self._whisper = {}
        self._lock = threading.Lock()

    def whisper(self, key: str):
        with self._lock:
            if key not in self._whisper:
                _ensure_hf_stub()
                from faster_whisper import WhisperModel
                self._whisper.clear()     # keep one model in memory at a time
                self._whisper[key] = WhisperModel(str(self.models.path(key)), device="cpu", compute_type="int8",
                                                  cpu_threads=self.threads, num_workers=1, local_files_only=True)
            return self._whisper[key]

    def release(self) -> None:
        """Free the speech model's memory (1.5 to 3 GB), so only one large model is ever loaded."""
        with self._lock:
            self._whisper.clear()
        import gc
        gc.collect()

    def detect_language(self, audio: np.ndarray, key: str) -> tuple[str, float]:
        model = self.whisper(key)
        lang, prob, _ = model.detect_language(audio=audio[: SR * 90], language_detection_segments=3)
        return lang, float(prob)

    def _words(self, sm: SpeechMap, key: str, language: str, quality: str, speaker: str | None,
               progress, cancel, task: str = "transcribe") -> list[dict]:
        if sm.duration < 0.3:
            return []
        model = self.whisper(key)
        segments, _info = model.transcribe(
            sm.audio, language=language, task=task,
            beam_size=1 if quality == "fast" else 5, best_of=5,
            temperature=[0.0, 0.2, 0.4, 0.6, 0.8, 1.0],
            compression_ratio_threshold=2.4, log_prob_threshold=-1.0, no_speech_threshold=0.6,
            condition_on_previous_text=False, word_timestamps=True, vad_filter=False,
            without_timestamps=False)
        words = []
        for seg in segments:
            if cancel is not None and cancel.is_set():
                raise Cancelled
            if progress:
                progress(min(1.0, seg.end / max(sm.duration, 0.01)))
            for w in (seg.words or []):
                if not w.word.strip():
                    continue
                a, b = sm.span_to_original(w.start, w.end)
                words.append({"start": round(a, 2), "end": round(b, 2),
                              "text": w.word, "speaker": speaker or "", "p": round(float(w.probability), 3)})
        return words

    def transcribe(self, tracks: list[tuple[str, np.ndarray]], *, language: str, quality: str,
                   num_speakers: int = 2, progress=None, cancel=None) -> dict:
        """tracks: [("mix", pcm)] for one recording, or [("coach", pcm), ("client", pcm)].

        Returns {"segments", "speakers", "language", "model", "coach_confidence"}.
        """
        t0 = time.time()
        stage = {"name": "", "lo": 0.0, "hi": 0.0}

        def set_stage(name, lo, hi):
            stage.update(name=name, lo=lo, hi=hi)
            if progress:
                progress(lo, name)

        def sub(frac):
            if progress:
                progress(stage["lo"] + (stage["hi"] - stage["lo"]) * frac, stage["name"])

        key = self.models.asr_for(quality, language)
        single = len(tracks) == 1

        set_stage("Finding speech", 0.0, 0.03)
        maps = [(name, SpeechMap(pcm, speech_spans(pcm, self.models))) for name, pcm in tracks]
        if all(m.duration < 0.5 for _, m in maps):
            raise EngineError("No speech was found in this recording.")

        if language in ("", "auto"):
            set_stage("Working out the language", 0.03, 0.05)
            biggest = max(maps, key=lambda x: x[1].duration)[1]
            language, _p = self.detect_language(biggest.audio, key)
            key = self.models.asr_for(quality, language)

        if single:
            set_stage("Telling the speakers apart", 0.05, 0.25)
            turns = diarise(tracks[0][1], self.models, num_speakers, self.threads, sub, cancel)
            set_stage("Transcribing", 0.25, 0.98)
            words = self._words(maps[0][1], key, language, quality, None, sub, cancel)
            assign_speakers(words, turns)
            segments = T.build_turns(words)
            ids = sorted({s["speaker"] for s in segments}, key=lambda x: int(x[1:]))
            coach, conf = T.guess_coach(segments, language)
            speakers = T.default_labels(ids, coach)
        else:
            words, span = [], 0.93 / len(maps)
            ids = [f"S{i + 1}" for i in range(len(maps))]
            for i, (name, sm) in enumerate(maps):
                set_stage(f"Transcribing the {name} track", 0.05 + i * span, 0.05 + (i + 1) * span)
                words += self._words(sm, key, language, quality, ids[i], sub, cancel)
            segments = T.build_turns(words)
            pcms = {ids[i]: tracks[i][1] for i in range(len(tracks))}

            def loud(seg):
                x = pcms[seg["speaker"]][int(seg["start"] * SR):int(seg["end"] * SR)]
                return float(np.sqrt(np.mean(x ** 2))) if len(x) else 0.0
            segments = drop_bleed(segments, loud)
            speakers = {ids[i]: ("Coach" if tracks[i][0] == "coach" else "Client" if tracks[i][0] == "client"
                                 else tracks[i][0].title()) for i in range(len(tracks))}
            conf = 1.0
        if progress:
            progress(1.0, "Done")
        return {"segments": segments, "speakers": speakers, "language": language, "model": key,
                "coach_confidence": conf, "seconds": round(time.time() - t0, 1)}


# --------------------------------------------------------------------------- translation

def split_sentences(text: str, max_words: int = 60) -> list[str]:
    """Sentences for the translation model; very long ones are cut at commas so nothing is lost."""
    import re
    out = []
    for part in re.split(r"(?<=[.!?;…])\s+", text.strip()):
        words = part.split()
        if not words:
            continue
        if len(words) <= max_words:
            out.append(part)
            continue
        chunk: list[str] = []
        for w in words:
            chunk.append(w)
            if len(chunk) >= max_words or (len(chunk) >= max_words // 2 and w.endswith((",", ":"))):
                out.append(" ".join(chunk))
                chunk = []
        if chunk:
            out.append(" ".join(chunk))
    return out


# Whisper and M2M100 name a few languages differently.
M2M_CODES = {"jw": "jv", "yue": "zh", "nn": "no"}

# Translation models handle one- to three-word replies ("Yes.", "Mm.", "OK.") badly on their own, and they are
# common in coaching. Framing them as reported speech ("He said: Yes.") and then removing the frame gives clean
# results. The frame is written in the session's language; other languages use quotation marks instead.
SAID = {
    "el": "Είπε: ", "fr": "Il a dit : ", "de": "Er sagte: ", "es": "Dijo: ", "it": "Ha detto: ", "pt": "Ele disse: ",
    "nl": "Hij zei: ", "pl": "Powiedział: ", "ro": "A spus: ", "tr": "Dedi ki: ", "ru": "Он сказал: ",
    "uk": "Він сказав: ", "bg": "Той каза: ", "sv": "Han sa: ", "da": "Han sagde: ", "no": "Han sa: ",
    "fi": "Hän sanoi: ", "cs": "Řekl: ", "hu": "Azt mondta: ", "sk": "Povedal: ", "hr": "Rekao je: ",
    "sr": "Рекао је: ", "sl": "Rekel je: ", "ca": "Va dir: ",
}
_FRAME_EN = re.compile(r"^\s*(?:and\s+)?(?:he|she|it|they)\s+(?:said|says|told|answered|replied)\b\s*(?:that\s+)?[:,]?\s*",
                       re.IGNORECASE)
_QUOTES = "\"“”«»„‘’'"


def _tidy(text: str, source: str) -> str:
    t = re.sub(r"\s+([.,!?;:])", r"\1", text.strip())
    t = t.strip(_QUOTES + " ")
    if t and t[0].islower():
        t = t[0].upper() + t[1:]
    end = source.strip()[-1:] if source.strip() else ""
    if t and end in ".!?;" and t[-1] not in ".!?…":
        t += "?" if end in "?;" and not source.strip().endswith("...") else end if end != ";" else "?"
    return t


class Translator:
    """Translate transcript lines into English, line by line, so they stay aligned."""

    def __init__(self, models: Models | None = None, threads: int = 0, transcriber: Transcriber | None = None):
        self.models = models or Models()
        self.threads = _cpu_threads(threads)
        self.transcriber = transcriber
        self._mt = None

    def available(self, language: str) -> str | None:
        return self.models.translation_option(language)

    def release(self) -> None:
        self._mt = None
        import gc
        gc.collect()

    def _load_mt(self, key: str):
        if self._mt and self._mt[0] == key:
            return self._mt[1]
        import ctranslate2
        import sentencepiece as spm
        d = self.models.path(key)
        entry = self.models.entry(key)
        tr = ctranslate2.Translator(str(d), device="cpu", compute_type="int8", inter_threads=1,
                                    intra_threads=self.threads)
        sp = spm.SentencePieceProcessor(model_file=str(d / entry.get("spm", "sentencepiece.model")))
        self._mt = (key, (tr, sp, entry))
        return self._mt[1]

    def translate_texts(self, key: str, texts: list[str], language: str, progress=None, cancel=None) -> list[str]:
        tr, sp, entry = self._load_mt(key)
        style = entry.get("style", "m2m100")
        # Split lines into sentences, translate in batches, then join back per line.
        index, sentences = [], []
        for i, t in enumerate(texts):
            for s in split_sentences(t):
                index.append(i)
                sentences.append(s)
        out = [[] for _ in texts]
        batch = 16
        for k in range(0, len(sentences), batch):
            if cancel is not None and cancel.is_set():
                raise Cancelled
            chunk = sentences[k:k + batch]
            if style == "m2m100":
                code = M2M_CODES.get(language, language)
                frame = SAID.get(code)
                short = [len(x.split()) <= 3 for x in chunk]
                texts = [(frame + x if frame else f"\u201c{x}\u201d") if sh else x for x, sh in zip(chunk, short)]
                src = [[f"__{code}__"] + sp.encode(x, out_type=str) + ["</s>"] for x in texts]
                res = tr.translate_batch(src, target_prefix=[["__en__"]] * len(chunk), beam_size=4,
                                         max_decoding_length=256, repetition_penalty=1.1)
                hyps = []
                for x, sh, r in zip(chunk, short, res):
                    h = sp.decode([t for t in r.hypotheses[0] if t != "__en__"])
                    if sh and frame:
                        m = _FRAME_EN.match(h)
                        h = h[m.end():] if m else h
                    hyps.append(_tidy(h, x))
            elif style == "madlad":
                src = [["<2en>"] + sp.encode(s, out_type=str) + ["</s>"] for s in chunk]
                res = tr.translate_batch(src, beam_size=4, max_decoding_length=256)
                hyps = [sp.decode(r.hypotheses[0]) for r in res]
            else:  # marian (OPUS-MT)
                src = [sp.encode(s, out_type=str) + ["</s>"] for s in chunk]
                res = tr.translate_batch(src, beam_size=4, max_decoding_length=256)
                hyps = [sp.decode(r.hypotheses[0]) for r in res]
            for j, h in enumerate(hyps):
                out[index[k + j]].append(h.strip())
            if progress:
                progress(min(1.0, (k + len(chunk)) / max(1, len(sentences))))
        return [" ".join(x) for x in out]

    def translate_segments(self, segments: list[dict], language: str, pcm: np.ndarray | None = None,
                           only: list[int] | None = None, progress=None, cancel=None) -> str:
        """Fill seg["translation"] for every line (or only the given line ids). Returns the method used."""
        key = self.available(language)
        if key is None:
            raise EngineError("No translation model is installed for this language.")
        todo = [s for s in segments if (only is None or s["id"] in only) and s.get("text", "").strip()]
        if self.models.entry(key).get("kind") == "mt":
            texts = self.translate_texts(key, [s["text"] for s in todo], language, progress, cancel)
            for s, t in zip(todo, texts):
                s["translation"], s["tr_src"] = t, T.text_hash(s["text"])
            return key
        # Whisper translate mode: from the audio of each line.
        if pcm is None:
            raise EngineError("The recording is needed to translate with the speech model, and it has been deleted.")
        tx = self.transcriber or Transcriber(self.models, self.threads)
        for n, s in enumerate(todo):
            if cancel is not None and cancel.is_set():
                raise Cancelled
            spans = s.get("pieces") or [[s["start"], s["end"]]]
            sm = SpeechMap(pcm, [(a, b) for a, b in spans])
            ws = tx._words(sm, key, language, "standard", s["speaker"], None, cancel, task="translate")
            s["translation"] = "".join(w["text"] for w in ws).strip()
            s["tr_src"] = T.text_hash(s["text"])
            if progress:
                progress((n + 1) / max(1, len(todo)))
        return key
