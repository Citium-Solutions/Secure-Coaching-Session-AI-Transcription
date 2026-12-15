"""Where things live on disk, and whether a folder is synced to a cloud service."""

from __future__ import annotations

import json
import os
import sys
import time
from pathlib import Path

from . import APP_ID, OLD_APP_IDS

IS_WINDOWS = sys.platform == "win32"


def app_dir() -> Path:
    """The folder holding main.pyw and the pct package."""
    return Path(__file__).resolve().parent.parent


def install_dir() -> Path:
    """The install root: it holds app, runtime and models."""
    return app_dir().parent


def models_dir() -> Path:
    override = os.environ.get("PCT_MODELS_DIR")
    return Path(override) if override else install_dir() / "models"


_DATA_DIR: Path | None = None


def _local_root() -> Path:
    if IS_WINDOWS:
        return Path(os.environ.get("LOCALAPPDATA") or Path.home() / "AppData" / "Local")
    return Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local" / "share")


def _has_vault(folder: Path) -> bool:
    return (folder / "Vault" / "vault.json").exists()


def _find_data_dir() -> Path:
    """The data folder, moving it from the app's earlier name the first time (1.0.8 renamed the app).

    A move is a rename on the same drive: it either happens completely or not at all. If it cannot
    happen now (the earlier version is still open, say), the old folder is used this time and the
    move is tried again next time. Nothing is ever deleted here.
    """
    root = _local_root()
    new = root / APP_ID
    if _has_vault(new):
        return new
    for old_id in OLD_APP_IDS:
        old = root / old_id
        if not old.is_dir():
            continue
        try:
            if new.exists():
                # Created before the move, for example by Setup's final check, so it holds no sessions:
                # set it aside, keeping whatever is in it, so the folder with the sessions can take its place.
                os.replace(new, root / f"{APP_ID}-set-aside-{int(time.time())}")
            os.replace(old, new)
            return new
        except OSError:
            return old
    return new


def data_dir() -> Path:
    """Per-user data. On Windows this is %LOCALAPPDATA%, which Windows never syncs."""
    global _DATA_DIR
    override = os.environ.get("PCT_DATA_DIR")
    if override:
        base = Path(override)
    else:
        if _DATA_DIR is None:
            _DATA_DIR = _find_data_dir()
        base = _DATA_DIR
    base.mkdir(parents=True, exist_ok=True)
    return base


def vault_dir() -> Path:
    return data_dir() / "Vault"


def logs_dir() -> Path:
    d = data_dir() / "Logs"
    d.mkdir(parents=True, exist_ok=True)
    return d


def settings_path() -> Path:
    return data_dir() / "settings.json"


# --------------------------------------------------------------------------- settings

DEFAULT_SETTINGS = {
    "recent_languages": [],              # languages chosen for recent recordings, latest first (languages only)
    "last_language": "",                 # the language chosen for the last recording
    "check_updates": True,               # ask GitHub for a newer version when the app starts (a separate program)
    "default_quality": "standard",       # "fast", "standard" or "accurate"
    "speakers_default": 2,
    "retention_audio_days": 90,          # 0 means keep until deleted
    "retention_transcript_days": 0,
    "auto_lock_minutes": 15,             # 0 means never
    "cpu_threads": 0,                    # 0 means automatic
    "export_note": True,                 # add a line saying how the transcript was made
    # Not kept here: the folder files were last saved to ("last_export_dir"). A folder name can be a
    # client's, and this file is not encrypted, so the app remembers it only until it closes.
    "speed": {},                         # model -> seconds of work per second of audio, as measured here
    "explainer_seen": "",                # version whose explanations the coach has been shown
    "coach_region": "",                  # where the coach is based, for the retention helper (nothing about clients)
}


def load_settings() -> dict:
    s = json.loads(json.dumps(DEFAULT_SETTINGS))      # a deep copy: the defaults hold lists
    try:
        with open(settings_path(), "r", encoding="utf-8") as f:
            stored = json.load(f)
        if isinstance(stored, dict):
            s.update({k: v for k, v in stored.items() if k in DEFAULT_SETTINGS})
            if "recent_languages" not in stored:
                # Before 1.0.8 the coach ticked their languages in Settings: they start the list.
                old = stored.get("session_languages") or [stored.get("default_language") or "en"]
                last = stored.get("last_language") or ""
                s["recent_languages"] = ([last] if last else []) + [c for c in old if c != last]
    except (OSError, ValueError):
        pass
    s["recent_languages"] = [c for c in (s.get("recent_languages") or []) if isinstance(c, str)][:RECENT_LANGUAGES]
    return s


RECENT_LANGUAGES = 6


def remember_language(s: dict, code: str) -> None:
    """The language of a new recording goes to the top of the list next time, and is chosen for you."""
    if not code or code == "auto":
        return
    s["last_language"] = code
    s["recent_languages"] = ([code] + [c for c in s.get("recent_languages") or [] if c != code])[:RECENT_LANGUAGES]


def tidy_settings_file() -> bool:
    """Rewrite settings.json without settings this version no longer keeps (such as the export folder, dropped in
    1.0.8-alpha.4). True if it was rewritten. Run once at start-up."""
    try:
        with open(settings_path(), "r", encoding="utf-8") as f:
            stored = json.load(f)
    except (OSError, ValueError):
        return False
    if not isinstance(stored, dict) or set(stored) <= set(DEFAULT_SETTINGS):
        return False
    save_settings(load_settings())
    return True


def save_settings(s: dict) -> None:
    p = settings_path()
    tmp = p.with_suffix(".tmp")
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump({k: s.get(k, v) for k, v in DEFAULT_SETTINGS.items()}, f, indent=2)
    from .vault import replace
    replace(tmp, p)


# --------------------------------------------------------------------------- cloud sync

_CLOUD_FOLDER_NAMES = {
    "dropbox": "Dropbox", "google drive": "Google Drive", "my drive": "Google Drive",
    "icloud drive": "iCloud", "iclouddrive": "iCloud", "box": "Box", "box sync": "Box",
    "pcloud drive": "pCloud", "mega": "MEGA", "sync": "Sync.com", "tresorit drive": "Tresorit",
}


def cloud_sync_provider(path) -> str | None:
    """Name the cloud service that syncs `path`, or None if it looks local only."""
    try:
        p = Path(path).expanduser().resolve()
    except OSError:
        p = Path(path)
    parts_lower = [part.lower() for part in p.parts]
    for var in ("OneDrive", "OneDriveCommercial", "OneDriveConsumer"):
        root = os.environ.get(var)
        if root:
            try:
                p.relative_to(Path(root).resolve())
                return "OneDrive"
            except (ValueError, OSError):
                pass
    for part in parts_lower:
        if part == "onedrive" or part.startswith("onedrive - ") or part.startswith("onedrive-"):
            return "OneDrive"
        if part.startswith("dropbox"):
            return "Dropbox"
        if part in _CLOUD_FOLDER_NAMES:
            # Only count these when they sit directly in the user's home folder.
            idx = parts_lower.index(part)
            home = [x.lower() for x in Path.home().parts]
            if parts_lower[:idx] == home or part in ("dropbox", "google drive", "my drive", "icloud drive", "iclouddrive"):
                return _CLOUD_FOLDER_NAMES[part]
    return None
