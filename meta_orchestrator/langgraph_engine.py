# ============================================================
# meta_orchestrator/langgraph_engine.py
# v7.3 — NODE_FN_MAP plain-string keys + coder_node debug prints
#
# Changes from v7.2:
# - FIX 1: _NODE_FN_MAP keys changed from N.ENUM → plain strings.
#   Python dict lookup with mixed key types (enum vs str) silently
#   misses — fn("coder") never found N.CODER even though N.CODER == "coder".
# - FIX 2: Diagnostic print in fn() inside build_graph to confirm
#   which function is actually registered for "coder".
# - FIX 3: Debug prints at the top of coder_node import area so you
#   can confirm the node is entered (add to coder_node.py separately).
# ============================================================
from __future__ import annotations

import inspect
import logging
import os
import time
import importlib
import warnings
from dataclasses import dataclass
from enum import Enum
from functools import partial
from typing import Any, Callable, Dict, Iterable, List, Optional

log = logging.getLogger(__name__)
log.addHandler(logging.NullHandler())   # callers configure handlers

StateDict = Dict[str, Any]

GRAPH_VERSION = "7.3.0"

# ============================================================
# TYPED STATE
# ============================================================
try:
    from typing import TypedDict as _TypedDict
except ImportError:
    _TypedDict = dict  # type: ignore


class BuildState(_TypedDict, total=False):
    # ── request ──────────────────────────────────────────────
    request: str
    original_request: str
    user_request: str
    prompt: str
    project_brief: str
    request_category: str
    # ── project ──────────────────────────────────────────────
    project_path: str
    output_dir: str
    framework: str
    domain: str
    project_type: str
    mode: str
    project_mode: str
    pipeline: str
    engine: str
    quality_mode: str
    # ── task / scheduling ────────────────────────────────────
    tasks: List[Dict[str, Any]]
    current_task_id: str
    active_task_id: str
    current_task_index: int
    # ── runtime ──────────────────────────────────────────────
    iteration: int
    max_iterations: int
    run_id: str
    current_agent: str
    active_persona: str
    current_role: str
    current_model_name: str
    current_backend_name: str
    model_name: str
    backend: str
    llm_timeout: int
    llm_max_tokens: int
    ollama_keep_alive: str
    # ── outputs ──────────────────────────────────────────────
    coder_output: str
    files_written: List[str]
    build_status: str
    framework_used: str
    done: bool
    # ── quality ──────────────────────────────────────────────
    quality_score: float
    errors: List[str]
    error_hash: str
    prev_error_hash: str
    last_error_hash: Optional[str]
    validation_warnings: List[str]
    self_eval_action_items: List[str]
    self_eval_static_issues: List[str]
    # ── review / hitl ────────────────────────────────────────
    high_stakes_hitl: bool
    hitl_approved: bool
    needs_regeneration: bool
    reviewer_approved: bool
    # ── active nodes ─────────────────────────────────────────
    active_nodes: List[str]
    skill_context: str


try:
    from meta_orchestrator.state import BuildState, compute_error_hash  # type: ignore
except ImportError:
    def compute_error_hash(value: Any) -> str:  # type: ignore
        return str(abs(hash(str(value))))


# ============================================================
# NODE NAME ENUM
# ============================================================
class N(str, Enum):
    """Single source of truth for every node identifier."""

    def __str__(self) -> str:
        return self.value

    INTAKE              = "intake"
    ROUTER              = "router"
    PRODUCT             = "product"
    ARCHITECT           = "architect"
    DESIGN              = "design"
    PLANNER             = "planner"
    SCHEDULER           = "scheduler"
    CODER               = "coder"
    REACT_CODER         = "react_coder"
    NODE_CODER          = "node_coder"
    DEVOPS_CODER        = "devops_coder"
    POST_CODER_HOOK     = "post_coder_hook"
    VALIDATE            = "validate"
    SELF_EVAL           = "self_eval"
    QA                  = "qa"
    AUTOMATION          = "automation"
    TESTER              = "tester"
    ANALYZE             = "analyze"
    DEBUGGER            = "debugger"
    AUTOGEN             = "autogen"
    REVIEW              = "review"
    SECURITY            = "security"
    DEVOPS              = "devops"
    SRE                 = "sre"
    MARKETING           = "marketing"
    DOC                 = "doc"
    SALES               = "sales"
    HR                  = "hr"
    PRODUCT_MANAGER     = "product_manager"
    SUPPORT             = "support"
    HUMAN_REVIEW        = "human_review"
    COMPLIANCE_REVIEWER = "compliance_reviewer"
    FINANCE             = "finance"
    FAILED              = "failed"


# ============================================================
# RETRY POLICY
# ============================================================
@dataclass
class RetryPolicy:
    max_iterations: int = 5
    autogen_on_stagnation: bool = True

    @classmethod
    def from_state(cls, state: StateDict) -> "RetryPolicy":
        return cls(max_iterations=int(state.get("max_iterations") or 5))

    def can_retry(self, state: StateDict) -> bool:
        return int(state.get("iteration") or 0) < self.max_iterations

    def is_stagnated(self, state: StateDict) -> bool:
        prev = state.get("prev_error_hash") or ""
        curr = state.get("error_hash") or ""
        return bool(prev and curr and prev == curr)

    def exhausted(self, state: StateDict) -> bool:
        return int(state.get("iteration") or 0) >= self.max_iterations


# ============================================================
# GLOBAL SETTINGS
# ============================================================
try:
    from engines.strategy_engine.nodes.task_scheduler_node import task_scheduler_node
except ImportError:
    def task_scheduler_node(state: BuildState) -> dict:
        return {"current_agent": N.SCHEDULER, "framework_used": "LangGraph/stub:scheduler"}

try:
    from core.config import DEBUG_ROUTING
except ImportError:
    DEBUG_ROUTING = False

_CURRENT_RUN_ID: str = ""
_graph_cache: dict[tuple, Any] = {}

STRICT_IMPORTS = os.getenv("LANGGRAPH_STRICT_IMPORTS", "").strip().lower() in {"1", "true", "yes"}
_NODE_BASE = "engines.strategy_engine.nodes"


# ============================================================
# HELPERS
# ============================================================
def set_run_id(run_id: str) -> None:
    global _CURRENT_RUN_ID
    _CURRENT_RUN_ID = str(run_id or "")


