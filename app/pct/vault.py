"""Encrypted storage for sessions.

Everything the app keeps (recordings, transcripts, consent records, settings
that could identify a client) is encrypted with AES-256-GCM before it touches
the disk.

Keys
    A random 256-bit master key encrypts all data. The master key itself is
    stored twice, each copy sealed with a key derived (scrypt) from:
      * the coach's passphrase, and
      * a one-time recovery key shown when the vault is created.
    Either one unlocks the vault. Without both, the data cannot be read by
    anyone, including the app's author.

Files
    Each file gets its own key, derived from the master key with HKDF and a
    random salt, and is sealed in 1 MiB chunks (a "STREAM" construction): every
    chunk has its own nonce and tag, and the final chunk is marked, so a file
    that is cut short or reordered fails to open rather than giving wrong data.
    Chunking lets the app read a long recording without decrypting it all.
"""

from __future__ import annotations

import base64
import io
import json
import os
import secrets
import time
from pathlib import Path

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.hkdf import HKDF
from cryptography.hazmat.primitives.kdf.scrypt import Scrypt

MAGIC = b"PCTE"
FORMAT_VERSION = 1
CHUNK_LOG2 = 20                      # 1 MiB plaintext per chunk
CHUNK = 1 << CHUNK_LOG2
TAG = 16
HEADER_LEN = 4 + 1 + 1 + 16 + 7      # magic, version, chunk size, salt, nonce prefix

PASSPHRASE_KDF = {"n": 2 ** 17, "r": 8, "p": 1}
RECOVERY_KDF = {"n": 2 ** 14, "r": 8, "p": 1}
RECOVERY_ALPHABET = "ABCDEFGHJKMNPQRSTVWXYZ23456789"   # no 0/O, 1/I/L, U
MIN_PASSPHRASE = 10


class VaultError(Exception):
    pass


class WrongKey(VaultError):
    pass


class DamagedFile(VaultError):
    pass


def _retry(fn, *args, attempts: int = 25):
    """Retry a file operation that an antivirus scan or a sync tool may briefly block on Windows."""
    for i in range(attempts):
        try:
            return fn(*args)
        except PermissionError:
            if i == attempts - 1:
                raise
            time.sleep(0.2)


def replace(src, dst) -> None:
    _retry(os.replace, src, dst)


def _b64(b: bytes) -> str:
    return base64.b64encode(b).decode("ascii")


def _unb64(s: str) -> bytes:
    return base64.b64decode(s.encode("ascii"))


def _derive(secret: str, salt: bytes, params: dict) -> bytes:
    data = secret.encode("utf-8")
    return Scrypt(salt=salt, length=32, n=params["n"], r=params["r"], p=params["p"]).derive(data)


def normalise_recovery_key(text: str) -> str:
    return "".join(ch for ch in text.upper() if ch in RECOVERY_ALPHABET)


def new_recovery_key() -> str:
    raw = "".join(secrets.choice(RECOVERY_ALPHABET) for _ in range(30))
    return "-".join(raw[i:i + 5] for i in range(0, 30, 5))


def passphrase_problem(passphrase: str) -> str | None:
    """Plain-English reason a passphrase is too weak, or None if it is fine."""
    if len(passphrase) < MIN_PASSPHRASE:
        return f"Use at least {MIN_PASSPHRASE} characters. A short sentence you can remember works well."
    if len(set(passphrase)) < 5:
        return "Use a mix of different characters."
    common = {"password", "passphrase", "1234567890", "qwertyuiop", "coaching", "letmein"}
    if passphrase.lower().strip() in common:
        return "That passphrase is too easy to guess."
    return None


