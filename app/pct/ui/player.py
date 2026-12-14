"""Plays the session audio so the coach can check the transcript against it."""

from __future__ import annotations

import math
import time

import numpy as np
from PySide6.QtCore import QObject, QTimer, Signal

SR = 16000

try:  # sounddevice needs the PortAudio library; on Windows it ships inside the package
    import sounddevice as sd
    _SD_ERROR = None
except Exception as e:  # pragma: no cover - depends on the machine
    sd = None
    _SD_ERROR = str(e)


class Player(QObject):
    position_changed = Signal(float)
    state_changed = Signal(bool)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.pcm: np.ndarray | None = None
        self.pos = 0
        self.stream = None
        self.rate_factor = 1
        self.block = 2048
        self._cb_time = 0.0          # when the sound card last asked for audio
        self._cb_pos = 0             # how far the audio had been handed over at that moment
        self.timer = QTimer(self)
        self.timer.setInterval(40)   # smooth enough to follow single words
        self.timer.timeout.connect(self._tick)

    @staticmethod
    def problem() -> str | None:
        if sd is None:
            return "Sound playback is not available on this computer."
        return None

    def load(self, pcm: np.ndarray | None) -> None:
        self.stop()
        self.pcm = pcm
        self.pos = 0
        self.position_changed.emit(0.0)

    def unload(self) -> None:
        self.load(None)

    @property
    def duration(self) -> float:
        return 0.0 if self.pcm is None else len(self.pcm) / SR

    @property
    def playing(self) -> bool:
        return self.stream is not None

    def position(self) -> float:
        """Where playback is, in seconds: what you hear now, not what has been sent to the sound card."""
        return self.audible() if self.stream is not None else self.pos / SR

    def audible(self) -> float:
        """Audio is handed to the sound card ahead of time, so the sample being heard lags behind by the
        card's buffer (its latency) plus one block. Between the card's requests, time moves on smoothly."""
        s = self.stream
        if s is None:
            return self.pos / SR
        rate = SR * self.rate_factor
        block = self.block / rate
        try:
            lag = float(s.latency) + block
        except Exception:
            lag = 0.1 + block
        since = min(max(0.0, time.monotonic() - self._cb_time), block) if self._cb_time else 0.0
        return max(0.0, min(self.duration, self._cb_pos / SR - lag + since))

    def _callback(self, outdata, frames, _time, _status):
        pcm, r = self.pcm, self.rate_factor
        if pcm is None:
            outdata.fill(0)
            raise sd.CallbackStop
        need = math.ceil(frames / r)
        chunk = pcm[self.pos:self.pos + need + 1]
        if r == 1:
            n = min(frames, len(chunk))
            outdata[:n, 0] = chunk[:n]
            outdata[n:] = 0
            self.pos += n
        else:
            if len(chunk) < 2:
                outdata.fill(0)
                self.pos = len(pcm)
                raise sd.CallbackStop
            x = np.arange(frames) / r
            y = np.interp(x, np.arange(len(chunk)), chunk)
            valid = min(frames, int((len(chunk) - 1) * r) + 1)
            outdata[:valid, 0] = y[:valid]
            outdata[valid:] = 0
            self.pos += min(need, len(chunk))
            n = valid
        self._cb_pos, self._cb_time = self.pos, time.monotonic()
        if self.pos >= len(pcm) or n < frames:
            raise sd.CallbackStop

    def play(self, from_seconds: float | None = None) -> str | None:
        """Start playing. Returns an error message, or None."""
        if self.problem():
            return self.problem()
        if self.pcm is None or len(self.pcm) == 0:
            return "There is no recording to play."
        if from_seconds is not None:
            self.seek(from_seconds)
        if self.pos >= len(self.pcm):
            self.pos = 0
        self._close()
        self._cb_pos, self._cb_time = self.pos, 0.0
        for rate, factor in ((SR, 1), (48000, 3)):
            try:
                self.rate_factor = factor
                self.stream = sd.OutputStream(samplerate=rate, channels=1, dtype="float32", blocksize=self.block,
                                              callback=self._callback, finished_callback=self._finished)
                self.stream.start()
                break
            except Exception as e:  # PortAudioError and friends
                self.stream = None
                last = str(e)
        else:
            return f"Sound could not be played on this computer ({last})."
        self.timer.start()
        self.state_changed.emit(True)
        return None

    def _finished(self):
        # Called on the audio thread when playback reaches the end.
        QTimer.singleShot(0, self._after_finish)

    def _after_finish(self):
        if self.stream is not None and not self.stream.active:
            self._close()
            self.timer.stop()
            self.state_changed.emit(False)
            self.position_changed.emit(self.position())

    def _close(self):
        s, self.stream = self.stream, None
        if s is not None:
            try:
                s.stop()
                s.close()
            except Exception:
                pass

    def pause(self) -> None:
        if self.stream is not None:
            heard = self.audible()
            self._close()
            self.pos = int(heard * SR)    # carry on from what was last heard, not from what was buffered
            self.timer.stop()
            self.state_changed.emit(False)
            self.position_changed.emit(self.position())

    def stop(self) -> None:
        self.pause()

    def toggle(self) -> str | None:
        if self.playing:
            self.pause()
            return None
        return self.play()

    def seek(self, seconds: float) -> None:
        if self.pcm is None:
            return
        self.pos = int(max(0.0, min(seconds, self.duration)) * SR)
        self.position_changed.emit(self.position())

    def skip(self, delta: float) -> None:
        self.seek(self.position() + delta)

    def _tick(self):
        self.position_changed.emit(self.position())
