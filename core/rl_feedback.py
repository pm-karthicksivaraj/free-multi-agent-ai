# core/rl_feedback.py
# Phase 8e: RL reward signal
# Feeds build scores back into bandit UCB1 so better arms
# get selected more often over time.
from __future__ import annotations

from typing import Optional


def record_bandit_reward(
    arm:       str,
    score:     int,
    domain:    str = "",
    run_id:    str = "",
) -> None:
    """
    Convert a build score (1–5) to a normalised reward (0.0–1.0)
    and record it in the bandit.

    Reward mapping:
      5 → 1.0   (perfect)
      4 → 0.8
      3 → 0.6
      2 → 0.3
      1 → 0.0   (terrible)
    """
    reward_map = {5: 1.0, 4: 0.8, 3: 0.6, 2: 0.3, 1: 0.0}
    reward = reward_map.get(score, 0.5)

    try:
        from core.bandit import bandit
        if bandit and getattr(bandit, "is_active", False):
            bandit.record(arm=arm, reward=reward, domain=domain)
            print(
                f"  🎯 RL feedback: arm='{arm}' score={score} "
                f"reward={reward:.1f} domain='{domain}'"
            )
    except Exception:
        pass

    # Also log to NodeExperienceLogger for RL training data
    try:
        from observability.rl_logger import NodeExperienceLogger
        NodeExperienceLogger.record(
            run_id   = run_id,
            node     = arm,
            model    = arm,
            prompt   = "",
            response = f"score={score}",
            domain   = domain,
            category = domain,
            persona  = arm,
            reward   = reward,
        )
    except Exception:
        pass


def record_full_run_feedback(state: dict, score: int) -> None:
    """
    One-call entry point: records bandit reward + saves score to DB
    + triggers auto-lesson extraction.
    Called from _prompt_user_rating() in main.py after user rates build.
    """
    arm       = state.get("bandit_arm") or state.get("selected_coder", "coder")
    domain    = state.get("domain", "")
    run_id    = state.get("run_id", "")
    framework = state.get("framework", "")

    # 8e: Bandit reward
    record_bandit_reward(arm=arm, score=score, domain=domain, run_id=run_id)

    # 8a: Save score to DB
    try:
        from meta_orchestrator.memory.scores import save_score, auto_score_from_state
        save_score(
            run_id       = run_id,
            score        = score,
            agent_name   = arm,
            framework    = framework,
            score_source = "user",
            iterations   = int(state.get("iteration") or 0),
            errors_count = len(state.get("errors") or []),
            files_count  = len(state.get("files_written") or []),
            build_passed = bool(state.get("done")),
        )
    except Exception:
        pass

    # 8b: Auto-lesson extraction
    try:
        from meta_orchestrator.memory.lesson_extractor import extract_and_store_lessons
        extract_and_store_lessons(state, score=score)
    except Exception:
        pass
