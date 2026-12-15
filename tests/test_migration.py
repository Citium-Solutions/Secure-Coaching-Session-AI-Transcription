"""The data folder moves from the app's earlier name to the new one, safely."""
import _paths  # noqa: F401  first: the app's path, the models, and a safety net for real sessions
import importlib, os, tempfile
from pathlib import Path
os.environ.pop("PCT_DATA_DIR", None)

def fresh_paths(root):
    os.environ["XDG_DATA_HOME"] = str(root)
    os.environ["LOCALAPPDATA"] = str(root)
    import pct.paths as P
    P = importlib.reload(P)
    assert P._local_root() == Path(root), "the test must only ever look inside its own temporary folder"
    return P

# 1. Only the old folder, with a vault: it is moved.
root = Path(tempfile.mkdtemp())
(root / "PrivateCoachingTranscriber" / "Vault").mkdir(parents=True)
(root / "PrivateCoachingTranscriber" / "Vault" / "vault.json").write_text("keys")
(root / "PrivateCoachingTranscriber" / "settings.json").write_text("{}")
P = fresh_paths(root)
d = P.data_dir()
assert d == root / "SecureCoachingTranscription", d
assert (d / "Vault" / "vault.json").read_text() == "keys" and not (root / "PrivateCoachingTranscriber").exists()
print("1 moved:", sorted(p.name for p in root.iterdir()))

# 2. A new folder made before the move (no vault) and the old one with a vault: old wins, new is set aside.
root = Path(tempfile.mkdtemp())
(root / "PrivateCoachingTranscriber" / "Vault").mkdir(parents=True)
(root / "PrivateCoachingTranscriber" / "Vault" / "vault.json").write_text("keys")
(root / "SecureCoachingTranscription" / "Logs").mkdir(parents=True)
P = fresh_paths(root)
d = P.data_dir()
assert (d / "Vault" / "vault.json").read_text() == "keys", d
names = sorted(p.name for p in root.iterdir())
assert any(n.startswith("SecureCoachingTranscription-set-aside-") for n in names), names
print("2 swapped:", names)

# 3. The new folder already has a vault: nothing moves, even if an old folder exists.
root = Path(tempfile.mkdtemp())
(root / "PrivateCoachingTranscriber" / "Vault").mkdir(parents=True)
(root / "PrivateCoachingTranscriber" / "Vault" / "vault.json").write_text("old")
(root / "SecureCoachingTranscription" / "Vault").mkdir(parents=True)
(root / "SecureCoachingTranscription" / "Vault" / "vault.json").write_text("new")
P = fresh_paths(root)
d = P.data_dir()
assert (d / "Vault" / "vault.json").read_text() == "new" and (root / "PrivateCoachingTranscriber").exists()
print("3 kept both")

# 4. Nothing yet: a fresh folder.
root = Path(tempfile.mkdtemp())
P = fresh_paths(root)
d = P.data_dir()
assert d == root / "SecureCoachingTranscription" and d.exists()
print("4 fresh")

# 5. The old folder cannot be moved (simulated): it is used as it is.
root = Path(tempfile.mkdtemp())
(root / "PrivateCoachingTranscriber" / "Vault").mkdir(parents=True)
(root / "PrivateCoachingTranscriber" / "Vault" / "vault.json").write_text("keys")
P = fresh_paths(root)
real = os.replace
def fail(a, b):
    raise PermissionError("in use")
P.os.replace = fail
try:
    d = P.data_dir()
finally:
    P.os.replace = real
assert d == root / "PrivateCoachingTranscriber", d
print("5 in use: kept using", d.name)

# 6. settings.json: a setting an earlier version kept (the export folder) is dropped the first time this one starts.
import json
from pct import paths as P
os.environ["PCT_DATA_DIR"] = str(root / "settings-test")
P.data_dir()
with open(P.settings_path(), "w", encoding="utf-8") as f:
    json.dump({"auto_lock_minutes": 5, "last_export_dir": "C:\\Clients\\Someone"}, f)
assert P.tidy_settings_file() is True
stored = json.load(open(P.settings_path(), encoding="utf-8"))
assert "last_export_dir" not in stored and stored["auto_lock_minutes"] == 5, stored
assert P.tidy_settings_file() is False, "nothing left to drop"
print("6 settings tidied: the export folder is gone, the rest kept")
print("MIGRATION TESTS OK")
