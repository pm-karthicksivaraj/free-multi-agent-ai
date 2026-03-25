# ============================================================
# meta_orchestrator/langgraph_engine.py
# v5.4 — Phase 6: React / Node / DevOps engine routing
#
# Changes from v5.3:
#   NEW: react_coder_node, node_coder_node, devops_coder_node imported
#   NEW: "react_coder", "node_coder", "devops_coder" added to _ALL_NODES + _NODE_FN_MAP
#   CHANGED: route_after_planner → engine-aware dispatch
#   CHANGED: planner conditional edges include 3 new coders
#   NEW: react_coder / node_coder / devops_coder → post_coder_hook wired
#   NEW: build_react_graph(), build_node_graph() convenience builders
#   Existing v5.3 changes preserved:
#   - scheduler between planner and coder
#   - post_coder_hook between coder and self_eval
#   - debugger 3-way split
#   - autogen → post_coder_hook
# ============================================================
from __future__ import annotations

import os
import importlib
from typing import Any
import time
from langgraph import graph
from langgraph.graph import StateGraph, END
from meta_orchestrator.state import BuildState, compute_error_hash
from engines.strategy_engine.nodes.task_scheduler_node import task_scheduler_node

from core.config import DEBUG_ROUTING


def _trace(node: str, state: "BuildState", extra: str = "") -> None:
    if not DEBUG_ROUTING:
        return
    ts = time.strftime("%H:%M:%S")
    engine  = state.get("engine", "")
    role    = state.get("active_persona") or state.get("current_role") or ""
    task_i  = state.get("current_task_index", "")
    model   = state.get("current_model_name", "")
    backend = state.get("current_backend_name", "")
    print(
        f"[{ts}] node={node:14} task={task_i} role={role} "
        f"engine={engine} model={model} backend={backend} {extra}"
    )

# ── Checkpoint ────────────────────────────────────────────────
try:
    from core.checkpoint import checkpoint_node, CheckpointManager
    _CHECKPOINT_AVAILABLE = True
except ImportError:
    _CHECKPOINT_AVAILABLE = False

    def checkpoint_node(name, run_id: str = ""):
        def decorator(fn):
            return fn
        return decorator

    class CheckpointManager:
        @classmethod
        def from_state(cls, state):
            return cls()

        def save(self, *a, **k):
            pass


# ── Self-eval ─────────────────────────────────────────────────
try:
    from engines.strategy_engine.nodes.self_eval_node import (
        self_eval_node,
        route_after_self_eval,
    )
    _SELF_EVAL_AVAILABLE = True
except ImportError:
    _SELF_EVAL_AVAILABLE = False

    def self_eval_node(state):
        return state

    def route_after_self_eval(state):
        return "self_eval_pass"


# ── post_coder_hook ───────────────────────────────────────────
try:
    from engines.strategy_engine.nodes.post_coder_hook_node import post_coder_hook_node as _real_post_coder_hook_node
    _POST_CODER_HOOK_AVAILABLE = True
except ImportError:
    _real_post_coder_hook_node = None
    _POST_CODER_HOOK_AVAILABLE = False

def post_coder_hook_node(state: BuildState) -> dict:
    """
    Wrapper hook after any coder runs.

    Prints:
      - current_task_index + role_required
      - engine (react_engine/node_engine/devops_engine/flutter_engine)
      - model/backend (if model_manager exposed them on state)
    """
    task, role = _current_task_and_role(state)
    engine = state.get("engine") or "flutter_engine"
    model_name = state.get("current_model_name") or state.get("model_name") or "unknown-model"
    backend = state.get("current_backend_name") or state.get("backend") or "unknown-backend"

    idx = state.get("current_task_index", 0)
    title = (task or {}).get("title") or (task or {}).get("name") or "(no title)"

    print(
        f"🧠 post_coder_hook | task #{idx} | role={role or 'n/a'} | "
        f"title={title} | engine={engine} | model={model_name} | backend={backend}"
    )

    if _POST_CODER_HOOK_AVAILABLE and _real_post_coder_hook_node is not None:
        return _real_post_coder_hook_node(state)

    # stub: just pass through if real node unavailable
    return dict(state)



# ── Intake ────────────────────────────────────────────────────
try:
    from engines.strategy_engine.nodes.intake_node import intake_node
    _INTAKE_AVAILABLE = True
except ImportError:
    _INTAKE_AVAILABLE = False

    def intake_node(state):
        return {
            "project_brief":   state.get("request", ""),
            "intake_complete": True,
            "current_agent":   "business_analyst",
        }


