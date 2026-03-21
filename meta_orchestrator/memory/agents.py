# meta_orchestrator/memory/agents.py
from __future__ import annotations

import json
import time
from typing import Optional, Dict, Any

from meta_orchestrator.memory.db import get_connection


def save_agent(
    name:         str,
    department:   str = "",
    role:         str = "",
    model_name:   str = "",
    backend:      str = "",
    capabilities: list[str] | None = None,
) -> None:
    conn = get_connection()
    cur  = conn.cursor()
    cur.execute(
        """
        INSERT INTO agents (
            id, name, department, role, model_name, backend,
            capabilities_json, is_available,
            tasks_in_progress_json, success_rate, total_tasks, failed_tasks
        )
        VALUES (
            :id, :name, :department, :role, :model_name, :backend,
            :capabilities_json, 1,
            '[]', 1.0, 0, 0
        )
        ON CONFLICT(id) DO UPDATE SET
            department        = excluded.department,
            role              = excluded.role,
            model_name        = excluded.model_name,
            backend           = excluded.backend,
            capabilities_json = excluded.capabilities_json;
        """,
        {
            "id":                name,  # agent name is unique key
            "name":              name,
            "department":        department,
            "role":              role,
            "model_name":        model_name,
            "backend":           backend,
            "capabilities_json": json.dumps(capabilities or []),
        },
    )
    conn.commit()


def record_task_outcome(agent_name: str, success: bool) -> None:
    """
    Increment total_tasks + failed_tasks, recompute success_rate.
    Safe to call even if agent row doesn't exist yet (auto-creates).
    """
    # Ensure row exists
    save_agent(agent_name)

    conn = get_connection()
    cur  = conn.cursor()

    if success:
        cur.execute(
            """
            UPDATE agents
            SET total_tasks  = total_tasks + 1,
                success_rate = CAST(total_tasks + 1 - failed_tasks AS REAL)
                               / CAST(total_tasks + 1 AS REAL)
            WHERE id = ?
            """,
            (agent_name,),
        )
    else:
        cur.execute(
            """
            UPDATE agents
            SET total_tasks  = total_tasks + 1,
                failed_tasks = failed_tasks + 1,
                success_rate = CAST(total_tasks + 1 - failed_tasks - 1 AS REAL)
                               / CAST(total_tasks + 1 AS REAL)
            WHERE id = ?
            """,
            (agent_name,),
        )

    conn.commit()


def get_agent(name: str) -> Optional[Dict[str, Any]]:
    conn = get_connection()
    cur  = conn.cursor()
    cur.execute("SELECT * FROM agents WHERE id = ?", (name,))
    row = cur.fetchone()
    return dict(row) if row else None


def get_top_agents(limit: int = 10) -> list[Dict[str, Any]]:
    """Return agents ranked by success_rate descending."""
    conn = get_connection()
    cur  = conn.cursor()
    cur.execute(
        """
        SELECT * FROM agents
        WHERE total_tasks > 0
        ORDER BY success_rate DESC, total_tasks DESC
        LIMIT ?
        """,
        (limit,),
    )
    return [dict(r) for r in cur.fetchall()]