def _trace(node: str, state: StateDict, extra: str = "") -> None:
    if not DEBUG_ROUTING:
        return
    log.debug(
        "[%s] node=%-16s task=%s role=%s engine=%s model=%s backend=%s %s",
        time.strftime("%H:%M:%S"), node,
        state.get("current_task_index", ""),
        state.get("active_persona") or state.get("current_role") or "",
        state.get("engine", ""),
        state.get("current_model_name", ""),
        state.get("current_backend_name", ""),
        extra,
    )


def _safe_str(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, bytes):
        return value.decode("utf-8", errors="replace").strip()
    return str(value).strip()


def _resolve_request(state: StateDict) -> str:
    for key in ("original_request", "user_request", "request", "prompt", "project_brief"):
        value = state.get(key)
        if isinstance(value, str) and value.strip():
            return value.strip()
    return ""


def _resolve_mode(state: StateDict) -> str:
    return _safe_str(state.get("project_mode") or state.get("mode") or "new").lower() or "new"


def _resolve_pipeline(state: StateDict) -> str:
    return _safe_str(state.get("pipeline") or "dev").lower()


def _normalize_active_nodes(active_nodes: Optional[Iterable[str]]) -> List[str]:
    out: List[str] = []
    seen: set[str] = set()
    for n in active_nodes or []:
        name = _safe_str(n)
        if name and name not in seen:
            seen.add(name)
            out.append(name)
    return out


def _active_nodes(state: StateDict) -> set[str]:
    nodes = state.get("active_nodes") or []
    if not isinstance(nodes, list):
        return set()
    return {str(n) for n in nodes if n}


def _has_node(state: StateDict, name: str, active_set: set[str] | None = None) -> bool:
    if active_set is not None:
        return name in active_set
    active = _active_nodes(state)
    return True if not active else name in active


def _is_high_quality(state: StateDict) -> bool:
    return _safe_str(state.get("quality_mode") or "standard").lower() == "high"


_DEV_KEYWORDS = {
    "app", "application", "mobile", "android", "ios", "flutter",
    "react", "vue", "angular", "next.js", "nextjs",
    "api", "backend", "frontend", "dashboard", "microservice",
    "service", "system", "server", "database", "schema", "endpoint",
    "docker", "kubernetes", "terraform", "helm", "devops",
    "python", "fastapi", "django", "flask", "node", "express",
    "typescript", "javascript", "laravel", "php", "sql",
}

DEV_CORE_KEYWORDS = {
    "bug", "issue", "exception", "stack trace", "stacktrace",
    "crash", "segfault", "error code", "traceback",
}

DEV_TECH_KEYWORDS = {
    "api", "endpoint", "database", "db", "sql", "schema",
    "microservice", "service", "server", "backend", "frontend",
    "docker", "kubernetes", "k8s", "redis", "kafka",
    "python", "node", "node.js", "typescript", "javascript",
    "java", "go", "golang", "rust", "php",
    "test", "unit test", "integration test", "ci", "cd",
}

DEV_UI_KEYWORDS = {
    "react", "vue", "angular", "flutter",
    "android", "ios", "swift", "kotlin",
}

def _looks_like_dev_request(text: str) -> bool:
    t = text.lower()
    if any(kw in t for kw in DEV_CORE_KEYWORDS):
        return True
    if any(kw in t for kw in DEV_TECH_KEYWORDS):
        return True
    if any(kw in t for kw in DEV_UI_KEYWORDS):
        return True
    if "```" in t or "traceback" in t:
        return True
    return False


def _get_request_category(state: StateDict) -> str:
    if state.get("request_category"):
        return str(state["request_category"])
    try:
        from core.role_detector import detect_required_roles
        result = detect_required_roles(_resolve_request(state))
        value = getattr(getattr(result, "category", None), "value", None)
        if value:
            return str(value)
    except Exception:
        pass
    return "general"


def _current_task_and_role(state: StateDict) -> tuple[dict | None, str | None]:
    tasks = state.get("tasks") or []
    if not isinstance(tasks, list) or not tasks:
        return None, None

    current_task_id = state.get("current_task_id") or state.get("active_task_id")
    if current_task_id:
        for t in tasks:
            if isinstance(t, dict) and str(t.get("id") or "") == str(current_task_id):
                return t, t.get("role_required") or t.get("role")

    try:
        idx = int(state.get("current_task_index") or 0)
    except (TypeError, ValueError):
        idx = 0
    idx = max(0, min(idx, len(tasks) - 1))

    task = tasks[idx] if isinstance(tasks[idx], dict) else None
    if not task:
        return None, None
    return task, task.get("role_required") or task.get("role")


# ── data-driven role / keyword → engine maps ─────────────────
_ROLE_ENGINE_MAP: dict[str, str] = {
    "senior_frontend":         "react_engine",
    "senior_frontend_dev":     "react_engine",
    "frontend_engineer":       "react_engine",
    "react_engineer":          "react_engine",
    "web_engineer":            "react_engine",
    "senior_ui_engineer":      "react_engine",
    "senior_backend":          "node_engine",
    "senior_backend_dev":      "node_engine",
    "backend_engineer":        "node_engine",
    "nodejs_backend_engineer": "node_engine",
    "api_engineer":            "node_engine",
    "python_backend_engineer": "node_engine",
    "senior_api_engineer":     "node_engine",
    "senior_devops":           "devops_engine",
    "senior_devops_engineer":  "devops_engine",
    "devops_engineer":         "devops_engine",
    "aws_devops_engineer":     "devops_engine",
    "platform_engineer":       "devops_engine",
    "sre_engineer":            "devops_engine",
    "infra_engineer":          "devops_engine",
}

_KEYWORD_ENGINE_MAP: List[tuple[List[str], str]] = [
    (["flutter", "dart", "mobile_app"],                                               "flutter_engine"),
    (["react", "next.js", "nextjs", "vue", "angular", "frontend", "web_app", "web app"], "react_engine"),
    (["node", "express", "nestjs", "fastapi", "django", "flask", "backend", "api"],   "node_engine"),
    (["devops", "docker", "kubernetes", "terraform", "helm", "ansible", "sre", "cloud"], "devops_engine"),
]

_ENGINE_CODER_MAP: dict[str, str] = {
    "react_engine":  N.REACT_CODER,
    "node_engine":   N.NODE_CODER,
    "devops_engine": N.DEVOPS_CODER,
}

