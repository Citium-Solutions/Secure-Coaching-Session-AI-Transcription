"""The downloading half of Setup.exe.

Setup.exe (setup.nsi) copies the app's files and fetches the Python runtime, then runs this with
the app's own Python to install the libraries, download the speech models chosen on its
Components page, measure the computer's speed and test everything offline.

It reports to Setup's window. Setup's progress bar and status line belong to another process, so
they are set with window messages (Windows copies WM_SETTEXT's text across processes). Each line
printed here appears in Setup's list of details. A full log goes to setup-log.txt in the install
folder, and the outcome goes to the --result file (an INI file) for Setup's last page.

If Setup's window is closed while this runs, this stops too. Downloads resume where they
stopped the next time Setup runs.

Exit codes: 0 done (the result may still carry a warning), 1 failed, 3 Setup was closed.
"""

from __future__ import annotations

import argparse
import ctypes
import os
import sys
import threading
import time
import traceback
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))       # the runtime's ._pth file leaves the script's folder off sys.path
import install as I  # noqa: E402

I.RERUN = "Setup"
_log_file = None


# --------------------------------------------------------------------------- reporting

def log(text: str) -> None:
    if _log_file:
        try:
            _log_file.write(time.strftime("%H:%M:%S ") + text + "\n")
            _log_file.flush()
        except OSError:
            pass


def out(text: str = "") -> None:
    """A line for Setup's list of details, and the log."""
    log(text)
    try:
        print(text, flush=True)
    except OSError:              # Setup has gone, and its end of the pipe with it
        os._exit(3)


class Window:
    """Setup's own progress bar and status line, in Setup's process."""

    WM_SETTEXT = 0x000C
    PBM_SETPOS = 0x0402
    PBM_SETRANGE32 = 0x0406
    SMTO_ABORTIFHUNG = 0x0002
    STEPS = 1000

    def __init__(self, bar: int, status: int):
        self.bar, self.status = bar, status
        self.user32 = None
        self.last_pos = -1
        self.last_text = None
        if I.IS_WIN and (bar or status):
            u = ctypes.WinDLL("user32", use_last_error=True)
            u.SendMessageTimeoutW.argtypes = [ctypes.c_void_p, ctypes.c_uint, ctypes.c_size_t, ctypes.c_void_p,
                                              ctypes.c_uint, ctypes.c_uint, ctypes.POINTER(ctypes.c_size_t)]
            u.SendMessageTimeoutW.restype = ctypes.c_ssize_t
            self.user32 = u
            if bar:
                self._send(bar, self.PBM_SETRANGE32, 0, self.STEPS)

    def _send(self, hwnd: int, msg: int, wparam: int, lparam) -> None:
        if not self.user32 or not hwnd:
            return
        result = ctypes.c_size_t()
        self.user32.SendMessageTimeoutW(hwnd, msg, wparam, lparam, self.SMTO_ABORTIFHUNG, 2000, ctypes.byref(result))

    def progress(self, fraction: float) -> None:
        pos = int(max(0.0, min(1.0, fraction)) * self.STEPS)
        if pos != self.last_pos:
            self.last_pos = pos
            self._send(self.bar, self.PBM_SETPOS, pos, None)

    def text(self, text: str) -> None:
        if text == self.last_text:
            return
        self.last_text = text
        if self.user32 and self.status:
            buf = ctypes.create_unicode_buffer(text)
            self._send(self.status, self.WM_SETTEXT, 0, ctypes.addressof(buf))


class Plan:
    """Shares the progress bar between the jobs, roughly by how long each one takes."""

    def __init__(self, win: Window, start: float, jobs: list[tuple[str, float]]):
        self.win, self.start = win, start
        self.jobs = [(name, max(0.01, w)) for name, w in jobs]
        self.total = sum(w for _, w in self.jobs) or 1.0
        self.current = None

    def _offset(self, name: str) -> tuple[float, float]:
        done = 0.0
        for n, w in self.jobs:
            if n == name:
                return done, w
            done += w
        return done, 0.0

    def at(self, name: str, fraction: float = 0.0) -> None:
        self.current = name
        done, w = self._offset(name)
        share = (done + w * max(0.0, min(1.0, fraction))) / self.total
        self.win.progress(self.start + (1.0 - self.start) * share)

    def status(self, text: str, quiet: bool = False) -> None:
        self.win.text(text)
        if not quiet:
            log("status: " + text)


def watch_setup(pid: int) -> None:
    """Stop when Setup closes (Windows only). Setup passes its own process id: the program that
    starts this for Setup is a helper of its own, which outlives Setup."""
    if not I.IS_WIN or not pid:
        return
    k = ctypes.WinDLL("kernel32", use_last_error=True)
    k.OpenProcess.restype = ctypes.c_void_p
    k.OpenProcess.argtypes = [ctypes.c_uint, ctypes.c_int, ctypes.c_uint]
    k.WaitForSingleObject.argtypes = [ctypes.c_void_p, ctypes.c_uint]
    handle = k.OpenProcess(0x00100000, 0, pid)     # SYNCHRONIZE
    if not handle:
        return

    def wait():
        k.WaitForSingleObject(handle, 0xFFFFFFFF)
        log("Setup was closed, so this stopped. What was downloaded is kept; Setup carries on from here next time.")
        os._exit(3)

    threading.Thread(target=wait, daemon=True).start()


