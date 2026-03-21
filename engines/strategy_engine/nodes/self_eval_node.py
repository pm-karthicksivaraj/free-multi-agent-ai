# ============================================================
# engines/strategy_engine/nodes/self_eval_node.py — v2.1
#
# Changes from v2.0:
#   8. If static deductions alone imply score < 4, skip LLM judge:
#      - static_only_score = max(0, 10 - deduction)
#      - if static_only_score < WARN_THRESHOLD:
#          * no _call_judge()
#          * self_eval_score = static_only_score
#          * self_eval_retried = True (one retry)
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

# ── Default required files per framework ─────────────────────
_FLUTTER_REQUIRED = [
    "lib/main.dart",
    "lib/app.dart",
    "pubspec.yaml",
    "l10n.yaml",
    "analysis_options.yaml",
]

_FLUTTER_REQUIRED_L10N = [
    "lib/l10n/app_en.arb",
    "lib/l10n/app_vi.arb",
]


def _log(msg: str) -> None:
    try:
        from core.utils import log_to_file
        log_to_file(msg)
    except Exception:
        pass


# ══════════════════════════════════════════════════════════════
# STATIC PRE-CHECKS
# ══════════════════════════════════════════════════════════════
def _get_required_files(state: Dict[str, Any]) -> List[str]:
    custom = state.get("required_files") or []
    if custom:
        return list(custom)

    request = (state.get("request") or "").lower()
    required = list(_FLUTTER_REQUIRED)

    if any(k in request for k in ["l10n", "locali", "internation", "arb", "vietnamese"]):
        required += _FLUTTER_REQUIRED_L10N

    return required


def _check_required_files(state: Dict[str, Any], project: str) -> List[str]:
    required = _get_required_files(state)
    return [
        f"[MISSING FILE] {f}"
        for f in required
        if not os.path.exists(os.path.join(project, f))
    ]


def _check_hive_g_files(project: str) -> List[str]:
    missing: List[str] = []
    skip = {".dart_tool", "build", ".git"}

    for root, dirs, files in os.walk(os.path.join(project, "lib")):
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
    offenders: List[str] = []
    skip = {".dart_tool", "build", ".git"}

    for root, dirs, files in os.walk(os.path.join(project, "lib")):
        dirs[:] = [d for d in dirs if d not in skip]
        for fname in files:
            if not fname.endswith(".dart"):
                continue
            fpath = os.path.join(root, fname)
            try:
                with open(fpath, encoding="utf-8") as f:
                    content = f.read()
                if re.search(r"import\s+'(?!package:)[./][^']+\.dart'", content):
                    rel = os.path.relpath(fpath, project)
                    offenders.append(
                        f"[RELATIVE IMPORT] {rel} — use package:{pkg_name}/... instead"
                    )
            except Exception:
                pass

    return offenders


def _check_pubspec_hygiene(project: str) -> List[str]:
    issues: List[str] = []
    pubspec_path = os.path.join(project, "pubspec.yaml")

    if not os.path.exists(pubspec_path):
        return ["[PUBSPEC] pubspec.yaml not found"]

    try:
        with open(pubspec_path, encoding="utf-8") as f:
            text = f.read()

        if "generate: true" not in text:
            issues.append("[PUBSPEC] Missing 'generate: true' — required for gen-l10n")

        if re.search(r"intl:\s*\^", text):
            issues.append("[PUBSPEC] intl must be 'any' — not a pinned version like ^0.19")

    except Exception as e:
        issues.append(f"[PUBSPEC] Could not read pubspec.yaml: {e}")

    return issues


def _run_static_checks(
    state:   Dict[str, Any],
    project: str,
    pkg_name: str,
) -> Tuple[List[str], int]:
    all_issues: List[str] = []

    missing_files   = _check_required_files(state, project)
    missing_g       = _check_hive_g_files(project)
    bad_imports     = _check_import_hygiene(project, pkg_name)
    pubspec_issues  = _check_pubspec_hygiene(project)

    all_issues.extend(missing_files)
    all_issues.extend(missing_g)
    all_issues.extend(bad_imports)
    all_issues.extend(pubspec_issues)

    deduction = (
        len(missing_files)  * 2 +
        len(missing_g)      * 1 +
        len(bad_imports)    * 1 +
        len(pubspec_issues) * 1
    )

    for issue in all_issues:
        print(f"  ⚠️  {issue}")
    _log(f"self_eval static: {len(all_issues)} issues, deduction={deduction}")

    return all_issues, deduction


# ══════════════════════════════════════════════════════════════
# PROMPT, PARSING, LLM CALL, DISPLAY
# (unchanged from v2.0)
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
    score:          int,
    missing:        List[str],
    issues:         List[str],
    summary:        str,
    retrying:       bool,
    static_issues:  List[str],
) -> None:
    try:
        from rich.console import Console
        from rich.panel   import Panel
        from rich.table   import Table
        from rich         import box

        console = Console()
        colour  = "green" if score >= PASS_THRESHOLD else ("yellow" if score >= WARN_THRESHOLD else "red")
        verdict = "✅ PASS" if score >= PASS_THRESHOLD else ("⚠️  WARN" if score >= WARN_THRESHOLD else "❌ RETRY")
        if retrying:
            verdict = "🔄 RETRYING CODER"

        t = Table(box=box.SIMPLE, show_header=False, padding=(0, 1))
        t.add_column(style="bold cyan", width=16)
        t.add_column()
        t.add_row("Score",   f"[{colour}]{score}/10[/{colour}]")
        t.add_row("Verdict", verdict)
        t.add_row("Summary", summary[:100] if summary else "—")
        if missing:
            t.add_row("Missing",      "; ".join(missing[:3]))
        if issues:
            t.add_row("Issues",       "; ".join(issues[:3]))
        if static_issues:
            t.add_row("Static Scan",  f"{len(static_issues)} issue(s) found")
        console.print(Panel(t, title="🔍 Self-Eval", border_style=colour))
    except Exception:
        print(f"  🔍 Self-Eval: {score}/10 — {summary}")
        if static_issues:
            print(f"  ⚠️  Static issues: {len(static_issues)}")


