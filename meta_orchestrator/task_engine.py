# meta_orchestrator/task_engine.py
from __future__ import annotations

import time
from typing import Any, Dict, Iterable, List, Optional

from rich.console import Console
from rich.table import Table
from rich import box

from meta_orchestrator.task_model import Task, TaskStatus

console = Console()

# ─────────────────────────────────────────────────────────────
# Dependency resolution
# ─────────────────────────────────────────────────────────────

def update_task_statuses(tasks: List[Task]) -> None:
    """
    Resolve backlog/blocked → ready when all depends_on are done.
    Leaves in_progress / review / done / failed / cancelled untouched.
    """
    done_ids = {t.id for t in tasks if t.status == "done"}
    for task in tasks:
        if task.status in ("done", "in_progress", "review", "cancelled", "failed"):
            continue
        if not task.depends_on:
            if task.status == "backlog":
                task.status = "ready"
        else:
            if all(dep in done_ids for dep in task.depends_on):
                if task.status in ("backlog", "blocked"):
                    task.status = "ready"
            else:
                if task.status == "ready":
                    task.status = "blocked"


# ─────────────────────────────────────────────────────────────
# Scheduler helpers
# ─────────────────────────────────────────────────────────────

def get_ready_tasks(tasks: List[Task]) -> List[Task]:
    """Return READY tasks sorted by priority asc (1=highest), then created_at asc."""
    ready = [t for t in tasks if t.status == "ready"]
    return sorted(ready, key=lambda t: (t.priority, t.deadline_ts or float("inf")))


def pick_next_task(tasks: List[Task]) -> Optional[Task]:
    """Pick highest-priority READY task; None if nothing ready."""
    ready = get_ready_tasks(tasks)
    return ready[0] if ready else None


# ─────────────────────────────────────────────────────────────
# Status transitions
# ─────────────────────────────────────────────────────────────

def mark_in_progress(task: Task, agent_id: str) -> None:
    task.status = "in_progress"
    task.assigned_agent_id = agent_id
    now = time.time()
    task.started_at = task.started_at or now
    task.updated_at = now
    task.last_updated_by = agent_id


def mark_done(
    task: Task,
    agent_id: str,
    artifact_paths: Optional[Iterable[str]] = None
) -> None:
    task.status = "done"
    now = time.time()
    task.completed_at = now
    task.updated_at = now
    task.last_updated_by = agent_id
    if artifact_paths:
        for p in artifact_paths:
            if p not in task.artifact_paths:
                task.artifact_paths.append(p)


def mark_failed(task: Task, error: str, agent_id: str) -> None:
    """
    Increment retry_count.
    If retries remain → set READY (retry immediately).
    Else → set FAILED.
    """
    task.retry_count += 1
    task.last_error = (error or "")[:5000]
    task.updated_at = time.time()
    task.last_updated_by = agent_id
    if task.retry_count >= task.max_retries:
        task.status = "failed"
    else:
        task.status = "ready"  # scheduler picks it up again for debug agent


def mark_cancelled(task: Task, agent_id: str) -> None:
    task.status = "cancelled"
    task.updated_at = time.time()
    task.last_updated_by = agent_id


# ─────────────────────────────────────────────────────────────
# Project-level helpers
# ─────────────────────────────────────────────────────────────

def is_project_done(tasks: List[Task]) -> bool:
    return all(t.status in ("done", "failed", "cancelled") for t in tasks)


def group_tasks_by_status(tasks: List[Task]) -> Dict[str, List[Task]]:
    groups: Dict[str, List[Task]] = {
        "in_progress": [], "ready": [], "blocked": [],
        "backlog": [], "review": [], "done": [], "failed": [], "cancelled": [],
    }
    for t in tasks:
        groups.setdefault(t.status, []).append(t)
    return groups


def summarize_project(tasks: List[Task]) -> Dict[str, Any]:
    g = group_tasks_by_status(tasks)
    return {
        "total": len(tasks),
        "backlog": len(g["backlog"]),
        "ready": len(g["ready"]),
        "blocked": len(g["blocked"]),
        "in_progress": len(g["in_progress"]),
        "review": len(g["review"]),
        "done": len(g["done"]),
        "failed": len(g["failed"]),
        "cancelled": len(g["cancelled"]),
    }


# ─────────────────────────────────────────────────────────────
# Rich CLI task board
# ─────────────────────────────────────────────────────────────

_STATUS_ORDER = [
    "in_progress", "ready", "blocked",
    "backlog", "review", "done", "failed", "cancelled"
]
_STATUS_COLORS: Dict[str, str] = {
    "in_progress": "bold yellow",
    "ready":       "bold green",
    "blocked":     "dim",
    "backlog":     "white",
    "review":      "cyan",
    "done":        "blue",
    "failed":      "bold red",
    "cancelled":   "dim red",
}

def print_task_board(tasks: List[Task], project_name: str = "") -> None:
    if not tasks:
        console.print("[dim]No tasks defined yet.[/dim]")
        return

    title = f"📋 TASK BOARD{' — ' + project_name if project_name else ''}"
    table = Table(title=title, box=box.ROUNDED, show_lines=True)
    table.add_column("Status",   style="bold",    width=14)
    table.add_column("ID",       style="cyan",    width=14)
    table.add_column("Title",                     width=32)
    table.add_column("Dept / Role", style="magenta", width=28)
    table.add_column("Prio",     justify="right", width=6)
    table.add_column("Retries",  justify="right", width=8)
    table.add_column("Depends",  style="dim",     width=20)

    groups = group_tasks_by_status(tasks)
    for status in _STATUS_ORDER:
        color = _STATUS_COLORS.get(status, "white")
        for t in sorted(groups[status], key=lambda x: (x.priority, x.created_at)):
            deps = ", ".join(t.depends_on) if t.depends_on else "—"
            table.add_row(
                f"[{color}]{status.upper()}[/{color}]",
                t.id,
                (t.title or "")[:32],
                f"{t.department or '-'} / {t.role_required or '-'}",
                str(t.priority),
                f"{t.retry_count}/{t.max_retries}",
                deps[:20],
            )

    console.print(table)
    summary = summarize_project(tasks)
    console.print(
        f"  [green]DONE {summary['done']}[/green]  "
        f"[yellow]IN_PROGRESS {summary['in_progress']}[/yellow]  "
        f"[bold green]READY {summary['ready']}[/bold green]  "
        f"[dim]BLOCKED {summary['blocked']}[/dim]  "
        f"[red]FAILED {summary['failed']}[/red]  "
        f"[white]TOTAL {summary['total']}[/white]"
    )


# ─────────────────────────────────────────────────────────────
# BuildState serialization helpers
# ─────────────────────────────────────────────────────────────

def tasks_to_dicts(tasks: List[Task]) -> List[Dict[str, Any]]:
    return [t.to_dict() for t in tasks]

from dataclasses import asdict

def tasks_from_dicts(dicts: list[dict]) -> list[Task]:
    from meta_orchestrator.task_model import Task
    result = []
    for d in dicts:
        try:
            result.append(Task(**d))
        except TypeError:
            # forward-compatibility: drop unknown keys
            valid = {k: v for k, v in d.items() if k in Task.__dataclass_fields__}
            result.append(Task(**valid))
    return result
