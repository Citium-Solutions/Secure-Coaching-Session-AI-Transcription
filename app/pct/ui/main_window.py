"""The main window: the list of sessions on the left, the open session on the right."""

from __future__ import annotations

import logging
import time
from pathlib import Path

from PySide6.QtCore import QEvent, QObject, QSize, Qt, QTimer, QUrl, Signal
from PySide6.QtGui import QDesktopServices, QKeySequence
from PySide6.QtWidgets import (QApplication, QHBoxLayout, QLabel, QLineEdit, QListWidget, QListWidgetItem,
                               QMainWindow, QMenu, QProgressDialog, QSizePolicy, QStackedWidget, QStatusBar,
                               QVBoxLayout, QWidget)

from .. import (APP_NAME, PRERELEASE, __version__, anonymise, audio, export, languages, machine, offline, paths,
               power, store as S, transcript as T, version_label)
from ..engine import Cancelled, EngineError, Models, Transcriber, Translator
from ..jobs import Job, JobRunner, eta_text
from ..vault import Vault, shred
from . import theme
from .common import Banner, Card, CheckRow, ask, button, label, scroll_area, tell
from .dialogs import (AboutDialog, AnonymiseDialog, ConsentDialog, ExportDialog, IcfDialog, NameDialog, PrivacyDialog,
                      SettingsDialog, SpeakersDialog, open_model_manager)
from .new_session import NewSessionDialog
from .session_view import SessionView
from .updates import UpdateBar, UpdateCheck, update_text
from .vault_dialogs import UnlockDialog

log = logging.getLogger("pct.ui")
SR = 16000

STATUS_TEXT = {"queued": "Waiting to start", "transcribing": "Transcribing", "failed": "Did not finish"}


class ActivityFilter(QObject):
    activity = Signal()

    def eventFilter(self, obj, ev):
        if ev.type() in (QEvent.KeyPress, QEvent.MouseButtonPress, QEvent.Wheel):
            self.activity.emit()
        return False


class SessionItem(QWidget):
    def __init__(self, meta: dict):
        super().__init__()
        lay = QVBoxLayout(self)
        lay.setContentsMargins(10, 8, 10, 8)
        lay.setSpacing(1)
        t = QLabel(meta.get("label") or "Session")
        t.setStyleSheet("font-weight: 600;")
        lay.addWidget(t)
        if (meta.get("tag") or "").strip():
            tag = QLabel(meta["tag"].strip())
            tag.setStyleSheet(f"color: {theme.ACCENT}; background: {theme.ACCENT_SOFT}; border-radius: 8px; "
                              "padding: 1px 8px; font-size: 9pt; font-weight: 600;")
            tag.setSizePolicy(QSizePolicy.Maximum, QSizePolicy.Fixed)
            lay.addWidget(tag)
        d = meta.get("session_date", "")
        try:
            d = time.strftime("%d %b %Y", time.strptime(d, "%Y-%m-%d"))
        except ValueError:
            pass
        sub = QLabel(f"{d}  ·  {T.format_ts(meta.get('duration', 0))[0:8]}  ·  {languages.english_name(meta.get('language', 'en'))}")
        sub.setObjectName("Small")
        lay.addWidget(sub)
        self.state = QLabel(self.state_text(meta))
        self.state.setObjectName("Small")
        colour = {"ready": theme.GOOD if meta.get("reviewed") else theme.MUTED, "failed": theme.BAD}.get(meta.get("status"), theme.ACCENT)
        self.state.setStyleSheet(f"color: {colour};")
        lay.addWidget(self.state)

    @staticmethod
    def state_text(meta: dict, job=None) -> str:
        st = meta.get("status")
        if job is not None:
            return f"{job.stage} {job.progress * 100:.0f}%"
        if st == "ready":
            bits = ["Checked" if meta.get("reviewed") else "Not checked yet"]
            if meta.get("audio_deleted_at"):
                bits.append("recording deleted")
            return ", ".join(bits)
        return STATUS_TEXT.get(st, st or "")


