# ============================================================
# meta_orchestrator/dept_supervisor.py — v2
#
# The "Team Lead" agent for each dept session.
#
# Responsibilities:
#   1. Receive raw user request (may be multi-task)
#   2. Call LLM once to decompose into sub-tasks
#   3. Detect dependencies between sub-tasks
#   4. Build TaskNode list with priorities + per-task pipelines
#   5. Load into DeptBlackboard.dag via add_many()
#
# Design changes in v2:
#   - DEPT_PIPELINE_MAP now treated as SESSION-LEVEL pipeline
#     (product/architect/design/planner/validate/doc run once)
#   - Each TaskNode.sub_pipeline contains only the CODER-PHASE
#     nodes for that task (e.g. ["coder","post_coder_hook","self_eval"])
#   - Avoids running product/planner/validate/doc for every sub-task
# ============================================================
from __future__ import annotations

import json
import os
import re
import sys
import traceback
from typing import Any, Dict, List, Optional, Tuple

# ── Path setup ────────────────────────────────────────────────
_HERE         = os.path.dirname(os.path.abspath(__file__))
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

# ── Pipeline map (session-level) ──────────────────────────────

def _get_pipeline_map() -> Dict[str, List[str]]:
    """
    Return DEPT_PIPELINE_MAP from dept_pipelines.

    IMPORTANT:
      - This is the SESSION-LEVEL pipeline, e.g.
        ["product","architect","design","planner","coder","post_coder_hook",
         "self_eval","validate","analyze","doc"] for flutter.
      - DeptSupervisor only uses it to derive a PER-TASK sub_pipeline
        (coder-phase nodes) for each TaskNode.
    """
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

def _derive_task_sub_pipeline(dept: str, full_pipeline: List[str]) -> List[str]:
    """
    Given the full session pipeline for a dept, return the per-task
    sub_pipeline for a single TaskNode.

    Code depts:
      - Keep only coder-phase nodes, e.g.
        ["coder","post_coder_hook","self_eval"]
      - Validation and doc nodes run ONCE at session-level.

    Content/business depts:
      - Keep ["department","doc"] or ["department"].
    """
    # Identify coder-phase nodes in the full pipeline
    if "coder" in full_pipeline:
        # Everything from first "coder" up to (but not including) "validate"/"analyze"/"doc"
        start_idx = full_pipeline.index("coder")
        tail = full_pipeline[start_idx:]
        cut_at = len(tail)
        for stop in ("validate", "analyze", "doc"):
            if stop in tail:
                cut_at = min(cut_at, tail.index(stop))
        sub = tail[:cut_at]
        # Reasonable default if too short
        if not sub:
            sub = ["coder"]
        return sub

    # Non-code / department-style pipelines
    if "department" in full_pipeline:
        # Usually ["product","department","doc"] → per-task just department/doc
        start_idx = full_pipeline.index("department")
        tail = full_pipeline[start_idx:]
        # keep at most department + doc
        sub: List[str] = []
        for node in tail:
            sub.append(node)
            if node == "doc":
                break
        return sub or ["department"]

    # Fallback: if we can't reason about it, just pass the full pipeline
    return full_pipeline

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
and decompose it into a minimal set of independent sub-tasks.

DEPT CONTEXT:
  Department : {dept}
  Model      : {model}

USER REQUEST:
{request}

INSTRUCTIONS:
1. Identify each distinct deliverable in the request.
2. If the request is a single task, return exactly 1 sub-task.
3. For multiple tasks, identify which ones can run in PARALLEL
   (no dependency) and which must run AFTER another (has dependency).
4. A "merger" task that combines outputs should always depend on ALL
   other tasks and have priority 3.
5. Keep sub_task descriptions SHORT and ACTION-ORIENTED.
   Good:  "Generate FY2025 financial report"
   Bad:   "I need you to please generate a report for fiscal year 2025"

OUTPUT FORMAT — respond with ONLY valid JSON, nothing else:
{
  "tasks": [
    {
      "id": "t1",
      "sub_task": "<short action-oriented description>",
      "dependencies": [],
      "priority": 1,
      "estimated_tokens": 2500
    },
    {
      "id": "t2",
      "sub_task": "<short action-oriented description>",
      "dependencies": [],
      "priority": 2,
      "estimated_tokens": 1200
    },
    {
      "id": "t3",
      "sub_task": "Package t1 and t2 outputs into final deliverable",
      "dependencies": ["t1", "t2"],
      "priority": 3,
      "estimated_tokens": 600
    }
  ]
}

