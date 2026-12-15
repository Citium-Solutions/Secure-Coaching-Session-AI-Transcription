"""First-time set-up (create the vault) and unlocking it."""

from __future__ import annotations

import time
from pathlib import Path

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QFont, QGuiApplication
from PySide6.QtWidgets import (QCheckBox, QComboBox, QDialog, QFileDialog, QHBoxLayout, QLabel, QLineEdit,
                               QScrollArea, QStackedWidget, QVBoxLayout, QWidget)

from .. import APP_NAME, languages, paths
from ..vault import Vault, VaultError, WrongKey, passphrase_problem
from . import theme
from .common import Banner, Card, ask, button, label, scroll_area, tell

RETENTION_CHOICES = [(30, "30 days"), (60, "60 days"), (90, "90 days"), (180, "6 months"), (365, "1 year"),
                     (0, "Until I delete them")]


def retention_combo(current: int) -> QComboBox:
    c = QComboBox()
    for days, text in RETENTION_CHOICES:
        c.addItem(text, days)
    idx = max(0, c.findData(current))
    c.setCurrentIndex(idx)
    return c


def language_combo(current: str, allow_auto: bool = False, preferred: list[str] | None = None) -> QComboBox:
    """Your own languages first, then the common ones, then the rest in alphabetical order."""
    c = QComboBox()
    c.setMaxVisibleItems(18)
    mine = [x for x in (preferred or []) if x in languages.LANGUAGES]
    for code in mine:
        c.addItem(languages.name(code), code)
    if mine:
        c.insertSeparator(c.count())
    common = [x for x in languages.COMMON if x not in mine]
    for code in common:
        c.addItem(languages.name(code), code)
    c.insertSeparator(c.count())
    for code in languages.ordered_codes():
        if code not in mine and code not in common:
            c.addItem(languages.name(code), code)
    if allow_auto:
        c.insertSeparator(c.count())
        c.addItem(languages.name(languages.AUTO), languages.AUTO)
    idx = c.findData(current)
    c.setCurrentIndex(idx if idx >= 0 else 0)
    return c


def _logo(size: int = 56) -> QLabel:
    lab = QLabel()
    lab.setPixmap(theme.app_icon().pixmap(size, size))
    return lab


