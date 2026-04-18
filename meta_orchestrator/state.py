# ============================================================
# meta_orchestrator/state.py — v2.0
#
# Universal rewrite goals:
# - Canonical request fields for planner/coder/router compatibility
# - Flexible TypedDict for evolving multi-stack pipeline
# - Stronger compute_error_hash that accepts str/list/dict/any
# - make_initial_state() supports project_mode, engine, active_nodes,
#   run_id, trace_id, scaffold_manifest, project_context, task metadata
# - Safer defaults for queue/planner/coder/validator/self-eval
# ============================================================
from __future__ import annotations

import hashlib
import os
from typing import Any, Dict, List, Literal, Optional, TypedDict, Annotated
import operator

QualityMode = Literal["standard", "high"]
ModeType = Literal["new", "fix", "feature", "debug"]
ProjectModeType = Literal["new", "existing"]


# Custom reducer for string fields that may receive str or list[str]
def append_str(current: str, new: Any) -> str:
    if not new:
        return current or ""
    if isinstance(new, list):
        new = " ".join(str(x) for x in new if x)
    return (current or "") + "\n" + str(new) if current else str(new)


class BuildState(TypedDict, total=False):
    # ── Canonical request fields ─────────────────────────────
    request: str
    original_request: str
    user_request: str
    planner_request: str
    session_request: str
    task_request: str
    sub_task: str

    # ── Project identity ─────────────────────────────────────
    mode: str
    project_mode: ProjectModeType
    project_path: str
    output_dir: str
    project_type: str
    framework: str
    language: str
    domain: str
    package_name: str
    engine: str

    # ── Runtime / commands ───────────────────────────────────
    validate_cmd: str
    zero_condition: str
    install_cmd: str
    lint_cmd: str
    test_cmd: str
    checklist: List[str]
    required_files: List[str]

    # Safe list fields
    files_written: Annotated[List[str], operator.add]
    files_summary: Dict[str, str]

    # ── Model selection ──────────────────────────────────────
    quality_mode: QualityMode
    selected_planner: str
    selected_architect: str
    selected_coder: str
    selected_reviewer: str
    selected_documenter: str
    selected_debugger: str
    selected_tester: str
    selected_security: str

    # ── Planning outputs ─────────────────────────────────────
    project_brief: str
    research_brief: str
    architecture: str
    implementation_contract: str
    plan: str
    api_contract: str
    prd: str
    planner_output: str

    # ── Execution outputs (use safe string reducer) ──────────
    coder_output: str
    autogen_output: str
    analyze_output: Annotated[str, append_str]      # ← Fixed
    test_output: str
    verification_report: str
    review_notes: Annotated[str, append_str]        # ← Fixed
    security_report: str
    marketing_output: str
    doc_output: str
    department_output: str

    # ── Errors / quality ─────────────────────────────────────
    errors: Annotated[List[str], operator.add]
    validation_warnings: Annotated[List[str], operator.add]
    validation_fixes: Annotated[List[str], operator.add]
    error_hash: str
    prev_error_hash: str
    quality_score: int

    # ── Loop control ─────────────────────────────────────────
    iteration: int
    max_iterations: int
    stalled_count: int
    build_status: str
    done: bool

    # ── Active pipeline metadata ─────────────────────────────
    framework_used: str
    current_agent: str
    current_department: str
    current_role: str
    active_persona: str
    active_nodes: List[str]
    pipeline: str
    request_category: str
    confidence_score: float
    needs_clarification: bool
    needs_regeneration: bool
    high_stakes_hitl: bool
    hitl_approved: bool
    hitl_feedback: str

    # ── Reviewer / compliance ────────────────────────────────
    reviewer_score: float
    reviewer_notes: str
    reviewer_flags: Annotated[List[str], operator.add]
    reviewer_approved: bool

    # ── Task engine ──────────────────────────────────────────
    tasks: Annotated[List[Dict[str, Any]], operator.add]
    current_task_id: str
    active_task_id: str
    current_task_index: int
    project: Dict[str, Any]

    # ── Run metadata ─────────────────────────────────────────
    run_id: str
    trace_id: str
    last_prompt: str
    last_response: str
    last_model: str
    token_count: int
    current_model_name: str
    current_backend_name: str
    llm_max_tokens: int
    llm_timeout: int
    ollama_keep_alive: str

    # ── Project context ──────────────────────────────────────
    project_context: Any
    scaffold_manifest: Any

    # ── Misc ─────────────────────────────────────────────────
    debug_scores: Dict[str, float]
    sdlc_phase: str
    complexity_score: int
    is_company_mode: bool
    suggested_team: Annotated[List[str], operator.add]
    framework_used_detail: str