# ── Phase 6: framework-specific coder nodes ───────────────────
try:
    from engines.react_engine.react_coder_node   import react_coder_node
    from engines.node_engine.node_coder_node     import node_coder_node
    from engines.devops_engine.devops_coder_node import devops_coder_node
    _PHASE6_OK = True
except ImportError as _phase6_err:
    print(f"[WARN] Phase 6 engine nodes not available: {_phase6_err}")
    _PHASE6_OK = False

    def react_coder_node(state):
        return {"current_agent": "react_coder",  "framework_used": "LangGraph/stub"}

    def node_coder_node(state):
        return {"current_agent": "node_coder",   "framework_used": "LangGraph/stub"}

    def devops_coder_node(state):
        return {"current_agent": "devops_coder", "framework_used": "LangGraph/stub"}


_CURRENT_RUN_ID: str = ""


def set_run_id(run_id: str) -> None:
    global _CURRENT_RUN_ID
    _CURRENT_RUN_ID = run_id


# ============================================================
# IMPORT HELPERS
# ============================================================
class GraphBuildError(RuntimeError):
    pass


def _import_node(module_path: str, fn_name: str):
    try:
        mod = importlib.import_module(module_path)
        return getattr(mod, fn_name)
    except (ImportError, AttributeError) as e:
        print(f"[WARN] Node import failed: {module_path}.{fn_name} — {e}")
        print(f"       Using passthrough stub for '{fn_name}'")

        def _stub(state: BuildState) -> dict:
            print(f"[STUB] {fn_name} skipped")
            return {"current_agent": fn_name, "framework_used": "LangGraph/stub"}

        _stub.__name__ = fn_name
        return _stub


_NODE_BASE = "engines.strategy_engine.nodes"


router_node              = _import_node(f"{_NODE_BASE}.router_node",              "router_node")
product_node             = _import_node(f"{_NODE_BASE}.product_node",             "product_node")
planner_node             = _import_node(f"{_NODE_BASE}.planner_node",             "planner_node")
architect_node           = _import_node(f"{_NODE_BASE}.architect_node",           "architect_node")
coder_node               = _import_node(f"{_NODE_BASE}.coder_node",               "coder_node")
validation_node          = _import_node(f"{_NODE_BASE}.validation_node",          "validation_node")
analyze_node             = _import_node(f"{_NODE_BASE}.analyze_node",             "analyze_node")
debugger_node            = _import_node(f"{_NODE_BASE}.debug_node",               "debug_node")
autogen_node             = _import_node(f"{_NODE_BASE}.autogen_node",             "autogen_node")
review_node              = _import_node(f"{_NODE_BASE}.review_node",              "review_node")
security_node            = _import_node(f"{_NODE_BASE}.security_node",            "security_node")
tester_node              = _import_node(f"{_NODE_BASE}.tester_node",             "tester_node")

design_node              = _import_node(f"{_NODE_BASE}.design_node",              "design_node")
ux_design_node           = _import_node(f"{_NODE_BASE}.design_node",              "ux_design_node")
ui_design_node           = _import_node(f"{_NODE_BASE}.design_node",              "ui_design_node")
qa_node                  = _import_node(f"{_NODE_BASE}.qa_node",                  "qa_node")
automation_node          = _import_node(f"{_NODE_BASE}.automation_node",          "automation_node")
performance_node         = _import_node(f"{_NODE_BASE}.automation_node",          "performance_node")
devops_node              = _import_node(f"{_NODE_BASE}.devops_node",              "devops_node")
sre_node                 = _import_node(f"{_NODE_BASE}.sre_node",                 "sre_node")

human_review_node        = _import_node(f"{_NODE_BASE}.human_review_node",        "human_review_node")
compliance_reviewer_node = _import_node(f"{_NODE_BASE}.compliance_reviewer_node", "compliance_reviewer_node")
from meta_orchestrator.nodes.department_node import (
    marketing_node,
    doc_node,
    sales_node,
    hr_node,
    productmanager_node as product_manager_node,
    support_node,
    finance_node,
)

# ============================================================
# PASSTHROUGH
# ============================================================
def _make_passthrough(name: str):
    def _passthrough(state: BuildState) -> dict:
        return {"current_agent": name, "framework_used": f"LangGraph/passthrough:{name}"}
    _passthrough.__name__ = f"passthrough_{name}"
    return _passthrough


# ============================================================
# ROUTING HELPERS
# ============================================================
def _active_nodes(state: BuildState) -> set:
    return set(state.get("active_nodes") or [])


def _has_node(state: BuildState, name: str) -> bool:
    active = _active_nodes(state)
    return True if not active else name in active


