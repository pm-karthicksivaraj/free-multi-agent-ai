# ============================================================
# lessons_manager.py — v2 (Phase 2 hardened)
#
# Changes from v1:
# 1.  Deduplication added — identical lessons no longer appended
#     BUG: every fix run appended regardless of whether the lesson
#          already existed. After 20 runs the same "never use eval()"
#          lesson could appear 20 times, inflating prompts with noise.
#     FIX: each lesson is hashed (MD5 of normalised text). Before
#          appending, existing hashes are loaded from the .hashes
#          sidecar file. Duplicate lessons are silently skipped.
#
# 2.  Severity tags added — CRITICAL / WARNING / INFO
#     BUG: all lessons were plain text with no priority signal.
#          Agents had no way to know which lessons were must-follow
#          vs nice-to-have.
#     FIX: append_lesson() and append_failure() accept a `severity`
#          parameter (default CRITICAL for failures, WARNING for fixes).
#          load_lessons() returns lessons sorted CRITICAL first.
#
# 3.  Max lessons per domain cap added (default 40)
#     BUG: file grew unboundedly. After many runs, load_lessons()
#          was injecting 2000+ chars of stale lessons into every prompt.
#     FIX: when cap is reached, the oldest non-seed lessons (those
#          without the "##" header) are pruned to keep total ≤ max.
#          Seed lessons (from LESSONS_SEED_*) are always preserved.
#
# 4.  save_lesson() alias preserved — backward-compatible with v1 callers
#     (crew.py line 903 calls save_lesson("flutter", err[:200]))
#
# All existing public API (load_lessons, append_lesson, append_failure)
# unchanged in signature — fully backward-compatible.
# ============================================================
from __future__ import annotations

import hashlib
import json
import os
from datetime import datetime
from typing import Literal

SeverityLevel = Literal["CRITICAL", "WARNING", "INFO"]

# ── Paths ─────────────────────────────────────────────────────
ROOT_DIR    = os.path.dirname(os.path.abspath(__file__))
LESSONS_DIR = os.path.join(ROOT_DIR, "output", "lessons")
os.makedirs(LESSONS_DIR, exist_ok=True)

MAX_LESSONS_PER_DOMAIN = 40   # prune oldest when exceeded


def _lessons_path(domain: str) -> str:
    return os.path.join(LESSONS_DIR, f"{domain}_lessons.md")

def _hashes_path(domain: str) -> str:
    """Sidecar JSON file storing SHA of each lesson for dedup."""
    return os.path.join(LESSONS_DIR, f"{domain}_hashes.json")


# ── Seed content ──────────────────────────────────────────────

LESSONS_SEED_FLUTTER = """\
# Pipeline Lessons Learned — Flutter
Auto-updated after every fix. Injected into planner + coder + tester prompts.

## Flutter / Dart Rules
- [CRITICAL] pubspec.yaml MUST contain `flutter: sdk: flutter` under dependencies — missing this causes ALL Flutter classes to be undefined (50+ errors cascade).
- [CRITICAL] NEVER use eval() in Dart — it does not exist. Implement arithmetic natively with a tokenizer/parser.
- [WARNING] ElevatedButton.styleFrom: use backgroundColor/foregroundColor — NOT primary/onPrimary (deprecated in Flutter 3.x).
- [WARNING] StatefulWidget constructors MUST call `const MyWidget({super.key})`.
- [INFO] State<T> class SHOULD be private (prefix with `_`) and placed in the same file as its widget when possible.
- [INFO] Test imports MUST use the real package name from pubspec.yaml, never `your_project` or placeholders.

## Model / LLM Rules
- [CRITICAL] DeepSeek R1 is a reasoning model — do NOT use it in tight debug loops. Use qwen2.5-coder:7b (Ollama) instead.
- [WARNING] DeepSeek R1 with max_tokens=1000 is too low — the <think> block alone can consume 800–2000 tokens, leaving nothing for code output.
- [INFO] For debug nodes: qwen2.5-coder:7b (Ollama) runs at ~25–30 tok/s — fast enough for 5-iteration loops.

## File Parser / Tool Rules
- [CRITICAL] Always strip <think>...</think> blocks before parsing LLM output.
- [WARNING] min_chars threshold for debug diffs: 200 (not 800) — a fix may change only one method.
- [WARNING] Always validate pubspec.yaml after writing files, before running `flutter analyze`.

## Pipeline Rules
- [WARNING] `flutter analyze` may return 0 errors even with a broken pubspec — always validate pubspec independently.
- [INFO] After auto-fixing pubspec, always re-run `flutter pub get` once before giving up.
- [INFO] All shell commands (flutter/dart) must run through tools with caching DISABLED — never reuse old outputs.
"""


