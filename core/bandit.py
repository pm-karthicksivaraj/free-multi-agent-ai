# ============================================================
# core/bandit.py — UCB1 Contextual Bandit for Model Selection
# v2.0
#
# Changes from v1:
#   1. BANDIT_FORCE_ACTIVE already present — confirmed working
#      Just add BANDIT_FORCE_ACTIVE=1 to .env to activate now
#   2. _BANDIT_ACTIVE_AFTER now configurable via env:
#      BANDIT_ACTIVE_AFTER=10  (default: 50)
#   3. update() now appends reward to rl_experiences.jsonl
#      immediately — in-session rewards survive crashes
#   4. select() double _load_history() call removed
#      (was calling it manually then calling self.is_active
#       which called it again — redundant)
#   5. select() static fallback now checks domain:category
#      first, then domain alone — consistent with active path
#   6. reset() added for unit testing
#   7. _append_to_log() helper added for in-session persistence
#   8. stats() adds "force_active" key for dashboard display
# ============================================================
from __future__ import annotations

import json
import math
import os
import time
from collections import defaultdict
from typing import Dict, List, Optional, Tuple

ROOT_DIR            = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RL_EXPERIENCES_FILE = os.path.join(ROOT_DIR, "output", "run_logs", "rl_experiences.jsonl")

# ── Activation threshold ──────────────────────────────────────
# FIX: now configurable via env — no source edit needed
_BANDIT_ACTIVE_AFTER = int(os.getenv("BANDIT_ACTIVE_AFTER", "50"))

# ── Static fallback model per pipeline/domain ─────────────────
_STATIC_FALLBACK: Dict[str, str] = {
    "flutter":          "heavycoder",
    "web":              "heavycoder",
    "backend":          "heavycoder",
    "data_engineering": "heavycoder",
    "data_science":     "plannerpro",
    "devops":           "heavycoder",
    "security":         "heavycoder",
    "marketing":        "doc",
    "sales":            "plannerpro",
    "finance":          "plannerpro",
    "hr":               "doc",
    "writing":          "doc",
    "general":          "coder",
}

# ── UCB exploration constant ──────────────────────────────────
_UCB_C = 1.414


