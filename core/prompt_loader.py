# core/prompt_loader.py — v1.0
# Scans prompts/*.md once, caches in memory.
# Used by persona_manager.py to build system prompts.
from __future__ import annotations

import os
from functools import lru_cache
from typing import Dict, Optional
import os
import functools


_HERE         = os.path.dirname(os.path.abspath(__file__))
_PROJECT_ROOT = os.path.abspath(os.path.join(_HERE, ".."))
_PROMPTS_DIR = os.path.normpath(os.path.join(_HERE, "..", "prompts"))


def _scan_prompts() -> tuple[Dict[str, str], Dict[str, str]]:
    """
    Scan prompts/ and split into:
      DEPT_PROMPTS  → department_<name>.md  → key: <name>
      ROLE_PROMPTS  → everything else       → key: stem
    """
    dept: Dict[str, str] = {}
    role: Dict[str, str] = {}

    if not os.path.isdir(_PROMPTS_DIR):
        return dept, role

    for fname in sorted(os.listdir(_PROMPTS_DIR)):
        if not fname.endswith(".md"):
            continue
        stem  = fname[:-3]
        fpath = os.path.join(_PROMPTS_DIR, fname)
        try:
            with open(fpath, "r", encoding="utf-8") as f:
                content = f.read().strip()
        except OSError:
            continue

        if stem.startswith("department_"):
            key = stem[len("department_"):]
            dept[key] = content
        else:
            role[stem] = content

    return dept, role


@lru_cache(maxsize=1)
def _load() -> tuple[Dict[str, str], Dict[str, str]]:
    return _scan_prompts()

@functools.lru_cache(maxsize=64)
def get_skill_prompt(dept: str) -> Optional[str]:
    """
    Load skills/<dept>/SKILL.md content.
    Returns None if file doesn't exist.
    Cached — safe to call on every task execution.
    """
    path = os.path.join(_PROJECT_ROOT, "skills", dept, "SKILL.md")
    if not os.path.exists(path):
        return None
    try:
        with open(path, encoding="utf-8") as f:
            return f.read().strip()
    except Exception:
        return None


@functools.lru_cache(maxsize=64)
def get_department_prompt_cached(dept_md_key: str) -> Optional[str]:
    """
    Load prompts/department_<dept_md_key>.md content.
    Returns None if file doesn't exist.
    Cached — wraps existing get_department_prompt().
    """
    try:
        return get_department_prompt(dept_md_key)   # existing function
    except Exception:
        return None
    
def get_department_prompt(department: str) -> str:
    """
    get_department_prompt("marketing")
      → contents of prompts/department_marketing.md or ""
    """
    dept, _ = _load()
    key = department.lower().replace(" ", "_").replace("-", "_")
    return dept.get(key, "")


def get_role_prompt(role_id: str) -> str:
    """
    get_role_prompt("aws_devops_engineer")
      → contents of prompts/aws_devops_engineer.md or ""
    """
    _, roles = _load()
    key = role_id.lower().replace(" ", "_").replace("-", "_")
    return roles.get(key, "")


def build_system_prompt(
    base_prompt: str,
    department: Optional[str] = None,
    role_id:    Optional[str] = None,
) -> str:
    """
    Combine base persona text with optional markdown overlays.
    Priority: base → role overlay (if role_id) → dept overlay (if no role_id).
    """
    parts = [base_prompt.strip()]

    if role_id:
        overlay = get_role_prompt(role_id)
        if overlay:
            parts.append(f"\n\n## Role Specialization\n{overlay}")
    elif department:
        overlay = get_department_prompt(department)
        if overlay:
            parts.append(f"\n\n## Department Guidelines\n{overlay}")

    return "\n".join(parts)


def list_loaded_prompts() -> Dict[str, list[str]]:
    """Debug helper — print keys of everything loaded."""
    dept, roles = _load()
    return {
        "departments": sorted(dept.keys()),
        "roles":       sorted(roles.keys()),
    }


def reload_prompts() -> None:
    """Force re-scan (useful during dev if you edit .md files)."""
    _load.cache_clear()
