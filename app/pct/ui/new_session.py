"""Add a recording: the consent record first, then the file, language and settings."""

from __future__ import annotations

import os
from datetime import date, datetime
from pathlib import Path

from PySide6.QtCore import QDate, Qt
from PySide6.QtWidgets import (QButtonGroup, QComboBox, QDateEdit, QDialog, QFileDialog, QGridLayout,
                               QHBoxLayout, QLineEdit, QRadioButton, QScrollArea, QSpinBox, QStackedWidget,
                               QVBoxLayout, QWidget)

from .. import audio, languages, machine, paths
from ..engine import Models
from ..transcript import format_ts
from .common import Banner, Card, WrapCheck, button, label, tell
from .vault_dialogs import RETENTION_CHOICES, language_combo

PURPOSES = [
    ("reflection", "My own reflection and development"),
    ("mentor", "Mentor coaching"),
    ("supervision", "Coaching supervision"),
    ("icf", "An ICF credential application"),
    ("other", "Something else"),
]

QUALITY_TEXT = {
    "standard": ("Standard", "Good accuracy and the quickest choice for most sessions."),
    "accurate": ("Highest accuracy", "Best for languages other than English, and for unclear audio. Slower."),
    "fast": ("Light", "About twice as fast as Standard, and less accurate. For computers with little memory or a "
                      "slow processor."),
}


def _chooser_start() -> tuple[str, str]:
    """Where Windows' file chooser starts (Zoom's folder if there is one), and the kinds of file it lists."""
    zoom = Path.home() / "Documents" / "Zoom"
    exts = " ".join("*" + e for e in audio.SUPPORTED_EXTENSIONS)
    return (str(zoom) if zoom.exists() else str(Path.home())), f"Recordings ({exts});;All files (*)"


def choose_recording_file(parent) -> str:
    """Windows' file chooser for one recording. Empty if none was chosen."""
    start, kinds = _chooser_start()
    fn, _ = QFileDialog.getOpenFileName(parent, "Choose a recording", start, kinds)
    return fn


def choose_recording_files(parent) -> list[str]:
    """Windows' file chooser for one recording of the whole session, or the coach's and the client's files together
    (Ctrl+click picks the second). Empty if none was chosen."""
    start, kinds = _chooser_start()
    fns, _ = QFileDialog.getOpenFileNames(parent, "Choose a recording, or the coach's and the client's files", start,
                                          kinds)
    return fns


def coach_first(files: list[str]) -> list[str]:
    """Two files, the coach's first, when their names say which is which (such as "..._coach.m4a" and
    "..._client.m4a"), whatever order they came in. Otherwise as they came: the window shows which went where."""
    if len(files) == 2:
        a, b = (Path(f).stem.casefold() for f in files)
        if "client" in a and "coach" not in a and "coach" in b and "client" not in b:
            return [files[1], files[0]]
    return list(files)


class FilePicker(QWidget):
    def __init__(self, caption: str):
        super().__init__()
        self.path: str | None = None
        self.info: dict | None = None
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(4)
        row = QHBoxLayout()
        self.cap = label(caption, wrap=False)
        self.name = label("No file chosen", "Muted")
        self.choose = button("Choose...")
        row.addWidget(self.cap)
        row.addWidget(self.name, 1)
        row.addWidget(self.choose)
        lay.addLayout(row)
        self.detail = label("", "Small")
        lay.addWidget(self.detail)
        self.choose.clicked.connect(self._pick)
        self.on_change = None

    def _pick(self):
        fn = choose_recording_file(self)
        if fn:
            self.set_file(fn)

    def set_file(self, fn: str) -> bool:
        """Use this recording: chosen here, or dropped on the empty session page. False if it can't be read."""
        try:
            info = audio.probe(fn)
        except audio.AudioError as e:
            tell(self, "Recording", str(e), "warn")
            return False
        self.path, self.info = fn, info
        self.name.setText(Path(fn).name)
        bits = [f"{format_ts(info['duration'])} long", f"{info['size'] / 1e6:.0f} MB"]
        if info["has_video"]:
            bits.append("has video: only the sound will be kept")
        provider = paths.cloud_sync_provider(fn)
        if provider:
            bits.append(f"this folder is synced to {provider}, so a copy may already be in the cloud")
        self.detail.setText(". ".join(b[0].upper() + b[1:] for b in bits) + ".")
        if self.on_change:
            self.on_change()
        return True