class _UCB1Bandit:
    """
    UCB1 contextual bandit for model arm selection.

    Context key : f"{domain}:{category}"
    Arms        : model profile names ("coder", "heavycoder", etc.)
    Reward      : composite = 0.7 * self_eval/10 + 0.3 * reviewer/10
    """

    def __init__(self) -> None:
        self._counts:  Dict[str, Dict[str, int]]   = defaultdict(lambda: defaultdict(int))
        self._values:  Dict[str, Dict[str, float]] = defaultdict(lambda: defaultdict(float))
        self._total:   int  = 0
        self._loaded:  bool = False

    # ── Public interface ──────────────────────────────────────

    @property
    def is_active(self) -> bool:
        """
        True when enough data exists to trust UCB1 selection.
        Override with BANDIT_FORCE_ACTIVE=1 in .env to activate
        immediately (useful during warm-up / testing).
        """
        self._ensure_loaded()
        if os.getenv("BANDIT_FORCE_ACTIVE", "0") == "1":
            return True
        return self._total >= _BANDIT_ACTIVE_AFTER

    def select(
        self,
        domain:   str,
        category: str,
        arms:     Optional[List[str]] = None,
    ) -> str:
        """
        Select the best model arm for the given context.
        Falls back to static table when bandit is not yet active.

        FIX: removed redundant double _load_history() call.
        FIX: static fallback now checks domain:category before domain.
        """
        self._ensure_loaded()

        if not self.is_active:
            # FIX: check specific context first, then domain-only fallback
            ctx_key = f"{domain}:{category}"
            return (
                _STATIC_FALLBACK.get(ctx_key)
                or _STATIC_FALLBACK.get(domain, "coder")
            )

        ctx = f"{domain}:{category}"
        available_arms = arms or list(_STATIC_FALLBACK.values())
        seen:       set = set()
        unique_arms     = [a for a in available_arms if not (a in seen or seen.add(a))]

        return self._ucb1_select(ctx, unique_arms)

    def update(
        self,
        domain:   str,
        category: str,
        arm:      str,
        reward:   float,
    ) -> None:
        """
        Update bandit with observed reward after a run.

        FIX: now also appends to rl_experiences.jsonl immediately
        so in-session rewards survive crashes.
        reward must be in [0, 1] — clamped if outside.
        """
        reward = max(0.0, min(1.0, reward))
        ctx = f"{domain}:{category}"
        self._counts[ctx][arm]  += 1
        self._values[ctx][arm]  += reward
        self._total             += 1

        # FIX: persist in-session reward immediately
        self._append_to_log(domain, category, arm, reward)

    def best_arm(self, domain: str, category: str) -> Tuple[str, float]:
        """Returns (best_arm, avg_reward) for diagnostics."""
        self._ensure_loaded()

        ctx = f"{domain}:{category}"
        if not self._counts[ctx]:
            return _STATIC_FALLBACK.get(domain, "coder"), 0.0

        best = max(
            self._counts[ctx].keys(),
            key=lambda arm: (
                self._values[ctx][arm] / self._counts[ctx][arm]
                if self._counts[ctx][arm] > 0 else 0.0
            ),
        )
        avg = (
            self._values[ctx][best] / self._counts[ctx][best]
            if self._counts[ctx][best] > 0 else 0.0
        )
        return best, round(avg, 3)

    def stats(self) -> Dict:
        """Summary dict for --stats dashboard."""
        self._ensure_loaded()

        top_contexts = sorted(
            [
                {
                    "context": ctx,
                    "pulls":   sum(self._counts[ctx].values()),
                    "arms": {
                        arm: {
                            "pulls":      self._counts[ctx][arm],
                            "avg_reward": round(
                                self._values[ctx][arm] / self._counts[ctx][arm], 3
                            ) if self._counts[ctx][arm] > 0 else 0.0,
                        }
                        for arm in self._counts[ctx]
                    },
                }
                for ctx in self._counts
            ],
            key=lambda x: -x["pulls"],
        )[:10]

        return {
            "is_active":          self.is_active,
            # NEW: show whether force-active is set
            "force_active":       os.getenv("BANDIT_FORCE_ACTIVE", "0") == "1",
            "total_pulls":        self._total,
            "active_after":       _BANDIT_ACTIVE_AFTER,
            "runs_until_active":  max(0, _BANDIT_ACTIVE_AFTER - self._total),
            "top_contexts":       top_contexts,
        }

    def reset(self) -> None:
        """
        NEW: Reset all in-memory state.
        Use in unit tests to get a clean bandit each time:
            from core.bandit import bandit
            bandit.reset()
        Does NOT delete rl_experiences.jsonl.
        """
        self._counts  = defaultdict(lambda: defaultdict(int))
        self._values  = defaultdict(lambda: defaultdict(float))
        self._total   = 0
        self._loaded  = False

    # ── Internal ──────────────────────────────────────────────

    def _ensure_loaded(self) -> None:
        """Load history exactly once — lazy, never blocks twice."""
        if not self._loaded:
            self._load_history()

    def _ucb1_select(self, ctx: str, arms: List[str]) -> str:
        """UCB1 arm selection for a given context."""
        total_pulls = sum(self._counts[ctx].values())

        # Pull each arm at least once before applying UCB1
        for arm in arms:
            if self._counts[ctx][arm] == 0:
                return arm

        ucb_scores: Dict[str, float] = {}
        for arm in arms:
            n_i  = self._counts[ctx][arm]
            mu_i = self._values[ctx][arm] / n_i
            ucb_scores[arm] = mu_i + _UCB_C * math.sqrt(
                math.log(total_pulls) / n_i
            )

        return max(arms, key=lambda a: ucb_scores[a])

    def _load_history(self) -> None:
        """
        Bootstrap from rl_experiences.jsonl on first access.
        Silent on any IO/parse error — never blocks pipeline.
        FIX: _loaded set at top so recursive calls are safe.
        """
        self._loaded = True
        if not os.path.exists(RL_EXPERIENCES_FILE):
            return
        try:
            with open(RL_EXPERIENCES_FILE, encoding="utf-8") as f:
                for line in f:
                    line = line.strip()
                    if not line:
                        continue
                    try:
                        rec    = json.loads(line)
                        domain = rec.get("domain",   "general")
                        cat    = rec.get("category", "general")
                        model  = rec.get("model",    "")
                        score  = rec.get("self_eval_score")
                        rev    = rec.get("reviewer_score", 0) or 0

                        if not model or score is None:
                            continue

                        reward = (
                            0.7 * (float(score) / 10.0) +
                            0.3 * (float(rev)   / 10.0)
                        )
                        arm = _model_name_to_profile(model)

                        # Update counts/values directly — skip _append_to_log
                        # to avoid writing history records back to the file
                        r   = max(0.0, min(1.0, reward))
                        ctx = f"{domain}:{cat}"
                        self._counts[ctx][arm]  += 1
                        self._values[ctx][arm]  += r
                        self._total             += 1

                    except (json.JSONDecodeError, TypeError, ValueError):
                        continue
        except Exception:
            pass

    def _append_to_log(
        self,
        domain:   str,
        category: str,
        arm:      str,
        reward:   float,
    ) -> None:
        """
        NEW: Append a bandit reward record to rl_experiences.jsonl.
        Runs after every update() call so in-session rewards survive
        pipeline crashes. Silent on any IO error.
        """
        try:
            os.makedirs(os.path.dirname(RL_EXPERIENCES_FILE), exist_ok=True)
            record = {
                "ts":             time.strftime("%Y-%m-%dT%H:%M:%S"),
                "source":         "bandit_update",
                "domain":         domain,
                "category":       category,
                "model":          arm,
                "self_eval_score": round(reward * 10, 2),
                "reviewer_score":  0,
                "reward":          round(reward, 4),
            }
            with open(RL_EXPERIENCES_FILE, "a", encoding="utf-8") as f:
                f.write(json.dumps(record) + "\n")
        except Exception:
            pass


# ── Profile name mapper ───────────────────────────────────────

def _model_name_to_profile(model_name: str) -> str:
    """Map a raw model name string to a bandit arm (profile key)."""
    m = model_name.lower()
    if "14b" in m or "14-b" in m:       return "heavycoder"
    if "coder" in m and ("7b" in m or "7-b" in m): return "coder"
    if "qwen3" in m or "plannerpro" in m: return "plannerpro"
    if "phi" in m or "mistral" in m:     return "doc"
    if "gemma" in m:                     return "reviewpro"
    return "coder"


# ── Module-level singleton ─────────────────────────────────────
bandit = _UCB1Bandit()

__all__ = [
    "bandit",
    "_UCB1Bandit",
    "_STATIC_FALLBACK",
    "_BANDIT_ACTIVE_AFTER",
]
