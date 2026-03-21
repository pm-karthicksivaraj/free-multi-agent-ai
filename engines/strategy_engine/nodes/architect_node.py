# ============================================================
# engines/strategy_engine/nodes/architect_node.py — v3.0
# Architecture Design Node (LM Studio via model_preference)
# ============================================================

from __future__ import annotations

import sys
import os
import time
import psutil

from core.model_manager import release_agent_slot
from meta_orchestrator.persona_manager import select_department_persona

_NODE_DIR     = os.path.dirname(os.path.abspath(__file__))
_PROJECT_ROOT = os.path.abspath(os.path.join(_NODE_DIR, "..", "..", ".."))
if _PROJECT_ROOT not in sys.path:
    sys.path.insert(0, _PROJECT_ROOT)

from rich.console import Console
from rich.panel import Panel
from rich.table import Table
from rich.text import Text

console = Console()

# Safe imports
try:
    from meta_orchestrator.state import BuildState, compute_error_hash
except ImportError:
    from meta_orchestrator.state import BuildState, compute_error_hash   # runtime fallback

try:
    from model_manager import switch_for_agent
except ImportError:
    def switch_for_agent(r, **kw): pass

try:
    from core.progress_display import NodeProgress
except ImportError:
    class NodeProgress:
        def __init__(self, *a, **k): pass
        def start(self): pass
        def stop(self, *a): pass

# New: unified model selection
from core.model_preference import get_model_profile
from llm.config import get_llm_for_role


def show_architect_start(model: str, backend: str, ram_before: float):
    console.print()
    console.print(Panel(
        Text.assemble(
            ("🏛️ AGENT: ", "bold cyan"),
            ("ARCHITECT", "bold green"),
            ("\n   Model: ", "dim"),
            (model, "yellow"),
            ("\n   Backend: ", "dim"),
            (backend, "magenta"),
        ),
        title="[bold blue]▶ Designing Architecture[/bold blue]",
        border_style="blue",
        padding=(1, 2),
    ))
    table = Table(show_header=False, box=None, padding=(0, 2))
    table.add_column("Key", style="cyan", width=20)
    table.add_column("Value", style="white")
    table.add_row("💾 RAM Before", f"{ram_before:.2f} GB")
    table.add_row("⏰ Started",    time.strftime("%H:%M:%S"))
    console.print(table)
    console.print("  [dim]⏳ Generating architecture...[/dim]")


def show_architect_end(success: bool, duration: float, ram_before: float, ram_after: float,
                       prompt_tokens: int = 0, completion_tokens: int = 0, tps: float = 0,
                       error: str = ""):
    status_icon  = "✅" if success else "❌"
    status_color = "green" if success else "red"
    ram_delta    = (ram_after - ram_before) * 1024  # MB

    console.print()
    console.print(Panel(
        Text.assemble(
            (f"{status_icon} ", f"bold {status_color}"),
            ("ARCHITECT COMPLETE", f"bold {status_color}"),
            ("\n   Duration: ", "dim"),
            (f"{duration:.2f}s", "cyan"),
        ),
        title=f"[bold {status_color}]◆ Architecture Done[/bold {status_color}]",
        border_style=status_color,
        padding=(1, 2),
    ))

    table = Table(show_header=False, box=None, padding=(0, 2))
    table.add_column("Metric", style="cyan", width=20)
    table.add_column("Value",  style="white")
    table.add_row("⏱ Duration",  f"{duration:.2f} seconds")
    table.add_row("💾 RAM Delta", f"{ram_delta:+.1f} MB")
    table.add_row("📊 RAM After", f"{ram_after:.2f} GB")

    if prompt_tokens > 0:
        table.add_row("🔤 Input Tokens",  f"{prompt_tokens:,}")
    if completion_tokens > 0:
        table.add_row("📝 Output Tokens", f"{completion_tokens:,}")
    if tps > 0:
        table.add_row("⚡ Tokens/sec",    f"{tps:.1f}")
    if error:
        table.add_row("❌ Error", error[:100])

    console.print(table)


def architect_node(state: BuildState) -> dict:
    from core.model_manager import release_agent_slot
    cfg        = state.get("agent_config")
    agent_name = cfg.agent_name if cfg else "architect"

    try:
        """
        Design system architecture based on requirements.
        Uses unified get_model_profile() + get_llm_for_role().
        """
        request      = state.get("request", "")
        project_type = state.get("project_type", "")
        framework    = state.get("framework", "")
        language     = state.get("language", "")
        domain       = state.get("domain", "")

        # Switch agent (for logging)
        persona = select_department_persona(state, department="applications_engineering")

        switch_for_agent("architect")

        # Resolve model+backend from central config
        profile = get_model_profile("architect", request=request, category=domain)
        model   = profile["name"]
        backend = profile["backend"]

        ram_before = psutil.virtual_memory().used / (1024 ** 3)
        show_architect_start(model, backend, ram_before)

        # Build prompt
        prompt = f"""You are a senior software architect. Design the architecture for the following project.

            REQUEST:
            {request}

            PROJECT CONTEXT:
            - Type: {project_type}
            - Framework: {framework}
            - Language: {language}

            Provide a concise architecture document with:
            1. HIGH-LEVEL OVERVIEW (2-3 sentences)
            2. KEY COMPONENTS/MODULES (list 4-6 main components)
            3. DATA FLOW (brief description)
            4. FILE STRUCTURE (list main files/folders)
            5. TECHNOLOGY STACK (confirm or suggest improvements)

            Keep the response focused and actionable. Maximum 500 words."""

        start_time = time.time()
        prog = NodeProgress("architect", persona.role_id or "design")
        prog.start()

        try:
            llm = get_llm_for_role("architect")
            # LangChain LLM interface: .predict(prompt)
            content = llm.predict(prompt)

            duration  = time.time() - start_time
            ram_after = psutil.virtual_memory().used / (1024 ** 3)

            show_architect_end(
                success=True,
                duration=duration,
                ram_before=ram_before,
                ram_after=ram_after,
            )
            prog.stop("✅ Architecture generated", "green")

            content_str = content if isinstance(content, str) else str(content)

            return {
                "current_agent":      persona.role_id,
                "current_department": persona.department,
                "architect_output":  content_str[:4000],
                "plan":              content_str[:2000],
                "framework_used":    "LangGraph/architect",
            }

        except Exception as e:
            duration  = time.time() - start_time
            ram_after = psutil.virtual_memory().used / (1024 ** 3)

            show_architect_end(
                success=False,
                duration=duration,
                ram_before=ram_before,
                ram_after=ram_after,
                error=str(e),
            )
            prog.stop(f"❌ Architecture failed: {e}", "red")

            fallback = f"""
                # Architecture for {project_type or 'project'}

                ## High-Level Overview
                Standard {framework or 'application'} architecture with clear separation of concerns.

                ## Key Components
                1. UI Layer - {framework or 'UI'} components
                2. Business Logic - Core functionality
                3. Data Layer - State management / persistence
                4. Utilities - Helper functions

                ## File Structure
                - src/
                - ui/
                - core/
                - data/
                - shared/

                ## Technology Stack
                - Framework: {framework or 'As specified'}
                - Language: {language or 'As specified'}
                """

            return {
                "current_agent":      persona.role_id,
                "current_department": persona.department,
                "architect_output": fallback,
                "plan":             fallback,
                "errors":           [str(e)],
                "framework_used":   "LangGraph/architect",
            }
    finally:
        release_agent_slot(agent_name)

__all__ = ["architect_node"]
