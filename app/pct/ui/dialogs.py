"""Export, ICF files, anonymising, speakers, consent, settings, privacy check and About."""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

from PySide6.QtCore import QDate, Qt
from PySide6.QtWidgets import (QAbstractItemView, QCheckBox, QComboBox, QDateEdit, QDialog, QFileDialog, QGridLayout,
                               QHBoxLayout, QHeaderView, QLineEdit, QPlainTextEdit, QScrollArea,
                               QSpinBox, QTableWidget, QTableWidgetItem, QTabWidget, QVBoxLayout, QWidget)

from .. import APP_NAME, PRERELEASE, anonymise, audio, export, offline, paths, version_label
from ..engine import Models
from . import theme
from .common import WrapCheck, Banner, Card, CheckRow, ask, button, label, scrolling_body, tell
from .new_session import PURPOSES
from .vault_dialogs import NewPassphraseDialog, retention_combo

from .. import FIREWALL_RULE  # noqa: E402  (named after the app)


def _folder_row(parent, start: str):
    row = QHBoxLayout()
    field = QLineEdit(start)
    field.setReadOnly(True)
    pick = button("Choose...")
    row.addWidget(field, 1)
    row.addWidget(pick)
    warn = label("", "Small")

    def check():
        p = paths.cloud_sync_provider(field.text()) if field.text() else None
        warn.setText(f"This folder is synced to {p}. Files saved here will be copied to the cloud." if p else "")
        warn.setStyleSheet(f"color: {theme.WARN};" if p else "")

    def choose():
        d = QFileDialog.getExistingDirectory(parent, "Choose a folder", field.text() or str(Path.home()))
        if d:
            field.setText(d)
            check()
    pick.clicked.connect(choose)
    check()
    return row, field, warn


def default_export_dir(settings: dict) -> str:
    d = settings.get("last_export_dir") or ""
    if d and Path(d).exists():
        return d
    for cand in (Path.home() / "Documents", Path.home()):
        if cand.exists():
            return str(cand)
    return str(Path.home())


# --------------------------------------------------------------------------- export

class ExportDialog(QDialog):
    def __init__(self, meta: dict, segments: list[dict], settings: dict, has_audio: bool,
                 anonymised: bool = False, parent=None):
        super().__init__(parent)
        self.meta, self.segments, self.settings = meta, segments, settings
        self.spec: dict | None = None
        self.setWindowTitle("Save a copy" + (" (anonymised)" if anonymised else ""))
        self.setMinimumWidth(600)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(26, 22, 26, 20)
        lay.setSpacing(10)
        lay.addWidget(label("Save a copy" + (" (anonymised)" if anonymised else ""), "H1"))
        lay.addWidget(Banner("Copies are saved as ordinary files, outside the encrypted vault, so they are not "
                             "encrypted: anyone who can open the folder can read them. Keep them somewhere safe and "
                             "delete them when you no longer need them. The Share files step lists them for you.",
                             "warn"))
        has_en = meta.get("language", "en") != "en" and any(s.get("translation") for s in segments)
        c = Card(soft=True, spacing=6)
        self.items = {
            "docx": QCheckBox("Transcript as a Word document"),
            "txt": QCheckBox("Transcript as plain text (for other tools)"),
            "en_docx": QCheckBox("English translation as a Word document"),
            "bi_docx": QCheckBox("Original and English side by side (Word)"),
            "mp3": QCheckBox("The recording, sound only (MP3)"),
        }
        self.items["docx"].setChecked(True)
        for k, cb in self.items.items():
            c.lay.addWidget(cb)
        self.items["en_docx"].setVisible(has_en)
        self.items["bi_docx"].setVisible(has_en)
        self.items["mp3"].setEnabled(has_audio and not anonymised)
        if anonymised:
            self.items["mp3"].setToolTip("A recording cannot be anonymised, so it is not offered here.")
        lay.addWidget(c)
        opts = QHBoxLayout()
        self.ts = QCheckBox("Timestamps")
        self.ts.setChecked(True)
        self.hdr = QCheckBox("Heading with session details")
        self.hdr.setChecked(True)
        self.note = QCheckBox("Note on how it was made")
        self.note.setChecked(bool(settings.get("export_note", True)))
        for cb in (self.ts, self.hdr, self.note):
            opts.addWidget(cb)
        opts.addStretch(1)
        lay.addLayout(opts)
        grid = QGridLayout()
        grid.addWidget(label("File names start with", wrap=False), 0, 0)
        self.base = QLineEdit(export.default_base(meta) + ("Anon" if anonymised else ""))
        grid.addWidget(self.base, 0, 1)
        self.names = label("", "Small")
        grid.addWidget(self.names, 1, 1)
        grid.addWidget(label("Folder", wrap=False), 2, 0)
        row, self.folder, warn = _folder_row(self, default_export_dir(settings))
        row.setContentsMargins(0, 0, 0, 0)      # in line with the field above, and not squeezed
        w = QWidget()
        w.setLayout(row)
        grid.addWidget(w, 2, 1)
        grid.addWidget(warn, 3, 1)
        grid.setColumnStretch(1, 1)
        lay.addLayout(grid)
        if not meta.get("reviewed"):
            lay.addWidget(Banner("You have not marked this transcript as checked against the recording yet.", "warn"))
        btns = QHBoxLayout()
        btns.addStretch(1)
        cancel = button("Cancel")
        save = button("Save", primary=True, icon="export")
        btns.addWidget(cancel)
        btns.addWidget(save)
        lay.addLayout(btns)
        cancel.clicked.connect(self.reject)
        save.clicked.connect(self._save)
        self.base.textChanged.connect(self._names)
        for cb in self.items.values():
            cb.toggled.connect(self._names)
        self._names()

    def files(self) -> dict:
        b = export.safe_name(self.base.text(), "Session")
        names = {"docx": f"Transcript{b}.docx", "txt": f"Transcript{b}.txt", "en_docx": f"TranscriptEnglish{b}.docx",
                 "bi_docx": f"TranscriptBilingual{b}.docx", "mp3": f"Recording{b}.mp3"}
        return {k: v for k, v in names.items() if self.items[k].isChecked() and not self.items[k].isHidden()
                and self.items[k].isEnabled()}

    def _names(self, *_):
        f = self.files()
        self.names.setText(("Will save: " + ", ".join(f.values())) if f else "Choose at least one thing to save.")

    def _save(self):
        files = self.files()
        if not files:
            return
        folder = Path(self.folder.text())
        clash = [n for n in files.values() if (folder / n).exists()]
        if clash and not ask(self, "Replace files?", "These files already exist in that folder:\n\n" + "\n".join(clash)
                             + "\n\nReplace them?", "Replace"):
            return
        self.settings["last_export_dir"] = str(folder)
        self.settings["export_note"] = self.note.isChecked()
        self.spec = {"folder": str(folder), "files": files, "timestamps": self.ts.isChecked(),
                     "header": self.hdr.isChecked(), "note": self.note.isChecked()}
        self.accept()


