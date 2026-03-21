# meta_orchestrator/memory/lesson_extractor.py
# Phase 8b: Auto-lesson extraction
# After every successful build, extracts reusable patterns and
# pushes them into vector_store automatically.
from __future__ import annotations

import re
import time
from typing import List, Dict, Any


# ── Pattern extractors ────────────────────────────────────────

def _extract_error_fix_pairs(
    errors_before: List[str],
    files_written: List[str],
    framework:     str,
) -> List[Dict[str, str]]:
    """
    Build lesson strings from (error → fix) pairs.
    Each lesson: "In {framework}: when you see '{error}', fix by writing {file}"
    """
    lessons = []
    for err in errors_before[:10]:
        err_short = err[:200].strip()
        if not err_short:
            continue
        # Try to find which file fixed this error
        fixer = _guess_fixer_file(err_short, files_written)
        lesson = (
            f"In {framework}: error '{err_short}' "
            f"was fixed by rewriting {fixer}."
            if fixer else
            f"In {framework}: error '{err_short}' occurred and was resolved."
        )
        lessons.append({"text": lesson, "domain": framework.lower()})
    return lessons


def _guess_fixer_file(error: str, files: List[str]) -> str:
    """
    Heuristic: find which written file most likely fixed the error.
    Matches filename keywords found in the error string.
    """
    err_lower = error.lower()
    for f in files:
        basename = f.split("/")[-1].replace(".dart", "").replace(".ts", "") \
                    .replace(".py", "").replace(".tsx", "").lower()
        if basename and basename in err_lower:
            return f.split("/")[-1]
    return ""


def _extract_pattern_lessons(
    plan:      str,
    framework: str,
) -> List[Dict[str, str]]:
    """
    Extract structural patterns from planner output.
    Looks for file structure lists and state management choices.
    """
    lessons = []

    # Extract file structure pattern
    file_lines = re.findall(r"lib/[\w/]+\.dart\s+—\s+.+", plan)
    if len(file_lines) >= 5:
        structure_lesson = (
            f"In {framework}: successful project structure pattern:\n"
            + "\n".join(file_lines[:15])
        )
        lessons.append({"text": structure_lesson, "domain": framework.lower()})

    # Extract state management choice
    sm_match = re.search(
        r"(Provider|Riverpod|BLoC|GetX|Zustand|Redux|MobX|Cubit)",
        plan, re.IGNORECASE
    )
    if sm_match:
        sm = sm_match.group(1)
        lessons.append({
            "text": f"In {framework}: {sm} was used for state management successfully.",
            "domain": framework.lower(),
        })

    return lessons


def _extract_dependency_lessons(
    files_written: List[str],
    framework:     str,
    request:       str,
) -> List[Dict[str, str]]:
    """
    If pubspec.yaml or package.json was written, extract dep patterns.
    """
    lessons = []
    for f in files_written:
        if "pubspec.yaml" in f:
            try:
                with open(f, encoding="utf-8") as fh:
                    content = fh.read()
                deps_match = re.findall(r"^\s{2}(\w[\w_]+):\s+(.+)$", content, re.M)
                if deps_match:
                    dep_str = ", ".join(f"{k}: {v}" for k, v in deps_match[:12])
                    lessons.append({
                        "text": f"In Flutter: working pubspec deps for '{request[:80]}': {dep_str}",
                        "domain": "flutter",
                    })
            except Exception:
                pass

        if "package.json" in f:
            try:
                import json
                with open(f, encoding="utf-8") as fh:
                    pkg = json.load(fh)
                deps = {**pkg.get("dependencies", {}), **pkg.get("devDependencies", {})}
                if deps:
                    dep_str = ", ".join(list(deps.keys())[:12])
                    lessons.append({
                        "text": f"In {framework}: working packages for '{request[:80]}': {dep_str}",
                        "domain": framework.lower(),
                    })
            except Exception:
                pass

    return lessons


# ── Main extractor ────────────────────────────────────────────

def extract_and_store_lessons(state: dict, score: int = 0) -> int:
    """
    Entry point: called after every successful build.
    Extracts lessons and pushes to vector_store.

    Returns number of lessons stored.
    """
    # Only extract for score >= 3 or if build passed cleanly
    if score < 3 and state.get("errors"):
        return 0

    framework     = state.get("framework", "general")
    plan          = state.get("plan", "")
    request       = state.get("request", "")
    files_written = state.get("files_written") or []
    errors_before = state.get("pre_fix_errors") or state.get("errors") or []

    all_lessons: List[Dict[str, str]] = []

    # 1. Error → fix pairs
    all_lessons += _extract_error_fix_pairs(errors_before, files_written, framework)

    # 2. Structural patterns from plan
    if plan:
        all_lessons += _extract_pattern_lessons(plan, framework)

    # 3. Dependency patterns
    if files_written:
        all_lessons += _extract_dependency_lessons(files_written, framework, request)

    if not all_lessons:
        return 0

    # Push to vector_store
    stored = 0
    try:
        from memory.vector_store import get_store
        store = get_store()
        for lesson in all_lessons:
            try:
                store.append_lesson(
                    domain = lesson["domain"],
                    text   = lesson["text"],
                )
                stored += 1
            except Exception:
                pass
    except ImportError:
        pass

    if stored:
        print(f"  🧠 Auto-lesson extraction: {stored} lessons stored for '{framework}'")

    return stored
