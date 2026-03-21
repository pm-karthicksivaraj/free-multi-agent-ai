# ============================================================
# interactive_cli.py — Rich TUI v2 (Modern chat + progress)
# ============================================================
from __future__ import annotations

import sys
import textwrap
from typing import Optional, Callable

from rich.console import Console
from rich.panel import Panel
from rich.prompt import Prompt, Confirm
from rich.table import Table
from rich.text import Text
from rich.live import Live
from rich.spinner import Spinner
from rich.rule import Rule
from rich.status import Status
from rich import print as rprint

console = Console()

# ── Brand colours ─────────────────────────────────────────────
C_AGENT    = "cyan"
C_USER     = "green"
C_SYSTEM   = "yellow"
C_ERROR    = "red"
C_SUCCESS  = "bright_green"
C_PLAN     = "blue"
C_HITL     = "magenta"
C_HEADER   = "bold bright_white on dark_blue"


# ═══════════════════════════════════════════════════════════════
# PRINT HELPERS
# ═══════════════════════════════════════════════════════════════

def print_welcome(project_name: str = "", mode: str = "interactive") -> None:
    console.print(Rule(style="bright_blue", title="FREE-MULTIAGENT-AI"))
    console.print(Panel(
        f"[bold {C_HEADER}]FREE-MULTIAGENT-AI[/{C_HEADER}]\n"
        f"[dim]Local AI Software Factory  •  100% Offline[/dim]\n"
        f"[dim]Mode: [yellow]{mode}[/yellow]  •  Project: [green]{project_name or 'new'}[/green][/dim]",
        border_style="bright_blue",
        expand=False,
        padding=(1, 2)
    ))
    console.print(Rule(style="bright_blue"))


def print_agent_message(
    agent_name: str,
    node_name:  str,
    message:    str,
    color:      str = C_AGENT,
) -> None:
    label = f"[{color}]{agent_name}[/{color}] [dim]({node_name})[/dim]"
    console.print(Panel(
        message,
        title=label,
        border_style=color,
        expand=False,
        padding=(0, 2)
    ))


def print_user_message(message: str) -> None:
    console.print(Panel(
        message,
        title=f"[{C_USER}]You[/{C_USER}]",
        border_style=C_USER,
        expand=False,
        padding=(0, 2)
    ))


def print_system(message: str) -> None:
    console.print(f"[{C_SYSTEM}]system[/ {C_SYSTEM}]  [dim]{message}[/dim]")


def print_error(message: str) -> None:
    console.print(Panel(
        message,
        title=f"[{C_ERROR}]Error[/{C_ERROR}]",
        border_style=C_ERROR,
        expand=False
    ))


def print_success(message: str) -> None:
    console.print(f"[{C_SUCCESS}]✅ {message}[/{C_SUCCESS}]")


def print_separator(title: str = "") -> None:
    console.print(Rule(title=title, style="dim"))


# ═══════════════════════════════════════════════════════════════
# STREAMING OUTPUT
# ═══════════════════════════════════════════════════════════════

def stream_tokens(
    agent_name:   str,
    node_name:    str,
    token_stream,  # iterable of str tokens
    color:        str = C_AGENT,
) -> str:
    label = f"[{color}]{agent_name}[/{color}] [dim]({node_name})[/dim]  "
    full = ""
    with console.capture() as capture:
        console.print(label, end="")
        for token in token_stream:
            console.print(token, end="", highlight=False)
            full += token
        console.print()  # newline
    console.print(capture.get())
    return full


def spinner_context(message: str):
    """Live spinner context manager"""
    return console.status(
        f"[bold cyan]{message}[/bold cyan]",
        spinner="dots9",
        speed=1.2
    )


# ═══════════════════════════════════════════════════════════════
# CLARIFICATION GATE
# ═══════════════════════════════════════════════════════════════

def ask_clarification(
    question:    str,
    agent_name:  str = "planner",
    node_name:   str = "planner_node",
    session_id:  str = "",
    run_id:      str = "",
) -> str:
    print_separator("Clarification Needed")
    console.print(Panel(
        f"[bold magenta]{question}[/bold magenta]",
        title=f"[{C_HITL}]{agent_name} asks[/{C_HITL}]",
        border_style=C_HITL,
        expand=False
    ))

    with spinner_context("Waiting for your answer..."):
        answer = Prompt.ask(f"[{C_USER}]Your answer[/{C_USER}]", console=console)

    print_separator()
    # Log to session (unchanged)
    if session_id and run_id:
        try:
            from meta_orchestrator.memory.chat_session import add_turn
            add_turn(session_id, run_id, "agent", question, agent_name, node_name, "clarification")
            add_turn(session_id, run_id, "user", answer, "", "", "clarification")
        except Exception:
            pass

    return answer


