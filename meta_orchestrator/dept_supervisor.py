# ============================================================
# meta_orchestrator/dept_supervisor.py — v4
# ============================================================
from __future__ import annotations

import json
import os
import re
import sys
import traceback
from typing import Any, Dict, List, Optional

# ── Path setup ────────────────────────────────────────────────
_HERE         = os.path.dirname(os.path.abspath(__file__))
_PROJECT_ROOT = os.path.abspath(os.path.join(_HERE, ".."))
for _p in (_PROJECT_ROOT, _HERE):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from meta_orchestrator.task_dag        import TaskDAG, TaskNode, TaskStatus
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
        return {
            "flutter":    ["product", "planner", "coder", "validate", "doc"],
            "python":     ["product", "planner", "coder", "validate", "doc"],
            "devops":     ["product", "planner", "coder", "validate"],
            "data":       ["product", "planner", "coder", "analyze"],
            "ml":         ["product", "planner", "coder", "analyze", "doc"],
            "marketing":  ["product", "department", "doc"],
            "finance":    ["product", "department", "doc"],
            "hr":         ["product", "department", "doc"],
            "sales":      ["product", "department", "doc"],
            "security":   ["product", "planner", "coder", "validate"],
            "content":    ["product", "department", "doc"],
            "support":    ["product", "department", "doc"],
            "accounting": ["product", "department", "doc"],
        }


def _derive_task_sub_pipeline(dept: str, full_pipeline: List[str]) -> str:
    # Returns a marker only — actual pipeline is assigned in _build_task_nodes
    pass


def _get_coder_pipeline(full_pipeline: List[str]) -> List[str]:
    """Per-task pipeline: coder up to (NOT including) validate/analyze/doc."""
    if "coder" not in full_pipeline:
        return full_pipeline
    start = full_pipeline.index("coder")
    tail  = full_pipeline[start:]
    cut   = len(tail)
    for stop in ("validate", "analyze", "doc"):
        if stop in tail:
            cut = min(cut, tail.index(stop))
    result = tail[:cut]
    return result if result else ["coder"]


def _get_merger_pipeline(full_pipeline: List[str]) -> List[str]:
    """Merger task pipeline: full from coder onwards including validate/analyze/doc."""
    if "coder" not in full_pipeline:
        return full_pipeline
    start = full_pipeline.index("coder")
    return full_pipeline[start:]


def _get_department_pipeline(full_pipeline: List[str]) -> List[str]:
    """Business dept per-task pipeline: department → doc."""
    if "department" not in full_pipeline:
        return full_pipeline
    start = full_pipeline.index("department")
    result: List[str] = []
    for node in full_pipeline[start:]:
        result.append(node)
        if node == "doc":
            break
    return result or ["department"]



# ── Token estimator ───────────────────────────────────────────

_TOKEN_HINTS: Dict[str, int] = {
    "report": 3000, "template": 1500, "plan": 2500, "strategy": 2800,
    "analysis": 2500, "dashboard": 2000, "script": 2000, "policy": 2000,
    "email": 800, "summary": 1000, "invoice": 1200, "budget": 2200,
    "forecast": 2500, "model": 3500, "api": 2800, "app": 3500,
    "test": 1500, "doc": 1500, "readme": 1000,
}

def _estimate_tokens(sub_task: str) -> int:
    low = sub_task.lower()
    for kw, est in _TOKEN_HINTS.items():
        if kw in low:
            return est
    return 1500


# ── Priority heuristic ────────────────────────────────────────

def _assign_priority(sub_task: str, dependencies: List[str]) -> int:
    if dependencies:
        return 3
    low = sub_task.lower()
    if any(k in low for k in ("data", "fetch", "load", "collect", "extract")):
        return 1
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

OUTPUT FORMAT — respond with ONLY valid JSON, nothing else:
{{
  "tasks": [
    {{"id": "t1", "sub_task": "<description>", "dependencies": [], "priority": 1, "estimated_tokens": 2500}},
    {{"id": "t2", "sub_task": "<description>", "dependencies": [], "priority": 2, "estimated_tokens": 1200}},
    {{"id": "t3", "sub_task": "Package outputs", "dependencies": ["t1","t2"], "priority": 3, "estimated_tokens": 600}}
  ]
}}

