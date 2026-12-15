"""Model manager: add or remove the AI models the transcriber uses.

This is a separate program from the transcriber. It is the only part that
connects to the internet (to GitHub and Hugging Face, to download models), and
it never opens your sessions.
"""
import os
import sys
import threading

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

from pathlib import Path  # noqa: E402

from PySide6.QtCore import QObject, Qt, Signal  # noqa: E402
from PySide6.QtWidgets import (QApplication, QCheckBox, QDialog, QHBoxLayout, QProgressBar,  # noqa: E402
                               QWidget)

from pct import APP_ID, APP_NAME, downloads as D, machine as M, paths, setup_link  # noqa: E402
from pct.ui import screen_fit, theme  # noqa: E402
from pct.ui.common import Banner, Card, ask, button, label, scrolling_body, tell  # noqa: E402


class Bridge(QObject):
    progress = Signal(float, str)
    done = Signal(str)
    speed = Signal(str)


class ModelManager(QDialog):
    def __init__(self):
        super().__init__()
        self.setWindowTitle(f"Models: {APP_NAME}")
        self.setWindowIcon(theme.app_icon())
        self.setMinimumSize(700, 720)
        self.catalog = D.load_catalog(Path(HERE) / "models.json")
        self.root = paths.models_dir()
        self.cancel = threading.Event()
        self.bridge = Bridge()
        self.bridge.progress.connect(self._progress)
        self.bridge.done.connect(self._done)
        lay, outer = scrolling_body(self)        # on a short screen the list scrolls; the buttons stay in view
        lay.addWidget(label("Speech and translation models", "H1"))
        lay.addWidget(Banner("This window downloads from GitHub and Hugging Face. The transcriber itself stays "
                             "offline and is not running any of this. Each model is pinned to the exact version "
                             "tested with this version of the app, and checked against its published fingerprint. "
                             "When a new version of the app comes with a newer model, it is offered here as an "
                             "update.", "info"))
        self.facts = M.facts(self.root)
        self.other_languages = coaches_in_other_languages(paths.load_settings())
        pc = Card(soft=False, spacing=4)
        pc.lay.addWidget(label("This computer", "H2"))
        self.pc_lines = label("", "Small")
        self.pc_lines.setTextInteractionFlags(Qt.TextSelectableByMouse)
        pc.lay.addWidget(self.pc_lines)
        srow = QHBoxLayout()
        self.speed_note = label("", "Small")
        srow.addWidget(self.speed_note, 1)
        self.speed_btn = button("Measure the speed again")
        self.speed_btn.clicked.connect(self._measure)
        srow.addWidget(self.speed_btn, 0, Qt.AlignTop)
        pc.lay.addLayout(srow)
        lay.addWidget(pc)
        self.rows = {}
        self.details = {}
        self.updates = {}
        box = Card(soft=True, spacing=8)
        inst = D.installed(self.root)
        for key, e in self.catalog.items():
            size = f"{e['size_mb'] / 1000:.1f} GB" if e["size_mb"] >= 1000 else f"{e['size_mb']} MB"
            cb = QCheckBox(f"{e['title']}  ({size})")
            cb.setChecked(key in inst)
            if e.get("required"):
                cb.setEnabled(key not in inst)
                cb.setChecked(True)
            box.lay.addWidget(cb)
            d = label("", "Small")
            box.lay.addWidget(d)
            up = QCheckBox(f"Update available: download the newer version tested with this app ({size})")
            up.setChecked(True)
            holder = QWidget()
            hl = QHBoxLayout(holder)
            hl.setContentsMargins(24, 0, 0, 4)
            hl.addWidget(up)
            holder.setVisible(D.update_available(key, self.catalog, inst))
            box.lay.addWidget(holder)
            up.holder = holder
            self.rows[key] = cb
            self.details[key] = d
            self.updates[key] = up
            up.toggled.connect(self._space)
        lay.addWidget(box)
        self.bridge.speed.connect(self._speed_done)
        self._describe()
        lay.addStretch(1)
        self.space = label("", "Small")
        outer.addWidget(self.space)
        self.bar = QProgressBar()
        self.bar.setRange(0, 1000)
        self.bar.hide()
        self.status = label("", "Muted")
        outer.addWidget(self.bar)
        outer.addWidget(self.status)
        row = QHBoxLayout()
        row.addStretch(1)
        self.close_btn = button("Close")
        self.apply_btn = button("Apply changes", primary=True)
        row.addWidget(self.close_btn)
        row.addWidget(self.apply_btn)
        outer.addLayout(row)
        self.close_btn.clicked.connect(self.close)
        self.apply_btn.clicked.connect(self._apply)
        for cb in self.rows.values():
            cb.toggled.connect(self._space)
        self._space()

    def _describe(self):
        data = M.load() or {}
        probe = data.get("probe_s")
        self.pc_lines.setText(M.summary_text(self.facts) + ". " + M.memory_verdict(self.facts.get("ram_gb"))[1])
        if probe:
            est = M.minutes_per_hour("whisper-turbo", probe)
            self.speed_note.setText(f"Measured {data.get('checked', '')}: the Standard model needs "
                                    f"{M.describe_range(*est)} for each hour of recording here.")
        else:
            self.speed_note.setText("The speed has not been measured yet. It needs the Standard model installed.")
        rec = M.recommend(self.facts, probe, self.other_languages)
        for key, e in self.catalog.items():
            bits = [e["detail"]]
            if e.get("required"):
                bits.append("Needed.")
            est = M.minutes_per_hour(key, probe, english=None if key != "translate" else False)
            if est and e.get("kind") in ("asr", "mt"):
                bits.append(f"Here: {M.describe_range(*est)} per hour of recording.")
            if key in rec:
                bits.append(rec[key][1])
            self.details[key].setText(" ".join(bits))

    def _measure(self):
        self.speed_btn.setEnabled(False)
        self.speed_note.setText("Measuring (usually under a minute)...")
        import subprocess
        import json as _json

        def work():
            try:
                out = subprocess.run([sys.executable, os.path.join(HERE, "main.pyw"), "--speed-test"],
                                     capture_output=True, text=True, errors="replace", cwd=HERE,
                                     creationflags=0x08000000 if sys.platform == "win32" else 0)
                r = _json.loads(out.stdout[out.stdout.index("{"):])
                if not r.get("ok"):
                    raise RuntimeError(r.get("error") or "the test did not finish")
                data = M.load() or {}
                data.update(probe_s=r["probe_s"], threads=r.get("threads"))
                M.save(data)
                self.bridge.speed.emit("")
            except Exception as e:  # shown to the user
                self.bridge.speed.emit(str(e) or type(e).__name__)
        threading.Thread(target=work, daemon=True).start()

    def _speed_done(self, err):
        self.speed_btn.setEnabled(True)
        self._describe()
        if err:
            self.speed_note.setText(f"The speed test did not work: {err}")

    def _changes(self):
        inst = D.installed(self.root)
        add = [k for k, cb in self.rows.items() if cb.isChecked() and k not in inst]
        add += [k for k, up in self.updates.items()
                if k in inst and self.rows[k].isChecked() and not up.holder.isHidden() and up.isChecked()]
        remove = [k for k, cb in self.rows.items() if not cb.isChecked() and k in inst and not self.catalog[k].get("required")]
        return add, remove

    def _space(self, *_):
        add, remove = self._changes()
        need = sum(self.catalog[k]["size_mb"] for k in add)
        free = D.free_space_mb(self.root)
        txt = f"Free space: {free / 1000:.1f} GB."
        if need:
            txt += f" Downloads selected: {need / 1000:.1f} GB."
        self.space.setText(txt)
        self.apply_btn.setEnabled(bool(add or remove) and need < free)

    def _apply(self):
        add, remove = self._changes()
        if remove and not ask(self, "Remove models", "Remove: " + ", ".join(self.catalog[k]["title"] for k in remove)
                              + "?", "Remove"):
            return
        for k in remove:
            D.remove_model(k, self.root)
        if not add:
            self.status.setText("Done.")
            return
        self.apply_btn.setEnabled(False)
        self.close_btn.setText("Stop")
        self.bar.show()
        self.cancel.clear()

        def work():
            try:
                for k in add:
                    D.install_model(k, self.catalog, self.root,
                                    progress=lambda d, t, lab: self.bridge.progress.emit(d / t if t else 0, lab),
                                    cancel=self.cancel)
                self.bridge.done.emit("")
            except Exception as e:  # shown to the user
                self.bridge.done.emit(str(e))
        threading.Thread(target=work, daemon=True).start()

    def _progress(self, frac, lab):
        self.bar.setValue(int(frac * 1000))
        self.status.setText(f"Downloading {lab}: {frac * 100:.0f}%")

    def _done(self, err):
        self.bar.hide()
        self.close_btn.setText("Close")
        inst = D.installed(self.root)
        for k, up in self.updates.items():
            up.holder.setVisible(D.update_available(k, self.catalog, inst))
        if err:
            self.status.setText("")
            tell(self, "Download", err if err != "Cancelled" else "Stopped. You can carry on later.", "warn")
        else:
            self.status.setText("Done. Restart the transcriber to use new models.")
        self._space()

    def closeEvent(self, ev):
        if not self.bar.isHidden():
            self.cancel.set()
        ev.accept()


def coaches_in_other_languages(settings: dict) -> bool:
    """For the recommendations: the languages of the recordings added so far, or Setup's answer to
    "are your sessions all in English, or in other languages too?"."""
    if any(c not in ("en", "auto") for c in settings.get("recent_languages") or []):
        return True
    if sys.platform == "win32":
        try:
            import winreg
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, rf"Software\{APP_ID}\Setup") as k:
                return str(winreg.QueryValueEx(k, "OtherLanguages")[0]) == "1"
        except OSError:
            pass
    return False


def main():
    app = QApplication(sys.argv)
    theme.apply(app)
    screen_fit.install(app)
    w = ModelManager()
    setup_link.install(app, lambda: not w.bar.isHidden())   # Setup may close this window, but never a download
    w.show()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
