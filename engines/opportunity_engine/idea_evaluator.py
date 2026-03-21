# opportunity_engine/idea_evaluator.py
# Phase 8-adv-c: Idea evaluator
# Scores each RawIdea on multiple dimensions.
from __future__ import annotations

from dataclasses import dataclass, field
from typing import List, Dict

from opportunity_engine.idea_generator import RawIdea


@dataclass
class EvaluatedIdea:
    idea:             RawIdea
    market_size:      float   = 0.0   # 0–10: TAM potential
    feasibility:      float   = 0.0   # 0–10: buildable with our stack in <3 months
    competition:      float   = 0.0   # 0–10: 10 = low competition (good)
    stack_alignment:  float   = 0.0   # 0–10: fits Flutter/FastAPI/Python stack
    vietnam_fit:      float   = 0.0   # 0–10: Vietnam/SEA market fit
    monetisation:     float   = 0.0   # 0–10: clear revenue path
    composite_score:  float   = 0.0   # weighted final score
    reasoning:        Dict[str, str] = field(default_factory=dict)


# ── Scoring weights ───────────────────────────────────────────
_WEIGHTS = {
    "market_size":     0.20,
    "feasibility":     0.25,   # highest: we need to be able to build it
    "competition":     0.15,
    "stack_alignment": 0.20,   # second highest: no new tech debt
    "vietnam_fit":     0.10,
    "monetisation":    0.10,
}

# ── Stack keywords ────────────────────────────────────────────
_OUR_STACK = {
    "flutter", "dart", "fastapi", "python", "postgresql", "react",
    "node", "langchain", "langgraph", "tensorflow", "pytorch",
    "google earth engine", "qgis", "laravel", "vue",
}

_HIGH_COMPETITION = {
    "uber", "grab", "shopee", "lazada", "tiktok", "facebook",
    "google maps", "whatsapp", "slack", "zoom",
}

_VIETNAM_KEYWORDS = {
    "vietnam", "vietnamese", "mekong", "hanoi", "hcmc", "zalo",
    "dong", "vnd", "agritech", "coffee", "rice", "shrimp", "southeast asia",
}


def _score_market_size(idea: RawIdea) -> tuple[float, str]:
    domain_scores = {
        "agritech":         8.5,
        "foodtech":         8.0,
        "carbon_tracking":  7.5,
        "saas_b2b":         7.0,
        "ai_tools":         7.5,
        "vietnam_market":   7.0,
        "traceability":     7.5,
        "iot_sensors":      6.5,
        "data_analytics":   7.0,
        "ecommerce":        6.0,
        "general":          5.0,
    }
    score  = domain_scores.get(idea.domain, 5.0)
    reason = f"Domain '{idea.domain}' has estimated market score {score}/10"
    return score, reason


def _score_feasibility(idea: RawIdea) -> tuple[float, str]:
    """Higher = more feasible with our current stack and team."""
    stack_lower = idea.tech_stack.lower()
    score = 5.0

    # Known good stacks get bonus
    if any(s in stack_lower for s in ("flutter", "fastapi", "react", "python")):
        score += 3.0
    if any(s in stack_lower for s in ("blockchain", "tensorflow", "kubernetes")):
        score -= 1.5   # extra complexity
    if "offline" in idea.solution.lower():
        score -= 0.5   # harder to build

    score = max(1.0, min(score, 10.0))
    reason = f"Stack '{idea.tech_stack[:40]}' feasibility: {score:.1f}/10"
    return round(score, 2), reason


def _score_competition(idea: RawIdea) -> tuple[float, str]:
    """10 = blue ocean, 1 = red ocean."""
    text  = (idea.title + idea.problem + idea.solution).lower()
    score = 7.5  # default: moderate competition

    if any(k in text for k in _HIGH_COMPETITION):
        score = 2.0
    elif any(k in text for k in ("niche", "underserved", "no tool", "no platform")):
        score = 9.0
    elif idea.domain in ("carbon_tracking", "agritech", "traceability"):
        score = 8.0

    reason = f"Competition score: {score}/10"
    return round(score, 2), reason


def _score_stack_alignment(idea: RawIdea) -> tuple[float, str]:
    """How well does the idea fit our existing tech stack?"""
    stack_lower  = idea.tech_stack.lower()
    matches      = [t for t in _OUR_STACK if t in stack_lower]
    score        = min(3.0 + len(matches) * 2.0, 10.0)
    reason       = f"Stack matches: {matches[:4]} → {score:.1f}/10"
    return round(score, 2), reason


def _score_vietnam_fit(idea: RawIdea) -> tuple[float, str]:
    """How well does this idea fit the Vietnam/SEA market?"""
    text    = (idea.title + idea.problem + idea.solution + idea.target_market).lower()
    matches = [k for k in _VIETNAM_KEYWORDS if k in text]
    score   = min(4.0 + len(matches) * 1.5, 10.0)
    reason  = f"Vietnam keywords matched: {matches[:4]} → {score:.1f}/10"
    return round(score, 2), reason


def _score_monetisation(idea: RawIdea) -> tuple[float, str]:
    """Does the idea have a clear, realistic revenue path?"""
    mon_lower = idea.monetisation.lower()
    score     = 5.0

    if any(k in mon_lower for k in ("subscription", "saas", "/mo", "/month")):
        score = 8.5
    if any(k in mon_lower for k in ("per-scan", "per-use", "per-batch", "per unit")):
        score += 1.0
    if "marketplace" in mon_lower or "%" in mon_lower:
        score = 7.0
    if any(k in mon_lower for k in ("free", "open source", "donation")):
        score = 2.0

    score = max(1.0, min(score, 10.0))
    reason = f"Monetisation path: '{idea.monetisation[:50]}' → {score:.1f}/10"
    return round(score, 2), reason


def evaluate_idea(idea: RawIdea) -> EvaluatedIdea:
    ms,  ms_r  = _score_market_size(idea)
    feas, fe_r = _score_feasibility(idea)
    comp, co_r = _score_competition(idea)
    sa,   sa_r = _score_stack_alignment(idea)
    vf,   vf_r = _score_vietnam_fit(idea)
    mon,  mo_r = _score_monetisation(idea)

    composite = (
        ms   * _WEIGHTS["market_size"]     +
        feas * _WEIGHTS["feasibility"]     +
        comp * _WEIGHTS["competition"]     +
        sa   * _WEIGHTS["stack_alignment"] +
        vf   * _WEIGHTS["vietnam_fit"]     +
        mon  * _WEIGHTS["monetisation"]
    )

    return EvaluatedIdea(
        idea             = idea,
        market_size      = ms,
        feasibility      = feas,
        competition      = comp,
        stack_alignment  = sa,
        vietnam_fit      = vf,
        monetisation     = mon,
        composite_score  = round(composite, 3),
        reasoning        = {
            "market_size":     ms_r,
            "feasibility":     fe_r,
            "competition":     co_r,
            "stack_alignment": sa_r,
            "vietnam_fit":     vf_r,
            "monetisation":    mo_r,
        },
    )


def evaluate_all(ideas: List[RawIdea], verbose: bool = True) -> List[EvaluatedIdea]:
    evaluated = [evaluate_idea(idea) for idea in ideas]
    evaluated.sort(key=lambda e: e.composite_score, reverse=True)

    if verbose:
        print(f"\n  📊 Evaluated {len(evaluated)} ideas:")
        for e in evaluated:
            print(
                f"     [{e.composite_score:.2f}] {e.idea.title} "
                f"(feasibility={e.feasibility:.1f} "
                f"market={e.market_size:.1f} "
                f"stack={e.stack_alignment:.1f})"
            )

    return evaluated
