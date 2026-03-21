# interactive_cli.py
# Phase 7b: Rich TUI for interactive multi-agent chat
# Handles: live streaming, clarification prompts, plan approval, HITL gates
from __future__ import annotations

import sys
import textwrap
from typing import Optional, Callable

from rich.console import Console
from rich.panel   import Panel
from rich.prompt  import Prompt, Confirm
from rich.table   import Table
from rich.text    import Text
from rich.live    import Live
from rich.spinner import Spinner
from rich.rule    import Rule
from rich import print as rprint

console = Console()

# ── Brand colours ─────────────────────────────────────────────
C_AGENT   = "cyan"
C_USER    = "green"
C_SYSTEM  = "yellow"
C_ERROR   = "red"
C_SUCCESS = "bright_green"
C_PLAN    = "blue"
C_HITL    = "magenta"


# ═══════════════════════════════════════════════════════════════
# PRINT HELPERS
# ═══════════════════════════════════════════════════════════════

def print_welcome(project_name: str = "", mode: str = "interactive") -> None:
    console.print(Rule(style="cyan"))
    console.print(
        Panel(
            f"[bold cyan]FREE-MULTIAGENT-AI[/bold cyan]\n"
            f"[dim]Local AI Software Factory  •  100% Offline[/dim]\n"
            f"[dim]Mode: [yellow]{mode}[/yellow]  •  Project: [green]{project_name or 'new'}[/green][/dim]",
            border_style="cyan",
            expand=False,
        )
    )
    console.print(Rule(style="cyan"))


def print_agent_message(
    agent_name: str,
    node_name:  str,
    message:    str,
    color:      str = C_AGENT,
) -> None:
    label = f"[{color}][{agent_name}][/{color}] [dim]({node_name})[/dim]"
    console.print(f"{label}  {message}")


def print_user_message(message: str) -> None:
    console.print(f"[{C_USER}][You][/{C_USER}]  {message}")


def print_system(message: str) -> None:
    console.print(f"[{C_SYSTEM}][system][/{C_SYSTEM}]  [dim]{message}[/dim]")


def print_error(message: str) -> None:
    console.print(f"[{C_ERROR}][error][/{C_ERROR}]  {message}")


def print_success(message: str) -> None:
    console.print(f"[{C_SUCCESS}]✅ {message}[/{C_SUCCESS}]")


def print_separator() -> None:
    console.print(Rule(style="dim"))


# ═══════════════════════════════════════════════════════════════
# STREAMING OUTPUT
# ═══════════════════════════════════════════════════════════════

def stream_tokens(
    agent_name:   str,
    node_name:    str,
    token_stream, # iterable of str tokens
    color:        str = C_AGENT,
) -> str:
    """
    Stream LLM tokens live to terminal.
    Returns full assembled content string.
    """
    label    = f"[{color}][{agent_name}][/{color}] [dim]({node_name})[/dim]  "
    full     = ""
    console.print(label, end="")
    for token in token_stream:
        console.print(token, end="", highlight=False)
        full += token
    console.print()  # newline after stream ends
    return full


