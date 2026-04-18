# ============================================================
# engines/strategy_engine/nodes/debug_node.py — v2.1
#
# Changes from v2:
#   1. _safe_truncate() added — prevents LM Studio 400/imend crash
#   2. Prompt truncated before every LLM call
#   3. Stagnation guard hardened:
#      - consecutive stale counter (stale_iterations in state)
#      - 2+ consecutive unchanged hashes → build_status="debug_stuck"
#      - single stale → build_status="stagnated" (soft warning)
#   4. FLUTTER_FIX_RULES: package import rule added (fixes
#      Undefined class / URI does not exist cascade)
#   5. post_coder_buildrunner() runs after model files are written
#      — separate from full_preflight() which runs too early
#   6. NodeProgress fallback cleaned — removed duplicate __init__/start
#   7. max_iter early-exit guard added at node entry
#   8. _collect_context() total output capped at MAX_CONTEXT_CHARS
#   9. stale_iterations carried in return dict
# ============================================================
from __future__ import annotations

import os
import re
import subprocess
import sys
import traceback
from typing import Any, Dict, List, Tuple

from meta_orchestrator.task_engine import (
    tasks_from_dicts,
    tasks_to_dicts,
    mark_done,
    mark_failed,
)


# ── Project root on sys.path ──────────────────────────────────
# This file: engines/strategy_engine/nodes/debug_node.py
# Root is 3 levels up.
_NODE_DIR     = os.path.dirname(os.path.abspath(__file__))
_ENGINE_DIR   = os.path.abspath(os.path.join(_NODE_DIR, ".."))
_PROJECT_ROOT = os.path.abspath(os.path.join(_ENGINE_DIR, "..", ".."))
_META_DIR     = os.path.join(_PROJECT_ROOT, "meta_orchestrator")

for _p in (_PROJECT_ROOT, _META_DIR):
    if _p not in sys.path:
        sys.path.insert(0, _p)

# ── Guarded imports ───────────────────────────────────────────

try:
    from core.progress_display import NodeProgress
except ImportError:
    class NodeProgress:  # type: ignore[override]
        def __init__(self, *a, **kw) -> None: pass
        def start(self) -> None: pass
        def stop(self, label: str = "", colour: str = "") -> None: pass
        def set_active(self, node: str) -> None: pass
        def __enter__(self): return self
        def __exit__(self, exc_type, exc_val, exc_tb) -> bool: return False

try:
    from meta_orchestrator.state import BuildState, compute_error_hash
except ImportError:
    from meta_orchestrator.state import BuildState, compute_error_hash  # sys.path fallback

try:
    from model_manager import switch_for_agent, eject_after_agent
    _MM_OK = True
except ImportError:
    _MM_OK = False
    def switch_for_agent(r: str) -> None: return None   # noqa
    def eject_after_agent(r: str) -> None: return None  # noqa

try:
    from core.file_utils import build_summaries, extract_paths_from_errors, read_text_file
    _FILE_UTILS_OK = True
except ImportError:
    _FILE_UTILS_OK = False
    def build_summaries(p: str) -> Dict: return {}                        # noqa
    def extract_paths_from_errors(e, **kw) -> List: return []             # noqa
    def read_text_file(p: str, n: int = 3000) -> str: return open(p).read()[:n]  # noqa

try:
    from memory.vector_store import load_lessons_semantic, append_lesson, append_failure
    _LESSONS_OK = True
except ImportError:
    _LESSONS_OK = False
    def load_lessons(
        domain: str = "",
        request: str = "",
        top_k: int = 6,
        max_chars: int = 2000,
    ) -> str:
        return "(no lessons)"
    def append_lesson(**kw) -> None: return None          # noqa
    def append_failure(**kw) -> None: return None         # noqa

try:
    from engines.flutter_engine.pubspec_validator import full_preflight
    _PREFLIGHT_OK = True
except ImportError:
    _PREFLIGHT_OK = False
    def full_preflight(p, **kw):  # noqa
        return type("R", (), {"ok": True, "errors": [], "log": [], "pubspec_fixed": False})()

# ── Lazy LLM loader ───────────────────────────────────────────

def _get_debug_llm():
    try:
        from llm_config import qwen25_coder_debug
        return qwen25_coder_debug
    except ImportError:
        from llm_config import qwen25_coder
        return qwen25_coder

