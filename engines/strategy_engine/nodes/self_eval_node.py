# ============================================================
# engines/strategy_engine/nodes/self_eval_node.py — v3.0
#
# FIXES vs v2.1:
#
#   F1  _FLUTTER_REQUIRED no longer includes lib/app.dart or l10n.yaml
#       unconditionally — these are optional files, not always generated.
#
#   F2  _get_required_files() now builds the list purely from the request.
#       Only checks for files the user actually asked for:
#         - lib/main.dart + pubspec.yaml: always
#         - lib/app.dart: only if router/navigation/multi-screen requested
#         - l10n.yaml + ARB files: only if l10n/i18n/language requested
#         - analysis_options.yaml: always (flutter create writes it)
#
#   F3  _check_pubspec_hygiene() no longer checks for generate:true
#       unconditionally — only checks when l10n was requested.
#
#   F4  Deduction per missing file reduced from 2 → 1 point.
#       A missing optional file should not hard-fail the task.
#       Hard failures (pubspec.yaml, lib/main.dart missing) still score 0.
#
#   F5  HARD_FAIL_FILES list: if these are missing the score is 0
#       immediately, no LLM call needed. All other missing files
#       are soft deductions only.
#
#   F6  short-circuit threshold raised: static_only_score < 2
#       (was < WARN_THRESHOLD=4) to avoid blocking the LLM judge
#       on recoverable issues.
#
#   F7  Added request-aware _needs_l10n() helper used across all checks.
#
#   F8  Removed intl pinned-version check (was causing false positives).
# ============================================================
from __future__ import annotations

import json
import os
import re
import sys
import time
from typing import Any, Dict, List, Tuple

from core.model_manager import release_agent_slot

# ── Project root on sys.path ──────────────────────────────────
_NODE_DIR     = os.path.dirname(os.path.abspath(__file__))
_ENGINE_DIR   = os.path.abspath(os.path.join(_NODE_DIR, ".."))
_PROJECT_ROOT = os.path.abspath(os.path.join(_ENGINE_DIR, "..", ".."))
_META_DIR     = os.path.join(_PROJECT_ROOT, "meta_orchestrator")

for _p in (_PROJECT_ROOT, _META_DIR):
    if _p not in sys.path:
        sys.path.insert(0, _p)

# ── Thresholds ────────────────────────────────────────────────
PASS_THRESHOLD  = 7
WARN_THRESHOLD  = 4

MAX_FILE_PREVIEW  = 200
MAX_FILES_SHOWN   = 15
JUDGE_MAX_TOKENS  = 600
JUDGE_TEMPERATURE = 0.1
JUDGE_TIMEOUT     = 90

# ── Judge model ───────────────────────────────────────────────
JUDGE_MODEL_OLLAMA   = os.getenv("SELF_EVAL_MODEL_OLLAMA",   "phi4-mini:latest")
JUDGE_MODEL_LMSTUDIO = os.getenv("SELF_EVAL_MODEL_LMSTUDIO", "phi-4-mini-instruct")

# F5: Files whose absence is an immediate hard failure (score=0, no LLM)
_HARD_FAIL_FILES = [
    "lib/main.dart",
    "pubspec.yaml",
]

# Always checked — every Flutter project must have these
_FLUTTER_ALWAYS_REQUIRED = [
    "lib/main.dart",
    "pubspec.yaml",
    "analysis_options.yaml",
]


def _log(msg: str) -> None:
    try:
        from core.utils import log_to_file
        log_to_file(msg)
    except Exception:
        pass


# ── F7: Request-aware feature detection helpers ───────────────

def _needs_l10n(request: str) -> bool:
    """True only if the request explicitly asks for localisation."""
    req = request.lower()
    return any(k in req for k in [
        "l10n", "locali", "internation", "arb",
        "vietnamese", "i18n", "intl", "multilingual",
        "multi-language", "multi language", "language support",
        "en+vi", "en + vi", "english and viet",
    ])


def _needs_app_dart(request: str) -> bool:
    """True if the app needs a separate app.dart (router, multi-screen)."""
    req = request.lower()
    return any(k in req for k in [
        "router", "navigation", "go_router", "multi-screen",
        "multiple screen", "screen", "page", "route",
        "app.dart", "multi screen",
    ])


def _needs_hive(request: str) -> bool:
    """True if Hive storage was requested."""
    req = request.lower()
    return any(k in req for k in [
        "hive", "offline", "local storage", "persist",
        "@hivetype", "@hivefield",
    ])


# ══════════════════════════════════════════════════════════════
# STATIC PRE-CHECKS
# ══════════════════════════════════════════════════════════════

