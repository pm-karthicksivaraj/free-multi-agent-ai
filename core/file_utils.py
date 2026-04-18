# ============================================================
# core/file_utils.py — v2
# Changes from v1:
# 1. ALLOWED_EXT expanded — .arb, .gradle, .xml, .sh, .env added
#    (.arb is required for Flutter gen-l10n — was missing)
# 2. _match_file_blocks() — 4th pattern fixed (non-greedy, handles
#    files with no blank line before ```)
# 3. parse_and_write_files() — placeholder guard added (aligned
#    with tools.py v6 WriteCodeToFile guards)
# 4. parse_and_write_files() — returns ParseResult namedtuple
#    (written, skipped, reasons) instead of bare list
# 5. extract_paths_from_errors() — now matches test/, android/,
#    ios/ paths too (was lib/ only)
# 6. count_flutter_errors() added — used by debug loop in crew.py
# 7. read_multiple_files_batch() added — replaces repeated
#    read_text_file() calls in context builders
# 8. file_exists_in_project() helper added
# 9. write_file_safe() added — standalone writer with same guards
#    as WriteCodeToFile tool (deduplication)
# ============================================================
from __future__ import annotations

import os
import re
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple


# ── Allowed extensions ────────────────────────────────────────
# FIX: .arb added — Flutter gen-l10n requires it
# FIX: .gradle, .xml, .sh, .env added — project scaffold needs them

ALLOWED_EXT: tuple[str, ...] = (
    ".dart",
    ".yaml", ".yml",
    ".json",
    ".arb",          # ← NEW: Flutter localization files
    ".md",
    ".txt",
    ".py",
    ".gradle",       # ← NEW: Android build files
    ".xml",          # ← NEW: AndroidManifest, Info.plist
    ".sh",           # ← NEW: shell scripts
    ".env",          # ← NEW: environment files
    ".toml",
    ".cfg",
)

# ── Placeholder signals (aligned with tools.py v6) ───────────

_PLACEHOLDER_SIGNALS: tuple[str, ...] = (
    "# TODO", "# todo", "// TODO", "// todo",
    "pass  # implement", "raise NotImplementedError",
    "# ... implement", "// ... implement",
    "/* TODO */", "...", "<TODO>",
    "YOUR_CODE_HERE", "INSERT_CODE_HERE",
)

# ── Skip directories for file walks ──────────────────────────

_SKIP_DIRS: set[str] = {
    ".git", "build", ".dart_tool", "__pycache__",
    ".idea", ".vscode", "node_modules", ".flutter-plugins",
    ".flutter-plugins-dependencies",
}


# ── ParseResult — returned by parse_and_write_files ──────────

@dataclass
class ParseResult:
    written:  List[str]              = field(default_factory=list)
    skipped:  List[str]              = field(default_factory=list)
    reasons:  Dict[str, str]         = field(default_factory=dict)

    def __bool__(self) -> bool:
        return bool(self.written)

    def summary(self) -> str:
        lines = [f"✅ Written  ({len(self.written)}): {', '.join(self.written) or 'none'}"]
        if self.skipped:
            lines.append(f"⚠️  Skipped  ({len(self.skipped)}):")
            for f, reason in self.reasons.items():
                lines.append(f"   {f}: {reason}")
        return "\n".join(lines)


# ── Path helpers ──────────────────────────────────────────────

def safe_relpath(p: str) -> str:
    """Normalise a path to forward-slash relative form."""
    p = (p or "").strip().replace("\\", "/")
    p = p.lstrip("/")
    p = re.sub(r"/+", "/", p)
    return p


def safe_join(root: str, rel: str) -> str:
    """
    Join root + rel and ensure the result stays inside root.
    Raises ValueError on path traversal attempts.
    """
    root_abs = os.path.abspath(root)
    rel      = safe_relpath(rel)
    full     = os.path.abspath(os.path.join(root_abs, rel))
    if not full.startswith(root_abs + os.sep) and full != root_abs:
        raise ValueError(f"Path traversal refused: '{rel}' escapes project root")
    return full


def file_exists_in_project(project_path: str, rel: str) -> bool:
    """Return True if rel exists inside project_path."""
    try:
        full = safe_join(project_path, rel)
        return os.path.isfile(full)
    except ValueError:
        return False


# ── File I/O helpers ──────────────────────────────────────────

def read_text_file(path: str, limit: int = 4000) -> str:
    """Read a file, trying UTF-8 first then system default."""
    for enc in ("utf-8", None):
        try:
            kwargs = {"encoding": enc} if enc else {}
            with open(path, "r", **kwargs) as f:
                return f.read(limit)
        except Exception:
            pass
    return ""