def _is_high_quality(state: BuildState) -> bool:
    return (state.get("quality_mode") or "standard") == "high"


def _error_count(state: BuildState) -> int:
    return len(state.get("errors") or [])


def _get_request_category(state: BuildState) -> str:
    if state.get("request_category"):
        return state["request_category"]
    try:
        from core.role_detector import detect_required_roles
        result = detect_required_roles(state.get("request", ""))
        return result.category.value
    except Exception:
        return "general"

def _current_task_and_role(state: BuildState) -> tuple[dict | None, str | None]:
    """
    Best-effort helper to read the current scheduled task and its role_required.
    Assumes scheduler stores tasks list on state["tasks"] and current index
    on state["current_task_index"] (adjust keys if your scheduler differs).
    """
    tasks = state.get("tasks") or []
    if not isinstance(tasks, list) or not tasks:
        return None, None

    idx = state.get("current_task_index")
    try:
        idx = int(idx) if idx is not None else 0
    except (TypeError, ValueError):
        idx = 0

    if idx < 0 or idx >= len(tasks):
        idx = 0

    task = tasks[idx] if isinstance(tasks[idx], dict) else None
    if not task:
        return None, None

    role = task.get("role_required") or task.get("role") or None
    return task, role


# ============================================================
# ROUTING FUNCTIONS
# ============================================================
def route_after_intake(state: BuildState) -> str:
    return "router"


def route_after_router(state: BuildState) -> str:
    category = _get_request_category(state)
    mode     = (state.get("mode") or "new").lower()
    request  = (state.get("request") or "").lower()
    pipeline = (state.get("pipeline") or "").lower()

    # 0) Explicit pipeline: let caller force doc/content behavior
    if pipeline in {"content_engine", "content", "doc"}:
        _trace("router", state, f"→ doc (pipeline={pipeline}) cat={category} mode={mode}")
        return "doc"

    # 1) High-stakes HITL gate
    if state.get("high_stakes_hitl") and not state.get("hitl_approved"):
        _trace("router", state, f"→ human_review cat={category} mode={mode}")
        return "human_review"

    # 2) Business / specialist categories (unchanged)
    if category == "marketing":
        _trace("router", state, f"→ marketing cat={category} mode={mode}")
        return "marketing"
    if category == "sales":
        _trace("router", state, f"→ sales cat={category} mode={mode}")
        return "sales"
    if category == "finance":
        _trace("router", state, f"→ finance cat={category} mode={mode}")
        return "finance"
    if category == "hr":
        _trace("router", state, f"→ hr cat={category} mode={mode}")
        return "hr"
    if category in ("product", "project"):
        _trace("router", state, f"→ product_manager cat={category} mode={mode}")
        return "product_manager"
    if category == "support":
        _trace("router", state, f"→ support cat={category} mode={mode}")
        return "support"
    if category == "documentation":
        _trace("router", state, f"→ doc cat={category} mode={mode}")
        return "doc"
    if category in ("devops", "sre", "cloud", "database"):
        _trace("router", state, f"→ devops cat={category} mode={mode}")
        return "devops"
    if category == "automation":
        _trace("router", state, f"→ automation cat={category} mode={mode}")
        return "automation"
    if category == "performance":
        _trace("router", state, f"→ performance cat={category} mode={mode}")
        return "performance"
    if category in ("qa_testing", "security"):
        _trace("router", state, f"→ qa cat={category} mode={mode}")
        return "qa"
    if category in ("ux_design", "ui_design"):
        _trace("router", state, f"→ design cat={category} mode={mode}")
        return "design"

    # 3) Generic "non-dev" escape hatch for general text
    dev_keywords = {
        "app", "application", "mobile app", "android", "ios",
        "api", "backend", "frontend", "dashboard",
        "microservice", "service", "system", "server",
        "database", "schema", "endpoint", "flutter", "react",
        "fastapi", "django", "node.js", "nodejs"
    }
    if category == "general" and not any(kw in request for kw in dev_keywords):
        _trace("router", state, f"→ doc (non-dev general) cat={category} mode={mode}")
        return "doc"

    # 4) Default dev behavior (unchanged)
    if mode in {"new", "feature"}:
        _trace("router", state, f"→ product cat={category} mode={mode}")
        return "product"
    if mode in {"fix", "debug"}:
        target = "planner" if _has_node(state, "planner") else "debugger"
        _trace("router", state, f"→ {target} cat={category} mode={mode}")
        return target

    target = "planner" if _has_node(state, "planner") else "coder"
    _trace("router", state, f"→ {target} cat={category} mode={mode}")
    return target