class Vault:
    """The encrypted store. Create it once, then unlock it each time the app starts."""

    def __init__(self, root: Path):
        self.root = Path(root)
        self._key: bytes | None = None

    # ---------------------------------------------------------------- lifecycle
    @property
    def config_path(self) -> Path:
        return self.root / "vault.json"

    def exists(self) -> bool:
        return self.config_path.exists()

    @property
    def unlocked(self) -> bool:
        return self._key is not None

    def create(self, passphrase: str) -> str:
        """Create a new empty vault. Returns the recovery key to show the coach once."""
        if self.exists():
            raise VaultError("A vault already exists here.")
        problem = passphrase_problem(passphrase)
        if problem:
            raise VaultError(problem)
        self.root.mkdir(parents=True, exist_ok=True)
        master = secrets.token_bytes(32)
        recovery = new_recovery_key()
        cfg = {
            "format": "pct-vault", "version": 1, "created": int(time.time()),
            "cipher": "AES-256-GCM", "kdf": "scrypt",
            "keys": {
                "passphrase": self._wrap(master, passphrase, PASSPHRASE_KDF, "passphrase"),
                "recovery": self._wrap(master, normalise_recovery_key(recovery), RECOVERY_KDF, "recovery"),
            },
        }
        self._write_config(cfg)
        self._key = master
        return recovery

    def unlock(self, passphrase: str | None = None, recovery_key: str | None = None) -> None:
        cfg = self._read_config()
        if recovery_key is not None:
            secret, slot = normalise_recovery_key(recovery_key), "recovery"
        else:
            secret, slot = passphrase or "", "passphrase"
        self._key = self._unwrap(cfg["keys"][slot], secret, slot)

    def lock(self) -> None:
        self._key = None

    def change_passphrase(self, new_passphrase: str) -> None:
        self._require()
        problem = passphrase_problem(new_passphrase)
        if problem:
            raise VaultError(problem)
        cfg = self._read_config()
        cfg["keys"]["passphrase"] = self._wrap(self._key, new_passphrase, PASSPHRASE_KDF, "passphrase")
        self._write_config(cfg)

    def new_recovery_key(self) -> str:
        """Replace the recovery key (the old one stops working)."""
        self._require()
        recovery = new_recovery_key()
        cfg = self._read_config()
        cfg["keys"]["recovery"] = self._wrap(self._key, normalise_recovery_key(recovery), RECOVERY_KDF, "recovery")
        self._write_config(cfg)
        return recovery

    # ---------------------------------------------------------------- key wrapping
    @staticmethod
    def _wrap(master: bytes, secret: str, params: dict, slot: str) -> dict:
        salt, nonce = secrets.token_bytes(16), secrets.token_bytes(12)
        kek = _derive(secret, salt, params)
        ct = AESGCM(kek).encrypt(nonce, master, f"pct-vault-v1|{slot}".encode())
        return {"salt": _b64(salt), "nonce": _b64(nonce), "key": _b64(ct), **params}

    @staticmethod
    def _unwrap(entry: dict, secret: str, slot: str) -> bytes:
        params = {k: int(entry[k]) for k in ("n", "r", "p")}
        kek = _derive(secret, _unb64(entry["salt"]), params)
        try:
            return AESGCM(kek).decrypt(_unb64(entry["nonce"]), _unb64(entry["key"]), f"pct-vault-v1|{slot}".encode())
        except InvalidTag:
            raise WrongKey("That passphrase or recovery key is not right.") from None

    def _read_config(self) -> dict:
        try:
            with open(self.config_path, "r", encoding="utf-8") as f:
                return json.load(f)
        except FileNotFoundError:
            raise VaultError("No vault found.") from None
        except ValueError:
            raise VaultError("The vault settings file is damaged.") from None

    def _write_config(self, cfg: dict) -> None:
        tmp = self.config_path.with_suffix(".tmp")
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(cfg, f, indent=2)
            f.flush()
            os.fsync(f.fileno())
        replace(tmp, self.config_path)

    def _require(self) -> None:
        if self._key is None:
            raise VaultError("The vault is locked.")

    # ---------------------------------------------------------------- files
    def _file_key(self, salt: bytes) -> bytes:
        self._require()
        return HKDF(algorithm=hashes.SHA256(), length=32, salt=salt, info=b"pct-file-v1").derive(self._key)

    def write_bytes(self, path: Path, data: bytes) -> None:
        with self.open_writer(path) as w:
            w.write(data)

    def read_bytes(self, path: Path) -> bytes:
        with self.open_reader(path) as r:
            return r.read()

    def write_json(self, path: Path, obj) -> None:
        self.write_bytes(path, json.dumps(obj, ensure_ascii=False, separators=(",", ":")).encode("utf-8"))

    def read_json(self, path: Path):
        return json.loads(self.read_bytes(path).decode("utf-8"))

    def open_writer(self, path: Path) -> "EncryptedWriter":
        self._require()
        salt = secrets.token_bytes(16)
        return EncryptedWriter(Path(path), self._file_key(salt), salt)

    def open_reader(self, path: Path) -> "EncryptedReader":
        self._require()
        f = open(path, "rb")
        header = f.read(HEADER_LEN)
        if len(header) != HEADER_LEN or header[:4] != MAGIC:
            f.close()
            raise DamagedFile(f"{Path(path).name} is not a file this app can read.")
        if header[4] != FORMAT_VERSION:
            f.close()
            raise DamagedFile("This file was made by a newer version of the app.")
        salt = header[6:22]
        return EncryptedReader(f, header, self._file_key(salt))