def read_multiple_files_batch(
    project_path: str,
    rel_paths: List[str],
    limit_per_file: int = 4000,
) -> Dict[str, str]:
    """
    Read several files at once. Returns {rel_path: content}.
    Missing files are silently skipped.
    Used by context builders in crew.py instead of looping read_text_file.
    """
    result: Dict[str, str] = {}
    for rel in rel_paths:
        try:
            full = safe_join(project_path, rel)
            if os.path.isfile(full):
                result[rel] = read_text_file(full, limit=limit_per_file)
        except ValueError:
            pass
    return result


def write_file_safe(
    project_path: str,
    rel: str,
    content: str,
    min_chars: int = 10,
) -> Tuple[bool, str]:
    """
    Write content to project_path/rel with the same placeholder guards
    as tools.py WriteCodeToFile.

    Returns (success, message).
    """
    if not content or not content.strip():
        return False, f"REFUSED: empty content for '{rel}'"

    if len(content.strip()) < min_chars:
        return False, (
            f"REFUSED: content too short ({len(content.strip())} chars) "
            f"for '{rel}'"
        )

    for sig in _PLACEHOLDER_SIGNALS:
        if sig in content:
            return False, f"REFUSED: placeholder '{sig}' found in '{rel}'"

    try:
        full = safe_join(project_path, rel)
        os.makedirs(os.path.dirname(full), exist_ok=True)
        with open(full, "w", encoding="utf-8") as f:
            f.write(content)
        return True, f"OK: {rel} ({len(content.splitlines())} lines)"
    except ValueError as e:
        return False, f"PATH ERROR: {e}"
    except OSError as e:
        return False, f"IO ERROR writing '{rel}': {e}"


# ── Project file scanner ──────────────────────────────────────

def build_summaries(
    project_path: str,
    max_chars: int = 600,
) -> Dict[str, str]:
    """
    Walk project_path and return {filepath: first max_chars of content}.
    Used by context builders and reviewer agents.
    """
    summaries: Dict[str, str] = {}
    for root, dirs, files in os.walk(project_path):
        dirs[:] = [d for d in dirs if d not in _SKIP_DIRS]
        for name in files:
            if not any(name.endswith(ext) for ext in ALLOWED_EXT):
                continue
            fp  = os.path.join(root, name)
            txt = read_text_file(fp, limit=max_chars)
            if txt:
                summaries[fp] = txt.replace("\n", " ")
    return summaries


# ── Error path extraction ─────────────────────────────────────

def extract_paths_from_errors(
    errors: List[str],
    max_paths: int = 8,
) -> List[str]:
    """
    Extract file paths from flutter analyze / dart compile error strings.

    FIX: now matches lib/, test/, android/, ios/ — not lib/ only.
    """
    # Covers:  lib/foo/bar.dart  test/widget_test.dart
    #          android/app/src/...  ios/Runner/...
    _PATH_PATTERN = re.compile(
        r"((?:lib|test|android|ios|src)/[\w\-/]+\.(?:dart|yaml|yml|json|arb|kt|java|swift|m))"
    )
    paths: List[str] = []
    seen:  set[str]  = set()

    for e in (errors or [])[:20]:
        for m in _PATH_PATTERN.findall(e or ""):
            rp = safe_relpath(m)
            if rp not in seen:
                seen.add(rp)
                paths.append(rp)
            if len(paths) >= max_paths:
                return paths
    return paths


def count_flutter_errors(analyze_output: str) -> int:
    """
    Count the number of errors (not warnings, not info) in
    flutter analyze / dart analyze output.

    Used by the debug loop in crew.py to decide when to stop.
    Returns 0 when output contains 'No issues found'.
    """
    if not analyze_output:
        return 0
    if "No issues found" in analyze_output:
        return 0

    # flutter analyze lines look like:
    #   error • Undefined name 'Foo' • lib/main.dart:12:5 • ...
    error_lines = re.findall(
        r"^\s*error\s+[•·]",
        analyze_output,
        re.MULTILINE | re.IGNORECASE,
    )
    if error_lines:
        return len(error_lines)

    # Fallback: "X error(s) found" summary line
    m = re.search(r"(\d+)\s+error", analyze_output, re.IGNORECASE)
    if m:
        return int(m.group(1))

    return 0


# ── LLM output block parser ───────────────────────────────────

