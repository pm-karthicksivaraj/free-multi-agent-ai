# ============================================================
# engines/strategy_engine/nodes/self_eval_node.py — v5.0
# All gate logic imported from engines.flutter_engine.request_gates
# No duplicate gate functions in this file
# ============================================================
from __future__ import annotations

import hashlib
import json
import os
import re
import sys
import time
from typing import Any, Dict, List, Tuple

from core.model_manager import release_agent_slot

from engines.flutter_engine.request_gates import (
    needs_l10n,
    needs_vietnamese,
    needs_app_dart,
    needs_hive as _request_needs_hive,
    has_hive_annotations as _project_has_hive_annotations,
    is_file_gated_out,
)

# ── Project root on sys.path ──────────────────────────────────
_NODE_DIR = os.path.dirname(os.path.abspath(__file__))
_ENGINE_DIR = os.path.abspath(os.path.join(_NODE_DIR, ".."))
_PROJECT_ROOT = os.path.abspath(os.path.join(_ENGINE_DIR, "..", ".."))
_META_DIR = os.path.join(_PROJECT_ROOT, "meta_orchestrator")

for _p in (_PROJECT_ROOT, _META_DIR):
    if _p not in sys.path:
        sys.path.insert(0, _p)

# ── Thresholds ────────────────────────────────────────────────
PASS_THRESHOLD = 7
WARN_THRESHOLD = 4

MAX_FILE_PREVIEW = 200
MAX_FILES_SHOWN = 15
JUDGE_MAX_TOKENS = 600
JUDGE_TEMPERATURE = 0.1
JUDGE_TIMEOUT = 90

JUDGE_MODEL_OLLAMA = os.getenv("SELF_EVAL_MODEL_OLLAMA", "phi4-mini:latest")
JUDGE_MODEL_LMSTUDIO = os.getenv("SELF_EVAL_MODEL_LMSTUDIO", "phi-4-mini-instruct")

_HARD_FAIL_FILES = [
    "lib/main.dart",
    "pubspec.yaml",
]

_FLUTTER_ALWAYS_REQUIRED = [
    "lib/main.dart",
    "pubspec.yaml",
    "analysis_options.yaml",
]

_OPTIONAL_GATED_FILES = {
    "lib/app.dart",
    "l10n.yaml",
    "lib/l10n/app_en.arb",
    "lib/l10n/app_vi.arb",
}



def _norm_rel(path: str, project: str = "") -> str:
    p = str(path or "").replace("\\", "/").strip()
    if project:
        proj = project.replace("\\", "/").rstrip("/") + "/"
        if p.startswith(proj):
            return p[len(proj):]
    return p.lstrip("./")


def _unique_keep_order(items: List[str]) -> List[str]:
    out: List[str] = []
    seen = set()
    for item in items:
        if item and item not in seen:
            seen.add(item)
            out.append(item)
    return out


def _read_text(path: str) -> str:
    try:
        with open(path, encoding="utf-8", errors="replace") as f:
            return f.read()
    except Exception:
        return ""


def _resolve_original_request(state: Dict[str, Any]) -> str:
    # 1. Prefer clean keys
    for key in ("original_request", "user_request", "clean_request"):
        value = state.get(key)
        if isinstance(value, str) and value.strip():
            return value.strip()

    # 2. Fallback extraction
    value = state.get("request") or state.get("prompt") or ""
    if not isinstance(value, str) or not value.strip():
        return ""

    text = value.strip()

    if "ORIGINAL REQUEST:" in text:
        text = text.split("ORIGINAL REQUEST:", 1)[1].strip()

    # Stop before injected sections
    STOP_MARKERS = (
        "YOUR TASK:", "SESSION CONTEXT:", "DEPT SKILL GUIDE", 
        "── DEPT SKILL", "# Flutter Development Skill", 
        "## Architecture", "## Internationalisation"
    )
    for marker in STOP_MARKERS:
        if marker in text:
            text = text.split(marker, 1)[0].strip()

    # Keep only first meaningful paragraph
    if "\n\n" in text:
        text = text.split("\n\n", 1)[0].strip()

    return text[:500]  # safety limit


def _sanitize_required_files(
    requested_files: List[str],
    request: str,
    project: str,
) -> List[str]:
    out: List[str] = []
    for raw in requested_files:
        rel = _norm_rel(raw, project)
        if not rel:
            continue
        if not is_file_gated_out(rel, request, project):
            out.append(rel)
    return _unique_keep_order(out)