def _log(msg: str) -> None:
    try:
        from core.utils import log_to_file
        log_to_file(msg)
    except Exception:
        pass

# ── Prompt safety ─────────────────────────────────────────────
# FIX: prevents LM Studio 400 / "imend" crash after long debug loops
MAX_PROMPT_CHARS   = 12_000
MAX_CONTEXT_CHARS  =  6_000   # budget for file_context inside prompt

def _safe_truncate(text: str, limit: int = MAX_PROMPT_CHARS) -> str:
    if len(text) <= limit:
        return text
    cutoff = max(limit - 200, 0)
    return (
        text[:cutoff]
        + "\n\n...[PROMPT TRUNCATED — context too large, "
          "reduce MAX_CONTEXT_CHARS or file count]..."
    )

# ── Flutter / Dart fix rules ──────────────────────────────────

FLUTTER_FIX_RULES = """
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
FLUTTER 3.x / DART 3.x — FIX THESE PATTERNS
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
IMPORTS — MOST COMMON CRASH CAUSE:
  ✅ import 'package:{PKG}/models/todo.dart';
  ❌ import 'todo.dart';              ← relative cross-dir = CRASH
  ❌ import '../models/todo.dart';    ← relative path = CRASH
  RULE: Every import crossing a folder boundary MUST start with
        import 'package:{PKG}/...';

THEME:
  ✅ colorScheme.primary / colorScheme.surface
  ❌ accentColor, primarySwatch, primaryColor  (REMOVED in Flutter 3)
  ✅ ElevatedButton.styleFrom(backgroundColor:, foregroundColor:)
  ❌ ElevatedButton.styleFrom(primary:, onPrimary:)  (REMOVED)
  ✅ bodyMedium, titleMedium, labelLarge
  ❌ bodyText1, bodyText2, headline6, subtitle1  (REMOVED)

CONSTRUCTORS:
  ✅ const MyWidget({super.key})
  ❌ MyWidget({Key? key}) : super(key: key)  (old syntax)

NULL SAFETY:
  ✅ Explicit types on all fields
  ✅ Use ?. and ?? — avoid force-unwrap with !
  ❌ dynamic unless absolutely necessary

HIVE:
  ✅ @HiveType(typeId: N) + @HiveField(N) on every model
  ✅ part 'model.g.dart'; in every Hive model file
  ✅ Run build_runner AFTER model files are written:
     flutter pub run build_runner build --delete-conflicting-outputs
  ❌ Never access a Hive box before Hive.openBox() resolves

LOCALISATION:
  ✅ All strings via AppLocalizations — no hardcoded user text in build()
  ✅ MaterialApp.localizationsDelegates includes all 3 delegates
  ✅ Both app_en.arb and app_vi.arb must have identical keys

MATH:
  ❌ NEVER eval()
  ❌ NEVER expression_parser or math_expressions packages

IMPORTS (REPEAT — MOST COMMON BUG):
  ❌ NEVER duplicate imports
  ❌ NEVER unused imports
  ✅ package: imports for every cross-directory reference
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
"""

# ── Placeholder guard ─────────────────────────────────────────

_PLACEHOLDER_MARKERS = (
    "// TODO", "// FIXME", "// placeholder", "// implement",
    "throw UnimplementedError", "/* TODO */", "YOUR CODE HERE",
    "// ...", "// rest of file", "// add implementation",
)

def _is_placeholder(content: str) -> bool:
    low = content.lower()
    return any(m.lower() in low for m in _PLACEHOLDER_MARKERS)

# ── Anti-pattern scanner ──────────────────────────────────────

_DART_ANTIPATTERNS: List[Tuple[str, str]] = [
    (r"eval\s*\(",                                       "eval() — illegal in Dart"),
    (r"expression_parser|math_expressions",              "banned package"),
    (r"ElevatedButton\.styleFrom\([^)]*\bprimary\s*:",  "deprecated primary: param"),
    (r"ThemeData\([^)]*accentColor",                    "deprecated accentColor"),
    (r"bodyText[12]|subtitle[12]|headline[456]",        "deprecated TextTheme field"),
    (r"Key\?\s+key\s*\)\s*:\s*super\(key:\s*key\)",     "old-style super key syntax"),
    (r"import\s+'[./][^']+\.dart'",                     "relative import — use package: path"),
]

