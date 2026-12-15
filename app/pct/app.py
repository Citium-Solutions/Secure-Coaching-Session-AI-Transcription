"""Start-up: network lock, logging, single instance, set-up or unlock, then the main window."""

from __future__ import annotations

import json
import logging
import logging.handlers
import os
import sys
import tempfile
import traceback

from . import APP_ID, APP_NAME, __version__, offline, paths

log = logging.getLogger("pct")
_LOCK_HANDLE = None


def _setup_logging() -> None:
    try:
        h = logging.handlers.RotatingFileHandler(paths.logs_dir() / "app.log", maxBytes=1_000_000, backupCount=3,
                                                 encoding="utf-8")
    except OSError:
        return
    h.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s"))
    root = logging.getLogger()
    root.addHandler(h)
    root.setLevel(logging.INFO)
    # Logs hold technical events only, never transcript text, names or file contents.
    for noisy in ("faster_whisper", "ctranslate2"):
        logging.getLogger(noisy).setLevel(logging.WARNING)


def _single_instance() -> bool:
    global _LOCK_HANDLE
    p = paths.data_dir() / "app.lock"
    try:
        f = open(p, "a+")
        if sys.platform == "win32":
            import msvcrt
            msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl
            fcntl.flock(f.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        _LOCK_HANDLE = f
        return True
    except OSError:
        return False


def self_test(load_models: bool = True) -> int:
    """Used by the installer: checks that everything the app needs is present and offline."""
    out = {"version": __version__, "python": sys.version.split()[0], "ok": True, "checks": {}}

    def check(name, fn):
        try:
            res = fn()
            out["checks"][name] = {"ok": True, **({"detail": res} if res else {})}
        except Exception as e:  # report every failure
            out["checks"][name] = {"ok": False, "error": f"{type(e).__name__}: {e}"}
            out["ok"] = False

    def imports():
        import av, cryptography, ctranslate2, docx, numpy, sherpa_onnx, PySide6  # noqa: F401
        from .engine import _ensure_hf_stub
        _ensure_hf_stub()
        import faster_whisper  # noqa: F401
        return f"av {av.__version__}, sherpa-onnx {sherpa_onnx.__version__}, ctranslate2 {ctranslate2.__version__}"
    check("libraries", imports)
    def network():
        r = offline.self_test()
        if not r["all_blocked"]:
            raise RuntimeError(json.dumps(r))
        return "connections, name lookups and UDP all blocked"
    check("network blocked", network)

    def vault():
        from .vault import Vault
        with tempfile.TemporaryDirectory() as d:
            v = Vault(os.path.join(d, "v"))
            v.create("self test passphrase")
            v.write_bytes(os.path.join(d, "x.enc"), b"x" * 3_000_000)
            assert v.read_bytes(os.path.join(d, "x.enc")) == b"x" * 3_000_000
        return "AES-256-GCM round trip"
    check("encryption", vault)

    def sound():
        try:
            import sounddevice as sd
            n = len([d for d in sd.query_devices() if d.get("max_output_channels", 0) > 0])
            return f"{n} output devices"
        except Exception as e:
            return f"playback unavailable ({type(e).__name__})"
    check("sound", sound)

    if load_models:
        def models():
            import numpy as np
            from .engine import Models, Transcriber, speech_spans
            m = Models()
            keys = m.asr_keys()
            if not keys:
                raise RuntimeError("no speech model installed")
            x = np.zeros(16000 * 2, np.float32)
            speech_spans(x, m)
            if not m.has("speakers"):
                raise RuntimeError("speaker models missing")
            # Transcribe a five-second English clip that ships with the app, fully offline.
            from .audio import decode_flac_bytes
            clip = decode_flac_bytes((paths.app_dir() / "pct" / "resources" / "selftest.flac").read_bytes())
            spans = speech_spans(clip, m)
            if not spans:
                raise RuntimeError("speech detection found nothing in the test clip")
            t = Transcriber(m, 0)
            key = m.asr_for("standard", "en")
            segs, _ = t.whisper(key).transcribe(clip, language="en", beam_size=1, vad_filter=False)
            text = " ".join(s.text for s in segs).lower()
            if "test" not in text:
                raise RuntimeError(f"the test clip was transcribed as {text!r}")
            detail = f"{', '.join(keys)}; test clip heard as \"{text.strip()}\""
            if m.has("translate"):
                from .engine import Translator
                en = Translator(m, 0).translate_texts("translate", ["Καλησπέρα. Πώς είσαι σήμερα;"], "el")[0]
                if not en.strip() or "today" not in en.lower():
                    raise RuntimeError(f"the translation test gave {en!r}")
                detail += f"; translation test gave \"{en}\""
            return detail
        check("models", models)
    print(json.dumps(out, indent=2))
    return 0 if out["ok"] else 1


def speed_test() -> int:
    """Used by the installer: time the Standard model on the test clip, the way the app really runs it."""
    import time
    out = {"ok": False}
    try:
        from .audio import decode_flac_bytes
        from .engine import Models, Transcriber
        m = Models()
        if not m.has("whisper-turbo"):
            raise RuntimeError("the Standard speech model is not installed")
        clip = decode_flac_bytes((paths.app_dir() / "pct" / "resources" / "selftest.flac").read_bytes())
        tx = Transcriber(m, 0)
        t = time.perf_counter()
        model = tx.whisper("whisper-turbo")
        out["load_s"] = round(time.perf_counter() - t, 2)
        runs, text = [], ""
        for _ in range(2):
            t = time.perf_counter()
            segs, _info = model.transcribe(clip, language="en", beam_size=5, word_timestamps=True,
                                           vad_filter=False, condition_on_previous_text=False)
            text = " ".join(s.text for s in segs).strip()
            runs.append(time.perf_counter() - t)
        out.update(ok="test" in text.lower(), probe_s=round(min(runs), 3), threads=tx.threads, text=text)
        if not out["ok"]:
            out["error"] = f"the test clip was heard as {text!r}"
    except Exception as e:  # reported to the installer
        out["error"] = f"{type(e).__name__}: {e}"
    print(json.dumps(out))
    return 0 if out["ok"] else 1


def _excepthook(exc_type, exc, tb):
    text = "".join(traceback.format_exception(exc_type, exc, tb))
    from .jobs import brief_error
    log.error("Unhandled error: %s", brief_error(exc, text))      # the kind and the place, never the message
    try:
        from PySide6.QtWidgets import QApplication
        from .ui.common import tell
        if QApplication.instance():
            tell(None, APP_NAME, "Something went wrong. Your sessions are safe. If this keeps happening, restart "
                 "the app.", "warn", text)
    except Exception:
        pass


def main(argv=None) -> int:
    argv = list(argv or sys.argv)
    offline.enable()
    for name in ("stdout", "stderr"):
        if getattr(sys, name) is None:       # pythonw.exe has no console
            setattr(sys, name, open(os.devnull, "w"))
    _setup_logging()
    if "--self-test" in argv:
        return self_test(load_models="--no-models" not in argv)
    if "--speed-test" in argv:
        return speed_test()
    log.info("%s %s starting", APP_NAME, __version__)

    if sys.platform == "win32":
        try:
            import ctypes
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(APP_ID)
        except Exception:
            pass

    from PySide6.QtWidgets import QApplication
    from .ui import screen_fit, theme
    from .ui.common import tell
    app = QApplication(argv)
    app.setApplicationName(APP_NAME)
    app.setOrganizationName(APP_ID)
    theme.apply(app)
    screen_fit.install(app)
    app.setWindowIcon(theme.app_icon())
    sys.excepthook = _excepthook
    from . import setup_link
    link = setup_link.install(app)          # Setup can ask the app to close for an update; only an idle app does

    if not _single_instance():
        tell(None, APP_NAME, f"{APP_NAME} is already open. Look for it on the taskbar.")
        return 0

    from .ui.main_window import MainWindow
    from .ui.vault_dialogs import NewPassphraseDialog, SetupDialog, UnlockDialog
    from .vault import Vault

    paths.tidy_settings_file()                 # drops settings an earlier version kept but this one doesn't
    settings = paths.load_settings()
    vault = Vault(paths.vault_dir())
    if not vault.exists():
        if not SetupDialog(vault, settings).exec():
            return 0
    else:
        d = UnlockDialog(vault)
        if not d.exec():
            return 0
        if d.used_recovery:
            NewPassphraseDialog(vault, None, "You opened the app with your recovery key. Choose a new passphrase "
                                "now, so you do not need the key next time.").exec()

    win = MainWindow(vault, settings)
    link.busy = win.runner.busy             # never while a transcription or translation is running
    win.start()
    win.show()
    if settings.get("check_updates", True):
        from PySide6.QtCore import QTimer
        QTimer.singleShot(2000, lambda: win.check_for_updates(automatic=True))
    return app.exec()
