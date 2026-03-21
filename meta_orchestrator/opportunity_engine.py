# meta_orchestrator/opportunity_engine.py
# Phase 8c: Opportunity engine
# Searches past projects via vector_store and suggests reuse.
from __future__ import annotations

import time
from typing import List, Dict, Any, Optional
from dataclasses import dataclass, field


@dataclass
class Opportunity:
    project_id:        str
    project_name:      str
    similarity_score:  float
    reusable_files:    List[str]
    suggested_request: str
    market_score:      float = 0.0
    notes:             str   = ""


def find_similar_projects(
    request:   str,
    top_k:     int   = 3,
    threshold: float = 0.65,
) -> List[Opportunity]:
    """
    Search vector_store for past projects similar to the new request.
    Returns top_k opportunities above similarity threshold.
    """
    results = []

    try:
        from memory.vector_store import get_store
        store   = get_store()
        matches = store.search(query=request, top_k=top_k * 2)

        seen_projects = set()
        for match in matches:
            score      = float(match.get("score", 0))
            project_id = match.get("metadata", {}).get("project_id", "")
            if score < threshold or project_id in seen_projects:
                continue
            seen_projects.add(project_id)

            # Try to load artifact paths for this project
            reusable = _get_reusable_files(project_id)

            results.append(Opportunity(
                project_id        = project_id,
                project_name      = match.get("metadata", {}).get("project_name", project_id),
                similarity_score  = round(score, 3),
                reusable_files    = reusable,
                suggested_request = match.get("text", "")[:200],
                notes             = f"similarity={score:.2f}",
            ))

            if len(results) >= top_k:
                break

    except Exception:
        pass

    return results


def _get_reusable_files(project_id: str) -> List[str]:
    """Load artifact file paths for a past project from SQLite."""
    try:
        from meta_orchestrator.memory.db import get_connection
        conn = get_connection()
        cur  = conn.cursor()
        cur.execute(
            """
            SELECT path FROM artifacts
            WHERE project_id = ?
            AND kind IN ('code', 'config')
            ORDER BY created_at DESC
            LIMIT 20
            """,
            (project_id,),
        )
        return [row[0] for row in cur.fetchall()]
    except Exception:
        return []


def suggest_reuse(request: str) -> Optional[str]:
    """
    Returns a reuse suggestion string for the TUI/planner,
    or None if no similar project found.

    Example output:
    "💡 Similar project found: 'flutter_todo_app' (82% match).
     Reusable files: lib/models/todo.dart, lib/providers/todo_provider.dart
     Use --reuse <project_id> to scaffold from that project."
    """
    opps = find_similar_projects(request, top_k=1, threshold=0.70)
    if not opps:
        return None

    opp = opps[0]
    pct = int(opp.similarity_score * 100)

    files_preview = (
        ", ".join(opp.reusable_files[:4])
        + (f" +{len(opp.reusable_files) - 4} more" if len(opp.reusable_files) > 4 else "")
        if opp.reusable_files else "no files indexed"
    )

    return (
        f"💡 Similar project found: '{opp.project_name}' ({pct}% match)\n"
        f"   Reusable files: {files_preview}\n"
        f"   Use --reuse {opp.project_id} to scaffold from that project."
    )


def print_opportunity_hint(request: str) -> None:
    """
    Print a reuse hint to TUI if a similar project exists.
    Safe to call — never raises.
    """
    try:
        hint = suggest_reuse(request)
        if hint:
            try:
                from interactive_cli import console
                from rich.panel import Panel
                console.print(
                    Panel(hint, title="🔁 Reuse Opportunity", border_style="yellow")
                )
            except ImportError:
                print(f"\n{hint}\n")
    except Exception:
        pass