_CATEGORY_NODE_MAP: dict[str, str] = {
    "marketing":     N.MARKETING,
    "sales":         N.SALES,
    "finance":       N.FINANCE,
    "hr":            N.HR,
    "product":       N.PRODUCT_MANAGER,
    "project":       N.PRODUCT_MANAGER,
    "support":       N.SUPPORT,
    "documentation": N.DOC,
    "devops":        N.DEVOPS,
    "sre":           N.DEVOPS,
    "cloud":         N.DEVOPS,
    "database":      N.DEVOPS,
    "automation":    N.AUTOMATION,
    "performance":   N.AUTOMATION,
    "qa_testing":    N.QA,
    "security":      N.QA,
    "ux_design":     N.DESIGN,
    "ui_design":     N.DESIGN,
}


def _normalize_engine_name(engine: str) -> str:
    e = _safe_str(engine).lower().strip()
    if not e:
        return ""
    e = e.replace("-", "_")
    if e.endswith("engine") and not e.endswith("_engine"):
        e = e[:-6] + "_engine"
    return e


def _resolve_engine(state: StateDict) -> str:
    explicit = _normalize_engine_name(state.get("engine", ""))
    if explicit:
        return explicit

    _, role = _current_task_and_role(state)
    role_key = _safe_str(role).lower()
    if role_key in _ROLE_ENGINE_MAP:
        return _ROLE_ENGINE_MAP[role_key]

    hay = " ".join([
        _safe_str(state.get("domain") or state.get("project_type")).lower(),
        _safe_str(state.get("framework")).lower(),
        _resolve_request(state).lower(),
    ])
    for keywords, engine in _KEYWORD_ENGINE_MAP:
        if any(k in hay for k in keywords):
            return engine

    return "flutter_engine"


def _select_coder_node(state: StateDict, active_set: set[str] | None = None) -> str:
    active_set = active_set or set()
    engine = _normalize_engine_name(_resolve_engine(state))

    def _has(node: N) -> bool:
        return _has_node(state, node, active_set)

    coder_from_engine = _ENGINE_CODER_MAP.get(engine)
    if coder_from_engine and _has(coder_from_engine):
        _trace(N.SCHEDULER, state, f"→ {coder_from_engine} (engine={engine})")
        return coder_from_engine

    _trace(N.SCHEDULER, state, f"→ {N.CODER} (fallback, engine={engine or 'unknown'})")
    return N.CODER


# ============================================================
# PARTIAL BINDING  (replaces _with_active_nodes — no state mutation)
# ============================================================
def _bind(fn: Callable, active_set: set[str]) -> Callable[[StateDict], str]:
    try:
        sig = inspect.signature(fn)
        if "active_set" in sig.parameters:
            return partial(fn, active_set=active_set)
    except (ValueError, TypeError):
        pass
    return fn


# ============================================================
# CHECKPOINTS
# ============================================================
try:
    from core.checkpoint import checkpoint_node, CheckpointManager
    _CHECKPOINT_AVAILABLE = True
except ImportError:
    _CHECKPOINT_AVAILABLE = False

    def checkpoint_node(name, run_id: str = ""):
        def decorator(fn): return fn
        return decorator

    class CheckpointManager:
        @classmethod
        def from_state(cls, state): return cls()
        def save(self, *a, **k): pass


# ============================================================
# SELF-EVAL
# ============================================================
try:
    try:
        from engines.strategy_engine.nodes import self_eval_node as _self_eval_mod
    except KeyError:
        import importlib
        _self_eval_mod = importlib.import_module(
            "engines.strategy_engine.nodes.self_eval_node"
        )
    self_eval_node = _self_eval_mod.self_eval_node
    _real_route_after_self_eval = _self_eval_mod.route_after_self_eval
    _SELF_EVAL_AVAILABLE = True
except Exception:
    _SELF_EVAL_AVAILABLE = False
    def self_eval_node(state): return state
    def _real_route_after_self_eval(state): return "self_eval_pass"


def route_after_self_eval(state: StateDict, active_set: set[str] | None = None) -> str:
    action = _safe_str(_real_route_after_self_eval(state) or "self_eval_pass")

    if action == "self_eval_pass":
        quality = _safe_str(state.get("quality_mode") or "standard").lower()
        if quality == "high" and _has_node(state, N.QA, active_set):
            return N.QA
        return N.ANALYZE

    if action == "self_eval_warn":
        return N.VALIDATE if _has_node(state, N.VALIDATE, active_set) else N.ANALYZE

    if action == "self_eval_retry":
        return _select_coder_node(state, active_set)

    return N.ANALYZE


# ============================================================
# POST CODER HOOK
# ============================================================
try:
    try:
        from engines.strategy_engine.nodes import post_coder_hook_node as _post_coder_mod
    except KeyError:
        import importlib
        _post_coder_mod = importlib.import_module(
            "engines.strategy_engine.nodes.post_coder_hook_node"
        )
    _real_post_coder_hook_node = _post_coder_mod.post_coder_hook_node
    _POST_CODER_HOOK_AVAILABLE = True
except Exception:
    _real_post_coder_hook_node = None
    _POST_CODER_HOOK_AVAILABLE = False


def post_coder_hook_node(state: StateDict) -> dict:
    task, role = _current_task_and_role(state)
    engine     = _resolve_engine(state)
    model_name = state.get("current_model_name") or state.get("model_name") or "unknown-model"
    backend    = state.get("current_backend_name") or state.get("backend") or "unknown-backend"
    idx        = state.get("current_task_index", 0)
    title      = (task or {}).get("title") or (task or {}).get("name") or "(no title)"
    log.info(
        "post_coder_hook | task #%s | role=%s | title=%s | engine=%s | model=%s | backend=%s",
        idx, role or "n/a", title, engine, model_name, backend,
    )
    if _POST_CODER_HOOK_AVAILABLE and _real_post_coder_hook_node is not None:
        return _real_post_coder_hook_node(state)
    return dict(state)


# ============================================================
# INTAKE NODE
# ============================================================
try:
    try:
        from engines.strategy_engine.nodes import intake_node as _intake_mod
    except KeyError:
        import importlib
        _intake_mod = importlib.import_module(
            "engines.strategy_engine.nodes.intake_node"
        )
    intake_node = _intake_mod.intake_node
except Exception:
    def intake_node(state):
        return state


# ============================================================
# PHASE-SPECIFIC CODERS
# ============================================================
try:
    from engines.react_engine.react_coder_node import react_coder_node
except ImportError:
    def react_coder_node(state): return {"current_agent": N.REACT_CODER, "framework_used": "LangGraph/stub:react_coder"}

try:
    from engines.node_engine.node_coder_node import node_coder_node