def _post_write_scan(files: List[str]) -> List[str]:
    warnings: List[str] = []
    for fp in files:
        if not fp.endswith(".dart"):
            continue
        try:
            with open(fp, encoding="utf-8") as f:
                content = f.read()
            for pattern, label in _DART_ANTIPATTERNS:
                if re.search(pattern, content, re.IGNORECASE):
                    warnings.append(f"{label} → {os.path.relpath(fp)}")
        except Exception:
            pass
    return warnings

# ── Post-coder buildrunner hook ───────────────────────────────
# FIX: runs AFTER model files are written — not in preflight
# which runs before the coder agent has written any Hive models.

def _run_buildrunner(project_path: str) -> Tuple[bool, str]:
    """
    Run build_runner only if at least one @HiveType model exists.
    Returns (success, output).
    """
    # Check if any Hive model exists before running
    has_hive = False
    for root, dirs, files in os.walk(os.path.join(project_path, "lib")):
        dirs[:] = [d for d in dirs if d not in {".dart_tool", "build"}]
        for fname in files:
            if fname.endswith(".dart"):
                try:
                    with open(os.path.join(root, fname), encoding="utf-8") as f:
                        if "@HiveType" in f.read():
                            has_hive = True
                            break
                except Exception:
                    pass
        if has_hive:
            break

    if not has_hive:
        return True, "buildrunner skipped — no @HiveType models found"

    print("  🔨 Running build_runner (Hive models found)...")
    try:
        result = subprocess.run(
            ["flutter", "pub", "run", "build_runner", "build",
             "--delete-conflicting-outputs"],
            cwd=project_path,
            capture_output=True,
            text=True,
            timeout=120,
        )
        output = (result.stdout + result.stderr)[:1000]
        ok     = result.returncode == 0
        status = "✅" if ok else "❌"
        print(f"  {status} build_runner exit={result.returncode}")
        _log(f"build_runner: exit={result.returncode} output={output[:300]}")
        return ok, output
    except subprocess.TimeoutExpired:
        return False, "build_runner timed out after 120s"
    except FileNotFoundError:
        return False, "flutter command not found — is Flutter on PATH?"
    except Exception as e:
        return False, f"build_runner exception: {e}"

# ── Context collector ─────────────────────────────────────────

def _collect_context(state: BuildState) -> str:
    """
    Read the most relevant files for the current error set.
    FIX v2.1: total output capped at MAX_CONTEXT_CHARS to
    prevent prompt overflow when many large files are present.
    """
    project = state.get("output_dir") or state.get("project_path", "")
    errors  = state.get("errors", []) or []

    wanted: List[str] = []
    if _FILE_UTILS_OK:
        wanted = extract_paths_from_errors(errors, max_paths=5)
    else:
        for e in errors[:5]:
            m = re.search(r"(lib/[\w/]+\.dart)", e)
            if m and m.group(1) not in wanted:
                wanted.append(m.group(1))

    anchors = [
        "lib/main.dart",
        "lib/app.dart",
        "pubspec.yaml",
        "l10n.yaml",
        "analysis_options.yaml",
    ]
    for a in anchors:
        if a not in wanted:
            wanted.append(a)

    chunks: List[str] = []
    total_chars = 0

    for rel in wanted[:8]:
        if total_chars >= MAX_CONTEXT_CHARS:
            chunks.append("...[context budget reached — remaining files omitted]...")
            break
        full = os.path.join(project, rel)
        if not os.path.exists(full):
            continue
        try:
            remaining = MAX_CONTEXT_CHARS - total_chars
            per_file  = min(4000, remaining)
            if _FILE_UTILS_OK:
                content = read_text_file(full, per_file)
            else:
                with open(full, encoding="utf-8") as f:
                    content = f.read()[:per_file]
            lines = content.count("\n") + 1
            chunk = f"=== {rel} ({lines} lines) ===\n{content}\n=== END ==="
            chunks.append(chunk)
            total_chars += len(chunk)
        except Exception as e:
            chunks.append(f"=== {rel} === (unreadable: {e})")

    summary_keys = list((state.get("files_summary") or {}).keys())
    if summary_keys and total_chars < MAX_CONTEXT_CHARS:
        chunks.append(
            "=== PROJECT FILES ===\n"
            + "\n".join(f"  {os.path.relpath(k, project)}" for k in summary_keys[:30])
            + "\n=== END ==="
        )

    return "\n\n".join(chunks) if chunks else "(no readable files found)"