# --------------------------------------------------------------------------- ICF files

class IcfDialog(QDialog):
    def __init__(self, meta: dict, segments: list[dict], settings: dict, has_audio: bool, parent=None,
                 on_consent_saved=None):
        """on_consent_saved(meta): saves the consent record after it is updated from here. Without it, the
        window doesn't offer to update the consent record."""
        super().__init__(parent)
        self.meta, self.segments, self.settings, self.has_audio = meta, segments, settings, has_audio
        self.on_consent_saved = on_consent_saved
        self.consent_btn = self.check_btn = self.checked_note = None
        self._just_checked = False
        self.spec = None
        self.setWindowTitle("Files for ICF or a mentor coach")
        self.setMinimumSize(640, 640)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(26, 22, 26, 20)
        lay.setSpacing(10)
        lay.addWidget(label("Files for ICF or a mentor coach", "H1"))
        lay.addWidget(label("For a performance evaluation ICF asks for the recording (sound only, one file, 20 to 60 "
                            "minutes, up to 95 MB) and a word-for-word transcript as a Word document, with Coach and "
                            "Client on separate lines and a timestamp at every change of speaker. A mentor coach can "
                            "use the same two files.", "Muted"))
        lay.addWidget(Banner("These files are saved outside the encrypted vault, so they are not encrypted: anyone "
                             "who can open the folder can read them. Send them to ICF or your mentor coach, then "
                             "delete them. The Share files step lists them so you can delete them later.", "warn"))
        self.english = QCheckBox("Include an English transcript as well")
        foreign = self.foreign = meta.get("language", "en") != "en"
        self.english.setVisible(foreign)
        self.english.setChecked(foreign and any(s.get("translation") for s in segments))
        lay.addWidget(self.english)
        self.checks_box = QVBoxLayout()
        self.checks_box.setSpacing(2)
        cw = QWidget()
        cw.setLayout(self.checks_box)
        sa = QScrollArea()
        sa.setWidgetResizable(True)
        sa.setWidget(cw)
        lay.addWidget(sa, 1)
        grid = QGridLayout()
        grid.addWidget(label("Folder", wrap=False), 0, 0)
        row, self.folder, warn = _folder_row(self, default_export_dir(settings))
        w = QWidget()
        w.setLayout(row)
        grid.addWidget(w, 0, 1)
        grid.addWidget(warn, 1, 1)
        self.names = label("", "Small")
        grid.addWidget(self.names, 2, 1)
        grid.setColumnStretch(1, 1)
        lay.addLayout(grid)
        btns = QHBoxLayout()
        btns.addStretch(1)
        cancel = button("Cancel")
        self.save = button("Save the files", primary=True, icon="badge")
        btns.addWidget(cancel)
        btns.addWidget(self.save)
        lay.addLayout(btns)
        cancel.clicked.connect(self.reject)
        self.save.clicked.connect(self._save)
        self.english.toggled.connect(self._refresh)
        self._refresh()

    def files(self) -> dict:
        b = export.default_base(self.meta)
        f = {"docx": f"Transcript{b}.docx", "mp3": f"Recording{b}.mp3"}
        if self.foreign and self.english.isChecked():
            f["en_docx"] = f"TranscriptEnglish{b}.docx"
        if not self.has_audio:
            f.pop("mp3")
        return f

    def _refresh(self, *_):
        while self.checks_box.count():
            it = self.checks_box.takeAt(0)
            if it.widget():
                it.widget().hide()                    # gone at once, not when Qt gets round to deleting it
                it.widget().deleteLater()
        dur = float(self.meta.get("duration") or 0)
        mb = audio.estimated_size(dur, 64000) / 1e6 if self.has_audio else None
        self.results = export.icf_checks(self.meta, self.segments, include_english=self.english.isChecked(),
                                         audio_available=self.has_audio, audio_mb=mb)
        order = {"fail": 0, "warn": 1, "ok": 2, "info": 3}
        self.consent_btn = self.check_btn = self.checked_note = None
        for r in sorted(self.results, key=lambda r: order[r["level"]]):
            self.checks_box.addWidget(CheckRow(r["level"], r["text"]))
            if r.get("fix") == "consent" and self.on_consent_saved:
                self.checks_box.addWidget(self._consent_button())
        self.checks_box.addStretch(1)
        self.names.setText("Will save: " + ", ".join(self.files().values()))

    def _consent_button(self) -> QWidget:
        """Under a missing written permission: open the consent record here, or check again. Saving the consent
        record from here checks again too. After a check that still finds no permission, a note says so."""
        w = QWidget()
        row = QHBoxLayout(w)
        row.setContentsMargins(19, 0, 0, 4)          # the buttons' text lines up with the check's text
        row.setSpacing(4)
        self.consent_btn = button("Update the consent record...", obj="Flat")
        self.check_btn = button("Check again", obj="Flat")
        for b, slot in ((self.consent_btn, self._edit_consent), (self.check_btn, self._check_again)):
            b.setStyleSheet(f"color: {theme.ACCENT};")
            b.clicked.connect(slot)
            row.addWidget(b)
        if self._just_checked:
            self.checked_note = label("Checked again: still not recorded.", "Small", wrap=False)
            row.addWidget(self.checked_note)
        row.addStretch(1)
        return w

    def _check_again(self):
        self._just_checked = True
        self._refresh()
        self._just_checked = False

    def _edit_consent(self):
        if ConsentDialog(self.meta, self, for_icf=True).exec():
            self.on_consent_saved(self.meta)
            self._check_again()

    def _save(self):
        fails = [r for r in self.results if r["level"] == "fail"]
        if fails and not ask(self, "Not ready yet", f"{len(fails)} of the checks above are not met, so ICF may not "
                             "accept these files. Save them anyway?", "Save anyway"):
            return
        folder = Path(self.folder.text())
        self.settings["last_export_dir"] = str(folder)
        self.spec = {"folder": str(folder), "files": self.files(), "timestamps": True, "header": False, "note": False}
        self.accept()


