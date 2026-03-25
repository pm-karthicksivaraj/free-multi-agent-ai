# ============================================================
# meta_orchestrator/dept_blackboard.py
#
# Shared read/write state for all sub-tasks within one dept
# session. Thread-safe via RLock.
#
# Think of it as the team's shared whiteboard:
#   - All sub-tasks can read each other's outputs
#   - Context accumulates as tasks complete
#   - Session-wide metadata (dept, model, persona) lives here
#
# Used by:
#   dept_session.py → owns one Blackboard per session
#   dept_supervisor → writes initial task list
#   llm_queue.py    → reads context before each LLM call
#   merger_agent.py → reads all outputs to produce final bundle
# ============================================================
from __future__ import annotations

import threading
import time
import uuid
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

from chromadb import Client

from meta_orchestrator.task_dag import TaskDAG, TaskNode, TaskStatus


@dataclass
class SessionMeta:
    """Dept-level context loaded at session start."""
    session_id:   str
    dept:         str
    model:        str
    persona_id:   str
    pipeline:     List[str]
    rubric_path:  Optional[str] = None   # ClawWork eval rubric JSON path
    created_at:   float         = field(default_factory=time.time)

    # Session-level LLM metrics (mutable)
    llm_wall_time: float = 0.0   # total seconds spent in LLM calls
    llm_calls:      int   = 0    # number of LLM tasks executed
    failed_tasks:   int   = 0    # tasks that failed in this session