class SetupDialog(QDialog):
    """Shown once, the first time the app opens."""

    PASS, KEY, PREFS = 4, 5, 6

    def __init__(self, vault: Vault, settings: dict, parent=None):
        super().__init__(parent)
        self.vault, self.settings = vault, settings
        self.recovery = ""
        self.setWindowTitle(f"Set up {APP_NAME}")
        self.setMinimumSize(700, 640)
        outer = QVBoxLayout(self)
        outer.setContentsMargins(34, 28, 34, 24)
        outer.setSpacing(14)
        self.stack = QStackedWidget()
        outer.addWidget(self.stack, 1)       # each page scrolls on a short screen; Back and Next stay in view
        nav = QHBoxLayout()
        self.step = label("", "Small", wrap=False)
        nav.addWidget(self.step)
        nav.addStretch(1)
        self.back = button("Back")
        self.next = button("Next", primary=True)
        nav.addWidget(self.back)
        nav.addWidget(self.next)
        outer.addLayout(nav)
        self.back.clicked.connect(self._back)
        self.next.clicked.connect(self._next)
        self._build()
        self._go(0)

    # ---------------------------------------------------------------- pages
    def _page(self, title: str, intro: str = "") -> tuple[QWidget, QVBoxLayout]:
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(12)
        head = QHBoxLayout()
        head.addWidget(_logo(44))
        head.addSpacing(6)
        head.addWidget(label(title, "H1"), 1)
        lay.addLayout(head)
        if intro:
            lay.addWidget(label(intro, "Muted"))
        return w, lay

    def _build(self):
        from .. import explain
        from .explain_view import ExplainText

        w, lay = self._page("Welcome", "This app turns recordings of your coaching sessions into transcripts, "
                            "on this computer and nowhere else.")
        c = Card(soft=True, spacing=12)
        for ic, title, text in [
            ("shield", "Stays on this computer", explain.OFFLINE["summary"]),
            ("lock", "Locked with your passphrase", explain.ENCRYPTION["summary"]),
            ("badge", "Designed around ICF guidance and the law", explain.SOURCES["summary"]),
        ]:
            row = QHBoxLayout()
            i = QLabel()
            i.setPixmap(theme.icon(ic, theme.ACCENT, 22).pixmap(22, 22))
            row.addWidget(i, 0, Qt.AlignTop)
            row.addSpacing(6)
            col = QVBoxLayout()
            col.setSpacing(2)
            col.addWidget(label(title, "H2"))
            col.addWidget(label(text, "Muted"))
            row.addLayout(col, 1)
            c.lay.addLayout(row)
        lay.addWidget(c)
        lay.addWidget(label("The next three screens explain each of these in plain English. Then you choose a "
                            "passphrase. It takes a few minutes.", "Small"))
        lay.addStretch(1)
        from .brand import credit_row
        lay.addWidget(credit_row(56))
        self.stack.addWidget(scroll_area(w))

        for sections in ([explain.OFFLINE, explain.FIREWALL], [explain.ENCRYPTION], [explain.SOURCES]):
            w, lay = self._page(sections[0]["title"])
            lay.addWidget(ExplainText(sections), 1)
            self.stack.addWidget(w)

        w, lay = self._page("Choose a passphrase", "You will type this each time you open the app. "
                            "A short sentence is easier to remember than a jumble of characters.")
        self.p1 = QLineEdit()
        self.p1.setEchoMode(QLineEdit.Password)
        self.p1.setPlaceholderText("Passphrase")
        self.p2 = QLineEdit()
        self.p2.setEchoMode(QLineEdit.Password)
        self.p2.setPlaceholderText("Type it again")
        show = QCheckBox("Show what I type")
        show.toggled.connect(lambda on: [e.setEchoMode(QLineEdit.Normal if on else QLineEdit.Password) for e in (self.p1, self.p2)])
        self.pmsg = label("", "Small")
        lay.addWidget(self.p1)
        lay.addWidget(self.p2)
        lay.addWidget(show)
        lay.addWidget(self.pmsg)
        lay.addWidget(Banner("No one can reset this passphrase for you, including the people who made the app. "
                             "On the next screen you get a recovery key for when you forget it.", "info"))
        lay.addStretch(1)
        self.p1.textChanged.connect(self._check_pass)
        self.p2.textChanged.connect(self._check_pass)
        self.stack.addWidget(scroll_area(w))

        w, lay = self._page("Your recovery key", "If you forget your passphrase, this key is the only other way "
                            "into your sessions. Keep it somewhere safe, away from this computer: printed in a "
                            "drawer, or in a password manager.")
        self.key_lab = QLabel("")
        f = QFont("Consolas")
        f.setStyleHint(QFont.Monospace)
        f.setPointSize(17)
        f.setLetterSpacing(QFont.AbsoluteSpacing, 1.5)
        self.key_lab.setFont(f)
        self.key_lab.setAlignment(Qt.AlignCenter)
        self.key_lab.setTextInteractionFlags(Qt.TextSelectableByMouse)
        kc = Card(soft=True, margins=(16, 22, 16, 22))
        kc.lay.addWidget(self.key_lab)
        lay.addWidget(kc)
        row = QHBoxLayout()
        copy = button("Copy")
        save = button("Save as a text file...")
        row.addWidget(copy)
        row.addWidget(save)
        row.addStretch(1)
        lay.addLayout(row)
        self.key_ok = QCheckBox("I have stored my recovery key somewhere safe")
        lay.addWidget(self.key_ok)
        lay.addStretch(1)
        copy.clicked.connect(lambda: (QGuiApplication.clipboard().setText(self.recovery), copy.setText("Copied")))
        save.clicked.connect(self._save_key)
        self.key_ok.toggled.connect(lambda _=None: self._update_nav())
        self.stack.addWidget(scroll_area(w))

        w, lay = self._page("A few preferences", "You can change these later in Settings.")
        inner = QWidget()
        il = QVBoxLayout(inner)
        il.setContentsMargins(0, 0, 8, 0)
        il.setSpacing(6)
        form = Card(soft=True, spacing=6)
        form.lay.addWidget(label("Delete recordings automatically after", "H2"))
        form.lay.addWidget(label("You decide how long to keep recordings, and you are responsible for that "
                                 "choice: the law sets no fixed period, so it depends on what you use them for "
                                 "and where you and your clients are. Transcripts are kept until you delete them.",
                                 "Small"))
        rrow = QHBoxLayout()
        self.ret = retention_combo(self.settings.get("retention_audio_days", 90))
        rrow.addWidget(self.ret, 1)
        helpb = button("Help me choose...")
        helpb.clicked.connect(self._retention_help)
        rrow.addWidget(helpb)
        form.lay.addLayout(rrow)
        form.lay.addSpacing(10)
        form.lay.addWidget(label("Lock the app when I have not used it for", "H2"))
        self.lockc = QComboBox()
        for m, t in [(5, "5 minutes"), (15, "15 minutes"), (30, "30 minutes"), (60, "1 hour"), (0, "Never")]:
            self.lockc.addItem(t, m)
        self.lockc.setCurrentIndex(max(0, self.lockc.findData(self.settings.get("auto_lock_minutes", 15))))
        form.lay.addWidget(self.lockc)
        form.lay.addSpacing(10)
        form.lay.addWidget(label("New versions", "H2"))
        self.updates = QCheckBox("Check for updates when the app starts")
        self.updates.setChecked(bool(self.settings.get("check_updates", True)))
        form.lay.addWidget(self.updates)
        form.lay.addWidget(label("A small, separate program asks GitHub, where the app is published, whether a newer "
                                 "version is out. It sends nothing about you or your sessions, and it never installs "
                                 "anything: the app tells you, and you decide.", "Small"))
        il.addWidget(form)
        il.addStretch(1)
        sa = QScrollArea()
        sa.setWidgetResizable(True)
        sa.setFrameShape(QScrollArea.NoFrame)
        sa.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        sa.setWidget(inner)
        lay.addWidget(sa, 1)
        self.stack.addWidget(w)

    def _retention_help(self):
        from .explain_view import RetentionHelpDialog
        d = RetentionHelpDialog(self.settings, self)
        if d.exec() and d.days is not None:
            idx = self.ret.findData(d.days)
            if idx >= 0:
                self.ret.setCurrentIndex(idx)

    # ---------------------------------------------------------------- navigation
    def _check_pass(self):
        a, b = self.p1.text(), self.p2.text()
        problem = passphrase_problem(a) if a else None
        if problem:
            self.pmsg.setText(problem)
        elif a and b and a != b:
            self.pmsg.setText("The two passphrases do not match yet.")
        elif a and a == b:
            self.pmsg.setText("Good.")
        else:
            self.pmsg.setText(" ")
        self._update_nav()

    def _update_nav(self):
        i = self.stack.currentIndex()
        ok = True
        if i == self.PASS:
            ok = bool(self.p1.text()) and self.p1.text() == self.p2.text() and not passphrase_problem(self.p1.text())
        elif i == self.KEY:
            ok = self.key_ok.isChecked()
        self.next.setEnabled(ok)
        self.back.setVisible(i not in (0, self.KEY))
        self.next.setText("Finish" if i == self.PREFS else "Next")
        self.step.setText(f"Step {i + 1} of {self.PREFS + 1}")

    def _go(self, i):
        self.stack.setCurrentIndex(i)
        self._update_nav()
        if i == self.PASS:
            QTimer.singleShot(0, self.p1.setFocus)

    def _back(self):
        i = self.stack.currentIndex()
        if i == self.PREFS:
            self._go(self.KEY)
        elif 0 < i <= self.PASS:
            self._go(i - 1)

    def _next(self):
        i = self.stack.currentIndex()
        if i == self.PASS:
            if not self.vault.exists():
                try:
                    self.recovery = self.vault.create(self.p1.text())
                except VaultError as e:
                    tell(self, "Passphrase", str(e), "warn")
                    return
            self.p1.clear()
            self.p2.clear()
            self.key_lab.setText(self.recovery)
            self._go(self.KEY)
        elif i == self.PREFS:
            from .. import __version__
            self.settings["retention_audio_days"] = self.ret.currentData()
            self.settings["auto_lock_minutes"] = self.lockc.currentData()
            self.settings["check_updates"] = self.updates.isChecked()
            self.settings["explainer_seen"] = __version__
            paths.save_settings(self.settings)
            self.accept()
        else:
            self._go(i + 1)

    def _save_key(self):
        fn, _ = QFileDialog.getSaveFileName(self, "Save recovery key", str(Path.home() / "Recovery key.txt"),
                                            "Text file (*.txt)")
        if not fn:
            return
        provider = paths.cloud_sync_provider(fn)
        if provider and not ask(self, "Cloud folder", f"That folder is synced to {provider}. Anyone who gets into "
                                f"your {provider} account could open your sessions with this key. Save it there anyway?",
                                "Save anyway"):
            return
        Path(fn).write_text(f"{APP_NAME} recovery key\n\n{self.recovery}\n\nKeep this somewhere safe, away from "
                            "the computer the app is on.\n", encoding="utf-8")

    def reject(self):
        if self.stack.currentIndex() == self.KEY:
            tell(self, "Recovery key", "Please store your recovery key before you carry on.", "warn")
            return
        super().reject()


