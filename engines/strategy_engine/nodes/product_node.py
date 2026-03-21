# ============================================================
# engines/strategy_engine/nodes/product_node.py — v2 "TURBO"
# Changes from v1:
# 1.  sys.path fixed — PROJECT ROOT (3 levels up), not '..'
# 2.  state import fixed — meta_orchestrator.state with correct fallback
#     FIX: v1 "from state import" — wrong module path
# 3.  llm_config import made lazy — avoids crash if model not loaded
#     FIX: v1 "from llm_config import qwen3_8b" at module load → crash
# 4.  switch_for_agent("planner") no longer takes mode= arg
#     FIX: TypeError — switch_for_agent() takes 1 positional argument
# 5.  lessons_manager import guarded with ImportError fallback
#     FIX: v1 had no guard — crash if core.lessons_manager missing
# 6.  raise on exception replaced with return dict
#     FIX: v1 re-raise crashed entire LangGraph graph run
# 7.  return dict standardised — all LangGraph state keys present
#     FIX: v1 returned only prd + request → KeyError in reducer
# 8.  Prompt rebuilt — profile-aware: framework, language, complexity,
#     platform, target_audience, package_name
# 9.  PRD now covers 10 sections (was 8) — adds:
#     §9 Acceptance Tests and §10 Marketing Hooks
#     §10 feeds marketing_node directly
# 10. _extract_fr_list() — extracts functional requirements as list
#     → used by coder_node quality gate + planner_node context
# 11. _extract_done_criteria() — extracts "Done When" as list
#     → used by analyze_node to verify build is complete
# 12. _extract_tech_constraints() — injects constraints into planner
# 13. _write_file() helper with safe makedirs + error logging
# 14. PRD written as _product_prd.md (iteration-stamped)
# 15. enriched_request capped at 4000 chars — avoids LLM context blow-up
# 16. log_to_file() at entry and exit
# 17. compute_error_hash imported for standardised return dict
# 18. eject_after_agent("planner") preserved in finally — frees 4.6 GB
# ============================================================
from __future__ import annotations

import os
import re
import sys
import traceback

from core.model_manager import release_agent_slot

# ── Project root on sys.path ──────────────────────────────────
# This file: engines/strategy_engine/nodes/product_node.py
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
    class NodeProgress:
        def __init__(self, *a, **kw): pass
        def start(self): pass
        def stop(self, label: str = "") -> None: pass
        def set_active(self, node: str) -> None: pass
        def __enter__(self): return self
        def __exit__(self, exc_type, exc_val, exc_tb) -> bool: return False

        def __init__(self, *a): pass
        def start(self): pass
        def stop(self, *a): pass

# FIX: v1 "from state import" — wrong path
try:
    from meta_orchestrator.state import BuildState, compute_error_hash
except ImportError:
    from meta_orchestrator.state import BuildState, compute_error_hash   # runtime fallback

try:
    from model_manager import switch_for_agent, eject_after_agent
    _MM_OK = True
except ImportError:
    _MM_OK = False
    def switch_for_agent(r): pass   # noqa
    def eject_after_agent(r): pass  # noqa

# FIX: v1 had no ImportError guard
try:
    from memory.vector_store import load_lessons_semantic as load_lessons
    _LESSONS_OK = True
except ImportError:
    try:
        from memory.vector_store import load_lessons_semantic  # flat-file fallback
        _LESSONS_OK = True
    except ImportError:
        _LESSONS_OK = False
        def load_lessons(
            domain: str = "",
            request: str = "",
            top_k: int = 6,
            max_chars: int = 2000,
        ) -> str:
            return ""


# Lazy LLM import — avoids crash if model not loaded at startup
def _get_product_llm():
    try:
        from llm_config import qwen3_8b
        return qwen3_8b
    except ImportError:
        try:
            from llm_config import qwen25_coder
            return qwen25_coder
        except ImportError as e:
            raise RuntimeError(f"No LLM available for product_node: {e}") from e


def _log(msg: str) -> None:
    try:
        from core.utils import log_to_file
        log_to_file(msg)
    except Exception:
        pass


# ── File writer helper ────────────────────────────────────────

def _write_file(path: str, content: str) -> bool:
    """Write content to path safely. Returns True on success."""
    try:
        os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            f.write(content)
        return True
    except Exception as e:
        _log(f"product_node write FAILED: {path} — {e}")
        return False


# ══════════════════════════════════════════════════════════════
# PRD SECTION EXTRACTORS
# ══════════════════════════════════════════════════════════════

