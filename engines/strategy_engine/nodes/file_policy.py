#engines/strategy_engine/nodes/file_policy.py
from __future__ import annotations

from typing import Callable


def default_file_policy(rel_path: str) -> bool:
    """
    Conservative default: allow everything.
    In v10 we will implement stack-aware policies here.
    """
    return True


def get_file_policy(stack: str) -> Callable[[str], bool]:
    """
    Return a file policy callable for a given stack/framework.
    For now, always returns the default policy.
    """
    return default_file_policy