except ImportError:
    def node_coder_node(state): return {"current_agent": N.NODE_CODER, "framework_used": "LangGraph/stub:node_coder"}

try:
    from engines.devops_engine.devops_coder_node import devops_coder_node
except ImportError:
    def devops_coder_node(state): return {"current_agent": N.DEVOPS_CODER, "framework_used": "LangGraph/stub:devops_coder"}


# ============================================================
# IMPORT HELPERS
# ============================================================
class GraphBuildError(RuntimeError):
    pass


def _import_node(module_path: str, fn_name: str, critical: bool = False):
    try:
        mod = importlib.import_module(module_path)
        return getattr(mod, fn_name)
    except (ImportError, AttributeError, KeyError) as e:
        msg = f"Node import failed: {module_path}.{fn_name} — {e}"
        if critical and STRICT_IMPORTS:
            raise GraphBuildError(msg) from e
        log.warning("%s  →  using passthrough stub", msg)
        def _stub(state: StateDict) -> dict:
            return {
                "current_agent": fn_name,
                "framework_used": f"LangGraph/stub:{fn_name}",
                **dict(state),
            }
        _stub.__name__ = fn_name
        return _stub


router_node              = _import_node(f"{_NODE_BASE}.router_node",              "router_node")
product_node             = _import_node(f"{_NODE_BASE}.product_node",             "product_node")
planner_node             = _import_node(f"{_NODE_BASE}.planner_node",             "planner_node",    critical=True)
architect_node           = _import_node(f"{_NODE_BASE}.architect_node",           "architect_node")
coder_node               = _import_node(f"{_NODE_BASE}.coder_node",               "coder_node",      critical=True)
# ── [FIX: DIAGNOSTIC] Confirm which function was actually imported for "coder" ──
print(f"[CODER IMPORT] resolved to → {coder_node.__name__} @ {getattr(coder_node, '__module__', '?')}")
validation_node          = _import_node(f"{_NODE_BASE}.validation_node",          "validation_node", critical=True)
analyze_node             = _import_node(f"{_NODE_BASE}.analyze_node",             "analyze_node")
debugger_node            = _import_node(f"{_NODE_BASE}.debug_node",               "debugger_node")
autogen_node             = _import_node(f"{_NODE_BASE}.autogen_node",             "autogen_node")
review_node              = _import_node(f"{_NODE_BASE}.review_node",              "review_node")
security_node            = _import_node(f"{_NODE_BASE}.security_node",            "security_node")
tester_node              = _import_node(f"{_NODE_BASE}.tester_node",              "tester_node")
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
# PASSTHROUGH FACTORY
# ============================================================
def _make_passthrough(name: str):
    def _passthrough(state: StateDict) -> dict:
        return {"current_agent": name, "framework_used": f"LangGraph/passthrough:{name}"}
    _passthrough.__name__ = f"passthrough_{name}"
    return _passthrough


# ============================================================
# ROUTING FUNCTIONS
# ============================================================

# ========= INTAKE ROUTING =========
def route_after_intake(state: StateDict, active_set: set[str] | None = None) -> str:
    active = set(state.get("active_nodes") or [])
    print("route_after_intake active =", active)   # keep for now

    def has(node: str) -> bool:
        return node in active or str(node) in active

    # Direct coder preference for dev tasks
    if has("coder"):
        print("[INTAKE] → CODER (coder present in active_nodes)")
        return N.CODER

    if has("router"):
        return N.ROUTER
    if has("planner"):
        return N.PLANNER
    if has("scheduler"):
        return N.SCHEDULER

    if has("validate"):
        return N.VALIDATE

    return N.ANALYZE


def route_after_router(state: StateDict, active_set: set[str] | None = None) -> str:
    category = _get_request_category(state)
    mode     = _resolve_mode(state)
    request  = _resolve_request(state).lower()
    pipeline = _resolve_pipeline(state)

    if pipeline in {"content_engine", "content", "doc"}:
        _trace(N.ROUTER, state, f"→ {N.DOC} (pipeline={pipeline})")
        return N.DOC

    if state.get("high_stakes_hitl") and not state.get("hitl_approved"):
        _trace(N.ROUTER, state, "→ human_review")
        return N.HUMAN_REVIEW

    if category in _CATEGORY_NODE_MAP:
        target = _CATEGORY_NODE_MAP[category]
        _trace(N.ROUTER, state, f"→ {target} (cat={category})")
        return target

    if mode in {"new", "feature"}:
        _trace(N.ROUTER, state, "→ product")
        return N.PRODUCT

    if mode in {"fix", "debug"}:
        target = N.PLANNER if _has_node(state, N.PLANNER, active_set) else N.DEBUGGER
        _trace(N.ROUTER, state, f"→ {target}")
        return target

    if category == "general" and not _looks_like_dev_request(request):
        _trace(N.ROUTER, state, "→ doc (non-dev general)")
        return N.DOC

    if _has_node(state, N.PLANNER, active_set):
        _trace(N.ROUTER, state, f"→ {N.PLANNER}")
        return N.PLANNER

    target = _select_coder_node(state, active_set)
    _trace(N.ROUTER, state, f"→ {target}")
    return target


def route_after_human_review(state: StateDict, active_set: set[str] | None = None) -> str:
    if state.get("hitl_approved"):
        pipeline = _resolve_pipeline(state)
        category = _get_request_category(state)
        if pipeline in {"content_engine", "content", "doc"}:
            return _CATEGORY_NODE_MAP.get(category, N.DOC)
        return N.PRODUCT if _resolve_mode(state) in {"new", "feature"} else N.PLANNER
    if state.get("needs_regeneration"):
        return N.PLANNER if _has_node(state, N.PLANNER, active_set) else _select_coder_node(state, active_set)
    return N.FAILED


def route_after_product(state: StateDict, active_set: set[str] | None = None) -> str:
    for node in (N.ARCHITECT, N.DESIGN, N.PLANNER):
        if _has_node(state, node, active_set):
            return node
    return _select_coder_node(state, active_set)


def route_after_architect(state: StateDict, active_set: set[str] | None = None) -> str:
    for node in (N.DESIGN, N.PLANNER):
        if _has_node(state, node, active_set):
            return node
    return _select_coder_node(state, active_set)


def route_after_design(state: StateDict, active_set: set[str] | None = None) -> str:
    if _has_node(state, N.PLANNER, active_set):
        return N.PLANNER
    return _select_coder_node(state, active_set)