def _get_required_files(state: Dict[str, Any]) -> List[str]:
    """
    F1+F2: Build the required-files list FROM the request.
    Never hardcode optional files like l10n.yaml or app.dart.
    """
    # Explicit override from planner/state takes priority
    custom = state.get("required_files") or []
    if custom:
        return list(custom)

    request = (state.get("request") or "").lower()

    # Start with always-required files
    required = list(_FLUTTER_ALWAYS_REQUIRED)

    # app.dart only if navigation/routing requested
    if _needs_app_dart(request):
        required.append("lib/app.dart")

    # l10n files only if localisation requested
    if _needs_l10n(request):
        required.append("l10n.yaml")
        required.append("lib/l10n/app_en.arb")
        # Add vi ARB only if Vietnamese specifically mentioned
        if any(k in request for k in ["vi", "vietnamese", "tiếng việt"]):
            required.append("lib/l10n/app_vi.arb")

    return required


def _check_required_files(
    state:   Dict[str, Any],
    project: str,
) -> Tuple[List[str], bool]:
    """
    Returns (issues_list, hard_fail).
    hard_fail=True if any _HARD_FAIL_FILES are missing.
    F4: Each missing file = -1 deduction (was -2).
    """
    required  = _get_required_files(state)
    issues    = []
    hard_fail = False

    for f in required:
        if not os.path.exists(os.path.join(project, f)):
            issues.append(f"[MISSING FILE] {f}")
            if f in _HARD_FAIL_FILES:
                hard_fail = True

    return issues, hard_fail


def _check_hive_g_files(project: str, request: str) -> List[str]:
    """
    F2: Only scan for .g.dart files if Hive was requested.
    Avoids false positives on projects that don't use Hive.
    """
    if not _needs_hive(request):
        return []

    missing: List[str] = []
    skip = {".dart_tool", "build", ".git"}
    lib_path = os.path.join(project, "lib")
    if not os.path.isdir(lib_path):
        return []

    for root, dirs, files in os.walk(lib_path):
        dirs[:] = [d for d in dirs if d not in skip]
        for fname in files:
            if not fname.endswith(".dart") or fname.endswith(".g.dart"):
                continue
            fpath = os.path.join(root, fname)
            try:
                with open(fpath, encoding="utf-8") as f:
                    if "@HiveType" in f.read():
                        g_path = fpath.replace(".dart", ".g.dart")
                        if not os.path.exists(g_path):
                            rel = os.path.relpath(g_path, project)
                            missing.append(
                                f"[MISSING GENERATED] {rel} — run build_runner"
                            )
            except Exception:
                pass

    return missing


def _check_import_hygiene(project: str, pkg_name: str) -> List[str]:
    """Check for relative imports across lib/ subdirectories."""
    offenders: List[str] = []
    skip = {".dart_tool", "build", ".git"}
    lib_path = os.path.join(project, "lib")
    if not os.path.isdir(lib_path):
        return []

    for root, dirs, files in os.walk(lib_path):
        dirs[:] = [d for d in dirs if d not in skip]
        for fname in files:
            if not fname.endswith(".dart"):
                continue
            fpath = os.path.join(root, fname)
            try:
                with open(fpath, encoding="utf-8") as f:
                    content = f.read()
                # Only flag cross-directory relative imports (not same-folder)
                if re.search(r"import\s+'(?!package:)\.\./[^']+\.dart'", content):
                    rel = os.path.relpath(fpath, project)
                    offenders.append(
                        f"[RELATIVE IMPORT] {rel} — use package:{pkg_name}/... instead"
                    )
            except Exception:
                pass

    return offenders


def _check_pubspec_hygiene(project: str, request: str) -> List[str]:
    """
    F3: Only check generate:true when l10n was requested.
    F8: Removed intl pinned-version check (false positive).
    """
    issues: List[str] = []
    pubspec_path = os.path.join(project, "pubspec.yaml")

    if not os.path.exists(pubspec_path):
        return ["[PUBSPEC] pubspec.yaml not found"]

    try:
        with open(pubspec_path, encoding="utf-8") as f:
            text = f.read()

        # F3: only check generate:true if l10n was requested
        if _needs_l10n(request):
            if "generate: true" not in text:
                issues.append(
                    "[PUBSPEC] Missing 'generate: true' — required for gen-l10n"
                )

        # Check for markdown fences accidentally included (common LLM mistake)
        if "```" in text:
            issues.append(
                "[PUBSPEC] Contains markdown fences (```) — pubspec.yaml is invalid"
            )

    except Exception as e:
        issues.append(f"[PUBSPEC] Could not read pubspec.yaml: {e}")

    return issues


