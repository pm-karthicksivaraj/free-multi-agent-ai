# ============================================================
# engines/strategy_engine/nodes/review_node.py — v2.2
#
# Changes from v2.1:
#   1. _safe_truncate() added — prevents LM Studio 400/imend crash
#   2. _collect_review_context() capped at MAX_REVIEW_CONTEXT_CHARS
#   3. _review_with_llm() prompt truncated before every LLM call
#   4. _get_review_llm() rewritten — single clean import path,
#      no duplicate imports, no dead fallback branches
#   5. _ANTIPATTERNS: relative import check added (CRITICAL)
#      — catches the #1 cause of Undefined class cascade
#   6. Static-only fast path: if LLM fails, static scan report
#      is still written and returned (no silent crash)
#   7. _collect_review_context() reads plan/contract ONLY if
#      budget remains — never unconditionally appends 2000 chars
#   8. validation_warnings fixed — was wrong index pattern
# ============================================================
from __future__ import annotations

import os
import re
import sys
import traceback
from typing import Any, Dict, List, Optional

from core.model_manager import release_agent_slot
from meta_orchestrator.persona_manager import select_department_persona
# ── Project root on sys.path ──────────────────────────────────
_NODE_DIR     = os.path.dirname(os.path.abspath(__file__))
_ENGINE_DIR   = os.path.abspath(os.path.join(_NODE_DIR, ".."))
_PROJECT_ROOT = os.path.abspath(os.path.join(_ENGINE_DIR, "..", ".."))
_META_DIR     = os.path.join(_PROJECT_ROOT, "meta_orchestrator")

for _p in (_PROJECT_ROOT, _META_DIR):
    if _p not in sys.path:
        sys.path.insert(0, _p)

# ── Central config ────────────────────────────────────────────
try:
    from core.config import get_profile_for_agent
    _CONFIG_OK = True
except ImportError:
    _CONFIG_OK = False

# ── Guarded imports ───────────────────────────────────────────
try:
    from progress_display import NodeProgress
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
    from meta_orchestrator.state import BuildState, compute_error_hash

try:
    from model_manager import switch_for_agent, eject_after_agent
    _MM_OK = True
except ImportError:
    _MM_OK = False
    def switch_for_agent(r: str) -> None: return None   # noqa
    def eject_after_agent(r: str) -> None: return None  # noqa

try:
    from memory.vector_store import load_lessons_semantic, append_lesson
    _LESSONS_OK = True
except ImportError:
    _LESSONS_OK = False

    # Fallback stubs — same signature as load_lessons_semantic
    def load_lessons_semantic(
        domain: str = "",
        request: str = "",
        top_k: int = 6,
        max_chars: int = 2000,
    ) -> str:
        return ""

    def append_lesson(**kw) -> None:
        return None


try:
    from core.file_utils import build_summaries, read_text_file
    _FILE_UTILS_OK = True
except ImportError:
    _FILE_UTILS_OK = False
    def build_summaries(p: str) -> Dict[str, Any]: return {}  # noqa
    def read_text_file(p: str, n: int = 3000) -> str: return open(p).read()[:n]  # noqa

# ── Reviewer model from config ────────────────────────────────
_DEFAULT_REVIEW_MODEL = "qwen35_9b"

if _CONFIG_OK:
    try:
        _REVIEW_MODEL_NAME = get_profile_for_agent("seniorqa").get("model", _DEFAULT_REVIEW_MODEL)
    except Exception:
        _REVIEW_MODEL_NAME = _DEFAULT_REVIEW_MODEL
else:
    _REVIEW_MODEL_NAME = _DEFAULT_REVIEW_MODEL

# ── Prompt safety ─────────────────────────────────────────────
# FIX: prevents LM Studio 400 / "imend" crash from oversized prompts
MAX_PROMPT_CHARS        = 10_000   # reviewer prompt budget
MAX_REVIEW_CONTEXT_CHARS =  5_000  # file context portion only

def _safe_truncate(text: str, limit: int = MAX_PROMPT_CHARS) -> str:
    if len(text) <= limit:
        return text
    cutoff = max(limit - 200, 0)
    return text[:cutoff] + "\n\n...[PROMPT TRUNCATED — reduce context or file count]..."

