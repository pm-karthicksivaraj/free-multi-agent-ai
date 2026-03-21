# core/skill_router.py
# Phase 8d: Skill-based agent routing
# Picks the best agent for a task based on historical success_rate + avg_score,
# not just role name. Falls back to role-based routing if no history.
from __future__ import annotations

from typing import Optional, List, Dict, Any


# Mapping: logical role → candidate agent names (ordered by preference)
_ROLE_CANDIDATES: dict[str, List[str]] = {
    "coder":      ["coder", "qwen25_coder", "ollama_coder"],
    "debugger":   ["debugger", "coder"],
    "devops":     ["devops", "sre"],
    "planner":    ["planner", "architect"],
    "reviewer":   ["reviewer", "review"],
    "tester":     ["tester", "qa"],
    "documenter": ["documenter", "doc"],
    "security":   ["security", "devops"],
    "designer":   ["designer", "design"],
}

# Minimum tasks needed before skill routing kicks in
_MIN_TASKS_FOR_SKILL_ROUTING = 5


def get_best_agent_for_role(
    role:   str,
    domain: str = "",
) -> str:
    """
    Returns the agent name with best historical performance for this role.

    Decision logic:
    1. Load candidates for role from _ROLE_CANDIDATES
    2. For each candidate, look up success_rate + avg_score from agents table
    3. Compute composite score: 0.6 * success_rate + 0.4 * (avg_score / 5)
    4. Return highest composite — fall back to first candidate if no history
    """
    candidates = _ROLE_CANDIDATES.get(role, [role])
    stats      = _load_agent_stats(candidates)

    best_name  = candidates[0]  # default fallback
    best_score = -1.0

    for name in candidates:
        s = stats.get(name)
        if not s or s.get("total_tasks", 0) < _MIN_TASKS_FOR_SKILL_ROUTING:
            continue

        success_rate = float(s.get("success_rate", 0))
        avg_score    = float(s.get("avg_score") or 0)

        composite = 0.6 * success_rate + 0.4 * (avg_score / 5.0)

        if composite > best_score:
            best_score = composite
            best_name  = name

    return best_name


def get_best_agent_llm(role: str, domain: str = ""):
    """
    Returns the LLM object for the best agent for a role.
    Falls back to get_llm_for_role() if skill routing has no data.
    """
    best_agent = get_best_agent_for_role(role, domain)

    try:
        from llm.config import AGENT_LLMS
        if best_agent in AGENT_LLMS:
            return AGENT_LLMS[best_agent]
    except ImportError:
        pass

    # Fallback: use standard role-based routing
    try:
        from llm.config import get_llm_for_role
        return get_llm_for_role(role)
    except Exception:
        return None


def get_skill_report(top_n: int = 10) -> List[Dict[str, Any]]:
    """
    Returns a ranked list of agents by composite skill score.
    Useful for debugging and Phase 7 TUI display.
    """
    try:
        from meta_orchestrator.memory.agents import get_top_agents
        agents = get_top_agents(limit=top_n)
        report = []
        for a in agents:
            success_rate = float(a.get("success_rate", 0))
            avg_score    = float(a.get("avg_score") or 0)
            composite    = round(0.6 * success_rate + 0.4 * (avg_score / 5.0), 3)
            report.append({
                "agent":        a["name"],
                "composite":    composite,
                "success_rate": round(success_rate, 3),
                "avg_score":    round(avg_score, 2),
                "total_tasks":  a.get("total_tasks", 0),
            })
        report.sort(key=lambda x: x["composite"], reverse=True)
        return report
    except Exception:
        return []


def _load_agent_stats(names: List[str]) -> Dict[str, Dict[str, Any]]:
    """Load agent rows from SQLite for given names."""
    try:
        from meta_orchestrator.memory.db import get_connection
        conn = get_connection()
        cur  = conn.cursor()
        placeholders = ",".join("?" * len(names))
        cur.execute(
            f"SELECT * FROM agents WHERE id IN ({placeholders})",
            names,
        )
        return {row["id"]: dict(row) for row in cur.fetchall()}
    except Exception:
        return {}
