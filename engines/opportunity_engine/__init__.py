# opportunity_engine/__init__.py
from opportunity_engine.market_scanner  import run_market_scan, MarketSignal
from opportunity_engine.idea_generator  import generate_ideas, RawIdea
from opportunity_engine.idea_evaluator  import evaluate_all, EvaluatedIdea
from opportunity_engine.idea_ranker     import rank_ideas, print_ranked_ideas, RankedIdea
from opportunity_engine.project_creator import create_project_from_idea

__all__ = [
    "run_market_scan", "MarketSignal",
    "generate_ideas",  "RawIdea",
    "evaluate_all",    "EvaluatedIdea",
    "rank_ideas",      "print_ranked_ideas", "RankedIdea",
    "create_project_from_idea",
    "run_opportunity_scan",
]


def run_opportunity_scan(
    top_ideas:  int  = 3,
    auto_build: bool = False,
    verbose:    bool = True,
) -> list[dict]:
    """
    Full pipeline:
    scan → generate → evaluate → rank → (optionally) create + build.

    Returns list of BuildState-compatible dicts for each top idea.
    """
    signals   = run_market_scan(verbose=verbose)
    ideas     = generate_ideas(signals, top_k=top_ideas * 2, verbose=verbose)
    evaluated = evaluate_all(ideas, verbose=verbose)
    ranked    = rank_ideas(evaluated, top_k=top_ideas)

    print_ranked_ideas(ranked)

    project_states = []
    for r in ranked:
        state = create_project_from_idea(r)
        project_states.append(state)
        if verbose:
            print(f"\n  🚀 Created project: {state['opportunity_title']} "
                  f"(score={state['opportunity_score']:.2f})")

    return project_states