def route_after_human_review(state: BuildState) -> str:
    if state.get("hitl_approved"):
        pipeline = state.get("pipeline", "dev")
        category = _get_request_category(state)
        if pipeline == "doc":
            if category == "sales":     return "sales"
            if category == "finance":   return "finance"
            if category == "marketing": return "marketing"
            if category == "hr":        return "hr"
            return "doc"
        mode = (state.get("mode") or "new").lower()
        return "product" if mode in ("new", "feature") else "planner"
    if state.get("needs_regeneration"):
        pipeline = state.get("pipeline", "dev")
        return "planner" if pipeline == "doc" else "coder"
    return "failed"


def route_after_product(state: BuildState) -> str:
    if _has_node(state, "architect"): return "architect"
    if _has_node(state, "design"):    return "design"
    if _has_node(state, "planner"):   return "planner"
    return "coder"


def route_after_architect(state: BuildState) -> str:
    if _has_node(state, "design"):  return "design"
    if _has_node(state, "planner"): return "planner"
    return "coder"


def route_after_design(state: BuildState) -> str:
    if _has_node(state, "planner"): return "planner"
    return "coder"


def route_after_planner(state: BuildState) -> str:
    """
    Phase 6: engine-aware dispatch.
    Priority: scheduler (Phase 2) → engine-specific coder → generic coder.

    v6 tweak:
    - If engine is missing, infer it from state["domain"]:
      flutter*   → flutter_engine (generic coder)
      web*       → react_engine
      backend*   → node_engine
      devops*    → devops_engine
    """
    if _has_node(state, "scheduler"):
        return "scheduler"

    engine = (state.get("engine") or "flutter_engine").lower()
    domain = (state.get("domain") or "").lower()

    if not state.get("engine"):
        if domain.startswith("flutter") or domain == "mobile_app":
            engine = "flutter_engine"
        elif domain.startswith("web") or domain in {"web_app", "frontend"}:
            engine = "react_engine"
        elif domain in {"backend", "api_backend", "data_engineering", "ml_project"}:
            engine = "node_engine"
        elif domain in {"devops", "internal_it_platform", "security"}:
            engine = "devops_engine"

    if engine == "react_engine" and _has_node(state, "react_coder"):
        return "react_coder"
    if engine == "node_engine" and _has_node(state, "node_coder"):
        return "node_coder"
    if engine == "devops_engine" and _has_node(state, "devops_coder"):
        return "devops_coder"

    return "coder"



def route_after_validate(state: BuildState) -> str:
    build_status = state.get("build_status", "")
    errors       = state.get("errors") or []
    warnings     = state.get("validation_warnings") or []

    # FIX 3: retry cap hit — route FORWARD regardless of errors[] content
    # (validation_node demoted them to [WARNING/CAPPED] but list may still be non-empty)
    if build_status == "validated_with_warnings":
        if _has_node(state, "qa"):         return "qa"
        if _has_node(state, "automation"): return "automation"
        if _has_node(state, "tester"):     return "tester"
        return "analyze"

    # Clean pass — no errors at all
    if build_status == "validated" or (not errors and not warnings):
        if _is_high_quality(state):
            if _has_node(state, "qa"):         return "qa"
            if _has_node(state, "automation"): return "automation"
            if _has_node(state, "tester"):     return "tester"
        return "analyze"

    # Real errors remain AND retry budget not yet exhausted → back to debugger
    return "debugger" if _has_node(state, "debugger") else "analyze"



def route_after_qa(state: BuildState) -> str:
    return "automation" if _has_node(state, "automation") else "analyze"


def route_after_automation(state: BuildState) -> str:
    return "analyze"


def route_after_analyze(state: BuildState) -> str:
    errors    = state.get("errors") or []
    iteration = int(state.get("iteration") or 0)
    max_iter  = int(state.get("max_iterations") or 5)
    score     = int(state.get("quality_score") or 0)
    prev_hash = state.get("prev_error_hash") or ""
    curr_hash = state.get("error_hash") or ""

    if not curr_hash:
        curr_hash = compute_error_hash(errors)

    if not errors:
        if _has_node(state, "review"):   return "review"
        if _has_node(state, "security"): return "security"
        return "doc"

    if score >= 8 and _has_node(state, "review"):
        return "review"

    if iteration >= max_iter:
        return "failed"

    if prev_hash and curr_hash and prev_hash == curr_hash:
        if _has_node(state, "autogen"):
            return "autogen"
        if iteration >= max_iter - 1:
            return "failed"

    if _has_node(state, "debugger"): return "debugger"
    if _has_node(state, "review"):   return "review"
    return "failed"