class UnlockDialog(QDialog):
    closes_for_setup = True         # nothing to lose here: Setup may close the app (see setup_link.py)

    def __init__(self, vault: Vault, parent=None, locked_message: str = ""):
        super().__init__(parent)
        self.vault = vault
        self.used_recovery = False
        self.failures = 0
        self.setWindowTitle(APP_NAME)
        self.setMinimumWidth(460)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(34, 30, 34, 26)
        lay.setSpacing(12)
        lay.addWidget(_logo(56), 0, Qt.AlignHCenter)
        t = label(APP_NAME, "H1")
        t.setAlignment(Qt.AlignHCenter)
        lay.addWidget(t)
        self.sub = label(locked_message or "Enter your passphrase to open your sessions.", "Muted")
        self.sub.setAlignment(Qt.AlignHCenter)
        lay.addWidget(self.sub)
        lay.addSpacing(6)
        self.field = QLineEdit()
        self.field.setEchoMode(QLineEdit.Password)
        self.field.setPlaceholderText("Passphrase")
        self.field.setMinimumHeight(34)
        lay.addWidget(self.field)
        self.msg = label("", "Small")
        lay.addWidget(self.msg)
        self.go = button("Unlock", primary=True)
        self.go.setMinimumHeight(36)
        lay.addWidget(self.go)
        self.switch = button("Use my recovery key instead", obj="Flat")
        lay.addWidget(self.switch, 0, Qt.AlignHCenter)
        from .brand import credit_stack
        lay.addSpacing(14)
        lay.addWidget(credit_stack(48), 0, Qt.AlignHCenter)
        self.go.clicked.connect(self._try)
        self.field.returnPressed.connect(self._try)
        self.switch.clicked.connect(self._toggle)

    def _toggle(self):
        self.used_recovery = not self.used_recovery
        self.field.clear()
        self.field.setEchoMode(QLineEdit.Normal if self.used_recovery else QLineEdit.Password)
        self.field.setPlaceholderText("Recovery key, for example ABCDE-FGHJK-..." if self.used_recovery else "Passphrase")
        self.switch.setText("Use my passphrase instead" if self.used_recovery else "Use my recovery key instead")
        self.msg.setText("")
        self.field.setFocus()

    def _try(self):
        secret = self.field.text()
        if not secret:
            return
        self.go.setEnabled(False)
        self.go.setText("Unlocking...")
        QGuiApplication.processEvents()
        try:
            if self.used_recovery:
                self.vault.unlock(recovery_key=secret)
            else:
                self.vault.unlock(passphrase=secret)
        except WrongKey:
            self.failures += 1
            if self.failures >= 3:
                time.sleep(min(5, self.failures - 2))
            self.msg.setText("That is not right. Check Caps Lock and try again." if not self.used_recovery
                             else "That recovery key is not right.")
            self.field.selectAll()
            self.go.setEnabled(True)
            self.go.setText("Unlock")
            return
        except VaultError as e:
            tell(self, APP_NAME, str(e), "fail")
            self.go.setEnabled(True)
            self.go.setText("Unlock")
            return
        self.field.clear()
        self.accept()


