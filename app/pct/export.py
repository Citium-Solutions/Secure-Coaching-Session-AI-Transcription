"""Word and text exports, laid out the way ICF asks for transcripts.

ICF's performance evaluation rules for transcripts: word for word; the speaker
(coach or client) named for each statement, with coach and client statements on
separate lines; a timestamp at every change of speaker; a Word document; in the
language of the session, plus an English transcript when ICF does not assess in
that language; checked against the recording; file names of letters and numbers
only.
"""

from __future__ import annotations

import re
from datetime import date
from pathlib import Path

from docx import Document
from docx.enum.section import WD_ORIENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt, RGBColor

from . import APP_NAME, __version__
from .languages import english_name
from .transcript import format_ts, speaker_label, translation_stale

GREY = RGBColor(0x6B, 0x72, 0x80)
INK = RGBColor(0x1B, 0x24, 0x30)

ICF_MAX_MB = 95
ICF_MIN_MIN, ICF_MAX_MIN = 20, 60
ICF_PE_CHANGE = date(2027, 4, 1)


def safe_name(text: str, fallback: str = "Transcript") -> str:
    """ICF asks for file names made only of letters and numbers."""
    cleaned = re.sub(r"[^A-Za-z0-9]", "", text or "")
    return cleaned or fallback


def default_base(meta: dict) -> str:
    d = re.sub(r"[^0-9]", "", meta.get("session_date", "")) or date.today().strftime("%Y%m%d")
    return d


def _duration(meta: dict, segments: list[dict]) -> float:
    if meta.get("duration"):
        return float(meta["duration"])
    return max((s.get("end", 0) for s in segments), default=0.0)


def _footer_page_numbers(section) -> None:
    p = section.footer.paragraphs[0]
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER

    def field(instr):
        fld = OxmlElement("w:fldSimple")
        fld.set(qn("w:instr"), instr)
        r = OxmlElement("w:r")
        t = OxmlElement("w:t")
        t.text = "1"
        r.append(t)
        fld.append(r)
        return fld

    run = p.add_run("Page ")
    run.font.size, run.font.color.rgb = Pt(9), GREY
    p._p.append(field("PAGE"))
    run2 = p.add_run(" of ")
    run2.font.size, run2.font.color.rgb = Pt(9), GREY
    p._p.append(field("NUMPAGES"))


def _base_document(landscape: bool = False) -> Document:
    doc = Document()
    st = doc.styles["Normal"]
    st.font.name = "Calibri"
    st.font.size = Pt(11)
    st.element.rPr.rFonts.set(qn("w:eastAsia"), "Calibri")
    st.paragraph_format.space_after = Pt(6)
    sec = doc.sections[0]
    sec.page_width, sec.page_height = Cm(21.0), Cm(29.7)
    if landscape:
        sec.orientation = WD_ORIENT.LANDSCAPE
        sec.page_width, sec.page_height = sec.page_height, sec.page_width
    for side in ("left_margin", "right_margin"):
        setattr(sec, side, Cm(2.2))
    sec.top_margin = sec.bottom_margin = Cm(2.0)
    _footer_page_numbers(sec)
    cp = doc.core_properties
    cp.author = ""
    cp.last_modified_by = ""
    cp.comments = f"{APP_NAME} {__version__}"
    cp.title = "Coaching session transcript"
    return doc


def _heading(doc, title: str, lines: list[str], note: str | None) -> None:
    h = doc.add_paragraph()
    r = h.add_run(title)
    r.bold, r.font.size, r.font.color.rgb = True, Pt(16), INK
    h.paragraph_format.space_after = Pt(2)
    meta = doc.add_paragraph()
    mr = meta.add_run("  ·  ".join(lines))
    mr.font.size, mr.font.color.rgb = Pt(9.5), GREY
    if note:
        n = doc.add_paragraph()
        nr = n.add_run(note)
        nr.italic, nr.font.size, nr.font.color.rgb = True, Pt(9), GREY
    doc.add_paragraph().paragraph_format.space_after = Pt(2)