# ── Multi-format file parser ──────────────────────────────────

_MIN_LEN: Dict[str, int] = {
    ".dart": 150,
    ".yaml": 30,
    ".yml":  30,
    ".arb":  20,
    ".json": 20,
}

def _parse_and_write_files(
    text:         str,
    project_path: str,
    iteration:    int = 0,
) -> Tuple[List[str], List[str]]:
    """
    4-format parser — tries in priority order:
      1. ===FILE: path===  ... ===END===
      2. ### FILE: path    ```lang ... ```
      3. **path**          ```lang ... ```
      4. bare fenced blocks (last resort)

    Returns (written, skipped).
    """
    written: List[str] = []
    skipped: List[str] = []

    # Format 1
    matches = re.findall(
        r"===FILE:\s*(.+?)===\n(.*?)===END===",
        text, re.DOTALL,
    )
    # Format 2
    if not matches:
        matches = re.findall(
            r"###\s*FILE:\s*([\w/.\-]+\.(?:dart|yaml|yml|arb|json|md))\s*\n"
            r"```(?:\w+)?\n(.*?)```",
            text, re.DOTALL,
        )
    # Format 3
    if not matches:
        matches = re.findall(
            r"\*{1,2}([\w/.\-]+\.(?:dart|yaml|yml|arb|json))\*{1,2}\s*\n"
            r"```(?:\w+)?\n(.*?)```",
            text, re.DOTALL,
        )
    # Format 4
    if not matches:
        dart_blocks = re.findall(r"```dart\n(.*?)```", text, re.DOTALL)
        yaml_blocks = re.findall(r"```yaml\n(.*?)```", text, re.DOTALL)
        fallback_map = ["lib/main.dart", "lib/app.dart", "lib/models/model.dart"]
        matches = [
            (fallback_map[i], b)
            for i, b in enumerate(dart_blocks[:len(fallback_map)])
        ]
        if yaml_blocks:
            matches.append(("pubspec.yaml", yaml_blocks[0]))

    print(f"  📦 Debug FILE blocks found: {len(matches)} (iter {iteration})")

    for raw_path, content in matches:
        file_path = (raw_path or "").strip().lstrip("/\\")
        content   = (content or "").strip()
        ext       = os.path.splitext(file_path)[-1].lower()
        min_len   = _MIN_LEN.get(ext, 30)

        if not file_path or not content:
            skipped.append(f"(empty: {raw_path!r})")
            continue
        if len(content) < min_len:
            skipped.append(f"{file_path} (too short: {len(content)} < {min_len})")
            print(f"  ⚠️  Skipping {file_path} — too short ({len(content)} chars)")
            continue
        if _is_placeholder(content):
            skipped.append(f"{file_path} (placeholder — rejected)")
            _log(f"debug_node: SKIPPED placeholder: {file_path}")
            print(f"  ⚠️  Skipped placeholder file: {file_path}")
            continue

        full_path = os.path.join(project_path, file_path)
        try:
            os.makedirs(os.path.dirname(full_path), exist_ok=True)
            with open(full_path, "w", encoding="utf-8") as f:
                f.write(content)
            written.append(full_path)
            _log(f"debug_node wrote: {file_path} ({len(content)} chars)")
            print(f"  🔧 Debug wrote: {file_path} ({len(content):,} chars)")
        except Exception as e:
            skipped.append(f"{file_path} (write error: {e})")
            _log(f"debug_node write FAILED: {file_path} — {e}")

    return written, skipped

# ── Dynamic pubspec block ─────────────────────────────────────

def _pubspec_block(pkg: str) -> str:
    return f"""\
===FILE: pubspec.yaml===
name: {pkg}
description: Flutter application.
publish_to: 'none'
version: 1.0.0+1
environment:
  sdk: '>=3.7.0 <4.0.0'
dependencies:
  flutter:
    sdk: flutter
  flutter_localizations:
    sdk: flutter
  cupertino_icons: ^1.0.8
  provider: ^6.1.2
  hive: ^2.2.3
  hive_flutter: ^1.1.0
  intl: any
dev_dependencies:
  flutter_test:
    sdk: flutter
  hive_generator: ^2.0.1
  build_runner: ^2.4.8
  flutter_lints: ^4.0.0
flutter:
  uses-material-design: true
  generate: true
===END===

⚠️  intl MUST be 'any'. generate: true is required for gen-l10n.
"""