# --------------------------------------------------------------------------- anonymise

class AnonymiseDialog(QDialog):
    def __init__(self, segments: list[dict], parent=None):
        super().__init__(parent)
        self.segments = segments
        self.rules: list[tuple[str, str]] = []
        self.patterns: list[str] = []
        self.setWindowTitle("Anonymised copy")
        self.setMinimumSize(640, 620)
        lay, outer = scrolling_body(self)        # on a short screen this scrolls; Cancel and Next stay in view
        lay.addWidget(label("Make an anonymised copy", "H1"))
        lay.addWidget(label("This saves a copy of the transcript as a file, with names and other details that could "
                            "identify your client replaced: for example Maria becomes [name], and email addresses "
                            "become [email]. Use it to share a session with a supervisor or for training. Your "
                            "transcript in the app is not changed, and ICF needs the word-for-word version, not "
                            "this one.", "Muted"))
        lay.addWidget(label("1. Tick what to replace below, and change the replacement if you like.   2. Press Next "
                            "to choose the file type and folder.   3. Read the copy before you share it: the app "
                            "suggests, you decide.", "Small"))
        self.table = QTableWidget(0, 3)
        self.table.setHorizontalHeaderLabels(["Replace", "Found", "With"])
        self.table.horizontalHeader().setSectionResizeMode(0, QHeaderView.Stretch)
        self.table.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeToContents)
        self.table.horizontalHeader().setSectionResizeMode(2, QHeaderView.Stretch)
        self.table.verticalHeader().hide()
        self.table.setSelectionMode(QAbstractItemView.NoSelection)
        lay.addWidget(label("Names and places the app noticed", "H2"))
        lay.addWidget(self.table, 1)
        add = QHBoxLayout()
        self.new_term = QLineEdit()
        self.new_term.setPlaceholderText("Add a word or name to replace, e.g. the client's employer")
        addb = button("Add")
        add.addWidget(self.new_term, 1)
        add.addWidget(addb)
        lay.addLayout(add)
        pc = Card(soft=True, spacing=4)
        self.pats = {}
        for key, text in anonymise.PATTERN_LABELS.items():
            cb = QCheckBox(f"Replace {text}")
            cb.setChecked(key != "number")
            self.pats[key] = cb
            pc.lay.addWidget(cb)
            cb.toggled.connect(self._count)
        lay.addWidget(pc)
        self.count = label("", "Small")
        lay.addWidget(self.count)
        self.preview = label("", "Small")
        self.preview.setTextFormat(Qt.RichText)
        lay.addWidget(self.preview)
        btns = QHBoxLayout()
        btns.addStretch(1)
        cancel = button("Cancel")
        nxt = button("Next", primary=True)
        btns.addWidget(cancel)
        btns.addWidget(nxt)
        outer.addLayout(btns)
        cancel.clicked.connect(self.reject)
        nxt.clicked.connect(self._next)
        addb.clicked.connect(self._add)
        self.new_term.returnPressed.connect(self._add)
        self.table.itemChanged.connect(self._count)
        for i, (term, n) in enumerate(anonymise.suggest_terms(segments)):
            self._row(term, n, f"[{'name' if i < 99 else 'term'}]", checked=True)
        self._count()

    def _row(self, term, n, repl, checked=True):
        self.table.blockSignals(True)
        r = self.table.rowCount()
        self.table.insertRow(r)
        it = QTableWidgetItem(term)
        it.setFlags(Qt.ItemIsUserCheckable | Qt.ItemIsEnabled)
        it.setCheckState(Qt.Checked if checked else Qt.Unchecked)
        self.table.setItem(r, 0, it)
        c = QTableWidgetItem(str(n))
        c.setFlags(Qt.ItemIsEnabled)
        self.table.setItem(r, 1, c)
        self.table.setItem(r, 2, QTableWidgetItem(repl))
        self.table.blockSignals(False)

    def _add(self):
        t = self.new_term.text().strip()
        if not t:
            return
        n = sum(len(anonymise.find_spans(s.get("text", ""), t)) for s in self.segments)
        self._row(t, n, "[name]")
        self.new_term.clear()
        self._count()

    def _collect(self):
        rules = []
        for r in range(self.table.rowCount()):
            it = self.table.item(r, 0)
            if it.checkState() == Qt.Checked:
                rules.append((it.text(), (self.table.item(r, 2).text() or "[name]")))
        pats = [k for k, cb in self.pats.items() if cb.isChecked()]
        return rules, pats

    def _count(self, *_):
        rules, pats = self._collect()
        out, n = anonymise.apply_to_segments(self.segments, rules, pats)
        self.count.setText(f"This makes {n} replacement{'s' if n != 1 else ''} in the copy.")
        ex = next(((a.get("text", ""), b.get("text", "")) for a, b in zip(self.segments, out)
                   if a.get("text", "") != b.get("text", "")), None)
        if ex:
            import html
            cut = lambda t: html.escape(t if len(t) <= 150 else t[:147] + "...")
            self.preview.setText(f"For example:<br><i>{cut(ex[0])}</i><br>becomes<br><i>{cut(ex[1])}</i>")
        else:
            self.preview.setText("")

    def _next(self):
        self.rules, self.patterns = self._collect()
        self.accept()


