# ============================================================
# engines/strategy_engine/nodes/human_review_node.py
# v1.0 — HITL Gate Node
#
# Fires when role_detector sets high_stakes_hitl=True.
# Prints the pipeline output to terminal, waits for human
# approval or rejection, then writes decision into state.
#
# State keys READ:
#   high_stakes_hitl, request_category, pipeline,
#   coder_output, plan, architecture, request
#
# State keys WRITTEN:
#   hitl_approved       bool  — True = proceed
#   hitl_feedback       str   — rejection reason (if rejected)
#   needs_regeneration  bool  — True = re-run upstream node
#   current_agent       str
# ============================================================
from __future__ import annotations

import textwrap
from typing import Any, Dict

from rich.console import Console
from rich.panel import Panel
from rich.rule import Rule
from rich.text import Text

from core.model_manager import release_agent_slot

console = Console()

# How many characters of output to show in the HITL preview
_PREVIEW_CHARS = 3000


def _get_preview(state: Dict[str, Any]) -> str:
    """Pick the most relevant output field to show the reviewer."""
    for key in ("coder_output", "plan", "architecture", "research_brief"):
        val = state.get(key, "")
        if val and len(val.strip()) > 50:
            return val.strip()[:_PREVIEW_CHARS]
    return state.get("request", "")[:_PREVIEW_CHARS]


def human_review_node(state: Dict[str, Any]) -> Dict[str, Any]:
    from core.model_manager import release_agent_slot
    cfg        = state.get("agent_config")
    agent_name = cfg.agent_name if cfg else "human_reviewer"

    try:
    
    
        """
        HITL gate — pauses pipeline and waits for terminal input.

        Approval flow:
        y / yes / approve  → hitl_approved=True, pipeline continues
        r / regen          → hitl_approved=False, needs_regeneration=True
                            pipeline re-runs the upstream coder/planner
        n / no / reject    → hitl_approved=False, needs_regeneration=False
                            pipeline routes to failed

        This node is bypassed when hitl_approved is already True
        (e.g. on a second pass after regeneration).
        """

        # Already approved on a previous pass — skip
        if state.get("hitl_approved"):
            return {"current_agent": "human_review", "hitl_approved": True}

        category = state.get("request_category", "unknown")
        pipeline = state.get("pipeline", "dev")
        request  = (state.get("request") or "")[:200]
        preview  = _get_preview(state)

        # ── Display ────────────────────────────────────────────────
        console.print()
        console.print(Rule("[bold red]🔴 HUMAN REVIEW REQUIRED[/bold red]", style="red"))
        console.print(Panel(
            Text.assemble(
                ("Category:  ", "dim"), (category.upper(), "bold yellow"), "\n",
                ("Pipeline:  ", "dim"), (pipeline, "cyan"),               "\n",
                ("Request:   ", "dim"), (request,  "white"),
            ),
            title="[bold red]⚠️  High-Stakes Output — Approval Needed[/bold red]",
            border_style="red",
            padding=(1, 2),
        ))

        console.print(Panel(
            textwrap.indent(preview + ("\n..." if len(preview) >= _PREVIEW_CHARS else ""), "  "),
            title="[bold cyan]📄 Pipeline Output Preview[/bold cyan]",
            border_style="cyan",
            padding=(1, 2),
        ))

        console.print()
        console.print("[bold]Options:[/bold]")
        console.print("  [green]y / yes / approve[/green]  — Approve and continue pipeline")
        console.print("  [yellow]r / regen         [/yellow]  — Reject and regenerate (re-runs upstream node)")
        console.print("  [red]n / no / reject   [/red]  — Reject and stop pipeline")
        console.print()

        # ── Wait for input ─────────────────────────────────────────
        while True:
            try:
                raw = input("Your decision [y/r/n]: ").strip().lower()
            except (EOFError, KeyboardInterrupt):
                # Non-interactive environment (CI, tests) — auto-approve
                console.print("\n[dim]Non-interactive environment detected — auto-approving.[/dim]")
                raw = "y"

            if raw in ("y", "yes", "approve"):
                console.print("\n[bold green]✅ Approved — pipeline continues.[/bold green]\n")
                return {
                    "hitl_approved":      True,
                    "hitl_feedback":      "",
                    "needs_regeneration": False,
                    "current_agent":      "human_review",
                }

            if raw in ("r", "regen", "regenerate"):
                try:
                    feedback = input("Reason / instructions for regeneration: ").strip()
                except (EOFError, KeyboardInterrupt):
                    feedback = "regenerate"
                console.print("\n[bold yellow]🔄 Regeneration requested.[/bold yellow]\n")
                return {
                    "hitl_approved":      False,
                    "hitl_feedback":      feedback or "regenerate",
                    "needs_regeneration": True,
                    "current_agent":      "human_review",
                }

            if raw in ("n", "no", "reject"):
                try:
                    feedback = input("Reason for rejection: ").strip()
                except (EOFError, KeyboardInterrupt):
                    feedback = "rejected by reviewer"
                console.print("\n[bold red]❌ Rejected — pipeline will stop.[/bold red]\n")
                return {
                    "hitl_approved":      False,
                    "hitl_feedback":      feedback or "rejected by reviewer",
                    "needs_regeneration": False,
                    "current_agent":      "human_review",
                }

            console.print("[red]Invalid input — please enter y, r, or n.[/red]")
    finally:
        release_agent_slot(agent_name)

__all__ = ["human_review_node"]