class DeptBlackboard:
    """
    Central shared state for one dept session.

    Thread-safety:
      All public methods acquire self._lock (RLock) before any read/write.
      Callers must NOT hold the lock themselves — all methods are self-contained.

    Lifetime:
      Created at session start (pick_dept).
      Lives until session ends or user exits.
      Written to ClawVault on close().
    """

    def __init__(
        self,
        dept: str,
        model: str,
        persona_id: str,
        pipeline: List[str],
        rubric_path: Optional[str] = None,
    ) -> None:
        self._lock = threading.RLock()

        self.meta = SessionMeta(
            session_id  = uuid.uuid4().hex[:12],
            dept        = dept,
            model       = model,
            persona_id  = persona_id,
            pipeline    = pipeline,
            rubric_path = rubric_path,
        )

        # Task graph — all sub-tasks for this session
        self.dag: TaskDAG = TaskDAG()

        # Shared context: key → value
        # Persists across tasks, grows as tasks complete
        # e.g. "fy25_report" → "<output text>"
        self._context: Dict[str, str] = {}

        # Ordered log of events for ClawVault + display
        self._event_log: List[Dict[str, Any]] = []

        # Vault file paths written this session
        self._artifacts: List[str] = []

        # ClawWork scores per task
        self._scores: Dict[str, float] = {}  # task_id → score

        # Session-level warnings (non-fatal)
        self._warnings: List[str] = []

    @property
    def state(self) -> dict:
        """
        Compatibility shim for nodes that call blackboard.state.
        Returns a snapshot of the current blackboard as a plain dict
        so scaffold_node and other nodes can read it like a BuildState.
        """
        with self.lock:
            return {
                "session_id":   self.meta.session_id,
                "dept":         self.meta.dept,
                "model":        self.meta.model,
                "pipeline":     self.meta.pipeline,
                "errors":       [],
                "warnings":     list(self.warnings),
                "build_status": "running",
                "context":      dict(self.context),
                "artifacts":    list(self.artifacts),
                "scores":       dict(self.scores),
            }


    # ── DAG access ────────────────────────────────────────────

    def load_tasks(self, tasks: List[TaskNode]) -> None:
        """Called once by DeptSupervisor after decomposition."""
        with self._lock:
            self.dag.add_many(tasks)
            self._log("dag_loaded", count=len(tasks))

    def get_ready_tasks(self) -> List[TaskNode]:
        with self._lock:
            return self.dag.get_ready()

    def task_started(self, task_id: str) -> None:
        with self._lock:
            self.dag.mark_running(task_id)
            self._log("task_started", task_id=task_id)

    def task_done(
        self,
        task_id: str,
        output: str,
        score: Optional[float] = None,
    ) -> None:
        with self._lock:
            self.dag.mark_done(task_id, output, score)
            # Write output into shared context so later tasks can read it
            task = self.dag.get(task_id)
            if task:
                key = f"task_{task_id}_{task.sub_task[:20].replace(' ', '_')}"
                self._context[key] = output[:1500]
                if score is not None:
                    self._scores[task_id] = score
            self._log("task_done", task_id=task_id, score=score)

    def task_failed(self, task_id: str, error: str) -> None:
        with self._lock:
            self.dag.mark_failed(task_id, error)
            self._log("task_failed", task_id=task_id, error=error[:200])
            # LLMQueue also increments meta.failed_tasks; this keeps an event trail only.

    def all_done(self) -> bool:
        with self._lock:
            return self.dag.all_terminal()

    # ── Shared context ────────────────────────────────────────

    def write_context(self, key: str, value: str) -> None:
        """Write any key-value into the shared context."""
        with self._lock:
            self._context[key] = value

    def read_context(self, key: str, default: str = "") -> str:
        with self._lock:
            return self._context.get(key, default)

    def get_all_context(self) -> Dict[str, str]:
        """Snapshot of entire context dict (for merger agent)."""
        with self._lock:
            return dict(self._context)

    def get_completed_outputs(self) -> Dict[str, str]:
        """
        Returns {sub_task_description: output} for all DONE tasks.
        Used by merger_agent to bundle final output.
        """
        with self._lock:
            return {
                t.sub_task: (t.output or "")
                for t in self.dag.all_tasks()
                if t.status == TaskStatus.DONE and t.output
            }

    # ── Artifacts + scores ────────────────────────────────────

    def register_artifact(self, path: str) -> None:
        with self._lock:
            self._artifacts.append(path)

    def get_artifacts(self) -> List[str]:
        with self._lock:
            return list(self._artifacts)

    def average_score(self) -> Optional[float]:
        with self._lock:
            if not self._scores:
                return None
            return round(sum(self._scores.values()) / len(self._scores), 3)

    # ── Warnings ──────────────────────────────────────────────

    def warn(self, msg: str) -> None:
        with self._lock:
            self._warnings.append(msg)
            self._log("warning", msg=msg)

    def get_warnings(self) -> List[str]:
        with self._lock:
            return list(self._warnings)

    # ── Session stats ─────────────────────────────────────────

    def stats(self) -> Dict[str, Any]:
        with self._lock:
            tasks    = self.dag.all_tasks()
            done     = sum(1 for t in tasks if t.status == TaskStatus.DONE)
            failed   = sum(1 for t in tasks if t.status == TaskStatus.FAILED)
            skipped  = sum(1 for t in tasks if t.status == TaskStatus.SKIPPED)
            total    = len(tasks)
            durations = [t.duration for t in tasks if t.duration]
            return {
                "session_id":    self.meta.session_id,
                "dept":          self.meta.dept,
                "total_tasks":   total,
                "done":          done,
                "failed":        failed,
                "skipped":       skipped,
                "pending":       total - done - failed - skipped,
                "avg_score":     self.average_score(),
                "total_seconds": round(sum(durations), 1) if durations else 0,
                "artifacts":     len(self._artifacts),
                "llm_wall_time": round(self.meta.llm_wall_time, 1),
                "llm_calls":     self.meta.llm_calls,
                "failed_tasks":  self.meta.failed_tasks,
            }

    # ── Event log ─────────────────────────────────────────────

    def _log(self, event: str, **kwargs: Any) -> None:
        """Internal — always called under lock."""
        self._event_log.append(
            {
                "ts":    round(time.time(), 3),
                "event": event,
                **kwargs,
            }
        )

    def get_event_log(self) -> List[Dict[str, Any]]:
        with self._lock:
            return list(self._event_log)

    # ── ClawVault export ──────────────────────────────────────

    def to_vault_summary(self) -> str:
        """
        Markdown summary for ClawVault store_lesson / store_decision.
        Called by dept_session.py on close.
        """
        s = self.stats()
        lines = [
            f"# Dept Session: {self.meta.dept.upper()}",
            f"Session ID : {self.meta.session_id}",
            f"Model      : {self.meta.model}",
            f"Tasks      : {s['done']}/{s['total_tasks']} done, "
            f"{s['failed']} failed, {s['skipped']} skipped",
            f"Avg Score  : {s['avg_score']}",
            f"Total time : {s['total_seconds']}s",
            f"LLM time   : {s['llm_wall_time']}s over {s['llm_calls']} calls",
            "",
            "## Task Outputs",
        ]
        for sub_task, output in self.get_completed_outputs().items():
            lines.append(f"\n### {sub_task}")
            lines.append(output[:500])
        return "\n".join(lines)

    def display_dag(self) -> None:
        """Print DAG summary to terminal."""
        with self._lock:
            print(self.dag.summary())


class DeptShortTermMemory:
    """
    Per-session Chroma collection.
    Tasks write outputs → next tasks query for context.
    Cleared on session.close().
    """

    def __init__(self, session_id: str):
        self._client = Client()  # in-memory
        self._col = self._client.create_collection(session_id)

    def write(self, task_id: str, output: str, metadata: dict) -> None:
        self._col.add(
            documents=[output[:1000]],
            ids=[task_id],
            metadatas=[metadata],
        )

    def query(self, query_text: str, n: int = 3) -> List[str]:
        results = self._col.query(
            query_texts=[query_text],
            n_results=n,
        )
        return results["documents"][0]

    def clear(self) -> None:
        self._client.delete_collection(self._col.name)