# ══════════════════════════════════════════════════════════════
# STATIC PRE-CHECKS
# ══════════════════════════════════════════════════════════════
def _get_required_files(state: Dict[str, Any], project: str) -> List[str]:
    request = _resolve_original_request(state)
    _log(f"[self_eval] request: {request!r}")

    # 1) If planner/engine provided an explicit required_files list, respect it.
    custom = state.get("required_files") or []
    if custom:
        required = _sanitize_required_files(list(custom), request, project)
    else:
        # 2) Minimal default for Flutter when nothing explicit is provided.
        required = list(_FLUTTER_ALWAYS_REQUIRED)

        if needs_app_dart(request):
            required.append("lib/app.dart")

        if needs_l10n(request):
            required.append("l10n.yaml")
            required.append("lib/l10n/app_en.arb")
            if needs_vietnamese(request):
                required.append("lib/l10n/app_vi.arb")

    required = _unique_keep_order(required)
    _log(f"[self_eval] required(before gate): {required}")
    return required


def _check_required_files(
    state: Dict[str, Any],
    project: str,
    pkg_name: str = "",
) -> Tuple[List[str], bool]:
    request = _resolve_original_request(state)
    required = _get_required_files(state, project)

    # Gate out files not applicable to this request — works on any path format
    required = [f for f in required if not is_file_gated_out(f, request, project)]
    _log(f"[self_eval] required(after gate): {required}")

    issues: List[str] = []
    hard_fail = False
    for rel in required:
        full = os.path.join(project, rel) if not os.path.isabs(rel) else rel
        if not os.path.exists(full):
            issues.append(f"[MISSING FILE] {rel}")
            if rel in _HARD_FAIL_FILES:
                hard_fail = True

    return issues, hard_fail


def _check_hive_g_files(project: str, request: str) -> List[str]:
    if not (_request_needs_hive(request) or _project_has_hive_annotations(project)):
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
            content = _read_text(fpath)
            if "@HiveType" in content:
                g_path = fpath.replace(".dart", ".g.dart")
                if not os.path.exists(g_path):
                    rel = os.path.relpath(g_path, project).replace("\\", "/")
                    missing.append(f"[MISSING GENERATED] {rel} — run build_runner")

    return _unique_keep_order(missing)


def _check_import_hygiene(project: str, pkg_name: str) -> List[str]:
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
            content = _read_text(fpath)
            if re.search(r"import\s+'(?!package:)\.\./[^']+\.dart'", content):
                rel = os.path.relpath(fpath, project).replace("\\", "/")
                offenders.append(
                    f"[RELATIVE IMPORT] {rel} — use package:{pkg_name}/... instead"
                )

    return _unique_keep_order(offenders)


def _check_pubspec_hygiene(project: str, request: str) -> List[str]:
    issues: List[str] = []
    pubspec_path = os.path.join(project, "pubspec.yaml")

    if not os.path.isfile(pubspec_path):
        return ["[PUBSPEC] pubspec.yaml not found"]

    text = _read_text(pubspec_path)
    if not text.strip():
        return ["[PUBSPEC] pubspec.yaml is empty or unreadable"]

    if needs_l10n(request) and "generate: true" not in text:
        issues.append("[PUBSPEC] Missing 'generate: true' — required for gen-l10n")

    if "```" in text:
        issues.append("[PUBSPEC] Contains markdown fences (```) — pubspec.yaml is invalid")

    dep_block = re.search(r"(^dependencies:\s*\n(?:^[ \t].*\n?)*)", text, flags=re.MULTILINE)
    if dep_block and re.search(r"^\s{2}flutter_test\s*:", dep_block.group(1), flags=re.MULTILINE):
        issues.append("[PUBSPEC] flutter_test is under dependencies — must be under dev_dependencies")

    return _unique_keep_order(issues)