def _run_static_checks(
    state:    Dict[str, Any],
    project:  str,
    pkg_name: str,
) -> Tuple[List[str], int, bool]:
    """
    Returns (all_issues, deduction, hard_fail).

    F4: Deduction weights:
      - Hard-fail missing file (main.dart, pubspec): immediate score=0
      - Other missing file:  -1 per file
      - Missing .g.dart:     -1 per file
      - Relative import:     -1 per file
      - Pubspec issue:       -1 per issue
    """
    request = state.get("request", "")

    file_issues, hard_fail = _check_required_files(state, project)
    hive_issues            = _check_hive_g_files(project, request)
    import_issues          = _check_import_hygiene(project, pkg_name)
    pubspec_issues         = _check_pubspec_hygiene(project, request)

    all_issues = file_issues + hive_issues + import_issues + pubspec_issues

    # F4: 1 point per issue (was 2 for missing files)
    deduction = len(all_issues)

    for issue in all_issues:
        print(f"  ⚠️  {issue}")

    _log(
        f"self_eval static: {len(all_issues)} issues "
        f"deduction={deduction} hard_fail={hard_fail}"
    )

    return all_issues, deduction, hard_fail


# ══════════════════════════════════════════════════════════════
# PROMPT, PARSING, LLM CALL, DISPLAY
# ══════════════════════════════════════════════════════════════

def _build_judge_prompt(
    request:       str,
    files_written: List[str],
    project_path:  str,
    framework:     str,
    domain:        str,
    static_issues: List[str],
) -> str:
    previews: List[str] = []
    for fp in files_written[:MAX_FILES_SHOWN]:
        try:
            with open(fp, encoding="utf-8", errors="replace") as fh:
                snippet = fh.read(MAX_FILE_PREVIEW).replace("\n", " ").strip()
            rel = os.path.relpath(fp, project_path) if project_path else fp
            previews.append(f"  - {rel}: {snippet}")
        except Exception:
            previews.append(f"  - {os.path.basename(fp)}: [unreadable]")

    file_block = "\n".join(previews) if previews else "  (no files)"
    extra = (
        f" ({len(files_written) - MAX_FILES_SHOWN} more)"
        if len(files_written) > MAX_FILES_SHOWN else ""
    )

    static_block = ""
    if static_issues:
        static_block = (
            "\n\nPRE-SCAN FINDINGS (already detected — factor into score):\n"
            + "\n".join(f"  - {s}" for s in static_issues[:10])
        )

    return f"""You are a code quality judge. Review the output of a code generation pipeline.

ORIGINAL REQUEST:
{request[:600]}

DOMAIN / FRAMEWORK: {domain or "unknown"} / {framework or "unknown"}

FILES WRITTEN ({len(files_written)} total{extra}):
{file_block}{static_block}

TASK:
1. Score completeness and quality from 0 to 10.
   - 9-10: Fully meets request, production quality, no issues.
   - 7-8:  Meets request with minor issues.
   - 4-6:  Partially meets request or has significant issues.
   - 0-3:  Missing major features or broken.

2. List up to 5 MISSING FEATURES (things the request asked for but are absent).
3. List up to 5 QUALITY ISSUES (bugs, bad patterns, security problems).

RESPOND IN THIS EXACT JSON FORMAT (no markdown, no explanation outside JSON):
{{
  "score": <integer 0-10>,
  "missing_features": ["feature 1", "feature 2"],
  "quality_issues": ["issue 1", "issue 2"],
  "summary": "<one sentence verdict>"
}}""".strip()


def _parse_judge_response(text: str) -> Tuple[int, List[str], List[str], str]:
    text = re.sub(r"<think>.*?</think>", "", text, flags=re.DOTALL).strip()

    json_match = re.search(r"\{.*\}", text, re.DOTALL)
    if json_match:
        try:
            data    = json.loads(json_match.group(0))
            score   = max(0, min(10, int(data.get("score", 0))))
            missing = [str(x) for x in data.get("missing_features", [])][:5]
            issues  = [str(x) for x in data.get("quality_issues",   [])][:5]
            summary = str(data.get("summary", ""))[:200]
            return score, missing, issues, summary
        except (json.JSONDecodeError, ValueError, TypeError):
            pass

    score_match = re.search(r"\b(?:score|rating)[:\s]+(\d+)", text, re.IGNORECASE)
    if score_match:
        score = max(0, min(10, int(score_match.group(1))))
    else:
        num_match = re.search(r"(\d+)\s*/\s*10", text)
        score = int(num_match.group(1)) if num_match else 5

    return score, [], [], text[:200]