def route_after_debugger(state: BuildState) -> str:
    iteration    = int(state.get("iteration") or 0)
    max_iter     = int(state.get("max_iterations") or 5)
    build_status = state.get("build_status", "running")

    if iteration >= max_iter:
        return "failed"
    if build_status == "debug_stuck":
        return "autogen" if _has_node(state, "autogen") else "failed"
    if build_status == "stagnated":
        return "analyze"
    if _has_node(state, "post_coder_hook"): return "post_coder_hook"
    if _has_node(state, "validate"):        return "validate"
    return "analyze"


def route_after_autogen(state: BuildState) -> str:
    if _has_node(state, "post_coder_hook"): return "post_coder_hook"
    if _has_node(state, "coder"):           return "coder"
    if _has_node(state, "validate"):        return "validate"
    return "analyze"


def route_after_review(state: BuildState) -> str:
    if _has_node(state, "security"):  return "security"
    if _has_node(state, "devops"):    return "devops"
    if _has_node(state, "marketing"): return "marketing"
    return "doc"


def route_after_security(state: BuildState) -> str:
    if _has_node(state, "devops"):    return "devops"
    if _has_node(state, "marketing"): return "marketing"
    return "doc"


def route_after_devops(state: BuildState) -> str:
    if _has_node(state, "sre"):    return "sre"
    if _has_node(state, "review"): return "review"
    return "doc"


def route_after_sre(state: BuildState) -> str:
    return "review" if _has_node(state, "review") else "doc"


def route_after_doc(state: BuildState) -> str:
    pipeline = state.get("pipeline", "dev")
    if pipeline == "doc":
        return "compliance_reviewer"
    return "end"


def route_after_compliance_reviewer(state: BuildState) -> str:
    if state.get("reviewer_approved"):
        return "end"
    return "human_review"

def _route_after_scheduler(s: BuildState) -> str:
    """
    Decide which coder to use after scheduler.
    Priority:
      - explicit engine (react_engine/node_engine/devops_engine)
      - task.role_required (frontend / backend / devops)
      - fallback generic coder
    """
    task, role = _current_task_and_role(s)
    engine = (s.get("engine") or "").lower()
    role = (role or "").lower()

    # 1) explicit engine wins
    if engine == "react_engine":
        _trace("scheduler", s, "→ react_coder (engine)")
        return "react_coder"
    if engine == "node_engine":
        _trace("scheduler", s, "→ node_coder (engine)")
        return "node_coder"
    if engine == "devops_engine":
        _trace("scheduler", s, "→ devops_coder (engine)")
        return "devops_coder"

    # 2) role-based routing from planner/department config
    if role in {"senior_frontend", "frontend_engineer", "react_engineer"}:
        _trace("scheduler", s, "→ react_coder (role)")
        return "react_coder"
    if role in {"senior_backend", "backend_engineer", "nodejs_backend_engineer"}:
        _trace("scheduler", s, "→ node_coder (role)")
        return "node_coder"
    if role in {"senior_devops", "devops_engineer", "aws_devops_engineer"}:
        _trace("scheduler", s, "→ devops_coder (role)")
        return "devops_coder"

    # 3) default
    _trace("scheduler", s, "→ coder (fallback)")
    return "coder"


# ============================================================
# FAILED NODE
# ============================================================
def failed_node(state: BuildState) -> dict:
    errors     = state.get("errors") or []
    iteration  = int(state.get("iteration") or 0)
    output_dir = state.get("output_dir") or state.get("project_path", "")

    lines = (
        ["# Pipeline Failed\n\n",
         f"- Iterations: {iteration}\n",
         f"- Remaining errors: {len(errors)}\n\n",
         "## Remaining Errors\n\n"]
        + [f"{i}. {str(e)[:300]}\n" for i, e in enumerate(errors[:20], 1)]
    )
    if output_dir and os.path.isdir(output_dir):
        try:
            with open(os.path.join(output_dir, "PIPELINE_FAILED.md"), "w") as f:
                f.writelines(lines)
        except OSError:
            pass

    return {"framework_used": "LangGraph/failed", "current_agent": "failed", "done": False}


# ============================================================
# NODE REGISTRY
# ============================================================
_ALL_NODES: list = [
    "intake",
    "router",
    "product", "architect", "design", "planner",
    "scheduler",
    # ── Generic coder pipeline ────────────────────────────────
    "coder",
    # ── Phase 6: framework-specific coders ───────────────────
    "react_coder",
    "node_coder",
    "devops_coder",
    # ── Post-code pipeline ────────────────────────────────────
    "post_coder_hook", "self_eval", "validate",
    "qa", "automation", "tester",
    "analyze", "debugger", "autogen",
    "review", "security", "devops", "sre",
    "marketing", "doc",
    "sales", "hr", "product_manager", "support",
    "human_review",
    "compliance_reviewer",
    "finance",
]