def spinner_context(message: str):
    """Context manager: show spinner while doing background work."""
    return console.status(f"[dim]{message}[/dim]", spinner="dots")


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
    """
    Pause pipeline, ask user a clarification question.
    Records both question + answer in chat_session DB.
    Returns the user's answer string.
    """
    print_separator()
    console.print(
        Panel(
            f"[{C_HITL}]❓ Clarification needed[/{C_HITL}]\n\n"
            f"[bold]{question}[/bold]",
            border_style=C_HITL,
            title=f"[{C_HITL}]{agent_name}[/{C_HITL}]",
            expand=False,
        )
    )

    answer = Prompt.ask(f"[{C_USER}]Your answer[/{C_USER}]")
    print_separator()

    # Persist to chat DB if session active
    if session_id and run_id:
        try:
            from meta_orchestrator.memory.chat_session import add_turn
            add_turn(session_id, run_id, "agent",  question, agent_name, node_name, "clarification")
            add_turn(session_id, run_id, "user",   answer,   "",          "",         "clarification")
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
    """
    Display the planner's task board and ask for approval.

    Returns:
        (approved: bool, edit_instructions: str)
        - approved=True, edit_instructions=""      → proceed
        - approved=True, edit_instructions="..."   → proceed with edits injected
        - approved=False                            → abort / regenerate
    """
    print_separator()

    # Show task table if tasks list provided
    if tasks:
        table = Table(
            title="📋 Task Plan",
            border_style=C_PLAN,
            show_lines=True,
        )
        table.add_column("#",           style="dim",     width=4)
        table.add_column("Task",        style="bold",    min_width=30)
        table.add_column("Department",  style=C_AGENT,   width=14)
        table.add_column("Priority",    style="yellow",  width=10)
        table.add_column("Depends On",  style="dim",     width=16)

        for i, t in enumerate(tasks, 1):
            if isinstance(t, dict):
                title  = t.get("title", "")[:45]
                dept   = t.get("department", "")
                prio   = str(t.get("priority", ""))
                deps   = ", ".join(t.get("depends_on", []) or [])
            else:
                title  = getattr(t, "title", "")[:45]
                dept   = getattr(t, "department", "")
                prio   = str(getattr(t, "priority", ""))
                deps_r = getattr(t, "depends_on", []) or []
                deps   = ", ".join(deps_r)
            table.add_row(str(i), title, dept, prio, deps or "—")

        console.print(table)
    else:
        # Fallback: show raw plan text
        console.print(
            Panel(
                textwrap.shorten(plan_text, width=1200, placeholder="..."),
                title=f"[{C_PLAN}]📋 Development Plan[/{C_PLAN}]",
                border_style=C_PLAN,
            )
        )

    print_separator()
    console.print(
        f"[{C_HITL}]Plan ready. How do you want to proceed?[/{C_HITL}]\n"
        f"  [bold]y[/bold]      → approve and start coding\n"
        f"  [bold]e[/bold]      → approve with edits (you'll describe changes)\n"
        f"  [bold]n[/bold]      → reject and regenerate plan\n"
    )

    choice = Prompt.ask(
        f"[{C_USER}]Choice[/{C_USER}]",
        choices=["y", "e", "n", "yes", "no", "edit"],
        default="y",
    ).lower().strip()

    edit_instructions = ""

    if choice in ("e", "edit"):
        edit_instructions = Prompt.ask(
            f"[{C_USER}]Describe your changes[/{C_USER}]"
        )
        approved = True
        _log_approval(session_id, run_id, agent_name, "approved_with_edits", edit_instructions)
    elif choice in ("y", "yes"):
        approved = True
        _log_approval(session_id, run_id, agent_name, "approved", "")
    else:
        approved = False
        _log_approval(session_id, run_id, agent_name, "rejected", "")

    print_separator()
    return approved, edit_instructions


def _log_approval(
    session_id: str,
    run_id:     str,
    agent_name: str,
    decision:   str,
    notes:      str,
) -> None:
    if not session_id or not run_id:
        return
    try:
        from meta_orchestrator.memory.chat_session import add_turn
        add_turn(
            session_id, run_id,
            role       = "hitl",
            content    = f"Plan {decision}. Notes: {notes}" if notes else f"Plan {decision}.",
            agent_name = agent_name,
            node_name  = "planner_node",
            turn_type  = "approval_response",
            metadata   = {"decision": decision, "edit_notes": notes},
        )
    except Exception:
        pass


# ═══════════════════════════════════════════════════════════════
# BUILD PROGRESS DISPLAY
# ═══════════════════════════════════════════════════════════════

def print_node_start(node_name: str, model_name: str = "") -> None:
    model_tag = f" [dim]({model_name})[/dim]" if model_name else ""
    console.print(f"\n[{C_AGENT}]▶ {node_name}[/{C_AGENT}]{model_tag}")


def print_node_done(
    node_name:     str,
    files_written: list | None = None,
    errors:        list | None = None,
) -> None:
    status = "[bright_green]✅[/bright_green]" if not errors else "[red]❌[/red]"
    files_tag = (
        f"  [dim]{len(files_written)} file(s) written[/dim]"
        if files_written else ""
    )
    err_tag = (
        f"  [red]{len(errors)} error(s)[/red]"
        if errors else ""
    )
    console.print(f"{status} {node_name}{files_tag}{err_tag}")


def print_build_summary(
    project_path:  str,
    files_written: list,
    errors:        list,
    iterations:    int,
    run_id:        str = "",
) -> None:
    print_separator()
    status = "✅ SUCCESS" if not errors else "⚠️  COMPLETED WITH ERRORS"
    color  = C_SUCCESS if not errors else "yellow"
    console.print(
        Panel(
            f"[bold {color}]{status}[/bold {color}]\n\n"
            f"  Project   : [cyan]{project_path}[/cyan]\n"
            f"  Files     : [green]{len(files_written)}[/green]\n"
            f"  Iterations: [yellow]{iterations}[/yellow]\n"
            f"  Errors    : [red]{len(errors)}[/red]\n"
            + (f"  Run ID    : [dim]{run_id}[/dim]" if run_id else ""),
            title="Build Complete",
            border_style=color,
        )
    )
    print_separator()
