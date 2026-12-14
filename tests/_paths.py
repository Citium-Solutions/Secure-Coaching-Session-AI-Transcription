"""Shared paths for the tests and screenshot scripts, and a safety net.

Import this first in every test (`import _paths`). It:
- puts app/ on the import path,
- points everything the app would keep (sessions, settings, logs) at a throwaway folder, and points
  LOCALAPPDATA and XDG_DATA_HOME there too, so no test can ever reach the coach's real encrypted sessions
  (%LOCALAPPDATA%\\SecureCoachingTranscription, or PrivateCoachingTranscriber from before 1.0.8),
- finds speech models for the tests that need real ones (read only).
"""

from __future__ import annotations

import os
import shutil
import sys
import tempfile
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
APP = REPO / "app"
DATA = Path(__file__).resolve().parent / "data"     # synthetic test dialogues (made with Piper TTS; no real people)
SHOTS = REPO / ".shots"                             # screenshots from the shot_*.py scripts (not committed)


def _installed_models() -> Path | None:
    local = os.environ.get("LOCALAPPDATA")
    if local:
        p = Path(local) / "Programs" / "SecureCoachingTranscription" / "models"
        if (p / "installed.json").exists():
            return p
    return None


# Speech models, read only: PCT_TEST_MODELS if set, else the installed app's, else .models in the repository.
MODELS = Path(os.environ.get("PCT_TEST_MODELS") or _installed_models() or REPO / ".models")

# The safety net. Work it out before LOCALAPPDATA is replaced below.
SANDBOX = Path(tempfile.mkdtemp(prefix="sct-test-"))
os.environ["PCT_DATA_DIR"] = str(SANDBOX / "data")
os.environ["LOCALAPPDATA"] = str(SANDBOX / "local")
os.environ["XDG_DATA_HOME"] = str(SANDBOX / "local")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ["PCT_MODELS_DIR"] = str(MODELS)

if str(APP) not in sys.path:
    sys.path.insert(0, str(APP))


def has_models(*folders: str) -> bool:
    """True if the models folder has these model folders (for example "whisper-turbo", "translate")."""
    return (MODELS / "installed.json").exists() and all((MODELS / f).exists() for f in folders)


def skip_unless_models(*folders: str) -> None:
    if not has_models(*folders):
        need = f" ({', '.join(folders)})" if folders else ""
        print(f"SKIPPED: needs the speech models{need} in {MODELS} (set PCT_TEST_MODELS)")
        sys.exit(0)


def models_copy(catalog: dict) -> Path:
    """A throwaway models folder with its own installed.json, whose model folders point at the real ones.
    For tests that change the catalog: the real models folder is never written to."""
    d = Path(tempfile.mkdtemp(prefix="sct-models-"))
    import json
    (d / "installed.json").write_text(json.dumps(catalog), encoding="utf-8")
    for entry in catalog.values():
        folder = entry.get("folder") if isinstance(entry, dict) else None
        if not folder or (d / folder).exists() or not (MODELS / folder).exists():
            continue
        _link_dir(MODELS / folder, d / folder)
    return d


def _link_dir(src: Path, dst: Path) -> None:
    try:
        os.symlink(src, dst, target_is_directory=True)
        return
    except OSError:
        pass
    if sys.platform == "win32":
        try:
            import _winapi
            _winapi.CreateJunction(str(src), str(dst))   # no special rights needed, unlike symlinks
            return
        except OSError:
            pass
    shutil.copytree(src, dst)


SHOTS.mkdir(exist_ok=True)