_NODE_FN_MAP: dict[str, Any] = {
    "intake":               intake_node,
    "router":               router_node,
    "product":              product_node,
    "architect":            architect_node,
    "design":               design_node,
    "planner":              planner_node,
    "scheduler":            task_scheduler_node,
    # ── Generic coder ─────────────────────────────────────────
    "coder":                coder_node,
    # ── Phase 6: framework-specific coders ───────────────────
    "react_coder":          react_coder_node,
    "node_coder":           node_coder_node,
    "devops_coder":         devops_coder_node,
    # ── Post-code pipeline ────────────────────────────────────
    "post_coder_hook":      post_coder_hook_node,
    "self_eval":            self_eval_node,
    "validate":             validation_node,
    "qa":                   qa_node,
    "automation":           automation_node,
    "tester":               tester_node,
    "analyze":              analyze_node,
    "debugger":             debugger_node,
    "autogen":              autogen_node,
    "review":               review_node,
    "security":             security_node,
    "devops":               devops_node,
    "sre":                  sre_node,
    "marketing":            marketing_node,
    "doc":                  doc_node,
    "sales":                sales_node,
    "hr":                   hr_node,
    "product_manager":      product_manager_node,
    "support":              support_node,
    "human_review":         human_review_node,
    "compliance_reviewer":  compliance_reviewer_node,
    "finance":              finance_node,
}

_CHECKPOINT_NODES = {"intake", "coder", "react_coder", "node_coder", "devops_coder",
                     "post_coder_hook", "self_eval", "review", "validate"}
_graph_cache: dict[tuple, Any] = {}