def route_after_planner(state: StateDict, active_set: set[str] | None = None) -> str:
    if _has_node(state, N.SCHEDULER, active_set):
        _trace(N.PLANNER, state, "→ scheduler")
        return N.SCHEDULER
    target = _select_coder_node(state, active_set)
    _trace(N.PLANNER, state, f"→ {target}")
    return target


# ========== FIXED SCHEDULER ROUTING ==========
def _route_after_scheduler(state: StateDict, active_set: set[str] | None = None) -> str:
    tasks = state.get("tasks") or []
    if tasks:
        # Always go to coder when there are pending tasks
        return _select_coder_node(state, active_set)

    # No tasks: finalize
    status = _safe_str(state.get("build_status"))
    if status in {"scheduler_all_done", "scheduler_all_terminal"}:
        return N.VALIDATE if _has_node(state, N.VALIDATE, active_set) else N.ANALYZE
    return N.ANALYZE


def route_after_validate(state: StateDict, active_set: set[str] | None = None) -> str:
    warnings.warn(
        "route_after_validate() is deprecated (v7.0). "
        "validate has a fixed edge to self_eval in the graph. "
        "Use route_after_self_eval for post-validate routing. "
        "This function will be removed in v8.0.",
        DeprecationWarning,
        stacklevel=2,
    )
    errors    = state.get("errors") or []
    warnings_ = state.get("validation_warnings") or []
    if not errors and not warnings_:
        return N.SELF_EVAL
    return N.DEBUGGER if _has_node(state, N.DEBUGGER, active_set) else N.ANALYZE


def route_after_qa(state: StateDict, active_set: set[str] | None = None) -> str:
    return N.AUTOMATION if _has_node(state, N.AUTOMATION, active_set) else N.ANALYZE


def route_after_automation(state: StateDict, active_set: set[str] | None = None) -> str:
    return N.ANALYZE


def route_after_tester(state: StateDict, active_set: set[str] | None = None) -> str:
    return N.ANALYZE


def route_after_analyze(state: StateDict, active_set: set[str] | None = None) -> str:
    policy = RetryPolicy.from_state(state)
    errors = state.get("errors") or []
    try:
        score = float(state.get("quality_score") or 0)
    except (TypeError, ValueError):
        score = 0.0

    if not errors:
        for node in (N.REVIEW, N.SECURITY):
            if _has_node(state, node, active_set):
                return node
        return N.DOC

    if score >= 8 and _has_node(state, N.REVIEW, active_set):
        return N.REVIEW

    if policy.exhausted(state):
        return N.FAILED

    if policy.is_stagnated(state):
        if _has_node(state, N.AUTOGEN, active_set):
            return N.AUTOGEN
        if int(state.get("iteration") or 0) >= policy.max_iterations - 1:
            return N.FAILED

    if _has_node(state, N.DEBUGGER, active_set):
        return N.DEBUGGER
    if _has_node(state, N.REVIEW, active_set):
        return N.REVIEW
    return N.FAILED


def route_after_debugger(state: StateDict, active_set: set[str] | None = None) -> str:
    policy       = RetryPolicy.from_state(state)
    build_status = _safe_str(state.get("build_status") or "running")

    if policy.exhausted(state):
        return N.FAILED
    if build_status == "debug_stuck":
        return N.AUTOGEN if _has_node(state, N.AUTOGEN, active_set) else N.FAILED
    if build_status == "stagnated":
        return N.ANALYZE
    for node in (N.POST_CODER_HOOK, N.VALIDATE):
        if _has_node(state, node, active_set):
            return node
    return N.ANALYZE


def route_after_autogen(state: StateDict, active_set: set[str] | None = None) -> str:
    if _has_node(state, N.POST_CODER_HOOK, active_set):
        return N.POST_CODER_HOOK
    target = _select_coder_node(state, active_set)
    if _has_node(state, target, active_set):
        return target
    return N.VALIDATE if _has_node(state, N.VALIDATE, active_set) else N.ANALYZE


def route_after_review(state: StateDict, active_set: set[str] | None = None) -> str:
    for node in (N.SECURITY, N.DEVOPS, N.MARKETING):
        if _has_node(state, node, active_set):
            return node
    return N.DOC


def route_after_security(state: StateDict, active_set: set[str] | None = None) -> str:
    for node in (N.DEVOPS, N.MARKETING):
        if _has_node(state, node, active_set):
            return node
    return N.DOC


def route_after_devops(state: StateDict, active_set: set[str] | None = None) -> str:
    for node in (N.SRE, N.REVIEW):
        if _has_node(state, node, active_set):
            return node
    return N.DOC


def route_after_sre(state: StateDict, active_set: set[str] | None = None) -> str:
    return N.REVIEW if _has_node(state, N.REVIEW, active_set) else N.DOC


def route_after_doc(state: StateDict, active_set: set[str] | None = None) -> str:
    pipeline = _resolve_pipeline(state)
    return N.COMPLIANCE_REVIEWER if pipeline in {"doc", "content", "content_engine"} else "end"


def route_after_compliance_reviewer(state: StateDict, active_set: set[str] | None = None) -> str:
    return "end" if state.get("reviewer_approved") else N.HUMAN_REVIEW


# ============================================================
# FAILED NODE
# ============================================================
def failed_node(state: StateDict) -> dict:
    errors     = state.get("errors") or []
    iteration  = int(state.get("iteration") or 0)
    output_dir = state.get("output_dir") or state.get("project_path", "")
    log.error("Pipeline FAILED after %d iterations with %d errors.", iteration, len(errors))

    lines = (
        ["# Pipeline Failed\n\n",
         f"- Iterations: {iteration}\n",
         f"- Remaining errors: {len(errors)}\n\n",
         "## Remaining Errors\n\n"]
        + [f"{i}. {str(e)[:300]}\n" for i, e in enumerate(errors[:20], 1)]
    )
    if output_dir and os.path.isdir(output_dir):
        try:
            with open(os.path.join(output_dir, "PIPELINE_FAILED.md"), "w", encoding="utf-8") as f:
                f.writelines(lines)
        except OSError as exc:
            log.warning("Could not write PIPELINE_FAILED.md: %s", exc)

    return {"framework_used": "LangGraph/failed", "current_agent": N.FAILED, "done": False}


