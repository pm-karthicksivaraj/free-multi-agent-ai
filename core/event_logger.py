# ============================================================
# core/event_logger.py — Structured event log for agent runs
# ============================================================
from __future__ import annotations

import json
import logging
import os
import time
from typing import Any, Optional

log = logging.getLogger(__name__)

# Write JSON events to a log file alongside your existing logs
_EVENT_LOG_PATH = os.path.join(
    os.path.expanduser("~/Desktop/ai-projects/logs"),
    "agent_events.jsonl",
)


def _emit(event_type: str, payload: dict[str, Any]) -> None:
    """Write one JSON-lines event to the event log."""
    record = {
        "ts":    time.strftime("%Y-%m-%dT%H:%M:%S"),
        "event": event_type,
        **payload,
    }
    try:
        os.makedirs(os.path.dirname(_EVENT_LOG_PATH), exist_ok=True)
        with open(_EVENT_LOG_PATH, "a", encoding="utf-8") as f:
            f.write(json.dumps(record) + "\n")
    except Exception as exc:
        log.warning("event_logger write failed: %s", exc)
    log.info("📡 [event] %s %s", event_type, payload)


# ── Phase 3 event types ───────────────────────────────────────

def emit_agent_selected(
    agent_name:  str,
    profile_key: str,
    model_name:  str,
    backend:     str,
    task:        str = "",
    project:     str = "",
) -> None:
    """Emitted when role_router_node selects an agent for a task."""
    _emit("agent_selected", {
        "agent":   agent_name,
        "profile": profile_key,
        "model":   model_name,
        "backend": backend,
        "task":    task[:120],
        "project": project,
    })


def emit_model_switch(
    from_model: Optional[str],
    to_model:   str,
    reason:     str = "",
) -> None:
    """Emitted when model_manager ejects one model and loads another."""
    _emit("model_switch", {
        "from":   from_model or "none",
        "to":     to_model,
        "reason": reason,
    })


def emit_pipeline_gate(
    stage:      str,
    passed:     bool,
    project:    str = "",
    error_hint: str = "",
) -> None:
    """Emitted when a pipeline stage passes or is blocked."""
    _emit("pipeline_gate", {
        "stage":   stage,
        "passed":  passed,
        "project": project,
        "hint":    error_hint[:200],
    })


def emit_task_complete(
    agent_name: str,
    task:       str,
    duration_s: float,
    success:    bool,
) -> None:
    """Emitted when a worker node finishes a task."""
    _emit("task_complete", {
        "agent":      agent_name,
        "task":       task[:120],
        "duration_s": round(duration_s, 2),
        "success":    success,
    })