def _say(text: str = "") -> None:
    out(text.strip())


I.say = _say        # install.py's own messages go to Setup's details list too, without the console indent


def folder_size_kb(root: Path) -> int:
    """The install folder's size, for Settings > Apps. It reads sizes from the folder listings and
    never opens a file: opening thousands of files would make antivirus software check each one."""
    total = 0
    stack = [str(root)]
    while stack:
        folder = stack.pop()
        try:
            with os.scandir(folder) as entries:
                for e in entries:
                    try:
                        if e.is_dir(follow_symlinks=False):
                            stack.append(e.path)
                        elif e.is_file(follow_symlinks=False):
                            total += e.stat(follow_symlinks=False).st_size
                    except OSError:
                        pass
        except OSError:
            pass
    return total // 1024


def write_result(path: Path, **values) -> None:
    lines = ["[result]"] + [f"{k}={' '.join(str(v).split())}" for k, v in values.items()]
    # UTF-16 with a byte order mark: the form Windows' INI functions read as Unicode.
    path.write_text("\r\n".join(lines) + "\r\n", encoding="utf-16")


# --------------------------------------------------------------------------- the jobs

def libraries(src: Path, plan: Plan) -> None:
    missing = I.missing_libraries(src)
    total = len(I._pins(src))
    if not missing:
        out(f"Libraries: all {total} are already installed, at the right versions.")
        return
    plan.at("libraries")
    plan.status("Downloading the app's libraries from pypi.org...")
    out(f"Libraries: downloading {len(missing)} of {total} from pypi.org, the Python package index...")
    count = [0]

    def on_line(line: str) -> None:
        log("pip: " + line)
        if line.startswith("Collecting "):
            count[0] += 1
            name = line.split()[1].split("==")[0]
            plan.at("libraries", count[0] / (total + 4))
            plan.status(f"Downloading the app's libraries: {min(count[0], total)} of {total} ({name})", quiet=True)
        elif line.startswith("Installing collected packages"):
            plan.at("libraries", total / (total + 4))
            plan.status("Installing the libraries. This takes a minute or two...")

    I.install_packages(src, on_line)
    plan.at("libraries", 1.0)
    out(f"Libraries: {total} installed, each checked against its SHA-256 fingerprint.")


def models(D, catalog: dict, root: Path, todo: list[str], stale: list[str], plan: Plan) -> None:
    if not todo:
        return

    def report(key: str, done: int, total: int, eta: str) -> None:
        plan.at("model:" + key, done / total if total else 0.0)
        title = catalog[key]["title"]
        pct = done * 100 // total if total else 0
        plan.status(f"Downloading {title}: {done / 1e6:,.0f} of {total / 1e6:,.0f} MB ({pct}%)"
                    + (f", {eta}" if eta else ""), quiet=True)

    for k in todo:
        e = catalog[k]
        where = "huggingface.co" if e["type"] == "hf" else "github.com"
        verb = "updating" if k in stale else "downloading"
        out(f"{e['title']}: {verb} {I.size_text(e['size_mb'])} from {where}...")
        plan.at("model:" + k)
        plan.status(f"Downloading {e['title']} ({I.size_text(e['size_mb'])})...")
        I.download_models(D, catalog, root, [k], update=tuple(x for x in [k] if x in stale), report=report)
        plan.at("model:" + k, 1.0)


def speed(dest: Path, M, plan: Plan) -> str:
    data = M.load(dest) or {}
    probe = data.get("probe_s")
    if not probe or data.get("version") != I.VERSION:
        plan.at("speed")
        plan.status("Measuring how fast this computer runs the speech model (usually under a minute)...")
        out("Speed: measuring how fast this computer runs the Standard model...")
        r = I.run_app(dest, "--speed-test")
        if r and r.get("ok"):
            probe = float(r["probe_s"])
            data.update(probe_s=probe, threads=r.get("threads"), load_s=r.get("load_s"), version=I.VERSION)
            M.save(data, dest)
        else:
            out("Speed: the measurement did not work" + (f" ({r.get('error')})" if r and r.get("error") else "")
                + ". The app learns the speed as you use it.")
            probe = None
    plan.at("speed", 1.0)
    per_hour = M.minutes_per_hour("whisper-turbo", probe) if probe else None
    if not per_hour:
        return ""
    text = (f"On this computer, a one-hour recording takes {M.describe_range(*per_hour)} to transcribe with "
            "the Standard model (English is at the quicker end).")
    out("Speed: " + text)
    return text