class NewPassphraseDialog(QDialog):
    """Set a new passphrase, e.g. after unlocking with the recovery key."""

    def __init__(self, vault: Vault, parent=None, intro: str = ""):
        super().__init__(parent)
        self.vault = vault
        self.setWindowTitle("New passphrase")
        self.setMinimumWidth(460)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(26, 22, 26, 20)
        lay.setSpacing(10)
        lay.addWidget(label("Choose a new passphrase", "H2"))
        if intro:
            lay.addWidget(label(intro, "Muted"))
        self.p1, self.p2 = QLineEdit(), QLineEdit()
        for e, ph in ((self.p1, "New passphrase"), (self.p2, "Type it again")):
            e.setEchoMode(QLineEdit.Password)
            e.setPlaceholderText(ph)
            lay.addWidget(e)
        self.msg = label("", "Small")
        lay.addWidget(self.msg)
        row = QHBoxLayout()
        row.addStretch(1)
        cancel = button("Cancel")
        ok = button("Save", primary=True)
        row.addWidget(cancel)
        row.addWidget(ok)
        lay.addLayout(row)
        cancel.clicked.connect(self.reject)
        ok.clicked.connect(self._save)

    def _save(self):
        a, b = self.p1.text(), self.p2.text()
        problem = passphrase_problem(a)
        if problem:
            self.msg.setText(problem)
            return
        if a != b:
            self.msg.setText("The two passphrases do not match.")
            return
        try:
            self.vault.change_passphrase(a)
        except VaultError as e:
            self.msg.setText(str(e))
            return
        self.accept()
