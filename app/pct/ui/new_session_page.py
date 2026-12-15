"""The empty session page: the main window shows it until a recording is added, and after New session."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QVBoxLayout, QWidget

from .. import __version__, audio
from . import theme
from .common import Banner, button, label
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

    add_requested = Signal()                # Choose a recording...
    tracks_requested = Signal()             # the coach's and the client's files, separately
    files_dropped = Signal(list)
    explain_requested = Signal(str)
    news_closed = Signal()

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
        zone = QFrame()
        zone.setObjectName("DropZone")
        z = QVBoxLayout(zone)
        z.setContentsMargins(20, 16, 20, 14)
        z.setSpacing(4)
        icon = QLabel()
        icon.setPixmap(theme.icon("upload", theme.ACCENT, 28).pixmap(28, 28))
        title = label("Drop a recording here", "H2", wrap=False)
        hint = label("Zoom, Teams, a voice memo, MP3, M4A, WAV, MP4 and more", "Small")
        for w in (icon, title, hint):
            w.setAlignment(Qt.AlignCenter)
            z.addWidget(w)
        z.addSpacing(6)
        self.choose = button("Choose a recording...", primary=True)
        self.choose.clicked.connect(self.add_requested.emit)
        z.addWidget(self.choose, 0, Qt.AlignCenter)
        self.tracks = button("Zoom saved one file per person? Add the coach's and client's files separately",
                             obj="Flat")
        self.tracks.setStyleSheet(f"color: {theme.ACCENT};")
        self.tracks.clicked.connect(self.tracks_requested.emit)
        z.addWidget(self.tracks, 0, Qt.AlignCenter)
        return zone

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
            self.files_dropped.emit(files)
