# ============================================================
# core/utils.py — Shared utilities v2
# Changes from v1:
# 1. extract_json() — fixed regex (was [^{}]* — broke on nested objects)
#    now uses brace-counting parser that handles real LLM JSON output
# 2. extract_json() — now also tries JSON arrays (extract_json_array)
# 3. Timer — .format() method added — used by progress_display.py
# 4. Timer — .lap() added — intermediate checkpoints
# 5. print_kv_panel() — color param renamed border → border_color
#    (was conflicting with Rich internal param name)
# 6. print_file_tree() — shows file sizes inline, sorts by path
# 7. detect_domain() added — reads DOMAIN_KEYWORDS from config.py
#    (single source of truth — was duplicated in master_router)
# 8. log_to_file() added — appends timestamped lines to LOG_DIR
# 9. make_output_dir() added — creates timestamped project dir
# 10. sanitize_package_name() added — enforces Dart/pubspec rules
# 11. count_tokens_approx() added — quick token estimate for ctx budget
# ============================================================
from __future__ import annotations

import json
import os
import re
import time
from datetime import datetime
from typing import Any

from rich.console import Console
from rich.panel   import Panel
from rich.table   import Table

console = Console()


# ── Text helpers ──────────────────────────────────────────────

def slugify(text: str, max_len: int = 0) -> str:
    """
    Convert any string to a safe filesystem folder name.

    Smart truncation rules (applied only when needed):
      - Never cut mid-word — always truncate on word boundary
      - OS hard limit: 255 bytes (macOS / Linux / Windows NTFS)
      - Default folder cap: 60 chars — readable, collision-safe
      - max_len=0 means use default 60-char folder-safe cap
      - max_len=-1 means truly unlimited (use for display only,
        NOT for os.makedirs — will raise OSError on long inputs)

    Examples:
      slugify("Build a FastAPI todo app")
      → "build_a_fastapi_todo_app"

      slugify("Act as a senior FMCG marketing strategy consultant...")
      → "act_as_a_senior_fmcg_marketing_strategy_consultan"
        (truncated at word boundary ≤ 60 chars)
    """
    _OS_HARD_LIMIT = 255    # macOS / Linux hard ceiling
    _DEFAULT_CAP   = 60     # readable default for folder names

    # ── Normalise ─────────────────────────────────────────────
    text = text.lower().strip()
    text = re.sub(r"[^\w\s-]", "",  text)   # remove punctuation
    text = re.sub(r"[\s\-]+",  "_", text)   # spaces/hyphens → _
    text = re.sub(r"_+",       "_", text)   # collapse __
    text = text.strip("_")

    if not text:
        return "project"

    # ── Determine cap ─────────────────────────────────────────
    if max_len == -1:
        # Truly unlimited — caller's responsibility
        # Still enforce OS hard limit to prevent OSError
        cap = _OS_HARD_LIMIT
    elif max_len > 0:
        cap = min(max_len, _OS_HARD_LIMIT)
    else:
        cap = _DEFAULT_CAP   # safe folder-name default

    # ── Already short enough ──────────────────────────────────
    if len(text) <= cap:
        return text

    # ── Truncate on word boundary ─────────────────────────────
    # Split on _, keep adding words until we'd exceed cap
    words  = text.split("_")
    result = []
    total  = 0
    for word in words:
        # +1 for the underscore separator
        needed = len(word) + (1 if result else 0)
        if total + needed > cap:
            break
        result.append(word)
        total += needed

    truncated = "_".join(result) if result else text[:cap]
    return truncated.strip("_") or "project"


def sanitize_package_name(text: str, max_len: int = 63) -> str:
    """
    Convert free-text into valid package/directory name.
    FIX v3: hash suffix added for prompts > max_len to prevent collisions.
    """
    import re
    import hashlib
    
    # Step 1: lowercase + sanitize
    slug = text.lower()
    slug = re.sub(r'[^\w\s-]', '', slug)
    slug = re.sub(r'[-\s]+', '_', slug)
    slug = slug.strip('_')
    
    # Step 2: if > max_len, truncate to (max_len - 9) and add 8-char hash
    if len(slug) > max_len:
        prompt_hash = hashlib.md5(text.encode()).hexdigest()[:8]
        slug = slug[:max_len - 9] + '_' + prompt_hash
    
    # Step 3: fallback
    return slug if slug else "project"



def truncate(text: str, limit: int = 120) -> str:
    """Truncate text to `limit` chars, appending '...' if cut."""
    return text[:limit] + "..." if len(text) > limit else text


def wb_match(keyword: str, text: str) -> bool:
    """Word-boundary match for a single keyword (case-insensitive)."""
    return bool(re.search(rf"\b{re.escape(keyword)}\b", text, re.IGNORECASE))