def _check_unexpected_optional_artifacts(project: str, request: str) -> List[str]:
    issues: List[str] = []
    need_l10n = needs_l10n(request)
    need_hive = _request_needs_hive(request) or _project_has_hive_annotations(project)

    pubspec_path = os.path.join(project, "pubspec.yaml")
    pubspec = _read_text(pubspec_path) if os.path.isfile(pubspec_path) else ""

    if not need_l10n:
        if os.path.isfile(os.path.join(project, "l10n.yaml")):
            issues.append("[UNEXPECTED L10N] l10n.yaml exists but localisation was not requested")
        if os.path.isfile(os.path.join(project, "lib", "l10n", "app_en.arb")):
            issues.append("[UNEXPECTED L10N] lib/l10n/app_en.arb exists but localisation was not requested")
        if os.path.isfile(os.path.join(project, "lib", "l10n", "app_vi.arb")):
            issues.append("[UNEXPECTED L10N] lib/l10n/app_vi.arb exists but localisation was not requested")
        if "generate: true" in pubspec:
            issues.append("[UNEXPECTED L10N] pubspec.yaml has generate: true but localisation was not requested")

    if not need_hive:
        if re.search(r"^\s{2}build_runner\s*:", pubspec, flags=re.MULTILINE):
            issues.append("[UNEXPECTED BUILD] build_runner present but Hive/codegen was not requested")
        if re.search(r"^\s{2}hive_generator\s*:", pubspec, flags=re.MULTILINE):
            issues.append("[UNEXPECTED BUILD] hive_generator present but Hive/codegen was not requested")

    return _unique_keep_order(issues)


def _run_static_checks(
    state: Dict[str, Any],
    project: str,
    pkg_name: str,
) -> Tuple[List[str], int, bool]:
    request = _resolve_original_request(state)

    if not project or not os.path.isdir(project):
        return ["[PROJECT] Project directory missing or invalid"], 10, True

    file_issues, hard_fail = _check_required_files(state, project)
    hive_issues = _check_hive_g_files(project, request)
    import_issues = _check_import_hygiene(project, pkg_name)
    pubspec_issues = _check_pubspec_hygiene(project, request)
    unexpected_issues = _check_unexpected_optional_artifacts(project, request)

    all_issues = _unique_keep_order(
        file_issues + hive_issues + import_issues + pubspec_issues + unexpected_issues
    )

    deduction = len(all_issues)

    for issue in all_issues:
        print(f"  ⚠️  {issue}")

    _log(
        f"self_eval static: issues={len(all_issues)} "
        f"deduction={deduction} hard_fail={hard_fail}"
    )

    return all_issues, deduction, hard_fail


# ══════════════════════════════════════════════════════════════
# PROMPT, PARSING, LLM CALL, DISPLAY
# ══════════════════════════════════════════════════════════════
def _resolve_written_file(fp: str, project_path: str) -> str:
    if os.path.isabs(fp):
        return fp
    if project_path:
        joined = os.path.join(project_path, fp)
        if os.path.exists(joined):
            return joined
    return fp


def _build_judge_prompt(
    request: str,
    files_written: List[str],
    project_path: str,
    framework: str,
    domain: str,
    static_issues: List[str],
) -> str:
    previews: List[str] = []
    for fp in files_written[:MAX_FILES_SHOWN]:
        resolved = _resolve_written_file(fp, project_path)
        try:
            with open(resolved, encoding="utf-8", errors="replace") as fh:
                snippet = fh.read(MAX_FILE_PREVIEW).replace("\n", " ").strip()
            rel = os.path.relpath(resolved, project_path) if project_path and os.path.exists(resolved) else fp
            previews.append(f"  - {rel}: {snippet}")
        except Exception:
            previews.append(f"  - {os.path.basename(fp)}: [unreadable]")

    file_block = "\n".join(previews) if previews else "  (no files)"
    extra = f" ({len(files_written) - MAX_FILES_SHOWN} more)" if len(files_written) > MAX_FILES_SHOWN else ""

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
            data = json.loads(json_match.group(0))
            score = max(0, min(10, int(data.get("score", 0))))
            missing = [str(x) for x in data.get("missing_features", [])][:5]
            issues = [str(x) for x in data.get("quality_issues", [])][:5]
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
    score: int,
    missing: List[str],
    issues: List[str],
    summary: str,
    static_issues: List[str],
) -> None:
    try:
        from rich.console import Console
        from rich.panel import Panel
        from rich.table import Table
        from rich import box

        console = Console()
        colour = "green" if score >= PASS_THRESHOLD else ("yellow" if score >= WARN_THRESHOLD else "red")
        verdict = "✅ PASS" if score >= PASS_THRESHOLD else ("⚠️  WARN" if score >= WARN_THRESHOLD else "❌ FAIL")

        t = Table(box=box.SIMPLE, show_header=False, padding=(0, 1))
        t.add_column(style="bold cyan", width=16)
        t.add_column()
        t.add_row("Score", f"[{colour}]{score}/10[/{colour}]")
        t.add_row("Verdict", verdict)
        t.add_row("Summary", summary[:100] if summary else "—")
        if missing:
            t.add_row("Missing", "; ".join(missing[:3]))
        if issues:
            t.add_row("Issues", "; ".join(issues[:3]))
        if static_issues:
            t.add_row("Static Scan", f"{len(static_issues)} issue(s) found")
        console.print(Panel(t, title="🔍 Self-Eval", border_style=colour))
    except Exception:
        print(f"  🔍 Self-Eval: {score}/10 — {summary}")
        if static_issues:
            print(f"  ⚠️  Static issues: {len(static_issues)}")


