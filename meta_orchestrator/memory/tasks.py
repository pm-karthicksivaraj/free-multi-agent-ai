from __future__ import annotations
import json
import time
from typing import List
from typing import Dict, Any, List, Optional

from meta_orchestrator.memory.db import get_connection
from meta_orchestrator.task_model import Task


def _task_to_row(t: Task) -> dict:
    return {
        "id": t.id,
        "project_id": t.parent_project_id,
        "title": t.title,
        "description": t.description,
        "department": t.department,
        "role_required": t.role_required,
        "category": t.category,
        "status": t.status,
        "priority": t.priority,
        "sprint": t.sprint,
        "estimate_hours": t.estimate_hours,
        "depends_on_json": json.dumps(t.depends_on),
        "deadline_ts": t.deadline_ts,
        "assigned_agent_id": t.assigned_agent_id,
        "retry_count": t.retry_count,
        "max_retries": t.max_retries,
        "last_error": t.last_error or "",
        "artifact_paths_json": json.dumps(t.artifact_paths),
        "metadata_json": json.dumps(t.metadata),
        "created_at": t.created_at,
        "updated_at": t.updated_at or time.time(),
        "created_by_agent_id": t.created_by_agent_id,
        "last_updated_by": t.last_updated_by,
    }


def save_tasks(tasks: List[Task]) -> None:
    if not tasks:
        return
    conn = get_connection()
    cur  = conn.cursor()

    rows = [_task_to_row(t) for t in tasks]

    cur.executemany(
        """
        INSERT INTO tasks (
            id, project_id, title, description, department, role_required,
            category, status, priority, sprint, estimate_hours,
            depends_on_json, deadline_ts, assigned_agent_id,
            retry_count, max_retries, last_error,
            artifact_paths_json, metadata_json,
            created_at, updated_at, created_by_agent_id, last_updated_by
        )
        VALUES (
            :id, :project_id, :title, :description, :department, :role_required,
            :category, :status, :priority, :sprint, :estimate_hours,
            :depends_on_json, :deadline_ts, :assigned_agent_id,
            :retry_count, :max_retries, :last_error,
            :artifact_paths_json, :metadata_json,
            :created_at, :updated_at, :created_by_agent_id, :last_updated_by
        )
        ON CONFLICT(id) DO UPDATE SET
            project_id = excluded.project_id,
            title = excluded.title,
            description = excluded.description,
            department = excluded.department,
            role_required = excluded.role_required,
            category = excluded.category,
            status = excluded.status,
            priority = excluded.priority,
            sprint = excluded.sprint,
            estimate_hours = excluded.estimate_hours,
            depends_on_json = excluded.depends_on_json,
            deadline_ts = excluded.deadline_ts,
            assigned_agent_id = excluded.assigned_agent_id,
            retry_count = excluded.retry_count,
            max_retries = excluded.max_retries,
            last_error = excluded.last_error,
            artifact_paths_json = excluded.artifact_paths_json,
            metadata_json = excluded.metadata_json,
            updated_at = excluded.updated_at,
            last_updated_by = excluded.last_updated_by;
        """,
        rows,
    )

    conn.commit()


def get_project_graph(project_id: str) -> Dict[str, Any]:
    """
    Returns all tasks for a project as nodes + dependency edges.
    Useful for UI DAG visualization or LLM reasoning prompts.
    """
    conn  = get_connection()
    cur   = conn.cursor()
    cur.execute(
        "SELECT * FROM tasks WHERE project_id = ? ORDER BY priority",
        (project_id,),
    )
    rows  = [dict(r) for r in cur.fetchall()]

    nodes = []
    edges = []
    for row in rows:
        nodes.append({
            "id":         row["id"],
            "title":      row["title"],
            "status":     row["status"],
            "department": row["department"],
            "agent":      row["assigned_agent_id"],
        })
        deps = json.loads(row.get("depends_on_json") or "[]")
        for dep_id in deps:
            edges.append({"from": dep_id, "to": row["id"]})

    return {"project_id": project_id, "nodes": nodes, "edges": edges}


def get_task_lineage(task_id: str) -> Dict[str, Any]:
    """
    Returns upstream dependencies and their current statuses.
    """
    conn = get_connection()
    cur  = conn.cursor()
    cur.execute("SELECT * FROM tasks WHERE id = ?", (task_id,))
    row = cur.fetchone()
    if not row:
        return {"task_id": task_id, "upstream": [], "downstream": []}

    row = dict(row)
    deps = json.loads(row.get("depends_on_json") or "[]")

    upstream = []
    for dep_id in deps:
        cur.execute("SELECT id, title, status FROM tasks WHERE id = ?", (dep_id,))
        dep = cur.fetchone()
        if dep:
            upstream.append(dict(dep))

    # downstream: tasks that depend on this task
    cur.execute("SELECT id, title, status, depends_on_json FROM tasks")
    all_tasks = cur.fetchall()
    downstream = []
    for t in all_tasks:
        t = dict(t)
        t_deps = json.loads(t.get("depends_on_json") or "[]")
        if task_id in t_deps:
            downstream.append({"id": t["id"], "title": t["title"], "status": t["status"]})

    return {
        "task_id":    task_id,
        "title":      row["title"],
        "status":     row["status"],
        "upstream":   upstream,
        "downstream": downstream,
    }


def search_tasks(keyword: str, limit: int = 50) -> list[Dict[str, Any]]:
    kw = f"%{keyword}%"
    conn = get_connection()
    cur  = conn.cursor()
    cur.execute(
        """
        SELECT id, project_id, title, status, last_error, artifact_paths_json
        FROM tasks
        WHERE title LIKE ? OR description LIKE ? OR last_error LIKE ?
        ORDER BY updated_at DESC
        LIMIT ?
        """,
        (kw, kw, kw, limit),
    )
    return [dict(r) for r in cur.fetchall()]