RULES:
- Return ONLY the JSON block above — no explanation, no markdown fences
- Every task id must be unique (t1, t2, t3 ...)
- dependencies must reference valid task ids in the same list
- priority: 1=blocking/data-gather, 2=normal, 3=post-process/merge
- estimated_tokens: realistic token count for that sub-task output
- Max 6 tasks — if request needs more, group related items
- If single task: return exactly 1 task with empty dependencies
"""

# ── JSON extractor ────────────────────────────────────────────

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

    IMPORTANT:
      - Uses DEPT_PIPELINE_MAP[dept] as the SESSION pipeline.
      - Derives per-task sub_pipeline via _derive_task_sub_pipeline().
    """
    full_pipeline = pipeline_map.get(
        dept,
        pipeline_map.get("generic", ["product", "department", "doc"]),
    )
    task_sub_pipeline = _derive_task_sub_pipeline(dept, full_pipeline)

    # Map LLM task ids (t1, t2…) → real TaskNode ids
    id_map: Dict[str, str] = {}
    nodes: List[TaskNode] = []

    # First pass — create nodes, assign real IDs
    for raw in raw_tasks:
        sub_task = str(raw.get("sub_task", "unnamed task"))
        node = TaskNode(
            sub_task         = sub_task,
            dept             = dept,
            sub_pipeline     = task_sub_pipeline,
            dependencies     = [],          # filled in second pass
            priority         = int(raw.get("priority", 2)),
            estimated_tokens = int(
                raw.get("estimated_tokens", _estimate_tokens(sub_task))
            ),
        )
        llm_id = str(raw.get("id", f"t{len(nodes)+1}"))
        id_map[llm_id] = node.id
        nodes.append(node)

    # Second pass — resolve dependency IDs and adjust priorities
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
    full_pipeline = pipeline_map.get(
        dept, pipeline_map.get("generic", ["product", "department", "doc"])
    )
    sub_pipeline = _derive_task_sub_pipeline(dept, full_pipeline)
    return [
        TaskNode(
            sub_task         = request[:120],
            dept             = dept,
            sub_pipeline     = sub_pipeline,
            dependencies     = [],
            priority         = 2,
            estimated_tokens = _estimate_tokens(request),
        )
    ]

# ══════════════════════════════════════════════════════════════
# PUBLIC API
# ══════════════════════════════════════════════════════════════

class DeptSupervisor:
    """
    Team Lead agent for a dept session.

    Usage:
        supervisor = DeptSupervisor(dept="finance", model="qwen3:8b")
        tasks = supervisor.decompose(request, blackboard)
        # blackboard.dag now populated and ready
    """

    def __init__(self, dept: str, model: str) -> None:
        self.dept         = dept
        self.model        = model
        self.pipeline_map = _get_pipeline_map()

    def decompose(
        self,
        request:    str,
        blackboard: DeptBlackboard,
    ) -> List[TaskNode]:
        """
        Main entry point.

        1. Calls LLM with decompose prompt.
        2. Parses JSON → TaskNode list.
        3. Loads into blackboard.dag.
        4. Returns the task list for display.

        Never raises — falls back to single task on any error.
        """
        _log(f"decompose START | dept={self.dept} request_len={len(request)}")

        try:
            from core.model_manager import switch_for_agent
            switch_for_agent("planner")
        except Exception:
            pass

        tasks: List[TaskNode] = []

        try:
            llm    = _get_llm()
            prompt = _DECOMPOSE_PROMPT.format(
                dept    = self.dept,
                model   = self.model,
                request = request[:2000],
            )

            result  = llm.call(prompt)
            raw_out = getattr(result, "content", str(result)) or ""

            _log(f"LLM decompose output: {len(raw_out)} chars")

            parsed = _extract_json(raw_out)

            if parsed and "tasks" in parsed and isinstance(parsed["tasks"], list):
                raw_tasks = parsed["tasks"]

                # Sanity check — reject if empty or absurd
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
        print(
            f"  ║  PLAN: {len(tasks)} sub-task(s) detected"
            f"{' ' * (27 - len(str(len(tasks))))}║"
        )
        print("  ╚══════════════════════════════════════════╝")

        for i, t in enumerate(tasks, 1):
            dep_str = ""
            if t.dependencies:
                dep_str = f"  ← after {len(t.dependencies)} task(s)"
            pri_label = {
                1: "🔴 HIGH",
                2: "🟡 NORMAL",
                3: "🟢 POST",
            }.get(t.priority, "")
            print(f"\n  [{i}] {t.sub_task}")
            print(
                f"       Priority : {pri_label}  |  ~{t.estimated_tokens:,} tokens{dep_str}"
            )
            print(f"       Pipeline : {' → '.join(t.sub_pipeline)}")

        print()
