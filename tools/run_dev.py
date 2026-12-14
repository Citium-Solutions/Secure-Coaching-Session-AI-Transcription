"""Runs the app from this folder, for trying out changes, with its own data folder.

    python tools/run_dev.py            the transcriber
    python tools/run_dev.py models     the model manager

The data folder is .dev-data in the repository (not committed), never your real sessions. Speech models come
from PCT_MODELS_DIR if set, else the installed app's models folder (read only; the model manager would write
there, so run it with PCT_MODELS_DIR set to a folder of your own if you want to try downloads).
"""
import os
import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
env = dict(os.environ, PCT_DATA_DIR=str(REPO / ".dev-data"))
if "PCT_MODELS_DIR" not in env:
    installed = Path(os.environ.get("LOCALAPPDATA", "")) / "Programs" / "SecureCoachingTranscription" / "models"
    env["PCT_MODELS_DIR"] = str(installed if installed.exists() else REPO / ".models")
script = "model_manager.pyw" if sys.argv[1:2] == ["models"] else "main.pyw"
print(f"Data: {env['PCT_DATA_DIR']}\\nModels: {env['PCT_MODELS_DIR']}")
sys.exit(subprocess.call([sys.executable, str(REPO / "app" / script)], env=env))