# ============================================================
# GRAPH BUILDER
# ============================================================
def build_graph(active_nodes: list | None = None, run_id: str = "") -> Any:
    """
    Build a compiled LangGraph graph.

    Full dev pipeline:
      intake → router → product → architect → design → planner
      → scheduler → coder | react_coder | node_coder | devops_coder
      → post_coder_hook → self_eval → validate
      → qa → automation → analyze → review → security
      → devops → sre → doc → END

    Debug loop:
      debugger → post_coder_hook → validate → analyze
      or debugger → autogen → post_coder_hook → validate → analyze

    Doc pipeline:
      intake → router → human_review → dept_node → doc
      → compliance_reviewer → END
    """
    active_set = set(active_nodes or _ALL_NODES)
    rid        = run_id or _CURRENT_RUN_ID

    def _fn(name: str):
        if name == "self_eval":
            fn = self_eval_node
        elif name == "post_coder_hook":
            fn = post_coder_hook_node
        elif name == "intake":
            fn = intake_node
        elif name in active_set:
            fn = _NODE_FN_MAP.get(name, _make_passthrough(name))
        else:
            fn = _make_passthrough(name)
        if name in _CHECKPOINT_NODES and rid and _CHECKPOINT_AVAILABLE:
            fn = checkpoint_node(name, rid)(fn)
        return fn

    graph = StateGraph(BuildState)

    # ── Add all nodes ─────────────────────────────────────────
    for node_name in _ALL_NODES:
        graph.add_node(node_name, _fn(node_name))
    graph.add_node("failed", failed_node)

    # ── Entry point ───────────────────────────────────────────
    entry = (
        "intake" if "intake" in active_set else
        "router" if "router" in active_set else
        next((n for n in _ALL_NODES if n in active_set), "planner")
    )
    graph.set_entry_point(entry)

    # ── Step 1: Intake → Router ───────────────────────────────
    graph.add_edge("intake", "router")

    # ── Step 2: Router → department routing ───────────────────
    graph.add_conditional_edges(
        "router",
        route_after_router,
        {
            "human_review":    "human_review",
            "product":         "product",
            "architect":       "architect",
            "planner":         "planner",
            "coder":           "coder",
            "debugger":        "debugger",
            "design":          "design",
            "marketing":       "marketing",
            "sales":           "sales",
            "finance":         "finance",
            "hr":              "hr",
            "product_manager": "product_manager",
            "support":         "support",
            "devops":          "devops",
            "qa":              "qa",
            "automation":      "automation",
            "doc":             "doc",
        },
    )

    # ── HITL gate routing ─────────────────────────────────────
    graph.add_conditional_edges(
        "human_review",
        route_after_human_review,
        {
            "product":   "product",
            "planner":   "planner",
            "coder":     "coder",
            "sales":     "sales",
            "finance":   "finance",
            "marketing": "marketing",
            "hr":        "hr",
            "doc":       "doc",
            "failed":    "failed",
        },
    )

    # ── Dev pipeline: product → architect → design → planner ──
    graph.add_conditional_edges(
        "product",
        route_after_product,
        {"architect": "architect", "design": "design",
         "planner": "planner", "coder": "coder"},
    )
    graph.add_conditional_edges(
        "architect",
        route_after_architect,
        {"design": "design", "planner": "planner", "coder": "coder"},
    )
    graph.add_conditional_edges(
        "design",
        route_after_design,
        {"planner": "planner", "coder": "coder"},
    )

    # ── Phase 2 + Phase 6: planner dispatch ───────────────────
    # scheduler present → always scheduler first
    # no scheduler    → engine-specific coder or generic coder
    if "scheduler" in active_set:
        graph.add_conditional_edges(
            "planner",
            route_after_planner,
            {"scheduler": "scheduler"},
        )
        # scheduler → engine-specific coder or generic coder
        graph.add_conditional_edges(
            "scheduler",
            lambda s: (
                "react_coder"  if s.get("engine") == "react_engine"  and "react_coder"  in active_set else
                "node_coder"   if s.get("engine") == "node_engine"   and "node_coder"   in active_set else
                "devops_coder" if s.get("engine") == "devops_engine" and "devops_coder" in active_set else
                "coder"
            ),
            {
                "coder":        "coder",
                "react_coder":  "react_coder",
                "node_coder":   "node_coder",
                "devops_coder": "devops_coder",
            },
        )
    else:
        graph.add_conditional_edges(
            "planner",
            route_after_planner,
            {
                "coder":        "coder",
                "react_coder":  "react_coder",
                "node_coder":   "node_coder",
                "devops_coder": "devops_coder",
            },
        )

    # ── All coders → post_coder_hook → self_eval ──────────────
    graph.add_edge("coder",        "post_coder_hook")
    graph.add_edge("react_coder",  "post_coder_hook")   # Phase 6
    graph.add_edge("node_coder",   "post_coder_hook")   # Phase 6
    graph.add_edge("devops_coder", "post_coder_hook")   # Phase 6
    graph.add_edge("post_coder_hook", "self_eval")

    graph.add_conditional_edges(
        "self_eval",
        route_after_self_eval,
        {
            "self_eval_pass":  "validate",
            "self_eval_warn":  "validate",
            "self_eval_retry": "coder",
        },
    )

    # ── Validate → QA → Automation → Analyze ─────────────────
    graph.add_conditional_edges(
        "validate",
        route_after_validate,
        {"qa": "qa", "automation": "automation", "tester": "tester",
         "analyze": "analyze", "debugger": "debugger"},
    )
    graph.add_conditional_edges(
        "qa",
        route_after_qa,
        {"automation": "automation", "analyze": "analyze"},
    )
    graph.add_conditional_edges(
        "automation",
        route_after_automation,
        {"analyze": "analyze"},
    )
    graph.add_conditional_edges(
        "tester",
        route_after_analyze,
        {"analyze": "analyze"},
    )
    graph.add_conditional_edges(
        "analyze",
        route_after_analyze,
        {"review": "review", "security": "security", "debugger": "debugger",
         "autogen": "autogen", "doc": "doc", "failed": "failed"},
    )

    # ── Debugger 3-way split ──────────────────────────────────
    graph.add_conditional_edges(
        "debugger",
        route_after_debugger,
        {
            "post_coder_hook": "post_coder_hook",
            "validate":        "validate",
            "analyze":         "analyze",
            "autogen":         "autogen",
            "failed":          "failed",
        },
    )

    # ── Autogen → post_coder_hook ─────────────────────────────
    graph.add_conditional_edges(
        "autogen",
        route_after_autogen,
        {
            "post_coder_hook": "post_coder_hook",
            "coder":           "coder",
            "validate":        "validate",
            "analyze":         "analyze",
        },
    )

    # ── Review → Security → DevOps → SRE ─────────────────────
    graph.add_conditional_edges(
        "review",
        route_after_review,
        {"security": "security", "devops": "devops",
         "marketing": "marketing", "doc": "doc"},
    )
    graph.add_conditional_edges(
        "security",
        route_after_security,
        {"devops": "devops", "marketing": "marketing", "doc": "doc"},
    )
    graph.add_conditional_edges(
        "devops",
        route_after_devops,
        {"sre": "sre", "review": "review", "doc": "doc"},
    )
    graph.add_conditional_edges(
        "sre",
        route_after_sre,
        {"review": "review", "doc": "doc"},
    )

    # ── Business dept → doc ───────────────────────────────────
    graph.add_edge("sales",           "doc")
    graph.add_edge("finance",         "doc")
    graph.add_edge("hr",              "doc")
    graph.add_edge("product_manager", "product")
    graph.add_edge("support",         "doc")
    graph.add_edge("marketing",       "doc")

    # ── Doc → Compliance reviewer ─────────────────────────────
    graph.add_conditional_edges(
        "doc",
        route_after_doc,
        {"compliance_reviewer": "compliance_reviewer", "end": END},
    )

    # ── Compliance reviewer → END or human_review ─────────────
    graph.add_conditional_edges(
        "compliance_reviewer",
        route_after_compliance_reviewer,
        {"end": END, "human_review": "human_review"},
    )
    # scheduler → engine-specific coder or generic coder
    graph.add_conditional_edges(
    "scheduler",
    _route_after_scheduler,
    {
        "coder": "coder",
        "react_coder": "react_coder",
        "node_coder": "node_coder",
        "devops_coder": "devops_coder",
    },
    )



    # ── Terminal ──────────────────────────────────────────────
    graph.add_edge("failed", END)

    return graph.compile()


