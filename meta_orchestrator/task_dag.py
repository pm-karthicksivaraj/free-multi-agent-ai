# ============================================================
# meta_orchestrator/task_dag.py
#
# Pure data structures for multi-task decomposition.
# No LLM calls. No I/O. Fully testable in isolation.
#
# Provides:
#   TaskStatus  — enum for task lifecycle
#   TaskNode    — single unit of work in the DAG
#   TaskDAG     — dependency graph with topological resolver
#
# Used by:
#   dept_supervisor.py  → builds the DAG from LLM decomposition
#   llm_queue.py        → reads ready tasks from DAG
#   dept_session.py     → drives the full execution loop
# ============================================================
from __future__ import annotations

import time
import uuid
from collections import deque
from dataclasses import dataclass, field
from enum import Enum
from typing import Dict, List, Optional


# ── Task lifecycle states ─────────────────────────────────────

class TaskStatus(Enum):
    PENDING  = "pending"    # waiting for dependencies
    READY    = "ready"      # dependencies met, waiting for LLM slot
    RUNNING  = "running"    # LLM call in progress
    DONE     = "done"       # completed successfully
    FAILED   = "failed"     # errored — dependents will be skipped
    SKIPPED  = "skipped"    # dependency failed → skip this


# ── Single unit of work ───────────────────────────────────────

@dataclass
class TaskNode:
    """
    One atomic sub-task inside a dept session.

    Fields injected by DeptSupervisor after LLM decomposition:
      sub_task, dept, sub_pipeline, estimated_tokens, priority

    Fields managed by TaskDAG at runtime:
      id, status, created_at, started_at, finished_at,
      output, error, score
    """
    # Identity
    id:               str            = field(default_factory=lambda: uuid.uuid4().hex[:8])
    sub_task:         str            = ""
    dept:             str            = ""

    # Pipeline to run for this task
    sub_pipeline:     List[str]      = field(default_factory=list)

    # Scheduling
    dependencies:     List[str]      = field(default_factory=list)  # list of task IDs
    priority:         int            = 2    # 1=blocking, 2=normal, 3=post-process
    estimated_tokens: int            = 1500

    # State machine
    status:           TaskStatus     = TaskStatus.PENDING

    # Timing
    created_at:       float          = field(default_factory=time.time)
    started_at:       Optional[float] = None
    finished_at:      Optional[float] = None

    # Results
    output:           Optional[str]  = None
    error:            Optional[str]  = None
    score:            Optional[float] = None   # ClawWork quality score

    # ── ADD THESE TWO LINES ──────────────────────────────────
    retry_count:      int            = 0   # incremented on each retry
    max_retries:      int            = 3   # permanent fail after this
    # ────────────────────────────────────────────────────────

    # Context carry-forward (output from dependency tasks injected here)
    context_from_deps: Dict[str, str] = field(default_factory=dict)

    @property
    def duration(self) -> Optional[float]:
        if self.started_at and self.finished_at:
            return round(self.finished_at - self.started_at, 2)
        return None

    @property
    def is_terminal(self) -> bool:
        return self.status in (
            TaskStatus.DONE,
            TaskStatus.FAILED,
            TaskStatus.SKIPPED,
        )

    def mark_running(self) -> None:
        self.status     = TaskStatus.RUNNING
        self.started_at = time.time()

    def mark_done(self, output: str, score: Optional[float] = None) -> None:
        self.status      = TaskStatus.DONE
        self.output      = output
        self.score       = score
        self.finished_at = time.time()

    def mark_failed(self, error: str) -> None:
        self.status      = TaskStatus.FAILED
        self.error       = error
        self.finished_at = time.time()

    def mark_skipped(self, reason: str) -> None:
        self.status      = TaskStatus.SKIPPED
        self.error       = reason
        self.finished_at = time.time()

    def mark_retrying(self) -> None:
        """Reset to READY for re-queue after a recoverable failure."""
        self.status      = TaskStatus.READY
        self.error       = None
        self.started_at  = None
        self.finished_at = None

    def summary(self) -> str:
        icon = {
            TaskStatus.PENDING:  "⏳",
            TaskStatus.READY:    "🟡",
            TaskStatus.RUNNING:  "🔄",
            TaskStatus.DONE:     "✅",
            TaskStatus.FAILED:   "❌",
            TaskStatus.SKIPPED:  "⏭️",
        }.get(self.status, "?")
        dur = f" {self.duration}s" if self.duration else ""
        return f"{icon} [{self.id}] {self.sub_task[:60]}{dur}"


# ── Directed Acyclic Graph ────────────────────────────────────