def transcript_note(meta: dict, english: bool = False) -> str:
    if english:
        checked = meta.get("translation", {}).get("reviewed")
        return ("English translation made on the coach's computer with an offline translation model, "
                + ("then checked by the coach." if checked else "not yet checked by the coach."))
    return ("Transcribed on the coach's computer with an offline speech recognition model, "
            + ("then checked against the recording by the coach." if meta.get("reviewed")
               else "not yet checked against the recording."))


def write_docx(path, segments: list[dict], meta: dict, *, english: bool = False,
               timestamps: bool = True, header: bool = True, note: bool = True) -> Path:
    """One transcript in one language: a line per statement, time and speaker first."""
    path = Path(path)
    doc = _base_document()
    lang = "English" if english else english_name(meta.get("language", "en"))
    if header:
        title = "Coaching session transcript" + (" (English translation)" if english else "")
        info = [f"Length {format_ts(_duration(meta, segments))}", f"Language: {lang}"]
        labels = {speaker_label(meta, s.get("speaker", "")) for s in segments}
        ordered = [x for x in ("Coach", "Client") if x in labels] + sorted(labels - {"Coach", "Client"})
        info.append("Speakers: " + ", ".join(ordered))
        _heading(doc, title, info, transcript_note(meta, english) if note else None)
    for s in segments:
        text = (s.get("translation") if english else s.get("text", "")) or ""
        p = doc.add_paragraph()
        p.paragraph_format.left_indent = Cm(3.6 if timestamps else 2.0)
        p.paragraph_format.first_line_indent = Cm(-(3.6 if timestamps else 2.0))
        p.paragraph_format.tab_stops.add_tab_stop(Cm(1.7))
        p.paragraph_format.tab_stops.add_tab_stop(Cm(3.6 if timestamps else 2.0))
        if timestamps:
            r = p.add_run(format_ts(s.get("start", 0)) + "\t")
            r.font.color.rgb = GREY
            r.font.size = Pt(10)
        r2 = p.add_run(speaker_label(meta, s.get("speaker", "")) + ":\t")
        r2.bold = True
        p.add_run(text.strip())
    doc.save(str(path))
    return path


def write_bilingual_docx(path, segments: list[dict], meta: dict) -> Path:
    """Original and English side by side, for a mentor coach or supervisor."""
    path = Path(path)
    doc = _base_document(landscape=True)
    lang = english_name(meta.get("language", "en"))
    _heading(doc, "Coaching session transcript with English translation",
             [f"Length {format_ts(_duration(meta, segments))}", f"Language: {lang}"],
             transcript_note(meta) + " " + transcript_note(meta, english=True))
    table = doc.add_table(rows=1, cols=4)
    table.style = "Table Grid"
    widths = [Cm(2.0), Cm(2.3), Cm(10.6), Cm(10.6)]
    hdr = table.rows[0].cells
    for cell, txt in zip(hdr, ["Time", "Speaker", lang, "English"]):
        cell.text = ""
        run = cell.paragraphs[0].add_run(txt)
        run.bold = True
    for s in segments:
        row = table.add_row().cells
        row[0].text = format_ts(s.get("start", 0))
        row[1].text = speaker_label(meta, s.get("speaker", ""))
        row[2].text = s.get("text", "")
        row[3].text = s.get("translation", "")
    for row in table.rows:
        for cell, w in zip(row.cells, widths):
            cell.width = w
    # Repeat the header row on each page.
    trPr = table.rows[0]._tr.get_or_add_trPr()
    el = OxmlElement("w:tblHeader")
    el.set(qn("w:val"), "true")
    trPr.append(el)
    doc.save(str(path))
    return path


def write_txt(path, segments: list[dict], meta: dict, *, english: bool = False, header: bool = True) -> Path:
    path = Path(path)
    lines = []
    if header:
        lang = "English" if english else english_name(meta.get("language", "en"))
        lines += [f"# Coaching session transcript{' (English translation)' if english else ''}",
                  f"# Length {format_ts(_duration(meta, segments))}. Language: {lang}.",
                  f"# {transcript_note(meta, english)}", ""]
    for s in segments:
        text = (s.get("translation") if english else s.get("text", "")) or ""
        lines.append(f"[{format_ts(s.get('start', 0))}] {speaker_label(meta, s.get('speaker', ''))}: {text.strip()}")
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return path


# --------------------------------------------------------------------------- ICF checks

