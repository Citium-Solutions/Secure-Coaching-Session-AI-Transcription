"""Check for updates, as the app sees it.

The app has no code that connects to the internet. To find out whether a newer version is out, it starts a
separate program (check_updates.py, run by the runtime's python.exe) and reads the one line it prints. That
program only asks GitHub for the app's list of published versions; it sends nothing about the coach or their
sessions, and it never downloads or installs anything.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

from PySide6.QtCore import QObject, QProcess, QTimer, Signal

from .. import RELEASES_URL, paths, version_label, versions
from .common import Banner, button

TIMEOUT_MS = 45_000


def helper_command() -> list[str]:
    runtime = Path(sys.executable).parent
    py = runtime / "python.exe" if sys.platform == "win32" else Path(sys.executable)
    return [str(py), str(paths.app_dir() / "check_updates.py")]


def read_answer(stdout: str) -> dict:
    """The update-check program's answer: {"status": "update", "version", "prerelease", "url", "published"},
    {"status": "current"}, or {"status": "offline" or "error", "error"}."""
    lines = [ln.strip() for ln in (stdout or "").splitlines() if ln.strip().startswith("{")]
    try:
        result = json.loads(lines[-1]) if lines else None
    except ValueError:
        result = None
    if not isinstance(result, dict) or result.get("status") not in ("update", "current", "offline", "error"):
        return {"status": "error", "error": "the update check gave no answer"}
    if result["status"] == "update":
        if not versions.parse(str(result.get("version") or "")):
            return {"status": "error", "error": "the answer named no version"}
        # Only ever open this app's own download page.
        if not str(result.get("url") or "").startswith(RELEASES_URL + "/"):
            result["url"] = RELEASES_URL
    return result


class UpdateCheck(QObject):
    """Runs the update-check program and reports its answer once. Closing the app stops it."""

    result = Signal(dict)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.done = False
        self.proc = QProcess(self)
        self.proc.setWorkingDirectory(str(paths.app_dir()))
        self.proc.finished.connect(self._finished)
        self.proc.errorOccurred.connect(self._error)
        self.timer = QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.timeout.connect(self._timeout)

    def start(self) -> None:
        cmd = helper_command()
        self.proc.start(cmd[0], cmd[1:])
        self.timer.start(TIMEOUT_MS)

    def _finished(self, *_):
        out = bytes(self.proc.readAllStandardOutput()).decode("utf-8", "replace")
        self._report(read_answer(out))

    def _error(self, err):
        if err == QProcess.FailedToStart:
            self._report({"status": "error", "error": "the update check couldn't start"})

    def _timeout(self):
        self.proc.kill()
        self._report({"status": "offline", "error": "GitHub didn't answer in time"})

    def _report(self, result: dict) -> None:
        if self.done:
            return
        self.done = True
        self.timer.stop()
        self.result.emit(result)


def update_text(result: dict) -> str:
    test = " It is a test version." if result.get("prerelease") else ""
    return (f"Version {versions.label(result['version'])} is available. You have {version_label()}.{test} "
            "Your sessions and settings are kept when you update.")


class UpdateBar(Banner):
    """Shown at the top of the window when a newer version is out."""

    download = Signal(str)
    dismissed = Signal()

    def __init__(self):
        self._open = button("Download page...", primary=True)
        later = button("Not now")
        super().__init__("", "info", [self._open, later])
        self._url = RELEASES_URL
        self._open.clicked.connect(lambda: self.download.emit(self._url))
        later.clicked.connect(self.dismissed.emit)

    def show_update(self, result: dict) -> None:
        self._url = result.get("url") or RELEASES_URL
        self.set_text(update_text(result))
