"""Model downloads survive a short internet drop: a cut-off download resumes, a failed lookup is tried again,
and Setup's log notes each drop, so it shows afterwards.

No real downloads: the connection is a fake that plays back a script (data, a cut-off, a failed DNS lookup).
"""
import _paths  # noqa: F401  first: the app's path, the models, and a safety net for real sessions
import hashlib
import io
import json
import socket
import sys
import tempfile
import time
import urllib.error
from pathlib import Path

sys.path.insert(0, str(_paths.REPO / "installer"))
from pct import downloads as D  # noqa: E402
import install as I  # noqa: E402

slept = []
time.sleep = lambda s: slept.append(s)          # no real waiting in this test
D.RETRY_WAITS = (0.01, 0.01, 0.01)
I.RETRY_PAUSE = 7
said = []
I.say = lambda text="": said.append(text)       # what Setup would write in its log

BLOB = bytes(range(256)) * 12_000               # about 3 MB, standing in for model.bin
SHA = hashlib.sha256(BLOB).hexdigest()
REPO, REV = "example/whisper-test", "0123abcd"
TREE = f"{D.HF}/api/models/{REPO}/tree/{REV}"
BIN = f"{D.HF}/{REPO}/resolve/{REV}/model.bin"
CATALOG = {"test": {"type": "hf", "repo": REPO, "revision": REV, "include": ["model.bin"],
                    "folder": "whisper-test", "title": "Test model", "size_mb": 3}}
LISTING = json.dumps([{"type": "file", "path": "model.bin", "size": len(BLOB),
                       "lfs": {"oid": SHA, "size": len(BLOB)}}]).encode()


class Reply(io.BytesIO):
    def __init__(self, data: bytes, status: int = 200):
        super().__init__(data)
        self.status = status


def dns_failure():
    return urllib.error.URLError(socket.gaierror(11001, "getaddrinfo failed"))


def fake_network(script):
    """script: a list of (url, what) in the order the requests should come. what is bytes, (bytes, status),
    an exception, or a function of the Range start that returns one of those."""
    calls = []

    def _open(url, headers=None, timeout=60):
        rng = (headers or {}).get("Range", "")
        start = int(rng[6:-1]) if rng else 0
        calls.append((url, start))
        assert script, f"unexpected request {url}"
        want, what = script.pop(0)
        assert url == want, (url, want)
        if callable(what):
            what = what(start)
        if isinstance(what, BaseException):
            raise what
        data, status = what if isinstance(what, tuple) else (what, 200)
        return Reply(data, status)
    D._open = _open
    return calls


# 1. What the tester saw: model.bin stops part-way with no error, then the internet is down for a moment
#    (the DNS lookup fails), then it comes back. The download carries on from where it stopped.
cut = 1_200_000
root = Path(tempfile.mkdtemp(prefix="sct-dl-"))
calls = fake_network([
    (TREE, dns_failure()),                          # the list of files: lookup fails once...
    (TREE, LISTING),                                # ...then works
    (BIN, BLOB[:cut]),                              # the connection ends early, without an error
    (BIN, dns_failure()),                           # the internet is still down
    (BIN, lambda start: (BLOB[start:], 206)),       # back: the rest, from where it stopped
])
I.download_models(D, CATALOG, root, ["test"], report=lambda *a: None)
got = (root / "whisper-test" / "model.bin").read_bytes()
assert got == BLOB, "the resumed file must match, byte for byte"
assert [s for u, s in calls if u == BIN] == [0, cut, cut], calls
assert D.installed(root)["test"]["pin"] == f"hf:{REPO}@{REV}"
print("1 cut-off download resumed and passed its SHA-256 check")

# ...and Setup's log notes each of the three drops, in order, in plain words.
notes = [t for t in said if "Trying again" in t]
assert len(notes) == 3, notes
assert notes[0].startswith(f"Couldn't get the list of files for {REPO} (") and "getaddrinfo failed" in notes[0] \
    and notes[0].endswith("Trying again in 0.01 seconds."), notes[0]
assert notes[1] == ("Test model: model.bin stopped at 1 of 3 MB (the connection ended after 1,200,000 of 3,072,000 "
                    "bytes). Trying again in 0.01 seconds, carrying on from there."), notes[1]
assert notes[2].startswith("Test model: model.bin stopped at 1 of 3 MB (") and "getaddrinfo failed" in notes[2], notes[2]
assert said[-1] == "Test model: downloaded and checked.", said[-1]
print("1 Setup's log noted each drop:", *notes, sep="\n    ")

# 2. Resuming only checks the hash at the end: a resumed file with a wrong byte is refused.
root = Path(tempfile.mkdtemp(prefix="sct-dl-"))
bad = BLOB[:cut] + b"\x00" + BLOB[cut + 1:]
fake_network([(TREE, LISTING), (BIN, bad[:cut]), (BIN, lambda start: (bad[start:], 206)),
              (TREE, LISTING), (BIN, lambda start: (bad[start:], 200))])
try:
    I.download_models(D, CATALOG, root, ["test"], report=lambda *a: None)
    raise AssertionError("a file with the wrong SHA-256 must not be installed")
except SystemExit as e:
    assert "integrity check" in str(e), e
assert not (root / "whisper-test").exists()
print("2 a resumed file with the wrong hash is refused")

# 3. The internet stays down: a friendly DownloadError, never a raw URLError.
fake_network([(TREE, dns_failure())] * (len(D.RETRY_WAITS) + 1))
try:
    D.hf_file_list(REPO, REV)
    raise AssertionError("expected a DownloadError")
except D.DownloadError as e:
    msg = str(e)
    assert "Could not download the list of files" in msg and "connected to the internet" in msg \
        and "Hugging Face" in msg, msg
print("3 no internet:", msg[:80], "...")

# 4. ...and Setup's own retry waits before trying again, then says how to carry on.
slept.clear()
root = Path(tempfile.mkdtemp(prefix="sct-dl-"))
fake_network([(TREE, dns_failure())] * (2 * (len(D.RETRY_WAITS) + 1)))
try:
    I.download_models(D, CATALOG, root, ["test"], report=lambda *a: None)
    raise AssertionError("expected Setup to stop")
except SystemExit as e:
    assert "connected to the internet" in str(e) and "again to carry on" in str(e), e
assert 7 in slept, slept
print("4 Setup paused", I.RETRY_PAUSE, "seconds before trying again")

# 5. Refused by the site (403, for example a work network blocking it): no pointless retries.
fake_network([(TREE, urllib.error.HTTPError(TREE, 403, "Forbidden", {}, None))])
try:
    D.hf_file_list(REPO, REV)
    raise AssertionError("expected a DownloadError")
except D.DownloadError as e:
    assert "403" in str(e) and "work network" in str(e), e
print("5 a refusal is reported at once")

print("test_download_retry OK")
