"""Sessions in the vault: a consent record, the audio and the transcript."""

from __future__ import annotations

import io
import time
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path

import numpy as np

from .vault import DamagedFile, Vault, shred

PROFILE_FILE = "profile.enc"


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def parse_iso(s: str | None) -> datetime | None:
    if not s:
        return None
    try:
        d = datetime.fromisoformat(s)
        return d if d.tzinfo else d.replace(tzinfo=timezone.utc)
    except ValueError:
        return None


def new_meta(**kw) -> dict:
    meta = {
        "id": uuid.uuid4().hex,
        "label": "",
        "created": now_iso(),
        "session_date": datetime.now().date().isoformat(),
        "language": "en",
        "duration": 0.0,
        "mode": "single",                 # "single" recording, or "tracks" (one file per speaker)
        "tracks": [],                     # [{"name": "mix"}] or [{"name": "coach"}, {"name": "client"}]
        "num_speakers": 2,
        "speakers": {},                   # speaker id -> label, e.g. {"S1": "Coach", "S2": "Client"}
        "speaker_check_needed": False,
        "status": "new",                  # new, queued, transcribing, ready, failed
        "error": "",
        "progress": 0.0,
        "consent": {},
        "quality": "standard",
        "model": "",
        "reviewed": False,
        "reviewed_at": "",
        "translation": {"status": "none", "model": "", "reviewed": False, "reviewed_at": ""},
        "audio_deleted_at": "",
        "source_name": "",
        "events": [],                     # short audit trail: what happened when, no content
    }
    meta.update(kw)
    return meta


class Store:
    def __init__(self, vault: Vault):
        self.vault = vault

    @property
    def sessions_root(self) -> Path:
        return self.vault.root / "sessions"

    def session_dir(self, sid: str) -> Path:
        if not sid or not all(c in "0123456789abcdef" for c in sid):
            raise ValueError("bad session id")
        return self.sessions_root / sid

    # ---------------------------------------------------------------- profile
    def load_profile(self) -> dict:
        p = self.vault.root / PROFILE_FILE
        if not p.exists():
            return {"coach_name": ""}
        try:
            return self.vault.read_json(p)
        except DamagedFile:
            return {"coach_name": ""}

    def save_profile(self, profile: dict) -> None:
        self.vault.write_json(self.vault.root / PROFILE_FILE, profile)

    # ---------------------------------------------------------------- sessions
    def list_sessions(self) -> list[dict]:
        out = []
        if not self.sessions_root.exists():
            return out
        for d in self.sessions_root.iterdir():
            mp = d / "meta.enc"
            if not mp.exists():
                continue
            try:
                out.append(self.vault.read_json(mp))
            except (DamagedFile, ValueError):
                out.append(new_meta(id=d.name, label="(damaged session)", status="failed",
                                    error="This session's files could not be read."))
        out.sort(key=lambda m: (m.get("session_date", ""), m.get("created", "")), reverse=True)
        return out

    def create(self, meta: dict) -> dict:
        d = self.session_dir(meta["id"])
        (d / "audio").mkdir(parents=True, exist_ok=True)
        self.log(meta, "Session created")
        self.save_meta(meta)
        return meta

    def save_meta(self, meta: dict) -> None:
        self.vault.write_json(self.session_dir(meta["id"]) / "meta.enc", meta)

    def load_meta(self, sid: str) -> dict:
        return self.vault.read_json(self.session_dir(sid) / "meta.enc")

    @staticmethod
    def log(meta: dict, what: str) -> None:
        meta.setdefault("events", []).append({"at": now_iso(), "what": what})
        meta["events"] = meta["events"][-200:]

    def save_transcript(self, sid: str, transcript: dict) -> None:
        self.vault.write_json(self.session_dir(sid) / "transcript.enc", transcript)

    def load_transcript(self, sid: str) -> dict:
        p = self.session_dir(sid) / "transcript.enc"
        if not p.exists():
            return {"segments": []}
        return self.vault.read_json(p)

    # ---------------------------------------------------------------- audio
    def audio_path(self, sid: str, track: str) -> Path:
        if not track.isalnum():
            raise ValueError("bad track name")
        return self.session_dir(sid) / "audio" / f"{track}.enc"

    def has_audio(self, meta: dict) -> bool:
        return any(self.audio_path(meta["id"], t["name"]).exists() for t in meta.get("tracks", []))

    def write_audio(self, sid: str, track: str, pcm16k: np.ndarray) -> None:
        from .audio import encode_flac
        self.vault.write_bytes(self.audio_path(sid, track), encode_flac(pcm16k))

    def read_audio(self, sid: str, track: str) -> np.ndarray:
        from .audio import decode_flac_bytes
        return decode_flac_bytes(self.vault.read_bytes(self.audio_path(sid, track)))

    def read_mix(self, meta: dict) -> np.ndarray | None:
        """The whole session as one 16 kHz mono signal (tracks are mixed)."""
        from .audio import mix
        tracks = [t["name"] for t in meta.get("tracks", []) if self.audio_path(meta["id"], t["name"]).exists()]
        if not tracks:
            return None
        return mix([self.read_audio(meta["id"], t) for t in tracks])

    def delete_audio(self, meta: dict) -> None:
        for t in meta.get("tracks", []):
            p = self.audio_path(meta["id"], t["name"])
            if p.exists():
                shred(p)
        meta["audio_deleted_at"] = now_iso()
        self.log(meta, "Recording deleted")
        self.save_meta(meta)

    def delete_session(self, sid: str) -> None:
        d = self.session_dir(sid)
        if not d.exists():
            return
        for p in sorted(d.rglob("*"), key=lambda x: len(x.parts), reverse=True):
            if p.is_file():
                shred(p)
            else:
                try:
                    p.rmdir()
                except OSError:
                    pass
        try:
            d.rmdir()
        except OSError:
            pass

    # ---------------------------------------------------------------- retention
    def purge_expired(self, settings: dict) -> dict:
        """Apply the retention settings. Returns counts of what was removed."""
        now = datetime.now(timezone.utc)
        audio_days = int(settings.get("retention_audio_days") or 0)
        text_days = int(settings.get("retention_transcript_days") or 0)
        removed = {"recordings": 0, "sessions": 0}
        for meta in self.list_sessions():
            created = parse_iso(meta.get("created"))
            if not created or meta.get("status") in ("queued", "transcribing"):
                continue
            age = now - created
            if text_days and age > timedelta(days=text_days):
                self.delete_session(meta["id"])
                removed["sessions"] += 1
                continue
            if audio_days and age > timedelta(days=audio_days) and not meta.get("audio_deleted_at") and self.has_audio(meta):
                self.delete_audio(meta)
                removed["recordings"] += 1
        return removed