class NewSessionDialog(QDialog):
    def __init__(self, settings: dict, models: Models, parent=None, files: list[str] | None = None,
                 tracks: bool = False):
        """files: recordings already chosen (dropped on the empty session page): one for the whole session, or the
        coach's and the client's. tracks: start with separate files for coach and client."""
        super().__init__(parent)
        self.settings, self.models = settings, models
        self.result_data: dict | None = None
        self.setWindowTitle("Add a recording")
        self.setMinimumSize(680, 640)
        outer = QVBoxLayout(self)
        outer.setContentsMargins(28, 22, 28, 18)
        outer.setSpacing(12)
        self.title = label("", "H1")
        outer.addWidget(self.title)
        self.stack = QStackedWidget()
        outer.addWidget(self.stack, 1)
        nav = QHBoxLayout()
        self.step = label("", "Small", wrap=False)
        nav.addWidget(self.step)
        nav.addStretch(1)
        self.back = button("Back")
        self.cancel = button("Cancel")
        self.next = button("Next", primary=True)
        for b in (self.back, self.cancel, self.next):
            nav.addWidget(b)
        outer.addLayout(nav)
        self.back.clicked.connect(lambda: self._go(0))
        self.cancel.clicked.connect(self.reject)
        self.next.clicked.connect(self._next)
        self._consent_page()
        self._recording_page()
        self._go(0)
        files = coach_first(list(files or []))
        if tracks or len(files) == 2:
            self.mode_tracks.setChecked(True)
        pickers = [self.f_single] if len(files) == 1 else [self.f_coach, self.f_client]
        for picker, fn in zip(pickers, files):
            picker.set_file(fn)

    def _scroll(self, inner: QWidget) -> QScrollArea:
        sa = QScrollArea()
        sa.setWidgetResizable(True)
        sa.setWidget(inner)
        sa.setFrameShape(QScrollArea.NoFrame)
        sa.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        return sa

    # ---------------------------------------------------------------- step 1
    def _consent_page(self):
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setContentsMargins(0, 0, 6, 0)
        lay.setSpacing(10)
        lay.addWidget(label("Before recording, agree with your client what is recorded, what it is for, how it is "
                            "kept and when it is deleted. The ICF Code of Ethics asks for clear agreements on "
                            "confidentiality and on what information is exchanged and how (standards 1.1 and 2.2), "
                            "and ICF's guidance on AI asks you to explain and agree any use of AI with your client. "
                            "This record is stored, encrypted, with the session.", "Muted"))
        c = Card(soft=True, spacing=8)
        self.c_record = WrapCheck("My client agreed to this session being recorded.")
        self.c_transcribe = WrapCheck("My client knows I will transcribe it with AI that runs on my own computer "
                                      "(this app), and that nothing is sent online.")
        c.lay.addWidget(self.c_record)
        c.lay.addWidget(self.c_transcribe)
        lay.addWidget(c)
        lay.addWidget(label("What will you use the recording and transcript for?", "H2"))
        pc = Card(soft=True, spacing=6)
        self.purpose = {}
        for key, text in PURPOSES:
            cb = WrapCheck(text)
            self.purpose[key] = cb
            pc.lay.addWidget(cb)
            if key == "icf":
                # Shown straight under "An ICF credential application" when that is ticked.
                box = QWidget()
                bl = QVBoxLayout(box)
                bl.setContentsMargins(28, 2, 0, 6)
                bl.setSpacing(4)
                self.c_icf = WrapCheck("I have my client's written permission to use this recording for ICF "
                                       "assessment (for example ICF's Release of Confidential Information form).")
                self.icf_note = label("ICF requires written permission before the session is recorded, kept on "
                                      "file and available to ICF on request.", "Small")
                bl.addWidget(self.c_icf)
                bl.addWidget(self.icf_note)
                pc.lay.addWidget(box)
                self.icf_box = box
        lay.addWidget(pc)
        days = int(self.settings.get("retention_audio_days") or 0)
        period = dict(RETENTION_CHOICES).get(days, f"{days} days")
        lay.addWidget(label((f"Recordings are deleted automatically after {period}" if days else
                             "Recordings are kept until you delete them") + " (Tools > Settings > Privacy and storage). "
                            "Tell your client how long you keep them.", "Small"))
        grid = QGridLayout()
        grid.setHorizontalSpacing(12)
        grid.setVerticalSpacing(8)
        grid.addWidget(label("Where is the written agreement kept? (optional)"), 0, 0, 1, 2)
        self.where = QLineEdit()
        self.where.setPlaceholderText("For example: signed coaching agreement in the client's file")
        grid.addWidget(self.where, 1, 0, 1, 2)
        grid.addWidget(label("Date the client agreed", wrap=False), 2, 0)
        self.c_date = QDateEdit(QDate.currentDate())
        self.c_date.setCalendarPopup(True)
        self.c_date.setDisplayFormat("d MMMM yyyy")
        self.c_date.setMaximumWidth(220)
        grid.addWidget(self.c_date, 2, 1, Qt.AlignLeft)
        grid.setColumnStretch(1, 1)
        lay.addLayout(grid)
        lay.addStretch(1)
        self.stack.addWidget(self._scroll(w))
        for cb in [self.c_record, self.c_transcribe, self.c_icf, *self.purpose.values()]:
            cb.toggled.connect(self._update)

    # ---------------------------------------------------------------- step 2
    def _recording_page(self):
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setContentsMargins(0, 0, 6, 0)
        lay.setSpacing(10)
        lay.addWidget(label("How was the session recorded?", "H2"))
        self.mode_single = QRadioButton("One recording of the whole session")
        self.mode_tracks = QRadioButton("Separate files for coach and client")
        self.mode_single.setChecked(True)
        grp = QButtonGroup(self)
        grp.addButton(self.mode_single)
        grp.addButton(self.mode_tracks)
        lay.addWidget(self.mode_single)
        lay.addWidget(self.mode_tracks)
        tracks_note = label("Zoom can save one audio file per person (an option in Zoom's recording settings). "
                            "This gives the most reliable speaker labels.", "Small")
        tracks_note.setContentsMargins(26, 0, 0, 0)
        lay.addWidget(tracks_note)
        fc = Card(soft=True, spacing=8)
        self.f_single = FilePicker("Recording")
        self.f_coach = FilePicker("Coach's file")
        self.f_client = FilePicker("Client's file")
        for f in (self.f_single, self.f_coach, self.f_client):
            fc.lay.addWidget(f)
            f.on_change = self._file_changed
        lay.addWidget(fc)
        self.mode_single.toggled.connect(self._update)

        grid = QGridLayout()
        grid.setHorizontalSpacing(14)
        grid.setVerticalSpacing(8)
        r = 0
        grid.addWidget(label("Language spoken", wrap=False), r, 0)
        mine = list(self.settings.get("recent_languages") or [])      # the languages you have used, latest first
        start = self.settings.get("last_language") or (mine[0] if mine else "en")
        self.lang = language_combo(start, allow_auto=True, preferred=mine)
        grid.addWidget(self.lang, r, 1)
        r += 1
        grid.addWidget(label("Choosing the language gives more accurate transcripts than detecting it. "
                             "If the session mixes languages, choose the main one.", "Small"), r, 1)
        r += 1
        grid.addWidget(label("Accuracy", wrap=False), r, 0)
        self.quality = QComboBox()
        installed = set(self.models.asr_keys())
        need = {"standard": "whisper-turbo", "accurate": "whisper-large-v3", "fast": "whisper-small"}
        for q in ("standard", "accurate", "fast"):
            if need[q] in installed:
                self.quality.addItem(QUALITY_TEXT[q][0], q)
        if self.quality.count() == 0:
            self.quality.addItem("Standard", "standard")
        grid.addWidget(self.quality, r, 1)
        r += 1
        self.q_hint = label("", "Small")
        grid.addWidget(self.q_hint, r, 1)
        r += 1
        self.eta = label("", "Small")
        grid.addWidget(self.eta, r, 1)
        r += 1
        self.spk_label = label("People speaking", wrap=False)
        grid.addWidget(self.spk_label, r, 0)
        self.speakers = QSpinBox()
        self.speakers.setRange(1, 8)
        self.speakers.setValue(int(self.settings.get("speakers_default", 2)))
        self.speakers.setSuffix(" people")
        grid.addWidget(self.speakers, r, 1)
        r += 1
        grid.addWidget(label("Session name", wrap=False), r, 0)
        self.name = QLineEdit()
        self.name.setPlaceholderText("For example: MK session 3")
        grid.addWidget(self.name, r, 1)
        r += 1
        grid.addWidget(label("Use initials or a code rather than the client's full name.", "Small"), r, 1)
        r += 1
        grid.addWidget(label("Session date", wrap=False), r, 0)
        self.s_date = QDateEdit(QDate.currentDate())
        self.s_date.setCalendarPopup(True)
        self.s_date.setDisplayFormat("d MMMM yyyy")
        grid.addWidget(self.s_date, r, 1)
        grid.setColumnStretch(1, 1)
        lay.addLayout(grid)
        self.lang_note = Banner("", "info")
        lay.addWidget(self.lang_note)
        lay.addStretch(1)
        self.stack.addWidget(self._scroll(w))
        self.lang.currentIndexChanged.connect(self._update)
        self.quality.currentIndexChanged.connect(self._update)
        if self.settings.get("default_quality") and self.quality.findData(self.settings["default_quality"]) >= 0:
            self.quality.setCurrentIndex(self.quality.findData(self.settings["default_quality"]))

    def _file_changed(self):
        f = self.f_single if self.mode_single.isChecked() else self.f_coach
        if f.path and not self.name.text().strip():
            pass
        if f.path:
            try:
                d = datetime.fromtimestamp(os.path.getmtime(f.path)).date()
                self.s_date.setDate(QDate(d.year, d.month, d.day))
            except OSError:
                pass
        self._update()

    # ---------------------------------------------------------------- flow
    def _go(self, i):
        self.stack.setCurrentIndex(i)
        self.title.setText("Consent for this session" if i == 0 else "The recording")
        self.step.setText(f"Step {i + 1} of 2")
        self.back.setVisible(i == 1)
        self.next.setText("Next" if i == 0 else "Add and transcribe")
        self._update()

    def _update(self, *_):
        icf = self.purpose["icf"].isChecked()
        self.icf_box.setVisible(icf)
        single = self.mode_single.isChecked()
        self.f_single.setVisible(single)
        self.f_coach.setVisible(not single)
        self.f_client.setVisible(not single)
        self.speakers.setVisible(single)
        self.spk_label.setVisible(single)
        q = self.quality.currentData() or "standard"
        self.q_hint.setText(QUALITY_TEXT.get(q, ("", ""))[1])
        code = self.lang.currentData()
        self.eta.setText(self._eta_text(q, code))
        notes = []
        if code == languages.AUTO:
            notes.append("The app will listen to the first minutes to work out the language. "
                         "Choosing it yourself is more reliable.")
        elif code != "en":
            if q == "standard" and self.quality.findData("accurate") >= 0:
                notes.append(f"For {languages.english_name(code)}, Highest accuracy usually gives a noticeably "
                             "better transcript.")
            if self.purpose["icf"].isChecked():
                notes.append("If ICF does not assess in this language, it asks for an English transcript as well. "
                             "You can make one after checking the transcript.")
        self.lang_note.set_text(" ".join(notes))
        self.lang_note.setVisible(bool(notes) and self.stack.currentIndex() == 1)
        if self.stack.currentIndex() == 0:
            ok = (self.c_record.isChecked() and self.c_transcribe.isChecked()
                  and any(cb.isChecked() for cb in self.purpose.values())
                  and (not icf or self.c_icf.isChecked()))
        else:
            ok = bool(self.f_single.path) if single else bool(self.f_coach.path and self.f_client.path)
        self.next.setEnabled(ok)

    def _eta_text(self, quality: str, code: str) -> str:
        infos = [self.f_single.info] if self.mode_single.isChecked() else [self.f_coach.info, self.f_client.info]
        dur = max([(i or {}).get("duration", 0) for i in infos] or [0])
        if not dur:
            return ""
        try:
            key = self.models.asr_for(quality, code or "en")
        except Exception:
            return ""
        est = machine.estimate_job_minutes(key, dur, english=(code == "en"), settings=self.settings)
        slower = ("The computer will be slower than usual while it works, so a good time is when you do not need "
                  "it for a video call.")
        if not est:
            return "The app shows how long is left once it starts. " + slower
        return f"On this computer this takes {machine.describe_range(*est)}. " + slower

    def _next(self):
        if self.stack.currentIndex() == 0:
            self._go(1)
            return
        single = self.mode_single.isChecked()
        files = [("mix", self.f_single.path)] if single else [("coach", self.f_coach.path), ("client", self.f_client.path)]
        infos = [self.f_single.info] if single else [self.f_coach.info, self.f_client.info]
        duration = max((i or {}).get("duration", 0) for i in infos)
        qd = self.s_date.date()
        cd = self.c_date.date()
        self.result_data = {
            "files": files,
            "mode": "single" if single else "tracks",
            "language": self.lang.currentData(),
            "quality": self.quality.currentData() or "standard",
            "num_speakers": self.speakers.value() if single else 2,
            "label": self.name.text().strip() or f"Session {date(qd.year(), qd.month(), qd.day()).strftime('%d %b %Y')}",
            "session_date": date(qd.year(), qd.month(), qd.day()).isoformat(),
            "duration": duration,
            "consent": {
                "recording": self.c_record.isChecked(),
                "transcription": self.c_transcribe.isChecked(),
                "purposes": [k for k, cb in self.purpose.items() if cb.isChecked()],
                "icf_release": self.purpose["icf"].isChecked() and self.c_icf.isChecked(),
                "where_kept": self.where.text().strip(),
                "date": date(cd.year(), cd.month(), cd.day()).isoformat(),
            },
        }
        self.accept()