def _extract_section(
    text:         str,
    start_marker: str,
    end_marker:   str | None,
) -> str:
    """Extract text between start_marker and end_marker (case-insensitive)."""
    idx = text.find(start_marker)
    if idx == -1:
        idx = text.lower().find(start_marker.lower())
    if idx == -1:
        return ""
    idx += len(start_marker)
    if end_marker:
        end_idx = text.find(end_marker, idx)
        if end_idx == -1:
            end_idx = text.lower().find(end_marker.lower(), idx)
        return text[idx:end_idx].strip() if end_idx != -1 else text[idx:].strip()
    return text[idx:].strip()


def _extract_fr_list(prd: str) -> list[str]:
    """
    Extract Functional Requirements as a list.
    Consumed by: coder_node quality gate, planner_node context.
    """
    section = _extract_section(prd, "### 4. Functional Requirements", "### 5.")
    if not section:
        section = _extract_section(prd, "functional requirements", "### 5.")
    if not section:
        return []

    items: list[str] = []
    for line in section.splitlines():
        s = line.strip()
        m = re.match(r"^\d+\.\s+(FR-\d+:\s+)?(.+)$", s)
        if m:
            item = m.group(2).strip()
            if len(item) > 5:
                items.append(item)
    return items[:20]


def _extract_done_criteria(prd: str) -> list[str]:
    """
    Extract "Done When" criteria as a list.
    Consumed by: analyze_node to verify build completion.
    """
    section = _extract_section(prd, "### 8. Done When", "### 9.")
    if not section:
        section = _extract_section(prd, "done when", "### 9.")
    if not section:
        return ["All key tests pass", "All functional requirements implemented"]

    criteria: list[str] = []
    for line in section.splitlines():
        s = line.strip()
        m = re.match(r"^[-*•]\s+(.+)$", s) or re.match(r"^\d+\.\s+(.+)$", s)
        if m:
            item = m.group(1).strip()
            if len(item) > 5:
                criteria.append(item)
    return criteria if criteria else ["All key tests pass", "All functional requirements implemented"]


def _extract_tech_constraints(prd: str) -> list[str]:
    """
    Extract Technical Constraints as a list.
    Consumed by: planner_node context injection.
    """
    section = _extract_section(prd, "### 6. Technical Constraints", "### 7.")
    if not section:
        section = _extract_section(prd, "technical constraints", "### 7.")
    if not section:
        return []

    constraints: list[str] = []
    for line in section.splitlines():
        s = line.strip()
        m = re.match(r"^[-*•]\s+(.+)$", s)
        if m:
            item = m.group(1).strip()
            if len(item) > 5:
                constraints.append(item)
    return constraints[:10]


def _extract_marketing_hooks(prd: str) -> list[str]:
    """
    Extract Marketing Hooks as a list.
    Consumed by: marketing_node content generation.
    """
    section = _extract_section(prd, "### 10. Marketing Hooks", None)
    if not section:
        section = _extract_section(prd, "marketing hooks", None)
    if not section:
        return []

    hooks: list[str] = []
    for line in section.splitlines():
        s = line.strip()
        m = re.match(r"^[-*•]\s+(.+)$", s) or re.match(r"^\d+\.\s+(.+)$", s)
        if m:
            item = m.group(1).strip()
            if len(item) > 5:
                hooks.append(item)
    return hooks[:10]


# ══════════════════════════════════════════════════════════════
# PRD VALIDATOR
# ══════════════════════════════════════════════════════════════

_REQUIRED_PRD_SECTIONS = [
    "problem statement",
    "functional requirements",
    "technical constraints",
    "done when",
]

def _validate_prd(prd: str) -> list[str]:
    """Check PRD has minimum required sections. Returns warning list."""
    warnings: list[str] = []
    low = prd.lower()
    for section in _REQUIRED_PRD_SECTIONS:
        if section not in low:
            warnings.append(f"PRD missing section: '{section}'")
    if len(prd) < 300:
        warnings.append(f"PRD suspiciously short ({len(prd)} chars) — may be incomplete")
    return warnings

from meta_orchestrator.persona_manager import select_department_persona
# ══════════════════════════════════════════════════════════════
# MAIN NODE
# ══════════════════════════════════════════════════════════════

