# engines/data_engine/entry.py
# ============================================================
# Data Engine — LangGraph Mini for data / ML / analytics tasks
# Called by MasterRouter when domain in {"data", "ml"}.
# For now this is a simple stub that you can extend later.
# ============================================================

from __future__ import annotations
from typing import Dict, Any

from rich.console import Console
from rich.panel import Panel
from rich.table import Table
from rich import box

from model_manager   import switch_for_agent
from core.utils      import Timer

console = Console()


def _announce_data_engine(request: str, mode: str, engine: str, profile) -> None:
    """Pretty banner for the data engine run."""
    t = Table(box=box.SIMPLE, show_header=False, padding=(0, 1))
    t.add_column(style="bold cyan", width=16)
    t.add_column(style="white")

    t.add_row("Engine",   engine)
    t.add_row("Mode",     mode)
    t.add_row("Project",  profile.label)
    t.add_row("Language", profile.language)
    t.add_row("Framework", profile.framework or "None")
    t.add_row("Database", profile.database or "None")

    console.print(
        Panel(
            t,
            title="Data / ML Engine",
            border_style="bright_blue",
        )
    )
    console.print("[dim]Using LangGraph Mini pipeline for data/ML tasks.[/dim]\n")


def run_data_engine(
    request: str,
    mode: str,
    output_dir: str,
    profile,
    engine: str,
) -> Dict[str, Any]:
    """
    Entry point used by MasterRouter for data / ML domains.

    Parameters
    ----------
    request : user request text
    mode    : "new" | "fix" | "feature" | "debug"
    output_dir : project folder path
    profile : ProjectProfile from project_detector
    engine  : engine label (e.g. "langgraph_mini")

    Returns
    -------
    dict with keys:
      engine, done, build_status, quality_score, iteration,
      files_written, errors, marketing_output, doc_output, review_notes
    """
    _announce_data_engine(request, mode, engine, profile)

    # For now: use a single generic "autogen" model profile
    switch_for_agent("autogen")

    # Later you can plug in a dedicated LangGraph app here
    # (similar to strategy_engine.entry → langgraph_app.invoke)
    console.print("[yellow]Data engine is currently a stub.[/yellow]")
    console.print("[dim]No files will be generated yet.[/dim]\n")

    # Minimal fake run with timer, matching other engine return shape
    with Timer() as t:
        # TODO: replace this block with real LangGraph data pipeline
        files_written: list[str] = []
        errors: list[str] = []
        build_status = "data_engine_stub"
        quality_score = 0
        iteration = 0

    return {
        "engine": engine,
        "done": True,
        "build_status": build_status,
        "quality_score": quality_score,
        "iteration": iteration,
        "files_written": files_written,
        "errors": errors,
        "marketing_output": "",
        "doc_output": "",
        "review_notes": "",
        "elapsed_secs": t.elapsed,
    }
