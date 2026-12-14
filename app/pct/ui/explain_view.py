"""Explanations (privacy, encryption, firewall, sources, keeping recordings) and the retention helper."""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QComboBox, QDialog, QGridLayout, QHBoxLayout, QScrollArea, QTabWidget, QTextBrowser,
                               QVBoxLayout, QWidget)

from .. import explain, retention_rules as R
from . import theme
from .common import Card, WrapCheck, button, label


class ExplainText(QTextBrowser):
    """A scrolling, read-only page of explanation. Sections after the first get their own heading."""

    def __init__(self, sections: list[dict], titled_from: int = 1, framed: bool = True):
        super().__init__()
        self.setFrameShape(QTextBrowser.NoFrame)
        self.setOpenLinks(False)
        self.setStyleSheet(f"QTextBrowser {{ background: white; border: 1px solid {theme.LINE}; border-radius: 10px; "
                           "padding: 8px 4px 8px 12px; }" if framed else
                           "QTextBrowser { background: transparent; border: none; padding: 0; }")
        self.document().setDocumentMargin(2)
        self.setHtml("".join(explain.to_html(s, heading=i >= titled_from, ink=theme.INK, muted=theme.MUTED)
                             for i, s in enumerate(sections)))


class ExplainDialog(QDialog):
    """Help > How the app protects your sessions: the same explanations as the first-run wizard."""

    def __init__(self, parent=None, start: str = "offline"):
        super().__init__(parent)
        self.setWindowTitle("How the app protects your sessions")
        self.setMinimumSize(720, 620)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(24, 20, 24, 18)
        lay.setSpacing(10)
        lay.addWidget(label("How the app protects your sessions", "H1"))
        self.tabs = QTabWidget()
        for s in explain.SECTIONS:
            page = QWidget()
            pl = QVBoxLayout(page)
            pl.setContentsMargins(16, 14, 16, 10)
            pl.addWidget(label(s["title"], "H2"))
            pl.addWidget(ExplainText([s], framed=False), 1)
            self.tabs.addTab(page, s["tab"])
        keys = [s["key"] for s in explain.SECTIONS]
        self.tabs.setCurrentIndex(keys.index(start) if start in keys else 0)
        lay.addWidget(self.tabs, 1)
        close = button("Close", primary=True)
        close.clicked.connect(self.accept)
        lay.addWidget(close, 0, Qt.AlignRight)


class RetentionHelpDialog(QDialog):
    """Helps the coach think through how long to keep recordings. The choice stays theirs."""

    def __init__(self, settings: dict, parent=None):
        super().__init__(parent)
        self.settings = settings
        self.days: int | None = None
        self.setWindowTitle("How long should I keep recordings?")
        self.setMinimumSize(680, 660)
        outer = QVBoxLayout(self)
        outer.setContentsMargins(24, 20, 24, 18)
        outer.setSpacing(10)
        outer.addWidget(label("How long should I keep recordings?", "H1"))
        outer.addWidget(label("You decide, and you are responsible for the choice. No law sets a fixed number of "
                              "days for coaching recordings. Answer three questions to see which rules to look at "
                              "and a suggested period. This is general information, not legal advice.", "Muted"))
        inner = QWidget()
        lay = QVBoxLayout(inner)
        lay.setContentsMargins(0, 0, 8, 0)
        lay.setSpacing(10)
        q = Card(soft=True, spacing=6)
        q.lay.addWidget(label("Where are you based?", "H2"))
        self.coach = QComboBox()
        self.coach.addItem("Choose...", "")
        for key, name, _ in R.REGIONS:
            self.coach.addItem(name, key)
        idx = self.coach.findData(settings.get("coach_region") or "")
        self.coach.setCurrentIndex(max(0, idx))
        q.lay.addWidget(self.coach)
        q.lay.addSpacing(6)
        q.lay.addWidget(label("Where are your clients based? Tick all that apply.", "H2"))
        grid = QGridLayout()
        grid.setHorizontalSpacing(18)
        grid.setVerticalSpacing(4)
        self.client = {}
        for i, (key, name, _) in enumerate(R.REGIONS):
            cb = WrapCheck(name)
            self.client[key] = cb
            grid.addWidget(cb, i // 2, i % 2)
        q.lay.addLayout(grid)
        q.lay.addSpacing(6)
        q.lay.addWidget(label("What do you usually use recordings for?", "H2"))
        self.purpose = {}
        for key, name, _, _ in R.PURPOSES:
            cb = WrapCheck(name)
            self.purpose[key] = cb
            q.lay.addWidget(cb)
        lay.addWidget(q)
        self.result = Card(soft=False, spacing=6)
        lay.addWidget(self.result)
        lay.addStretch(1)
        sa = QScrollArea()
        sa.setWidgetResizable(True)
        sa.setFrameShape(QScrollArea.NoFrame)
        sa.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        sa.setWidget(inner)
        outer.addWidget(sa, 1)
        row = QHBoxLayout()
        more = button("Read more...")
        more.clicked.connect(lambda: ExplainDialog(self, "retention").exec())
        row.addWidget(more)
        row.addStretch(1)
        cancel = button("Cancel")
        self.use = button("Use this period", primary=True)
        row.addWidget(cancel)
        row.addWidget(self.use)
        outer.addLayout(row)
        cancel.clicked.connect(self.reject)
        self.use.clicked.connect(self._use)
        self.coach.currentIndexChanged.connect(self._update)
        for cb in [*self.client.values(), *self.purpose.values()]:
            cb.toggled.connect(self._update)
        self._update()

    def _clear(self):
        lay = self.result.lay
        while lay.count():
            it = lay.takeAt(0)
            if it.widget():
                it.widget().hide()
                it.widget().deleteLater()

    def _update(self, *_):
        self._clear()
        coach = self.coach.currentData() or ""
        clients = [k for k, cb in self.client.items() if cb.isChecked()]
        purposes = [k for k, cb in self.purpose.items() if cb.isChecked()]
        lay = self.result.lay
        lay.addWidget(label("What to look at", "H2"))
        if not coach:
            lay.addWidget(label("Choose where you are based to see the rules that are likely to apply.", "Muted"))
        else:
            for n in R.notes(coach, clients):
                lay.addWidget(label("•  " + n))
        days, why = R.suggest(purposes)
        self.suggested = days
        lay.addSpacing(6)
        period = {30: "30 days", 60: "60 days", 90: "90 days", 180: "6 months", 365: "1 year"}.get(days, f"{days} days")
        lay.addWidget(label(f"Suggested: delete recordings after {period}", "H2"))
        lay.addWidget(label(f"Because {why}. Write the period into your coaching agreement, so that your client "
                            "knows it. You can still delete any recording sooner, by hand.", "Muted"))
        self.use.setText(f"Use {period}")

    def _use(self):
        self.days = self.suggested
        # Only where the coach is based is remembered: preferences are not encrypted, so nothing about clients.
        self.settings["coach_region"] = self.coach.currentData() or ""
        self.accept()
