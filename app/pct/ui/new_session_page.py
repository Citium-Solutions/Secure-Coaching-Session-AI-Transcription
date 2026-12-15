"""The empty session page: the main window shows it until a recording is added, and after New session."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QComboBox, QFrame, QHBoxLayout, QLabel, QVBoxLayout, QWidget

from .. import __version__, audio
from ..transcript import format_ts
from . import theme
from .common import Banner, button, label, tell
from .new_session import coach_first
from .steps import TODO, StepBar


def recordings_in(urls) -> list[str]:
    """The files among dropped links that the app can read as recordings, in the order they were dropped."""
    out = []
    for u in urls:
        if u.isLocalFile() and Path(u.toLocalFile()).suffix.lower() in audio.SUPPORTED_EXTENSIONS:
            out.append(u.toLocalFile())
    return out


class NewSessionPage(QWidget):
    """Laid out like a session's page, with nothing in it yet: the steps, a place to drop or choose the recording,
    and the transcript table, empty. A recording can be dropped anywhere on the page."""

    choose_requested = Signal()             # Choose a file...: the main window opens the file chooser
    next_requested = Signal(list)           # Next, with the file or the two files the zone holds
    explain_requested = Signal(str)
    news_closed = Signal()
    MAX_FILES = 2                           # one recording of the whole session, or the coach's and the client's

    def __init__(self, models, show_news: bool = False):
        super().__init__()
        self.setObjectName("Page")
        self.setAcceptDrops(True)
        self.models = models
        lay = QVBoxLayout(self)
        lay.setContentsMargins(26, 20, 26, 14)        # as on a session's page
        lay.setSpacing(10)
        read = button("Read them")
        self.news = Banner(f"New in version {__version__}: plain-English explanations of what 'offline' and "
                           "'encrypted' mean here, and exactly which ICF guidance and laws the app is based on.",
                           "info", [read], closable=True)
        read.clicked.connect(lambda: (self.news.hide(), self.explain_requested.emit("offline"), self.news_closed.emit()))
        self.news.closed.connect(self.news_closed.emit)
        self.news.setVisible(show_news)
        lay.addWidget(self.news)
        head = QVBoxLayout()
        head.setSpacing(2)
        head.addWidget(label("New session", "H1", wrap=False))
        head.addWidget(label("Add a recording to get a transcript with Coach and Client labels and timestamps. Check "
                             "it while you listen, then save it as a Word document, ready for ICF or your mentor "
                             "coach.", "Muted"))
        lay.addLayout(head)
        self.steps = StepBar()
        self.steps.set_step(0, TODO, "Add a recording")
        for i in range(1, len(StepBar.TITLES)):
            self.steps.set_step(i, TODO, "", enabled=False)
        lay.addWidget(self.steps)
        self.no_model = Banner("No speech model is installed yet. Run Setup again, or open Tools > Speech models.",
                               "warn")
        lay.addWidget(self.no_model)
        self.zone = self._drop_zone()
        lay.addWidget(self.zone)
        lay.addWidget(label("Tip: choose the language spoken when you add a recording. It makes the transcript more "
                            "accurate.", "Small"))
        lay.addWidget(self._empty_table(), 1)
        self.refresh()

    def _drop_zone(self) -> QFrame:
        """Collects the file, or the two files, dropped or chosen; nothing happens until Next."""
        zone = QFrame()
        zone.setObjectName("DropZone")
        z = QVBoxLayout(zone)
        z.setContentsMargins(20, 16, 20, 14)
        z.setSpacing(4)
        self.files: list[dict] = []
        # Before anything is added.
        self.empty = QWidget()
        e = QVBoxLayout(self.empty)
        e.setContentsMargins(0, 0, 0, 0)
        e.setSpacing(4)
        icon = QLabel()
        icon.setPixmap(theme.icon("upload", theme.ACCENT, 28).pixmap(28, 28))
        title = label("Drop the recording here", "H2", wrap=False)
        hint = label("One file with both voices, or Zoom's two files, one per person. Zoom, Teams, a voice memo, "
                     "MP3, M4A, WAV, MP4 and more.", "Small")
        for w in (icon, title, hint):
            w.setAlignment(Qt.AlignCenter)
            e.addWidget(w)
        e.addSpacing(6)
        self.choose = button("Choose a file...", primary=True)
        self.choose.clicked.connect(self.choose_requested.emit)
        e.addWidget(self.choose, 0, Qt.AlignCenter)
        z.addWidget(self.empty)
        # With a file or two.
        self.rows = QVBoxLayout()
        self.rows.setSpacing(6)
        z.addLayout(self.rows)
        self.guide = label("", "Small")
        self.guide.setAlignment(Qt.AlignCenter)
        z.addWidget(self.guide)
        acts = QHBoxLayout()
        acts.addStretch(1)
        self.more = button("Choose another file...")
        self.more.clicked.connect(self.choose_requested.emit)
        self.next = button("Next", primary=True)
        self.next.clicked.connect(lambda: self.next_requested.emit(self.ordered()))
        acts.addWidget(self.more)
        acts.addWidget(self.next)
        acts.addStretch(1)
        z.addLayout(acts)
        self._render()
        return zone

    def add_files(self, paths: list[str]) -> None:
        """Dropped or chosen files join the zone. One that isn't a recording, or a third, is turned down with a
        plain message."""
        for fn in paths:
            if any(f["path"] == fn for f in self.files):
                continue
            if len(self.files) >= self.MAX_FILES:
                tell(self, "Add a recording", "A session is one recording of the whole session, or the coach's and "
                     "the client's files. To add a different file, remove one first.", "warn")
                break
            try:
                info = audio.probe(fn)
            except audio.AudioError as e:
                tell(self, "Recording", str(e), "warn")
                continue
            bits = [f"{format_ts(info['duration'])} long", f"{info['size'] / 1e6:.0f} MB"]
            if info["has_video"]:
                bits.append("has video: only the sound will be kept")
            self.files.append({"path": fn, "name": Path(fn).name, "detail": ", ".join(bits)})
        if len(self.files) == 2 and not all(f.get("role") for f in self.files):
            # Who is who: the names, when they say ("..._coach.m4a"); otherwise the first added is the coach's.
            first = coach_first([f["path"] for f in self.files])[0]
            for f in self.files:
                f["role"] = "coach" if f["path"] == first else "client"
        self._render()

    def ordered(self) -> list[str]:
        """The files for the add-a-recording window: the coach's first when there are two."""
        return [f["path"] for f in sorted(self.files, key=lambda f: f.get("role") == "client")]

    def set_role(self, path: str, role: str) -> None:
        """One file is the coach's and the other the client's: labelling one relabels the other."""
        for f in self.files:
            f["role"] = role if f["path"] == path else ("client" if role == "coach" else "coach")
        self._render()

    def remove_file(self, path: str) -> None:
        self.files = [f for f in self.files if f["path"] != path]
        for f in self.files:
            f.pop("role", None)
        self._render()

    def clear_files(self) -> None:
        self.files = []
        self._render()

    def _render(self) -> None:
        while self.rows.count():
            it = self.rows.takeAt(0)
            if it.widget():
                it.widget().hide()
                it.widget().deleteLater()
        have = len(self.files)
        self.empty.setVisible(have == 0)
        for f in self.files:
            self.rows.addWidget(self._file_row(f))
        self.guide.setVisible(have > 0)
        self.more.setVisible(0 < have < self.MAX_FILES)
        self.next.setVisible(have > 0)
        if have == 1:
            self.guide.setText("Is this the whole session? Press Next. Did Zoom save a separate file for the other "
                               "person? Drop it here too, or choose it.")
        elif have >= 2:
            self.guide.setText("Check which file is whose, using the labels, then press Next.")

    def _file_row(self, f: dict) -> QFrame:
        row = QFrame()
        row.setObjectName("FileRow")
        h = QHBoxLayout(row)
        h.setContentsMargins(10, 6, 6, 6)
        h.setSpacing(10)
        ic = QLabel()
        ic.setPixmap(theme.icon("doc", theme.ACCENT, 20).pixmap(20, 20))
        h.addWidget(ic)
        if f.get("role"):
            who = QComboBox()
            who.addItems(["Coach's file", "Client's file"])
            who.setCurrentIndex(0 if f["role"] == "coach" else 1)
            who.setToolTip("Which person's voice is in this file")
            who.currentIndexChanged.connect(lambda i, p=f["path"]: self.set_role(p, "coach" if i == 0 else "client"))
            h.addWidget(who)
        text = QVBoxLayout()
        text.setSpacing(0)
        text.addWidget(label(f["name"], wrap=False))
        text.addWidget(label(f["detail"], "Small"))
        h.addLayout(text, 1)
        x = button("", icon="cross", obj="Flat", tip="Remove this file")
        x.clicked.connect(lambda: self.remove_file(f["path"]))
        h.addWidget(x)
        return row

    def _empty_table(self) -> QFrame:
        """The transcript table, as it looks on a session's page, with nothing in it yet."""
        box = QFrame()
        box.setObjectName("EmptyTable")
        box.setMinimumHeight(96)
        v = QVBoxLayout(box)
        v.setContentsMargins(1, 1, 1, 1)
        v.setSpacing(0)
        head = QWidget()
        head.setObjectName("EmptyTableHead")
        h = QHBoxLayout(head)
        h.setContentsMargins(10, 6, 10, 6)
        for text, width in (("Time", 86), ("Speaker", 96), ("What was said", 0)):
            lab = QLabel(text)
            lab.setObjectName("EmptyTableHeadText")
            if width:
                lab.setFixedWidth(width)
            h.addWidget(lab, 0 if width else 1)
        v.addWidget(head)
        msg = label("The transcript appears here once the recording is transcribed.", "Muted")
        msg.setAlignment(Qt.AlignCenter)
        v.addWidget(msg, 1)
        return box

    def refresh(self) -> None:
        self.no_model.setVisible(not self.models.asr_keys())

    # ---------------------------------------------------------------- dropping a recording
    def _dragging(self, on: bool) -> None:
        self.zone.setProperty("dragging", on)
        self.zone.style().unpolish(self.zone)
        self.zone.style().polish(self.zone)

    def dragEnterEvent(self, e):
        if recordings_in(e.mimeData().urls()):
            e.acceptProposedAction()
            self._dragging(True)
        else:
            e.ignore()

    def dragLeaveEvent(self, e):
        self._dragging(False)

    def dropEvent(self, e):
        self._dragging(False)
        files = recordings_in(e.mimeData().urls())
        if files:
            e.acceptProposedAction()
            self.add_files(files)
