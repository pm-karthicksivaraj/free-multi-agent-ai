# meta_orchestrator/memory/db.py
# Central SQLite connection + schema bootstrap for meta_orchestrator.
# v2: Phase 8a — avg_score column added to agents table via safe migration.
from __future__ import annotations

import os
import sqlite3
from typing import Optional


_DB_PATH: Optional[str] = None
_CONN:    Optional[sqlite3.Connection] = None


# ============================================================
# CONNECTION
# ============================================================

def get_db_path() -> str:
    global _DB_PATH
    if _DB_PATH is None:
        root     = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
        data_dir = os.path.join(root, "data")
        os.makedirs(data_dir, exist_ok=True)
        _DB_PATH = os.path.join(data_dir, "meta_orchestrator.sqlite")
    return _DB_PATH


def get_connection() -> sqlite3.Connection:
    global _CONN
    if _CONN is None:
        path       = get_db_path()
        _CONN      = sqlite3.connect(path, check_same_thread=False)
        _CONN.row_factory = sqlite3.Row
        # Enable WAL mode — safer for concurrent reads during long agent runs
        _CONN.execute("PRAGMA journal_mode=WAL")
        _CONN.execute("PRAGMA foreign_keys=ON")
    return _CONN


# ============================================================
# SCHEMA BOOTSTRAP
# ============================================================

def init_db() -> None:
    conn = get_connection()

    conn.executescript(
        """
        -- ── Projects ──────────────────────────────────────────────
        CREATE TABLE IF NOT EXISTS projects (
            id            TEXT PRIMARY KEY,
            name          TEXT,
            client_name   TEXT,
            description   TEXT,
            origin        TEXT,
            status        TEXT,
            created_at    REAL,
            deadline_ts   REAL,
            metadata_json TEXT
        );

        -- ── Tasks ─────────────────────────────────────────────────
        CREATE TABLE IF NOT EXISTS tasks (
            id                   TEXT PRIMARY KEY,
            project_id           TEXT,
            title                TEXT,
            description          TEXT,
            department           TEXT,
            role_required        TEXT,
            category             TEXT,
            status               TEXT,
            priority             INTEGER,
            sprint               INTEGER,
            estimate_hours       REAL,
            depends_on_json      TEXT,
            deadline_ts          REAL,
            assigned_agent_id    TEXT,
            retry_count          INTEGER,
            max_retries          INTEGER,
            last_error           TEXT,
            artifact_paths_json  TEXT,
            metadata_json        TEXT,
            created_at           REAL,
            updated_at           REAL,
            created_by_agent_id  TEXT,
            last_updated_by      TEXT
        );

        -- ── Agents ────────────────────────────────────────────────
        -- avg_score added in Phase 8a (migration below handles existing DBs)
        CREATE TABLE IF NOT EXISTS agents (
            id                     TEXT PRIMARY KEY,
            name                   TEXT,
            department             TEXT,
            role                   TEXT,
            model_name             TEXT,
            backend                TEXT,
            capabilities_json      TEXT,
            is_available           INTEGER,
            tasks_in_progress_json TEXT,
            success_rate           REAL,
            total_tasks            INTEGER,
            failed_tasks           INTEGER,
            avg_score              REAL DEFAULT 0.0   -- Phase 8a
        );

        -- ── Artifacts ─────────────────────────────────────────────
        CREATE TABLE IF NOT EXISTS artifacts (
            id         TEXT PRIMARY KEY,
            project_id TEXT,
            task_id    TEXT,
            path       TEXT,
            kind       TEXT,
            created_at REAL
        );

        -- ── Indexes ───────────────────────────────────────────────
        CREATE INDEX IF NOT EXISTS idx_tasks_project
            ON tasks(project_id);
        CREATE INDEX IF NOT EXISTS idx_tasks_status
            ON tasks(status);
        CREATE INDEX IF NOT EXISTS idx_artifacts_project
            ON artifacts(project_id);
        CREATE INDEX IF NOT EXISTS idx_agents_role
            ON agents(role);
        """
    )

    conn.commit()

    # ── Phase 8a: safe migration for existing databases ───────────
    # ALTER TABLE is skipped silently if column already exists.
    _migrate_agents_avg_score(conn)


# ============================================================
# MIGRATIONS
# ============================================================

def _migrate_agents_avg_score(conn: sqlite3.Connection) -> None:
    """
    Phase 8a: Add avg_score column to agents if missing.
    Safe to run multiple times — catches 'duplicate column' silently.
    """
    try:
        conn.execute("ALTER TABLE agents ADD COLUMN avg_score REAL DEFAULT 0.0")
        conn.commit()
        print("[db] Migration: agents.avg_score column added.")
    except sqlite3.OperationalError:
        pass  # column already exists — no action needed


# ============================================================
# UTILITIES
# ============================================================

def close_connection() -> None:
    """Explicitly close the singleton connection (useful for tests)."""
    global _CONN
    if _CONN is not None:
        _CONN.close()
        _CONN = None


def reset_connection() -> None:
    """Force a fresh connection on next get_connection() call (useful for tests)."""
    close_connection()


def db_path() -> str:
    """Public alias for get_db_path()."""
    return get_db_path()


# ── Auto-bootstrap on import ──────────────────────────────────
# init_db() is safe to call multiple times — all CREATE TABLE
# statements use IF NOT EXISTS.
init_db()
