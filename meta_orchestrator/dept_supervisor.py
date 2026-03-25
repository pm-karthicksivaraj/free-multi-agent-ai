# ============================================================
# meta_orchestrator/dept_supervisor.py — v1
#
# The "Team Lead" agent for each dept session.
#
# Responsibilities:
#   1. Receive raw user request (may be multi-task)
#   2. Call LLM once to decompose into sub-tasks
#   3. Detect dependencies between sub-tasks
#   4. Build TaskNode list with priorities + pipelines
#   5. Load into DeptBlackboard.dag via add_many()
#
# Design principles:
#   - ONE LLM call only (cheap, fast, qwen3:8b)
#   - Falls back to single-task if decomposition fails
#   - Never crashes the session — always returns ≥1 task
#   - Pipeline per task chosen from DEPT_PIPELINE_MAP
#     (imported from dept_pipelines.py in project root)
#
# Called by:
#   dept_session.py → after user types request
# ============================================================
from __future__ import annotations

import json
import os
import re
import sys
import traceback
from typing import Any, Dict, List, Optional, Tuple

# ── Path setup ────────────────────────────────────────────────
_HERE        = os.path.dirname(os.path.abspath(__file__))
_PROJECT_ROOT = os.path.abspath(os.path.join(_HERE, ".."))
for _p in (_PROJECT_ROOT, _HERE):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from meta_orchestrator.task_dag import TaskDAG, TaskNode, TaskStatus
from meta_orchestrator.dept_blackboard import DeptBlackboard


# ── Logging helper ────────────────────────────────────────────

def _log(msg: str) -> None:
    try:
        from core.utils import log_to_file
        log_to_file(f"[dept_supervisor] {msg}")
    except Exception:
        pass


# ── LLM helper ────────────────────────────────────────────────

def _get_llm():
    """
    Supervisor uses qwen3:8b (reasoning model).
    Falls back to qwen2.5-coder if not available.
    """
    try:
        from llm_config import qwen3_8b
        return qwen3_8b
    except ImportError:
        try:
            from llm_config import qwen25_coder
            return qwen25_coder
        except ImportError as e:
            raise RuntimeError(f"dept_supervisor: no LLM available: {e}") from e


# ── Pipeline map ──────────────────────────────────────────────

def _get_pipeline_map() -> Dict[str, List[str]]:
    try:
        from dept_pipelines import DEPT_PIPELINE_MAP
        return DEPT_PIPELINE_MAP
    except ImportError:
        # Minimal fallback so supervisor never crashes
        return {
            "flutter":   ["product", "planner", "coder", "validate", "doc"],
            "python":    ["product", "planner", "coder", "validate", "doc"],
            "devops":    ["product", "planner", "coder", "validate"],
            "data":      ["product", "planner", "coder", "analyze"],
            "ml":        ["product", "planner", "coder", "analyze", "doc"],
            "marketing": ["product", "department", "doc"],
            "finance":   ["product", "department", "doc"],
            "hr":        ["product", "department", "doc"],
            "sales":     ["product", "department", "doc"],
            "security":  ["product", "planner", "coder", "validate"],
            "content":   ["product", "department", "doc"],
            "support":   ["product", "department", "doc"],
        }


# ── Token estimator ───────────────────────────────────────────

_TOKEN_HINTS: Dict[str, int] = {
    "report":     3000,
    "template":   1500,
    "plan":       2500,
    "strategy":   2800,
    "analysis":   2500,
    "dashboard":  2000,
    "script":     2000,
    "policy":     2000,
    "email":      800,
    "summary":    1000,
    "invoice":    1200,
    "budget":     2200,
    "forecast":   2500,
    "model":      3500,
    "api":        2800,
    "app":        3500,
    "test":       1500,
    "doc":        1500,
    "readme":     1000,
}

def _estimate_tokens(sub_task: str) -> int:
    low = sub_task.lower()
    for kw, est in _TOKEN_HINTS.items():
        if kw in low:
            return est
    return 1500   # default


# ── Priority heuristic ────────────────────────────────────────