class TaskDAG:
    """
    Manages a set of TaskNodes with dependency tracking.

    Core operations:
      add(task)           → register a task
      get_ready()         → tasks whose dependencies are all DONE
      get_ready_tasks()   → alias used by llm_queue
      mark_done(id, out)  → complete a task, propagate context
      mark_failed(id, e)  → fail a task, cascade SKIPPED to dependents
      all_terminal()      → True when nothing more can run
      summary()           → print table of all tasks
    """

    def __init__(self) -> None:
        self._tasks: Dict[str, TaskNode] = {}

    # ── Registration ──────────────────────────────────────────

    def add(self, task: TaskNode) -> None:
        """Add a task to the DAG. Validates dependency IDs."""
        self._tasks[task.id] = task

    def add_many(self, tasks: List[TaskNode]) -> None:
        for t in tasks:
            self.add(t)
        self._validate()
        self._refresh_ready()

    # ── Queries ───────────────────────────────────────────────

    def get(self, task_id: str) -> Optional[TaskNode]:
        return self._tasks.get(task_id)

    def all_tasks(self) -> List[TaskNode]:
        return list(self._tasks.values())

    def get_ready(self) -> List[TaskNode]:
        """
        Return tasks that are READY to execute right now.
        Sorted by priority ascending (1 = highest).
        """
        self._refresh_ready()
        ready = [
            t for t in self._tasks.values()
            if t.status == TaskStatus.READY
        ]
        return sorted(ready, key=lambda t: (t.priority, t.created_at))

    def get_ready_tasks(self) -> List[TaskNode]:
        """
        Backwards-compatible alias for llm_queue.run_until_done().

        llm_queue expects blackboard.dag.get_ready_tasks(), so this
        simply delegates to get_ready().
        """
        return self.get_ready()

    def all_terminal(self) -> bool:
        """True when every task has reached a terminal state."""
        return all(t.is_terminal for t in self._tasks.values())

    def has_runnable(self) -> bool:
        """True if any task is READY or RUNNING."""
        return any(
            t.status in (TaskStatus.READY, TaskStatus.RUNNING)
            for t in self._tasks.values()
        )

    # ── State transitions ─────────────────────────────────────

    def mark_running(self, task_id: str) -> None:
        t = self._tasks[task_id]
        t.mark_running()

    def mark_done(self, task_id: str, output: str,
                  score: Optional[float] = None) -> None:
        """
        Complete a task.
        Injects its output into context_from_deps of all children.
        Then refreshes ready state.
        """
        t = self._tasks[task_id]
        t.mark_done(output, score)
        self._propagate_context(t)
        self._refresh_ready()

    def mark_failed(self, task_id: str, error: str) -> None:
        """
        Fail a task.
        Cascades SKIPPED to all transitive dependents.
        """
        t = self._tasks[task_id]
        t.mark_failed(error)
        self._cascade_skip(task_id, reason=f"dependency {task_id} failed")
        self._refresh_ready()

    # ── Internal helpers ──────────────────────────────────────

    def _refresh_ready(self) -> None:
        """Promote PENDING tasks to READY when all deps are DONE."""
        for t in self._tasks.values():
            if t.status != TaskStatus.PENDING:
                continue
            if all(
                self._tasks[dep_id].status == TaskStatus.DONE
                for dep_id in t.dependencies
                if dep_id in self._tasks
            ):
                t.status = TaskStatus.READY

    def _propagate_context(self, done_task: TaskNode) -> None:
        """Copy done task's output into context_from_deps of its children."""
        for t in self._tasks.values():
            if done_task.id in t.dependencies:
                t.context_from_deps[done_task.id] = (
                    f"[Output from: {done_task.sub_task[:50]}]\n"
                    f"{(done_task.output or '')[:800]}"
                )

    def _cascade_skip(self, failed_id: str, reason: str) -> None:
        """BFS: skip all tasks that transitively depend on failed_id."""
        queue: deque[str] = deque([failed_id])
        visited = {failed_id}
        while queue:
            current = queue.popleft()
            for t in self._tasks.values():
                if current in t.dependencies and t.id not in visited:
                    if not t.is_terminal:
                        t.mark_skipped(reason)
                    visited.add(t.id)
                    queue.append(t.id)

    def _validate(self) -> None:
        """Check for missing dependency IDs (raises ValueError)."""
        for t in self._tasks.values():
            for dep_id in t.dependencies:
                if dep_id not in self._tasks:
                    raise ValueError(
                        f"Task '{t.id}' depends on unknown task '{dep_id}'"
                    )

    # ── Topological order ─────────────────────────────────────

    def topological_order(self) -> List[TaskNode]:
        """
        Kahn's algorithm — returns tasks in valid execution order.
        Useful for planning display, not for live scheduling.
        Raises ValueError on cycles (should never happen from supervisor).
        """
        in_degree: Dict[str, int] = {t.id: 0 for t in self._tasks.values()}
        for t in self._tasks.values():
            for dep_id in t.dependencies:
                in_degree[t.id] += 1

        queue: deque[str] = deque(
            tid for tid, deg in in_degree.items() if deg == 0
        )
        order: List[TaskNode] = []

        while queue:
            tid = queue.popleft()
            order.append(self._tasks[tid])
            for t in self._tasks.values():
                if tid in t.dependencies:
                    in_degree[t.id] -= 1
                    if in_degree[t.id] == 0:
                        queue.append(t.id)

        if len(order) != len(self._tasks):
            raise ValueError("TaskDAG contains a cycle — invalid graph")
        return order

    # ── Display ───────────────────────────────────────────────

    def summary(self) -> str:
        lines = ["", "  ╔══════════════════════════════════════╗",
                     "  ║         TASK DAG  SUMMARY            ║",
                     "  ╚══════════════════════════════════════╝"]
        for t in self.topological_order():
            deps = f" (after: {', '.join(t.dependencies)})" if t.dependencies else ""
            lines.append(f"  {t.summary()}{deps}")
        lines.append("")
        return "\n".join(lines)
