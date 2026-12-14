"""Clicks through Setup.exe and Uninstall.exe under Wine, with a stand-in Python, taking screenshots.

Usage: python3 wine_setup_test.py <Setup.exe> <shots folder> <mode>
Modes: install, install-old (an earlier version, under the old name), cancel, fail,
       maintain-update and maintain-uninstall (Setup run again over an installation),
       migrate (Setup over an installation under the old name), uninstall-keep, uninstall-delete
"""
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

SETUP = Path(sys.argv[1])
SHOTS = Path(sys.argv[2])
MODE = sys.argv[3] if len(sys.argv) > 3 else "install"
SHOTS.mkdir(parents=True, exist_ok=True)
PREFIX = Path(os.environ.get("WINEPREFIX", "/tmp/wineprefix"))
STUB = Path(os.environ.get("STUB_DIR", "/tmp/stub"))   # python.exe and pythonw.exe built from stub.c and gui.c
ENV = dict(os.environ, WINEPREFIX=str(PREFIX), DISPLAY=":99", WINEDEBUG="-all")
LOCAL = PREFIX / "drive_c/users/root/AppData/Local"
NEW_ID, OLD_ID = "SecureCoachingTranscription", "PrivateCoachingTranscriber"
APP_ID = OLD_ID if MODE == "install-old" else NEW_ID
DEST = LOCAL / f"Programs/{APP_ID}"
DATA = LOCAL / APP_ID
OLD_DEST, OLD_DATA = LOCAL / f"Programs/{OLD_ID}", LOCAL / OLD_ID
UNINST = r"HKCU\Software\Microsoft\Windows\CurrentVersion\Uninstall" + "\\"
WINE = "/usr/lib/wine/wine64"


def shot(name):
    time.sleep(0.8)
    subprocess.run(["import", "-window", "root", str(SHOTS / f"{name}.png")], env=ENV, check=False)


def key(k):
    subprocess.run(["xdotool", "key", k], env=ENV, check=False)
    time.sleep(1.2)


def click(x, y):
    subprocess.run(["xdotool", "mousemove", str(x), str(y), "click", "1"], env=ENV, check=False)
    time.sleep(1.2)


def windows():
    r = subprocess.run(["xdotool", "search", "--name", "."], env=ENV, capture_output=True, text=True)
    out = []
    for w in r.stdout.split():
        n = subprocess.run(["xdotool", "getwindowname", w], env=ENV, capture_output=True, text=True).stdout.strip()
        if n:
            out.append((w, n))
    return out


def wait_title(part, timeout=40):
    t0 = time.time()
    while time.time() - t0 < timeout:
        for w, n in windows():
            if part in n:
                subprocess.run(["xdotool", "windowactivate", "--sync", w], env=ENV, check=False)
                subprocess.run(["xdotool", "windowfocus", w], env=ENV, check=False)
                return w
        time.sleep(0.5)
    raise SystemExit(f"no window with {part!r}: {windows()}")


def reg(key_path):
    r = subprocess.run([WINE, "reg", "query", key_path], env=ENV, capture_output=True, text=True)
    return r.stdout


def report():
    for app_id in (NEW_ID, OLD_ID):
        print(f"registry {app_id}:", (reg(UNINST + app_id).strip() or "none").replace("\r", "")[:900])
    start = PREFIX / "drive_c/users/root/AppData/Roaming/Microsoft/Windows/Start Menu/Programs"
    print("start menu:", sorted(p.name for p in start.glob("*.lnk")))
    print("desktop:", sorted(p.name for p in (PREFIX / "drive_c/users/root/Desktop").glob("*.lnk")))
    for d in (LOCAL / f"Programs/{NEW_ID}", LOCAL / f"Programs/{OLD_ID}"):
        print(f"{d.name}:", sorted(p.name for p in d.iterdir()) if d.exists() else "not there")


def finish_install(prefix):
    time.sleep(7)
    shot(f"{prefix}07_installed")
    key("Return")
    shot(f"{prefix}08_finish")
    key("space")                    # untick "Open the app now"
    key("Return")