# --------------------------------------------------------------------------- speakers

class SpeakersDialog(QDialog):
    def __init__(self, meta: dict, segments: list[dict], parent=None):
        super().__init__(parent)
        self.meta = meta
        self.setWindowTitle("Speakers")
        self.setMinimumWidth(520)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(26, 22, 26, 20)
        lay.setSpacing(10)
        lay.addWidget(label("Name the voices", "H1"))
        lay.addWidget(label("ICF transcripts use Coach and Client. For a team session you can name other voices "
                            "as participants. First lines from each voice are shown to help.", "Muted"))
        self.combos = {}
        for sid in sorted(meta.get("speakers", {}), key=lambda x: (len(x), x)):
            first = next((s["text"] for s in segments if s.get("speaker") == sid and s.get("text")), "")
            c = Card(soft=True, spacing=4)
            row = QHBoxLayout()
            combo = QComboBox()
            combo.setEditable(True)
            for opt in ["Coach", "Client"] + [f"Participant {i}" for i in range(3, 9)]:
                combo.addItem(opt)
            combo.setCurrentText(meta["speakers"][sid])
            row.addWidget(label(f"Voice {sid[1:]}", "H2"), 0)
            row.addStretch(1)
            row.addWidget(combo)
            c.lay.addLayout(row)
            c.lay.addWidget(label(f"“{first[:160]}{'...' if len(first) > 160 else ''}”", "Muted"))
            lay.addWidget(c)
            self.combos[sid] = combo
        btns = QHBoxLayout()
        btns.addStretch(1)
        cancel = button("Cancel")
        ok = button("Save", primary=True)
        btns.addWidget(cancel)
        btns.addWidget(ok)
        lay.addLayout(btns)
        cancel.clicked.connect(self.reject)
        ok.clicked.connect(self._ok)

    def _ok(self):
        labels = {sid: c.currentText().strip() or sid for sid, c in self.combos.items()}
        if list(labels.values()).count("Coach") > 1:
            tell(self, "Speakers", "Only one voice can be the coach.", "warn")
            return
        self.meta["speakers"] = labels
        self.accept()


# --------------------------------------------------------------------------- consent record