def _ensure_file(domain: str) -> str:
    path = _lessons_path(domain)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    if not os.path.exists(path):
        seed = LESSONS_SEED_FLUTTER if domain == "flutter" else f"# Pipeline Lessons Learned — {domain.capitalize()}\n\n"
        with open(path, "w", encoding="utf-8") as f:
            f.write(seed)
        print(f"  📚 Created lessons file → {path}")
    return path


# ── Hash helpers ──────────────────────────────────────────────

def _load_hashes(domain: str) -> set[str]:
    path = _hashes_path(domain)
    if not os.path.exists(path):
        return set()
    try:
        with open(path, encoding="utf-8") as f:
            return set(json.load(f))
    except Exception:
        return set()


def _save_hashes(domain: str, hashes: set[str]) -> None:
    try:
        with open(_hashes_path(domain), "w", encoding="utf-8") as f:
            json.dump(sorted(hashes), f)
    except Exception:
        pass


def _lesson_hash(text: str) -> str:
    """Stable hash of normalised lesson text for dedup."""
    normalised = " ".join(text.lower().split())
    return hashlib.md5(normalised.encode("utf-8")).hexdigest()[:12]


# ── Pruning ───────────────────────────────────────────────────

def _prune_if_needed(domain: str) -> None:
    """
    If total bullet lessons in file > MAX_LESSONS_PER_DOMAIN,
    remove oldest dynamic lessons (lines added by append_*).
    Seed lines (lines starting with "- [") from the seed block are preserved.
    """
    path = _lessons_path(domain)
    try:
        with open(path, encoding="utf-8") as f:
            lines = f.readlines()
    except Exception:
        return

    # Count lesson bullets
    lesson_lines = [(i, l) for i, l in enumerate(lines) if l.strip().startswith("- ")]
    if len(lesson_lines) <= MAX_LESSONS_PER_DOMAIN:
        return

    # Find the first dynamic lesson (after the seed block ends)
    # Seed lessons end before the first "## YYYY-MM-DD" timestamp header
    first_dynamic = next(
        (i for i, l in enumerate(lines) if l.startswith("## 20")),
        len(lines)
    )

    # Count dynamic lesson bullets
    dynamic_lessons = [(i, l) for i, l in lesson_lines if i >= first_dynamic]
    n_to_prune = len(lesson_lines) - MAX_LESSONS_PER_DOMAIN

    if n_to_prune <= 0 or not dynamic_lessons:
        return

    # Remove oldest dynamic lesson lines
    lines_to_remove = {i for i, _ in dynamic_lessons[:n_to_prune]}
    pruned = [l for i, l in enumerate(lines) if i not in lines_to_remove]

    try:
        with open(path, "w", encoding="utf-8") as f:
            f.writelines(pruned)
        print(f"  📚 Pruned {n_to_prune} old lesson(s) from {domain}_lessons.md (cap={MAX_LESSONS_PER_DOMAIN})")
    except Exception:
        pass


# ── Public API ────────────────────────────────────────────────

def load_lessons(domain: str, max_chars: int = 2000) -> list[str]:
    """
    Load lessons for a domain. Returns list of lesson strings,
    CRITICAL first, then WARNING, then INFO.
    Each string is max ~200 chars, stripped of the severity tag prefix.
    """
    path = _ensure_file(domain)
    try:
        content = open(path, encoding="utf-8").read()
    except Exception:
        return []

    if len(content) > max_chars:
        content = content[-max_chars:]

    lines   = [l.strip() for l in content.splitlines() if l.strip().startswith("- ")]
    lessons = [l[2:].strip() for l in lines]  # strip leading "- "

    # Sort by severity: CRITICAL → WARNING → INFO → unsorted
    def _sort_key(lesson: str) -> int:
        if lesson.startswith("[CRITICAL]"): return 0
        if lesson.startswith("[WARNING]"):  return 1
        if lesson.startswith("[INFO]"):     return 2
        return 3

    lessons.sort(key=_sort_key)
    return lessons[:20]


