"""Sets up Secure Coaching Session AI Transcription from the command line, and holds the steps Setup.exe uses.

Setup.exe (setup.nsi) runs setup_backend.py, which imports this module. Run on its own, this is
the console installer for IT teams: Install.cmd shows the overview, does step 1 (the Python
runtime) and then starts this.

Runs on the app's own private copy of Python, with only the standard library. Setup and the
model manager are the only parts that use the internet: to fetch the app's libraries from PyPI
and the speech models from GitHub and Hugging Face. Every library is pinned to an exact version
and checked against its SHA-256 hash; every model file is checked against its published hash.
Nothing about the user or their sessions is sent anywhere.

Exit codes: 0 finished, 1 something went wrong, 2 the user chose to stop.
"""

from __future__ import annotations

import argparse
import importlib
import importlib.metadata
import json
import os
import re
import shutil
import subprocess
import sys
import textwrap
import time
import zipfile
from pathlib import Path

APP_ID = "SecureCoachingTranscription"
APP_NAME = "Secure Coaching Session AI Transcription"
PUBLISHER = "Citium Solutions Limited"      # as in Setup (setup.nsi): shown in Settings > Apps
VERSION = "1.0.8-alpha.6"
FIREWALL_RULE = "Secure Coaching Session AI Transcription - block internet"
NO_WINDOW = 0x08000000
IS_WIN = sys.platform == "win32"
STEPS = 6
WIDTH = 76
LIBRARIES_MB = 185
SPEED_MBIT = 50
RERUN = "Install.cmd"          # what to run again to carry on; Setup.exe's backend changes it to "Setup"
RETRY_PAUSE = 20               # seconds to wait before trying a model again, so a short internet drop can recover


class Stop(Exception):
    """The user chose not to go on."""


# --------------------------------------------------------------------------- talking to the user

def say(text: str = "") -> None:
    print("  " + text if text else "", flush=True)


def para(text: str, indent: int = 2, hang: int = 0) -> None:
    for line in textwrap.wrap(text, WIDTH, initial_indent=" " * indent, subsequent_indent=" " * (indent + hang)):
        print(line, flush=True)


def step(n: int, title: str) -> None:
    print(flush=True)
    say("-" * (WIDTH - 4))
    say(f"Step {n} of {STEPS}: {title}")
    say("-" * (WIDTH - 4))


def yes(question: str, default: bool, auto: bool) -> bool:
    if auto:
        say(f"{question} {'Yes' if default else 'No'} (automatic)")
        return default
    hint = "[Y/n]" if default else "[y/N]"
    while True:
        try:
            ans = input(f"  {question} {hint} ").strip().lower()
        except EOFError:
            return default
        if not ans:
            return default
        if ans in ("y", "yes"):
            return True
        if ans in ("n", "no"):
            return False
        say("Please type Y for yes or N for no, then press Enter.")


def size_text(mb: float) -> str:
    return f"{mb / 1000:.1f} GB" if mb >= 1000 else f"{mb:.0f} MB"


def download_time(mb: float) -> str:
    minutes = mb * 8 / SPEED_MBIT / 60
    if minutes < 1.5:
        return "about a minute"
    return f"about {round(minutes)} minutes"


def move(src: Path, dst: Path, attempts: int = 40) -> None:
    """Rename, retrying while an antivirus scan holds a file open."""
    for i in range(attempts):
        try:
            os.replace(src, dst)
            return
        except PermissionError:
            if i == attempts - 1:
                raise SystemExit(f"  Could not move {src.name}. Close the app if it is open, then run {RERUN} again.")
            time.sleep(0.5)


def powershell(command: str, hidden: bool = True) -> subprocess.CompletedProcess:
    return subprocess.run(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", command],
                          capture_output=True, text=True, errors="replace",
                          creationflags=NO_WINDOW if (hidden and IS_WIN) else 0)


def ps_quote(text: str) -> str:
    return "'" + str(text).replace("'", "''") + "'"