def product_node(state: BuildState) -> dict:
    from core.model_manager import release_agent_slot
    cfg        = state.get("agent_config")
    agent_name = cfg.agent_name if cfg else "product_manager"

    try:
        persona = select_department_persona(state, department="product_development")
        switch_for_agent("planner")

        prog = NodeProgress("product", persona.role_id or "qwen3_8b")
        prog.start()

        project    = state.get("output_dir") or state.get("project_path", "")
        iteration  = int(state.get("iteration", 0))
        framework  = state.get("framework", "Generic") or "Generic"
        language   = state.get("language", "Language") or "Language"
        request    = (state.get("request", "") or "")
        complexity = state.get("complexity", "simple") or "simple"

        pkg_name = state.get("package_name", "")
        if not pkg_name:
            try:
                from core.utils import sanitize_package_name
                pkg_name = sanitize_package_name(request)
            except Exception:
                pkg_name = "my_app"

        target_audience = state.get("target_audience", "general users") or "general users"
        platform        = state.get("platform", "generic") or "generic"

        _log(
            f"product_node START | iter={iteration} pkg={pkg_name} "
            f"framework={framework} complexity={complexity}"
        )

        try:
            llm     = _get_product_llm()
            lessons = load_lessons(
                domain=state.get("domain") or state.get("project_type", ""),
                request=request,
                top_k=6,
                max_chars=1200,
            ) if _LESSONS_OK else ""

            # framework-specific bits for section 6 and 8
            fw_lower = framework.lower()
            is_flutter = "flutter" in fw_lower

            if is_flutter:
                tech_constraints_block = (
                    "### 6. Technical Constraints\n"
                    f"- Framework: {framework} 3.x / {language} 3.x\n"
                    "- State management: Provider (ChangeNotifier)\n"
                    "- Local storage: Hive\n"
                    "- Navigation: GoRouter\n"
                    "- Localisation: flutter_localizations + ARB\n"
                    "- No eval(), no expression_parser\n"
                    "- [Any additional constraints from the request]\n\n"
                )
                done_when_block = (
                    "### 8. Done When\n"
                    "- ZERO flutter analyze errors\n"
                    "- All FRs implemented and testable\n"
                    "- test/widget_test.dart compiles and passes\n"
                    "- flutter pub run build_runner build exits cleanly\n"
                    "- flutter gen-l10n exits cleanly\n"
                    "- [Any feature-specific done criteria]\n\n"
                )
            else:
                tech_constraints_block = (
                    "### 6. Technical Constraints\n"
                    f"- Primary stack: {framework} / {language}\n"
                    "- Key libraries / frameworks (specify if known)\n"
                    "- Data storage: [database / storage layer]\n"
                    "- Integration points: [APIs, third-party services]\n"
                    "- Security: No use of unsafe eval-style APIs\n"
                    "- Performance: [latency / throughput / resource limits]\n"
                    "- [Any additional constraints from the request]\n\n"
                )
                done_when_block = (
                    "### 8. Done When\n"
                    "- All critical and high-severity defects resolved\n"
                    "- All functional requirements implemented and testable\n"
                    "- Automated tests (unit + integration) pass in CI\n"
                    "- Linting / static analysis passes with no blocking issues\n"
                    "- [Any feature- or domain-specific done criteria]\n\n"
                )

            prompt = (
                "You are a senior Product Manager at a lean startup.\n"
                "Convert the raw user request below into a clean, structured PRD.\n"
                "Your output is consumed directly by an AI architect and code generation pipeline.\n"
                "Be precise, concrete, and free of ambiguity.\n\n"
                "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━\n"
                "PROJECT CONTEXT\n"
                "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━\n"
                f"Package name    : {pkg_name}\n"
                f"Framework       : {framework}\n"
                f"Language        : {language}\n"
                f"Platform        : {platform}\n"
                f"Target audience : {target_audience}\n"
                f"Complexity      : {complexity}\n\n"
                "RAW REQUEST:\n"
                f"{request}\n\n"
                "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━\n"
                "KNOWN FAILURE PATTERNS — catch ambiguity early:\n"
                "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━\n"
                f"{lessons}\n\n"
                "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━\n"
                "OUTPUT FORMAT — use EXACTLY this structure:\n"
                "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━\n\n"
                "## PRODUCT REQUIREMENTS DOCUMENT\n\n"
                "### 1. Problem Statement\n"
                "[1–2 sentences: what problem, for whom, why it matters now]\n\n"
                "### 2. Goals\n"
                "- [Measurable goal 1]\n"
                "- [Measurable goal 2]\n"
                "- [Measurable goal 3]\n\n"
                "### 3. Non-Goals (out of scope for v1)\n"
                "- [Explicit exclusion 1]\n"
                "- [Explicit exclusion 2]\n\n"
                "### 4. Functional Requirements\n"
                "1. FR-01: [concrete, testable requirement]\n"
                "2. FR-02: [concrete, testable requirement]\n"
                "3. FR-03: [concrete, testable requirement]\n"
                "[list every feature the coder must implement]\n\n"
                "### 5. UI/UX Requirements\n"
                "- [Layout decisions: screens, navigation pattern]\n"
                "- [Visual: colours, typography, spacing]\n"
                "- [Responsiveness: mobile-first, orientation]\n"
                "- [Accessibility: text scale, contrast]\n\n"
                + tech_constraints_block +
                "### 7. Edge Cases (must handle)\n"
                "- [Edge case 1 — with specific behaviour expected]\n"
                "- [Edge case 2 — with specific behaviour expected]\n"
                "- [Edge case 3 — with specific behaviour expected]\n\n"
                + done_when_block +
                "### 9. Acceptance Tests\n"
                "[For each major FR, one testable scenario:]\n"
                "- GIVEN [state] WHEN [action] THEN [expected result]\n"
                "- GIVEN [state] WHEN [action] THEN [expected result]\n\n"
                "### 10. Marketing Hooks\n"
                "[5 one-line value propositions for marketing_node:]\n"
                "- [Hook 1 — strongest user benefit]\n"
                "- [Hook 2 — key differentiator]\n"
                "- [Hook 3 — use case]\n"
                "- [Hook 4 — time/effort saved]\n"
                "- [Hook 5 — emotional benefit]\n\n"
                "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━\n"
                "RULES:\n"
                "  - Max 700 words total\n"
                "  - Every section complete — no [placeholder] left\n"
                "  - FRs must be concrete and testable — no vague verbs\n"
                "  - Edge cases must have explicit expected behaviour\n"
                "  - Marketing Hooks must be product-specific — no generic phrases\n"
            )

            result = llm.call(prompt)
            prd    = getattr(result, "content", str(result)) or ""

            print(f"  📄 PRD output: {len(prd):,} chars")
            _log(f"product_node LLM output: {len(prd)} chars")

            warnings = _validate_prd(prd)
            for w in warnings:
                print(f"  ⚠️  {w}")

            functional_reqs  = _extract_fr_list(prd)
            done_criteria    = _extract_done_criteria(prd)
            tech_constraints = _extract_tech_constraints(prd)
            marketing_hooks  = _extract_marketing_hooks(prd)
            checklist        = functional_reqs

            print(f"  📄 FRs extracted      : {len(functional_reqs)}")
            print(f"  📄 Done criteria      : {len(done_criteria)}")
            print(f"  📄 Tech constraints   : {len(tech_constraints)}")
            print(f"  📄 Marketing hooks    : {len(marketing_hooks)}")

            prd_path = os.path.join(project, f"_product_prd_{iteration}.md")
            _write_file(prd_path, prd)
            _write_file(os.path.join(project, "_product_prd.md"), prd)

            enriched_request = (
                request
                + "\n\n--- PRODUCT REQUIREMENTS ---\n"
                + prd
            )[:4000]

            prog.stop("✅ PRD ready", "green")

            _log(
                f"product_node END | frs={len(functional_reqs)} "
                f"done={len(done_criteria)} hooks={len(marketing_hooks)} "
                f"warnings={len(warnings)}"
            )

            return {
                "prd":               prd.strip(),
                "request":           enriched_request,
                "functional_reqs":   functional_reqs,
                "done_criteria":     done_criteria,
                "tech_constraints":  tech_constraints,
                "marketing_hooks":   marketing_hooks,
                "checklist":         checklist,
                "package_name":      pkg_name,
                "errors":              warnings,
                "validation_warnings": warnings,
                "analyze_output":      "",
                "error_hash":          compute_error_hash(warnings),
                "prev_error_hash":     state.get("error_hash", ""),
                "done":                False,
                "iteration":           iteration,
                "build_status":        "prd_ready" if not warnings else "prd_warnings",
                "framework_used":      f"LangGraph/product-qwen3 (iter {iteration})",
                "current_agent":       persona.role_id,
                "current_department":  persona.department,
            }

        except Exception as e:
            tb = traceback.format_exc()
            prog.stop(f"❌ Product node failed: {str(e)[:80]}", "red")
            _log(f"product_node EXCEPTION:\n{tb}")

            return {
                "prd":               f"product_node exception: {e}",
                "request":           request,
                "functional_reqs":   [],
                "done_criteria":     ["All key tests pass", "All functional requirements implemented"],
                "tech_constraints":  [],
                "marketing_hooks":   [],
                "checklist":         [],
                "package_name":      pkg_name if "pkg_name" in dir() else "",
                "errors":            [str(e)],
                "validation_warnings": [str(e)],
                "analyze_output":    "",
                "error_hash":        compute_error_hash([str(e)]),
                "prev_error_hash":   state.get("error_hash", ""),
                "done":              False,
                "iteration":         iteration,
                "build_status":      "product_error",
                "framework_used":    state.get("framework_used", ""),
                "current_agent":     persona.role_id,
                "current_department": persona.department,
            }

        finally:
            eject_after_agent("planner")
    finally:
        release_agent_slot(agent_name)
