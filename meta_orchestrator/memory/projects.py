import json
from typing import Optional, List, Dict

from meta_orchestrator.memory.db import get_connection
from meta_orchestrator.task_model import Project


def save_project(proj: Project) -> None:
    conn = get_connection()
    cur  = conn.cursor()

    row = {
        "id": proj.id,
        "name": proj.name,
        "client_name": proj.client_name,
        "description": proj.description,
        "origin": proj.origin,
        "status": proj.status,
        "created_at": proj.created_at,
        "deadline_ts": proj.deadline_ts,
        "metadata_json": json.dumps(proj.metadata or {}),
    }

    cur.execute(
        """
        INSERT INTO projects (
            id, name, client_name, description,
            origin, status, created_at, deadline_ts, metadata_json
        )
        VALUES (
            :id, :name, :client_name, :description,
            :origin, :status, :created_at, :deadline_ts, :metadata_json
        )
        ON CONFLICT(id) DO UPDATE SET
            name         = excluded.name,
            client_name  = excluded.client_name,
            description  = excluded.description,
            origin       = excluded.origin,
            status       = excluded.status,
            deadline_ts  = excluded.deadline_ts,
            metadata_json= excluded.metadata_json;
        """,
        row,
    )

    conn.commit()


def get_project(project_id: str) -> Optional[Dict]:
    conn = get_connection()
    cur  = conn.cursor()
    cur.execute("SELECT * FROM projects WHERE id = ?", (project_id,))
    row = cur.fetchone()
    return dict(row) if row else None


def search_projects(keyword: str, limit: int = 20) -> List[Dict]:
    kw = f"%{keyword}%"
    conn = get_connection()
    cur  = conn.cursor()
    cur.execute(
        """
        SELECT * FROM projects
        WHERE name LIKE ? OR description LIKE ?
        ORDER BY created_at DESC
        LIMIT ?
        """,
        (kw, kw, limit),
    )
    return [dict(r) for r in cur.fetchall()]