if MODE in ("maintain-update", "maintain-uninstall", "migrate"):
    proc = subprocess.Popen([WINE, str(SETUP)], env=dict(ENV, STUB_STEPS="40"))
    wait_title("Setup")
    time.sleep(2)
    p = {"maintain-update": "m", "maintain-uninstall": "n", "migrate": "g"}[MODE]
    shot(f"{p}01_welcome")
    key("Return")
    shot(f"{p}02_already_installed")
    if MODE == "maintain-uninstall":
        click(int(os.environ.get("UNINSTALL_X", "200")), int(os.environ.get("UNINSTALL_Y", "300")))
        shot("n03_uninstall_chosen")
        key("Return")
        time.sleep(3)
        print("setup closed:", proc.poll() is not None)
        wait_title("Uninstall")
        time.sleep(2)
        shot("n04_uninstaller")
        key("Return")               # keep sessions, Uninstall
        time.sleep(4)
        shot("n05_removed")
        key("Return")
        shot("n06_finish")
        key("Return")
        time.sleep(3)
        print("data folder:", "kept" if DATA.exists() else "deleted")
        report()
        sys.exit(0)
    key("Return")                   # Update
    shot(f"{p}03_computer")
    key("Return")
    shot(f"{p}04_choose")
    key("Return")                   # Update: the folder page is skipped
    time.sleep(2.5)
    shot(f"{p}06_installing")
    finish_install(p)
    time.sleep(2)
    print("setup exit:", proc.wait(timeout=30))
    print("old data folder:", "there" if OLD_DATA.exists() else "not there", "| new:", "there" if (LOCAL / NEW_ID).exists() else "not there")
    report()
    sys.exit(0)

if MODE in ("install", "install-old", "cancel", "fail"):
    if MODE in ("install", "install-old"):
        for d in (LOCAL / f"Programs/{NEW_ID}", LOCAL / f"Programs/{OLD_ID}", LOCAL / NEW_ID, LOCAL / OLD_ID):
            shutil.rmtree(d, ignore_errors=True)
        for app_id in (NEW_ID, OLD_ID):
            subprocess.run([WINE, "reg", "delete", UNINST + app_id, "/f"], env=ENV, capture_output=True)
            subprocess.run([WINE, "reg", "delete", "HKCU\\Software\\" + app_id, "/f"], env=ENV, capture_output=True)
        for lnk in (PREFIX / "drive_c/users/root/Desktop").glob("*.lnk"):
            lnk.unlink()
        start = PREFIX / "drive_c/users/root/AppData/Roaming/Microsoft/Windows/Start Menu/Programs"
        for lnk in start.glob("*.lnk"):
            lnk.unlink()
    (DEST / "runtime").mkdir(parents=True, exist_ok=True)
    shutil.copy(STUB / "python.exe", DEST / "runtime/python.exe")
    shutil.copy(STUB / "pythonw.exe", DEST / "runtime/pythonw.exe")
    (DATA / "Vault").mkdir(parents=True, exist_ok=True)
    (DATA / "Vault/vault.json").write_text('{"test": "key file"}' * 50)
    env = dict(ENV, STUB_STEPS="120" if MODE == "cancel" else "40")
    if MODE == "fail":
        env["STUB_FAIL"] = "1"
    proc = subprocess.Popen([WINE, str(SETUP)], env=env)
    wait_title("Setup")
    time.sleep(2)
    shot("s01_welcome")
    key("Return")
    shot("s02_before")
    key("Return")
    shot("s03_computer")
    key("Return")
    shot("s04_components")
    key("Return")
    shot("s05_folder")
    key("Return")
    time.sleep(2.5)
    shot("s06_installing")
    if MODE == "cancel":
        key("Escape")               # Cancel
        time.sleep(1)
        shot("s06b_cancel_question")
        key("Return")               # Yes
        time.sleep(3)
        print("setup still running:", proc.poll() is None)
        time.sleep(3)
        r = subprocess.run(["pgrep", "-af", "python.exe"], capture_output=True, text=True)
        print("stub processes left:", r.stdout.strip() or "none")
        sys.exit(0)
    if MODE == "fail":
        time.sleep(7)
        shot("s07_installed")
        key("Return")       # the error message box
        time.sleep(1)
        shot("s07b_after_failure")
        key("Escape")
        sys.exit(0)
    finish_install("s")
    time.sleep(2)
    print("setup exit:", proc.wait(timeout=30))
    report()
    print("stub args:", Path(PREFIX / "drive_c/stub-args.txt").read_text()[-400:])
else:
    proc = subprocess.Popen([WINE, str(DEST / "Uninstall.exe")], env=ENV)
    wait_title("Uninstall")
    time.sleep(2)
    shot("u01_sessions")
    if MODE == "uninstall-delete":
        click(254, 419)             # "Delete my sessions for good"
        shot("u01b_delete_chosen")
        click(644, 565)             # Uninstall
        time.sleep(1)
        shot("u02_confirm_delete")
        key("Return")               # the question's default button is No
        time.sleep(1)
        shot("u02b_after_no")
        click(644, 565)             # Uninstall again
        time.sleep(1)
        key("Left")                 # Yes
        key("Return")
    else:
        key("Return")
    time.sleep(4)
    shot("u03_removed")
    key("Return")
    shot("u04_finish")
    key("Return")
    time.sleep(3)
    print("left in install folder:", sorted(p.name for p in DEST.iterdir()) if DEST.exists() else "folder removed")
    print("data folder:", "kept" if DATA.exists() else "deleted")
    report()