# --------------------------------------------------------------------------- the app's files

def copy_app(src: Path, dest: Path) -> None:
    new, old = dest / "app.new", dest / "app.old"
    for p in (new, old):
        if p.exists():
            shutil.rmtree(p, ignore_errors=True)
    shutil.copytree(src / "app", new, ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
    if (dest / "app").exists():
        move(dest / "app", old)
    move(new, dest / "app")
    shutil.rmtree(old, ignore_errors=True)
    shutil.copy2(src / "installer" / "Uninstall.cmd", dest / "Uninstall.cmd")
    for doc in ("Guide.pdf", "README.txt"):
        if (src / doc).exists():
            shutil.copy2(src / doc, dest / doc)


# --------------------------------------------------------------------------- libraries

def _pins(src: Path) -> list[tuple[str, str]]:
    text = (src / "installer" / "requirements-win.txt").read_text(encoding="utf-8")
    return re.findall(r"^([A-Za-z0-9_.\-]+)==([^\s\\;]+)", text, re.M)


def missing_libraries(src: Path) -> list[str]:
    importlib.invalidate_caches()
    out = []
    for name, ver in _pins(src):
        try:
            have = importlib.metadata.version(name)
        except importlib.metadata.PackageNotFoundError:
            have = None
        if have != ver:
            out.append(name)
    return out


def pip_works(py: str) -> bool:
    return subprocess.call([py, "-m", "pip", "--version"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL) == 0


def install_packages(src: Path, on_line=None) -> None:
    """Install the pinned libraries. on_line, if given, receives pip's output line by line."""
    py = sys.executable
    wheels = src / "installer" / "wheels"
    if not pip_works(py):
        # A wheel is a zip file, and unpacking it into site-packages installs it. (Asking pip to install itself
        # from its own wheel is refused on Windows, where pip only changes itself when started as "python -m pip".)
        say("Setting up the package installer...")
        site = Path(py).parent / "Lib" / "site-packages"
        site.mkdir(parents=True, exist_ok=True)
        pip_whl = next(wheels.glob("pip-*.whl"))
        with zipfile.ZipFile(pip_whl) as z:
            z.extractall(site)
        importlib.invalidate_caches()
        if not pip_works(py):
            raise SystemExit("  The package installer could not be set up.")
    cmd = [py, "-m", "pip", "install", "--require-hashes", "--only-binary=:all:", "--no-deps", "--no-cache-dir",
           "--no-warn-script-location", "--disable-pip-version-check", "--progress-bar",
           "off" if on_line else "on", "-r", str(src / "installer" / "requirements-win.txt")]
    if on_line is None:
        say("Downloading and checking. This can take a few minutes...")
        code = subprocess.call(cmd)
    else:
        p = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, errors="replace",
                             creationflags=NO_WINDOW if IS_WIN else 0)
        for line in p.stdout:
            on_line(line.rstrip())
        code = p.wait()
    if code != 0:
        raise SystemExit("  The libraries could not be installed. Check your internet connection and run "
                         f"{RERUN} again; it carries on where it stopped.")
    importlib.invalidate_caches()   # site-packages was empty when this program started
    # ctranslate2 and onnxruntime need the Microsoft C++ runtime. PySide6 carries a copy; put it beside python.exe
    # so it is found even on computers without the Visual C++ Redistributable.
    runtime = Path(py).parent
    qt = runtime / "Lib" / "site-packages" / "PySide6"
    for dll in ("msvcp140.dll", "msvcp140_1.dll", "msvcp140_2.dll", "concrt140.dll", "vcruntime140_1.dll"):
        if (qt / dll).exists() and not (runtime / dll).exists():
            shutil.copy2(qt / dll, runtime / dll)


# --------------------------------------------------------------------------- models

def download_models(D, catalog: dict, root: Path, keys: list[str], update: tuple = (), report=None) -> None:
    """Download and check models. report(key, done, total, eta), if given, replaces the console progress line."""
    have = D.installed(root)
    todo = [k for k in keys if k not in have or k in update]
    need = sum(catalog[k]["size_mb"] for k in todo)
    free = D.free_space_mb(root)
    if need and free < need + 500:
        raise SystemExit(f"  Not enough free disk space: {need / 1000:.1f} GB is needed and {free / 1000:.1f} GB is free.")

    def note(text: str) -> None:
        """A dropped connection that is being tried again: a line in Setup's log, so it shows afterwards."""
        if not report:
            print(flush=True)            # end the console's progress line first
        say(text)

    for k in todo:
        title = catalog[k]["title"]
        state = {"last": 0.0, "t0": time.monotonic(), "b0": None}

        def show(done, total, _lab, title=title, state=state, k=k):
            now = time.monotonic()
            if state["b0"] is None:
                state["b0"], state["t0"] = done, now
            if now - state["last"] < 0.5 and done < total:
                return
            state["last"] = now
            pct = done / total * 100 if total else 0
            line = f"\r  {title}: {done / 1e6:,.0f} of {total / 1e6:,.0f} MB ({pct:.0f}%)"
            secs = now - state["t0"]
            got = done - state["b0"]
            eta = ""
            if secs > 3 and got > 0 and done < total:
                rate = got / secs
                left = (total - done) / rate
                eta = f"{rate / 1e6:.1f} MB/s, " + (f"about {left / 60:.0f} min left" if left >= 90
                                                     else "under 2 min left")
                line += ", " + eta
            if report:
                report(k, done, total, eta)
            else:
                print(line.ljust(WIDTH + 2), end="", flush=True)
        for attempt in range(2):
            try:
                D.install_model(k, catalog, root, progress=show, note=note)
                break
            except D.DownloadError as e:
                print(flush=True)
                if attempt == 1 or "403" in str(e):
                    raise SystemExit(f"  {e}\n  Run {RERUN} again to carry on where it stopped.")
                say(f"{e} Trying again in {RETRY_PAUSE} seconds...")
                time.sleep(RETRY_PAUSE)
        if not report:
            print(flush=True)
        say(f"{title}: downloaded and checked.")


def run_app(dest: Path, flag: str) -> dict | None:
    out = subprocess.run([sys.executable, str(dest / "app" / "main.pyw"), flag], capture_output=True,
                         text=True, errors="replace", cwd=str(dest / "app"),
                         creationflags=NO_WINDOW if IS_WIN else 0)
    try:
        return json.loads(out.stdout[out.stdout.index("{"):])
    except ValueError:
        say("The check could not run:")
        para(out.stderr.strip()[-1500:], 4)
        return None


def speed_test(dest: Path, M) -> float | None:
    say("Measuring how fast this computer runs the model (usually under a minute)...")
    r = run_app(dest, "--speed-test")
    if not r or not r.get("ok"):
        para("The speed test did not work" + (f" ({r.get('error')})" if r and r.get("error") else "")
             + ". Setup carries on; the final check will show more.")
        return None
    probe = float(r["probe_s"])
    data = M.load(dest) or {}
    data.update(probe_s=probe, threads=r.get("threads"), load_s=r.get("load_s"), version=VERSION)
    M.save(data, dest)
    per_hour = M.minutes_per_hour("whisper-turbo", probe)
    print(flush=True)
    para(f"Result: the Standard model needs {M.describe_range(*per_hour)} for each hour of recording on this "
         "computer (English is at the quicker end). While it works, other programs get priority, so you can "
         "keep using the computer, but it will feel slower.")
    if per_hour[1] > 75:
        para("That is slower than real time. The Light model in the next step can help.")
    return probe


def self_test(dest: Path) -> bool:
    say("Checking that everything works, offline...")
    result = run_app(dest, "--self-test")
    if result is None:
        return False
    names = {"libraries": "Libraries", "network blocked": "Network lock", "encryption": "Encryption",
             "sound": "Sound playback", "models": "Speech models"}
    for key, r in result["checks"].items():
        mark = "OK  " if r["ok"] else "FAIL"
        para(f"{mark} {names.get(key, key)}" + (f": {r.get('detail')}" if r.get("detail") else "")
             + (f": {r.get('error')}" if not r["ok"] else ""), 4, 5)
    return bool(result["ok"])


# --------------------------------------------------------------------------- Windows integration

def shortcut(dest: Path, folder: str) -> bool:
    if not IS_WIN:
        return False
    pyw = dest / "runtime" / "pythonw.exe"
    main = dest / "app" / "main.pyw"
    ico = dest / "app" / "pct" / "resources" / "app.ico"
    cmd = ("$w = New-Object -ComObject WScript.Shell; "
           f"$p = Join-Path ([Environment]::GetFolderPath('{folder}')) {ps_quote(APP_NAME + '.lnk')}; "
           "$s = $w.CreateShortcut($p); "
           f"$s.TargetPath = {ps_quote(pyw)}; $s.Arguments = {ps_quote(chr(34) + str(main) + chr(34))}; "
           f"$s.WorkingDirectory = {ps_quote(dest / 'app')}; $s.IconLocation = {ps_quote(str(ico) + ',0')}; "
           f"$s.Description = {ps_quote('Transcribe coaching sessions privately, offline')}; $s.Save()")
    r = powershell(cmd)
    if r.returncode != 0:
        say(f"Could not create the {folder.lower()} shortcut ({r.stderr.strip()[:200]}).")
        return False
    return True


def register_uninstall(dest: Path) -> bool:
    if not IS_WIN:
        return False
    import winreg
    size_kb = sum(f.stat().st_size for f in dest.rglob("*") if f.is_file()) // 1024
    key = winreg.CreateKey(winreg.HKEY_CURRENT_USER, rf"Software\Microsoft\Windows\CurrentVersion\Uninstall\{APP_ID}")
    values = {
        "DisplayName": APP_NAME, "DisplayVersion": VERSION, "Publisher": PUBLISHER,
        "InstallLocation": str(dest), "DisplayIcon": str(dest / "app" / "pct" / "resources" / "app.ico"),
        "UninstallString": f'"{dest / "Uninstall.cmd"}"',
    }
    for k, v in values.items():
        winreg.SetValueEx(key, k, 0, winreg.REG_SZ, v)
    for k, v in {"NoModify": 1, "NoRepair": 1, "EstimatedSize": int(size_kb)}.items():
        winreg.SetValueEx(key, k, 0, winreg.REG_DWORD, v)
    winreg.CloseKey(key)
    return True


def firewall_present() -> bool:
    if not IS_WIN:
        return False
    r = subprocess.run(["netsh", "advfirewall", "firewall", "show", "rule", f"name={FIREWALL_RULE}"],
                       capture_output=True, text=True, errors="replace", creationflags=NO_WINDOW)
    return r.returncode == 0 and FIREWALL_RULE.lower() in r.stdout.lower()


def firewall(dest: Path) -> bool:
    pyw = dest / "runtime" / "pythonw.exe"
    inner = (f"New-NetFirewallRule -DisplayName {ps_quote(FIREWALL_RULE)} -Direction Outbound -Action Block "
             f"-Program {ps_quote(pyw)} -Profile Any | Out-Null")
    outer = (f"Start-Process powershell -Verb RunAs -Wait -WindowStyle Hidden -ArgumentList "
             f"{ps_quote('-NoProfile -Command ' + inner)}")
    powershell(outer)
    ok = firewall_present()
    para("Done: Windows Firewall now blocks the app from the internet." if ok else
         "The firewall rule was not added (permission was not given). The app's own network lock still applies. "
         "You can add the rule later from Privacy in the app.")
    return ok


def launch(dest: Path) -> None:
    flags = (0x00000008 | 0x00000200) if IS_WIN else 0   # DETACHED_PROCESS | CREATE_NEW_PROCESS_GROUP
    exe = dest / "runtime" / "pythonw.exe" if IS_WIN else Path(sys.executable)
    try:
        subprocess.Popen([str(exe), str(dest / "app" / "main.pyw")], cwd=str(dest / "app"), creationflags=flags,
                         close_fds=True)
    except OSError:
        say(f"Open {APP_NAME} from the desktop or the Start menu.")


# --------------------------------------------------------------------------- the steps

def step_computer(dest: Path, M, catalog: dict, auto: bool) -> dict:
    step(2, "Checking this computer")
    f = M.facts(dest)
    for line in M.summary_lines(f):
        say(line)
    print(flush=True)
    level, text = M.memory_verdict(f.get("ram_gb"))
    para(("OK    " if level == "ok" else "NOTE  " if level == "warn" else "WARN  ") + text, 2, 6)
    base_mb = 25 + 520 + sum(e["size_mb"] for e in catalog.values() if e.get("required"))
    all_mb = base_mb + sum(e["size_mb"] for e in catalog.values() if not e.get("required"))
    free = f.get("free_gb")
    if free is not None:
        if free * 1000 < base_mb + 300:
            raise SystemExit(f"  Not enough disk space: setup needs about {size_text(base_mb)} and "
                             f"{free:.1f} GB is free. Free up some space, then run {RERUN} again.")
        note = "OK    " if free * 1000 > all_mb + 2000 else "NOTE  "
        para(f"{note}{free:.0f} GB of disk space is free. Setup needs about {size_text(base_mb)}, or "
             f"{size_text(all_mb)} with every optional model.", 2, 6)
    para("Setup measures the real speed in step 4, with the main speech model.", 2)
    if level == "fail" and not yes("This computer may struggle to run the app. Carry on anyway?", False, auto):
        raise Stop
    return f


def step_libraries(src: Path, auto: bool, skip: bool) -> None:
    step(3, "The app's software libraries")
    if skip:
        say("Skipped.")
        return
    missing = missing_libraries(src)
    total = len(_pins(src))
    if not missing:
        say(f"All {total} libraries are already installed, at the right versions.")
        return
    para(f"The app is built from {total} open-source libraries: for example Qt for its windows, PyAV to read "
         "recordings, CTranslate2 to run the AI models and cryptography for the encryption.")
    print(flush=True)
    dl = (f"about {LIBRARIES_MB} MB" if len(missing) == total
          else f"{len(missing)} of the {total} libraries are missing or out of date (up to {LIBRARIES_MB} MB)")
    say(f"Download:   {dl}, from pypi.org,")
    say("            the official Python package index. " + download_time(LIBRARIES_MB if len(missing) == total else 60)
        + f" at {SPEED_MBIT} Mbit/s.")
    say("Checks:     each file must match the fingerprint (SHA-256) written")
    say("            into this setup, or it is refused.")
    say("Goes into:  the app's own folder. Nothing else on Windows changes.")
    print(flush=True)
    if not yes("Download and install them now?", True, auto):
        raise Stop
    install_packages(src)


def step_main_models(dest: Path, D, M, catalog: dict, auto: bool) -> float | None:
    step(4, "The main speech models")
    root = dest / "models"
    req = [k for k, e in catalog.items() if e.get("required")]
    have = D.installed(root)
    todo = [k for k in req if k not in have]
    stale = [k for k in req if k in have and D.update_available(k, catalog, have)]
    if stale and not todo:
        mb = sum(catalog[k]["size_mb"] for k in stale)
        para("This version of the app was tested with newer versions of: "
             + ", ".join(catalog[k]["title"] for k in stale) + f". Updating them downloads {size_text(mb)}.")
        if yes("Update them now?", True, auto):
            download_models(D, catalog, root, stale, update=tuple(stale))
    if todo:
        para("These are the AI models that do the work. They are fixed files that run on this computer: they "
             "do not learn from your sessions, and nothing is sent back to the people who made them.")
        print(flush=True)
        for k in req:
            e = catalog[k]
            where = "huggingface.co" if e["type"] == "hf" else "github.com"
            say(f"  {e['title']:<28}{size_text(e['size_mb']):>8}")
            say(f"    {e['source'].split(' (')[0]}, from {where}")
        mb = sum(catalog[k]["size_mb"] for k in todo)
        print(flush=True)
        say(f"Download:   {size_text(mb)}. {download_time(mb).capitalize()} at {SPEED_MBIT} Mbit/s.")
        say("Checks:     every file must match its published fingerprint (SHA-256).")
        print(flush=True)
        if not yes("Download them now?", True, auto):
            raise Stop
        download_models(D, catalog, root, req)
    else:
        say("Already installed: " + ", ".join(catalog[k]["title"] for k in req) + ".")
    print(flush=True)
    return speed_test(dest, M)


def step_optional_models(dest: Path, D, M, catalog: dict, f: dict, probe: float | None, auto: bool,
                         other_languages: bool | None, forced: list[str] | None) -> list[str]:
    step(5, "Optional models")
    root = dest / "models"
    have = D.installed(root)
    optional = [k for k in ("whisper-large-v3", "translate", "whisper-small") if k in catalog]
    if forced is not None:
        chosen = [k for k in forced if k in catalog and k not in have]
        say("Chosen on the command line: " + (", ".join(catalog[k]["title"] for k in chosen) or "none") + ".")
    elif all(k in have and not D.update_available(k, catalog, have) for k in optional):
        say("All optional models are already installed.")
        return []
    else:
        para("Three more models are optional. Setup recommends the ones that suit you and this computer; "
             "press Enter to accept a recommendation.")
        print(flush=True)
        if other_languages is None:
            other_languages = yes("Do you run coaching sessions in languages other than English?", False, auto)
        rec = M.recommend(f, probe, other_languages)
        what = {
            "whisper-large-v3": "More accurate, especially for languages other than English, accents and unclear "
                                "audio. Slower than the Standard model.",
            "translate": "Makes an English version of a checked transcript, line by line, from about 100 "
                         "languages. ICF asks for one when it does not assess in the session's language.",
            "whisper-small": "A smaller model for computers with little memory or a slow processor. Less accurate.",
        }
        chosen = []
        n = 0
        for k in optional:
            e = catalog[k]
            n += 1
            print(flush=True)
            say(f"{n}. {e['title']}: {e['source'].split(' (')[0]} ({size_text(e['size_mb'])})")
            if k in have:
                if D.update_available(k, catalog, have):
                    say("   Installed, and a newer version tested with this app is available.")
                    if yes("   Update it?", True, auto):
                        chosen.append(k)
                else:
                    say("   Already installed.")
                continue
            para(what[k], 5)
            est = M.minutes_per_hour(k, probe, english=not other_languages)
            if est:
                para(f"On this computer: {M.describe_range(*est)} per hour of recording"
                     + (" in a language other than English (English is quicker)." if other_languages and k != "translate"
                        else "."), 5)
            ok, why = rec[k]
            para(why, 5)
            if yes("   Install it?", ok, auto):
                chosen.append(k)
    if not chosen:
        print(flush=True)
        para("No optional models chosen. You can add them at any time from Settings > Models in the app.")
        return []
    mb = sum(catalog[k]["size_mb"] for k in chosen)
    free = D.free_space_mb(root)
    print(flush=True)
    para(f"You chose: {', '.join(catalog[k]['title'] for k in chosen)}. That is {size_text(mb)} to download "
         f"({download_time(mb)} at {SPEED_MBIT} Mbit/s), with {free / 1000:.0f} GB of disk space free.")
    if not yes("Download them now?", True, auto):
        para("Skipped. You can add them later from Settings > Models in the app.")
        return []
    download_models(D, catalog, root, chosen, update=tuple(k for k in chosen if k in have))
    return chosen


def step_finish(dest: Path, auto: bool, catalog: dict, D) -> int:
    step(6, "Final check, shortcuts and firewall")
    ok = self_test(dest)
    print(flush=True)
    if IS_WIN:
        if shortcut(dest, "Programs"):
            say("Start menu: added.")
        if yes("Add a shortcut to your desktop as well?", True, auto):
            shortcut(dest, "Desktop")
        try:
            if register_uninstall(dest):
                say("Added to Windows Settings > Apps, so you can uninstall it like any other app.")
        except OSError:
            pass
        print(flush=True)
        if firewall_present():
            say("Windows Firewall already blocks the app from the internet.")
        else:
            say("Optional: a Windows Firewall rule")
            para("The app already blocks itself from the internet, from the inside. This rule adds a second, "
                 "separate lock that Windows enforces: Windows Firewall will refuse any internet connection from "
                 "the app's program file. If a fault or a future change ever made the app try to connect, Windows "
                 "would still stop it, and it is something you can show a client or an IT team.")
            para("It affects only this app: not your browser, email, Zoom or anything else. The model manager "
                 "(for adding models later) is a separate program, so it can still download when you ask it to.")
            para("Windows will ask for administrator permission. On a work computer, your IT team may need to do "
                 "this. You can also add it later from Privacy in the app.")
            print(flush=True)
            if yes("Add the firewall rule now?", True, auto):
                firewall(dest)
    print(flush=True)
    if not ok:
        para("Setup finished, but the check above found a problem. Run Install.cmd again, and if it still fails, "
             "send the lines above to whoever gave you the app.")
        return 1
    names = [catalog[k]["title"].replace("Speech: ", "") for k in D.installed(dest / "models")
             if catalog.get(k, {}).get("kind") in ("asr", "mt")]
    data_dir = Path(os.environ.get("LOCALAPPDATA") or Path.home()) / APP_ID
    say("Setup is complete.")
    say(f"  Installed in:   {dest}")
    say(f"  Models:         {', '.join(names)}")
    say(f"  Your sessions:  {data_dir} (encrypted)")
    para("From now on the app does not need the internet. You can test this: turn off Wi-Fi and use it.")
    print(flush=True)
    if yes("Open the app now?", True, auto):
        launch(dest)
    return 0


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--source", required=True)
    ap.add_argument("--dest", required=True)
    ap.add_argument("--yes", action="store_true", help="accept the recommendations without asking")
    ap.add_argument("--models", help="comma-separated optional models to add, e.g. whisper-large-v3")
    ap.add_argument("--other-languages", choices=("yes", "no"), help="answer for the languages question")
    ap.add_argument("--skip-packages", action="store_true")
    ap.add_argument("--skip-models", action="store_true")
    args = ap.parse_args()
    src, dest = Path(args.source).resolve(), Path(args.dest).resolve()
    dest.mkdir(parents=True, exist_ok=True)
    copy_app(src, dest)
    sys.path.insert(0, str(dest / "app"))
    from pct import downloads as D, machine as M    # the app's own modules: standard library only
    catalog = D.load_catalog(dest / "app" / "models.json")
    try:
        f = step_computer(dest, M, catalog, args.yes)
        step_libraries(src, args.yes, args.skip_packages)
        if args.skip_models:
            probe = (M.load(dest) or {}).get("probe_s")
        else:
            probe = step_main_models(dest, D, M, catalog, args.yes)
            forced = [m.strip() for m in args.models.split(",")] if args.models else None
            other = None if args.other_languages is None else args.other_languages == "yes"
            step_optional_models(dest, D, M, catalog, f, probe, args.yes, other, forced)
        return step_finish(dest, args.yes, catalog, D)
    except Stop:
        print(flush=True)
        para("Setup stopped at your request. Nothing more was downloaded. Run Install.cmd again whenever you "
             "are ready: it carries on from where it stopped.")
        return 2


if __name__ == "__main__":
    try:
        sys.exit(main())
    except KeyboardInterrupt:
        print()
        say("Stopped. Run Install.cmd again to carry on.")
        sys.exit(2)
