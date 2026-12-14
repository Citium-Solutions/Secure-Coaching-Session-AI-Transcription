"""Downloads AI models. Used only by the installer, the model manager and the update check.

The transcriber app itself never imports this module: it has the network lock
switched on and contains no code that connects to the internet. This module
runs in those separate programs, and checks every file it downloads
against a published SHA-256 hash (pinned here for GitHub files, and as listed
by Hugging Face for model weights).
"""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import ssl
import tarfile
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

USER_AGENT = "SecureCoachingTranscription-setup/1.0"
HF = "https://huggingface.co"
HF_FILES = ("config.json", "preprocessor_config.json", "model.bin", "tokenizer.json",
            "vocabulary.json", "vocabulary.txt")


class DownloadError(Exception):
    pass


def _move(src, dst, attempts: int = 60) -> None:
    """Rename, retrying while Windows Defender scans a freshly downloaded file (big models take a while)."""
    for i in range(attempts):
        try:
            os.replace(src, dst)
            return
        except PermissionError:
            if i == attempts - 1:
                raise
            time.sleep(0.5)


def _context():
    try:  # pip carries truststore, which uses the Windows certificate store (works behind company proxies)
        from pip._vendor import truststore
        return truststore.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    except Exception:
        return ssl.create_default_context()


_CTX = None


def _open(url: str, headers: dict | None = None, timeout: int = 60):
    global _CTX
    if _CTX is None:
        _CTX = _context()
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, **(headers or {})})
    return urllib.request.urlopen(req, timeout=timeout, context=_CTX)


def load_catalog(path: Path) -> dict:
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def installed(models_root: Path) -> dict:
    try:
        with open(Path(models_root) / "installed.json", "r", encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def _save_installed(models_root: Path, data: dict) -> None:
    p = Path(models_root) / "installed.json"
    tmp = p.with_suffix(".tmp")
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2)
    _move(tmp, p)


# How long to wait before each new try after the connection drops (seconds). About two minutes in all,
# so a short Wi-Fi or broadband drop can recover. A download that is still making progress keeps going.
RETRY_WAITS = (3, 6, 12, 20, 30, 45)


def _wait(secs: float, cancel) -> None:
    """Sleep, but stop at once if the user cancels."""
    end = time.monotonic() + secs
    while True:
        if cancel is not None and cancel.is_set():
            raise DownloadError("Cancelled")
        left = end - time.monotonic()
        if left <= 0:
            return
        time.sleep(min(0.5, left))


def _final(e: BaseException) -> bool:
    """True for answers that trying again will not change (the site refused, or the file is not there)."""
    if isinstance(e, urllib.error.HTTPError):
        return 400 <= e.code < 500 and e.code not in (408, 429)
    return " 403 " in f" {e} "


def _could_not(what: str, url: str, e: BaseException) -> DownloadError:
    host = urllib.parse.urlparse(url).hostname or ""
    site = ("Hugging Face (huggingface.co and hf.co)" if "hugging" in url or "hf.co" in url
            else host or "the download site")
    return DownloadError(
        f"Could not download {what} ({e}). Check that this computer is connected to the internet. "
        f"If you are on a work network, it may block {site}. Ask your IT team to allow it, then try again.")


_NETWORK = (urllib.error.URLError, TimeoutError, ConnectionError, OSError)


def _fetch(url: str, dest: Path, size: int | None, progress, cancel, label: str, base: int, total: int,
           note=None) -> None:
    """Download with resume into dest.part, then move into place.

    If the connection drops, or ends before the whole file has arrived, wait and carry on from where
    it stopped (an HTTP Range request). Each try that gets some of the file starts the waits again.
    note(text), if given, hears about each such drop, for a log."""
    part = dest.with_name(dest.name + ".part")
    failures = 0
    while True:
        have = part.stat().st_size if part.exists() else 0
        if size and have > size:
            part.unlink()
            have = 0
        if size and have == size:
            break
        start = have
        headers = {"Range": f"bytes={have}-"} if have else {}
        try:
            with _open(url, headers) as r:
                mode = "ab" if (have and getattr(r, "status", 200) == 206) else "wb"
                if mode == "wb":
                    have = start = 0
                with open(part, mode) as f:
                    last = 0.0
                    while True:
                        if cancel is not None and cancel.is_set():
                            raise DownloadError("Cancelled")
                        chunk = r.read(1 << 20)
                        if not chunk:
                            break
                        f.write(chunk)
                        have += len(chunk)
                        now = time.monotonic()
                        if progress and now - last > 0.25:
                            progress(base + have, total, label)
                            last = now
            if not size or have >= size:
                break
            raise ConnectionError(f"the connection ended after {have:,} of {size:,} bytes")
        except _NETWORK as e:
            if have > start:
                failures = 0            # it was making progress: start the waits again
            if _final(e) or failures >= len(RETRY_WAITS):
                raise _could_not(dest.name, url, e) from e
            if note:
                got = f"{have / 1e6:,.0f} of {size / 1e6:,.0f} MB" if size else f"{have / 1e6:,.0f} MB"
                note(f"{label}: {dest.name} stopped at {got} ({e}). Trying again in {RETRY_WAITS[failures]:g} "
                     "seconds, carrying on from there.")
            _wait(RETRY_WAITS[failures], cancel)
            failures += 1
    if size and part.stat().st_size != size:
        raise DownloadError(f"{dest.name} did not download completely. Please try again.")
    _move(part, dest)