# ============================================================
# NODE REGISTRY
# ============================================================
_ALL_NODES: List[str] = [
    N.INTAKE, N.ROUTER,
    N.PRODUCT, N.ARCHITECT, N.DESIGN, N.PLANNER,
    N.SCHEDULER,
    N.CODER, N.REACT_CODER, N.NODE_CODER, N.DEVOPS_CODER,
    N.POST_CODER_HOOK, N.VALIDATE, N.SELF_EVAL,
    N.QA, N.AUTOMATION, N.TESTER,
    N.ANALYZE, N.DEBUGGER, N.AUTOGEN,
    N.REVIEW, N.SECURITY, N.DEVOPS, N.SRE,
    N.MARKETING, N.DOC,
    N.SALES, N.HR, N.PRODUCT_MANAGER, N.SUPPORT,
    N.HUMAN_REVIEW, N.COMPLIANCE_REVIEWER, N.FINANCE,
]

# ============================================================
# ── FIX (ROOT CAUSE): All keys are plain strings, NOT N.ENUM values.
#    Previously keys were N.CODER (enum) but fn(name) received "coder"
#    (plain string). Even though N.CODER == "coder" is True, Python
#    dict.__getitem__ can fail on mixed key types in some enum builds.
#    Plain string keys guarantee the lookup always works.
# ============================================================
_NODE_FN_MAP: dict[str, Any] = {
    "intake":              intake_node,
    "router":              router_node,
    "product":             product_node,
    "architect":           architect_node,
    "design":              design_node,
    "planner":             planner_node,
    "scheduler":           task_scheduler_node,
    "coder":               coder_node,
    "react_coder":         react_coder_node,
    "node_coder":          node_coder_node,
    "devops_coder":        devops_coder_node,
    "post_coder_hook":     post_coder_hook_node,
    "self_eval":           self_eval_node,
    "validate":            validation_node,
    "qa":                  qa_node,
    "automation":          automation_node,
    "tester":              tester_node,
    "analyze":             analyze_node,
    "debugger":            debugger_node,
    "autogen":             autogen_node,
    "review":              review_node,
    "security":            security_node,
    "devops":              devops_node,
    "sre":                 sre_node,
    "marketing":           marketing_node,
    "doc":                 doc_node,
    "sales":               sales_node,
    "hr":                  hr_node,
    "product_manager":     product_manager_node,
    "support":             support_node,
    "human_review":        human_review_node,
    "compliance_reviewer": compliance_reviewer_node,
    "finance":             finance_node,
    "failed":              failed_node,
}

_CHECKPOINT_NODES: set[str] = {
    N.INTAKE, N.PLANNER, N.SCHEDULER,
    N.CODER, N.REACT_CODER, N.NODE_CODER, N.DEVOPS_CODER,
    N.POST_CODER_HOOK, N.VALIDATE, N.SELF_EVAL, N.REVIEW,
}

# Special marker used in edge_config to mean "END of graph"
END_PLACEHOLDER = object()

# ============================================================
# EDGE CONFIG — split into 3 logical groups
# ============================================================
def upstream_edges(r: dict, coders: dict) -> dict:
    return {
        # router upstream
        N.ROUTER: {
            r["router"]: N.ROUTER,
            N.HUMAN_REVIEW: N.HUMAN_REVIEW,
            N.PRODUCT: N.PRODUCT,
            N.ARCHITECT: N.ARCHITECT,
            N.PLANNER: N.PLANNER,
            N.DEBUGGER: N.DEBUGGER,
            N.DESIGN: N.DESIGN,
            N.MARKETING: N.MARKETING,
            N.SALES: N.SALES,
            N.FINANCE: N.FINANCE,
            N.HR: N.HR,
            N.PRODUCT_MANAGER: N.PRODUCT_MANAGER,
            N.SUPPORT: N.SUPPORT,
            N.DEVOPS: N.DEVOPS,
            N.QA: N.QA,
            N.AUTOMATION: N.AUTOMATION,
            N.DOC: N.DOC,
            **coders,
        },
        # human_review upstream
        N.HUMAN_REVIEW: {
            r["human"]: N.HUMAN_REVIEW,
            N.PRODUCT: N.PRODUCT,
            N.PLANNER: N.PLANNER,
            N.SALES: N.SALES,
            N.FINANCE: N.FINANCE,
            N.MARKETING: N.MARKETING,
            N.HR: N.HR,
            N.DOC: N.DOC,
            N.FAILED: N.FAILED,
            **coders,
        },
        # product upstream
        N.PRODUCT: {
            r["product"]: N.PRODUCT,
            N.ARCHITECT: N.ARCHITECT,
            N.DESIGN: N.DESIGN,
            N.PLANNER: N.PLANNER,
            **coders,
        },
        # architect upstream
        N.ARCHITECT: {
            r["arch"]: N.ARCHITECT,
            N.DESIGN: N.DESIGN,
            N.PLANNER: N.PLANNER,
            **coders,
        },
        # design upstream
        N.DESIGN: {
            r["design"]: N.DESIGN,
            N.PLANNER: N.PLANNER,
            **coders,
        },
        # planner upstream
        N.PLANNER: {
            r["planner"]: N.PLANNER,
            N.SCHEDULER: N.SCHEDULER,
            **coders,
        },
        # scheduler upstream
        N.SCHEDULER: {
            r["scheduler"]: N.SCHEDULER,
            N.VALIDATE: N.VALIDATE,
            N.ANALYZE: N.ANALYZE,
            **coders,
        },
    }


def quality_edges(r: dict, coders: dict) -> dict:
    return {
        N.SELF_EVAL: {
            r["self"]: N.SELF_EVAL,
            **coders,
            N.QA: N.QA,
            N.AUTOMATION: N.AUTOMATION,
            N.TESTER: N.TESTER,
            N.ANALYZE: N.ANALYZE,
            N.DEBUGGER: N.DEBUGGER,
        },
        N.QA: {
            r["qa"]: N.QA,
            N.AUTOMATION: N.AUTOMATION,
            N.ANALYZE: N.ANALYZE,
        },
        N.AUTOMATION: {
            r["automation"]: N.AUTOMATION,
            N.ANALYZE: N.ANALYZE,
        },
        N.TESTER: {
            r["tester"]: N.TESTER,
            N.ANALYZE: N.ANALYZE,
        },
        N.ANALYZE: {
            r["analyze"]: N.ANALYZE,
            N.REVIEW: N.REVIEW,
            N.SECURITY: N.SECURITY,
            N.DEBUGGER: N.DEBUGGER,
            N.AUTOGEN: N.AUTOGEN,
            N.DOC: N.DOC,
            N.FAILED: N.FAILED,
        },
        N.DEBUGGER: {
            r["debugger"]: N.DEBUGGER,
            N.POST_CODER_HOOK: N.POST_CODER_HOOK,
            N.VALIDATE: N.VALIDATE,
            N.ANALYZE: N.ANALYZE,
            N.AUTOGEN: N.AUTOGEN,
            N.FAILED: N.FAILED,
        },
        N.AUTOGEN: {
            r["autogen"]: N.AUTOGEN,
            N.POST_CODER_HOOK: N.POST_CODER_HOOK,
            N.VALIDATE: N.VALIDATE,
            N.ANALYZE: N.ANALYZE,
            **coders,
        },
    }


