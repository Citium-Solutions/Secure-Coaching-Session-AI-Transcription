"""The transcript: lines of speech with a time, a speaker and the words."""

from __future__ import annotations

import bisect
import difflib
import hashlib
import re

COACH, CLIENT = "Coach", "Client"


def format_ts(seconds: float) -> str:
    s = max(0, int(round(seconds or 0)))
    return f"{s // 3600:02d}:{s % 3600 // 60:02d}:{s % 60:02d}"


def parse_ts(text: str) -> float | None:
    parts = text.strip().split(":")
    try:
        nums = [float(p) for p in parts]
    except ValueError:
        return None
    total = 0.0
    for n in nums:
        total = total * 60 + n
    return total


def text_hash(text: str) -> str:
    return hashlib.sha256(text.strip().encode("utf-8")).hexdigest()[:16]


_WORD = re.compile(r"\w+(?:['’]\w+)*", re.UNICODE)


def word_count(text: str) -> int:
    return len(_WORD.findall(text or ""))


def question_count(text: str, language: str = "en") -> int:
    marks = text.count("?") + text.count("؟") + text.count("？")
    if language == "el":
        marks += text.count(";") + text.count(";")
    return marks


def speaker_label(meta: dict, sid: str) -> str:
    return (meta.get("speakers") or {}).get(sid, sid)


def stats(segments: list[dict], meta: dict) -> dict:
    """Words, time and questions per speaker label."""
    lang = meta.get("language", "en")
    out: dict[str, dict] = {}
    for seg in segments:
        label = speaker_label(meta, seg.get("speaker", ""))
        d = out.setdefault(label, {"words": 0, "seconds": 0.0, "questions": 0, "turns": 0})
        d["words"] += word_count(seg.get("text", ""))
        d["seconds"] += max(0.0, float(seg.get("end", 0)) - float(seg.get("start", 0)))
        d["questions"] += question_count(seg.get("text", ""), lang)
        d["turns"] += 1
    total_w = sum(d["words"] for d in out.values()) or 1
    total_t = sum(d["seconds"] for d in out.values()) or 1
    for d in out.values():
        d["share_words"] = d["words"] / total_w
        d["share_time"] = d["seconds"] / total_t
    return out


def guess_coach(segments: list[dict], language: str = "en") -> tuple[str | None, float]:
    """Guess which speaker is the coach. Returns (speaker id, confidence 0..1).

    In most coaching sessions the coach asks most of the questions and talks
    less than the client, so both signals are combined. The coach always
    confirms the result in the app.
    """
    per: dict[str, dict] = {}
    for seg in segments:
        d = per.setdefault(seg["speaker"], {"q": 0, "w": 0})
        d["q"] += question_count(seg.get("text", ""), language)
        d["w"] += word_count(seg.get("text", ""))
    if not per:
        return None, 0.0
    if len(per) == 1:
        return next(iter(per)), 0.0
    top = sorted(per, key=lambda k: per[k]["w"], reverse=True)[:2]
    a, b = top
    qa, qb = per[a]["q"], per[b]["q"]
    wa, wb = per[a]["w"] or 1, per[b]["w"] or 1
    q_share_b = qb / (qa + qb) if (qa + qb) else 0.5
    w_share_b = wb / (wa + wb)
    score_b = 0.65 * q_share_b + 0.35 * (1 - w_share_b)   # high = b looks like the coach
    if score_b >= 0.5:
        return b, min(1.0, (score_b - 0.5) * 2)
    return a, min(1.0, (0.5 - score_b) * 2)


def default_labels(speaker_ids: list[str], coach_id: str | None) -> dict:
    labels, n = {}, 2
    for sid in speaker_ids:
        if sid == coach_id:
            labels[sid] = COACH
    for sid in speaker_ids:
        if sid in labels:
            continue
        if CLIENT not in labels.values():
            labels[sid] = CLIENT
        else:
            n += 1
            labels[sid] = f"Participant {n}"
    if coach_id is None and speaker_ids and COACH not in labels.values():
        labels[speaker_ids[0]] = COACH
    return labels