def _assign_priority(sub_task: str, dependencies: List[str]) -> int:
    """
    Priority 1 = blocking (other tasks depend on this — run first).
    Priority 2 = normal independent task.
    Priority 3 = post-processing / merging / packaging.
    """
    if dependencies:
        return 3   # depends on others → post-process
    low = sub_task.lower()
    if any(k in low for k in ("data", "fetch", "load", "collect", "extract")):
        return 1   # data gathering → blocking, run first
    if any(k in low for k in ("package", "bundle", "merge", "compile", "combine")):
        return 3
    return 2


# ── Decomposition prompt ──────────────────────────────────────

_DECOMPOSE_PROMPT = """\
You are a Department Team Lead AI. Your job is to analyze a user request
and decompose it into a MINIMAL set of independent sub-tasks.

DEPT CONTEXT:
  Department   : {dept}
  Model        : {model}
  Project mode : {project_mode}

USER REQUEST:
{request}

COMPLEXITY RULES (follow strictly):
- "simple", "basic", "counter", "demo", "hello world", "example" → EXACTLY 1 task
- Single clear feature request → 1 task
- 2–3 distinct features → max 2–3 tasks
- Large multi-feature app → max 4 tasks
- NEVER exceed 4 tasks unless the user listed 5+ explicit distinct features

SCAFFOLD NOTE:
{scaffold_note}

INSTRUCTIONS:
1. Identify each distinct deliverable in the request.
2. If the request is a single task or simple, return exactly 1 sub-task.
3. For multiple tasks, identify which can run in PARALLEL (no dependency)
   and which must run AFTER another (has dependency).
4. A "merger" task that combines outputs should always depend on ALL
   other tasks and have priority 3.
5. Keep sub_task descriptions SHORT and ACTION-ORIENTED.
   Good:  "Implement counter increment/decrement with Provider state management"
   Bad:   "I need you to please create a counter"

OUTPUT FORMAT — respond with ONLY valid JSON, nothing else:
{{
  "tasks": [
    {{
      "id": "t1",
      "sub_task": "<short action-oriented description>",
      "dependencies": [],
      "priority": 1,
      "estimated_tokens": 2500
    }}
  ]
}}

RULES:
- Return ONLY the JSON block above — no explanation, no markdown fences
- Every task id must be unique (t1, t2, t3 ...)
- dependencies must reference valid task ids in the same list
- priority: 1=blocking/data-gather, 2=normal, 3=post-process/merge
- estimated_tokens: realistic token count for that sub-task output
- Max 4 tasks — if request needs more, group related items
- Simple/basic/demo/counter requests: return EXACTLY 1 task
"""


# ── Complexity detector ───────────────────────────────────────

_SIMPLE_KEYWORDS = frozenset([
    "simple", "basic", "counter", "demo", "example",
    "hello world", "hello", "test", "sample", "minimal",
    "small", "quick", "starter", "trial",
])

_SCAFFOLD_KEYWORDS = frozenset([
    "create project", "project structure", "flutter create",
    "npm init", "pub get", "setup", "initializ", "scaffold",
    "folder structure", "pubspec", "package.json",
])

def _is_simple_request(request: str) -> bool:
    """Returns True if the request is clearly simple/basic."""
    low = request.lower()
    return any(kw in low for kw in _SIMPLE_KEYWORDS)

def _max_tasks_for_request(request: str) -> int:
    """Returns the maximum number of tasks appropriate for this request."""
    low = request.lower()
    if any(kw in low for kw in _SIMPLE_KEYWORDS):
        return 1
    # Count feature indicators
    feature_words = ["implement", "add", "create", "build", "integrate",
                     "design", "write", "generate", "setup", "configure"]
    count = sum(1 for w in feature_words if w in low)
    if count <= 1:
        return 1
    if count <= 3:
        return 3
    return 4   # hard cap regardless of request complexity

