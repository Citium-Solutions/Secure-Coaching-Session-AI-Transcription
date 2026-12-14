"""Removes Secure Coaching Session AI Transcription's data.

Uninstall.exe (made by Setup.exe) runs "uninstall.py --wipe-data" when the person chooses to
delete their sessions: it destroys the vault's key file first, so nothing left on the disk can
be decrypted, then deletes the data folder. Uninstall.exe removes everything else itself.

Without --wipe-data this is the older console uninstaller, started by Uninstall.cmd for
versions installed with Install.cmd.

Exit codes: 0 done, 1 something failed, 2 the person changed their mind.
"""
import argparse
import os
import shutil
import subprocess
import sys
from pathlib import Path

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

from pct import APP_ID, APP_NAME, paths  # noqa: E402
from pct.vault import shred  # noqa: E402

from pct import FIREWALL_RULE  # noqa: E402
NO_WINDOW = 0x08000000


def ps(command):
    return subprocess.run(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", command],
                          capture_output=True, text=True, errors="replace", creationflags=NO_WINDOW)


def wipe_data() -> int:
    """Delete every session for good, without asking (Uninstall.exe has already asked)."""
    data = paths.data_dir()
    key_file = paths.vault_dir() / "vault.json"
    if key_file.exists():
        shred(key_file)              # without the sealed keys the rest can never be decrypted
    shutil.rmtree(data, ignore_errors=True)
    if data.exists():
        print(f"Some files could not be deleted. They are in {data}")
        return 1
    print("Your sessions were deleted.")
    return 0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dest")
    ap.add_argument("--wipe-data", action="store_true")
    args = ap.parse_args()
    if args.wipe_data:
        return wipe_data()
    if not args.dest:
        ap.error("--dest is needed")
    print()
    print(f"  Uninstall {APP_NAME}")
    print()
    if input("  Remove the app from this computer? [y/N] ").strip().lower() not in ("y", "yes"):
        return 2
    data = paths.data_dir()
    print()
    print(f"  Your sessions are kept, encrypted, in {data}")
    print("  Keep them if you might reinstall. Delete them if you are finished with them.")
    wipe = input("  Type DELETE to delete all your sessions for good, or press Enter to keep them: ").strip() == "DELETE"
    for folder in ("Desktop", "Programs"):
        ps(f"Remove-Item -LiteralPath (Join-Path ([Environment]::GetFolderPath('{folder}')) "
           f"'{APP_NAME}.lnk') -ErrorAction SilentlyContinue")
    try:
        import winreg
        winreg.DeleteKey(winreg.HKEY_CURRENT_USER, rf"Software\Microsoft\Windows\CurrentVersion\Uninstall\{APP_ID}")
    except OSError:
        pass
    r = subprocess.run(["netsh", "advfirewall", "firewall", "show", "rule", f"name={FIREWALL_RULE}"],
                       capture_output=True, text=True, errors="replace", creationflags=NO_WINDOW)
    if r.returncode == 0 and FIREWALL_RULE.lower() in r.stdout.lower():
        print("  Removing the firewall rule (Windows will ask for permission)...")
        inner = f"Remove-NetFirewallRule -DisplayName '{FIREWALL_RULE}'"
        ps(f"Start-Process powershell -Verb RunAs -Wait -WindowStyle Hidden -ArgumentList "
           f"'-NoProfile -Command {inner.replace(chr(39), chr(39) * 2)}'")
    if wipe:
        key_file = paths.vault_dir() / "vault.json"
        if key_file.exists():
            shred(key_file)          # without the sealed keys the rest can never be decrypted
        shutil.rmtree(data, ignore_errors=True)
        print("  Your sessions were deleted.")
    else:
        print("  Your sessions were kept.")
    print()
    print(f"  {APP_NAME} has been removed.")
    input("  Press Enter to close. ")
    return 0


if __name__ == "__main__":
    sys.exit(main())