def build_turns(words: list[dict], gap: float = 2.5, max_len: float = 120.0) -> list[dict]:
    """Join timed words into lines: a new line at each change of speaker.

    `words` items: {"start", "end", "text", "speaker"}. Text pieces carry their
    own leading spaces, as Whisper produces them.
    """
    words = sorted((w for w in words if w["text"].strip()), key=lambda w: (w["start"], w["end"]))
    turns: list[dict] = []
    for w in words:
        cur = turns[-1] if turns else None
        if (cur is None or w["speaker"] != cur["speaker"] or w["start"] - cur["end"] > gap
                or (w["end"] - cur["start"] > max_len and cur["text"].rstrip().endswith((".", "?", "!", ";")))):
            turns.append({"start": w["start"], "end": w["end"], "speaker": w["speaker"], "text": w["text"],
                          "pieces": [[w["start"], w["end"]]], "words": [_word(w)]})
        else:
            cur["text"] += w["text"]          # Whisper words carry their own leading space
            cur["words"].append(_word(w))
            cur["end"] = max(cur["end"], w["end"])
            if w["start"] - cur["pieces"][-1][1] > 1.0:
                cur["pieces"].append([w["start"], w["end"]])
            else:
                cur["pieces"][-1][1] = max(cur["pieces"][-1][1], w["end"])
    # Merge consecutive same-speaker lines that were split only by a pause.
    merged: list[dict] = []
    for t in turns:
        t["text"] = re.sub(r"\s+", " ", t["text"]).strip()
        if merged and merged[-1]["speaker"] == t["speaker"] and t["start"] - merged[-1]["end"] <= gap:
            m = merged[-1]
            m["text"] = (m["text"] + " " + t["text"]).strip()
            m["end"] = t["end"]
            m["pieces"] += t["pieces"]
            m["words"] += t["words"]
        else:
            merged.append(t)
    return renumber(merged)


def _word(w: dict) -> list:
    """A word as stored in a line: [start, end, text]."""
    return [round(float(w["start"]), 2), round(float(w["end"]), 2), w["text"].strip()]


def renumber(segments: list[dict]) -> list[dict]:
    for i, s in enumerate(segments):
        s["id"] = i
        s.setdefault("translation", "")
        s.setdefault("tr_src", "")
        s.setdefault("flag", "")
    return segments


def translation_stale(seg: dict) -> bool:
    return bool(seg.get("translation")) and seg.get("tr_src") != text_hash(seg.get("text", ""))


def merge_with_previous(segments: list[dict], idx: int) -> list[dict]:
    if idx <= 0 or idx >= len(segments):
        return segments
    a, b = segments[idx - 1], segments[idx]
    a["text"] = (a["text"].rstrip() + " " + b["text"].lstrip()).strip()
    if a.get("translation") or b.get("translation"):
        a["translation"] = (a.get("translation", "").rstrip() + " " + b.get("translation", "").lstrip()).strip()
        a["tr_src"] = text_hash(a["text"]) if not (translation_stale(a) or translation_stale(b)) else ""
    a["end"] = max(a["end"], b["end"])
    a["pieces"] = a.get("pieces", []) + b.get("pieces", [])
    a["words"] = (a.get("words") or []) + (b.get("words") or [])
    del segments[idx]
    return renumber(segments)


def split_segment(segments: list[dict], idx: int, char_pos: int) -> list[dict]:
    """Split a line in two at a character position; the time is shared out by length."""
    s = segments[idx]
    text = s["text"]
    if not (0 < char_pos < len(text)):
        return segments
    first, second = text[:char_pos].strip(), text[char_pos:].strip()
    if not first or not second:
        return segments
    frac = char_pos / len(text)
    cut = s["start"] + (s["end"] - s["start"]) * frac
    words = s.get("words") or []
    spans = word_spans(s)
    if words and spans:
        # Split the timed words where the text was split, so highlighting stays right in both halves.
        k = next((i for i, sp in enumerate(spans) if sp[0] >= char_pos), len(spans))
        if 0 < k < len(spans):
            cut = (spans[k - 1][3] + spans[k][2]) / 2
    new = dict(s, text=second, start=round(cut, 2), translation="", tr_src="", pieces=[[cut, s["end"]]],
               words=[w for w in words if w[0] >= cut])
    s["text"], s["end"], s["translation"], s["tr_src"] = first, round(cut, 2), "", ""
    s["pieces"] = [[s["start"], cut]]
    s["words"] = [w for w in words if w[0] < cut]
    segments.insert(idx + 1, new)
    return renumber(segments)


