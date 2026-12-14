"""Builds Setup.exe with NSIS into dist/, and prints its SHA-256 fingerprint for the release notes.

    python tools/package.py

Needs NSIS 3 (makensis on the PATH, or installed in Program Files on Windows).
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


def makensis() -> str:
    found = shutil.which("makensis")
    for p in (found, r"C:\Program Files (x86)\NSIS\makensis.exe", r"C:\Program Files\NSIS\makensis.exe"):
        if p and Path(p).exists():
            return p
    sys.exit("NSIS isn't installed: get NSIS 3 from https://nsis.sourceforge.io and run this again.")


DIST.mkdir(exist_ok=True)
setup = DIST / f"{APP_ID}-Setup-{__version__}.exe"
r = subprocess.run([makensis(), "-V2", f"-DOUTFILE={setup}", "setup.nsi"], cwd=ROOT / "installer" / "setup",
                   capture_output=True, text=True)
if r.returncode != 0 or not setup.exists():
    sys.exit(r.stdout + r.stderr)
sha = hashlib.sha256(setup.read_bytes()).hexdigest()
(DIST / f"SHA256SUMS-{__version__}.txt").write_text(f"{sha}  {setup.name}\n", encoding="utf-8")
print(setup.name, round(setup.stat().st_size / 1e6, 2), "MB")
print("SHA-256", sha)