def icf_checks(meta: dict, segments: list[dict], *, include_english: bool, audio_available: bool,
               audio_mb: float | None) -> list[dict]:
    """Checks against ICF's recording and transcript rules. level: ok, warn or fail. fix: "consent" where updating
    the consent record puts it right."""
    out = []

    def add(level, text, fix=None):
        out.append({"level": level, "text": text, **({"fix": fix} if fix else {})})

    consent = meta.get("consent", {})
    if consent.get("icf_release"):
        add("ok", "You recorded that the client gave written permission for ICF assessment.")
    else:
        add("fail", "No written permission for ICF assessment is recorded for this session. ICF requires it before "
                    "recording. If you have it, tick \"Written permission from the client for ICF assessment is on "
                    "file\" in the consent record (Session > Consent record).", fix="consent")

    minutes = _duration(meta, segments) / 60
    length = "under a minute" if minutes < 1 else f"{minutes:.0f} minute{'s' if round(minutes) != 1 else ''}"
    if ICF_MIN_MIN <= minutes <= ICF_MAX_MIN:
        add("ok", f"The recording is {length} long (ICF accepts 20 to 60 minutes).")
    elif minutes > ICF_MAX_MIN:
        add("fail", f"The recording is {length} long. ICF does not score sessions over 60 minutes, "
                    "and the recording must be full and unedited, so choose another session.")
    else:
        add("fail", f"The recording is {length} long. ICF needs at least 20 minutes.")

    if not audio_available:
        add("fail", "The recording has been deleted from the app, so it cannot be exported. "
                    "Use your own copy of the recording if you still have one.")
    elif audio_mb is not None:
        if audio_mb <= ICF_MAX_MB:
            size = f"{audio_mb:.1f}" if audio_mb < 10 else f"{audio_mb:.0f}"
            add("ok", f"The audio file will be about {size} MB, sound only (ICF allows up to 95 MB).")
        else:
            add("fail", f"The audio file would be about {audio_mb:.0f} MB, over ICF's 95 MB limit.")

    if meta.get("reviewed"):
        add("ok", "You have checked the transcript against the recording.")
    else:
        add("fail", "Check the transcript against the recording and tick \"Checked\" first. "
                    "ICF needs a word-for-word transcript, and automatic transcripts always need some correcting.")

    labels = {speaker_label(meta, s.get("speaker", "")) for s in segments}
    if labels <= {"Coach", "Client"} and labels:
        add("ok", "Every line is labelled Coach or Client, with a timestamp at each change of speaker.")
    else:
        extra = ", ".join(sorted(labels - {"Coach", "Client"})) or "none"
        add("warn", f"Some lines are not labelled Coach or Client ({extra}). ICF expects a one-to-one session "
                    "with the coach and client named on each line.")

    lang = meta.get("language", "en")
    if lang != "en":
        tr = meta.get("translation", {})
        has = any(s.get("translation") for s in segments)
        stale = any(translation_stale(s) for s in segments)
        name = english_name(lang)
        if include_english and has and tr.get("reviewed") and not stale:
            add("ok", f"An English transcript will be included alongside the {name} one.")
        elif include_english and not has:
            add("fail", "Make the English translation first (Translate to English).")
        elif include_english and stale:
            add("warn", "Some lines changed after they were translated. Translate them again or correct the English.")
        elif include_english and not tr.get("reviewed"):
            add("fail", "Check the English translation and tick \"Checked\" for it first.")
        else:
            add("warn", f"ICF also asks for an English transcript if it does not assess in {name}. "
                        "Check ICF's current list of assessment languages for your credential.")

    from .anonymise import suggest_terms
    names = [t for t, _ in suggest_terms(segments, limit=8)]
    if names:
        add("warn", "ICF asks that only first names are used in the session. Words that may be names or places: "
                    + ", ".join(names) + ". The transcript must stay word for word, so this is only a reminder.")

    today = date.today()
    if today < ICF_PE_CHANGE:
        add("info", "From 1 April 2027 ICF no longer asks ACC and PCC portfolio applicants for recordings "
                    "(a mentor coaching review replaces them). MCC applicants still submit them.")
    else:
        add("info", "Since 1 April 2027 ICF asks for recordings from MCC applicants; ACC and PCC portfolio "
                    "applicants are reviewed through mentor coaching instead.")
    return out