class EncryptedWriter(io.RawIOBase):
    """Streams plaintext into an encrypted file. Written to a temp file, then renamed."""

    def __init__(self, path: Path, key: bytes, salt: bytes):
        super().__init__()
        self.path = path
        self.tmp = path.with_name(path.name + ".partial")
        path.parent.mkdir(parents=True, exist_ok=True)
        self.prefix = secrets.token_bytes(7)
        self.header = MAGIC + bytes([FORMAT_VERSION, CHUNK_LOG2]) + salt + self.prefix
        self.aead = AESGCM(key)
        self.f = open(self.tmp, "wb")
        self.f.write(self.header)
        self.buf = bytearray()
        self.index = 0
        self._done = False

    def writable(self):
        return True

    def write(self, b) -> int:
        self.buf += b
        while len(self.buf) > CHUNK:           # keep at least one chunk back for the final flag
            self._seal(bytes(self.buf[:CHUNK]), last=False)
            del self.buf[:CHUNK]
        return len(b)

    def _seal(self, chunk: bytes, last: bool) -> None:
        nonce = self.prefix + self.index.to_bytes(4, "big") + (b"\x01" if last else b"\x00")
        self.f.write(self.aead.encrypt(nonce, chunk, self.header))
        self.index += 1

    def close(self) -> None:
        if self._done:
            return
        self._done = True
        try:
            self._seal(bytes(self.buf), last=True)
            self.f.flush()
            os.fsync(self.f.fileno())
            self.f.close()
            replace(self.tmp, self.path)
        except BaseException:
            try:
                self.f.close()
                os.remove(self.tmp)
            except OSError:
                pass
            raise
        finally:
            super().close()

    def abort(self) -> None:
        self._done = True
        try:
            self.f.close()
            os.remove(self.tmp)
        except OSError:
            pass
        super().close()

    def __exit__(self, exc_type, exc, tb):
        if exc_type is not None:
            self.abort()
            return False
        self.close()
        return False


class EncryptedReader(io.RawIOBase):
    """A read-only, seekable view of an encrypted file. Decrypts one chunk at a time."""

    def __init__(self, f, header: bytes, key: bytes):
        super().__init__()
        self.f, self.header = f, header
        self.prefix = header[22:29]
        self.aead = AESGCM(key)
        self.chunk = 1 << header[5]
        body = os.fstat(f.fileno()).st_size - HEADER_LEN
        stride = self.chunk + TAG
        if body < TAG:
            raise DamagedFile("The file is empty or cut short.")
        self.nchunks = (body + stride - 1) // stride
        last_ct = body - (self.nchunks - 1) * stride
        if last_ct < TAG:
            raise DamagedFile("The file is cut short.")
        self.size = (self.nchunks - 1) * self.chunk + (last_ct - TAG)
        self.pos = 0
        self._cache = (-1, b"")
        # Opening checks the final chunk, so truncation is caught straight away.
        self._chunk(self.nchunks - 1)

    def _chunk(self, i: int) -> bytes:
        if self._cache[0] == i:
            return self._cache[1]
        stride = self.chunk + TAG
        self.f.seek(HEADER_LEN + i * stride)
        ct = self.f.read(stride)
        last = i == self.nchunks - 1
        nonce = self.prefix + i.to_bytes(4, "big") + (b"\x01" if last else b"\x00")
        try:
            pt = self.aead.decrypt(nonce, ct, self.header)
        except InvalidTag:
            raise DamagedFile("The file is damaged, or was changed outside the app.") from None
        self._cache = (i, pt)
        return pt

    def readable(self):
        return True

    def seekable(self):
        return True

    def tell(self):
        return self.pos

    def seek(self, offset, whence=io.SEEK_SET):
        if whence == io.SEEK_SET:
            new = offset
        elif whence == io.SEEK_CUR:
            new = self.pos + offset
        elif whence == io.SEEK_END:
            new = self.size + offset
        else:
            raise ValueError("bad whence")
        if new < 0:
            raise ValueError("negative seek position")
        self.pos = new
        return self.pos

    def readinto(self, b) -> int:
        if self.pos >= self.size:
            return 0
        want = min(len(b), self.size - self.pos)
        done = 0
        mv = memoryview(b)
        while done < want:
            i, off = divmod(self.pos, self.chunk)
            data = self._chunk(i)
            n = min(want - done, len(data) - off)
            mv[done:done + n] = data[off:off + n]
            done += n
            self.pos += n
        return done

    def read(self, size=-1) -> bytes:
        if size is None or size < 0:
            size = self.size - self.pos
        buf = bytearray(max(0, min(size, self.size - self.pos)))
        n = self.readinto(buf)
        return bytes(buf[:n])

    def readall(self) -> bytes:
        return self.read(-1)

    def close(self):
        try:
            self.f.close()
        finally:
            self._cache = (-1, b"")
            super().close()


def shred(path: Path) -> None:
    """Overwrite a file with random bytes, then delete it.

    The data is already encrypted, so this is a second layer. On SSDs the drive
    may keep old copies of blocks; full-disk encryption (BitLocker or Device
    Encryption) covers that case.
    """
    path = Path(path)
    try:
        size = path.stat().st_size
        with open(path, "r+b", buffering=0) as f:
            remaining = size
            while remaining > 0:
                n = min(remaining, 1 << 20)
                f.write(secrets.token_bytes(n))
                remaining -= n
            os.fsync(f.fileno())
    except OSError:
        pass
    try:
        _retry(path.unlink)
    except FileNotFoundError:
        pass
