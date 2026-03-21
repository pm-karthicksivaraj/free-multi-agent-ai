# observability/run_trace.py
from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from typing import Any, Dict, List

from rich.console import Console

from observability.event_logger import log_event

console = Console()


@dataclass
class RunTrace:
    """In-memory trace for a single pipeline run."""
    trace_id: str = field(default_factory=lambda: uuid.uuid4().hex[:12])
    events: List[Dict[str, Any]] = field(default_factory=list)

    def record(self, event_type: str, **kwargs: Any) -> None:
        entry = {"event_type": event_type, **kwargs}
        self.events.append(entry)

    def flush_to_log(self) -> None:
        """Flush all recorded events to the global JSONL log."""
        for e in self.events:
            log_event(
                event_type=e.get("event_type", "trace_event"),
                project_id=e.get("project_id", ""),
                task_id=e.get("task_id"),
                agent_role=e.get("agent_role"),
                model_name=e.get("model_name"),
                backend=e.get("backend"),
                extra={k: v for k, v in e.items()
                       if k not in {"event_type", "project_id", "task_id",
                                    "agent_role", "model_name", "backend"}},
                pretty=False,
            )


# Global helper (simple; for more complex use you can map per run_id)
_current_trace: RunTrace | None = None

def start_run_trace(project_id: str = "") -> RunTrace:
    global _current_trace
    _current_trace = RunTrace()
    log_event("run_started", project_id=project_id, extra={"trace_id": _current_trace.trace_id})
    return _current_trace


def get_current_trace() -> RunTrace | None:
    return _current_trace


def end_run_trace(project_id: str = "", success: bool = True) -> None:
    global _current_trace
    if not _current_trace:
        return
    _current_trace.flush_to_log()
    log_event(
        "run_finished",
        project_id=project_id,
        extra={"trace_id": _current_trace.trace_id, "success": success},
    )
    _current_trace = None