def _match_file_blocks(llm_output: str) -> List[Tuple[str, str]]:
    """
    Parse file blocks from LLM output.  Supports four formats:

    1. ### FILE: lib/main.dart
       ```dart
       ...
       ```

    2. ===FILE: lib/main.dart===
       ...
       ===END===

    3. ```dart
       // lib/main.dart
       ...
       ```

    4. **lib/main.dart**
       ```dart
       ...
       ```

    FIX: pattern 4 was greedy and matched across multiple files.
    All patterns use non-greedy (.*?) with re.DOTALL.
    """
    out = llm_output or ""

    # Filename character class — reused across patterns
    _fn = r"[\w/.\-]+"
    _ext = r"dart|ya?ml|json|arb|md|txt|py|gradle|xml|sh|env|toml"

    patterns: List[str] = [
        # Format 1: ### FILE: path
        rf"###\s*FILE:\s*({_fn}\.(?:{_ext}))\s*\n```(?:\w+)?\n(.*?)```",

        # Format 2: ===FILE: path=== ... ===END===
        rf"===FILE:\s*(.+?)===\n(.*?)===END===",

        # Format 3: ```lang\n// path\n...```
        rf"```(?:\w+)\s*\n\s*//\s*({_fn}\.(?:{_ext}))\s*\n(.*?)```",

        # Format 4: **path** or *path* — FIX: non-greedy, anchored to ext
        rf"\*{{1,2}}({_fn}\.(?:{_ext}))\*{{1,2}}\s*\n```(?:\w+)?\n(.*?)```",
    ]

    for pat in patterns:
        matches = re.findall(pat, out, re.DOTALL)
        if matches:
            return [(a.strip(), b) for a, b in matches]

    return []


# ── Main public API ───────────────────────────────────────────

def parse_and_write_files(
    llm_output:    str,
    project_path:  str,
    min_chars:     Optional[Dict[str, int]] = None,
) -> ParseResult:
    """
    Parse all file blocks from llm_output and write them to project_path.

    Returns ParseResult(written, skipped, reasons).

    min_chars: optional per-extension minimum content length.
    Example: {'.dart': 200} — rejects skeleton stubs under 200 chars.

    FIX: placeholder guard added — aligns with tools.py WriteCodeToFile.
    FIX: returns ParseResult instead of bare List[str].
    """
    print("[parse_and_write_files] start")
    result    = ParseResult()
    min_chars = min_chars or {}

    blocks = _match_file_blocks(llm_output)
    print("[parse_and_write_files] blocks:", len(blocks))
    
    if not blocks:
        result.reasons["(parser)"] = "No file blocks matched in LLM output"
        return result

    for rel, content in blocks:
        rel     = safe_relpath(rel)
        content = (content or "").strip()

        # Guard: empty path or content
        if not rel or not content:
            result.skipped.append(rel or "(empty path)")
            result.reasons[rel or "(empty path)"] = "Empty path or content"
            continue

        # Guard: disallowed extension
        if not any(rel.endswith(ext) for ext in ALLOWED_EXT):
            result.skipped.append(rel)
            result.reasons[rel] = f"Extension not in ALLOWED_EXT"
            continue

        # Guard: minimum length per extension
        ext = os.path.splitext(rel).lower()
        min_len = min_chars.get(ext, 0)
        if min_len and len(content) < min_len:
            result.skipped.append(rel)
            result.reasons[rel] = (
                f"Content too short: {len(content)} < {min_len} chars"
            )
            continue

        # Guard: placeholder patterns (aligned with tools.py v6)
        placeholder_hit = next(
            (sig for sig in _PLACEHOLDER_SIGNALS if sig in content), None
        )
        if placeholder_hit:
            result.skipped.append(rel)
            result.reasons[rel] = f"Placeholder detected: '{placeholder_hit}'"
            continue

        # Write
        ok, msg = write_file_safe(project_path, rel, content)
        if ok:
            try:
                result.written.append(safe_join(project_path, rel))
            except ValueError:
                result.written.append(rel)
        else:
            result.skipped.append(rel)
            result.reasons[rel] = msg

    return result

# --- Compatibility adapters for coder_node v10.0 ---


def write_text_atomic(path: str, content: str, encoding: str = "utf-8") -> None:
    """
    Simple atomic writer; used as a low-level primitive.
    """
    tmp_path = f"{path}.tmp"
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    with open(tmp_path, "w", encoding=encoding) as f:
        f.write(content)
    os.replace(tmp_path, path)


def read_text(path: str, encoding: str = "utf-8") -> str:
    """Alias to read_text_file with larger default limit."""
    return read_text_file(path, limit=1000000)


def is_safe_relative_path(rel_path: str) -> bool:
    """Alias to safe_relpath + traversal guard."""
    try:
        _ = safe_join(".", rel_path)
        return True
    except ValueError:
        return False


def extract_file_blocks(content: str):
    """
    Adapter that exposes _match_file_blocks under a simpler name.
    """
    return _match_file_blocks(content)


def write_generated_files(project_path: str, content: str):
    """
    Adapter that calls parse_and_write_files and returns just written paths.
    """
    result = parse_and_write_files(content, project_path)
    return result.written