def _issue_signature(issues: List[str]) -> str:
    if not issues:
        return ""
    data = "\n".join(sorted(issues))
    return hashlib.sha1(data.encode("utf-8", errors="ignore")).hexdigest()


def _merge_review_notes(existing_review: str, action_items: List[str]) -> str:
    existing_review = str(existing_review or "")
    if not action_items:
        return existing_review

    existing_lines = {line.strip() for line in existing_review.splitlines() if line.strip()}
    fresh = [a for a in action_items if f"- {a}".strip() not in existing_lines]
    if not fresh:
        return existing_review

    block = "\n\nSELF-EVAL ACTION ITEMS:\n" + "\n".join(f"- {a}" for a in fresh)
    return existing_review + block


# ══════════════════════════════════════════════════════════════
# ROUTE FUNCTION
# ══════════════════════════════════════════════════════════════
def route_after_self_eval(state: Dict[str, Any]) -> str:
    files = state.get("files_written") or []
    if not files:
        # No files to validate/self-eval; go back to analyze/debug path
        return "analyze"

    score = state.get("self_eval_score", 5)
    if score >= PASS_THRESHOLD:
        return "self_eval_pass"
    return "self_eval_warn"


# ══════════════════════════════════════════════════════════════
# MAIN NODE FUNCTION
# ══════════════════════════════════════════════════════════════
def self_eval_node(state: Dict[str, Any]) -> Dict[str, Any]:
    cfg = state.get("agent_config")
    agent_name = cfg.agent_name if cfg else "self_eval"

    try:
        start_time = time.time()

        request = _resolve_original_request(state)
        files_written = list(state.get("files_written", []))
        project_path = state.get("output_dir") or state.get("project_path", "")
        framework = state.get("framework", "")
        domain = state.get("domain", "")
        backend = state.get("llm_backend", "Ollama")
        pkg_name = state.get("package_name", "my_app")
        prev_errors = list(state.get("errors", []) or [])

        _log(
            f"self_eval_node START | files={len(files_written)} "
            f"backend={backend} request_preview={request[:80]}"
        )

        if not project_path or not os.path.isdir(project_path):
            summary = "Project directory missing — skipping self-eval."
            _log("self_eval_node: invalid project_path — short-circuit")
            return {
                **state,
                "self_eval_score": 0,
                "self_eval_passed": False,
                "self_eval_notes": summary,
                "self_eval_action_items": ["[PROJECT] Project directory missing or invalid"],
                "self_eval_static_issues": ["[PROJECT] Project directory missing or invalid"],
                "errors": prev_errors + ["[PROJECT] Project directory missing or invalid"],
                "self_eval_retried": True,
                "self_eval_loop_detected": False,
                "self_eval_static_signature": "",
                "self_eval_static_repeat_count": 0,
            }

        if not files_written:
            _log("self_eval_node: no files written — short-circuit")
            return {
                **state,
                "self_eval_score": 0,
                "self_eval_passed": False,
                "self_eval_notes": "No files written — skipping self-eval.",
                "self_eval_action_items": ["Coder produced no output files."],
                "self_eval_static_issues": [],
                "self_eval_retried": True,
                "self_eval_loop_detected": False,
                "self_eval_static_signature": "",
                "self_eval_static_repeat_count": 0,
            }

        print("  🔎 Running static pre-checks...")
        static_issues, deduction, hard_fail = _run_static_checks(state, project_path, pkg_name)
        print(f"  🔎 Static: {len(static_issues)} issue(s) found — score deduction: -{deduction}")

        all_errors = list(prev_errors)
        for issue in static_issues:
            if issue not in all_errors:
                all_errors.append(issue)

        current_sig = _issue_signature(static_issues)
        prev_sig = str(state.get("self_eval_static_signature", "") or "")
        prev_repeat = int(state.get("self_eval_static_repeat_count", 0) or 0)
        repeat_count = (prev_repeat + 1) if (current_sig and current_sig == prev_sig) else (1 if current_sig else 0)

        if hard_fail:
            summary = "Hard failure: lib/main.dart or pubspec.yaml missing."
            _print_eval_result(0, [], [], summary, static_issues)
            return {
                **state,
                "self_eval_score": 0,
                "self_eval_passed": False,
                "self_eval_notes": summary,
                "self_eval_action_items": static_issues,
                "self_eval_static_issues": static_issues,
                "errors": all_errors,
                "self_eval_retried": True,
                "self_eval_loop_detected": False,
                "self_eval_static_signature": current_sig,
                "self_eval_static_repeat_count": repeat_count,
            }

        static_only_score = max(0, 10 - deduction)

        if repeat_count >= 2 and static_issues:
            summary = "Repeated static issue pattern — stop retrying and inspect planner/validation state."
            action_items = static_issues + ["[LOOP DETECTED] Same static issue set repeated"]
            _print_eval_result(min(static_only_score, 3), [], [], summary, static_issues)
            return {
                **state,
                "self_eval_score": min(static_only_score, 3),
                "self_eval_passed": False,
                "self_eval_notes": summary,
                "self_eval_action_items": action_items,
                "self_eval_static_issues": static_issues,
                "errors": all_errors + ["[SELF-EVAL LOOP] Repeated static issue signature"],
                "self_eval_retried": True,
                "self_eval_loop_detected": True,
                "self_eval_static_signature": current_sig,
                "self_eval_static_repeat_count": repeat_count,
            }

        if static_only_score < 2:
            summary = "Static checks: too many issues for LLM review."
            _print_eval_result(static_only_score, [], [], summary, static_issues)
            return {
                **state,
                "self_eval_score": static_only_score,
                "self_eval_passed": False,
                "self_eval_notes": summary,
                "self_eval_action_items": static_issues,
                "self_eval_static_issues": static_issues,
                "errors": all_errors,
                "self_eval_retried": True,
                "self_eval_loop_detected": False,
                "self_eval_static_signature": current_sig,
                "self_eval_static_repeat_count": repeat_count,
            }

        print("  🤖 Calling LLM judge...")
        prompt = _build_judge_prompt(
            request=request,
            files_written=files_written,
            project_path=project_path,
            framework=framework,
            domain=domain,
            static_issues=static_issues,
        )

        raw_response = _call_judge(prompt, backend=backend)
        llm_score, missing, issues, summary = _parse_judge_response(raw_response)

        final_score = max(0, llm_score - deduction)
        passed = final_score >= PASS_THRESHOLD
        action_items = _unique_keep_order(
            [f"[MISSING] {m}" for m in missing] +
            [f"[ISSUE] {i}" for i in issues] +
            static_issues
        )

        _print_eval_result(final_score, missing, issues, summary, static_issues)

        duration = time.time() - start_time

        try:
            from core.run_logger import NodeExperienceLogger
            NodeExperienceLogger.record(
                run_id=state.get("run_id", ""),
                node="self_eval",
                model=JUDGE_MODEL_LMSTUDIO if backend == "LM Studio" else JUDGE_MODEL_OLLAMA,
                prompt=prompt,
                response=raw_response,
                domain=domain,
                category=state.get("request_category", ""),
                persona="self_eval_judge",
                self_eval_score=final_score,
                inference_time_s=duration,
            )
        except Exception:
            pass

        _log(
            f"self_eval_node END | llm={llm_score} deduction={deduction} "
            f"final={final_score} passed={passed} duration={duration:.1f}s"
        )

        return {
            **state,
            "self_eval_score": final_score,
            "self_eval_passed": passed,
            "self_eval_notes": raw_response[:2000],
            "self_eval_action_items": action_items,
            "self_eval_static_issues": static_issues,
            "errors": all_errors,
            "review_notes": _merge_review_notes(state.get("review_notes", ""), action_items),
            "self_eval_retried": True,
            "self_eval_loop_detected": False,
            "self_eval_static_signature": current_sig,
            "self_eval_static_repeat_count": repeat_count,
        }

    finally:
        release_agent_slot(agent_name)


__all__ = [
    "self_eval_node",
    "route_after_self_eval",
    "PASS_THRESHOLD",
    "WARN_THRESHOLD",
]

def _log(msg: str) -> None:
    try:
        from core.utils import log_to_file
        log_to_file(msg)
    except Exception:
        pass
    # TEMP: debug mirror to terminal
    print(msg)