# ══════════════════════════════════════════════════════════════
# ROUTE FUNCTION
# ══════════════════════════════════════════════════════════════
def route_after_self_eval(state: Dict[str, Any]) -> str:
    score   = state.get("self_eval_score", 5)
    retried = state.get("self_eval_retried", False)

    if score >= PASS_THRESHOLD:
        return "self_eval_pass"
    if score >= WARN_THRESHOLD:
        return "self_eval_warn"
    if not retried:
        return "self_eval_retry"
    return "self_eval_warn"


# ══════════════════════════════════════════════════════════════
# MAIN NODE FUNCTION
# ══════════════════════════════════════════════════════════════
def self_eval_node(state: Dict[str, Any]) -> Dict[str, Any]:
    from core.model_manager import release_agent_slot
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
        already_retried = bool(state.get("self_eval_retried", False))
        pkg_name        = state.get("package_name", "my_app")
        prev_errors     = list(state.get("errors", []) or [])

        _log(
            f"self_eval_node START | files={len(files_written)} "
            f"backend={backend} retried={already_retried}"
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

        # Step 1: static checks
        print("  🔎 Running static pre-checks...")
        static_issues, deduction = _run_static_checks(state, project_path, pkg_name)
        print(
            f"  🔎 Static: {len(static_issues)} issue(s) found "
            f"— score deduction: -{deduction}"
        )

        # Compute static-only worst-case score
        static_only_score = max(0, 10 - deduction)
        all_errors = list(prev_errors)
        for issue in static_issues:
            if issue not in all_errors:
                all_errors.append(issue)

        # Short-circuit: hard static failure → skip LLM, force retry once
        if static_only_score < WARN_THRESHOLD:
            final_score = static_only_score
            retrying = not already_retried
            summary = "Static checks failed (core files or tooling missing)."
            action_items = list(static_issues)

            _print_eval_result(final_score, [], [], summary, retrying, static_issues)

            duration = time.time() - start_time
            _log(
                f"self_eval_node END (static-only) | static_only={static_only_score} "
                f"final={final_score} retrying={retrying} static_issues={len(static_issues)} "
                f"duration={duration:.1f}s"
            )

            existing_review = str(state.get("review_notes", ""))
            review_notes_updated = existing_review
            if action_items:
                ai_block = "\n\nSELF-EVAL ACTION ITEMS:\n" + "\n".join(
                    f"- {a}" for a in action_items
                )
                review_notes_updated = existing_review + ai_block

            updates: Dict[str, Any] = {
                "self_eval_score":         final_score,
                "self_eval_passed":        False,
                "self_eval_notes":         summary,
                "self_eval_action_items":  action_items,
                "self_eval_static_issues": static_issues,
                "errors":                  all_errors,
                "review_notes":            review_notes_updated,
                "self_eval_retried":       True if retrying else already_retried,
            }

            if retrying:
                print(
                    f"  🔄 Self-eval static-only score {final_score}/10 "
                    f"— routing back to coder for one retry."
                )

            return {**state, **updates}

        # Step 2: LLM judge (only if static-only score is not a hard fail)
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

        # Step 3: apply deduction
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

        retrying = (final_score < WARN_THRESHOLD) and not already_retried

        _print_eval_result(final_score, missing, issues, summary, retrying, static_issues)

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
            f"final={final_score} passed={passed} retrying={retrying} "
            f"static_issues={len(static_issues)} duration={duration:.1f}s"
        )

        existing_review = str(state.get("review_notes", ""))
        review_notes_updated = existing_review
        if action_items:
            ai_block = "\n\nSELF-EVAL ACTION ITEMS:\n" + "\n".join(
                f"- {a}" for a in action_items
            )
            review_notes_updated = existing_review + ai_block

        updates2: Dict[str, Any] = {
            "self_eval_score":         final_score,
            "self_eval_passed":        passed,
            "self_eval_notes":         raw_response[:2000],
            "self_eval_action_items":  action_items,
            "self_eval_static_issues": static_issues,
            "errors":                  all_errors,
            "review_notes":            review_notes_updated,
            "self_eval_retried":       True if retrying else already_retried,
        }

        if retrying:
            print(
                f"  🔄 Self-eval score {final_score}/10 "
                f"— routing back to coder for one retry."
            )

        return {**state, **updates2}
    finally:
        release_agent_slot(agent_name)

__all__ = [
    "self_eval_node",
    "route_after_self_eval",
    "PASS_THRESHOLD",
    "WARN_THRESHOLD",
]
