# meta_orchestrator/memory/scores.py
# Phase 8a: Self-eval scoring DAL
# Stores per-build quality scores and feeds them back into agent success_rate.
from __future__ import annotations

import time
import uuid
from typing import Optional, Dict, Any, List

from meta_orchestrator.memory.db import get_connection


# ── Schema bootstrap ─────────────────────────────────────────
def init_scores_table() -> None:
    conn = get_connection()
    conn.executescript("""
        CREATE TABLE IF NOT EXISTS build_scores (
            id              TEXT PRIMARY KEY,
            run_id          TEXT NOT NULL,
            project_id      TEXT DEFAULT '',
            agent_name      TEXT DEFAULT '',
            node_name       TEXT DEFAULT '',
            framework       TEXT DEFAULT '',
            score           INTEGER NOT NULL,   -- 1 (terrible) to 5 (perfect)
            score_source    TEXT DEFAULT 'user',-- 'user' | 'auto' | 'self_eval'
            iterations      INTEGER DEFAULT 0,
            errors_count    INTEGER DEFAULT 0,
            files_count     INTEGER DEFAULT 0,
            build_passed    INTEGER DEFAULT 0,  -- 0 | 1
            notes           TEXT DEFAULT '',
            created_at      REAL NOT NULL
        );

        CREATE INDEX IF NOT EXISTS idx_scores_run
            ON build_scores(run_id);
        CREATE INDEX IF NOT EXISTS idx_scores_agent
            ON build_scores(agent_name, created_at);
        CREATE INDEX IF NOT EXISTS idx_scores_framework
            ON build_scores(framework, created_at);
    """)
    conn.commit()


def save_score(
    run_id:       str,
    score:        int,
    project_id:   str = "",
    agent_name:   str = "",
    node_name:    str = "",
    framework:    str = "",
    score_source: str = "user",
    iterations:   int = 0,
    errors_count: int = 0,
    files_count:  int = 0,
    build_passed: bool = False,
    notes:        str = "",
) -> str:
    """
    Save a quality score (1–5) for a build run.
    Returns score_id.
    """
    init_scores_table()
    if not 1 <= score <= 5:
        raise ValueError(f"score must be 1–5, got {score}")

    score_id = str(uuid.uuid4())
    conn     = get_connection()
    conn.execute(
        """
        INSERT INTO build_scores (
            id, run_id, project_id, agent_name, node_name,
            framework, score, score_source, iterations,
            errors_count, files_count, build_passed, notes, created_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            score_id, run_id, project_id, agent_name, node_name,
            framework, score, score_source, iterations,
            errors_count, files_count, int(build_passed), notes, time.time(),
        ),
    )
    conn.commit()

    # Immediately propagate score → agent success_rate
    if agent_name:
        _propagate_to_agent(agent_name, score, build_passed)

    return score_id


def _propagate_to_agent(agent_name: str, score: int, build_passed: bool) -> None:
    """
    Update agents table with new score.
    success_rate is recomputed as rolling average of build_passed.
    avg_score is maintained as exponential moving average (α=0.2).
    """
    try:
        from meta_orchestrator.memory.agents import save_agent, record_task_outcome
        save_agent(agent_name)
        record_task_outcome(agent_name, success=build_passed)

        # Update avg_score via EMA
        conn = get_connection()
        cur  = conn.cursor()
        cur.execute("SELECT avg_score FROM agents WHERE id = ?", (agent_name,))
        row = cur.fetchone()

        if row and row[0] is not None:
            alpha     = 0.2
            new_avg   = alpha * score + (1 - alpha) * float(row[0])
        else:
            new_avg   = float(score)

        conn.execute(
            "UPDATE agents SET avg_score = ? WHERE id = ?",
            (round(new_avg, 3), agent_name),
        )
        conn.commit()
    except Exception:
        pass  # never crash on score propagation


def get_scores_for_run(run_id: str) -> List[Dict[str, Any]]:
    init_scores_table()
    conn = get_connection()
    cur  = conn.cursor()
    cur.execute(
        "SELECT * FROM build_scores WHERE run_id = ? ORDER BY created_at",
        (run_id,),
    )
    return [dict(r) for r in cur.fetchall()]


def get_avg_score_for_agent(agent_name: str, last_n: int = 20) -> float:
    """Returns average score for an agent over last N builds."""
    init_scores_table()
    conn = get_connection()
    cur  = conn.cursor()
    cur.execute(
        """
        SELECT AVG(score) FROM build_scores
        WHERE agent_name = ?
        ORDER BY created_at DESC
        LIMIT ?
        """,
        (agent_name, last_n),
    )
    row = cur.fetchone()
    return float(row[0]) if row and row[0] else 0.0


def get_avg_score_for_framework(framework: str, last_n: int = 20) -> float:
    init_scores_table()
    conn = get_connection()
    cur  = conn.cursor()
    cur.execute(
        """
        SELECT AVG(score) FROM build_scores
        WHERE framework = ?
        ORDER BY created_at DESC
        LIMIT ?
        """,
        (framework, last_n),
    )
    row = cur.fetchone()
    return float(row[0]) if row and row[0] else 0.0


def auto_score_from_state(state: dict) -> int:
    """
    Compute an automatic score (1–5) from build state.
    Used when user skips manual rating.

    Scoring logic:
      5 — build passed, 0 errors, ≤ 3 iterations
      4 — build passed, 0 errors, > 3 iterations
      3 — build passed, errors present
      2 — build failed, some files written
      1 — build failed, 0 files written
    """
    errors        = state.get("errors") or []
    iterations    = int(state.get("iteration") or 0)
    files_written = state.get("files_written") or []
    build_status  = state.get("build_status", "")
    done          = state.get("done", False)

    build_passed = done or build_status in ("success", "planned", "running")

    if build_passed and not errors and iterations <= 3:
        return 5
    if build_passed and not errors:
        return 4
    if build_passed and errors:
        return 3
    if not build_passed and files_written:
        return 2
    return 1