# ═══════════════════════════════════════════════════════════════
# PLAN APPROVAL GATE
# ═══════════════════════════════════════════════════════════════

def show_plan_and_approve(
    plan_text:   str,
    tasks:       list | None  = None,
    agent_name:  str           = "planner",
    session_id:  str           = "",
    run_id:      str           = "",
) -> tuple[bool, str]:
    print_separator("Plan Review")

    if tasks:
        table = Table(
            title="Proposed Task Plan",
            border_style=C_PLAN,
            show_lines=True,
            expand=True
        )
        table.add_column("#", style="dim", width=4)
        table.add_column("Task", style="bold", min_width=35)
        table.add_column("Dept", style=C_AGENT, width=14)
        table.add_column("Prio", style="yellow", width=8)
        table.add_column("Depends", style="dim", width=16)

        for i, t in enumerate(tasks, 1):
            title = t.get("title", "")[:50] + ("..." if len(t.get("title", "")) > 50 else "")
            dept = t.get("department", "—")
            prio = str(t.get("priority", "?"))
            deps = ", ".join(t.get("depends_on", []) or ["—"])
            table.add_row(str(i), title, dept, prio, deps)

        console.print(table)
    else:
        console.print(Panel(
            textwrap.shorten(plan_text, width=1000, placeholder="..."),
            title=f"[{C_PLAN}]Development Plan[/{C_PLAN}]",
            border_style=C_PLAN
        ))

    print_separator()
    console.print(
        f"[{C_HITL}]Plan ready. How do you want to proceed?[/{C_HITL}]\n"
        f"  [bold green]y[/bold green]   → approve & proceed\n"
        f"  [bold yellow]e[/bold yellow]   → approve with edits\n"
        f"  [bold red]n[/bold red]    → reject & regenerate\n"
    )

    with spinner_context("Awaiting decision..."):
        choice = Prompt.ask(
            f"[{C_USER}]Decision[/{C_USER}]",
            choices=["y", "e", "n", "yes", "edit", "no"],
            default="y"
        ).lower().strip()

    edit_instructions = ""
    approved = choice in ("y", "yes", "e", "edit")

    if choice in ("e", "edit"):
        edit_instructions = Prompt.ask(
            f"[{C_USER}]Describe your changes[/{C_USER}]"
        )

    # Log approval
    if session_id and run_id:
        decision = "approved" if approved else "rejected"
        if edit_instructions:
            decision += "_with_edits"
        try:
            from meta_orchestrator.memory.chat_session import add_turn
            add_turn(session_id, run_id, "hitl", f"Plan {decision}. Notes: {edit_instructions}", agent_name, "planner_node", "approval_response")
        except Exception:
            pass

    print_separator()
    return approved, edit_instructions


# ═══════════════════════════════════════════════════════════════
# BUILD PROGRESS DISPLAY
# ═══════════════════════════════════════════════════════════════

def print_node_start(node_name: str, model_name: str = "") -> None:
    model_tag = f" [dim]({model_name})[/dim]" if model_name else ""
    console.print(f"\n[{C_AGENT}]▶ Starting {node_name}[/{C_AGENT}]{model_tag}")


def print_node_done(
    node_name:     str,
    files_written: list | None = None,
    errors:        list | None = None,
) -> None:
    status = "[bright_green]✓ Done[/bright_green]" if not errors else "[red]✗ Issues[/red]"
    files_tag = f"  [dim]{len(files_written or [])} files[/dim]" if files_written else ""
    err_tag   = f"  [red]{len(errors or [])} errors[/red]" if errors else ""
    console.print(f"{status} {node_name}{files_tag}{err_tag}")


def print_build_summary(
    project_path:  str,
    files_written: list,
    errors:        list,
    iterations:    int,
    run_id:        str = "",
) -> None:
    print_separator("Build Complete")
    status = "SUCCESS" if not errors else "COMPLETED WITH ISSUES"
    color  = C_SUCCESS if not errors else "yellow"

    console.print(Panel(
        f"[bold {color}]{status}[/bold {color}]\n\n"
        f"  Project path  : [cyan]{project_path}[/cyan]\n"
        f"  Files created : [green]{len(files_written)}[/green]\n"
        f"  Iterations    : [yellow]{iterations}[/yellow]\n"
        f"  Errors        : [red]{len(errors)}[/red]\n"
        + (f"  Run ID        : [dim]{run_id}[/dim]" if run_id else ""),
        border_style=color,
        expand=False
    ))
    print_separator()