class NameDialog(QDialog):
    """A name and a short label for a session, to recognise it later in the list."""

    SUGGESTIONS = ["For my ICF application", "Mentor coaching", "Supervision", "Chemistry session",
                   "Final session"]

    def __init__(self, meta: dict, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Name and label")
        self.setMinimumSize(580, 420)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(24, 20, 24, 18)
        lay.setSpacing(8)
        lay.addWidget(label("Name and label", "H1"))
        lay.addWidget(label("Give the session a name and a short label you will recognise in the list. Both are "
                            "stored encrypted with the session. Initials or a code are safer than the client's "
                            "full name.", "Muted"))
        lay.addWidget(label("Name", "H2"))
        self.name = QLineEdit(meta.get("label", ""))
        self.name.setMaxLength(80)
        self.name.setPlaceholderText("For example: MK session 3")
        lay.addWidget(self.name)
        lay.addWidget(label("Label", "H2"))
        self.tag = QLineEdit(meta.get("tag", ""))
        self.tag.setMaxLength(60)
        self.tag.setClearButtonEnabled(True)
        self.tag.setPlaceholderText("For example: for my PCC application")
        lay.addWidget(self.tag)
        lay.addWidget(label("Or choose one:", "Small"))
        chips = QGridLayout()
        chips.setHorizontalSpacing(6)
        chips.setVerticalSpacing(6)
        for i, t in enumerate(self.SUGGESTIONS):
            b = button(t, obj="Chip")
            b.clicked.connect(lambda _=False, t=t: self.tag.setText(t))
            chips.addWidget(b, i // 3, i % 3)
        chips.setColumnStretch(3, 1)
        lay.addLayout(chips)
        lay.addStretch(1)
        lay.addSpacing(6)
        row = QHBoxLayout()
        row.addStretch(1)
        cancel, ok = button("Cancel"), button("Save", primary=True)
        row.addWidget(cancel)
        row.addWidget(ok)
        lay.addLayout(row)
        cancel.clicked.connect(self.reject)
        ok.clicked.connect(self._ok)
        self.meta = meta

    def _ok(self):
        self.meta["label"] = self.name.text().strip() or self.meta.get("label") or "Session"
        self.meta["tag"] = self.tag.text().strip()
        self.accept()


class ConsentDialog(QDialog):
    PERMISSION = "Written permission from the client for ICF assessment is on file."

    def __init__(self, meta: dict, parent=None, for_icf: bool = False):
        """for_icf: opened from Files for ICF, to record the client's written permission for ICF assessment."""
        super().__init__(parent)
        self.meta = meta
        self.for_icf = for_icf
        c = dict(meta.get("consent") or {})
        self.setWindowTitle("Consent record")
        self.setMinimumSize(580, 560)
        lay, outer = scrolling_body(self)        # on a short screen this scrolls; Cancel and Save stay in view
        lay.addWidget(label("Consent record", "H1"))
        lay.addWidget(label("What you recorded when you added this session. You can add to it, for example when a "
                            "client gives written permission for ICF assessment later.", "Muted"))
        self.icf_note = None
        if for_icf:
            self.icf_note = Banner(f"To record the client's written permission for ICF assessment, tick "
                                   f"“{self.PERMISSION[:-1]}” below, then choose Save.", "info")
            lay.addWidget(self.icf_note)
        card = Card(soft=True, spacing=6)
        self.rec = WrapCheck("The client agreed to the session being recorded.", bool(c.get("recording")))
        self.tr = WrapCheck("The client knows it is transcribed with AI that runs on my own computer (this app), "
                            "and that nothing is sent online.", bool(c.get("transcription")))
        card.lay.addWidget(self.rec)
        card.lay.addWidget(self.tr)
        card.lay.addWidget(label("Used for", "H2"))
        self.purp = {}
        for key, text in PURPOSES:
            cb = WrapCheck(text, key in (c.get("purposes") or []))
            self.purp[key] = cb
            card.lay.addWidget(cb)
            if key == "icf":
                # Always in view, so it can be found. The permission goes with the ICF use: ticking it ticks the
                # use, and unticking the use unticks it.
                self.icf = WrapCheck(self.PERMISSION, bool(c.get("icf_release")) and cb.isChecked())
                self.icf.setContentsMargins(28, 0, 0, 4)
                card.lay.addWidget(self.icf)
                cb.toggled.connect(lambda on: on or self.icf.setChecked(False))
                self.icf.toggled.connect(lambda on: on and self.purp["icf"].setChecked(True))
        lay.addWidget(card)
        grid = QGridLayout()
        grid.addWidget(label("Where the agreement is kept", wrap=False), 0, 0)
        self.where = QLineEdit(c.get("where_kept", ""))
        grid.addWidget(self.where, 0, 1)
        grid.addWidget(label("Date agreed", wrap=False), 1, 0)
        self.date = QDateEdit()
        self.date.setCalendarPopup(True)
        self.date.setDisplayFormat("d MMMM yyyy")
        d = QDate.fromString(c.get("date", ""), "yyyy-MM-dd")
        self.date.setDate(d if d.isValid() else QDate.currentDate())
        grid.addWidget(self.date, 1, 1)
        grid.setColumnStretch(1, 1)
        lay.addLayout(grid)
        lay.addWidget(label("History", "H2"))
        hist = QPlainTextEdit()
        hist.setReadOnly(True)
        hist.setPlainText("\n".join(f"{e['at'].replace('T', ' ')[:16]}  {e['what']}" for e in meta.get("events", [])))
        hist.setMaximumHeight(130)
        lay.addWidget(hist)
        btns = QHBoxLayout()
        btns.addStretch(1)
        cancel = button("Cancel")
        ok = button("Save", primary=True)
        btns.addWidget(cancel)
        btns.addWidget(ok)
        outer.addLayout(btns)
        cancel.clicked.connect(self.reject)
        ok.clicked.connect(self._ok)
        if for_icf:
            self.icf.box.setFocus()                  # the tick box the note is about

    def _ok(self):
        d = self.date.date()
        self.meta["consent"] = {
            "recording": self.rec.isChecked(), "transcription": self.tr.isChecked(),
            "purposes": [k for k, cb in self.purp.items() if cb.isChecked()],
            "icf_release": self.purp["icf"].isChecked() and self.icf.isChecked(),
            "where_kept": self.where.text().strip(),
            "date": f"{d.year():04d}-{d.month():02d}-{d.day():02d}",
        }
        self.accept()


# --------------------------------------------------------------------------- settings

class SettingsDialog(QDialog):
    def __init__(self, settings: dict, vault, models: Models, parent=None):
        super().__init__(parent)
        self.settings, self.vault, self.models = settings, vault, models
        self.setWindowTitle("Settings")
        self.setMinimumSize(640, 560)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(22, 18, 22, 18)
        tabs = QTabWidget()
        lay.addWidget(tabs, 1)

        g = QWidget()
        gl = QGridLayout(g)
        gl.setContentsMargins(18, 18, 18, 18)
        gl.setVerticalSpacing(10)
        gl.addWidget(label("Usual accuracy", wrap=False), 0, 0)
        self.quality = QComboBox()
        for q, t in [("standard", "Standard"), ("accurate", "Highest accuracy"), ("fast", "Light")]:
            self.quality.addItem(t, q)
        self.quality.setCurrentIndex(max(0, self.quality.findData(settings.get("default_quality", "standard"))))
        gl.addWidget(self.quality, 0, 1)
        gl.addWidget(label("Usual number of people speaking", wrap=False), 1, 0)
        self.spk = QSpinBox()
        self.spk.setRange(1, 8)
        self.spk.setValue(int(settings.get("speakers_default", 2)))
        gl.addWidget(self.spk, 1, 1)
        gl.addWidget(label("Processor threads", wrap=False), 2, 0)
        self.threads = QSpinBox()
        self.threads.setRange(0, 32)
        self.threads.setSpecialValueText("Automatic")
        self.threads.setValue(int(settings.get("cpu_threads", 0)))
        gl.addWidget(self.threads, 2, 1)
        gl.addWidget(label("Automatic uses about half of the processor, so the computer stays usable while a "
                           "transcription runs. More threads can be quicker but leave less for other programs.",
                           "Small"), 3, 1)
        gl.setColumnStretch(1, 1)
        gl.setRowStretch(4, 1)
        tabs.addTab(g, "General")

        p = QWidget()
        pl = QVBoxLayout(p)
        pl.setContentsMargins(18, 18, 18, 18)
        pl.setSpacing(10)
        grid = QGridLayout()
        grid.addWidget(label("Delete recordings after", wrap=False), 0, 0)
        self.ret_a = retention_combo(int(settings.get("retention_audio_days", 90)))
        grid.addWidget(self.ret_a, 0, 1)
        grid.addWidget(label("Delete whole sessions after", wrap=False), 1, 0)
        self.ret_t = retention_combo(int(settings.get("retention_transcript_days", 0)))
        grid.addWidget(self.ret_t, 1, 1)
        grid.addWidget(label("Lock the app after", wrap=False), 2, 0)
        self.lock = QComboBox()
        for m, t in [(5, "5 minutes unused"), (15, "15 minutes unused"), (30, "30 minutes unused"),
                     (60, "1 hour unused"), (0, "Never")]:
            self.lock.addItem(t, m)
        self.lock.setCurrentIndex(max(0, self.lock.findData(int(settings.get("auto_lock_minutes", 15)))))
        grid.addWidget(self.lock, 2, 1)
        grid.setColumnStretch(1, 1)
        pl.addLayout(grid)
        helpb = button("Help me choose...")
        helpb.clicked.connect(self._retention_help)
        grid.addWidget(helpb, 0, 2)
        pl.addWidget(label("You decide how long to keep recordings and sessions, and you are responsible for that "
                           "choice. The law sets no fixed period: data protection laws such as the UK GDPR and EU "
                           "GDPR say to keep personal data no longer than you need it, and the ICF Code of Ethics "
                           "(standard 2.4) asks you to dispose of records securely. Ages are counted from when a "
                           "session was added.", "Small"))
        pl.addSpacing(6)
        self.updates = QCheckBox("Check for updates when the app starts")
        self.updates.setChecked(bool(settings.get("check_updates", True)))
        pl.addWidget(self.updates)
        pl.addWidget(label("A small, separate program asks GitHub, where the app is published, whether a newer version "
                           "is out. It sends nothing about you or your sessions, and it never installs anything: the "
                           "app tells you, and you decide. Help > Check for updates checks whenever you ask.",
                           "Small"))
        pl.addSpacing(6)
        row = QHBoxLayout()
        chp = button("Change passphrase...")
        rk = button("New recovery key...")
        row.addWidget(chp)
        row.addWidget(rk)
        row.addStretch(1)
        pl.addLayout(row)
        pl.addWidget(label(f"Your encrypted sessions are kept in {paths.vault_dir()}", "Small"))
        pl.addStretch(1)
        chp.clicked.connect(lambda: NewPassphraseDialog(self.vault, self).exec())
        rk.clicked.connect(self._new_recovery)
        tabs.addTab(p, "Privacy and storage")

        m = QWidget()
        ml = QVBoxLayout(m)
        ml.setContentsMargins(18, 18, 18, 18)
        ml.setSpacing(8)
        ml.addWidget(label("Installed models", "H2"))
        names = {"whisper-turbo": "Speech: Standard", "whisper-large-v3": "Speech: Highest accuracy",
                 "whisper-small": "Speech: Light", "speakers": "Telling speakers apart", "vad": "Finding speech",
                 "translate": "English translation"}
        any_model = False
        for key, entry in sorted(models.catalog.items()):
            if not models.has(key):
                continue
            any_model = True
            nm = names.get(key) or entry.get("title") or key
            ml.addWidget(CheckRow("ok", f"{nm}  ({entry.get('source', '')})"))
        if not any_model:
            ml.addWidget(CheckRow("fail", "No models are installed. Run Setup again."))
        ml.addWidget(label("To add or remove models, open the model manager. It is a separate small program "
                           "that downloads from the internet; this app itself stays offline.", "Small"))
        mm = button("Open the model manager...")
        mm.clicked.connect(open_model_manager)
        ml.addWidget(mm, 0, Qt.AlignLeft)
        ml.addStretch(1)
        tabs.addTab(m, "Models")

        btns = QHBoxLayout()
        btns.addStretch(1)
        cancel = button("Cancel")
        ok = button("Save", primary=True)
        btns.addWidget(cancel)
        btns.addWidget(ok)
        lay.addLayout(btns)
        cancel.clicked.connect(self.reject)
        ok.clicked.connect(self._ok)

    def _new_recovery(self):
        if not ask(self, "New recovery key", "Your old recovery key will stop working. Make a new one?", "Make a new key"):
            return
        key = self.vault.new_recovery_key()
        dlg = QDialog(self)
        dlg.setWindowTitle("New recovery key")
        l2 = QVBoxLayout(dlg)
        l2.setContentsMargins(24, 20, 24, 20)
        l2.addWidget(label("Store this somewhere safe, away from this computer.", "Muted"))
        k = QLineEdit(key)
        k.setReadOnly(True)
        k.setStyleSheet("font-size: 15pt; font-family: Consolas, monospace;")
        l2.addWidget(k)
        done = button("I have stored it", primary=True)
        done.clicked.connect(dlg.accept)
        l2.addWidget(done, 0, Qt.AlignRight)
        dlg.exec()

    def _retention_help(self):
        from .explain_view import RetentionHelpDialog
        d = RetentionHelpDialog(self.settings, self)
        if d.exec() and d.days is not None:
            idx = self.ret_a.findData(d.days)
            if idx >= 0:
                self.ret_a.setCurrentIndex(idx)

    def _ok(self):
        s = self.settings
        s["default_quality"] = self.quality.currentData()
        s["speakers_default"] = self.spk.value()
        s["cpu_threads"] = self.threads.value()
        s["retention_audio_days"] = self.ret_a.currentData()
        s["retention_transcript_days"] = self.ret_t.currentData()
        s["auto_lock_minutes"] = self.lock.currentData()
        s["check_updates"] = self.updates.isChecked()
        paths.save_settings(s)
        self.accept()


def open_model_manager() -> None:
    """Start the separate model manager. It runs under python.exe, which the firewall rule does not block."""
    runtime = Path(sys.executable).parent
    py = runtime / "python.exe" if sys.platform == "win32" else Path(sys.executable)
    script = paths.app_dir() / "model_manager.pyw"
    flags = 0x08000000 if sys.platform == "win32" else 0   # CREATE_NO_WINDOW
    subprocess.Popen([str(py), str(script)], cwd=str(paths.app_dir()), creationflags=flags, close_fds=True)


# --------------------------------------------------------------------------- privacy check

def firewall_rule_present() -> bool | None:
    if sys.platform != "win32":
        return None
    try:
        out = subprocess.run(["netsh", "advfirewall", "firewall", "show", "rule", f"name={FIREWALL_RULE}"],
                             capture_output=True, text=True, errors="replace", timeout=15, creationflags=0x08000000)
        return out.returncode == 0 and FIREWALL_RULE.lower() in out.stdout.lower()
    except Exception:
        return None


def add_firewall_rule() -> None:
    """Ask Windows (with an administrator prompt) to block this app's runtime from the internet."""
    import ctypes
    exe = Path(sys.executable)
    pyw = str(exe.parent / "pythonw.exe").replace("'", "''")
    cmd = (f"New-NetFirewallRule -DisplayName '{FIREWALL_RULE}' -Direction Outbound -Action Block "
           f"-Program '{pyw}' -Profile Any | Out-Null")
    ctypes.windll.shell32.ShellExecuteW(None, "runas", "powershell.exe",
                                        f'-NoProfile -WindowStyle Hidden -Command "{cmd}"', None, 0)


class PrivacyDialog(QDialog):
    def __init__(self, vault, models: Models, parent=None):
        super().__init__(parent)
        self.vault, self.models = vault, models
        self.setWindowTitle("Privacy check")
        self.setMinimumSize(620, 560)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(26, 22, 26, 20)
        lay.setSpacing(10)
        lay.addWidget(label("Privacy check", "H1"))
        lay.addWidget(label("The app tests its own protections each time you open this.", "Muted"))
        self.box = QVBoxLayout()
        lay.addLayout(self.box)
        lay.addStretch(1)
        row = QHBoxLayout()
        how = button("How it works...")
        how.clicked.connect(self._explain)
        row.addWidget(how)
        self.fw = button("Add the Windows Firewall rule...")
        self.fw.setVisible(sys.platform == "win32")
        self.fw.clicked.connect(self._firewall)
        again = button("Check again")
        again.clicked.connect(self.run)
        close = button("Close", primary=True)
        close.clicked.connect(self.accept)
        row.addWidget(self.fw)
        row.addStretch(1)
        row.addWidget(again)
        row.addWidget(close)
        lay.addLayout(row)
        self.run()

    def _add(self, level, text):
        self.box.addWidget(CheckRow(level, text))

    def run(self):
        while self.box.count():
            it = self.box.takeAt(0)
            if it.widget():
                it.widget().hide()
                it.widget().deleteLater()
        r = offline.self_test() if offline.is_enabled() else {"all_blocked": False}
        if r.get("all_blocked"):
            self._add("ok", "Network blocked inside the app: a test connection, a name lookup and a test message "
                            "to the internet were all stopped.")
        else:
            self._add("fail", "The app's network lock is not active. Close and reopen the app.")
        fw = firewall_rule_present()
        if fw is True:
            self._add("ok", "Windows Firewall also blocks the app from the internet.")
            self.fw.setVisible(False)
        elif fw is False:
            self._add("warn", "Windows Firewall has no rule for this app yet. The app's own lock still applies. The "
                              "rule is an optional second lock that Windows enforces, for this app only; adding it "
                              "needs administrator permission. See How it works.")
        self._add("ok", "Sessions are encrypted with AES-256-GCM. Only your passphrase or recovery key opens them, "
                        "and the key is discarded when the app locks.")
        prov = paths.cloud_sync_provider(paths.vault_dir())
        if prov:
            self._add("warn", f"The vault folder is synced to {prov}. The files are encrypted, but they leave "
                              "this computer.")
        else:
            self._add("ok", f"The vault is in a folder that Windows does not sync ({paths.vault_dir()}).")
        n = len(self.models.asr_keys())
        self._add("ok" if n else "fail", f"{n} speech model{'s' if n != 1 else ''} installed on this computer. "
                  "Transcription and translation run here." if n else "No speech model is installed.")
        self._add("ok", "The AI runs on this computer and does not learn from your sessions. No usage data or crash "
                        "reports are sent: the app has no code to send them.")
        if paths.load_settings().get("check_updates", True):
            self._add("ok", "Update check: when the app starts, a separate program asks GitHub whether a newer "
                            "version is out. It sends nothing about you or your sessions. You can turn it off in "
                            "Tools > Settings.")
        else:
            self._add("ok", "The update check at start-up is off. Help > Check for updates checks when you ask.")

    def _explain(self):
        from .explain_view import ExplainDialog
        ExplainDialog(self, "offline").exec()

    def _firewall(self):
        add_firewall_rule()
        tell(self, "Windows Firewall", "Windows will ask for permission. After you agree, press Check again.")


# --------------------------------------------------------------------------- about

class AboutDialog(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle(f"About {APP_NAME}")
        self.setMinimumSize(600, 520)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(26, 22, 26, 20)
        lay.setSpacing(10)
        row = QHBoxLayout()
        ic = label()
        ic.setPixmap(theme.app_icon().pixmap(48, 48))
        row.addWidget(ic)
        row.addWidget(label(f"{APP_NAME}\nVersion {version_label()}"
                            + (", a test version" if PRERELEASE else ""), "H2"), 1)
        lay.addLayout(row)
        from .brand import credit_row
        lay.addSpacing(6)
        lay.addWidget(credit_row(60))
        lay.addSpacing(6)
        lay.addWidget(label("Designed around the ICF Code of Ethics (2025), ICF's guidance on using AI in coaching "
                            "practice, ICF's credentialing requirements for recordings and transcripts, and data "
                            "protection law. Not made, endorsed or certified by the International Coaching "
                            "Federation. You remain responsible for your ethical and legal obligations.", "Muted"))
        src = button("What the app is based on...")
        src.clicked.connect(self._sources)
        lay.addWidget(src, 0, Qt.AlignLeft)
        notices = QPlainTextEdit()
        notices.setReadOnly(True)
        p = paths.app_dir() / "THIRD-PARTY-NOTICES.txt"
        notices.setPlainText(p.read_text(encoding="utf-8") if p.exists() else "")
        lay.addWidget(notices, 1)
        close = button("Close", primary=True)
        close.clicked.connect(self.accept)
        lay.addWidget(close, 0, Qt.AlignRight)

    def _sources(self):
        from .explain_view import ExplainDialog
        ExplainDialog(self, "sources").exec()
