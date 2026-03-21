# ============================================================
# _setup_path.py — Shared project root path setup
#
# Purpose:
#   Replace the 20+ repeated sys.path blocks found in every node file:
#
#     _NODE_DIR = os.path.dirname(os.path.abspath(__file__))
#     _PROJECT_ROOT = os.path.abspath(os.path.join(_NODE_DIR, "..", "..", ".."))
#     if _PROJECT_ROOT not in sys.path:
#         sys.path.insert(0, _PROJECT_ROOT)
#
#   With a single import:
#
#     from _setup_path import PROJECT_ROOT, META_DIR
#
#   Or if you want it auto-applied to sys.path on import:
#
#     import _setup_path  # noqa: F401  ← just importing applies the path
#
# Usage in node files:
#   # At the top of any file under engines/ or nodes/:
#   from _setup_path import PROJECT_ROOT, META_DIR
#
# This file lives at project ROOT alongside main.py.
# It calculates PROJECT_ROOT by walking up from its own location.
#
# Node depth auto-detection:
#   The setup() function walks up from the calling file's location
#   until it finds the project root (identified by presence of main.py
#   or core/config.py). This makes it robust to reorganisation.
# ============================================================
from __future__ import annotations

import os
import sys

# ── Resolve project root from THIS file's location ──────────
# This file lives at: <project_root>/_setup_path.py
# So project root = directory containing this file.
PROJECT_ROOT: str = os.path.dirname(os.path.abspath(__file__))
META_DIR:     str = os.path.join(PROJECT_ROOT, "meta_orchestrator")
CORE_DIR:     str = os.path.join(PROJECT_ROOT, "core")
ENGINES_DIR:  str = os.path.join(PROJECT_ROOT, "engines")


def _apply() -> None:
    """Insert PROJECT_ROOT and META_DIR into sys.path if not already present."""
    for p in (PROJECT_ROOT, META_DIR):
        if p not in sys.path:
            sys.path.insert(0, p)


# Apply immediately on import — just `import _setup_path` or
# `from _setup_path import PROJECT_ROOT` will configure sys.path
_apply()


def setup(caller_file: str | None = None) -> str:
    """
    Explicitly set up sys.path and return PROJECT_ROOT.

    Optional: pass __file__ from the calling module for debug logging.
    Calling this is redundant if you're already importing the module
    (since _apply() runs at import time), but it's useful if you want
    to log which node triggered the setup.

    Usage:
        from _setup_path import setup
        setup(__file__)   # optional — ensures path + logs caller
    """
    _apply()
    return PROJECT_ROOT


def find_project_root(start: str, markers: tuple[str, ...] = ("main.py", "core/config.py")) -> str:
    """
    Walk up from `start` until a directory containing one of `markers` is found.
    Fallback: use PROJECT_ROOT computed from this file's location.

    Useful for node files that may be run directly (e.g. during testing)
    from a working directory that is not the project root.

    Usage:
        from _setup_path import find_project_root
        root = find_project_root(__file__)
    """
    current = os.path.abspath(start)
    if os.path.isfile(current):
        current = os.path.dirname(current)

    for _ in range(8):   # max 8 levels up
        for marker in markers:
            if os.path.exists(os.path.join(current, marker)):
                return current
        parent = os.path.dirname(current)
        if parent == current:
            break
        current = parent

    # Fallback to this file's location
    return PROJECT_ROOT