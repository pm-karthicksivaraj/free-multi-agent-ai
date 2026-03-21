# opportunity_engine/idea_ranker.py
# Phase 8-adv-d: Idea ranker
# Ranks evaluated ideas, applies deduplication and domain diversity.
from __future__ import annotations

from dataclasses import dataclass, field
from typing import List, Optional

from opportunity_engine.idea_evaluator import EvaluatedIdea


@dataclass
class RankedIdea:
    rank:           int
    evaluated:      EvaluatedIdea
    final_score:    float
    diversity_bonus: float = 0.0
    notes:          str    = ""


def rank_ideas(
    evaluated:      List[EvaluatedIdea],
    top_k:          int   = 3,
    min_score:      float = 5.0,
    enforce_diversity: bool = True,
) -> List[RankedIdea]:
    """
    Rank evaluated ideas with:
    1. Minimum score gate (min_score)
    2. Domain diversity bonus (avoid all ideas from same domain)
    3. Final top_k selection

    Returns ranked list, best first.
    """
    # Filter below minimum score
    candidates = [e for e in evaluated if e.composite_score >= min_score]

    if not candidates:
        # Relax threshold if nothing passes
        candidates = sorted(evaluated, key=lambda e: e.composite_score, reverse=True)[:top_k]

    # Apply diversity bonus
    seen_domains: dict[str, int] = {}
    scored = []
    for e in candidates:
        domain_count = seen_domains.get(e.idea.domain, 0)
        # Penalty for repeated domains: -0.3 per repeat
        diversity_bonus = -0.3 * domain_count
        final_score     = round(e.composite_score + diversity_bonus, 3)
        seen_domains[e.idea.domain] = domain_count + 1
        scored.append((final_score, diversity_bonus, e))

    # Sort by final_score
    scored.sort(key=lambda x: x[0], reverse=True)

    ranked = []
    for i, (final_score, div_bonus, e) in enumerate(scored[:top_k], 1):
        notes = []
        if div_bonus < 0:
            notes.append(f"domain diversity penalty {div_bonus:.1f}")
        if e.feasibility >= 8.0:
            notes.append("high feasibility ✅")
        if e.stack_alignment >= 8.0:
            notes.append("perfect stack fit ✅")
        if e.competition >= 8.0:
            notes.append("blue ocean 🌊")

        ranked.append(RankedIdea(
            rank            = i,
            evaluated       = e,
            final_score     = final_score,
            diversity_bonus = div_bonus,
            notes           = " | ".join(notes),
        ))

    return ranked


def print_ranked_ideas(ranked: List[RankedIdea]) -> None:
    """Print a Rich table of ranked ideas."""
    try:
        from rich.console import Console
        from rich.table   import Table
        from rich         import box

        console = Console()
        table   = Table(
            title        = "🏆 Top Opportunity Ideas",
            border_style = "yellow",
            box          = box.ROUNDED,
            show_lines   = True,
        )
        table.add_column("#",            style="bold",   width=3)
        table.add_column("Idea",         style="cyan",   min_width=24)
        table.add_column("Domain",       style="yellow", width=16)
        table.add_column("Score",        style="green",  width=7)
        table.add_column("Feasibility",  style="white",  width=11)
        table.add_column("Stack Fit",    style="white",  width=9)
        table.add_column("Notes",        style="dim",    min_width=20)

        for r in ranked:
            e = r.evaluated
            table.add_row(
                str(r.rank),
                e.idea.title[:30],
                e.idea.domain,
                f"{r.final_score:.2f}",
                f"{e.feasibility:.1f}/10",
                f"{e.stack_alignment:.1f}/10",
                r.notes[:40],
            )

        console.print()
        console.print(table)

    except ImportError:
        print("\n=== TOP OPPORTUNITY IDEAS ===")
        for r in ranked:
            e = r.evaluated
            print(
                f"  #{r.rank} [{r.final_score:.2f}] {e.idea.title} "
                f"({e.idea.domain}) — {r.notes}"
            )
