"""Find and replace details that could identify a client, for copies shared beyond ICF.

ICF wants the transcript it assesses to be word for word, so anonymised copies
are for other uses (supervision, training, your own notes). The coach always
reviews the suggestions: the app proposes, the coach decides.
"""

from __future__ import annotations

import re
import unicodedata
from collections import Counter

PATTERNS = {
    "email": (re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+", re.UNICODE), "[email]"),
    "web": (re.compile(r"\b(?:https?://|www\.)\S+", re.IGNORECASE), "[web address]"),
    "phone": (re.compile(r"(?<!\w)(?:\+?\d[\d ()-]{7,}\d)(?!\w)"), "[phone number]"),
    "postcode": (re.compile(r"\b[A-Z]{1,2}\d[A-Z\d]? ?\d[A-Z]{2}\b"), "[postcode]"),
    "number": (re.compile(r"(?<!\w)\d{5,}(?!\w)"), "[number]"),
}
PATTERN_LABELS = {
    "email": "email addresses", "web": "web addresses", "phone": "phone numbers",
    "postcode": "UK postcodes", "number": "long numbers (5 or more digits)",
}

# Capitalised words that are rarely names. Lower case, accents removed.
_COMMON = set("""
i i'm i've i'd i'll im ive ok okay yes no yeah so and but or if when what why how who where which
the a an this that these those it its it's there they we you he she my your our their his her
monday tuesday wednesday thursday friday saturday sunday january february march april may june july
august september october november december god mum mom dad thanks thank hello hi hey well right
oh um uh mm hmm erm ah english greek coach coaching client ceo hr ai
και αλλα αλλά ναι οχι όχι εγω εγώ εσυ εσύ αυτο αυτό τι πως πώς γιατι γιατί οταν όταν που
δευτερα δευτέρα τριτη τρίτη τεταρτη τετάρτη πεμπτη πέμπτη παρασκευη παρασκευή σαββατο σάββατο κυριακη κυριακή
θεε θεός καλημερα καλημέρα καλησπερα καλησπέρα γεια ευχαριστω ευχαριστώ εντάξει εντaξει οκ
""".split())

_TOKEN = re.compile(r"[^\W\d_][\w'’-]*", re.UNICODE)


def fold(text: str) -> str:
    """Lower case with accents removed, for matching (Μαρία matches ΜΑΡΙΑ)."""
    d = unicodedata.normalize("NFD", text)
    return "".join(c for c in d if not unicodedata.combining(c)).casefold()


def _folded_with_map(text: str) -> tuple[str, list[int]]:
    out, idx = [], []
    for i, ch in enumerate(text):
        for c in unicodedata.normalize("NFD", ch):
            if unicodedata.combining(c):
                continue
            for cf in c.casefold():
                out.append(cf)
                idx.append(i)
    idx.append(len(text))
    return "".join(out), idx


def suggest_terms(segments: list[dict], min_count: int = 1, limit: int = 40) -> list[tuple[str, int]]:
    """Capitalised words that are not at the start of a sentence: likely names and places."""
    counts: Counter = Counter()
    display: dict[str, str] = {}
    for seg in segments:
        text = seg.get("text", "")
        for m in _TOKEN.finditer(text):
            word = m.group(0).strip("'’-")
            if len(word) < 2 or not word[0].isupper():
                continue
            before = text[:m.start()].rstrip()
            sentence_start = not before or before[-1] in ".!?;:…\"“«(" or before.endswith("...")
            key = fold(word)
            if key in _COMMON or key.rstrip("s") in _COMMON:
                continue
            if sentence_start:
                # Still count it if the same word also appears mid-sentence elsewhere.
                counts[key] += 0
                display.setdefault(key, word)
                continue
            counts[key] += 1
            display.setdefault(key, word)
    # Second pass: count every occurrence (including sentence starts) for words seen mid-sentence.
    result = []
    for key, mid in counts.items():
        if mid < min_count:
            continue
        total = sum(len(find_spans(seg.get("text", ""), display[key])) for seg in segments)
        result.append((display[key], total))
    result.sort(key=lambda x: (-x[1], x[0]))
    return result[:limit]


def find_spans(text: str, term: str) -> list[tuple[int, int]]:
    """Whole-word, case- and accent-insensitive matches of `term` in `text`."""
    if not term.strip():
        return []
    folded, idx = _folded_with_map(text)
    needle = fold(term.strip())
    spans = []
    for m in re.finditer(r"(?<!\w)" + re.escape(needle) + r"(?!\w)", folded):
        spans.append((idx[m.start()], idx[m.end()]))
    return spans


def apply(text: str, rules: list[tuple[str, str]], patterns: list[str]) -> tuple[str, int]:
    """Replace each (term, replacement) and each chosen pattern. Returns (text, count)."""
    n = 0
    for key in patterns:
        rx, repl = PATTERNS[key]
        text, k = rx.subn(repl, text)
        n += k
    for term, repl in sorted(rules, key=lambda r: -len(r[0])):
        spans = find_spans(text, term)
        for a, b in reversed(spans):
            text = text[:a] + repl + text[b:]
        n += len(spans)
    return text, n


def apply_to_segments(segments: list[dict], rules, patterns, translation: bool = True) -> tuple[list[dict], int]:
    out, total = [], 0
    for seg in segments:
        s = dict(seg)
        s.pop("words", None)      # word timings hold the original words; a copy never needs them
        s["text"], n = apply(seg.get("text", ""), rules, patterns)
        total += n
        if translation and seg.get("translation"):
            s["translation"], n2 = apply(seg["translation"], rules, patterns)
            total += n2
        out.append(s)
    return out, total