# ── LLM loader (FIX: single clean path, no duplicate imports) ─
def _get_review_llm() -> Any:
    """
    Returns LLM client for review.
    Selects model based on _REVIEW_MODEL_NAME from config.
    """
    try:
        from llm_config import qwen35_9b, qwen25_coder
        if "35" in _REVIEW_MODEL_NAME or "9b" in _REVIEW_MODEL_NAME:
            return qwen35_9b
        return qwen25_coder
    except ImportError as e:
        raise RuntimeError(f"No LLM available for review_node: {e}") from e

def _log(msg: str) -> None:
    try:
        from core.utils import log_to_file
        log_to_file(msg)
    except Exception:
        pass

# ══════════════════════════════════════════════════════════════
# STATIC ANTI-PATTERN SCANNER
# ══════════════════════════════════════════════════════════════

_ANTIPATTERNS: List[tuple[str, str, str]] = [
    # ── CRITICAL ─────────────────────────────────────────────
    ("CRITICAL", r"\beval\s*\(",                                   "eval() usage — illegal in Dart"),
    ("CRITICAL", r"expression_parser|math_expressions",            "banned math package"),
    ("CRITICAL", r"throw\s+UnimplementedError",                    "UnimplementedError — placeholder code"),
    ("CRITICAL", r"//\s*TODO|//\s*FIXME|//\s*HACK",               "TODO/FIXME left in code"),
    ("CRITICAL", r"YOUR\s+CODE\s+HERE",                            "placeholder 'YOUR CODE HERE'"),
    ("CRITICAL", r"password\s*=\s*['\"][^'\"]{4,}['\"]",          "hardcoded password string"),
    ("CRITICAL", r"apiKey\s*=\s*['\"][^'\"]{8,}['\"]",            "hardcoded API key"),
    # FIX: relative import is the #1 Undefined class crash cause
    ("CRITICAL", r"import\s+'(?!\s*package:)[./][^']+\.dart'",    "relative import — must use package: path"),

    # ── WARNING ───────────────────────────────────────────────
    ("WARNING",  r"ElevatedButton\.styleFrom\([^)]*\bprimary\s*:", "deprecated ElevatedButton primary:"),
    ("WARNING",  r"ThemeData\([^)]*accentColor",                   "deprecated accentColor"),
    ("WARNING",  r"ThemeData\([^)]*primarySwatch",                 "deprecated primarySwatch"),
    ("WARNING",  r"\bbodyText[12]\b|\bsubtitle[12]\b|\bheadline[456]\b", "deprecated TextTheme field"),
    ("WARNING",  r"Key\?\s+key\s*\)\s*:\s*super\(key:\s*key\)",   "old-style super key constructor"),
    ("WARNING",  r"Navigator\.pushNamed\s*\(",                     "Navigator.pushNamed — use GoRouter"),
    ("WARNING",  r"setState\s*\(\s*\(\)\s*\{[^}]{200,}\}",        "large setState — move to Provider"),
    ("WARNING",  r"SharedPreferences",                             "SharedPreferences — use Hive for objects"),
    ("WARNING",  r"print\s*\(",                                    "print() in production code — use logger"),

    # ── INFO ──────────────────────────────────────────────────
    ("INFO",     r"@override\s+Widget\s+build.*setState",  "setState inside build override"),
    ("INFO",     r"const\s+Text\(",                        "const Text — verify all const opportunities"),
]

def _scan_antipatterns(project: str) -> Dict[str, List[str]]:
    findings: Dict[str, List[str]] = {"CRITICAL": [], "WARNING": [], "INFO": []}
    skip_dirs = {".dart_tool", "build", ".git", "__pycache__", ".idea"}

    for root, dirs, files in os.walk(project):
        dirs[:] = [d for d in dirs if d not in skip_dirs]
        for fname in files:
            if not fname.endswith(".dart"):
                continue
            fpath = os.path.join(root, fname)
            try:
                with open(fpath, encoding="utf-8", errors="ignore") as f:
                    content = f.read()
                rel = os.path.relpath(fpath, project)
                for severity, pattern, label in _ANTIPATTERNS:
                    if label.startswith("context.mounted"):
                        continue
                    matches = re.findall(pattern, content, re.IGNORECASE)
                    if matches:
                        findings[severity].append(f"{rel}: {label} ({len(matches)}x)")
            except Exception:
                pass

    return findings

