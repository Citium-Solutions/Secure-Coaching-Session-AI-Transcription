"""Secure Coaching Session AI Transcription: start here.

The network lock is switched on before anything else is imported.
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

from pct import offline  # noqa: E402

offline.enable()

from pct.app import main  # noqa: E402

if __name__ == "__main__":
    sys.exit(main(sys.argv))
