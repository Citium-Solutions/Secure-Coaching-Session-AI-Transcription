"""One session: listen, check and correct the transcript, translate and export."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QEvent, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QAction, QColor, QKeySequence, QPainter, QShortcut
from PySide6.QtWidgets import (QAbstractItemView, QComboBox, QDialog, QHBoxLayout, QHeaderView, QLabel,
                               QLineEdit, QMenu, QProgressBar, QSizePolicy, QSlider, QSpinBox, QStackedWidget,
                               QTableView, QToolButton, QVBoxLayout, QWidget)

from .. import languages, store as S, transcript as T
from ..engine import Models
from . import theme
from .common import Banner, Card, button, label
from .player import Player
from .steps import DONE, OPTIONAL, PROBLEM, SKIP, TODO, WORKING, StepBar
from .transcript_model import (ENGLISH, SPEAKER, TEXT, TIME, RowDelegate, SpeakerDelegate, TextDelegate,
                               TranscriptModel, WordTextDelegate)
from .vault_dialogs import language_combo


class TalkBar(QWidget):
    """How the talking was shared out, by words."""

    def __init__(self):
        super().__init__()
        self.parts: list[tuple[str, float]] = []
        self.setMinimumHeight(10)
        self.setMaximumHeight(10)

    def set_parts(self, parts):
        self.parts = parts
        self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        r = self.rect()
        p.setPen(Qt.NoPen)
        p.setBrush(QColor("#E7EBF0"))
        p.drawRoundedRect(QRectF(r), 5, 5)
        x = 0.0
        for lab, frac in self.parts:
            w = r.width() * frac
            p.setBrush(QColor(theme.speaker_colour(lab)))
            p.drawRect(QRectF(x, 0, w, r.height()))
            x += w
        p.end()


class RetranscribeDialog(QDialog):
    def __init__(self, meta: dict, models: Models, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Transcribe again")
        self.setMinimumWidth(480)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(24, 20, 24, 18)
        lay.setSpacing(10)
        lay.addWidget(label("Transcribe again", "H2"))
        lay.addWidget(label("Useful if the language or the number of speakers was wrong. Your corrections to the "
                            "current transcript will be replaced.", "Muted"))
        self.lang = language_combo(meta.get("language", "en"), allow_auto=True)
        self.quality = QComboBox()
        need = {"standard": "whisper-turbo", "accurate": "whisper-large-v3", "fast": "whisper-small"}
        for q, t in [("standard", "Standard"), ("accurate", "Highest accuracy"), ("fast", "Light")]:
            if models.has(need[q]):
                self.quality.addItem(t, q)
        self.quality.setCurrentIndex(max(0, self.quality.findData(meta.get("quality", "standard"))))
        self.spk = QSpinBox()
        self.spk.setRange(1, 8)
        self.spk.setValue(int(meta.get("num_speakers", 2)))
        self.spk.setSuffix(" people")
        for t, w in (("Language spoken", self.lang), ("Accuracy", self.quality), ("People speaking", self.spk)):
            row = QHBoxLayout()
            row.addWidget(label(t, wrap=False))
            row.addStretch(1)
            row.addWidget(w)
            lay.addLayout(row)
        self.spk.setEnabled(meta.get("mode") == "single")
        btns = QHBoxLayout()
        btns.addStretch(1)
        c, ok = button("Cancel"), button("Transcribe again", primary=True)
        btns.addWidget(c)
        btns.addWidget(ok)
        lay.addLayout(btns)
        c.clicked.connect(self.reject)
        ok.clicked.connect(self.accept)

    def values(self) -> dict:
        return {"language": self.lang.currentData(), "quality": self.quality.currentData() or "standard",
                "num_speakers": self.spk.value()}


class SessionView(QWidget):
    export_requested = Signal(bool)          # anonymised?
    icf_requested = Signal()
    translate_requested = Signal(object)     # None for all lines, or a list of line ids
    retranscribe_requested = Signal(dict)
    delete_audio_requested = Signal()
    delete_session_requested = Signal()
    cancel_requested = Signal()
    consent_requested = Signal()
    speakers_requested = Signal()
    delete_original_requested = Signal()
    rename_requested = Signal()
    delete_copies_requested = Signal()
    meta_changed = Signal()

    def __init__(self, store: S.Store, models: Models, parent=None):
        super().__init__(parent)
        self.setObjectName("Page")
        self.store, self.models = store, models
        self.meta: dict = {}
        self.segments: list[dict] = []
        self._dirty = False          # unsaved edits to the transcript that is on screen
        self._sid = None             # the session whose transcript is on screen
        self.player = Player(self)
        self.model = TranscriptModel(self)
        self._save_timer = QTimer(self)
        self._save_timer.setSingleShot(True)
        self._save_timer.setInterval(900)
        self._save_timer.timeout.connect(self.save_now)
        self._build()
        self.model.edited.connect(self._edited)
        self.player.position_changed.connect(self._position)
        self.player.state_changed.connect(self._play_state)

    # ---------------------------------------------------------------- layout
    def _build(self):
        lay = QVBoxLayout(self)
        lay.setContentsMargins(26, 20, 26, 14)
        lay.setSpacing(10)
        head = QHBoxLayout()
        col = QVBoxLayout()
        col.setSpacing(2)
        trow = QHBoxLayout()
        trow.setSpacing(10)
        self.title = label("", "H1", wrap=False)
        self.tag = QToolButton()
        self.tag.setObjectName("TagButton")
        self.tag.setCursor(Qt.PointingHandCursor)
        self.tag.setToolButtonStyle(Qt.ToolButtonTextBesideIcon)
        self.tag.setToolTip("A name and a label help you find this session later. They are stored encrypted.")
        self.tag.clicked.connect(self.rename_requested.emit)
        trow.addWidget(self.title)
        trow.addWidget(self.tag, 0, Qt.AlignVCenter)
        trow.addStretch(1)
        self.details = label("", "Muted")
        col.addLayout(trow)
        col.addWidget(self.details)
        head.addLayout(col, 1)
        self.more = QToolButton()
        self.more.setIcon(theme.icon("more", theme.INK, 20))
        self.more.setToolTip("More")
        self.more.setPopupMode(QToolButton.InstantPopup)
        menu = QMenu(self.more)
        menu.addAction("Name and label...", self.rename_requested.emit)
        self.act_consent = menu.addAction("Consent record...", self.consent_requested.emit)
        self.act_speakers = menu.addAction("Name the speakers...", self.speakers_requested.emit)
        self.act_again = menu.addAction("Transcribe again...", self._retranscribe)
        menu.addSeparator()
        self.act_del_audio = menu.addAction("Delete the recording, keep the transcript...", self.delete_audio_requested.emit)
        self.act_del = menu.addAction("Delete this session...", self.delete_session_requested.emit)
        self.more.setMenu(menu)
        head.addWidget(self.more, 0, Qt.AlignTop)
        lay.addLayout(head)

        # the five steps, and what to do in the chosen one
        self.steps = StepBar()
        self.steps.step_clicked.connect(self.show_step)
        lay.addWidget(self.steps)
        self.step_pages = QStackedWidget()
        self.step_pages.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Maximum)
        lay.addWidget(self.step_pages)
        self._step_for_sid = {}

        def page(icon_name: str):
            card = Card(soft=True, margins=(16, 12, 14, 12), spacing=6)
            row = QHBoxLayout()
            row.setSpacing(12)
            ic = QLabel()
            ic.setPixmap(theme.icon(icon_name, theme.ACCENT, 22).pixmap(22, 22))
            row.addWidget(ic, 0, Qt.AlignTop)
            text = label("", "")
            text.setTextFormat(Qt.RichText)
            row.addWidget(text, 1)
            btns = QVBoxLayout()
            btns.setSpacing(6)
            row.addLayout(btns)
            card.lay.addLayout(row)
            self.step_pages.addWidget(card)
            return card, text, btns

        _c, self.p_transcribe, b = page("doc")
        self.btn_names = button("Name the speakers...")
        self.btn_again = button("Transcribe again...")
        self.btn_names.clicked.connect(self.speakers_requested.emit)
        self.btn_again.clicked.connect(self._retranscribe)
        b.addWidget(self.btn_names)
        b.addWidget(self.btn_again)

        _c, self.p_check, b = page("edit")
        self.swap_btn = button("Swap Coach and Client", icon="swap", tip="Swap the two labels on every line")
        self.reviewed = button("Mark as checked", primary=True, icon="check")
        self.reviewed.setCheckable(True)
        self.reviewed.setToolTip("When you have listened through and corrected the whole transcript. ICF needs "
                                 "transcripts to be word for word.")
        b.addWidget(self.swap_btn)
        b.addWidget(self.reviewed)

        _c, self.p_translate, b = page("translate")
        self.tr_btn = button("Translate to English", primary=True, icon="translate")
        self.en_reviewed = button("Mark the English as checked", icon="check")
        self.en_reviewed.setCheckable(True)
        b.addWidget(self.tr_btn)
        b.addWidget(self.en_reviewed)

        _c, self.p_anon, b = page("mask")
        self.anon_btn = button("Make an anonymised copy...", icon="mask",
                               tip="Save a copy with names and contact details replaced, for a supervisor or for "
                                   "training. Your transcript here is not changed.")
        b.addWidget(self.anon_btn)

        c5, self.p_share, b = page("export")
        self.icf_btn = button("Files for ICF or a mentor coach...", primary=True, icon="badge",
                              tip="The recording and a word-for-word transcript, prepared the way ICF asks")
        self.exp_btn = button("Other formats...", icon="export", tip="Word, text or audio, as you choose")
        b.addWidget(self.icf_btn)
        b.addWidget(self.exp_btn)
        crow = QHBoxLayout()
        crow.setSpacing(8)
        self.copies_icon = QLabel()
        self.copies_icon.setPixmap(theme.icon("unlock", theme.WARN, 18).pixmap(18, 18))
        self.copies_lab = label("", "Small")
        self.copies_lab.setTextFormat(Qt.RichText)
        self.copies_show = button("Show in folder", icon="folder")
        self.copies_del = button("Delete these copies...", icon="trash")
        crow.addSpacing(34)
        crow.addWidget(self.copies_icon, 0, Qt.AlignTop)
        crow.addWidget(self.copies_lab, 1)
        crow.addWidget(self.copies_show, 0, Qt.AlignTop)
        crow.addWidget(self.copies_del, 0, Qt.AlignTop)
        c5.lay.addLayout(crow)
        self._copies_row = [self.copies_icon, self.copies_lab, self.copies_show, self.copies_del]
        self.copies_show.clicked.connect(self._show_copies)
        self.copies_del.clicked.connect(self.delete_copies_requested.emit)

        # job progress
        self.job_box = QWidget()
        jl = QHBoxLayout(self.job_box)
        jl.setContentsMargins(14, 10, 12, 10)
        self.job_box.setStyleSheet(f"background: {theme.ACCENT_SOFT}; border-radius: 9px;")
        jcol = QVBoxLayout()
        self.job_text = label("", wrap=False)
        self.job_bar = QProgressBar()
        self.job_bar.setRange(0, 1000)
        self.job_bar.setTextVisible(False)
        self.job_bar.setFixedHeight(8)
        self.job_note = label("", "Small")
        jcol.addWidget(self.job_text)
        jcol.addWidget(self.job_bar)
        jcol.addWidget(self.job_note)
        jl.addLayout(jcol, 1)
        self.job_cancel = button("Stop")
        self.job_cancel.clicked.connect(self.cancel_requested.emit)
        jl.addWidget(self.job_cancel)
        lay.addWidget(self.job_box)

        swap_b, ok_b = button("Swap Coach and Client", icon="swap"), button("Looks right")
        self.b_speakers = Banner("", "info", [swap_b, ok_b])
        swap_b.clicked.connect(self.swap_speakers)
        ok_b.clicked.connect(self._speakers_ok)
        lay.addWidget(self.b_speakers)
        del_b, keep_b = button("Delete the original"), button("Keep it")
        self.b_original = Banner("", "info", [del_b, keep_b])
        del_b.clicked.connect(self.delete_original_requested.emit)
        keep_b.clicked.connect(self._keep_original)
        lay.addWidget(self.b_original)
        self.b_state = Banner("", "warn")
        lay.addWidget(self.b_state)

        # toolbar
        tb = QHBoxLayout()
        tb.setSpacing(4)
        self.play_btn = QToolButton()
        self.play_btn.setIcon(theme.icon("play", theme.ACCENT, 22))
        self.play_btn.setToolTip("Play or pause (Ctrl+Space)")
        back, fwd = QToolButton(), QToolButton()
        back.setIcon(theme.icon("back", theme.INK, 18))
        back.setToolTip("Back 5 seconds (Ctrl+Left)")
        fwd.setIcon(theme.icon("fwd", theme.INK, 18))
        fwd.setToolTip("Forward 5 seconds (Ctrl+Right)")
        self.slider = QSlider(Qt.Horizontal)
        self.slider.setRange(0, 1000)
        self.slider.setMinimumWidth(160)
        self.time_lab = label("00:00:00 / 00:00:00", "Small", wrap=False)
        for w in (self.play_btn, back, fwd):
            tb.addWidget(w)
        tb.addSpacing(6)
        tb.addWidget(self.slider, 1)
        tb.addSpacing(6)
        self.time_lab.setMinimumWidth(130)
        tb.addWidget(self.time_lab)
        tb.addSpacing(6)
        self.follow_btn = QToolButton()
        self.follow_btn.setText("Follow")
        self.follow_btn.setCheckable(True)
        self.follow_btn.setChecked(True)
        self.follow_btn.setToolButtonStyle(Qt.ToolButtonTextOnly)
        self.follow_btn.setToolTip("While it plays, scroll to keep the word being spoken in view. Scrolling "
                                   "yourself turns this off; pressing play turns it back on.")
        tb.addWidget(self.follow_btn)
        tb.addSpacing(10)
        self.find = QLineEdit()
        self.find.setPlaceholderText("Find in transcript")
        self.find.setClearButtonEnabled(True)
        self.find.addAction(theme.icon("search", theme.MUTED, 16), QLineEdit.LeadingPosition)
        self.find.setFixedWidth(210)
        tb.addWidget(self.find)
        lay.addLayout(tb)

        self.table = QTableView()
        self.table.setModel(self.model)
        self.table.setWordWrap(True)
        self.table.setAlternatingRowColors(False)
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SingleSelection)
        self.table.setEditTriggers(QAbstractItemView.DoubleClicked | QAbstractItemView.EditKeyPressed
                                   | QAbstractItemView.AnyKeyPressed)
        self.table.verticalHeader().hide()
        self.table.setShowGrid(False)
        self.table.setVerticalScrollMode(QAbstractItemView.ScrollPerPixel)
        self.table.setItemDelegate(RowDelegate(self.table))
        self.table.setItemDelegateForColumn(SPEAKER, SpeakerDelegate(self.model, self.table))
        self.text_delegate = WordTextDelegate(self.table)
        self.table.setItemDelegateForColumn(TEXT, self.text_delegate)
        self.table.setItemDelegateForColumn(ENGLISH, TextDelegate(self.table))
        self.table.setContextMenuPolicy(Qt.CustomContextMenu)
        self.table.customContextMenuRequested.connect(self._context)
        self.table.doubleClicked.connect(self._double)
        self.table.viewport().installEventFilter(self)
        self._auto_scroll = False
        self.table.verticalScrollBar().actionTriggered.connect(self._user_scrolled)
        lay.addWidget(self.table, 1)

        foot = QHBoxLayout()
        fcol = QVBoxLayout()
        fcol.setSpacing(4)
        self.talk = TalkBar()
        self.talk.setFixedWidth(260)
        self.talk_text = label("", "Small", wrap=False)
        self.talk_text.setToolTip("How much of the talking each person did, counted in words. If the numbers "
                                  "look the wrong way round, check that Coach and Client are not swapped.")
        fcol.addWidget(self.talk)
        fcol.addWidget(self.talk_text)
        foot.addLayout(fcol)
        foot.addStretch(1)
        self.saved_lab = label("", "Small", wrap=False)
        foot.addWidget(self.saved_lab, 0, Qt.AlignBottom)
        lay.addLayout(foot)

        self.play_btn.clicked.connect(self.toggle_play)
        back.clicked.connect(lambda: self.player.skip(-5))
        fwd.clicked.connect(lambda: self.player.skip(5))
        self.slider.sliderMoved.connect(lambda v: self.player.seek(self.player.duration * v / 1000))
        self.swap_btn.clicked.connect(self.swap_speakers)
        self.tr_btn.clicked.connect(lambda: self.translate_requested.emit(None))
        self.anon_btn.clicked.connect(lambda: self.export_requested.emit(True))
        self.exp_btn.clicked.connect(lambda: self.export_requested.emit(False))
        self.icf_btn.clicked.connect(self.icf_requested.emit)
        self.reviewed.toggled.connect(self._reviewed)
        self.en_reviewed.toggled.connect(self._en_reviewed)
        self.table.setMouseTracking(True)
        self.table.viewport().setAttribute(Qt.WA_Hover, True)
        self.find.returnPressed.connect(self._find_next)
        self.find.textChanged.connect(self._find_changed)
        QShortcut(QKeySequence("Ctrl+Space"), self, self.toggle_play)
        QShortcut(QKeySequence("Ctrl+Left"), self, lambda: self.player.skip(-5))
        QShortcut(QKeySequence("Ctrl+Right"), self, lambda: self.player.skip(5))
        QShortcut(QKeySequence("Ctrl+F"), self, lambda: (self.find.setFocus(), self.find.selectAll()))

    # ---------------------------------------------------------------- data
    def load(self, meta: dict, transcript: dict | None, pcm) -> None:
        self.save_now()
        self.saved_lab.setText("")
        self.meta = meta
        self._sid = meta.get("id") if transcript is not None else None
        self._dirty = False
        self.segments = (transcript or {}).get("segments", [])
        T.renumber(self.segments)
        self.model.load(self.segments, meta)
        self.player.load(pcm)
        self._layout_columns()
        self.refresh()

    def unload(self) -> None:
        self.save_now()
        self.player.unload()
        self.model.clear()
        self.meta, self.segments, self._sid, self._dirty = {}, [], None, False

    def _layout_columns(self):
        h = self.table.horizontalHeader()
        h.setSectionResizeMode(TIME, QHeaderView.Fixed)
        h.setSectionResizeMode(SPEAKER, QHeaderView.Fixed)
        self.table.setColumnWidth(TIME, 84)
        self.table.setColumnWidth(SPEAKER, 104)
        h.setSectionResizeMode(TEXT, QHeaderView.Stretch)
        if self.model.columnCount() > ENGLISH:
            h.setSectionResizeMode(ENGLISH, QHeaderView.Stretch)
        QTimer.singleShot(0, self.table.resizeRowsToContents)

    def refresh(self) -> None:
        m = self.meta
        if not m:
            return
        self.title.setText(m.get("label", "Session"))
        tag = (m.get("tag") or "").strip()
        if tag:
            self.tag.setText(tag)
            self.tag.setIcon(theme.icon("tag", theme.ACCENT, 15))
            self.tag.setStyleSheet(f"QToolButton#TagButton {{ background: {theme.ACCENT_SOFT}; color: {theme.ACCENT}; "
                                   "border: none; border-radius: 11px; padding: 3px 10px; font-weight: 600; }")
        else:
            self.tag.setText("Add a label")
            self.tag.setIcon(theme.icon("tag", theme.MUTED, 15))
            self.tag.setStyleSheet(f"QToolButton#TagButton {{ background: transparent; color: {theme.MUTED}; "
                                   "border: 1px dashed #C9D0D9; border-radius: 11px; padding: 3px 10px; }")
        bits = [S.parse_iso(m.get("session_date") + "T00:00:00").strftime("%d %B %Y") if m.get("session_date") else "",
                T.format_ts(m.get("duration", 0)), languages.english_name(m.get("language", "en"))]
        model_name = {"whisper-turbo": "Standard", "whisper-large-v3": "Highest accuracy",
                      "whisper-small": "Light"}.get(m.get("model", ""), m.get("model", ""))
        if model_name:
            bits.append(model_name)
        self.details.setText("   ·   ".join(b for b in bits if b))
        st = m.get("status")
        ready = st == "ready"
        working = st in ("queued", "transcribing")
        has_lines = bool(self.segments)
        has_audio = self.store.has_audio(m)
        foreign = m.get("language", "en") != "en"
        usable = ready and has_lines
        self.table.setEnabled(usable)
        for w in (self.play_btn, self.slider):
            w.setEnabled(has_audio and self.player.problem() is None)
        if self.player.problem():
            self.play_btn.setToolTip(self.player.problem())
        self.act_del_audio.setEnabled(has_audio and not working)
        self.act_again.setEnabled(has_audio and not working)
        self.act_speakers.setEnabled(usable)

        # 1 Transcribe
        if ready:
            s1 = (DONE, "Done")
            people = len(set(seg.get("speaker") for seg in self.segments))
            self.p_transcribe.setText(f"Transcribed with the {model_name or 'speech'} model: {len(self.segments)} "
                                      f"lines, {people} {'person' if people == 1 else 'people'} speaking. If the "
                                      "language or the number of people was wrong, transcribe it again. Your "
                                      "corrections would then be replaced.")
        elif working:
            s1 = (WORKING, "Waiting" if st == "queued" else "Working")
            self.p_transcribe.setText("Transcription is under way: the progress is shown below. You can look at "
                                      "other sessions meanwhile. Keep the app open until it finishes.")
        elif st == "failed":
            s1 = (PROBLEM, "Did not finish")
            self.p_transcribe.setText("Transcription did not finish. The reason is shown below. Transcribe again "
                                      "to try once more.")
        else:
            s1 = (TODO, "")
            self.p_transcribe.setText("")
        self.btn_names.setEnabled(usable)
        self.btn_again.setEnabled(has_audio and not working)

        # 2 Check and correct
        reviewed = bool(m.get("reviewed"))
        s2 = (DONE, "Checked") if reviewed else (TODO, "Not checked yet")
        self.p_check.setText("<b>Listen and correct the transcript below.</b> To change a line, double-click it, or "
                             "select it and start typing. Press Enter to keep the change or Esc to cancel; changes "
                             "are saved straight away. Ctrl+click a word to play from it, and right-click a line to "
                             "join, add or delete lines. When you have been through it all, mark it as checked.")
        self.reviewed.blockSignals(True)
        self.reviewed.setChecked(reviewed)
        self.reviewed.blockSignals(False)
        self.reviewed.setText("Checked: undo" if reviewed else "Mark as checked")
        self.reviewed.setEnabled(usable)
        self.swap_btn.setEnabled(usable)

        # 3 Translate
        has_en = any(seg.get("translation") for seg in self.segments)
        stale = sum(1 for seg in self.segments if T.translation_stale(seg))
        en_checked = bool(m.get("translation", {}).get("reviewed"))
        if not foreign:
            s3 = (SKIP, "Not needed")
            self.p_translate.setText("Not needed: this session is in English.")
        else:
            if not has_en:
                s3 = (TODO, "Not started")
            elif stale:
                s3 = (TODO, f"{stale} line{'s' if stale != 1 else ''} changed")
            else:
                s3 = (DONE, "Checked" if en_checked else "Done")
            self.p_translate.setText("ICF asks for an English translation when it does not assess in the session's "
                                     "language, and a mentor coach may need one. Translate once you have corrected "
                                     "the transcript: the English appears next to each line, and you can correct it "
                                     "too." + (f" <b>{stale} line{'s have' if stale != 1 else ' has'} changed since "
                                               "the translation.</b>" if stale else ""))
        self.tr_btn.setVisible(foreign)
        self.tr_btn.setEnabled(usable)
        self.tr_btn.setText("Translate again" if has_en else "Translate to English")
        self.en_reviewed.setVisible(foreign and has_en)
        self.en_reviewed.blockSignals(True)
        self.en_reviewed.setChecked(en_checked)
        self.en_reviewed.blockSignals(False)
        self.en_reviewed.setText("English checked: undo" if en_checked else "Mark the English as checked")

        # 4 Anonymised copy (optional) and 5 Share files
        copies = self.copies()
        anon = [c for c in copies if c.get("kind") == "anonymised"]
        s4 = (DONE, "Copy saved") if anon else (OPTIONAL, "Optional")
        self.p_anon.setText("<b>Optional, and not an ICF requirement:</b> ICF needs the word-for-word transcript. "
                            "This saves a separate copy with names and contact details replaced, for a supervisor or "
                            "for training. Your transcript here is not changed. The copy is a file outside the "
                            "vault, so it is not encrypted.")
        self.anon_btn.setEnabled(usable)
        s5 = (DONE, f"{len(copies)} file{'s' if len(copies) != 1 else ''} saved") if copies else (TODO, "No files yet")
        self.p_share.setText("<b>Files for ICF or a mentor coach</b> gives you the recording and a word-for-word "
                             "Word transcript, with Coach and Client labels and timestamps, checked against ICF's "
                             "requirements. <b>Other formats</b> lets you choose. <b>Files you save leave the "
                             "encrypted vault:</b> anyone who can open that folder can read them, so keep them "
                             "somewhere safe and delete them when you no longer need them.")
        self.icf_btn.setEnabled(usable)
        self.exp_btn.setEnabled(usable)
        for w in self._copies_row:
            w.setVisible(bool(copies))
        if copies:
            import html
            folders = sorted({str(Path(c["path"]).parent) for c in copies})
            names = ", ".join(html.escape(Path(c["path"]).name) for c in copies[:4]) + (
                f" and {len(copies) - 4} more" if len(copies) > 4 else "")
            where = html.escape(folders[0]) if len(folders) == 1 else f"{len(folders)} folders"
            self.copies_lab.setText(f"<b>Saved outside the vault, not encrypted:</b> {names}, in {where}.")

        enabled = [True, usable, usable and foreign, usable, usable]
        for i, (state, status) in enumerate((s1, s2, s3, s4, s5)):
            self.steps.set_step(i, state, status, enabled[i])
        sid = m.get("id")
        if sid not in self._step_for_sid or not enabled[self._step_for_sid[sid]]:
            if not usable:
                first = 0
            elif not reviewed:
                first = 1
            elif foreign and (not has_en or stale):
                first = 2
            else:
                first = 4
            self._step_for_sid[sid] = first
        self.show_step(self._step_for_sid[sid])

        # banners
        show_spk = ready and bool(m.get("speaker_check_needed")) and has_lines
        self.b_speakers.setVisible(show_spk)
        if show_spk:
            sure = "fairly sure" if m.get("coach_confidence", 0) >= 0.5 else "not sure"
            self.b_speakers.set_text(f"The app worked out which voice is the coach, and is {sure}. "
                                     "Check the first few lines, then confirm.")
        src = m.get("source_files") or []
        self.b_original.setVisible(bool(src) and ready)
        if src:
            names = ", ".join(Path(p).name for p in src)
            self.b_original.set_text(f"The original file{'s are' if len(src) > 1 else ' is'} still on this "
                                     f"computer ({names}). The app has its own encrypted copy, so you can delete "
                                     "the original.")
        state = ""
        if st == "failed":
            state = m.get("error") or "Transcription did not finish."
        elif ready and not has_audio:
            state = "The recording was deleted on " + (m.get("audio_deleted_at", "")[:10] or "an earlier date") + \
                    ". The transcript is kept."
        self.b_state.set_text(state)
        self.b_state.setVisible(bool(state))
        self._stats()

    def show_step(self, i: int) -> None:
        self.steps.select(i)
        self.step_pages.setCurrentIndex(i)
        if self.meta.get("id"):
            self._step_for_sid[self.meta["id"]] = i

    def copies(self) -> list[dict]:
        """Files saved from this session that are still where they were saved: outside the vault."""
        return [c for c in (self.meta.get("exports") or []) if c.get("path") and Path(c["path"]).exists()]

    def _show_copies(self):
        copies = self.copies()
        if copies:
            from PySide6.QtCore import QUrl
            from PySide6.QtGui import QDesktopServices
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(Path(copies[-1]["path"]).parent)))

    def _stats(self):
        st = T.stats(self.segments, self.meta)
        if not st:
            self.talk.set_parts([])
            self.talk_text.setText("")
            return
        order = sorted(st, key=lambda k: (k != "Coach", k != "Client", k))
        self.talk.set_parts([(k, st[k]["share_words"]) for k in order])
        parts = [f"{k} {st[k]['share_words'] * 100:.0f}%" for k in order]
        self.talk_text.setText("Share of the words spoken: " + ", ".join(parts) + ".")

    def set_job(self, job) -> None:
        editable = (QAbstractItemView.DoubleClicked | QAbstractItemView.EditKeyPressed | QAbstractItemView.AnyKeyPressed)
        if job is None:
            self.job_box.hide()
            self.table.setEditTriggers(editable)
            return
        # No editing while the app is working on this session's transcript.
        if self.table.state() == QAbstractItemView.EditingState:
            self.table.closePersistentEditor(self.table.currentIndex())
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.job_box.show()
        from ..jobs import eta_text
        eta = eta_text(job)
        what = job.title if job.stage == job.title else f"{job.title}: {job.stage}"
        self.job_text.setText(what + (f"  ({job.progress * 100:.0f}%)" if job.progress else "") + (f"  ·  {eta}" if eta else ""))
        self.job_bar.setValue(int(job.progress * 1000))
        if job.kind in ("transcribe", "translate"):
            from ..power import on_battery
            note = ("Your computer may be slower until this finishes. You can keep working, though video calls may "
                    "stutter. Keep the app open: closing it stops the work.")
            if on_battery():
                note += " Your laptop is on battery: plug it in if you can, as this uses a lot of power."
            self.job_note.setText(note)
            self.job_note.show()
        else:
            self.job_note.hide()

    # ---------------------------------------------------------------- editing
    def _edited(self):
        self._dirty = True
        self._stats()
        self._save_timer.start()
        self.saved_lab.setText("Saving...")
        self.refresh_translate_flags()

    def refresh_translate_flags(self):
        has_en = any(s.get("translation") for s in self.segments)
        self.en_reviewed.setVisible(self.meta.get("language", "en") != "en" and has_en)
        if self.meta.get("language", "en") != "en" and has_en:
            stale = sum(1 for seg in self.segments if T.translation_stale(seg))
            self.steps.set_step(2, TODO if stale else DONE, f"{stale} line{'s' if stale != 1 else ''} changed"
                                if stale else ("Checked" if self.meta.get("translation", {}).get("reviewed") else "Done"))

    def save_now(self):
        """Save edits to the transcript on screen. Only ever writes the transcript that was loaded."""
        if self._save_timer.isActive():
            self._save_timer.stop()
        if self._dirty and self._sid and self.meta.get("id") == self._sid:
            self.store.save_transcript(self._sid, {"segments": self.segments, "language": self.meta.get("language")})
            self._dirty = False
            self.saved_lab.setText("All changes saved, encrypted")

    def save_meta(self):
        if self.meta:
            self.store.save_meta(self.meta)
            self.meta_changed.emit()

    def swap_speakers(self):
        sp = self.meta.get("speakers") or {}
        coach = [k for k, v in sp.items() if v == "Coach"]
        client = [k for k, v in sp.items() if v == "Client"]
        if coach and client:
            sp[coach[0]], sp[client[0]] = "Client", "Coach"
        elif len(sp) == 2:
            a, b = list(sp)
            sp[a], sp[b] = sp[b], sp[a]
        self.meta["speakers"] = sp
        self.meta["speaker_check_needed"] = False
        S.Store.log(self.meta, "Coach and Client labels swapped")
        self.save_meta()
        self.model.refresh()
        QTimer.singleShot(0, self.table.resizeRowsToContents)
        self.refresh()

    def _speakers_ok(self):
        self.meta["speaker_check_needed"] = False
        self.save_meta()
        self.refresh()

    def _keep_original(self):
        self.meta.pop("source_files", None)
        self.save_meta()
        self.refresh()

    def _reviewed(self, on):
        self.meta["reviewed"] = on
        self.meta["reviewed_at"] = S.now_iso() if on else ""
        S.Store.log(self.meta, "Transcript marked as checked" if on else "Transcript marked as not checked")
        self.save_meta()
        self.refresh()

    def _en_reviewed(self, on):
        tr = self.meta.setdefault("translation", {})
        tr["reviewed"], tr["reviewed_at"] = on, (S.now_iso() if on else "")
        S.Store.log(self.meta, "English translation marked as checked" if on else "English translation marked as not checked")
        self.save_meta()
        self.refresh()

    def _retranscribe(self):
        d = RetranscribeDialog(self.meta, self.models, self)
        if d.exec():
            self.retranscribe_requested.emit(d.values())

    def apply_translation(self, segments: list[dict]) -> None:
        self.model.set_show_english(True)
        self.model.refresh()
        self._layout_columns()
        self.refresh()

    def selected_row(self) -> int:
        idx = self.table.currentIndex()
        return idx.row() if idx.isValid() else -1

    def _context(self, pos):
        idx = self.table.indexAt(pos)
        if not idx.isValid():
            return
        row = idx.row()
        seg = self.segments[row]
        m = QMenu(self)
        m.addAction(theme.icon("play", theme.ACCENT, 16), "Play from here", lambda: self.play_from(row))
        sm = m.addMenu("Speaker")
        for sid, lab in (self.meta.get("speakers") or {}).items():
            a = sm.addAction(lab, lambda s=sid: self.model.setData(self.model.index(row, SPEAKER), s))
            a.setCheckable(True)
            a.setChecked(seg.get("speaker") == sid)
        m.addSeparator()
        ma = m.addAction("Join with the line above", lambda: self._merge(row))
        ma.setEnabled(row > 0)
        m.addAction("Add an empty line below", lambda: self._insert(row))
        m.addAction("Delete this line", lambda: self._delete(row))
        if self.meta.get("language", "en") != "en" and self.meta.get("status") == "ready":
            m.addSeparator()
            m.addAction(theme.icon("translate", theme.INK, 16), "Translate this line again",
                        lambda: self.translate_requested.emit([seg["id"]]))
        m.exec(self.table.viewport().mapToGlobal(pos))

    def _merge(self, row):
        T.merge_with_previous(self.segments, row)
        self.model.refresh()
        self._edited()
        QTimer.singleShot(0, self.table.resizeRowsToContents)

    def _insert(self, row):
        sp = self.segments[row].get("speaker", "S1")
        T.insert_after(self.segments, row, sp)
        self.model.refresh()
        self._edited()
        QTimer.singleShot(0, lambda: self.table.edit(self.model.index(row + 1, TEXT)))

    def _delete(self, row):
        del self.segments[row]
        T.renumber(self.segments)
        self.model.refresh()
        self._edited()

    def _double(self, idx):
        if idx.column() == TIME:
            self.play_from(idx.row())

    # ---------------------------------------------------------------- playback
    def play_from(self, row: int):
        if 0 <= row < len(self.segments):
            self.play_at(max(0.0, self.segments[row].get("start", 0) - 0.3))

    def play_at(self, seconds: float):
        self.follow_btn.setChecked(True)
        err = self.player.play(seconds)
        if err:
            self.b_state.set_text(err)
            self.b_state.show()

    def toggle_play(self):
        if not self.player.playing:
            self.follow_btn.setChecked(True)
        err = self.player.toggle()
        if err:
            self.b_state.set_text(err)
            self.b_state.show()

    def _position(self, t: float):
        d = self.player.duration
        self.time_lab.setText(f"{T.format_ts(t)} / {T.format_ts(d)}")
        if d and not self.slider.isSliderDown():
            self.slider.setValue(int(1000 * t / d))
        if self.player.playing:
            row = self.model.set_current_time(t)
            if row >= 0 and self.follow_btn.isChecked() and self.table.state() != QAbstractItemView.EditingState:
                self._follow(row)

    def _follow(self, row: int):
        """Keep the word being played in view, about a third of the way down, so what comes next is visible."""
        idx = self.model.index(row, TEXT)
        rect = self.table.visualRect(idx)
        vp = self.table.viewport().height()
        if vp <= 0:
            return
        top, height = rect.top(), max(18, min(rect.height(), 40))
        word = self.model.current_word
        if word:
            line = self.text_delegate.word_line(self.table, idx, word)
            if line:
                top, height = rect.top() + line[0], line[1]
        if top < vp * 0.12 or top + height > vp * 0.8:
            sb = self.table.verticalScrollBar()
            self._auto_scroll = True
            try:
                sb.setValue(sb.value() + int(top - vp * 0.3))
            finally:
                self._auto_scroll = False

    def _user_scrolled(self, _action):
        if not self._auto_scroll and self.player.playing and self.follow_btn.isChecked():
            self.follow_btn.setChecked(False)      # the coach is looking elsewhere; press play or Follow to resume

    def eventFilter(self, obj, ev):
        # Ctrl+click on a word plays the recording from that word.
        if (obj is self.table.viewport() and ev.type() == QEvent.MouseButtonRelease and ev.button() == Qt.LeftButton
                and ev.modifiers() & Qt.ControlModifier):
            idx = self.table.indexAt(ev.position().toPoint())
            if idx.isValid() and idx.column() == TEXT:
                rect = self.table.visualRect(idx)
                pos = self.text_delegate.char_at(self.table, idx, ev.position() - rect.topLeft().toPointF())
                t = self.model.time_of_char(idx.row(), pos) if pos >= 0 else None
                if t is not None:
                    self.play_at(max(0.0, t - 0.15))
                    return True
        return super().eventFilter(obj, ev)

    def _play_state(self, playing: bool):
        self.play_btn.setIcon(theme.icon("pause" if playing else "play", theme.ACCENT, 22))

    # ---------------------------------------------------------------- find
    def _find_changed(self, text):
        self.model.find_text = text.strip()
        self.model.refresh()
        QTimer.singleShot(0, self.table.resizeRowsToContents)

    def _find_next(self):
        q = self.find.text().strip().casefold()
        if not q or not self.segments:
            return
        start = self.selected_row() + 1
        n = len(self.segments)
        for k in range(n):
            i = (start + k) % n
            s = self.segments[i]
            if q in (s.get("text", "") + " " + (s.get("translation") or "")).casefold():
                self.table.selectRow(i)
                self.table.scrollTo(self.model.index(i, TEXT), QAbstractItemView.PositionAtCenter)
                return