# ══════════════════════════════════════════════════════════════
# CHECKLIST COVERAGE CHECKER
# ══════════════════════════════════════════════════════════════

def _check_checklist_coverage(project: str, checklist: List[str]) -> List[str]:
    if not checklist:
        return []

    dart_content = ""
    skip_dirs = {".dart_tool", "build", ".git"}
    for root, dirs, files in os.walk(project):
        dirs[:] = [d for d in dirs if d not in skip_dirs]
        for fname in files:
            if fname.endswith(".dart"):
                try:
                    with open(os.path.join(root, fname), encoding="utf-8", errors="ignore") as f:
                        dart_content += f.read().lower() + "\n"
                except Exception:
                    pass

    uncovered: List[str] = []
    stopwords = {"with", "from", "that", "this", "have", "will", "should", "must", "user", "able"}
    for item in checklist:
        keywords = [
            w.lower() for w in re.findall(r"\b\w+\b", item)
            if len(w) > 4 and w.lower() not in stopwords
        ]
        if not keywords:
            continue
        hits = sum(1 for kw in keywords if kw in dart_content)
        if hits < max(1, len(keywords) // 2):
            uncovered.append(item)

    return uncovered

# ══════════════════════════════════════════════════════════════
# CONTEXT COLLECTOR  (FIX: total budget capped)
# ══════════════════════════════════════════════════════════════

def _collect_review_context(state: BuildState, project: str) -> str:
    """
    Read key project files for LLM review.
    FIX v2.2: total output capped at MAX_REVIEW_CONTEXT_CHARS —
    prevents prompt overflow when project has many large files.
    plan/contract appended only if budget remains.
    """
    key_files = [
        "lib/main.dart",
        "lib/app.dart",
        "lib/core/router.dart",
        "lib/core/theme.dart",
        "pubspec.yaml",
    ]

    summary = state.get("files_summary") or {}
    written = state.get("files_written") or []
    extra   = list(summary.keys())[:6] + written[:6]
    for fp in extra:
        rel = os.path.relpath(fp, project) if os.path.isabs(fp) else fp
        if rel not in key_files:
            key_files.append(rel)

    chunks: List[str] = []
    total_chars = 0

    for rel in key_files[:10]:
        if total_chars >= MAX_REVIEW_CONTEXT_CHARS:
            chunks.append("...[context budget reached — remaining files omitted]...")
            break
        full = os.path.join(project, rel)
        if not os.path.exists(full):
            continue
        try:
            remaining = MAX_REVIEW_CONTEXT_CHARS - total_chars
            per_file  = min(2000, remaining)
            content   = (
                read_text_file(full, per_file) if _FILE_UTILS_OK
                else open(full, encoding="utf-8").read()[:per_file]
            )
            chunk = f"=== {rel} ===\n{content}\n=== END ==="
            chunks.append(chunk)
            total_chars += len(chunk)
        except Exception:
            pass

    # Only append plan/contract if budget still available
    plan     = (state.get("plan", "")         or "")[:500]
    contract = (state.get("api_contract", "") or "")[:500]
    if plan and total_chars < MAX_REVIEW_CONTEXT_CHARS:
        chunks.append(f"=== ARCHITECTURE PLAN ===\n{plan}\n=== END ===")
    if contract and total_chars < MAX_REVIEW_CONTEXT_CHARS:
        chunks.append(f"=== API CONTRACT ===\n{contract}\n=== END ===")

    return "\n\n".join(chunks) if chunks else "(no files available for review)"

# ══════════════════════════════════════════════════════════════
# LLM REVIEWER
# ══════════════════════════════════════════════════════════════

_REVIEW_RULES = """
FLUTTER 3.x REVIEW CHECKLIST:
  IMPORTS   : package: imports only — no relative imports crossing lib/
  THEME     : ColorScheme only — no accentColor, primarySwatch
  BUTTONS   : ElevatedButton.styleFrom(backgroundColor:, foregroundColor:)
  TEXTTHEME : bodyMedium/titleMedium/labelLarge — no bodyText1/bodyText2
  KEYS      : const MyWidget({super.key}) — no old Key? key : super(key:key)
  HIVE      : @HiveType/@HiveField on every model, part '*.g.dart' present
  PROVIDER  : MultiProvider at root, ChangeNotifier per domain
  ROUTER    : GoRouter in lib/core/router.dart, no Navigator.pushNamed
  L10N      : All strings in ARB, no hardcoded user-visible strings
  NULL SAFE : Explicit types always, no dynamic where avoidable
  EVAL      : ZERO eval(), ZERO expression_parser — native arithmetic only
  BUILD     : pubspec.yaml: generate: true, intl: any, hive_generator in dev_deps
"""

def _review_with_llm(
    llm:            Any,
    state:          BuildState,
    project:        str,
    analyze_output: str,
    findings:       Dict[str, List[str]],
    uncovered_frs:  List[str],
) -> Dict[str, Any]:
    framework     = state.get("framework", "Flutter")
    pkg_name      = state.get("package_name", "app")
    request       = (state.get("request", "") or "")[:400]
    context       = _collect_review_context(state, project)  # already capped

    critical_str  = "\n".join(findings["CRITICAL"][:10]) or "None"
    warning_str   = "\n".join(findings["WARNING"][:10])  or "None"
    uncovered_str = "\n".join(f"- {fr}" for fr in uncovered_frs[:10]) or "None"

    raw_prompt = (
        f"You are a senior {framework} code reviewer with 10 years of production experience.\n"
        "Review this project for production readiness. Be strict but fair.\n\n"
        "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━\n"
        f"PROJECT: {pkg_name}\n"
        f"REQUEST: {request}\n"
        "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━\n\n"
        f"{_REVIEW_RULES}\n\n"
        "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━\n"
        "STATIC SCAN RESULTS:\n"
        "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━\n"
        f"CRITICAL FINDINGS:\n{critical_str}\n\n"
        f"WARNINGS:\n{warning_str}\n\n"
        "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━\n"
        "FLUTTER ANALYZE OUTPUT:\n"
        "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━\n"
        f"{analyze_output[:1000] or '(not available)'}\n\n"
        "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━\n"
        "UNCOVERED FRs:\n"
        "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━\n"
        f"{uncovered_str}\n\n"
        "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━\n"
        "PROJECT FILES:\n"
        "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━\n"
        f"{context}\n\n"
        "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━\n"
        "OUTPUT FORMAT — respond with EXACTLY this structure:\n"
        "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━\n\n"
        "## REVIEW REPORT\n\n"
        "### Quality Score\n[integer 0–10]\n\n"
        "### Passed\n[true / false]\n\n"
        "### Architecture Review\n[2–3 sentences]\n\n"
        "### Code Quality\n[2–3 sentences]\n\n"
        "### Critical Issues\n[Bullet list]\n\n"
        "### Warnings\n[Bullet list]\n\n"
        "### Missing Features\n[Bullet list]\n\n"
        "### Action Items\n[Numbered list for debugger]\n\n"
        "### Recommendation\n[One sentence: SHIP / DEBUG / REDESIGN]\n\n"
        "PASS CRITERIA: score >= 7 AND zero CRITICAL findings AND analyze shows ZERO errors\n"
    )

    # FIX: truncate before sending — prevents 400/imend crash
    prompt = _safe_truncate(raw_prompt)
    result = llm.call(prompt)
    raw    = getattr(result, "content", str(result)) or ""

    def _grab(marker: str, next_marker: Optional[str]) -> str:
        i = raw.find(marker)
        if i == -1:
            i = raw.lower().find(marker.lower())
        if i == -1:
            return ""
        i += len(marker)
        if next_marker:
            j = raw.find(next_marker, i)
            if j == -1:
                j = raw.lower().find(next_marker.lower(), i)
            return raw[i:j].strip() if j != -1 else raw[i:].strip()
        return raw[i:].strip()

    score_str   = _grab("### Quality Score",      "### Passed")
    passed_str  = _grab("### Passed",             "### Architecture Review")
    notes       = _grab("### Architecture Review","### Code Quality")
    actions_str = _grab("### Action Items",       "### Recommendation")

    score_match   = re.search(r"\b(\d{1,2})\b", score_str)
    quality_score = int(score_match.group(1)) if score_match else 0
    quality_score = max(0, min(10, quality_score))
    passed        = "true" in passed_str.lower()

    action_items: List[str] = []
    for line in actions_str.splitlines():
        s = line.strip()
        m = re.match(r"^\d+\.\s+(.+)$", s) or re.match(r"^[-*•]\s+(.+)$", s)
        if m:
            action_items.append(m.group(1).strip())

    return {
        "quality_score": quality_score,
        "passed":        passed,
        "notes":         notes or raw[:500],
        "action_items":  action_items,
        "raw_report":    raw,
    }

# ══════════════════════════════════════════════════════════════
# STATIC-ONLY REPORT (fast path when LLM unavailable)
# FIX: LLM crash no longer loses the static scan results
# ══════════════════════════════════════════════════════════════

def _static_only_report(
    pkg_name:      str,
    findings:      Dict[str, List[str]],
    uncovered_frs: List[str],
    analyze_output: str,
    reason:        str,
) -> Dict[str, Any]:
    """Returns a minimal review result using only static scan data."""
    n_crit = len(findings["CRITICAL"])
    passed = (n_crit == 0 and len(uncovered_frs) == 0
              and ("0 errors" in analyze_output.lower() or not analyze_output))

    action_items = list(findings["CRITICAL"][:10]) + [
        f"[UNCOVERED FR] {fr}" for fr in uncovered_frs
    ]

    report = (
        f"# Static-Only Review Report — {pkg_name}\n\n"
        f"**LLM review skipped**: {reason}\n\n"
        f"**CRITICAL findings**: {n_crit}\n"
        + "\n".join(f"  - {f}" for f in findings["CRITICAL"])
        + f"\n\n**Uncovered FRs**: {len(uncovered_frs)}\n"
        + "\n".join(f"  - {fr}" for fr in uncovered_frs)
    )

    return {
        "quality_score": 0 if n_crit > 0 else 5,
        "passed":        passed,
        "notes":         f"Static scan only — LLM skipped: {reason}",
        "action_items":  action_items,
        "raw_report":    report,
    }

# ══════════════════════════════════════════════════════════════
# REPORT BUILDER
# ══════════════════════════════════════════════════════════════

def _build_report(
    pkg_name:       str,
    quality_score:  int,
    passed:         bool,
    findings:       Dict[str, List[str]],
    uncovered_frs:  List[str],
    analyze_output: str,
    llm_report:     str,
    action_items:   List[str],
) -> str:
    status         = "✅ PASSED" if passed else "❌ NOT PASSED"
    critical_lines = "\n".join(f"  - {f}" for f in findings["CRITICAL"]) or "  None"
    warning_lines  = "\n".join(f"  - {f}" for f in findings["WARNING"][:10]) or "  None"
    fr_lines       = "\n".join(f"  - {fr}" for fr in uncovered_frs) or "  None"
    action_lines   = "\n".join(f"  {i+1}. {a}" for i, a in enumerate(action_items)) or "  None"

    return (
        f"# Code Review Report — {pkg_name}\n\n"
        f"**Status**: {status}\n"
        f"**Quality Score**: {quality_score}/10\n\n"
        "---\n\n"
        "## Static Scan\n\n"
        f"**CRITICAL** ({len(findings['CRITICAL'])}):\n{critical_lines}\n\n"
        f"**WARNINGS** ({len(findings['WARNING'])}):\n{warning_lines}\n\n"
        "## Uncovered FRs\n\n"
        f"{fr_lines}\n\n"
        "## Flutter Analyze\n\n"
        f"```\n{analyze_output[:800] or '(not available)'}\n```\n\n"
        "## LLM Review\n\n"
        f"{llm_report}\n\n"
        "## Action Items for Debugger\n\n"
        f"{action_lines}\n"
    )

# ══════════════════════════════════════════════════════════════
# MAIN NODE
# ══════════════════════════════════════════════════════════════

def review_node(state: BuildState) -> Dict[str, Any]:
    from core.model_manager import release_agent_slot
    cfg        = state.get("agent_config")
    agent_name = cfg.agent_name if cfg else "reviewer"

    try:
        """
        LangGraph node: full production-readiness review.

        Pipeline:
        1. Static anti-pattern scan — fast, no LLM
        2. Checklist coverage check
        3. LLM architectural review — with prompt truncation guard
            FIX: if LLM crashes, falls back to static-only report
        4. Quality gate: score >= 7 AND CRITICAL == 0 AND analyze clean
        5. RL bandit reward update
        6. Write _review_report.md
        """
        persona = select_department_persona(state, department="applications_engineering")

        if _MM_OK:
            switch_for_agent("reviewer")

        prog = NodeProgress("review", persona.role_id or _REVIEW_MODEL_NAME)
        prog.start()

        project   = state.get("output_dir") or state.get("project_path", "")
        iteration = int(state.get("iteration", 0))

        pkg_name = state.get("package_name", "")
        if not pkg_name:
            try:
                from core.utils import sanitize_package_name
                pkg_name = sanitize_package_name(state.get("request", "my_app"))
            except Exception:
                pkg_name = "my_app"

        analyze_output = state.get("analyze_output", "") or ""
        checklist      = state.get("checklist", []) or []
        prev_errors    = state.get("errors", []) or []
        curr_hash      = state.get("error_hash", "")

        _log(
            f"review_node START | iter={iteration} pkg={pkg_name} "
            f"checklist={len(checklist)} prev_errors={len(prev_errors)}"
        )

        try:
            # ── Step 1: Static scan (always runs — no LLM needed) ─
            print("  🔍 Running static anti-pattern scan...")
            findings = _scan_antipatterns(project)
            n_crit   = len(findings["CRITICAL"])
            n_warn   = len(findings["WARNING"])
            print(f"  🔍 CRITICAL: {n_crit}  WARNINGS: {n_warn}")

            # ── Step 2: Checklist coverage ────────────────────────
            print(f"  🔍 Checking FR coverage ({len(checklist)} items)...")
            uncovered_frs = _check_checklist_coverage(project, checklist)
            print(f"  🔍 Uncovered FRs: {len(uncovered_frs)}")

            # ── Step 3: LLM review — with static fallback ─────────
            # FIX: if LLM crashes, static report is still written
            print("  🤖 Running LLM architectural review...")
            try:
                llm = _get_review_llm()
                review_result = _review_with_llm(
                    llm, state, project, analyze_output, findings, uncovered_frs
                )
            except Exception as llm_err:
                _log(f"review_node: LLM failed — using static-only report: {llm_err}")
                print(f"  ⚠️  LLM review failed ({llm_err}) — using static scan only")
                review_result = _static_only_report(
                    pkg_name, findings, uncovered_frs,
                    analyze_output, str(llm_err),
                )

            quality_score = review_result["quality_score"]
            llm_passed    = review_result["passed"]
            notes         = review_result["notes"]
            action_items  = review_result["action_items"]
            llm_report    = review_result["raw_report"]

            print(f"  🤖 LLM score: {quality_score}/10  passed: {llm_passed}")

            # ── Step 4: Quality gate ──────────────────────────────
            analyze_clean = (
                "0 errors" in analyze_output.lower()
                or "no issues found" in analyze_output.lower()
                or not analyze_output
            )
            passed = (
                quality_score >= 7
                and n_crit == 0
                and analyze_clean
                and len(uncovered_frs) == 0
            )

            # ── Step 5: RL bandit reward update ───────────────────
            try:
                from core.bandit import bandit as _bandit
                _self_eval  = float(state.get("self_eval_score") or 5)
                _composite  = (
                    0.7 * (_self_eval    / 10.0) +
                    0.3 * (quality_score / 10.0)
                )
                _arm    = state.get("bandit_arm") or state.get("selected_coder", "")
                _domain = state.get("domain",           "general")
                _cat    = state.get("request_category", "general")
                if _arm:
                    _bandit.update(_domain, _cat, _arm, _composite)
                    print(
                        f"  📈 Bandit update: arm={_arm} reward={_composite:.3f} "
                        f"(self_eval={_self_eval:.1f} quality={quality_score})"
                    )
            except Exception:
                pass

            # ── NodeExperienceLogger ──────────────────────────────
            try:
                from core.run_logger import NodeExperienceLogger
                NodeExperienceLogger.record(
                    run_id           = state.get("run_id", ""),
                    node             = "review",
                    model            = state.get("selected_model", _REVIEW_MODEL_NAME),
                    prompt           = "",
                    response         = notes[:300],
                    domain           = state.get("domain", ""),
                    category         = state.get("request_category", ""),
                    persona          = "reviewer",
                    self_eval_score  = quality_score,
                    reviewer_score   = quality_score,
                    inference_time_s = 0.0,
                )
            except Exception:
                pass

            # ── Build error list for debug_node ───────────────────
            new_errors: List[str] = []
            new_errors.extend(findings["CRITICAL"])
            new_errors.extend(f"[WARNING] {w}" for w in findings["WARNING"][:5])
            new_errors.extend(f"[UNCOVERED FR] {fr}" for fr in uncovered_frs)
            new_errors.extend(action_items)
            for e in prev_errors:
                if e not in new_errors:
                    new_errors.append(e)

            new_hash = compute_error_hash(new_errors)

            # ── Write review report ───────────────────────────────
            report = _build_report(
                pkg_name, quality_score, passed,
                findings, uncovered_frs, analyze_output,
                llm_report, action_items,
            )
            try:
                with open(os.path.join(project, f"_review_report_{iteration}.md"), "w", encoding="utf-8") as f:
                    f.write(report)
                with open(os.path.join(project, "_review_report.md"), "w", encoding="utf-8") as f:
                    f.write(report)
            except Exception:
                pass

            if _LESSONS_OK and passed:
                try:
                    append_lesson(
                        errors=prev_errors,
                        fixed_files=state.get("files_written", []),
                        iteration=iteration,
                        project=project,
                    )
                except Exception:
                    pass

            if passed:
                prog.stop(f"✅ Review PASSED — score {quality_score}/10", "green")
            elif quality_score >= 5:
                prog.stop(
                    f"⚠️  Review WARNINGS — score {quality_score}/10  "
                    f"CRITICAL={n_crit}  uncovered={len(uncovered_frs)}", "yellow",
                )
            else:
                prog.stop(
                    f"❌ Review FAILED — score {quality_score}/10  "
                    f"CRITICAL={n_crit}  uncovered={len(uncovered_frs)}", "red",
                )

            _log(
                f"review_node END | passed={passed} score={quality_score} "
                f"critical={n_crit} uncovered={len(uncovered_frs)} "
                f"action_items={len(action_items)}"
            )

            summaries    = build_summaries(project) if _FILE_UTILS_OK else {}
            build_status = (
                "success"          if passed
                else "review_warnings" if quality_score >= 5
                else "review_failed"
            )

            return {
                "review_output":       report[:4000],
                "quality_score":       quality_score,
                "review_notes":        notes,
                "action_items":        action_items,
                "files_written":       state.get("files_written", []),
                "files_summary":       summaries,
                "errors":              new_errors,
                # FIX: was wrong index pattern — just slice the list directly
                "validation_warnings": findings["CRITICAL"][:5],
                "analyze_output":      analyze_output,
                "error_hash":          new_hash,
                "prev_error_hash":     curr_hash,
                "done":                passed,
                "iteration":           iteration,
                "build_status":        build_status,
                "framework_used":      f"LangGraph/reviewer-{_REVIEW_MODEL_NAME} (iter {iteration})",
                "package_name":        pkg_name,
                "current_agent":       persona.role_id,
                "current_department":  persona.department,
            }

        except Exception as e:
            tb = traceback.format_exc()
            prog.stop(f"❌ Review node failed: {str(e)[:80]}", "red")
            _log(f"review_node EXCEPTION:\n{tb}")

            return {
                "review_output":       f"review_node exception: {e}",
                "quality_score":       0,
                "review_notes":        str(e),
                "action_items":        [str(e)],
                "files_written":       state.get("files_written", []),
                "files_summary":       state.get("files_summary", {}),
                "errors":              prev_errors + [str(e)],
                "validation_warnings": [str(e)],
                "analyze_output":      analyze_output,
                "error_hash":          compute_error_hash([str(e)]),
                "prev_error_hash":     curr_hash,
                "done":                False,
                "iteration":           iteration,
                "build_status":        "review_error",
                "framework_used":      state.get("framework_used", ""),
                "package_name":        pkg_name if "pkg_name" in dir() else "",
                "current_agent":       persona.role_id,
                "current_department":  persona.department,
            }

        finally:
            if _MM_OK:
                eject_after_agent("reviewer")
     
    finally:
        release_agent_slot(agent_name)
