"""Asks GitHub whether a newer version of the app has been published, and prints the answer as one line of JSON.

The app runs this as a separate program (the runtime's python.exe), when it starts, if that is switched on in
Settings, and when the coach chooses Help > Check for updates. The transcriber itself keeps its network lock
and has no code that connects to the internet: it only starts this program and reads its answer.

What is sent: a request for the app's list of published versions, which GitHub answers for anyone. Nothing about
the coach, their computer or their sessions. Nothing is downloaded or installed: the app shows the answer, and
the coach decides whether to open the download page.
"""

from __future__ import annotations

import json
import os
import sys
import urllib.error
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from pct import REPO, __version__, downloads as D, versions as V  # noqa: E402

API = f"https://api.github.com/repos/{REPO}/releases?per_page=30"


def check(url: str = API, current: str = __version__) -> dict:
    headers = {"Accept": "application/vnd.github+json", "X-GitHub-Api-Version": "2022-11-28",
               "User-Agent": f"SecureCoachingTranscription/{current}"}
    try:
        with D._open(url, headers=headers, timeout=15) as r:
            releases = json.loads(r.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        if e.code == 404:
            return {"status": "error", "error": "GitHub didn't find the app's published versions"}
        if e.code in (403, 429):
            return {"status": "error", "error": "GitHub is busy or limiting requests; try again later"}
        return {"status": "error", "error": f"GitHub answered with error {e.code}"}
    except (urllib.error.URLError, OSError) as e:
        return {"status": "offline", "error": str(getattr(e, "reason", e))}
    except ValueError:
        return {"status": "error", "error": "GitHub's answer couldn't be read"}
    found = V.newest(releases if isinstance(releases, list) else [], current)
    if not found:
        return {"status": "current"}
    return {"status": "update", "version": str(found["tag_name"]).lstrip("vV"),
            "prerelease": bool(found.get("prerelease")) or V.is_test_version(str(found["tag_name"])),
            "url": str(found.get("html_url") or ""), "published": str(found.get("published_at") or "")[:10]}


def main() -> int:
    # PCT_UPDATES_URL lets the tests use a list of versions saved in a file.
    result = check(os.environ.get("PCT_UPDATES_URL") or API)
    result["current"] = __version__
    print(json.dumps(result))
    return 0


if __name__ == "__main__":
    sys.exit(main())