def get_graph_for_nodes(active_nodes: list, run_id: str = "") -> Any:
    key = tuple(sorted(active_nodes))
    if key not in _graph_cache:
        _graph_cache[key] = build_graph(active_nodes, run_id=run_id)
    return _graph_cache[key]


# Backward-compat
langgraph_app = build_graph(_ALL_NODES)
langgraphapp  = langgraph_app

# ============================================================
# COMPANY-SPECIFIC GRAPH BUILDERS
# ============================================================
def build_development_graph() -> Any:
    """Full IT company dev pipeline (Flutter/Python/general)."""
    return build_graph([
        "intake", "router",
        "product", "architect", "design", "planner",
        "scheduler",
        "coder", "post_coder_hook", "self_eval", "validate",
        "qa", "automation",
        "analyze", "debugger", "autogen",
        "review", "security", "devops", "sre",
        "marketing", "doc",
    ])


def build_company_graph() -> Any:
    """Full IT company + all business depts + HITL + compliance."""
    return build_graph(_ALL_NODES)


def build_react_graph() -> Any:
    """React/Node.js frontend + backend pipeline."""
    return build_graph([
        "intake", "router",
        "product", "architect", "planner",
        "scheduler",
        "react_coder", "node_coder",
        "post_coder_hook", "self_eval", "validate",
        "qa", "automation",
        "analyze", "debugger", "autogen",
        "review", "security", "devops", "sre",
        "doc",
    ])


def build_node_graph() -> Any:
    """Node.js backend-only pipeline."""
    return build_graph([
        "intake", "router",
        "product", "architect", "planner",
        "scheduler",
        "node_coder",
        "post_coder_hook", "self_eval", "validate",
        "qa", "automation",
        "analyze", "debugger", "autogen",
        "review", "security", "devops", "sre",
        "doc",
    ])


def build_qa_graph() -> Any:
    return build_graph([
        "intake", "router", "planner",
        "scheduler",
        "coder", "post_coder_hook", "self_eval", "validate",
        "qa", "automation", "analyze", "debugger", "doc",
    ])


def build_devops_graph() -> Any:
    return build_graph([
        "intake", "router", "planner",
        "scheduler",
        "devops_coder", "coder", "devops", "sre", "doc",
    ])


def build_design_graph() -> Any:
    return build_graph([
        "intake", "router", "design", "planner",
        "scheduler",
        "doc",
    ])


def build_business_graph() -> Any:
    """Business depts with HITL gate."""
    return build_graph([
        "intake", "router",
        "human_review",
        "sales", "hr", "finance", "product_manager",
        "marketing", "doc", "compliance_reviewer",
    ])


__all__ = [
    "build_graph", "build_company_graph", "get_graph_for_nodes", "set_run_id",
    "langgraph_app", "langgraphapp",
    "build_development_graph", "build_react_graph", "build_node_graph",
    "build_qa_graph", "build_devops_graph",
    "build_design_graph", "build_business_graph",
    "route_after_router", "route_after_intake",
    "route_after_human_review",
    "route_after_product", "route_after_design",
    "route_after_architect", "route_after_planner",
    "route_after_validate", "route_after_qa", "route_after_automation",
    "route_after_analyze", "route_after_debugger", "route_after_autogen",
    "route_after_review", "route_after_security",
    "route_after_devops", "route_after_sre",
    "route_after_doc", "route_after_compliance_reviewer",
    "route_after_self_eval",
]