def append_lesson(
    domain:       str,
    errors:       list[str],
    fixed_files:  list[str],
    iteration:    int,
    project_path: str = "",
    extra_note:   str = "",
    severity:     SeverityLevel = "WARNING",
) -> None:
    """
    Append a new lesson after a successful fix.
    Deduplicates — skips if exact same lesson already exists.
    """
    path   = _ensure_file(domain)
    hashes = _load_hashes(domain)

    timestamp   = datetime.now().strftime("%Y-%m-%d %H:%M")
    files_fixed = [os.path.basename(p) for p in fixed_files]
    new_lessons: list[str] = []

    for err in errors[:5]:
        lesson_text = f"[{severity}] Fixed: {err[:180]}"
        h = _lesson_hash(lesson_text)
        if h not in hashes:
            new_lessons.append((lesson_text, h))

    if not new_lessons:
        return   # all lessons already known — nothing to add

    error_sample = "\n".join(f"  - {e}" for e in errors[:5])
    entry = (
        f"\n## {timestamp} — Iteration {iteration}"
        f"{' (' + os.path.basename(project_path) + ')' if project_path else ''}\n"
        f"**Errors encountered:**\n{error_sample}\n"
        f"**Fixed in:** {', '.join(files_fixed) if files_fixed else 'N/A'}\n"
        f"{('**Note:** ' + extra_note) if extra_note else ''}\n"
    )
    for lesson_text, _ in new_lessons:
        entry += f"- {lesson_text}\n"

    with open(path, "a", encoding="utf-8") as f:
        f.write(entry)

    # Update hashes
    hashes.update(h for _, h in new_lessons)
    _save_hashes(domain, hashes)

    _prune_if_needed(domain)
    print(f"  📚 {len(new_lessons)} lesson(s) appended → {os.path.basename(path)}")


def append_failure(
    domain:       str,
    errors:       list[str],
    reason:       str,
    iteration:    int,
    project_path: str = "",
    severity:     SeverityLevel = "CRITICAL",
) -> None:
    """
    Append a failure entry when the pipeline could not fix errors.
    Deduplicates — skips if same failure already recorded.
    """
    path   = _ensure_file(domain)
    hashes = _load_hashes(domain)

    timestamp   = datetime.now().strftime("%Y-%m-%d %H:%M")
    new_lessons: list[tuple[str, str]] = []

    for err in errors[:5]:
        lesson_text = f"[{severity}] UNRESOLVED: {err[:180]} (reason: {reason[:80]})"
        h = _lesson_hash(lesson_text)
        if h not in hashes:
            new_lessons.append((lesson_text, h))

    if not new_lessons:
        return

    error_sample = "\n".join(f"  - {e}" for e in errors[:5])
    entry = (
        f"\n## {timestamp} — FAILURE (iteration {iteration})"
        f"{' (' + os.path.basename(project_path) + ')' if project_path else ''}\n"
        f"**Unresolved errors:**\n{error_sample}\n"
        f"**Failure reason:** {reason}\n"
        f"**Action:** Review prompts or upgrade rules in the sections above.\n"
    )
    for lesson_text, _ in new_lessons:
        entry += f"- {lesson_text}\n"

    with open(path, "a", encoding="utf-8") as f:
        f.write(entry)

    hashes.update(h for _, h in new_lessons)
    _save_hashes(domain, hashes)

    _prune_if_needed(domain)
    print(f"  📚 {len(new_lessons)} failure lesson(s) appended → {os.path.basename(path)}")


# ── Backward-compat alias (crew.py calls save_lesson) ────────
def save_lesson(domain: str, error: str, project_path: str = "") -> None:
    """
    Backward-compatible alias for crew.py v1 callers.
    Wraps append_lesson() with a single error string.
    """
    append_lesson(
        domain       = domain,
        errors       = [error],
        fixed_files  = [],
        iteration    = 0,
        project_path = project_path,
        severity     = "WARNING",
    )