class HomePage(QWidget):
    new_requested = Signal()
    explain_requested = Signal(str)
    news_closed = Signal()

    def __init__(self, models: Models, show_news: bool = False):
        super().__init__()
        self.setObjectName("Page")
        lay = QVBoxLayout(self)
        lay.setContentsMargins(48, 40, 48, 30)
        lay.setSpacing(14)
        lay.addWidget(label("Your coaching sessions, transcribed privately", "H1"))
        lay.addWidget(label("Add a recording to get a transcript with Coach and Client labels and timestamps. "
                            "Check it while you listen, then save it as a Word document, ready for ICF or "
                            "your mentor coach.", "Muted"))
        b = button("Add a recording", primary=True, icon="plus")
        b.setMinimumHeight(38)
        b.clicked.connect(self.new_requested.emit)
        lay.addWidget(b, 0, Qt.AlignLeft)
        lay.addSpacing(10)
        read = button("Read them")
        self.news = Banner(f"New in version {__version__}: plain-English explanations of what 'offline' and "
                           "'encrypted' mean here, and exactly which ICF guidance and laws the app is based on.",
                           "info", [read], closable=True)
        read.clicked.connect(lambda: (self.news.hide(), self.explain_requested.emit("offline"), self.news_closed.emit()))
        self.news.closed.connect(self.news_closed.emit)
        self.news.setVisible(show_news)
        lay.addWidget(self.news)
        self.status = Card(soft=True, spacing=4)
        lay.addWidget(self.status)
        tips = Card(soft=False, spacing=6)
        tips.lay.addWidget(label("Good to know", "H2"))
        for t in ["Choose the language spoken when you add a recording. It makes transcripts more accurate.",
                  "Automatic transcripts always need some correcting. As the recording plays, the word being spoken "
                  "is highlighted and the page follows along. Double-click words to change them.",
                  "For sessions in other languages, Translate to English makes an English version line by line, "
                  "for ICF or a mentor coach who needs one.",
                  "Zoom can save a separate audio file for each person (in Zoom's recording settings). Adding the "
                  "coach and client files separately gives the most reliable speaker labels.",
                  "While a transcript is being made, the computer is slower than usual. The app shows how long is "
                  "left; keep it open until it finishes."]:
            tips.lay.addWidget(label(t, "Muted"))
        lay.addWidget(tips)
        lay.addStretch(1)
        self.models = models
        self.refresh()

    def refresh(self):
        lay = self.status.lay
        while lay.count():
            it = lay.takeAt(0)
            if it.widget():
                it.widget().hide()
                it.widget().deleteLater()
        lay.addWidget(label("Privacy", "H2"))
        ok = offline.is_enabled()
        lay.addWidget(CheckRow("ok" if ok else "fail", "Offline: the transcriber is blocked from the internet." if ok
                               else "The network lock is not active. Restart the app."))
        lay.addWidget(CheckRow("ok", "Encrypted: sessions are locked with your passphrase."))
        n = len(self.models.asr_keys())
        lay.addWidget(CheckRow("ok" if n else "fail", "Speech recognition runs on this computer, and the AI does not "
                               "learn from your sessions." if n
                               else "No speech model installed yet. Run Setup again, or open Tools > Speech models."))
        more = button("How the app protects your sessions...", obj="Flat")
        more.clicked.connect(lambda: self.explain_requested.emit("offline"))
        lay.addWidget(more, 0, Qt.AlignLeft)


