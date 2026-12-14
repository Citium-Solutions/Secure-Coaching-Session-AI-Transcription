"""pytest runs only test_core.py; the other test_*.py files are scripts that run_all.py starts one by one."""
from pathlib import Path

import _paths  # noqa: F401  first: the app's path, the models, and a safety net for real sessions

collect_ignore = [p.name for p in Path(__file__).parent.glob("*.py") if p.name != "test_core.py"]
