# ============================================================
# meta_orchestrator/state.py — v1.5
#
# v1.4 (Phase 1 ready):
#   - ADDED: tasks: list[dict] — serialized Task objects
#   - ADDED: current_task_id: Optional[str]
#   - ADDED: project: Optional[dict] — serialized Project
#   - ADDED: trace_id: Optional[str] — run/trace correlation
#
# v1.5 (Project mode split):
#   - ADDED: project_mode: "new" | "existing" (optional)
#   - ADDED: project_context: dict (existing-project scan)
#   - ADDED: scaffold_manifest: dict (new-project scaffold)
# ============================================================
from __future__ import annotations

import hashlib
from typing import Any, Dict, List, Literal, Optional, TypedDict

try:
    from typing import NotRequired          # Python 3.11+
except ImportError:
    from typing_extensions import NotRequired   # Python 3.9 / 3.10


QualityMode = Literal["standard", "high"]
ModeType    = Literal["new", "fix", "feature", "debug"]


class BuildState(TypedDict):
    # ── User request / project identity ──────────────────────
    request:        str
    mode:           ModeType
    project_path:   str
    project_type:   str
    framework:      str
    language:       str

    # NEW: project lifecycle mode (session-level)
    # "new"     → scaffold_node will lay down skeleton
    # "existing"→ project_reader_node will scan existing code
    project_mode:   NotRequired[Literal["new", "existing"]]

    # ── Project profile / runtime commands ───────────────────
    validate_cmd:   str
    zero_condition: str
    install_cmd:    str
    lint_cmd:       str
    test_cmd:       str
    checklist:      List[str]
    required_files: List[str]
    output_dir:     str

    # ── Routing / model-selection metadata ───────────────────
    domain:             str          # required — always set in make_initial_state
    quality_mode:       QualityMode
    selected_planner:   str
    selected_architect: str
    selected_coder:     str
    selected_reviewer:  str
    selected_documenter: str
    selected_debugger:  str
    selected_tester:    str
    selected_security:  str

    # ── Planning / architecture outputs ──────────────────────
    research_brief:          str
    architecture:            str
    implementation_contract: str
    plan:                    str
    api_contract:            str

    # ── Execution outputs ────────────────────────────────────
    coder_output:   str
    files_written:  List[str]
    files_summary:  Dict[str, str]

    # ── Validation / debug outputs ───────────────────────────
    analyze_output:      str
    test_output:         str
    errors:              List[str]
    error_hash:          str
    prev_error_hash:     str
    autogen_output:      str
    verification_report: str

    # ── Review / quality ─────────────────────────────────────
    quality_score:   int
    review_notes:    str
    security_report: str

    # ── Loop control ─────────────────────────────────────────
    iteration:      int
    max_iterations: int
    stalled_count:  int

    # ── Runtime meta ─────────────────────────────────────────
    framework_used: str
    current_agent:  str
    done:           bool

    # ── Optional runtime-only keys (v1.2) ────────────────────
    active_nodes:         NotRequired[List[str]]
    validation_warnings:  NotRequired[List[str]]
    validation_fixes:     NotRequired[List[str]]
    build_status:         NotRequired[str]
    package_name:         NotRequired[str]

    # ══════════════════════════════════════════════════════════
    # v5.1 — Role detection, HITL, compliance, RL
    # ══════════════════════════════════════════════════════════

    # ── Role detection (router / intake) ─────────────────────
    request_category:    NotRequired[str]
    confidence_score:    NotRequired[float]
    needs_clarification: NotRequired[bool]
    high_stakes_hitl:    NotRequired[bool]
    active_persona:      NotRequired[str]
    pipeline:            NotRequired[str]
    debug_scores:        NotRequired[Dict[str, float]]
    sdlc_phase:          NotRequired[str]
    complexity_score:    NotRequired[int]
    is_company_mode:     NotRequired[bool]
    suggested_team:      NotRequired[List[str]]

    # ── HITL gate state ──────────────────────────────────────
    hitl_approved:       NotRequired[bool]
    hitl_feedback:       NotRequired[str]
    needs_regeneration:  NotRequired[bool]

    # ── Compliance reviewer output ───────────────────────────
    reviewer_score:      NotRequired[float]
    reviewer_notes:      NotRequired[str]
    reviewer_flags:      NotRequired[List[str]]
    reviewer_approved:   NotRequired[bool]

    # ── RL logging fields (NodeExperienceLogger) ─────────────
    run_id:              NotRequired[str]
    last_prompt:         NotRequired[str]
    last_response:       NotRequired[str]
    last_model:          NotRequired[str]
    token_count:         NotRequired[int]

    # ══════════════════════════════════════════════════════════
    # v1.4 — Task engine & project metadata (Phase 1)
    # ══════════════════════════════════════════════════════════

    # Serialized Task objects (from Task.to_dict())
    tasks:           NotRequired[List[Dict[str, Any]]]

    # Current active task id (if any)
    current_task_id: NotRequired[str]

    # Serialized Project (from Project.to_dict())
    project:         NotRequired[Dict[str, Any]]

    # Trace id for observability (maps to run logs / traces)
    trace_id:        NotRequired[str]

    # NEW v1.5: project-mode specific metadata
    # Filled by project_reader_node for existing projects.
    project_context:   NotRequired[Dict[str, Any]]
    # Filled by scaffold_node for new projects.
    scaffold_manifest: NotRequired[Dict[str, Any]]