# ── Main node ─────────────────────────────────────────────────

def debug_node(state: BuildState) -> Dict[str, Any]:
    from core.model_manager import release_agent_slot
    cfg        = state.get("agent_config")
    agent_name = cfg.agent_name if cfg else "debugger"

    result: Dict[str, Any] = {}

    try:
        """
        LangGraph node: fixes flutter analyze errors using qwen2.5-coder.

        Pipeline:
        0. max_iter early-exit guard
        1. switch_for_agent("debugger")
        2. Collect file context (capped at MAX_CONTEXT_CHARS)
        3. Build fix prompt with FLUTTER_FIX_RULES (truncated)
        4. Invoke LLM → parse output → write fixed files
        5. _run_buildrunner() — runs AFTER model files are written
        6. Anti-pattern scan on written files
        7. full_preflight() — pub get + gen-l10n
        8. Stagnation check with consecutive counter:
            1 stale iter  → build_status="stagnated"  (soft)
            2+ stale iters → build_status="debug_stuck" (hard escalation)
        9. append_lesson() or append_failure()
        10. eject_after_agent("debugger")
        """
        switch_for_agent("debugger")

        prog = NodeProgress("debug", "qwen25_coder")
        prog.start()

        project          = state.get("output_dir") or state.get("project_path", "")
        iteration        = int(state.get("iteration", 0))
        max_iter         = int(state.get("max_iterations", 5))
        errors           = state.get("errors", []) or []
        curr_hash        = state.get("error_hash", "")
        stale_iterations = int(state.get("stale_iterations", 0))
        framework        = state.get("framework", "Flutter")

        pkg_name = state.get("package_name", "")
        if not pkg_name:
            try:
                from core.utils import sanitize_package_name
                pkg_name = sanitize_package_name(state.get("request", "my_app"))
            except Exception:
                pkg_name = "my_app"

        # ── Guard 0: max iteration early exit ────────────────────
        if iteration >= max_iter:
            prog.stop(f"⛔ Max iterations ({max_iter}) reached — stopping", "red")
            _log(f"debug_node: max_iter reached ({iteration}/{max_iter})")
            result = {
                "files_written":       state.get("files_written", []),
                "files_summary":       state.get("files_summary", {}),
                "debug_output":        f"Max iterations ({max_iter}) reached — aborting debug loop",
                "errors":              errors,
                "validation_warnings": [],
                "analyze_output":      state.get("analyze_output", ""),
                "prev_error_hash":     curr_hash,
                "error_hash":          curr_hash,
                "stale_iterations":    stale_iterations,
                "done":                False,
                "iteration":           iteration,
                "build_status":        "max_iter_reached",
                "framework_used":      state.get("framework_used", ""),
                "package_name":        pkg_name,
            }
        else:
            _log(
                f"debug_node START | iter={iteration}/{max_iter} "
                f"errors={len(errors)} stale={stale_iterations} pkg={pkg_name}"
            )

            try:
                llm = _get_debug_llm()

                errors_text  = "\n".join(errors[:15])
                file_context = _collect_context(state)   # already capped
                lessons = load_lessons(
                    domain=state.get("domain") or state.get("project_type", ""),
                    request=state.get("request", ""),
                    top_k=6,
                    max_chars=1200,
                ) if _LESSONS_OK else ""

                warnings  = state.get("validation_warnings", []) or []
                warn_text = "\n".join(warnings[:10]) if warnings else "(none)"

                # Inject package name into FLUTTER_FIX_RULES dynamically
                rules_with_pkg = FLUTTER_FIX_RULES.replace("{PKG}", pkg_name)

                # ── Build fix prompt ──────────────────────────────
                raw_prompt = f"""You are an expert {framework}/Dart debugger.
Your ONLY job: fix EVERY error listed below. Write COMPLETE corrected files.
ZERO TODOs. ZERO placeholders. ZERO UnimplementedError.


━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
CONTEXT
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
Package  : {pkg_name}
Project  : {project}
Iteration: {iteration} / {max_iter}
Framework: {framework}


ERRORS TO FIX (MUST ALL BE RESOLVED):
{errors_text}


WARNINGS (fix if possible):
{warn_text}


KNOWN FAILURE PATTERNS — NEVER REPEAT THESE:
{lessons}


{rules_with_pkg}


CURRENT FILE CONTENTS:
{file_context}


{_pubspec_block(pkg_name)}


━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
FIX PROTOCOL
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
STEP 1 — Read each error carefully. Find ROOT CAUSE, not just symptom.
STEP 2 — Check file contents above. Understand what is actually broken.
STEP 3 — Write COMPLETE fixed files using this format:


===FILE: lib/filename.dart===
[complete corrected file — every line present]
===END===


===FILE: pubspec.yaml===
[complete pubspec — match template above exactly]
===END===


RULES:
- Write EVERY file needed to fix ALL errors — not just one
- Files must be COMPLETE — no "// rest of file", no "..."
- lib/main.dart must be at minimum 150 lines
- ALL cross-directory imports MUST use package:{pkg_name}/...
- ZERO eval(), ZERO expression_parser
- pubspec.yaml: intl: any (never pinned), generate: true required
- Hive model files MUST include: part '*.g.dart';


FORBIDDEN:
- throw UnimplementedError()
- // TODO or // FIXME
- Partial files with "..." gaps
- Relative imports like 'todo.dart' or '../models/todo.dart'


DONE WHEN: running flutter analyze would show ZERO errors.
Start with the file containing the first error immediately.
"""
                # FIX: truncate before sending — prevents 400/imend crash
                prompt = _safe_truncate(raw_prompt)

                # ── Invoke LLM ───────────────────────────────────
                llm_result = llm.call(prompt)
                raw_output = getattr(llm_result, "content", str(llm_result)) or ""

                dbg_path = os.path.join(project, f"_debug_pass_{iteration}.txt")
                try:
                    with open(dbg_path, "w", encoding="utf-8") as f:
                        f.write(raw_output)
                except Exception:
                    pass

                print(f"  📄 Debug LLM output: {len(raw_output):,} chars")
                _log(f"debug_node LLM output: {len(raw_output)} chars")

                # ── Parse + write fixed files ────────────────────
                written, skipped = _parse_and_write_files(raw_output, project, iteration)

                if not written:
                    print(f"\n  ⚠️  Output preview:\n{raw_output[:500]}\n")
                    raise RuntimeError(
                        f"Debug produced no valid file outputs (iter {iteration}). "
                        f"Skipped: {skipped[:3]}. See {dbg_path}"
                    )

                # ── Post-write buildrunner ───────────────────────
                br_ok, br_output = _run_buildrunner(project)
                if not br_ok:
                    _log(f"debug_node buildrunner FAILED: {br_output}")
                    print(f"  ⚠️  build_runner: {br_output[:200]}")

                # ── Anti-pattern scan ────────────────────────────
                dart_warnings = _post_write_scan(written)
                for w in dart_warnings:
                    print(f"  ⚠️  {w}")
                if dart_warnings:
                    _log(f"debug_node anti-patterns: {dart_warnings}")

                # ── Full preflight (pub get + gen-l10n) ──────────
                preflight_errors: List[str] = []
                if _PREFLIGHT_OK:
                    try:
                        required = state.get("required_files") or []
                        pf = full_preflight(project, required_files=required)
                        for entry in pf.log:
                            print(f"  [preflight] {entry}")
                        if not pf.ok:
                            preflight_errors = pf.errors
                            _log(f"debug_node preflight FAILED: {pf.errors}")
                    except Exception as e:
                        _log(f"debug_node preflight EXCEPTION: {e}")

                # ── Stagnation check ─────────────────────────────
                new_errors = preflight_errors if preflight_errors else errors
                new_hash   = compute_error_hash(new_errors)

                if new_hash == curr_hash and len(written) > 0:
                    stale_iterations += 1
                    _log(f"debug_node stale hash — consecutive={stale_iterations}")
                    print(f"  ⚠️  Error hash unchanged — stale_iterations={stale_iterations}")
                else:
                    stale_iterations = 0

                if stale_iterations >= 2:
                    build_status = "debug_stuck"
                    print("  🔴 debug_stuck — 2+ consecutive stale iterations, escalating")
                    _log("debug_node DEBUG_STUCK — escalating to autogen_node")
                elif stale_iterations == 1:
                    build_status = "stagnated"
                else:
                    build_status = "running"

                # ── File summaries ───────────────────────────────
                summaries = build_summaries(project) if _FILE_UTILS_OK else {}

                # ── Append lesson ────────────────────────────────
                if _LESSONS_OK:
                    try:
                        append_lesson(
                            errors=errors,
                            fixed_files=written,
                            iteration=iteration,
                            project=project,
                        )
                    except Exception as e:
                        _log(f"debug_node append_lesson failed: {e}")

                prog.stop(
                    f"✅ Debug fixed {len(written)} file(s)"
                    + (f" | ⚠️  {len(skipped)} skipped" if skipped else "")
                    + (f" | 🔴 {build_status.upper()}" if build_status != "running" else ""),
                    "red" if build_status == "debug_stuck" else
                    "yellow" if build_status == "stagnated" else "green",
                )

                _log(
                    f"debug_node END | written={len(written)} skipped={len(skipped)} "
                    f"stale={stale_iterations} status={build_status} iter={iteration}"
                )

                result = {
                    "files_written":       state.get("files_written", []) + written,
                    "files_summary":       summaries,
                    "debug_output":        raw_output[:4000],
                    "errors":              new_errors,
                    "validation_warnings": dart_warnings,
                    "analyze_output":      state.get("analyze_output", ""),
                    "prev_error_hash":     curr_hash,
                    "error_hash":          new_hash,
                    "stale_iterations":    stale_iterations,
                    "done":                False,
                    "iteration":           iteration + 1,
                    "build_status":        build_status,
                    "framework_used":      f"LangGraph/debugger (iter {iteration})",
                    "package_name":        pkg_name,
                }

            except Exception as e:
                tb = traceback.format_exc()
                prog.stop(f"❌ Debug failed: {str(e)[:80]}", "red")
                _log(f"debug_node EXCEPTION:\n{tb}")

                if _LESSONS_OK:
                    try:
                        append_failure(
                            errors=errors,
                            reason=str(e),
                            iteration=iteration,
                            project=project,
                        )
                    except Exception:
                        pass

                result = {
                    "files_written":       state.get("files_written", []),
                    "files_summary":       state.get("files_summary", {}),
                    "debug_output":        f"debug_node exception: {e}\n{tb[:500]}",
                    "errors":              errors,
                    "validation_warnings": [],
                    "analyze_output":      state.get("analyze_output", ""),
                    "prev_error_hash":     curr_hash,
                    "error_hash":          curr_hash,
                    "stale_iterations":    stale_iterations,
                    "done":                False,
                    "iteration":           iteration + 1,
                    "build_status":        "debug_error",
                    "framework_used":      state.get("framework_used", ""),
                    "package_name":        pkg_name if "pkg_name" in dir() else "",
                }

            finally:
                eject_after_agent("debugger")

        # ── Phase 4: update Task DAG based on debug result ──────
        try:
            tasks_raw = state.get("tasks", [])
            active_id = state.get("active_task_id")

            if tasks_raw and active_id:
                tasks = tasks_from_dicts(tasks_raw)
                for t in tasks:
                    if t.id == active_id:
                        if result.get("build_status") == "running":
                            # Treat a “running” outcome as productive progress
                            mark_done(
                                t,
                                agent_name,
                                artifact_paths=result.get("files_written") or [],
                            )
                        else:
                            errs = result.get("errors") or []
                            if isinstance(errs, list) and errs:
                                err_msg = str(errs[0])
                            elif isinstance(errs, str):
                                err_msg = errs
                            else:
                                err_msg = "debug_node error"
                            mark_failed(t, err_msg, agent_name)
                        break
                state["tasks"] = tasks_to_dicts(tasks)
        except Exception:
            # Never break main flow because of bookkeeping
            pass

                # Phase 5: persist artifacts + agent outcome
        try:
            from meta_orchestrator.memory.artifacts import save_artifacts
            from meta_orchestrator.memory.agents import record_task_outcome

            project_id = state.get("run_id") or state.get("project_id", "unknown")
            active_id  = state.get("active_task_id", "")
            written    = result.get("files_written") or []
            succeeded  = result.get("build_status") not in (
                "debug_error", "debug_stuck", "max_iter_reached"
            )

            if written and active_id:
                save_artifacts(
                    project_id = project_id,
                    task_id    = active_id,
                    paths      = written,
                    kind       = "code",   # use "doc" in doc_node
                )

            record_task_outcome(agent_name, success=succeeded)

        except Exception:
            pass  # never break main flow


        return result

    finally:
        release_agent_slot(agent_name)
