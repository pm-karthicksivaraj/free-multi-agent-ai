# observability/rl_logger.py
# Phase 8e: RL experience logger
# Records (state, action, reward) tuples for every node execution.
# Used as training data for future RL fine-tuning of the bandit.
from __future__ import annotations

import time
import uuid
from typing import Optional

from meta_orchestrator.memory.db import get_connection


# ── Schema bootstrap ──────────────────────────────────────────
def _init_rl_table() -> None:
    conn = get_connection()
    conn.executescript(
        """
        CREATE TABLE IF NOT EXISTS rl_experiences (
            id          TEXT PRIMARY KEY,
            run_id      TEXT DEFAULT '',
            node        TEXT NOT NULL,      -- agent/node name (the "arm")
            model       TEXT DEFAULT '',    -- LLM model used
            prompt_hash TEXT DEFAULT '',    -- SHA1 of prompt (not full text)
            response    TEXT DEFAULT '',    -- short response summary
            domain      TEXT DEFAULT '',    -- flutter / node / devops etc.
            category    TEXT DEFAULT '',    -- request category
            persona     TEXT DEFAULT '',    -- agent persona
            reward      REAL NOT NULL,      -- 0.0 → 1.0
            created_at  REAL NOT NULL
        );

        CREATE INDEX IF NOT EXISTS idx_rl_node
            ON rl_experiences(node, created_at);
        CREATE INDEX IF NOT EXISTS idx_rl_domain
            ON rl_experiences(domain, created_at);
        CREATE INDEX IF NOT EXISTS idx_rl_run
            ON rl_experiences(run_id);
        """
    )
    conn.commit()


# ── Logger ────────────────────────────────────────────────────
class NodeExperienceLogger:
    """
    Static logger — no instantiation needed.

    Usage:
        NodeExperienceLogger.record(
            run_id   = state.get("run_id", ""),
            node     = "coder",
            model    = "qwen2.5-coder:7b",
            prompt   = full_prompt_text,   # will be hashed, not stored raw
            response = "score=4",
            domain   = "flutter",
            category = "mobile_app",
            persona  = "coder",
            reward   = 0.8,
        )
    """

    _initialised: bool = False

    @classmethod
    def _ensure_init(cls) -> None:
        if not cls._initialised:
            _init_rl_table()
            cls._initialised = True

    @classmethod
    def record(
        cls,
        node:     str,
        reward:   float,
        run_id:   str = "",
        model:    str = "",
        prompt:   str = "",
        response: str = "",
        domain:   str = "",
        category: str = "",
        persona:  str = "",
    ) -> Optional[str]:
        """
        Record one RL experience tuple.
        Returns experience id, or None on failure.
        prompt is stored as SHA1 hash only — never raw text.
        """
        cls._ensure_init()

        # Hash prompt for dedup without storing sensitive content
        prompt_hash = _sha1(prompt) if prompt else ""

        exp_id = str(uuid.uuid4())
        try:
            conn = get_connection()
            conn.execute(
                """
                INSERT INTO rl_experiences (
                    id, run_id, node, model, prompt_hash,
                    response, domain, category, persona,
                    reward, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    exp_id,
                    run_id,
                    node,
                    model,
                    prompt_hash,
                    response[:300],
                    domain,
                    category,
                    persona,
                    float(reward),
                    time.time(),
                ),
            )
            conn.commit()
            return exp_id
        except Exception:
            return None

    @classmethod
    def get_rewards_for_node(cls, node: str, last_n: int = 50) -> list[float]:
        """Return recent reward values for a node — used by bandit UCB1."""
        cls._ensure_init()
        try:
            conn = get_connection()
            cur = conn.cursor()
            cur.execute(
                """
                SELECT reward FROM rl_experiences
                WHERE node = ?
                ORDER BY created_at DESC
                LIMIT ?
                """,
                (node, last_n),
            )
            return [float(row[0]) for row in cur.fetchall()]
        except Exception:
            return []

    @classmethod
    def get_avg_reward(cls, node: str, last_n: int = 20) -> float:
        """Return mean reward for a node over last N experiences."""
        rewards = cls.get_rewards_for_node(node, last_n)
        return round(sum(rewards) / len(rewards), 4) if rewards else 0.0

    @classmethod
    def get_domain_summary(cls, domain: str) -> dict:
        """
        Return reward stats for all nodes in a domain.
        Used by skill_router to rank agents.
        """
        cls._ensure_init()
        try:
            conn = get_connection()
            cur = conn.cursor()
            cur.execute(
                """
                SELECT node,
                       COUNT(*)       AS total,
                       AVG(reward)    AS avg_reward,
                       MAX(reward)    AS max_reward
                FROM rl_experiences
                WHERE domain = ?
                GROUP BY node
                ORDER BY avg_reward DESC
                """,
                (domain,),
            )
            return {
                row["node"]: {
                    "total":      row["total"],
                    "avg_reward": round(row["avg_reward"], 4),
                    "max_reward": round(row["max_reward"], 4),
                }
                for row in cur.fetchall()
            }
        except Exception:
            return {}


# ── Helpers ───────────────────────────────────────────────────

def _sha1(text: str) -> str:
    import hashlib
    return hashlib.sha1(text.encode("utf-8", errors="ignore")).hexdigest()
