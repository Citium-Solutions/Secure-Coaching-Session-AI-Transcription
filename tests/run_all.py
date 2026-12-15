"""Runs the tests one after another and says what passed.

    python tests/run_all.py              everyday tests (no speech models needed for most)
    python tests/run_all.py --models     also the end-to-end tests with real speech models (slow)
    python tests/run_all.py --network    also the test that starts a small local web server
    python tests/run_all.py --shots      also the screenshot scripts (pictures go to .shots/)

Each test runs in its own process with a throwaway data folder (see _paths.py), never your real sessions.
Speech models: PCT_TEST_MODELS, else the installed app's models folder, else .models in the repository.
"""

from __future__ import annotations

import os
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
QUICK = ["test_dialogs.py", "test_follow.py", "test_lock_click.py", "test_menus.py", "test_new_session_page.py", "test_icf_consent.py", "test_setup_link.py", "test_migration.py",
         "test_updates.py", "test_v103.py", "test_download_retry.py", "test_screen_fit.py", "test_engine_fake.py",
         "test_integration.py"]
MODELS = ["test_real_app.py"]
NETWORK = ["test_update_lock.py"]
SHOTS = sorted(p.name for p in HERE.glob("shot_*.py"))


def run(cmd: list[str], name: str, timeout: int) -> tuple[str, float]:
    t0 = time.time()
    try:
        r = subprocess.run(cmd, cwd=HERE, capture_output=True, text=True, timeout=timeout,
                           env=dict(os.environ, PYTHONIOENCODING="utf-8"))
    except subprocess.TimeoutExpired:
        return "TIMED OUT", time.time() - t0
    out = (r.stdout + r.stderr).strip().splitlines()
    if r.returncode != 0:
        print(f"\n--- {name} failed ---\n" + "\n".join(out[-25:]) + "\n")
        return "FAILED", time.time() - t0
    if any(line.startswith("SKIPPED") for line in out):
        return "skipped: " + next(l for l in out if l.startswith("SKIPPED"))[9:], time.time() - t0
    return "ok", time.time() - t0


def main() -> int:
    args = set(sys.argv[1:])
    plan = [("pytest test_core.py", [sys.executable, "-m", "pytest", "-q", "test_core.py"], 600)]
    names = QUICK + (MODELS if "--models" in args else []) + (NETWORK if "--network" in args else []) \
        + (SHOTS if "--shots" in args else [])
    plan += [(n, [sys.executable, n], 1800 if n in MODELS else 600) for n in names]
    results = []
    for name, cmd, timeout in plan:
        print(f"{name} ...", end=" ", flush=True)
        status, secs = run(cmd, name, timeout)
        print(f"{status} ({secs:.0f}s)")
        results.append(status)
    failed = sum(1 for r in results if r in ("FAILED", "TIMED OUT"))
    print(f"\n{len(results) - failed} of {len(results)} passed or skipped; {failed} failed.")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