def insert_after(segments: list[dict], idx: int, speaker: str) -> list[dict]:
    base = segments[idx] if 0 <= idx < len(segments) else {"end": 0.0}
    t = float(base.get("end", 0.0))
    segments.insert(idx + 1, {"start": t, "end": t, "speaker": speaker, "text": "", "pieces": [], "words": []})
    return renumber(segments)


# --------------------------------------------------------------------------- word timing (for highlighting)

_TOKEN = re.compile(r"\S+")


def _norm_token(t: str) -> str:
    return re.sub(r"[^\w]+", "", t.casefold())


def _speech_time_to_clock(pieces: list, start: float, end: float):
    """Maps 'seconds of speech so far' to the clock, skipping the pauses between pieces of the line."""
    spans = [(float(a), float(b)) for a, b in (pieces or []) if float(b) > float(a)] or [(start, max(end, start))]
    total = sum(b - a for a, b in spans) or 1e-6

    def clock(x: float) -> float:
        for a, b in spans:
            if x <= b - a:
                return a + x
            x -= b - a
        return spans[-1][1]
    return clock, total


def word_spans(seg: dict) -> list[tuple[int, int, float, float]]:
    """(first character, end character, start time, end time) for each word of the line as it reads now.

    New transcripts keep each word's time, so this is exact. Where the coach has corrected the text, words
    that still match keep their times and the rest are placed in between. Older transcripts without word
    times get an estimate spread over the line's speech.
    """
    text = seg.get("text") or ""
    if not text.strip():
        return []
    start, end = float(seg.get("start", 0)), float(seg.get("end", 0))
    words = seg.get("words") or []
    if words:
        out, pos = [], 0
        for w in words:
            wt = str(w[2])
            i = text.find(wt, pos) if wt else -1
            if i < 0 or text[pos:i].strip():
                break
            out.append((i, i + len(wt), float(w[0]), float(w[1])))
            pos = i + len(wt)
        else:
            if not text[pos:].strip():
                return out                      # unchanged since transcription: exact times
    toks = [(m.start(), m.end(), m.group()) for m in _TOKEN.finditer(text)]
    times: list = [None] * len(toks)
    if words:
        a = [_norm_token(str(w[2])) for w in words]
        b = [_norm_token(t[2]) for t in toks]
        for i, j, n in difflib.SequenceMatcher(None, a, b, autojunk=False).get_matching_blocks():
            for k in range(n):
                if a[i + k]:
                    times[j + k] = (float(words[i + k][0]), float(words[i + k][1]))
    if not any(times):
        clock, total = _speech_time_to_clock(seg.get("pieces"), start, end)
        weights = [len(t[2]) + 1 for t in toks]
        unit = total / (sum(weights) or 1)
        acc, out = 0.0, []
        for (c0, c1, _t), wgt in zip(toks, weights):
            out.append((c0, c1, clock(acc), clock(acc + wgt * unit)))
            acc += wgt * unit
        return out
    # Fill words without a time between the nearest timed words on either side.
    out = []
    i = 0
    while i < len(toks):
        if times[i] is not None:
            out.append((toks[i][0], toks[i][1], times[i][0], times[i][1]))
            i += 1
            continue
        j = i
        while j < len(toks) and times[j] is None:
            j += 1
        t0 = times[i - 1][1] if i > 0 and times[i - 1] else start
        t1 = times[j][0] if j < len(toks) else end
        if t1 < t0:
            t1 = t0
        weights = [len(toks[k][2]) + 1 for k in range(i, j)]
        unit = (t1 - t0) / (sum(weights) or 1)
        acc = t0
        for k, wgt in zip(range(i, j), weights):
            out.append((toks[k][0], toks[k][1], acc, acc + wgt * unit))
            acc += wgt * unit
        i = j
    return out


def word_at(spans: list[tuple[int, int, float, float]], t: float) -> int:
    """Index of the word being spoken at time t: the last one that has started. -1 before the first."""
    if not spans:
        return -1
    return bisect.bisect_right([sp[2] for sp in spans], t + 0.02) - 1