def downstream_edges(r: dict, coders: dict) -> dict:
    return {
        N.REVIEW: {
            r["review"]: N.SECURITY,
            N.SECURITY: N.SECURITY,
            N.DEVOPS: N.DEVOPS,
            N.MARKETING: N.MARKETING,
            N.DOC: N.DOC,
        },
        N.SECURITY: {
            r["security"]: N.DEVOPS,
            N.DEVOPS: N.DEVOPS,
            N.MARKETING: N.MARKETING,
            N.DOC: N.DOC,
        },
        N.DEVOPS: {
            r["devops"]: N.SRE,
            N.SRE: N.SRE,
            N.REVIEW: N.REVIEW,
            N.DOC: N.DOC,
        },
        N.SRE: {
            r["sre"]: N.REVIEW,
            N.REVIEW: N.REVIEW,
            N.DOC: N.DOC,
        },
        N.DOC: {
            r["doc"]: N.COMPLIANCE_REVIEWER,
            N.COMPLIANCE_REVIEWER: END_PLACEHOLDER,
        },
        N.COMPLIANCE_REVIEWER: {
            r["compliance"]: END_PLACEHOLDER,
            N.HUMAN_REVIEW: N.HUMAN_REVIEW,
        },
    }


# -----------------------------------------------------------------------------
# Binding helper
# -----------------------------------------------------------------------------

def bind_fn(fn: Callable, activeset: set[str]) -> Callable[[StateDict], str]:
    """Bind activeset into routing functions that accept it."""
    try:
        sig = inspect.signature(fn)
        if "activeset" in sig.parameters:
            return partial(fn, activeset=activeset)
    except (ValueError, TypeError):
        pass
    return fn

# ============================================================
# GRAPH BUILDER
# ============================================================
def make_edge_config(r: dict) -> dict:
    coders = {
        N.CODER:        N.CODER,
        N.REACT_CODER:  N.REACT_CODER,
        N.NODE_CODER:   N.NODE_CODER,
        N.DEVOPS_CODER: N.DEVOPS_CODER,
    }
    out = {}
    out.update(upstream_edges(r, coders))
    out.update(quality_edges(r, coders))
    out.update(downstream_edges(r, coders))
    return out


def build_graph(active_nodes: List[str] | None = None, run_id: str = "") -> Any:
    from langgraph.graph import StateGraph, END

    active_list = _normalize_active_nodes(active_nodes) or [n.value for n in N]
    active_set: set[str] = set(active_list)
    rid = _safe_str(run_id) or _CURRENT_RUN_ID

    def fn(name: str) -> Callable:
        node_fn = _NODE_FN_MAP.get(name, _make_passthrough(name))

        # ── [FIX: DIAGNOSTIC] One-line registry check ──────────────────────
        # Prints which function is actually wired to each node name.
        # Remove this block once you confirm coder_node is being called.
        if name == "coder":
            print(f"[FN REGISTRY] coder → {node_fn.__name__} @ {getattr(node_fn, '__module__', '?')}")
        # ───────────────────────────────────────────────────────────────────

        if name in active_set and name in _CHECKPOINT_NODES and rid and _CHECKPOINT_AVAILABLE:
            node_fn = checkpoint_node(name, rid)(node_fn)
        return node_fn

    g: StateGraph = StateGraph(BuildState)

    # ── BUG FIX 1: Add ALL nodes from enum, not just active ones.
    # Fixed edges reference every node — adding only active nodes
    # causes "Node X not found" errors at compile time.
    registered: set[str] = set()
    for nodename in [n.value for n in N]:
        if nodename not in registered:
            g.add_node(nodename, fn(nodename))
            registered.add(nodename)

    # Entry point — force CODER for dev task pipelines
    if N.CODER in active_set and N.ROUTER not in active_set and N.PLANNER not in active_set:
        entry = N.CODER
        print(f"[GRAPH BUILD] Forcing direct start at {N.CODER} for dev task")
    elif N.INTAKE in active_set:
        entry = N.INTAKE
    elif N.ROUTER in active_set:
        entry = N.ROUTER
    else:
        entry = next((n for n in N if n in active_set), N.PLANNER)

    g.set_entry_point(entry)

    # Fixed edges
    g.add_edge(N.CODER,        N.POST_CODER_HOOK)
    g.add_edge(N.REACT_CODER,  N.POST_CODER_HOOK)
    g.add_edge(N.NODE_CODER,   N.POST_CODER_HOOK)
    g.add_edge(N.DEVOPS_CODER, N.POST_CODER_HOOK)
    g.add_edge(N.POST_CODER_HOOK, N.VALIDATE)
    g.add_edge(N.VALIDATE,     N.SELF_EVAL)
    g.add_edge(N.SALES,        N.DOC)
    g.add_edge(N.FINANCE,      N.DOC)
    g.add_edge(N.HR,           N.DOC)
    g.add_edge(N.PRODUCT_MANAGER, N.PRODUCT)
    g.add_edge(N.SUPPORT,      N.DOC)
    g.add_edge(N.MARKETING,    N.DOC)
    g.add_edge(N.FAILED,       END)

    # Intake conditional (only when INTAKE is the entry point)
    if N.INTAKE in active_set:
        g.add_conditional_edges(
            N.INTAKE,
            route_after_intake,
            {
                N.ROUTER:       N.ROUTER,
                N.CODER:        N.CODER,
                N.REACT_CODER:  N.REACT_CODER,
                N.NODE_CODER:   N.NODE_CODER,
                N.DEVOPS_CODER: N.DEVOPS_CODER,
                N.PLANNER:      N.PLANNER,
                N.VALIDATE:     N.VALIDATE,
            },
        )

    # Bound routing functions
    r = {
        "router":     route_after_router,
        "human":      route_after_human_review,
        "product":    route_after_product,
        "arch":       route_after_architect,
        "design":     route_after_design,
        "planner":    route_after_planner,
        "scheduler":  _route_after_scheduler,
        "self":       route_after_self_eval,
        "qa":         route_after_qa,
        "automation": route_after_automation,
        "tester":     route_after_tester,
        "analyze":    route_after_analyze,
        "debugger":   route_after_debugger,
        "autogen":    route_after_autogen,
        "review":     route_after_review,
        "security":   route_after_security,
        "devops":     route_after_devops,
        "sre":        route_after_sre,
        "doc":        route_after_doc,
        "compliance": route_after_compliance_reviewer,
    }
    bound_r = {k: _bind(v, active_set) for k, v in r.items()}

    source_key_map: dict = {
        N.ROUTER:              "router",
        N.HUMAN_REVIEW:        "human",
        N.PRODUCT:             "product",
        N.ARCHITECT:           "arch",
        N.DESIGN:              "design",
        N.PLANNER:             "planner",
        N.SCHEDULER:           "scheduler",
        N.SELF_EVAL:           "self",
        N.QA:                  "qa",
        N.AUTOMATION:          "automation",
        N.TESTER:              "tester",
        N.ANALYZE:             "analyze",
        N.DEBUGGER:            "debugger",
        N.AUTOGEN:             "autogen",
        N.REVIEW:              "review",
        N.SECURITY:            "security",
        N.DEVOPS:              "devops",
        N.SRE:                 "sre",
        N.DOC:                 "doc",
        N.COMPLIANCE_REVIEWER: "compliance",
    }

    edge_config = make_edge_config(bound_r)

    for source, raw_targets in edge_config.items():
        if source == N.INTAKE:
            continue
        key = source_key_map.get(source)
        if not key or key not in bound_r:
            continue
        # ── BUG FIX 2: upstream_edges stores the bound fn as a dict key.
        # Filter ALL callable keys or it corrupts add_conditional_edges.
        resolved = {
            k: (END if v is END_PLACEHOLDER else v)
            for k, v in raw_targets.items()
            if not callable(k)
        }
        if not resolved:
            continue
        g.add_conditional_edges(source, bound_r[key], resolved)

    log.info("Graph compiled | nodes=%d | entry=%s | version=%s", len(active_set), entry, GRAPH_VERSION)
    return g.compile()