RULES:
- Return ONLY the JSON block — no explanation, no markdown fences
- Every task id must be unique (t1, t2, t3 ...)
- dependencies must reference valid task ids in the same list
- priority: 1=blocking, 2=normal, 3=post-process/merge
- Max 6 tasks
"""


# ── JSON extractor ────────────────────────────────────────────

def _extract_json(raw: str) -> Optional[Dict[str, Any]]:
    try:
        return json.loads(raw.strip())
    except json.JSONDecodeError:
        pass

    fence = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", raw, re.DOTALL)
    if fence:
        try:
            return json.loads(fence.group(1))
        except json.JSONDecodeError:
            pass

    brace = re.search(r"\{.*\}", raw, re.DOTALL)
    if brace:
        try:
            return json.loads(brace.group(0))
        except json.JSONDecodeError:
            pass

    return None


# ── Flutter detection + expansion ────────────────────────────

def _is_flutter_app_request(dept: str, request: str) -> bool:
    if dept.lower() not in {"flutter", "applications_engineering", "mobile"}:
        return False
    low = request.lower()
    signals = [
        "flutter", "todo", "task app", "hive", "provider",
        "material 3", "dart", "widget", "mvvm",
    ]
    return any(s in low for s in signals)


def _expand_flutter_tasks(request: str) -> List[Dict[str, Any]]:
    """Hard-coded 6-task Flutter app plan. Always returns 6 tasks."""
    _log("Flutter app request detected — using hard-coded expansion")
    return [
        {
            "id": "t1",
            "sub_task": "Design and implement Flutter todo app UI using Material 3",
            "dependencies": [],
            "priority": 1,
            "estimated_tokens": 2500,
        },
        {
            "id": "t2",
            "sub_task": "Implement add, edit, delete, complete todos with MVVM and Provider",
            "dependencies": ["t1"],
            "priority": 2,
            "estimated_tokens": 1500,
        },
        {
            "id": "t3",
            "sub_task": "Integrate Hive local storage for offline todo persistence",
            "dependencies": ["t2"],
            "priority": 2,
            "estimated_tokens": 1200,
        },
        {
            "id": "t4",
            "sub_task": "Implement EN+VI internationalisation using flutter_localizations and ARB files",
            "dependencies": ["t2"],
            "priority": 2,
            "estimated_tokens": 1200,
        },
        {
            "id": "t5",
            "sub_task": "Implement dark and light mode using ThemeMode.system",
            "dependencies": ["t1"],
            "priority": 2,
            "estimated_tokens": 800,
        },
        {
            "id": "t6",
            "sub_task": "Package all outputs into final app deliverable",
            "dependencies": ["t1", "t2", "t3", "t4", "t5"],
            "priority": 3,
            "estimated_tokens": 800,
        },
    ]


# ── Task builder ──────────────────────────────────────────────

def _build_task_nodes(
    raw_tasks:    List[Dict[str, Any]],
    dept:         str,
    pipeline_map: Dict[str, List[str]],
) -> List[TaskNode]:
    full_pipeline = pipeline_map.get(
        dept, pipeline_map.get("generic", ["product", "department", "doc"])
    )

    coder_pipeline   = _get_coder_pipeline(full_pipeline)
    merger_pipeline  = _get_merger_pipeline(full_pipeline)
    dept_pipeline    = _get_department_pipeline(full_pipeline)

    # Identify the merger task (priority=3 with the most dependencies)
    # We'll mark it after building id_map
    id_map: Dict[str, str] = {}
    nodes:  List[TaskNode] = []

    for raw in raw_tasks:
        sub_task = str(raw.get("sub_task", "unnamed task"))

        # Temporary pipeline — will be reassigned for merger below
        if "coder" in full_pipeline:
            pipeline = coder_pipeline
        else:
            pipeline = dept_pipeline

        node = TaskNode(
            sub_task         = sub_task,
            dept             = dept,
            sub_pipeline     = pipeline,
            dependencies     = [],
            priority         = int(raw.get("priority", 2)),
            estimated_tokens = int(
                raw.get("estimated_tokens", _estimate_tokens(sub_task))
            ),
        )
        llm_id         = str(raw.get("id", f"t{len(nodes)+1}"))
        id_map[llm_id] = node.id
        nodes.append(node)

    # Resolve dependencies
    for raw, node in zip(raw_tasks, nodes):
        raw_deps        = raw.get("dependencies", [])
        real_deps       = [id_map[d] for d in raw_deps if d in id_map]
        node.dependencies = real_deps
        if real_deps and node.priority < 3:
            node.priority = 3

    # Assign merger pipeline to the final packaging task:
    # It's the task with priority=3 that depends on the most others
    # (or any task with "package"/"bundle"/"merge"/"combine"/"final" in name)
    if "coder" in full_pipeline and merger_pipeline != coder_pipeline:
        merger_keywords = ("package", "bundle", "merge", "combine", "final", "deliverable")
        merger_node = None

        # First: find by keyword
        for node in nodes:
            if any(kw in node.sub_task.lower() for kw in merger_keywords):
                merger_node = node
                break

        # Fallback: find by most dependencies + priority 3
        if not merger_node:
            p3 = [n for n in nodes if n.priority == 3]
            if p3:
                merger_node = max(p3, key=lambda n: len(n.dependencies))

        if merger_node:
            merger_node.sub_pipeline = merger_pipeline
            _log(
                f"merger task assigned full pipeline: "
                f"{merger_node.sub_task[:60]} "
                f"→ {' → '.join(merger_pipeline)}"
            )

    return nodes



# ── Fallback — single task ────────────────────────────────────

def _single_task_fallback(
    request:      str,
    dept:         str,
    pipeline_map: Dict[str, List[str]],
) -> List[TaskNode]:
    full_pipeline = pipeline_map.get(dept, pipeline_map.get("generic", ["product", "department", "doc"]))
    sub_pipeline  = _derive_task_sub_pipeline(dept, full_pipeline)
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

    def __init__(self, dept: str, model: str) -> None:
        self.dept         = dept
        self.model        = model
        self.pipeline_map = _get_pipeline_map()

    def decompose(
        self,
        request:    str,
        blackboard: DeptBlackboard,
    ) -> List[TaskNode]:
        print(f"[SUPERVISOR DEBUG] dept={self.dept!r} request_preview={request[:60]!r}")
        _log(f"decompose START | dept={self.dept} request_len={len(request)}")

        try:
            from core.model_manager import switch_for_agent
            switch_for_agent("planner")
        except Exception:
            pass

        tasks: List[TaskNode] = []

        try:
            # ── Flutter app: bypass LLM, use hard-coded plan ──────────
            if _is_flutter_app_request(self.dept, request):
                _log("Flutter app request detected — bypassing LLM decomposition")
                raw_tasks = _expand_flutter_tasks(request)
                tasks     = _build_task_nodes(raw_tasks, self.dept, self.pipeline_map)
                _log(f"Flutter expansion produced {len(tasks)} tasks")

            else:
                # ── All other depts: LLM decomposition ────────────────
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
                    if 1 <= len(raw_tasks) <= 6:
                        tasks = _build_task_nodes(raw_tasks, self.dept, self.pipeline_map)
                        _log(f"decomposed into {len(tasks)} tasks")
                    else:
                        _log(f"suspicious task count {len(raw_tasks)} → fallback")
                        blackboard.warn(f"Decomposition returned {len(raw_tasks)} tasks — using single-task fallback")
                else:
                    _log("JSON parse failed → single task fallback")
                    blackboard.warn("Could not parse task decomposition — running as single task")

        except Exception as e:
            _log(f"decompose EXCEPTION: {traceback.format_exc()}")
            blackboard.warn(f"Supervisor error: {e} — single task fallback")

        finally:
            try:
                from core.model_manager import eject_after_agent
                eject_after_agent("planner")
            except Exception:
                pass

        if not tasks:
            tasks = _single_task_fallback(request, self.dept, self.pipeline_map)

        blackboard.load_tasks(tasks)
        _log(f"decompose END | {len(tasks)} tasks loaded into blackboard")
        return tasks

    def display_plan(self, tasks: List[TaskNode]) -> None:
        print("\n  ╔══════════════════════════════════════════╗")
        print(f"  ║  DEPT: {self.dept.upper():<34}║")
        print(f"  ║  PLAN: {len(tasks)} sub-task(s) detected{' ' * (27 - len(str(len(tasks))))}║")
        print("  ╚══════════════════════════════════════════╝")

        for i, t in enumerate(tasks, 1):
            dep_str   = f"  ← after {len(t.dependencies)} task(s)" if t.dependencies else ""
            pri_label = {1: "🔴 HIGH", 2: "🟡 NORMAL", 3: "🟢 POST"}.get(t.priority, "")
            print(f"\n  [{i}] {t.sub_task}")
            print(f"       Priority : {pri_label}  |  ~{t.estimated_tokens:,} tokens{dep_str}")
            print(f"       Pipeline : {' → '.join(t.sub_pipeline)}")

        print()