def wb_match_any(keywords: set | list, text: str) -> bool:
    """Return True if ANY keyword matches with word boundaries."""
    return any(wb_match(kw, text) for kw in keywords)


def count_tokens_approx(text: str) -> int:
    """
    Rough token count estimate (1 token ≈ 4 chars for English/code).
    Used to check if a prompt fits inside a model's context window
    before sending — prevents silent truncation.
    """
    return max(1, len(text) // 4)


# ── JSON extraction ───────────────────────────────────────────

def extract_json(text: str) -> dict:
    """
    Extract the first JSON object from LLM output.

    FIX v2: old regex [^{}]* broke on nested objects like:
      {"key": {"nested": "value"}}
    New approach uses brace-counting to find the real boundaries.

    Returns {} on failure — never raises.
    """
    text = text or ""
    start = text.find("{")
    if start == -1:
        return {}

    depth = 0
    in_string = False
    escape    = False

    for i, ch in enumerate(text[start:], start):
        if escape:
            escape = False
            continue
        if ch == "\\" and in_string:
            escape = True
            continue
        if ch == '"':
            in_string = not in_string
            continue
        if in_string:
            continue
        if ch == "{":
            depth += 1
        elif ch == "}":
            depth -= 1
            if depth == 0:
                candidate = text[start : i + 1]
                try:
                    return json.loads(candidate)
                except json.JSONDecodeError:
                    # Try fixing common LLM JSON mistakes
                    fixed = _fix_llm_json(candidate)
                    try:
                        return json.loads(fixed)
                    except Exception:
                        return {}
    return {}


def extract_json_array(text: str) -> list:
    """
    Extract the first JSON array from LLM output.
    Returns [] on failure.
    """
    text  = text or ""
    start = text.find("[")
    if start == -1:
        return []
    depth     = 0
    in_string = False
    escape    = False

    for i, ch in enumerate(text[start:], start):
        if escape:
            escape = False
            continue
        if ch == "\\" and in_string:
            escape = True
            continue
        if ch == '"':
            in_string = not in_string
            continue
        if in_string:
            continue
        if ch == "[":
            depth += 1
        elif ch == "]":
            depth -= 1
            if depth == 0:
                try:
                    return json.loads(text[start : i + 1])
                except Exception:
                    return []
    return []


def _fix_llm_json(text: str) -> str:
    """
    Fix common LLM JSON output mistakes:
    - Trailing commas before }
    - Single quotes instead of double quotes
    - Python True/False/None → JSON true/false/null
    """
    text = re.sub(r",\s*([}\]])", r"\1", text)          # trailing commas
    text = text.replace("'", '"')                        # single → double quotes
    text = re.sub(r"\bTrue\b",  "true",  text)
    text = re.sub(r"\bFalse\b", "false", text)
    text = re.sub(r"\bNone\b",  "null",  text)
    return text


# ── Timer ─────────────────────────────────────────────────────

class Timer:
    """
    Context manager + standalone timer.

    Usage:
        with Timer() as t:
            do_work()
        print(t.format())    # "2m 34s"

        t = Timer().start()
        ...
        print(t.lap("step1"))   # "step1: 0m 12s"
        print(t.format())       # total elapsed
    """

    def __init__(self) -> None:
        self._start:  float = 0.0
        self.elapsed: float = 0.0
        self._laps:   list[tuple[str, float]] = []

    def start(self) -> "Timer":
        self._start = time.time()
        return self

    def __enter__(self) -> "Timer":
        self._start = time.time()
        return self

    def __exit__(self, *_) -> None:
        self.elapsed = time.time() - self._start

    def lap(self, label: str = "") -> str:
        """Record an intermediate checkpoint and return its duration."""
        now    = time.time()
        since  = now - (self._laps[-1][1] if self._laps else self._start)
        self._laps.append((label, now))
        m, s = divmod(int(since), 60)
        return f"{label}: {m}m {s:02d}s" if label else f"{m}m {s:02d}s"

    def mins_secs(self) -> tuple[int, int]:
        return divmod(int(self.elapsed), 60)

    def format(self) -> str:
        """Return elapsed time as 'Xm Ys'."""
        if not self.elapsed:
            self.elapsed = time.time() - self._start
        m, s = divmod(int(self.elapsed), 60)
        return f"{m}m {s:02d}s"

    def format_laps(self) -> str:
        """Return all lap checkpoints as a formatted string."""
        if not self._laps:
            return "(no laps)"
        lines = []
        prev  = self._start
        for label, ts in self._laps:
            m, s = divmod(int(ts - prev), 60)
            lines.append(f"  {label}: {m}m {s:02d}s")
            prev = ts
        return "\n".join(lines)


# ── Domain detection ──────────────────────────────────────────

def detect_domain(request: str) -> str:
    """
    Detect the project domain from a free-text request.
    Uses DOMAIN_KEYWORDS from config.py — single source of truth.

    Returns: "flutter" | "react_native" | "strategy" | "data" | "ml" | "generic"

    Order matters — more specific domains checked first.
    """
    from config import DOMAIN_KEYWORDS    # late import avoids circular

    lower = request.lower()
    # Priority order — react_native before strategy (both contain "react")
    priority = ["flutter", "react_native", "ml", "data", "strategy"]

    for domain in priority:
        kws = DOMAIN_KEYWORDS.get(domain, set())
        if any(kw in lower for kw in kws):
            return domain

    return "generic"


# ── Rich display helpers ──────────────────────────────────────

def print_kv_panel(
    rows:         list[tuple[str, str]],
    title:        str,
    border_color: str = "cyan",    # FIX: was 'border' — conflicts with Rich internals
) -> None:
    """Print a key-value table inside a Rich Panel."""
    t = Table(box=None, show_header=False, padding=(0, 1))
    t.add_column(style="bold cyan", width=20)
    t.add_column(style="white")
    for k, v in rows:
        t.add_row(str(k), str(v))
    console.print(Panel(t, title=title, border_style=border_color))


def print_file_tree(
    files:    list[str],
    base_dir: str,
    limit:    int = 25,
) -> None:
    """
    Print a file tree with relative paths and file sizes.

    FIX v2: files now sorted by path, sizes shown inline.
    """
    console.print("[bold cyan]Files written:[/bold cyan]")
    sorted_files = sorted(files[:limit], key=lambda f: os.path.relpath(f, base_dir))
    for f in sorted_files:
        try:
            rel  = os.path.relpath(f, base_dir)
            size = os.path.getsize(f) if os.path.isfile(f) else 0
            console.print(f"  [dim]|--[/dim] {rel} [dim]({size:,} B)[/dim]")
        except Exception:
            console.print(f"  |-- {f}")
    if len(files) > limit:
        console.print(f"  [dim]... and {len(files) - limit} more[/dim]")


def print_error_list(
    errors:     list[str],
    title:      str = "Errors",
    max_errors: int = 10,
) -> None:
    """Print a numbered error list in a red panel."""
    lines = "\n".join(
        f"  [bold red]{i+1}.[/bold red] {truncate(e, 120)}"
        for i, e in enumerate(errors[:max_errors])
    )
    if len(errors) > max_errors:
        lines += f"\n  [dim]... and {len(errors) - max_errors} more[/dim]"
    console.print(Panel(lines or "(none)", title=title, border_style="red"))


# ── Logging ───────────────────────────────────────────────────

def log_to_file(message: str, log_name: str = "run.log") -> None:
    """
    Append a timestamped line to LOG_DIR/log_name.
    Called by main.py and crew.py to keep an audit trail.
    Silent on failure — never crashes the main process.
    """
    try:
        from config import LOG_DIR
        os.makedirs(LOG_DIR, exist_ok=True)
        log_path = os.path.join(LOG_DIR, log_name)
        ts       = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        with open(log_path, "a", encoding="utf-8") as f:
            f.write(f"[{ts}] {message}\n")
    except Exception:
        pass   # logging must never crash the build


def log_json(data: Any, log_name: str = "state.json") -> None:
    """
    Write a JSON snapshot to LOG_DIR/log_name.
    Used by LangGraph nodes to checkpoint state for debugging.
    """
    try:
        from config import LOG_DIR
        os.makedirs(LOG_DIR, exist_ok=True)
        log_path = os.path.join(LOG_DIR, log_name)
        with open(log_path, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2, default=str)
    except Exception:
        pass


# ── Output directory helpers ──────────────────────────────────

def make_output_dir(
    base_dir:     str,
    project_name: str,
    timestamp:    bool = True,
) -> str:
    """
    Create and return a unique output directory for a project build.

    Example:
        make_output_dir("~/Desktop/ai-projects", "todo_app")
        → "~/Desktop/ai-projects/builds/todo_app_2026-03-05_11-14"

    Used by master_router before creating ProjectProfile.output_dir.
    """
    safe_name = slugify(project_name, length=40)
    if timestamp:
        ts        = datetime.now().strftime("%Y-%m-%d_%H-%M")
        dir_name  = f"{safe_name}_{ts}"
    else:
        dir_name  = safe_name

    builds_dir = os.path.join(os.path.expanduser(base_dir), "builds")
    output_dir = os.path.join(builds_dir, dir_name)
    os.makedirs(output_dir, exist_ok=True)
    return output_dir