def _call_judge(prompt: str, backend: str = "Ollama") -> str:
    system = (
        "You are a strict code quality judge. "
        "Always respond with valid JSON exactly matching the requested format."
    )
    try:
        if backend == "LM Studio":
            try:
                from engines.strategy_engine.nodes.coder_node import call_lm_studio_direct
                resp = call_lm_studio_direct(
                    prompt=prompt,
                    system=system,
                    temperature=JUDGE_TEMPERATURE,
                    max_tokens=JUDGE_MAX_TOKENS,
                    timeout=JUDGE_TIMEOUT,
                    model=JUDGE_MODEL_LMSTUDIO,
                )
                return resp.get("content", "")
            except Exception:
                pass

        from engines.strategy_engine.nodes.coder_node import call_ollama_direct
        resp = call_ollama_direct(
            model=JUDGE_MODEL_OLLAMA,
            prompt=prompt,
            system=system,
            temperature=JUDGE_TEMPERATURE,
            max_tokens=JUDGE_MAX_TOKENS,
            timeout=JUDGE_TIMEOUT,
        )
        return resp.get("content", "")

    except Exception as e:
        return (
            f'{{"score": 5, "missing_features": [], "quality_issues": [], '
            f'"summary": "Judge error: {str(e)[:80]}"}}'
        )


def _print_eval_result(
    score:         int,
    missing:       List[str],
    issues:        List[str],
    summary:       str,
    static_issues: List[str],
) -> None:
    try:
        from rich.console import Console
        from rich.panel   import Panel
        from rich.table   import Table
        from rich         import box

        console = Console()
        colour  = "green" if score >= PASS_THRESHOLD else ("yellow" if score >= WARN_THRESHOLD else "red")
        verdict = "✅ PASS" if score >= PASS_THRESHOLD else ("⚠️  WARN" if score >= WARN_THRESHOLD else "❌ FAIL")
        t = Table(box=box.SIMPLE, show_header=False, padding=(0, 1))
        t.add_column(style="bold cyan", width=16)
        t.add_column()
        t.add_row("Score",   f"[{colour}]{score}/10[/{colour}]")
        t.add_row("Verdict", verdict)
        t.add_row("Summary", summary[:100] if summary else "—")
        if missing:
            t.add_row("Missing",     "; ".join(missing[:3]))
        if issues:
            t.add_row("Issues",      "; ".join(issues[:3]))
        if static_issues:
            t.add_row("Static Scan", f"{len(static_issues)} issue(s) found")
        console.print(Panel(t, title="🔍 Self-Eval", border_style=colour))
    except Exception:
        print(f"  🔍 Self-Eval: {score}/10 — {summary}")
        if static_issues:
            print(f"  ⚠️  Static issues: {len(static_issues)}")


# ══════════════════════════════════════════════════════════════
# ROUTE FUNCTION
# ══════════════════════════════════════════════════════════════

def route_after_self_eval(state: Dict[str, Any]) -> str:
    score = state.get("self_eval_score", 5)
    if score >= PASS_THRESHOLD:
        return "self_eval_pass"
    if score >= WARN_THRESHOLD:
        return "self_eval_warn"
    return "self_eval_warn"


# ══════════════════════════════════════════════════════════════
# MAIN NODE FUNCTION
# ══════════════════════════════════════════════════════════════

