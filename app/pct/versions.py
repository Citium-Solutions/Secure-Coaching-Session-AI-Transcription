"""Version numbers, and choosing which published version to offer. No network code here: the app imports this,
and only the separate update-check program (check_updates.py) asks GitHub for the list of versions."""

from __future__ import annotations

import re

# 1.0.8, 1.0.8-alpha.1, 1.0.8-beta.2, 1.0.8-rc.1, optionally with a leading v (as in a release tag).
_VERSION = re.compile(r"v?(\d+)\.(\d+)\.(\d+)(?:-(alpha|beta|rc)(?:\.(\d+))?)?", re.IGNORECASE)
_STAGES = {"alpha": 0, "beta": 1, "rc": 2}
RELEASE = 3


def parse(version: str) -> tuple[int, int, int, int, int] | None:
    """(major, minor, patch, stage, n), where stage is alpha 0, beta 1, rc 2 or a release 3; None if unreadable."""
    m = _VERSION.fullmatch((version or "").strip())
    if not m:
        return None
    major, minor, patch, stage, n = m.groups()
    if stage is None:
        return int(major), int(minor), int(patch), RELEASE, 0
    return int(major), int(minor), int(patch), _STAGES[stage.lower()], int(n or 0)


def is_test_version(version: str) -> bool:
    p = parse(version)
    return p is not None and p[3] < RELEASE


def label(version: str) -> str:
    """'1.0.8 (alpha 2)' for a test version, '1.0.8' for a release."""
    v = (version or "").strip().lstrip("vV")
    if "-" not in v:
        return v
    number, stage = v.split("-", 1)
    kind, _, n = stage.partition(".")
    return f"{number} ({kind} {n})".replace(" )", ")")


def newest(releases: list, current: str) -> dict | None:
    """The newest published release that is newer than `current`, or None.

    Someone on a release is offered releases only. Someone testing a test version (alpha, beta) is offered
    newer test versions too, and the release when it comes. Drafts, and tags that aren't version numbers,
    are ignored."""
    cur = parse(current)
    if cur is None:
        return None
    testing = cur[3] < RELEASE
    best = None
    for r in releases or []:
        if not isinstance(r, dict) or r.get("draft"):
            continue
        v = parse(str(r.get("tag_name") or ""))
        if v is None or v <= cur:
            continue
        if (r.get("prerelease") or v[3] < RELEASE) and not testing:
            continue
        if best is None or v > best[0]:
            best = (v, r)
    return best[1] if best else None
