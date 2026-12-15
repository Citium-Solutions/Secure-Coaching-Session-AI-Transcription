"""Long tasks (transcribing, translating, saving audio) run one at a time off the screen thread."""

from __future__ import annotations

import logging
import threading
import time
import traceback
from collections import deque

from PySide6.QtCore import QObject, QThread, Signal

log = logging.getLogger("pct.jobs")


def brief_error(exc: BaseException, trace: str = "") -> str:
    """What goes in the log for a failure: the error's kind and where in the app it happened, never its message.
    A message can name a file, and a file or folder name can be a client's; the log isn't encrypted."""
    where = ""
    for line in reversed(trace.splitlines()):
        if line.lstrip().startswith('File "') and "pct" in line:
            path, _, rest = line.strip()[6:].partition('", line ')
            where = f" at {path.replace(chr(92), '/').rsplit('/', 1)[-1]}:{rest.split(',')[0]}"
            break
    return f"{type(exc).__name__}{where}"


class Job:
    """A unit of background work. `fn(job)` runs on a worker thread and may call job.report()."""

    def __init__(self, kind: str, session_id: str | None, title: str, fn):
        self.kind, self.session_id, self.title, self.fn = kind, session_id, title, fn
        self.cancel = threading.Event()
        self.progress = 0.0
        self.stage = "Waiting"
        self.runner: "JobRunner | None" = None
        self.started_at: float | None = None
        self.estimate: tuple[float, float] | None = None     # minutes (low, high), if known before starting

    def report(self, fraction: float, stage: str | None = None) -> None:
        self.progress = max(0.0, min(1.0, float(fraction)))
        if stage:
            self.stage = stage
        if self.runner is not None:
            self.runner.progress.emit(self, self.progress, self.stage)


class _Worker(QThread):
    def __init__(self, job: Job):
        super().__init__()
        self.job = job
        self.result = None
        self.error: BaseException | None = None
        self.trace = ""

    def run(self):
        try:
            self.result = self.job.fn(self.job)
        except BaseException as e:  # reported to the screen thread
            self.error = e
            self.trace = traceback.format_exc()


class JobRunner(QObject):
    started = Signal(object)
    progress = Signal(object, float, str)
    finished = Signal(object, object)          # job, result
    failed = Signal(object, object, str)       # job, exception, traceback
    idle = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.queue: deque[Job] = deque()
        self.current: Job | None = None
        self.worker: _Worker | None = None

    def submit(self, job: Job) -> None:
        job.runner = self
        self.queue.append(job)
        self._next()

    def busy(self) -> bool:
        return self.current is not None or bool(self.queue)

    def pending_for(self, session_id: str) -> Job | None:
        if self.current and self.current.session_id == session_id:
            return self.current
        for j in self.queue:
            if j.session_id == session_id:
                return j
        return None

    def cancel(self, job: Job) -> None:
        job.cancel.set()
        if job in self.queue:
            self.queue.remove(job)
            self.failed.emit(job, InterruptedError("Cancelled"), "")

    def _next(self):
        if self.current is not None or not self.queue:
            if self.current is None and not self.queue:
                self.idle.emit()
            return
        job = self.queue.popleft()
        job.started_at = time.monotonic()
        self.current = job
        w = _Worker(job)
        self.worker = w
        w.finished.connect(lambda: self._done(w))
        self.started.emit(job)
        w.start()

    def _done(self, w: _Worker):
        job = w.job
        self.current, self.worker = None, None
        if w.error is not None:
            if not isinstance(w.error, (InterruptedError,)) and type(w.error).__name__ != "Cancelled":
                log.error("Job %s failed: %s", job.kind, brief_error(w.error, w.trace))
            self.failed.emit(job, w.error, w.trace)
        else:
            self.finished.emit(job, w.result)
        w.deleteLater()
        self._next()

    def wait_all(self, ms: int = 3000) -> None:
        for j in list(self.queue):
            j.cancel.set()
        self.queue.clear()
        if self.current:
            self.current.cancel.set()
        if self.worker:
            self.worker.wait(ms)


def _minutes(m: float) -> str:
    m = max(1, round(m))
    if m < 60:
        return f"{m} minute{'s' if m != 1 else ''}"
    h, mm = divmod(m, 60)
    return f"{h} hour{'s' if h > 1 else ''}" + (f" {mm} min" if mm else "")


def eta_text(job: Job) -> str:
    """'about 12 minutes left', from the progress so far or, early on, from the estimate made beforehand."""
    if job.started_at is None:
        return ""
    elapsed = time.monotonic() - job.started_at
    p = job.progress
    if p >= 0.15 and elapsed >= 20:
        left = elapsed * (1 - p) / p / 60
        if left < 0.75:
            return "almost done"
        return f"about {_minutes(left)} left"
    if job.estimate:
        lo, hi = job.estimate
        left_hi = hi - elapsed / 60
        if left_hi <= 1:
            return "almost done"
        left_lo = max(1, lo - elapsed / 60)
        if round(left_lo) >= round(left_hi):
            return f"about {_minutes(left_hi)} left"
        if left_hi < 59.5:
            return f"about {round(left_lo)} to {round(left_hi)} minutes left"
        return f"about {_minutes(left_lo)} to {_minutes(left_hi)} left"
    return "working out how long this takes..." if elapsed > 5 else ""