def self_eval_node(state: Dict[str, Any]) -> Dict[str, Any]:
    cfg        = state.get("agent_config")
    agent_name = cfg.agent_name if cfg else "self_eval"

    try:
        start_time = time.time()

        request         = state.get("request", "")
        files_written   = list(state.get("files_written", []))
        project_path    = state.get("output_dir") or state.get("project_path", "")
        framework       = state.get("framework", "")
        domain          = state.get("domain", "")
        backend         = state.get("llm_backend", "Ollama")
        pkg_name        = state.get("package_name", "my_app")
        prev_errors     = list(state.get("errors", []) or [])

        _log(
            f"self_eval_node START | files={len(files_written)} "
            f"backend={backend} request_preview={request[:60]}"
        )

        if not files_written:
            _log("self_eval_node: no files written — short-circuit")
            return {
                **state,
                "self_eval_score":         0,
                "self_eval_passed":        False,
                "self_eval_notes":         "No files written — skipping self-eval.",
                "self_eval_action_items":  ["Coder produced no output files."],
                "self_eval_static_issues": [],
            }

        # ── Step 1: static checks ──────────────────────────────
        print("  🔎 Running static pre-checks...")
        static_issues, deduction, hard_fail = _run_static_checks(
            state, project_path, pkg_name
        )
        print(
            f"  🔎 Static: {len(static_issues)} issue(s) found "
            f"— score deduction: -{deduction}"
        )

        all_errors = list(prev_errors)
        for issue in static_issues:
            if issue not in all_errors:
                all_errors.append(issue)

        # F5: Hard fail — core files missing, no LLM call needed
        if hard_fail:
            summary = (
                "Hard failure: lib/main.dart or pubspec.yaml missing. "
                "Scaffold must run before coder."
            )
            _print_eval_result(0, [], [], summary, static_issues)
            _log(f"self_eval_node END (hard-fail) | duration={time.time()-start_time:.1f}s")
            return {
                **state,
                "self_eval_score":         0,
                "self_eval_passed":        False,
                "self_eval_notes":         summary,
                "self_eval_action_items":  static_issues,
                "self_eval_static_issues": static_issues,
                "errors":                  all_errors,
                "self_eval_retried":       True,
            }

        # F6: Static-only pre-score — only short-circuit on very severe failures
        static_only_score = max(0, 10 - deduction)

        if static_only_score < 2:
            # Genuinely unrecoverable — don't waste time on LLM judge
            summary = "Static checks: too many issues for LLM review."
            _print_eval_result(static_only_score, [], [], summary, static_issues)
            _log(
                f"self_eval_node END (static-only) | "
                f"score={static_only_score} duration={time.time()-start_time:.1f}s"
            )
            return {
                **state,
                "self_eval_score":         static_only_score,
                "self_eval_passed":        False,
                "self_eval_notes":         summary,
                "self_eval_action_items":  static_issues,
                "self_eval_static_issues": static_issues,
                "errors":                  all_errors,
                "self_eval_retried":       True,
            }

        # ── Step 2: LLM judge ──────────────────────────────────
        print("  🤖 Calling LLM judge...")
        prompt = _build_judge_prompt(
            request       = request,
            files_written = files_written,
            project_path  = project_path,
            framework     = framework,
            domain        = domain,
            static_issues = static_issues,
        )

        raw_response = _call_judge(prompt, backend=backend)
        llm_score, missing, issues, summary = _parse_judge_response(raw_response)

        # Apply deduction to LLM score
        final_score = max(0, llm_score - deduction)
        _log(
            f"self_eval_node: llm_score={llm_score} "
            f"deduction={deduction} final={final_score}"
        )

        passed       = final_score >= PASS_THRESHOLD
        action_items = (
            [f"[MISSING] {m}" for m in missing] +
            [f"[ISSUE]   {i}" for i in issues] +
            static_issues
        )

        for issue in static_issues:
            if issue not in all_errors:
                all_errors.append(issue)

        _print_eval_result(final_score, missing, issues, summary, static_issues)

        duration = time.time() - start_time

        try:
            from core.run_logger import NodeExperienceLogger
            NodeExperienceLogger.record(
                run_id           = state.get("run_id", ""),
                node             = "self_eval",
                model            = (
                    JUDGE_MODEL_LMSTUDIO if backend == "LM Studio"
                    else JUDGE_MODEL_OLLAMA
                ),
                prompt           = prompt,
                response         = raw_response,
                domain           = domain,
                category         = state.get("request_category", ""),
                persona          = "self_eval_judge",
                self_eval_score  = final_score,
                inference_time_s = duration,
            )
        except Exception:
            pass

        _log(
            f"self_eval_node END | llm={llm_score} deduction={deduction} "
            f"final={final_score} passed={passed} "
            f"static_issues={len(static_issues)} duration={duration:.1f}s"
        )

        existing_review = str(state.get("review_notes", ""))
        review_notes_updated = existing_review
        if action_items:
            ai_block = "\n\nSELF-EVAL ACTION ITEMS:\n" + "\n".join(
                f"- {a}" for a in action_items
            )
            review_notes_updated = existing_review + ai_block

        return {
            **state,
            "self_eval_score":         final_score,
            "self_eval_passed":        passed,
            "self_eval_notes":         raw_response[:2000],
            "self_eval_action_items":  action_items,
            "self_eval_static_issues": static_issues,
            "errors":                  all_errors,
            "review_notes":            review_notes_updated,
            "self_eval_retried":       True,
        }

    finally:
        release_agent_slot(agent_name)


__all__ = [
    "self_eval_node",
    "route_after_self_eval",
    "PASS_THRESHOLD",
    "WARN_THRESHOLD",
]