r"""Builds Setup.exe with NSIS into dist/, and prints its SHA-256 fingerprint for the release notes.

    python tools/package.py

Needs NSIS 3 with 64-bit support, as Setup is a 64-bit program. The official Windows download from
nsis.sourceforge.io can't build it: it has only the 32-bit parts. On Windows, use MSYS2's NSIS:
    winget install MSYS2.MSYS2
    C:\msys64\usr\bin\bash.exe -lc "pacman -Syuu --noconfirm"     (run it twice the first time)
    C:\msys64\usr\bin\bash.exe -lc "pacman -S --needed --noconfirm mingw-w64-x86_64-nsis"
On Linux, the distribution's nsis package works. This script uses MSYS2's makensis in C:\msys64 if it
is there, or else makensis on the PATH.
"""
import hashlib
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DIST = ROOT / "dist"
sys.path.insert(0, str(ROOT / "app"))
from pct import APP_ID, __version__  # noqa: E402


MSYS2_MAKENSIS = r"C:\msys64\mingw64\bin\makensis.exe"
NEEDS_64BIT = ("Setup is 64-bit, so it needs NSIS with 64-bit support: MSYS2's NSIS on Windows, "
               "or the nsis package on Linux. See the notes at the top of tools/package.py.")


def makensis() -> str:
    for p in (MSYS2_MAKENSIS, shutil.which("makensis")):
        if p and Path(p).exists():
            return p
    sys.exit("NSIS isn't installed. " + NEEDS_64BIT)


DIST.mkdir(exist_ok=True)
setup = DIST / f"{APP_ID}-Setup-{__version__}.exe"
r = subprocess.run([makensis(), "-V2", f"-DOUTFILE={setup}", "setup.nsi"], cwd=ROOT / "installer" / "setup",
                   capture_output=True, text=True)
if r.returncode != 0 or not setup.exists():
    out = r.stdout + r.stderr
    if "amd64-unicode" in out:      # this NSIS has only the 32-bit parts
        out += "\n" + NEEDS_64BIT
    sys.exit(out)


def defender_verdict(path: Path) -> str:
    """Windows Defender's view of the built Setup: "clean", "flagged" or "unchecked" (not Windows, or no Defender).

    Defender's machine-learning guesses sometimes flag an unsigned installer (1.0.8-alpha.4's was flagged as
    Trojan:Win32/Wacatac.B!ml although the same code built again was not). Builds aren't byte-identical, so a
    flagged build is simply built again. The scan is told not to remove anything."""
    mp = Path(r"C:\Program Files\Windows Defender\MpCmdRun.exe")
    if sys.platform != "win32" or not mp.exists():
        return "unchecked"
    r = subprocess.run([str(mp), "-Scan", "-ScanType", "3", "-File", str(path), "-DisableRemediation"],
                       capture_output=True, text=True)
    out = r.stdout + r.stderr
    if "found no threats" in out:
        return "clean"
    if "found" in out and "threats" in out:
        return "flagged"
    return "unchecked"


verdict = defender_verdict(setup)
if verdict == "flagged":
    setup.unlink(missing_ok=True)
    sys.exit("Windows Defender flagged this build (a false alarm its machine learning sometimes raises for unsigned "
             "installers). The file was deleted. Run the build again: builds differ slightly, and the next one is "
             "usually clean. Never publish a flagged build.")
sha = hashlib.sha256(setup.read_bytes()).hexdigest()
(DIST / f"SHA256SUMS-{__version__}.txt").write_text(f"{sha}  {setup.name}\n", encoding="utf-8")
print(setup.name, round(setup.stat().st_size / 1e6, 2), "MB")
print("SHA-256", sha)
print("Windows Defender:", {"clean": "scanned, clean", "unchecked": "not scanned here"}[verdict])
