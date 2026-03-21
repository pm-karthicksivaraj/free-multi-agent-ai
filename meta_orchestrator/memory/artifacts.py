# meta_orchestrator/memory/artifacts.py
from __future__ import annotations

import time
import uuid
from typing import List, Dict, Any, Optional

from meta_orchestrator.memory.db import get_connection


def _now() -> float:
    return time.time()


def _new_id() -> str:
    return f"ART-{uuid.uuid4().hex[:8].upper()}"


def save_artifacts(
    project_id: str,
    task_id: str,
    paths: List[str],
    kind: str = "code",
) -> None:
    """
    Persist artifact paths for a given task/project.
    Safe to call with an empty list (no-op).
    """
    if not paths:
        return

    conn = get_connection()
    cur  = conn.cursor()

    rows = []
    ts = _now()
    for p in paths:
        if not p:
            continue
        rows.append(
            {
                "id": _new_id(),
                "project_id": project_id,
                "task_id": task_id,
                "path": p,
                "kind": kind,
                "created_at": ts,
            }
        )

    if not rows:
        return

    cur.executemany(
        """
        INSERT INTO artifacts (
            id, project_id, task_id, path, kind, created_at
        )
        VALUES (
            :id, :project_id, :task_id, :path, :kind, :created_at
        );
        """,
        rows,
    )
    conn.commit()


def get_artifacts_for_task(task_id: str) -> List[Dict[str, Any]]:
    conn = get_connection()
    cur  = conn.cursor()
    cur.execute(
        "SELECT * FROM artifacts WHERE task_id = ? ORDER BY created_at ASC",
        (task_id,),
    )
    return [dict(r) for r in cur.fetchall()]


def get_artifacts_for_project(project_id: str, limit: int = 100) -> List[Dict[str, Any]]:
    conn = get_connection()
    cur  = conn.cursor()
    cur.execute(
        """
        SELECT * FROM artifacts
        WHERE project_id = ?
        ORDER BY created_at ASC
        LIMIT ?
        """,
        (project_id, limit),
    )
    return [dict(r) for r in cur.fetchall()]


def search_artifacts(keyword: str, limit: int = 50) -> List[Dict[str, Any]]:
    """
    Simple LIKE search over artifact paths.
    Later you can join with tasks/projects if needed.
    """
    kw = f"%{keyword}%"
    conn = get_connection()
    cur  = conn.cursor()
    cur.execute(
        """
        SELECT * FROM artifacts
        WHERE path LIKE ?
        ORDER BY created_at DESC
        LIMIT ?
        """,
        (kw, limit),
    )
    return [dict(r) for r in cur.fetchall()]