def _safe_str(value: Any) -> str:
    return str(value or "").strip()


def _unique_keep_order(items: List[str]) -> List[str]:
    out: List[str] = []
    seen = set()
    for item in items:
        item = _safe_str(item)
        if item and item not in seen:
            seen.add(item)
            out.append(item)
    return out


def _normalize_path(path: str) -> str:
    return os.path.abspath(path) if _safe_str(path) else ""


def _infer_project_mode(mode: str, project_mode: str, project_path: str) -> str:
    if project_mode in {"new", "existing"}:
        return project_mode
    mode_low = _safe_str(mode).lower()
    if mode_low in {"fix", "debug"}:
        return "existing"
    if project_path and os.path.isdir(project_path):
        try:
            if os.listdir(project_path):
                return "existing"
        except Exception:
            pass
    return "new"


def _infer_engine(
    request: str,
    framework: str,
    project_type: str,
    domain: str,
    language: str,
) -> str:
    hay = " ".join([
        _safe_str(request).lower(),
        _safe_str(framework).lower(),
        _safe_str(project_type).lower(),
        _safe_str(domain).lower(),
        _safe_str(language).lower(),
    ])

    if any(k in hay for k in ["flutter", "dart", "mobile"]):
        return "flutter_engine"
    if any(k in hay for k in ["react", "next.js", "nextjs", "vue", "angular", "frontend", "web"]):
        return "react_engine"
    if any(k in hay for k in ["node", "express", "nestjs", "backend", "api", "fastapi", "django", "flask"]):
        return "node_engine"
    if any(k in hay for k in ["devops", "docker", "kubernetes", "terraform", "helm", "cloud", "sre"]):
        return "devops_engine"
    return "flutter_engine"


def _normalize_for_hash(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, str):
        return value.strip()
    if isinstance(value, (list, tuple, set)):
        parts = [_normalize_for_hash(v) for v in value]
        parts = [p for p in parts if p]
        return "|".join(sorted(parts))
    if isinstance(value, dict):
        parts = []
        for k in sorted(value.keys(), key=lambda x: str(x)):
            parts.append(f"{k}:{_normalize_for_hash(value[k])}")
        return "|".join(parts)
    return str(value).strip()


def compute_error_hash(value: Any) -> str:
    combined = _normalize_for_hash(value)
    if not combined:
        return "no_errors"
    return hashlib.md5(combined.encode("utf-8")).hexdigest()[:8]