# ============================================================
# GRAPH CACHE
# ============================================================
def get_graph_for_nodes(active_nodes: List[str], run_id: str = "") -> Any:
    key = (
        tuple(sorted(_normalize_active_nodes(active_nodes))),
        _safe_str(run_id or _CURRENT_RUN_ID),
        GRAPH_VERSION,
    )
    if key not in _graph_cache:
        _graph_cache[key] = build_graph(active_nodes, run_id=run_id)
    return _graph_cache[key]


# ============================================================
# LAZY DEFAULT GRAPH
# ============================================================
class _LazyCompiledGraph:
    def __init__(self, factory: Callable[[], Any]):
        self._factory = factory
        self._graph   = None

    def _ensure(self):
        if self._graph is None:
            self._graph = self._factory()
        return self._graph

    def __getattr__(self, item):
        return getattr(self._ensure(), item)

    def __call__(self, *args, **kwargs):
        return self._ensure()(*args, **kwargs)


langgraph_app = _LazyCompiledGraph(lambda: build_graph(_ALL_NODES))
langgraphapp  = langgraph_app


# ============================================================
# SPECIALIZED GRAPH BUILDERS
# ============================================================
def _dev_nodes(*extras: str) -> List[str]:
    return [
        N.INTAKE, N.ROUTER,
        N.PRODUCT, N.ARCHITECT, N.DESIGN, N.PLANNER, N.SCHEDULER,
        N.CODER, N.REACT_CODER, N.NODE_CODER, N.DEVOPS_CODER,
        N.POST_CODER_HOOK, N.VALIDATE, N.SELF_EVAL,
        N.QA, N.AUTOMATION, N.TESTER,
        N.ANALYZE, N.DEBUGGER, N.AUTOGEN,
        N.REVIEW, N.SECURITY, N.DEVOPS, N.SRE,
        N.MARKETING, N.DOC,
        *extras,
    ]


def build_company_graph()     -> Any: return build_graph(_ALL_NODES)
def build_development_graph() -> Any: return build_graph(_dev_nodes())
def build_react_graph()       -> Any: return build_graph(_dev_nodes())
def build_node_graph()        -> Any: return build_graph(_dev_nodes())
def build_devops_graph()      -> Any: return build_graph(_dev_nodes())

def build_qa_graph() -> Any:
    return build_graph([
        N.INTAKE, N.ROUTER, N.PLANNER, N.SCHEDULER,
        N.CODER, N.REACT_CODER, N.NODE_CODER, N.DEVOPS_CODER,
        N.POST_CODER_HOOK, N.VALIDATE, N.SELF_EVAL,
        N.QA, N.AUTOMATION, N.TESTER,
        N.ANALYZE, N.DEBUGGER, N.DOC,
    ])

def build_design_graph() -> Any:
    return build_graph([N.INTAKE, N.ROUTER, N.DESIGN, N.PLANNER, N.SCHEDULER, N.DOC])

def build_business_graph() -> Any:
    return build_graph([
        N.INTAKE, N.ROUTER, N.HUMAN_REVIEW,
        N.SALES, N.HR, N.FINANCE, N.PRODUCT_MANAGER,
        N.MARKETING, N.DOC, N.COMPLIANCE_REVIEWER,
    ])

def validate_state_keys(state: StateDict) -> list[str]:
    known = set(BuildState.__annotations__.keys())
    return [k for k in state if k not in known]


# ============================================================
# PUBLIC API
# ============================================================
__all__ = [
    "build_graph", "get_graph_for_nodes",
    "build_company_graph", "build_development_graph",
    "build_react_graph", "build_node_graph",
    "build_qa_graph", "build_devops_graph",
    "build_design_graph", "build_business_graph",
    "langgraph_app", "langgraphapp",
    "set_run_id", "GRAPH_VERSION",
    "N", "BuildState", "RetryPolicy",
    "route_after_intake",   "route_after_router",
    "route_after_human_review", "route_after_product",
    "route_after_architect","route_after_design",
    "route_after_planner",  "route_after_validate",
    "route_after_qa",       "route_after_automation",
    "route_after_tester",   "route_after_analyze",
    "route_after_debugger", "route_after_autogen",
    "route_after_review",   "route_after_security",
    "route_after_devops",   "route_after_sre",
    "route_after_doc",      "route_after_compliance_reviewer",
    "route_after_self_eval",
]