def final_check(dest: Path, plan: Plan) -> tuple[bool, str]:
    plan.at("check")
    plan.status("Checking that everything works, offline...")
    out("Final check, offline:")
    result = I.run_app(dest, "--self-test")
    plan.at("check", 1.0)
    if result is None:
        return False, "The final check could not run."
    names = {"libraries": "Libraries", "network blocked": "Network lock", "encryption": "Encryption",
             "sound": "Sound playback", "models": "Speech models"}
    failed = []
    for key, r in result["checks"].items():
        label = names.get(key, key)
        out(f"  {'OK  ' if r['ok'] else 'FAIL'} {label}" + (f": {r.get('detail')}" if r.get("detail") else "")
            + (f": {r.get('error')}" if not r["ok"] else ""))
        if not r["ok"]:
            failed.append(label)
    if failed:
        return False, "The final check found a problem with: " + ", ".join(failed) + "."
    return True, ""


# --------------------------------------------------------------------------- main

def main() -> int:
    global _log_file
    ap = argparse.ArgumentParser()
    ap.add_argument("--source", required=True, help="the folder holding installer/ (requirements and wheels)")
    ap.add_argument("--dest", required=True, help="the install folder")
    ap.add_argument("--models", default="", help="optional models chosen in Setup, comma-separated")
    ap.add_argument("--result", required=True, help="where to write the outcome, as an INI file")
    ap.add_argument("--bar", type=int, default=0, help="Setup's progress bar (a window handle)")
    ap.add_argument("--status", type=int, default=0, help="Setup's status line (a window handle)")
    ap.add_argument("--start", type=float, default=0.05, help="where on the progress bar this part starts")
    ap.add_argument("--setup-pid", type=int, default=0, help="Setup's process id: stop if Setup closes")
    ap.add_argument("--skip-packages", action="store_true", help="for testing")
    args = ap.parse_args()
    try:
        sys.stdout.reconfigure(errors="replace")
    except (AttributeError, ValueError):
        pass
    src, dest, result = Path(args.source).resolve(), Path(args.dest).resolve(), Path(args.result)
    try:
        _log_file = open(dest / "setup-log.txt", "a", encoding="utf-8")
        _log_file.write(f"\n===== {I.APP_NAME} setup, {time.strftime('%Y-%m-%d %H:%M:%S')} =====\n")
    except OSError:
        _log_file = None
    watch_setup(args.setup_pid)
    win = Window(args.bar, args.status)

    sys.path.insert(0, str(dest / "app"))
    from pct import downloads as D, machine as M    # the app's own modules: standard library only
    from pct import __version__ as app_version
    I.VERSION = app_version
    catalog = D.load_catalog(dest / "app" / "models.json")
    root = dest / "models"
    have = D.installed(root)
    wanted = [k for k, e in catalog.items() if e.get("required")]
    wanted += [k.strip() for k in args.models.split(",") if k.strip() in catalog and k.strip() not in wanted]
    stale = [k for k in wanted if k in have and D.update_available(k, catalog, have)]
    todo = [k for k in wanted if k not in have or k in stale]

    need_libs = not args.skip_packages and bool(I.missing_libraries(src))
    jobs = [("libraries", 185 + 180 if need_libs else 1)]
    jobs += [("model:" + k, catalog[k]["size_mb"]) for k in todo]
    jobs += [("speed", 240), ("check", 120)]
    plan = Plan(win, args.start, jobs)
    log("models wanted: " + ", ".join(wanted) + "; to download: " + (", ".join(todo) or "none"))

    try:
        if args.skip_packages:
            out("Libraries: skipped (test run).")
        else:
            libraries(src, plan)
        mb = sum(catalog[k]["size_mb"] for k in todo)
        if todo:
            free = D.free_space_mb(root)
            if free < mb + 500:
                raise SystemExit(f"Not enough free disk space: the models need {I.size_text(mb)} and "
                                 f"{I.size_text(free)} is free. Free up some space, or untick some models, "
                                 "then run Setup again.")
        else:
            out("Speech models: already installed and up to date.")
        models(D, catalog, root, todo, stale, plan)
        speed_text = speed(dest, M, plan)
        ok, problem = final_check(dest, plan)
    except SystemExit as e:
        message = " ".join(str(e.code if e.code is not None else "").split()) or "Setup stopped."
        out(message)
        write_result(result, status="failed", message=message)
        return 1
    except Exception as e:      # noqa: BLE001 - anything unexpected is reported, not hidden
        log(traceback.format_exc())
        message = f"Something unexpected went wrong ({type(e).__name__}: {e})."
        out(message)
        write_result(result, status="failed", message=message)
        return 1

    installed = D.installed(root)
    names = [catalog[k]["title"].replace("Speech: ", "") for k in catalog
             if k in installed and catalog[k].get("kind") in ("asr", "mt")]
    size_kb = folder_size_kb(dest)          # Setup records it in Settings > Apps
    if ok:
        out("Everything works.")
        write_result(result, status="done", message="", speed=speed_text, models=", ".join(names), size_kb=size_kb)
    else:
        out(problem)
        write_result(result, status="warning", speed=speed_text, models=", ".join(names), size_kb=size_kb,
                     message=problem + " The details are in setup-log.txt in the install folder. Running Setup "
                                       "again often fixes it.")
    win.progress(1.0)
    plan.status("Finished.")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except KeyboardInterrupt:
        sys.exit(3)