def _build_scaffold_note(project_mode: str) -> str:
    """Build the scaffold note injected into the decompose prompt."""
    if project_mode == "new":
        return (
            "Project scaffold has already been run (flutter create / npm init / etc.).\n"
            "  DO NOT generate tasks for project setup, structure, or configuration files.\n"
            "  ONLY generate tasks for the features/logic the user asked for."
        )
    if project_mode == "existing":
        return (
            "This is an EXISTING project. The codebase already exists.\n"
            "  DO NOT redesign the architecture.\n"
            "  ONLY generate tasks for the changes/additions requested."
        )
    return "No special scaffold context."

def _extract_json(raw: str) -> Optional[Dict[str, Any]]:
    """
    Extract JSON from LLM output robustly.
    Handles: raw JSON, markdown fences, trailing text.
    """
    # Try raw parse first
    try:
        return json.loads(raw.strip())
    except json.JSONDecodeError:
        pass

    # Try extracting from markdown fence
    fence = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", raw, re.DOTALL)
    if fence:
        try:
            return json.loads(fence.group(1))
        except json.JSONDecodeError:
            pass

    # Try extracting first { ... } block
    brace = re.search(r"\{.*\}", raw, re.DOTALL)
    if brace:
        try:
            return json.loads(brace.group(0))
        except json.JSONDecodeError:
            pass

    return None


# ── Task builder ──────────────────────────────────────────────

def _build_task_nodes(
    raw_tasks:    List[Dict[str, Any]],
    dept:         str,
    pipeline_map: Dict[str, List[str]],
) -> List[TaskNode]:
    """
    Convert raw LLM JSON task dicts into TaskNode objects.
    Maps LLM-generated IDs (t1, t2…) to real uuid hex IDs.
    Resolves dependency references accordingly.
    """
    pipeline = pipeline_map.get(dept, pipeline_map.get("generic",
                                ["product", "department", "doc"]))

    # Map LLM task ids (t1, t2…) → real TaskNode ids
    id_map: Dict[str, str] = {}
    nodes: List[TaskNode] = []

    # First pass — create nodes, assign real IDs
    for raw in raw_tasks:
        node = TaskNode(
            sub_task         = str(raw.get("sub_task", "unnamed task")),
            dept             = dept,
            sub_pipeline     = pipeline,
            dependencies     = [],          # filled in second pass
            priority         = int(raw.get("priority", 2)),
            estimated_tokens = int(raw.get("estimated_tokens",
                                  _estimate_tokens(raw.get("sub_task", "")))),
        )
        llm_id = str(raw.get("id", f"t{len(nodes)+1}"))
        id_map[llm_id] = node.id
        nodes.append(node)

    # Second pass — resolve dependency IDs
    for raw, node in zip(raw_tasks, nodes):
        raw_deps = raw.get("dependencies", [])
        real_deps = [id_map[d] for d in raw_deps if d in id_map]
        node.dependencies = real_deps

        # Override priority if dependencies present
        if real_deps and node.priority < 3:
            node.priority = 3

    return nodes


# ── Fallback — single task ────────────────────────────────────

def _single_task_fallback(
    request:      str,
    dept:         str,
    pipeline_map: Dict[str, List[str]],
) -> List[TaskNode]:
    """
    Used when LLM decomposition fails or returns invalid JSON.
    Wraps the entire request as one TaskNode.
    """
    pipeline = pipeline_map.get(dept, ["product", "department", "doc"])
    return [TaskNode(
        sub_task         = request[:120],
        dept             = dept,
        sub_pipeline     = pipeline,
        dependencies     = [],
        priority         = 2,
        estimated_tokens = _estimate_tokens(request),
    )]


# ══════════════════════════════════════════════════════════════
# PUBLIC API
# ══════════════════════════════════════════════════════════════