def make_initial_state(
    request: str,
    mode: str,
    project_path: str,
    project_type: str,
    framework: str,
    language: str,
    validate_cmd: str,
    zero_condition: str,
    install_cmd: str,
    lint_cmd: str,
    test_cmd: str,
    checklist: Optional[List[str]] = None,
    required_files: Optional[List[str]] = None,
    output_dir: str = "",
    domain: str = "",
    package_name: str = "",
    *,
    original_request: str = "",
    user_request: str = "",
    planner_request: str = "",
    session_request: str = "",
    task_request: str = "",
    project_mode: str = "",
    project_context: Any = None,
    scaffold_manifest: Any = None,
    active_nodes: Optional[List[str]] = None,
    run_id: str = "",
    trace_id: str = "",
    engine: str = "",
    current_task_id: str = "",
    active_task_id: str = "",
    current_task_index: int = 0,
) -> BuildState:
    req = _safe_str(request)
    original = _safe_str(original_request) or req
    user_req = _safe_str(user_request) or req
    planner_req = _safe_str(planner_request) or req
    session_req = _safe_str(session_request) or original
    task_req = _safe_str(task_request) or user_req

    project_path_abs = _normalize_path(project_path)
    output_dir_abs = _normalize_path(output_dir or project_path_abs)

    resolved_mode = _safe_str(mode).lower() or "new"
    resolved_project_mode = _infer_project_mode(
        mode=resolved_mode,
        project_mode=_safe_str(project_mode).lower(),
        project_path=output_dir_abs or project_path_abs,
    )

    quality_mode: QualityMode = "high" if resolved_mode in {"new", "feature"} else "standard"
    resolved_domain = _safe_str(domain) or _safe_str(project_type) or "generic"
    resolved_engine = _safe_str(engine) or _infer_engine(
        request=req,
        framework=framework,
        project_type=project_type,
        domain=resolved_domain,
        language=language,
    )

    state: BuildState = {
        # Canonical request fields
        "request": req,
        "original_request": original,
        "user_request": user_req,
        "planner_request": planner_req,
        "session_request": session_req,
        "task_request": task_req,
        "sub_task": "",

        # Identity
        "mode": resolved_mode,
        "project_mode": resolved_project_mode,  # type: ignore[assignment]
        "project_path": project_path_abs,
        "output_dir": output_dir_abs,
        "project_type": _safe_str(project_type),
        "framework": _safe_str(framework),
        "language": _safe_str(language),
        "domain": resolved_domain,
        "package_name": _safe_str(package_name),
        "engine": resolved_engine,

        # Commands / runtime
        "validate_cmd": _safe_str(validate_cmd),
        "zero_condition": _safe_str(zero_condition) or "All checks pass.",
        "install_cmd": _safe_str(install_cmd),
        "lint_cmd": _safe_str(lint_cmd),
        "test_cmd": _safe_str(test_cmd),
        "checklist": _unique_keep_order(list(checklist or [])),
        "required_files": _unique_keep_order(list(required_files or [])),
        "files_written": [],
        "files_summary": {},

        # Model selections
        "quality_mode": quality_mode,
        "selected_planner": "plannerpro" if quality_mode == "high" else "planner",
        "selected_architect": "architect",
        "selected_coder": "heavycoder" if quality_mode == "high" else "coder",
        "selected_reviewer": "reviewpro" if quality_mode == "high" else "reviewer",
        "selected_documenter": "doc",
        "selected_debugger": "debugger",
        "selected_tester": "tester",
        "selected_security": "security",

        # Planner / architecture
        "project_brief": req,
        "research_brief": "",
        "architecture": "",
        "implementation_contract": "",
        "plan": "",
        "api_contract": "",
        "prd": "",
        "planner_output": "",

        # Execution / review
        "coder_output": "",
        "autogen_output": "",
        "analyze_output": "",
        "test_output": "",
        "verification_report": "",
        "review_notes": "",
        "security_report": "",
        "marketing_output": "",
        "doc_output": "",
        "department_output": "",

        # Errors / quality
        "errors": [],
        "validation_warnings": [],
        "validation_fixes": [],
        "error_hash": "",
        "prev_error_hash": "",
        "quality_score": 0,

        # Loop control
        "iteration": 0,
        "max_iterations": 5,
        "stalled_count": 0,
        "build_status": "initialized",
        "done": False,

        # Active pipeline metadata
        "framework_used": "LangGraph",
        "current_agent": "router",
        "current_department": "",
        "current_role": "",
        "active_persona": "",
        "active_nodes": list(active_nodes or []),
        "pipeline": "dev",
        "request_category": "",
        "confidence_score": 0.0,
        "needs_clarification": False,
        "needs_regeneration": False,
        "high_stakes_hitl": False,
        "hitl_approved": False,
        "hitl_feedback": "",

        # Reviewer / compliance
        "reviewer_score": 0.0,
        "reviewer_notes": "",
        "reviewer_flags": [],
        "reviewer_approved": False,

        # Task engine
        "tasks": [],
        "current_task_id": _safe_str(current_task_id),
        "active_task_id": _safe_str(active_task_id or current_task_id),
        "current_task_index": int(current_task_index or 0),
        "project": {},

        # Run metadata
        "run_id": _safe_str(run_id),
        "trace_id": _safe_str(trace_id),
        "last_prompt": "",
        "last_response": "",
        "last_model": "",
        "token_count": 0,
        "current_model_name": "",
        "current_backend_name": "",
        "llm_max_tokens": 4096,
        "llm_timeout": 600,
        "ollama_keep_alive": "30m",

        # Project mode specific context
        "project_context": project_context,
        "scaffold_manifest": scaffold_manifest,

        # Misc / debug
        "debug_scores": {},
        "sdlc_phase": "",
        "complexity_score": 0,
        "is_company_mode": False,
        "suggested_team": [],
        "framework_used_detail": "",
    }

    return state