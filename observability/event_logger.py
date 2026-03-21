# observability/event_logger.py
from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Optional

from rich.console import Console

console = Console()

# Logs live under project_root/output/run_logs
_LOG_DIR = Path(__file__).resolve().parent.parent / "output" / "run_logs"
_LOG_DIR.mkdir(parents=True, exist_ok=True)
_LOG_FILE = _LOG_DIR / "events.jsonl"

# Map event types to display colors
_EVENT_COLORS: Dict[str, str] = {
    "task_started":    "yellow",
    "task_completed":  "green",
    "task_failed":     "red",
    "agent_selected":  "cyan",
    "model_switch":    "magenta",
    "hitl_requested":  "bold white",
    "project_created": "blue",
    "planner_done":    "blue",
    "run_started":     "blue",
    "run_finished":    "blue",
}


def log_event(
    event_type: str,
    project_id: str = "",
    task_id: Optional[str] = None,
    agent_role: Optional[str] = None,
    model_name: Optional[str] = None,
    backend: Optional[str] = None,
    extra: Optional[Dict[str, Any]] = None,
    pretty: bool = True,
) -> None:
    """
    Append a structured event to JSONL log + optional rich console line.

    Usage:
        log_event(
            "task_started",
            project_id="PROJ-A1B2C3",
            task_id="TASK-X1Y2Z3",
            agent_role="senior_flutter_dev",
            model_name="qwen2.5-coder:7b",
            backend="ollama",
        )
    """
    now = datetime.now(timezone.utc).isoformat()

    record: Dict[str, Any] = {
        "timestamp":  now,
        "event_type": event_type,
        "project_id": project_id,
    }
    if task_id:
        record["task_id"] = task_id
    if agent_role:
        record["agent_role"] = agent_role
    if model_name:
        record["model_name"] = model_name
    if backend:
        record["backend"] = backend
    if extra:
        record.update(extra)

    # Append to JSONL
    with _LOG_FILE.open("a", encoding="utf-8") as f:
        f.write(json.dumps(record, ensure_ascii=False) + "\n")

    # Single-line rich console output (not verbose)
    if pretty:
        color = _EVENT_COLORS.get(event_type, "white")
        parts = [
            f"[{color}]{event_type.upper()}[/{color}]",
            f"[dim]{now[11:19]}[/dim]",
            f"[cyan]{project_id or ''}[/cyan]",
        ]
        if task_id:
            parts.append(f"[white]{task_id}[/white]")
        if agent_role:
            parts.append(f"[magenta]{agent_role}[/magenta]")
        if model_name:
            parts.append(f"[dim]{model_name} @ {backend or '?'}[/dim]")
        console.print("  ".join(parts))