class DeptSupervisor:
    """
    Team Lead agent for a dept session.

    Usage:
        supervisor = DeptSupervisor(dept="finance", model="qwen3:8b")
        supervisor.decompose(request, blackboard)
        # blackboard.dag now populated and ready
    """

    def __init__(self, dept: str, model: str) -> None:
        self.dept         = dept
        self.model        = model
        self.pipeline_map = _get_pipeline_map()

    def decompose(
        self,
        request:      str,
        blackboard:   DeptBlackboard,
        project_mode: str = "new",
    ) -> List[TaskNode]:
        """
        Main entry point.

        1. Calls LLM with decompose prompt (complexity-aware).
        2. Parses JSON → TaskNode list.
        3. Enforces task cap based on request complexity.
        4. Loads into blackboard.dag.
        5. Returns the task list for display.

        Never raises — falls back to single task on any error.
        """
        _log(f"decompose START | dept={self.dept} "
             f"request_len={len(request)} mode={project_mode}")

        # Detect complexity before calling LLM
        max_tasks     = _max_tasks_for_request(request)
        scaffold_note = _build_scaffold_note(project_mode)
        is_simple     = _is_simple_request(request)

        _log(f"complexity: max_tasks={max_tasks} is_simple={is_simple}")

        try:
            from core.model_manager import switch_for_agent
            switch_for_agent("planner")
        except Exception:
            pass

        tasks: List[TaskNode] = []

        try:
            llm    = _get_llm()
            prompt = _DECOMPOSE_PROMPT.format(
                dept          = self.dept,
                model         = self.model,
                project_mode  = project_mode,
                scaffold_note = scaffold_note,
                request       = request[:2000],
            )

            result  = llm.call(prompt)
            raw_out = getattr(result, "content", str(result)) or ""

            _log(f"LLM decompose output: {len(raw_out)} chars")

            parsed = _extract_json(raw_out)

            if parsed and "tasks" in parsed and isinstance(parsed["tasks"], list):
                raw_tasks = parsed["tasks"]

                # Enforce complexity cap — trim excess tasks
                if len(raw_tasks) > max_tasks:
                    _log(
                        f"trimming {len(raw_tasks)} tasks → {max_tasks} "
                        f"(complexity cap)"
                    )
                    blackboard.warn(
                        f"Request complexity: capped at {max_tasks} task(s) "
                        f"(LLM suggested {len(raw_tasks)})"
                    )
                    raw_tasks = raw_tasks[:max_tasks]

                # Sanity check
                if 1 <= len(raw_tasks) <= 6:
                    tasks = _build_task_nodes(
                        raw_tasks, self.dept, self.pipeline_map
                    )
                    _log(f"decomposed into {len(tasks)} tasks")
                else:
                    _log(f"suspicious task count {len(raw_tasks)} → fallback")
                    blackboard.warn(
                        f"Decomposition returned {len(raw_tasks)} tasks — "
                        "using single-task fallback"
                    )

            else:
                _log("JSON parse failed → single task fallback")
                blackboard.warn(
                    "Could not parse task decomposition — running as single task"
                )

        except Exception as e:
            tb = traceback.format_exc()
            _log(f"decompose EXCEPTION: {tb}")
            blackboard.warn(f"Supervisor error: {e} — single task fallback")

        finally:
            try:
                from core.model_manager import eject_after_agent
                eject_after_agent("planner")
            except Exception:
                pass

        # Always ensure we have at least 1 task
        if not tasks:
            tasks = _single_task_fallback(request, self.dept, self.pipeline_map)

        # Load into blackboard DAG
        blackboard.load_tasks(tasks)

        _log(f"decompose END | {len(tasks)} tasks loaded into blackboard")
        return tasks

    def display_plan(self, tasks: List[TaskNode]) -> None:
        """Print planned tasks to terminal before execution starts."""
        print("\n  ╔══════════════════════════════════════════╗")
        print(f"  ║  DEPT: {self.dept.upper():<34}║")
        print(f"  ║  PLAN: {len(tasks)} sub-task(s) detected{' ' * (27 - len(str(len(tasks))))  }║")
        print("  ╚══════════════════════════════════════════╝")

        for i, t in enumerate(tasks, 1):
            dep_str = ""
            if t.dependencies:
                dep_str = f"  ← after {len(t.dependencies)} task(s)"
            pri_label = {1: "🔴 HIGH", 2: "🟡 NORMAL", 3: "🟢 POST"}.get(t.priority, "")
            print(f"\n  [{i}] {t.sub_task}")
            print(f"       Priority : {pri_label}  |  ~{t.estimated_tokens:,} tokens{dep_str}")
            print(f"       Pipeline : {' → '.join(t.sub_pipeline)}")

        print()