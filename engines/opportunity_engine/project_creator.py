# opportunity_engine/project_creator.py
# Phase 8-adv-e: Project creator
# Turns a ranked idea into a Project + pseudo client brief
# and feeds it into Intake → Planner → COO loop.
from __future__ import annotations

import os
import uuid
import time
from typing import Optional, Dict, Any

from opportunity_engine.idea_ranker import RankedIdea


def create_project_from_idea(ranked: RankedIdea) -> Dict[str, Any]:
    """
    Build a Project dict + intake brief from a RankedIdea.
    Returns a dict compatible with BuildState / make_initial_state().
    """
    idea    = ranked.evaluated.idea
    eval_   = ranked.evaluated
    proj_id = f"OPP-{str(uuid.uuid4())[:8].upper()}"
    now     = time.time()

    # Build rich client brief for planner_node
    brief = _build_client_brief(idea, eval_, ranked)

    project = {
        "id":           proj_id,
        "name":         idea.title,
        "description":  idea.problem,
        "origin":       "opportunity_engine",
        "status":       "intake",
        "created_at":   now,
        "metadata_json": {
            "domain":          idea.domain,
            "target_market":   idea.target_market,
            "tech_stack":      idea.tech_stack,
            "monetisation":    idea.monetisation,
            "composite_score": ranked.final_score,
            "rank":            ranked.rank,
        },
    }

    # Persist project to SQLite
    _persist_project(project)

    return {
        # BuildState keys for make_initial_state()
        "request":       brief,
        "mode":          "new",
        "project_type":  idea.domain,
        "framework":     _detect_framework(idea.tech_stack),
        "language":      _detect_language(idea.tech_stack),
        "domain":        idea.domain,
        "package_name":  _slugify(idea.title),
        "complexity":    "moderate",

        # Opportunity metadata passed downstream
        "opportunity_id":     proj_id,
        "opportunity_title":  idea.title,
        "opportunity_score":  ranked.final_score,
        "is_opportunity_run": True,
        "project":            project,
    }


def _build_client_brief(idea, eval_, ranked: RankedIdea) -> str:
    """Generate a full client brief string for planner_node."""
    return f"""# Opportunity Brief: {idea.title}

## Problem Statement
{idea.problem}

## Proposed Solution
{idea.solution}

## Target Market
{idea.target_market}

## Monetisation
{idea.monetisation}

## Tech Stack
{idea.tech_stack}

## Opportunity Score
- Composite: {ranked.final_score:.2f}/10
- Market Size: {eval_.market_size:.1f}/10
- Feasibility: {eval_.feasibility:.1f}/10
- Competition (10=low): {eval_.competition:.1f}/10
- Stack Alignment: {eval_.stack_alignment:.1f}/10
- Vietnam/SEA Fit: {eval_.vietnam_fit:.1f}/10
- Monetisation Clarity: {eval_.monetisation_score:.1f}/10

## Keywords
{", ".join(idea.keywords)}

## Source Signals
{chr(10).join(f"- {s}" for s in idea.source_signals[:5])}

## Instructions for Builder
Build a complete, production-ready MVP for the above product.
Prioritise:
1. Core feature that solves the stated problem
2. {idea.monetisation} revenue path working from day 1
3. Offline-first if mobile
4. Simple onboarding for {idea.target_market}
"""


def _persist_project(project: dict) -> None:
    """Save project to SQLite projects table."""
    try:
        import json
        from meta_orchestrator.memory.db import get_connection
        conn = get_connection()
        conn.execute(
            """
            INSERT OR IGNORE INTO projects
                (id, name, description, origin, status, created_at, metadata_json)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (
                project["id"],
                project["name"],
                project["description"],
                project["origin"],
                project["status"],
                project["created_at"],
                json.dumps(project.get("metadata_json", {})),
            ),
        )
        conn.commit()
        print(f"  💾 Project '{project['name']}' saved → id={project['id']}")
    except Exception as e:
        print(f"  ⚠️  project_creator: persist failed: {e}")


def _detect_framework(tech_stack: str) -> str:
    s = tech_stack.lower()
    if "flutter"  in s: return "Flutter"
    if "react"    in s: return "React"
    if "vue"      in s: return "Vue"
    if "fastapi"  in s: return "FastAPI"
    if "django"   in s: return "Django"
    if "node"     in s: return "Node.js"
    return "FastAPI"


def _detect_language(tech_stack: str) -> str:
    s = tech_stack.lower()
    if "flutter" in s or "dart" in s: return "Dart"
    if "node"    in s:                return "JavaScript"
    if "react"   in s:                return "TypeScript"
    return "Python"


def _slugify(text: str, max_len: int = 40) -> str:
    import re
    s = re.sub(r"[^a-zA-Z0-9]+", "_", text.strip().lower())
    s = re.sub(r"_+", "_", s).strip("_")
    return s[:max_len] or "project"
