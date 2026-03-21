# meta_orchestrator/memory/chat_session.py
# Phase 7a: SQLite-backed chat session memory
# Stores conversation turns, clarifications, and user approvals per run.
from __future__ import annotations

import json
import time
import uuid
from typing import Optional, Dict, Any, List

from meta_orchestrator.memory.db import get_connection


# ── Schema bootstrap ─────────────────────────────────────────
def init_chat_tables() -> None:
    conn = get_connection()
    conn.executescript("""
        CREATE TABLE IF NOT EXISTS chat_sessions (
            id           TEXT PRIMARY KEY,
            run_id       TEXT NOT NULL,
            project_name TEXT DEFAULT '',
            created_at   REAL NOT NULL,
            updated_at   REAL NOT NULL,
            is_active    INTEGER DEFAULT 1,
            mode         TEXT DEFAULT 'interactive',
            metadata_json TEXT DEFAULT '{}'
        );

        CREATE TABLE IF NOT EXISTS chat_turns (
            id           TEXT PRIMARY KEY,
            session_id   TEXT NOT NULL,
            run_id       TEXT NOT NULL,
            role         TEXT NOT NULL,   -- 'user' | 'agent' | 'system' | 'hitl'
            agent_name   TEXT DEFAULT '',
            node_name    TEXT DEFAULT '',
            content      TEXT NOT NULL,
            turn_type    TEXT DEFAULT 'message',
            -- turn_type: message | clarification | approval_request
            --            approval_response | plan_summary | error
            metadata_json TEXT DEFAULT '{}',
            created_at   REAL NOT NULL
        );

        CREATE INDEX IF NOT EXISTS idx_chat_turns_session
            ON chat_turns(session_id, created_at);
        CREATE INDEX IF NOT EXISTS idx_chat_sessions_run
            ON chat_sessions(run_id);
    """)
    conn.commit()


# ── Session management ────────────────────────────────────────
def create_session(
    run_id:       str,
    project_name: str = "",
    mode:         str = "interactive",
) -> str:
    """Create a new chat session, return session_id."""
    init_chat_tables()
    session_id = str(uuid.uuid4())
    now = time.time()
    conn = get_connection()
    conn.execute(
        """
        INSERT INTO chat_sessions
            (id, run_id, project_name, created_at, updated_at, is_active, mode)
        VALUES (?, ?, ?, ?, ?, 1, ?)
        """,
        (session_id, run_id, project_name, now, now, mode),
    )
    conn.commit()
    return session_id


def get_session(run_id: str) -> Optional[Dict[str, Any]]:
    """Get the most recent active session for a run_id."""
    init_chat_tables()
    conn = get_connection()
    cur  = conn.cursor()
    cur.execute(
        """
        SELECT * FROM chat_sessions
        WHERE run_id = ? AND is_active = 1
        ORDER BY created_at DESC LIMIT 1
        """,
        (run_id,),
    )
    row = cur.fetchone()
    return dict(row) if row else None


def close_session(session_id: str) -> None:
    conn = get_connection()
    conn.execute(
        "UPDATE chat_sessions SET is_active = 0, updated_at = ? WHERE id = ?",
        (time.time(), session_id),
    )
    conn.commit()


# ── Turn management ───────────────────────────────────────────
def add_turn(
    session_id:  str,
    run_id:      str,
    role:        str,
    content:     str,
    agent_name:  str = "",
    node_name:   str = "",
    turn_type:   str = "message",
    metadata:    dict | None = None,
) -> str:
    """Append a turn to the session. Returns turn_id."""
    init_chat_tables()
    turn_id = str(uuid.uuid4())
    now     = time.time()
    conn    = get_connection()
    conn.execute(
        """
        INSERT INTO chat_turns
            (id, session_id, run_id, role, agent_name, node_name,
             content, turn_type, metadata_json, created_at)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            turn_id, session_id, run_id, role,
            agent_name, node_name, content, turn_type,
            json.dumps(metadata or {}), now,
        ),
    )
    conn.execute(
        "UPDATE chat_sessions SET updated_at = ? WHERE id = ?",
        (now, session_id),
    )
    conn.commit()
    return turn_id


def get_turns(
    session_id: str,
    limit:      int  = 50,
    turn_type:  str  = "",
) -> List[Dict[str, Any]]:
    """Return recent turns for a session, newest last."""
    init_chat_tables()
    conn = get_connection()
    cur  = conn.cursor()
    if turn_type:
        cur.execute(
            """
            SELECT * FROM chat_turns
            WHERE session_id = ? AND turn_type = ?
            ORDER BY created_at ASC LIMIT ?
            """,
            (session_id, turn_type, limit),
        )
    else:
        cur.execute(
            """
            SELECT * FROM chat_turns
            WHERE session_id = ?
            ORDER BY created_at ASC LIMIT ?
            """,
            (session_id, limit),
        )
    return [dict(r) for r in cur.fetchall()]


def get_last_approval(session_id: str) -> Optional[Dict[str, Any]]:
    """Return the last approval_response turn."""
    init_chat_tables()
    conn = get_connection()
    cur  = conn.cursor()
    cur.execute(
        """
        SELECT * FROM chat_turns
        WHERE session_id = ? AND turn_type = 'approval_response'
        ORDER BY created_at DESC LIMIT 1
        """,
        (session_id,),
    )
    row = cur.fetchone()
    return dict(row) if row else None


def get_chat_history_for_llm(
    session_id: str,
    limit:      int = 10,
) -> List[Dict[str, str]]:
    """
    Return recent turns in LangChain/OpenAI message format:
    [{"role": "user"|"assistant", "content": "..."}]
    """
    turns = get_turns(session_id, limit=limit)
    history = []
    for t in turns:
        r = t["role"]
        lc_role = "assistant" if r in ("agent", "system", "hitl") else "user"
        history.append({"role": lc_role, "content": t["content"]})
    return history