class MainWindow(QMainWindow):
    def __init__(self, vault: Vault, settings: dict, models: Models | None = None):
        super().__init__()
        self.vault, self.settings = vault, settings
        self.store = S.Store(vault)
        self.models = models or Models()
        self.transcriber = Transcriber(self.models, int(settings.get("cpu_threads", 0)))
        self.translator = Translator(self.models, int(settings.get("cpu_threads", 0)), self.transcriber)
        self.runner = JobRunner(self)
        self.sessions: list[dict] = []
        self.current_id: str | None = None
        self.last_activity = time.monotonic()
        self.setWindowTitle(APP_NAME)
        self.setWindowIcon(theme.app_icon())
        self.resize(1280, 820)
        self.setMinimumSize(1040, 680)
        self._build()
        self.runner.progress.connect(self._job_progress)
        self.runner.finished.connect(self._job_done)
        self.runner.failed.connect(self._job_failed)
        self.runner.started.connect(self._job_started)
        self.runner.idle.connect(self._jobs_idle)
        self.activity = ActivityFilter(self)
        self.activity.activity.connect(self._touch)
        QApplication.instance().installEventFilter(self.activity)
        self.lock_timer = QTimer(self)
        self.lock_timer.setInterval(20_000)
        self.lock_timer.timeout.connect(self._maybe_lock)
        self.lock_timer.start()

    # ---------------------------------------------------------------- layout
    def _build(self):
        root = QWidget()
        h = QHBoxLayout(root)
        h.setContentsMargins(0, 0, 0, 0)
        h.setSpacing(0)
        side = QWidget()
        side.setObjectName("Sidebar")
        side.setFixedWidth(292)
        sl = QVBoxLayout(side)
        sl.setContentsMargins(16, 18, 16, 12)
        sl.setSpacing(10)
        brand = QHBoxLayout()
        ic = QLabel()
        ic.setPixmap(theme.app_icon().pixmap(34, 34))
        brand.addWidget(ic)
        bt = QVBoxLayout()
        bt.setSpacing(0)
        t = QLabel("Secure Coaching Session\nAI Transcription")
        t.setObjectName("AppTitle")
        s = QLabel("Offline  ·  Encrypted" + ("  ·  Alpha" if PRERELEASE else ""))
        if PRERELEASE:
            s.setToolTip(f"Version {version_label()}: a test version. Keep your original recordings until you "
                         "have checked each transcript.")
        s.setObjectName("AppSub")
        bt.addWidget(t)
        bt.addWidget(s)
        brand.addLayout(bt, 1)
        sl.addLayout(brand)
        sl.addSpacing(4)
        self.new_btn = button("Add a recording", primary=True, icon="plus")
        self.new_btn.setMinimumHeight(36)
        sl.addWidget(self.new_btn)
        self.search = QLineEdit()
        self.search.setPlaceholderText("Search sessions")
        self.search.setClearButtonEnabled(True)
        self.search.addAction(theme.icon("search", theme.MUTED, 16), QLineEdit.LeadingPosition)
        sl.addWidget(self.search)
        self.list = QListWidget()
        self.list.setObjectName("SessionList")
        self.list.setVerticalScrollMode(QListWidget.ScrollPerPixel)
        self.list.setContextMenuPolicy(Qt.CustomContextMenu)
        self.list.customContextMenuRequested.connect(self._list_menu)
        sl.addWidget(self.list, 1)
        self.empty_note = label("No sessions yet.", "Small")
        sl.addWidget(self.empty_note)
        # Settings, Privacy, Help and About are in the menus at the top; Lock stays at hand here too.
        lock = button("Lock", icon="lock", obj="Flat", tip="Lock the app now (Ctrl+L). Your passphrase opens it again.")
        lock.clicked.connect(lambda: self.lock())
        sl.addWidget(lock, 0, Qt.AlignLeft)
        h.addWidget(side)

        self.stack = QStackedWidget()
        self.home = HomePage(self.models, show_news=not self.settings.get("explainer_seen"))
        self.home.explain_requested.connect(self.open_explain)
        self.home.news_closed.connect(self._news_seen)
        self.view = SessionView(self.store, self.models)
        self.stack.addWidget(self.home)
        self.stack.addWidget(self.view)
        right = QWidget()
        rl = QVBoxLayout(right)
        rl.setContentsMargins(0, 0, 0, 0)
        rl.setSpacing(0)
        # A newer version: a notice across the top, whichever page is open.
        self.update_box = QWidget()
        ul = QVBoxLayout(self.update_box)
        ul.setContentsMargins(26, 14, 26, 0)
        self.update_bar = UpdateBar()
        self.update_bar.download.connect(self.open_download_page)
        self.update_bar.dismissed.connect(self.update_box.hide)
        ul.addWidget(self.update_bar)
        self.update_box.hide()
        rl.addWidget(self.update_box)
        rl.addWidget(scroll_area(self.stack, horizontal=True), 1)   # scrolls only on a short screen
        h.addWidget(right, 1)
        self.setCentralWidget(root)
        self._update_check = None
        self._update_manual = False
        self._update_wait = None
        self._build_menus()

        sb = QStatusBar()
        self.net_label = QLabel()
        sb.addWidget(self.net_label)
        self.job_label = QLabel("")
        sb.addPermanentWidget(self.job_label)
        self.setStatusBar(sb)
        self._status()

        self.new_btn.clicked.connect(self.new_session)
        self.home.new_requested.connect(self.new_session)
        self.search.textChanged.connect(self._fill_list)
        self.list.currentItemChanged.connect(self._select)
        self.list.itemClicked.connect(self._clicked)
        v = self.view
        v.export_requested.connect(self.export)
        v.icf_requested.connect(self.icf_files)
        v.rename_requested.connect(self.rename_session)
        v.delete_copies_requested.connect(self.delete_copies)
        v.translate_requested.connect(self.translate)
        v.retranscribe_requested.connect(self.retranscribe)
        v.delete_audio_requested.connect(self.delete_audio)
        v.delete_session_requested.connect(self.delete_session)
        v.cancel_requested.connect(self.cancel_job)
        v.consent_requested.connect(self.edit_consent)
        v.speakers_requested.connect(self.edit_speakers)
        v.delete_original_requested.connect(self.delete_original)
        v.meta_changed.connect(self._meta_changed)

    def _build_menus(self):
        """A classic menu bar: File, Session, Tools and Help."""
        mb = self.menuBar()
        m = mb.addMenu("&File")
        a = m.addAction("&Add a recording...", lambda: self.new_session())
        a.setShortcut(QKeySequence("Ctrl+N"))
        m.addSeparator()
        a = m.addAction("&Lock", lambda: self.lock())
        a.setShortcut(QKeySequence("Ctrl+L"))
        m.addSeparator()
        m.addAction("E&xit", self.close)

        self.session_menu = mb.addMenu("&Session")
        self.session_menu.aboutToShow.connect(self._fill_session_menu)
        self._fill_session_menu()

        m = mb.addMenu("&Tools")
        a = m.addAction("&Settings...", self.open_settings)
        a.setShortcut(QKeySequence("Ctrl+,"))
        m.addAction("Speech &models...", open_model_manager)
        m.addAction("&Privacy check...", self.open_privacy)

        m = mb.addMenu("&Help")
        a = m.addAction("&Guide", self.open_guide)
        a.setShortcut(QKeySequence("F1"))
        m.addAction("&How the app protects your sessions...", lambda: self.open_explain("offline"))
        m.addAction("&ICF and the law...", lambda: self.open_explain("sources"))
        m.addSeparator()
        m.addAction("Check for &updates...", lambda: self.check_for_updates())
        m.addSeparator()
        m.addAction(f"&About {APP_NAME}", lambda: AboutDialog(self).exec())

    def _fill_session_menu(self):
        """The open session's commands, enabled as they are on its page."""
        m = self.session_menu
        m.clear()
        v = self.view
        is_open = self.current_id is not None and self.stack.currentWidget() is v

        def add(text, fn, enabled=True):
            a = m.addAction(text)
            a.triggered.connect(lambda _checked=False, f=fn: f())
            a.setEnabled(bool(is_open and enabled))

        add("&Name and label...", self.rename_session)
        add("Name the &speakers...", v.speakers_requested.emit, v.act_speakers.isEnabled())
        add("&Consent record...", v.consent_requested.emit, v.act_consent.isEnabled())
        add("Transcribe &again...", v._retranscribe, v.act_again.isEnabled())
        m.addSeparator()
        if not is_open or not v.tr_btn.isHidden():
            add("&Translate to English" if not is_open else v.tr_btn.text(), v.tr_btn.click, v.tr_btn.isEnabled())
        add("Make an &anonymised copy...", v.anon_btn.click, v.anon_btn.isEnabled())
        add("&Files for ICF or a mentor coach...", v.icf_btn.click, v.icf_btn.isEnabled())
        add("&Other formats...", v.exp_btn.click, v.exp_btn.isEnabled())
        m.addSeparator()
        add("Delete the &recording, keep the transcript...", v.delete_audio_requested.emit,
            v.act_del_audio.isEnabled())
        add("&Delete this session...", v.delete_session_requested.emit, v.act_del.isEnabled())

    # ---------------------------------------------------------------- updates
    def check_for_updates(self, automatic: bool = False):
        """Ask the separate update-check program whether a newer version is out. When the app starts, only a
        newer version is mentioned; when the coach asks, every answer is."""
        if not automatic:
            self._update_manual = True
            self._update_wait = QProgressDialog("Asking GitHub whether a newer version is out...", "Cancel", 0, 0, self)
            self._update_wait.setWindowTitle("Check for updates")
            self._update_wait.setWindowModality(Qt.WindowModal)
            self._update_wait.setMinimumDuration(0)
            self._update_wait.canceled.connect(self._update_cancelled)
            self._update_wait.show()
        if self._update_check is not None:
            return                                  # already asking: the answer comes to this request too
        self._update_check = UpdateCheck(self)
        self._update_check.result.connect(self._update_answer)
        self._update_check.start()

    def _update_cancelled(self):
        self._update_manual = False
        self._update_wait = None

    def _update_answer(self, result: dict):
        check, self._update_check = self._update_check, None
        if check is not None:
            check.deleteLater()
        manual, self._update_manual = self._update_manual, False
        if self._update_wait is not None:
            self._update_wait.canceled.disconnect(self._update_cancelled)
            self._update_wait.close()
            self._update_wait = None
        status = result.get("status")
        if status == "update":
            self.update_bar.show_update(result)
            self.update_box.show()
            if manual and ask(self, "Check for updates", update_text(result) + "\n\nTo update, download Setup from "
                              "the download page, close this app, then run Setup and choose Update.",
                              "Open the download page", "Later"):
                self.open_download_page(result["url"])
        elif not manual:
            log.info("Update check: %s", status)
        elif status == "current":
            tell(self, "Check for updates", f"You have the latest version, {version_label()}.")
        else:
            tell(self, "Check for updates", "Couldn't check for updates. Check that this computer is online, then "
                 "try again.", "warn", result.get("error"))

    def open_download_page(self, url: str):
        QDesktopServices.openUrl(QUrl(url))
        self.statusBar().showMessage("The download page is open in your browser. Download Setup, close this app, "
                                     "then run Setup and choose Update.", 20000)

    def open_guide(self):
        guide = paths.install_dir() / "Guide.pdf"
        if guide.exists():
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(guide)))
        else:
            tell(self, "Guide", "The guide (Guide.pdf) isn't in the app's folder. Run Setup again to put it back.")

    def _status(self):
        if offline.is_enabled():
            self.net_label.setText("  Offline: network blocked  ·  Vault unlocked")
            self.net_label.setStyleSheet(f"color: {theme.GOOD};")
        else:
            self.net_label.setText("  Network lock not active")
            self.net_label.setStyleSheet(f"color: {theme.BAD};")

    # ---------------------------------------------------------------- sessions list
    def start(self):
        removed = self.store.purge_expired(self.settings)
        self.reload()
        if removed["recordings"] or removed["sessions"]:
            bits = []
            if removed["recordings"]:
                bits.append(f"{removed['recordings']} recording{'s' if removed['recordings'] > 1 else ''}")
            if removed["sessions"]:
                bits.append(f"{removed['sessions']} session{'s' if removed['sessions'] > 1 else ''}")
            self.statusBar().showMessage("Deleted under your retention settings: " + " and ".join(bits) + ".", 15000)
        # Sessions that were interrupted (app closed while transcribing) can be run again.
        for m in self.sessions:
            if m.get("status") in ("queued", "transcribing"):
                m["status"], m["error"] = "failed", "The app closed before this finished. Use Transcribe again in the ... menu."
                self.store.save_meta(m)
        self._fill_list()

    def reload(self):
        self.sessions = self.store.list_sessions()
        self._fill_list()

    def _fill_list(self, *_):
        q = self.search.text().strip().casefold()
        cur = self.current_id
        self.list.blockSignals(True)
        self.list.clear()
        for m in self.sessions:
            if q and q not in (m.get("label", "") + " " + m.get("tag", "") + " " + m.get("session_date", "")).casefold():
                continue
            it = QListWidgetItem()
            it.setData(Qt.UserRole, m["id"])
            w = SessionItem(m)
            job = self.runner.pending_for(m["id"])
            if job is not None:
                w.state.setText(SessionItem.state_text(m, job))
            it.setSizeHint(QSize(240, w.sizeHint().height() + 2))
            self.list.addItem(it)
            self.list.setItemWidget(it, w)
            if m["id"] == cur:
                self.list.setCurrentItem(it)
        self.list.blockSignals(False)
        self.empty_note.setVisible(not self.sessions)

    def _meta_for(self, sid) -> dict | None:
        return next((m for m in self.sessions if m["id"] == sid), None)

    def _select(self, item, _prev=None):
        if item is None:
            return
        self.open_session(item.data(Qt.UserRole))

    def _clicked(self, item):
        """A click always opens the session, even if it is already the highlighted one in the list."""
        if item is None:
            return
        sid = item.data(Qt.UserRole)
        if sid != self.current_id or self.stack.currentWidget() is not self.view:
            self.open_session(sid)

    def open_session(self, sid: str):
        meta = self._meta_for(sid)
        if meta is None:
            return
        self.current_id = sid
        QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            tr = self.store.load_transcript(sid) if meta.get("status") == "ready" else None
            pcm = None
            if meta.get("status") == "ready" and self.store.has_audio(meta):
                pcm = self.store.read_mix(meta)
        finally:
            QApplication.restoreOverrideCursor()
        self.view.load(meta, tr, pcm)
        self.view.set_job(self.runner.pending_for(sid))
        self.stack.setCurrentWidget(self.view)

    def _meta_changed(self):
        self._fill_list()

    def _refresh_item(self, sid):
        for i in range(self.list.count()):
            it = self.list.item(i)
            if it.data(Qt.UserRole) == sid:
                w = self.list.itemWidget(it)
                m = self._meta_for(sid)
                if w and m:
                    w.state.setText(SessionItem.state_text(m, self.runner.pending_for(sid)))

    # ---------------------------------------------------------------- new session
    def new_session(self):
        if not self.models.asr_keys():
            tell(self, "No speech model", "No speech model is installed yet. Run Setup again, or open "
                 "Tools > Speech models.", "warn")
            return
        d = NewSessionDialog(self.settings, self.models, self)
        if not d.exec() or not d.result_data:
            return
        r = d.result_data
        if r["language"] != languages.AUTO:
            paths.remember_language(self.settings, r["language"])
            paths.save_settings(self.settings)
        meta = S.new_meta(label=r["label"], session_date=r["session_date"], language=r["language"],
                          quality=r["quality"], num_speakers=r["num_speakers"], mode=r["mode"],
                          consent=r["consent"], duration=r["duration"], status="queued",
                          tracks=[{"name": n} for n, _ in r["files"]],
                          source_files=[p for _, p in r["files"]])
        self.store.create(meta)
        S.Store.log(meta, "Consent recorded: " + ", ".join(r["consent"]["purposes"]))
        self.store.save_meta(meta)
        self.sessions.insert(0, meta)
        self.current_id = meta["id"]
        self._fill_list()
        self._run_transcription(meta, files=r["files"])
        self.open_session(meta["id"])

    def _run_transcription(self, meta: dict, files=None, redo: dict | None = None):
        store, tx, trl = self.store, self.transcriber, self.translator
        sid = meta["id"]
        language = (redo or meta)["language"]
        quality = (redo or meta)["quality"]
        speakers = int((redo or meta).get("num_speakers", 2))

        def work(job: Job):
            trl.release()            # one large model in memory at a time
            try:
                return transcribe(job)
            finally:
                tx.release()

        def transcribe(job: Job):
            tracks = []
            if files:
                for i, (name, path) in enumerate(files):
                    pcm = audio.decode(path, progress=lambda f, i=i: job.report(0.08 * (i + f) / len(files), "Reading the recording"),
                                       cancel=job.cancel)
                    store.write_audio(sid, name, pcm)
                    tracks.append((name, pcm))
            else:
                job.report(0.02, "Opening the recording")
                tracks = [(t["name"], store.read_audio(sid, t["name"])) for t in meta["tracks"]]
            duration = max(len(p) for _, p in tracks) / SR
            res = tx.transcribe(tracks, language=language, quality=quality, num_speakers=speakers,
                                progress=lambda f, st: job.report(0.08 + 0.92 * f, st), cancel=job.cancel)
            res["duration"] = duration
            store.save_transcript(sid, {"segments": res["segments"], "language": res["language"]})
            return res

        meta["status"], meta["error"] = "queued", ""
        if redo:
            meta.update(language=language, quality=quality, num_speakers=speakers)
        store.save_meta(meta)
        job = Job("transcribe", sid, "Transcribing", work)
        try:
            key = self.models.asr_for(quality, language)
            job.estimate = machine.estimate_job_minutes(key, float(meta.get("duration") or 0),
                                                        english=(language == "en"), settings=self.settings)
        except Exception:
            job.estimate = None
        self.runner.submit(job)

    def retranscribe(self, values: dict):
        meta = self._meta_for(self.current_id)
        if meta is None:
            return
        self.view.player.stop()
        self.view.save_now()
        S.Store.log(meta, "Transcribed again")
        self._run_transcription(meta, redo=values)
        self.open_session(meta["id"])

    # ---------------------------------------------------------------- jobs
    def _job_started(self, job):
        if job.kind in ("transcribe", "translate"):
            power.set_busy(True)     # keep the computer awake, and let other programs go first
            if power.on_battery():
                self.statusBar().showMessage("Your laptop is on battery. Transcribing uses a lot of power: plug it "
                                             "in if you can.", 20000)
        self._job_progress(job, 0.0, job.stage)

    def _jobs_idle(self):
        power.set_busy(False)
        self._maybe_lock()

    def _job_progress(self, job, frac, stage):
        meta = self._meta_for(job.session_id) if job.session_id else None
        if meta is not None and job.kind == "transcribe" and meta.get("status") != "transcribing":
            meta["status"] = "transcribing"
        self._refresh_item(job.session_id)
        if job.session_id == self.current_id:
            self.view.set_job(job)
        eta = eta_text(job)
        what = job.title if stage == job.title else f"{job.title}: {stage}"
        self.job_label.setText(f"{what} {frac * 100:.0f}%" + (f"  ·  {eta}" if eta else "") + "  ")

    def _job_done(self, job, result):
        self.job_label.setText("")
        meta = self._meta_for(job.session_id) if job.session_id else None
        if job.kind == "transcribe" and meta is not None:
            meta.update(status="ready", error="", language=result["language"], model=result["model"],
                        speakers=result["speakers"], coach_confidence=result["coach_confidence"],
                        duration=result["duration"], reviewed=False, reviewed_at="",
                        translation={"status": "none", "model": "", "reviewed": False, "reviewed_at": ""},
                        speaker_check_needed=(meta.get("mode") == "single"))
            S.Store.log(meta, f"Transcribed with {result['model']} in {result['seconds']:.0f} seconds")
            self.store.save_meta(meta)
            machine.learn(self.settings, result["model"], result["seconds"], result["duration"])
            paths.save_settings(self.settings)
            self._fill_list()
            if job.session_id == self.current_id:
                self.open_session(job.session_id)
            QApplication.alert(self)
        elif job.kind == "translate" and meta is not None:
            meta["translation"] = {"status": "done", "model": result, "reviewed": False, "reviewed_at": ""}
            S.Store.log(meta, f"Translated to English with {result}")
            self.store.save_meta(meta)
            if job.session_id == self.current_id:
                self.view.meta = meta
                self.view.apply_translation(self.view.segments)
                self.view.set_job(None)
        elif job.kind == "export":
            folder, names, kind = result
            self.statusBar().showMessage(f"Saved {len(names)} file{'s' if len(names) > 1 else ''} to {folder}", 12000)
            if meta is not None:
                S.Store.log(meta, "Copy saved outside the vault: " + ", ".join(names))
                # Remember what left the vault, so the coach can find and delete it later (step 5).
                saved = [str(Path(folder) / n) for n in names]
                meta["exports"] = [e for e in (meta.get("exports") or []) if e.get("path") not in saved] + [
                    {"path": p, "kind": kind, "at": S.now_iso()} for p in saved]
                self.store.save_meta(meta)
            if ask(self, "Saved outside the vault", f"Saved to {folder}:\n\n" + "\n".join(names) + "\n\nThese "
                   "files are not encrypted: anyone who can open that folder can read them. Delete them when you no "
                   "longer need them; the Share files step lists them for you.", "Open the folder", "Close"):
                QDesktopServices.openUrl(QUrl.fromLocalFile(folder))
        if job.session_id == self.current_id:
            self.view.set_job(None)
            self.view.refresh()

    def _job_failed(self, job, error, trace):
        self.job_label.setText("")
        meta = self._meta_for(job.session_id) if job.session_id else None
        cancelled = isinstance(error, (Cancelled, InterruptedError))
        if job.kind == "transcribe" and meta is not None:
            if not self.store.has_audio(meta):
                self.store.delete_session(meta["id"])
                self.sessions = [m for m in self.sessions if m["id"] != meta["id"]]
                if self.current_id == meta["id"]:
                    self.current_id = None
                    self.view.unload()
                    self.stack.setCurrentWidget(self.home)
                self._fill_list()
                if not cancelled:
                    tell(self, "Could not add the recording", str(error) if isinstance(error, (audio.AudioError, EngineError))
                         else "The recording could not be read.", "warn", None if isinstance(error, (audio.AudioError, EngineError)) else trace)
                return
            meta["status"] = "failed"
            meta["error"] = ("Stopped before it finished. Use Transcribe again in the ... menu to start again."
                             if cancelled else f"Transcription did not finish: {error}")
            self.store.save_meta(meta)
            self._fill_list()
        elif not cancelled:
            msg = str(error) if isinstance(error, (EngineError, audio.AudioError, OSError)) else "Something went wrong."
            tell(self, "That did not work", msg, "warn", None if isinstance(error, (EngineError, audio.AudioError)) else trace)
        if job.session_id == self.current_id:
            self.view.set_job(None)
            if meta is not None:
                self.view.meta = meta
            self.view.refresh()

    def cancel_job(self):
        job = self.runner.pending_for(self.current_id) if self.current_id else None
        if job and ask(self, "Stop", "Stop this now? You can start it again later.", "Stop"):
            self.runner.cancel(job)

    # ---------------------------------------------------------------- translation
    def translate(self, only):
        meta = self._meta_for(self.current_id)
        if meta is None:
            return
        lang = meta.get("language", "en")
        option = self.translator.available(lang)
        if option is None:
            tell(self, "Translation model needed", f"To translate {languages.english_name(lang)} into English, add "
                 "the English translation model: Tools > Speech models. It downloads once; "
                 "translation itself runs on this computer.", "info")
            return
        if only is None and any(s.get("translation") for s in self.view.segments):
            if not ask(self, "Translate again", "Translate every line again? Corrections you made to the English "
                       "will be replaced.", "Translate again"):
                return
        self.view.save_now()
        segments = self.view.segments
        sid = meta["id"]
        need_pcm = self.models.entry(option).get("kind") != "mt"
        store, tr = self.store, self.translator

        tx = self.transcriber

        def work(job: Job):
            tx.release()             # one large model in memory at a time
            try:
                pcm = store.read_mix(meta) if need_pcm else None
                job.report(0.01, "Translating")
                method = tr.translate_segments(segments, lang, pcm=pcm, only=only,
                                               progress=lambda f: job.report(f, "Translating"), cancel=job.cancel)
                store.save_transcript(sid, {"segments": segments, "language": lang})
                return method
            finally:
                tr.release()
                tx.release()
        self.runner.submit(Job("translate", sid, "English translation", work))

    # ---------------------------------------------------------------- export
    def export(self, anonymised: bool):
        meta = self._meta_for(self.current_id)
        if meta is None:
            return
        self.view.save_now()
        segments = self.view.segments
        if anonymised:
            a = AnonymiseDialog(segments, self)
            if not a.exec():
                return
            segments, _ = anonymise.apply_to_segments(segments, a.rules, a.patterns)
        d = ExportDialog(meta, segments, self.settings, self.store.has_audio(meta), anonymised, self)
        if not d.exec() or not d.spec:
            return
        paths.save_settings(self.settings)
        self._run_export(meta, segments, d.spec, "anonymised" if anonymised else "copy")

    def icf_files(self):
        meta = self._meta_for(self.current_id)
        if meta is None:
            return
        self.view.save_now()
        d = IcfDialog(meta, self.view.segments, self.settings, self.store.has_audio(meta), self)
        if not d.exec() or not d.spec:
            return
        paths.save_settings(self.settings)
        self._run_export(meta, self.view.segments, d.spec, "icf")

    def _run_export(self, meta, segments, spec, kind: str = "copy"):
        store = self.store
        segs = [dict(s) for s in segments]
        m = dict(meta)

        def work(job: Job):
            folder = Path(spec["folder"])
            folder.mkdir(parents=True, exist_ok=True)
            done = []
            items = list(spec["files"].items())
            for i, (kind, name) in enumerate(items):
                job.report(i / len(items), f"Saving {name}")
                p = folder / name
                if kind == "docx":
                    export.write_docx(p, segs, m, timestamps=spec["timestamps"], header=spec["header"], note=spec["note"])
                elif kind == "en_docx":
                    export.write_docx(p, segs, m, english=True, timestamps=spec["timestamps"], header=spec["header"],
                                      note=spec["note"])
                elif kind == "bi_docx":
                    export.write_bilingual_docx(p, segs, m)
                elif kind == "txt":
                    export.write_txt(p, segs, m, header=spec["header"])
                elif kind == "mp3":
                    pcm = store.read_mix(m)
                    if pcm is None:
                        continue
                    audio.export(pcm, p, "mp3", 64000)
                done.append(name)
            return str(folder), done, kind
        self.runner.submit(Job("export", meta["id"], "Saving", work))

    # ---------------------------------------------------------------- other actions
    def rename_session(self, sid: str | None = None):
        meta = self._meta_for(sid or self.current_id)
        if meta and NameDialog(meta, self).exec():
            S.Store.log(meta, "Name or label changed")
            self.store.save_meta(meta)
            self._fill_list()
            if meta["id"] == self.current_id:
                self.view.refresh()

    def _list_menu(self, pos):
        it = self.list.itemAt(pos)
        if it is None:
            return
        sid = it.data(Qt.UserRole)
        m = QMenu(self)
        m.addAction(theme.icon("tag", theme.INK, 16), "Name and label...", lambda: self.rename_session(sid))
        m.addAction(theme.icon("trash", theme.INK, 16), "Delete this session...",
                    lambda: (self.open_session(sid), self.delete_session()))
        m.exec(self.list.viewport().mapToGlobal(pos))

    def delete_copies(self):
        meta = self._meta_for(self.current_id)
        if not meta:
            return
        copies = [e for e in (meta.get("exports") or []) if e.get("path") and Path(e["path"]).exists()]
        if not copies:
            return
        if not ask(self, "Delete the copies", "Delete these files, saved outside the vault?\n\n"
                   + "\n".join(e["path"] for e in copies) + "\n\nThe session itself stays in the app. If you have "
                   "sent the files to someone, or the folder is backed up or synced to the cloud, delete those copies "
                   "too.", "Delete", danger=True):
            return
        failed = []
        for e in copies:
            try:
                shred(Path(e["path"]))
            except OSError:
                failed.append(e["path"])
        meta["exports"] = [e for e in (meta.get("exports") or []) if e.get("path") in failed]
        S.Store.log(meta, f"Deleted {len(copies) - len(failed)} copies saved outside the vault")
        self.store.save_meta(meta)
        self.view.refresh()
        if failed:
            tell(self, "Not deleted", "These could not be deleted (they may be open in another program):\n\n"
                 + "\n".join(failed), "warn")

    def edit_consent(self):
        meta = self._meta_for(self.current_id)
        if meta and ConsentDialog(meta, self).exec():
            S.Store.log(meta, "Consent record updated")
            self.store.save_meta(meta)

    def edit_speakers(self):
        meta = self._meta_for(self.current_id)
        if meta and SpeakersDialog(meta, self.view.segments, self).exec():
            meta["speaker_check_needed"] = False
            S.Store.log(meta, "Speaker names changed")
            self.store.save_meta(meta)
            self.view.model.refresh()
            self.view.refresh()

    def delete_original(self):
        meta = self._meta_for(self.current_id)
        if not meta:
            return
        files = [Path(p) for p in meta.get("source_files", [])]
        if not ask(self, "Delete the original", "Delete these files from this computer?\n\n"
                   + "\n".join(str(f) for f in files) + "\n\nThe app keeps its own encrypted copy.", "Delete", danger=True):
            return
        failed = []
        for f in files:
            try:
                if f.exists():
                    shred(f)
            except OSError:
                failed.append(str(f))
        meta.pop("source_files", None)
        S.Store.log(meta, "Original recording deleted from its folder")
        self.store.save_meta(meta)
        self.view.refresh()
        if failed:
            tell(self, "Not deleted", "These could not be deleted (they may be open in another program):\n\n"
                 + "\n".join(failed), "warn")

    def delete_audio(self):
        meta = self._meta_for(self.current_id)
        if not meta or not ask(self, "Delete the recording", "Delete the recording of this session? The transcript "
                               "stays. You will not be able to listen back, make ICF audio or transcribe again.",
                               "Delete the recording", danger=True):
            return
        self.view.player.unload()
        self.store.delete_audio(meta)
        self.open_session(meta["id"])
        self._fill_list()

    def delete_session(self):
        meta = self._meta_for(self.current_id)
        if not meta or not ask(self, "Delete the session", f"Delete “{meta.get('label')}” completely: "
                               "recording, transcript, translation and consent record? This cannot be undone.",
                               "Delete everything", danger=True):
            return
        job = self.runner.pending_for(meta["id"])
        if job:
            self.runner.cancel(job)
        self.view.unload()
        self.store.delete_session(meta["id"])
        self.sessions = [m for m in self.sessions if m["id"] != meta["id"]]
        self.current_id = None
        self.stack.setCurrentWidget(self.home)
        self._fill_list()

    def open_settings(self):
        d = SettingsDialog(self.settings, self.vault, self.models, self)
        if d.exec():
            self.transcriber.threads = self.translator.threads = (int(self.settings.get("cpu_threads", 0))
                                                                  or self.transcriber.threads)

    def open_privacy(self):
        PrivacyDialog(self.vault, self.models, self).exec()

    def open_explain(self, start: str = "offline"):
        from .explain_view import ExplainDialog
        ExplainDialog(self, start).exec()
        self._news_seen()

    def _news_seen(self):
        if self.settings.get("explainer_seen") != __version__:
            self.settings["explainer_seen"] = __version__
            paths.save_settings(self.settings)

    # ---------------------------------------------------------------- locking
    def _touch(self):
        self.last_activity = time.monotonic()

    def _maybe_lock(self):
        minutes = int(self.settings.get("auto_lock_minutes", 15) or 0)
        if not minutes or not self.vault.unlocked:
            return
        if self.runner.busy() or QApplication.activeModalWidget() is not None:
            return   # never lock in the middle of a job or a dialog; it locks once they end
        if time.monotonic() - self.last_activity > minutes * 60:
            self.lock(auto=True)

    def lock(self, auto: bool = False):
        if self.runner.busy() and not auto:
            if not ask(self, "Lock", "Something is still running. It will stop if you lock now. Lock anyway?", "Lock"):
                return
            self.runner.wait_all()
        reopen = self.current_id
        self.current_id = None
        self.view.unload()
        self.sessions = []
        self.list.clear()
        self.vault.lock()
        self.hide()
        d = UnlockDialog(self.vault, None, "Locked. Enter your passphrase to carry on." if auto else "")
        d.setWindowIcon(theme.app_icon())
        if d.exec():
            self.last_activity = time.monotonic()
            self.show()
            self.reload()
            if reopen and self._meta_for(reopen) is not None:
                # Back to the session that was open, for example one that finished while the app was locked.
                self.current_id = reopen
                self._fill_list()
                self.open_session(reopen)
            else:
                self.stack.setCurrentWidget(self.home)
        else:
            QApplication.quit()

    def closeEvent(self, ev):
        if self.runner.busy() and not ask(self, "Quit", "Something is still running and will stop if you quit. "
                                          "Quit anyway?", "Quit"):
            ev.ignore()
            return
        self.view.unload()
        self.runner.wait_all()
        self.vault.lock()
        ev.accept()