# ============================================================
# HELPERS
# ============================================================

def compute_error_hash(errors: List[str]) -> str:
    combined = "|".join(sorted(e.strip() for e in errors if e and e.strip()))
    if not combined:
        return "no_errors"
    return hashlib.md5(combined.encode("utf-8")).hexdigest()[:8]


def make_initial_state(
    request:        str,
    mode:           str,
    project_path:   str,
    project_type:   str,
    framework:      str,
    language:       str,
    validate_cmd:   str,
    zero_condition: str,
    install_cmd:    str,
    lint_cmd:       str,
    test_cmd:       str,
    checklist:      List[str] | None = None,
    required_files: List[str] | None = None,
    output_dir:     str = "",
    domain:         str = "",
    package_name:   str = "",
) -> BuildState:
    """
    Build the initial BuildState used by the LangGraph engine.
    Note: project_mode / project_context / scaffold_manifest are
    left unset here and will be filled later by DeptSession and
    the scaffold/reader nodes.
    """
    quality_mode: QualityMode = (
        "high" if mode in ("new", "feature") else "standard"
    )

    state: BuildState = BuildState(
        # ── Identity ─────────────────────────────────────────
        request        = request,
        mode           = mode,          # type: ignore[arg-type]
        project_path   = project_path,
        project_type   = project_type,
        framework      = framework,
        language       = language,

        # ── Commands ─────────────────────────────────────────
        validate_cmd   = validate_cmd,
        zero_condition = zero_condition,
        install_cmd    = install_cmd,
        lint_cmd       = lint_cmd,
        test_cmd       = test_cmd,
        checklist      = checklist or [],
        required_files = required_files or [],
        output_dir     = output_dir or project_path,

        # ── Routing ──────────────────────────────────────────
        domain         = domain or project_type,
        quality_mode   = quality_mode,

        # ── Model profile keys (must match MODELPROFILES) ───
        selected_planner    = "plannerpro"  if quality_mode == "high" else "planner",
        selected_architect  = "architect",
        selected_coder      = "heavycoder"  if quality_mode == "high" else "coder",
        selected_reviewer   = "reviewpro"   if quality_mode == "high" else "reviewer",
        selected_documenter = "doc",
        selected_debugger   = "debugger",
        selected_tester     = "tester",
        selected_security   = "security",

        # ── Planning outputs ─────────────────────────────────
        research_brief          = "",
        architecture            = "",
        implementation_contract = "",
        plan                    = "",
        api_contract            = "",

        # ── Execution outputs ─────────────────────────────────
        coder_output  = "",
        files_written = [],
        files_summary = {},

        # ── Validation / debug ───────────────────────────────
        analyze_output      = "",
        test_output         = "",
        errors              = [],
        error_hash          = "",
        prev_error_hash     = "",
        autogen_output      = "",
        verification_report = "",

        # ── Review / quality ─────────────────────────────────
        quality_score   = 0,
        review_notes    = "",
        security_report = "",

        # ── Loop control ─────────────────────────────────────
        iteration      = 0,
        max_iterations = 5,
        stalled_count  = 0,

        # ── Runtime meta ──────────────────────────────────────
        framework_used = "LangGraph",
        current_agent  = "router",
        done           = False,

        # ── Optional v1.2 field ──────────────────────────────
        package_name   = package_name or "",
    )

    # v1.4: tasks/project/trace_id start empty and are filled later
    state["tasks"]           = []
    state["current_task_id"] = ""
    # state["project"]       = {}
    # state["trace_id"]      = ""

    # v1.5: project_mode / project_context / scaffold_manifest
    # are intentionally left unset here and will be attached
    # by DeptSession + scaffold/reader nodes.

    return state