def _get_json(url: str, what: str, cancel=None, note=None):
    """A small download (a list of files), tried again like _fetch if the connection drops."""
    failures = 0
    while True:
        try:
            with _open(url) as r:
                return json.loads(r.read())
        except (*_NETWORK, ValueError) as e:     # ValueError: the answer was cut off part-way
            if _final(e) or failures >= len(RETRY_WAITS):
                raise _could_not(what, url, e) from e
            if note:
                note(f"Couldn't get {what} ({e}). Trying again in {RETRY_WAITS[failures]:g} seconds.")
            _wait(RETRY_WAITS[failures], cancel)
            failures += 1


def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def _git_sha1(path: Path) -> str:
    size = path.stat().st_size
    h = hashlib.sha1(f"blob {size}\0".encode())
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def hf_file_list(repo: str, revision: str = "main", wanted=HF_FILES, note=None) -> list[dict]:
    entries = _get_json(f"{HF}/api/models/{repo}/tree/{revision}", f"the list of files for {repo}", note=note)
    files = [e for e in entries if e.get("type") == "file" and e.get("path") in wanted]
    if not any(e["path"] == "model.bin" for e in files):
        raise DownloadError(f"The model files were not found at {repo}.")
    return files


def plan(entry: dict, note=None) -> list[dict]:
    """The files to fetch for one catalog entry, with sizes and how to check them."""
    if entry["type"] == "files":
        return [dict(f) for f in entry["files"]]
    if entry["type"] == "hf":
        out = []
        rev = entry.get("revision", "main")
        for e in hf_file_list(entry["repo"], rev, tuple(entry.get("include") or HF_FILES), note=note):
            item = {"url": f"{HF}/{entry['repo']}/resolve/{rev}/{e['path']}", "name": e["path"], "size": e.get("size")}
            if e.get("lfs"):
                item["sha256"] = e["lfs"]["oid"]
                item["size"] = e["lfs"].get("size", item["size"])
            else:
                item["git_sha1"] = e.get("oid")
            out.append(item)
        return out
    raise DownloadError(f"Unknown model type {entry['type']}")


def install_model(key: str, catalog: dict, models_root: Path, progress=None, cancel=None, note=None) -> None:
    """Download one model, check every file, and record it. note(text), if given, hears about each dropped
    connection that is tried again (Setup writes it in its log; otherwise they pass quietly)."""
    entry = catalog[key]
    models_root = Path(models_root)
    models_root.mkdir(parents=True, exist_ok=True)
    final = models_root / entry["folder"]
    work = models_root / (entry["folder"] + ".download")
    work.mkdir(parents=True, exist_ok=True)
    files = plan(entry, note)
    total = sum(int(f.get("size") or 0) for f in files)
    base = 0
    for f in files:
        name = f.get("name") or f["url"].rsplit("/", 1)[-1]
        dest = work / name
        if not (dest.exists() and f.get("size") and dest.stat().st_size == f["size"]):
            _fetch(f["url"], dest, f.get("size"), progress, cancel, entry["title"], base, total, note)
        if f.get("sha256") and _sha256(dest) != f["sha256"]:
            dest.unlink()
            raise DownloadError(f"{name} did not pass its integrity check. Please try again.")
        if f.get("git_sha1") and _git_sha1(dest) != f["git_sha1"]:
            dest.unlink()
            raise DownloadError(f"{name} did not pass its integrity check. Please try again.")
        if f.get("extract"):
            with tarfile.open(dest, "r:*") as tar:
                for member, target in f["extract"].items():
                    src = tar.extractfile(member)
                    if src is None:
                        raise DownloadError(f"{member} is missing from {name}.")
                    with open(work / target, "wb") as out:
                        shutil.copyfileobj(src, out)
            dest.unlink()
        base += int(f.get("size") or 0)
        if progress:
            progress(base, total, entry["title"])
    if final.exists():
        shutil.rmtree(final)
    _move(work, final)
    data = installed(models_root)
    data[key] = {k: v for k, v in entry.items() if k not in ("files", "type")}
    data[key]["installed"] = time.strftime("%Y-%m-%d")
    data[key]["pin"] = pin(entry)
    _save_installed(models_root, data)


def pin(entry: dict) -> str:
    """The exact version a catalog entry asks for: a Hugging Face revision, or the files' fingerprints."""
    if entry.get("type") == "hf":
        return f"hf:{entry.get('repo')}@{entry.get('revision', 'main')}"
    return "files:" + hashlib.sha256("|".join(f.get("sha256", "") for f in entry.get("files", [])).encode()).hexdigest()[:16]


def update_available(key: str, catalog: dict, have: dict) -> bool:
    """True when this version of the app was tested with a different version of an installed model."""
    entry, inst = catalog.get(key), have.get(key)
    if not entry or not inst:
        return False
    if inst.get("pin"):
        return inst["pin"] != pin(entry)
    if entry.get("type") == "hf":           # installed before pins were recorded (1.0.4 and earlier)
        return (inst.get("repo"), inst.get("revision")) != (entry.get("repo"), entry.get("revision"))
    return False


def remove_model(key: str, models_root: Path) -> None:
    models_root = Path(models_root)
    data = installed(models_root)
    entry = data.pop(key, None)
    if entry:
        shutil.rmtree(models_root / entry["folder"], ignore_errors=True)
    _save_installed(models_root, data)


def free_space_mb(path: Path) -> int:
    path = Path(path)
    while not path.exists():
        path = path.parent
    return int(shutil.disk_usage(path).free / 1e6)
