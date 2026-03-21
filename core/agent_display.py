# ============================================================
# agent_display.py — Rich Agent Progress Display v1.1
#
# Changes from v1.0:
# 1.  AgentStats field names corrected: mb → gb throughout
#     BUG: ram_before_mb, ram_after_mb, ram_delta_mb were named "mb"
#          but psutil returns bytes → dividing by 1024³ gives GB not MB
#          This was caught during code review — values were ~14.0 (GB)
#          but field names said MB, confusing anyone reading the code
#     FIX: renamed to ram_before_gb, ram_after_gb, ram_delta_gb
#          All references inside start_agent(), end_agent(),
#          _render_agent_start(), _render_agent_end(),
#          and show_pipeline_summary() updated to match
#
# All display logic, Rich UI, table structure unchanged.
# ============================================================

import os
import time
import psutil
from datetime import datetime
from dataclasses import dataclass
from typing import Optional, Dict, List
from rich.console import Console
from rich.panel import Panel
from rich.table import Table
from rich.text import Text
from rich.progress import Progress, SpinnerColumn, TextColumn, BarColumn
from rich.live import Live
from rich.layout import Layout
from rich.columns import Columns


@dataclass
class AgentStats:
    """Statistics for an agent execution."""
    agent_name: str
    role: str
    task: str
    model: str
    backend: str            # "Ollama" or "LM Studio"
    start_time: float
    end_time: Optional[float] = None
    duration: Optional[float] = None
    input_tokens: int = 0
    output_tokens: int = 0
    tokens_per_second: float = 0.0
    ram_before_gb: float = 0.0    # FIX v1.1: was ram_before_mb (values are GB)
    ram_after_gb: float = 0.0     # FIX v1.1: was ram_after_mb
    ram_delta_gb: float = 0.0     # FIX v1.1: was ram_delta_mb
    status: str = "pending"       # pending, running, success, failed
    result: str = ""
    error: str = ""


class AgentProgressDisplay:
    """
    Rich terminal display for agent progress.
    Shows detailed information about each agent execution.
    """

    def __init__(self):
        self.console = Console()
        self.agents: Dict[str, AgentStats] = {}
        self.start_time = time.time()
        self.current_agent: Optional[str] = None

    def start_agent(
        self,
        agent_name: str,
        role: str,
        task: str,
        model: str,
        backend: str = "Ollama",
    ) -> None:
        """Start tracking a new agent."""
        agent_id = f"{agent_name}_{time.time()}"

        # RAM used — convert bytes → GB
        ram_before_gb = psutil.virtual_memory().used / (1024 ** 3)

        stats = AgentStats(
            agent_name=agent_name,
            role=role,
            task=task,
            model=model,
            backend=backend,
            start_time=time.time(),
            ram_before_gb=ram_before_gb,   # FIX v1.1: correct field name
            status="running",
        )

        self.agents[agent_id] = stats
        self.current_agent = agent_id

        self._render_agent_start(stats)

    def end_agent(
        self,
        agent_name: str,
        success: bool = True,
        result: str = "",
        error: str = "",
        tokens_in: int = 0,
        tokens_out: int = 0,
        tps: float = 0.0,
    ) -> None:
        """End tracking for an agent."""
        agent_id = None
        for aid in self.agents:
            if aid.startswith(agent_name):
                agent_id = aid
                break

        if not agent_id:
            return

        stats = self.agents[agent_id]
        stats.end_time = time.time()
        stats.duration = stats.end_time - stats.start_time
        stats.status = "success" if success else "failed"
        stats.result = result[:200] if result else ""
        stats.error = error[:200] if error else ""
        stats.input_tokens = tokens_in
        stats.output_tokens = tokens_out
        stats.tokens_per_second = tps

        # RAM used after — convert bytes → GB
        stats.ram_after_gb = psutil.virtual_memory().used / (1024 ** 3)   # FIX v1.1
        stats.ram_delta_gb = stats.ram_after_gb - stats.ram_before_gb     # FIX v1.1

        self._render_agent_end(stats)

        self.current_agent = None

    def _render_agent_start(self, stats: AgentStats) -> None:
        """Render the start of an agent execution."""
        self.console.print()
        self.console.print(
            Panel(
                Text.assemble(
                    ("🤖 AGENT STARTED: ", "bold cyan"),
                    (stats.agent_name, "bold green"),
                    (" (", "dim"),
                    (stats.role, "yellow"),
                    (")", "dim"),
                ),
                title="[bold blue]Agent Execution[/bold blue]",
                border_style="blue",
                padding=(1, 2),
            )
        )

        table = Table(show_header=False, box=None, padding=(0, 2))
        table.add_column("Key", style="cyan", width=18)
        table.add_column("Value", style="white")

        table.add_row("📋 Task",       stats.task[:80])
        table.add_row("🎯 Model",      f"{stats.model} ({stats.backend})")
        table.add_row("💾 RAM Before", f"{stats.ram_before_gb:.2f} GB")   # FIX v1.1
        table.add_row("⏰ Started",    datetime.fromtimestamp(stats.start_time).strftime("%H:%M:%S"))

        self.console.print(table)

    def _render_agent_end(self, stats: AgentStats) -> None:
        """Render the end of an agent execution."""
        status_color = "green" if stats.status == "success" else "red"
        status_icon  = "✅" if stats.status == "success" else "❌"

        self.console.print()
        self.console.print(
            Panel(
                Text.assemble(
                    (f"{status_icon} AGENT FINISHED: ", f"bold {status_color}"),
                    (stats.agent_name, "bold white"),
                    (" (", "dim"),
                    (f"{stats.duration:.2f}", "cyan"),
                    ("s)", "dim"),
                ),
                title=f"[bold {status_color}]Agent Complete[/bold {status_color}]",
                border_style=status_color,
                padding=(1, 2),
            )
        )

        table = Table(show_header=False, box=None, padding=(0, 2))
        table.add_column("Metric", style="cyan", width=20)
        table.add_column("Value", style="white")

        table.add_row("⏱ Duration",  f"{stats.duration:.2f} seconds")

        # FIX v1.1: correct field name + unit label
        ram_delta_str = f"{stats.ram_delta_gb:+.2f} GB"
        table.add_row("💾 RAM Delta", ram_delta_str)
        table.add_row("📊 RAM After", f"{stats.ram_after_gb:.2f} GB")    # FIX v1.1

        if stats.input_tokens > 0:
            table.add_row("🔤 Input Tokens",  str(stats.input_tokens))
        if stats.output_tokens > 0:
            table.add_row("📝 Output Tokens", str(stats.output_tokens))
        if stats.tokens_per_second > 0:
            table.add_row("⚡ Tokens/sec",    f"{stats.tokens_per_second:.1f}")

        if stats.result:
            table.add_row("📤 Result", stats.result)
        if stats.error:
            table.add_row("❌ Error", stats.error)

        self.console.print(table)

    def show_pipeline_summary(self) -> None:
        """Show a summary of all agents in the pipeline."""
        if not self.agents:
            return

        self.console.print()
        self.console.print(
            Panel(
                "📊 PIPELINE EXECUTION SUMMARY",
                title="[bold magenta]Execution Summary[/bold magenta]",
                border_style="magenta",
                padding=(1, 2),
            )
        )

        table = Table(title="Agent Execution Summary")
        table.add_column("Agent",    style="cyan")
        table.add_column("Role",     style="yellow")
        table.add_column("Model",    style="green")
        table.add_column("Duration", style="blue")
        table.add_column("RAM Δ",    style="magenta")   # unit is GB — FIX v1.1
        table.add_column("Status",   style="white")

        total_duration = 0.0
        total_ram      = 0.0
        success_count  = 0
        fail_count     = 0

        for agent_id in self.agents:
            stats        = self.agents[agent_id]
            status_style = "green" if stats.status == "success" else "red"

            table.add_row(
                stats.agent_name,
                stats.role,
                stats.model,
                f"{stats.duration:.2f}s"        if stats.duration      else "N/A",
                f"{stats.ram_delta_gb:+.2f} GB" if stats.ram_delta_gb  else "N/A",  # FIX v1.1
                f"[{status_style}]{stats.status}[/{status_style}]",
            )

            if stats.duration:
                total_duration += stats.duration
            if stats.ram_delta_gb:                                # FIX v1.1
                total_ram += abs(stats.ram_delta_gb)             # FIX v1.1
            if stats.status == "success":
                success_count += 1
            else:
                fail_count += 1

        self.console.print(table)

        # Summary stats
        total_time = time.time() - self.start_time
        self.console.print()
        self.console.print(
            Panel(
                Text.assemble(
                    ("Total Pipeline Time: ",  "bold"),
                    (f"{total_time:.1f}s",     "cyan"),
                    ("  |  Agents: ",          "bold"),
                    (f"{len(self.agents)}",    "cyan"),
                    ("  |  Success: ",         "bold"),
                    (f"{success_count}",       "green"),
                    ("  |  Failed: ",          "bold"),
                    (f"{fail_count}",          "red"),
                    ("  |  Total RAM Δ: ",     "bold"),
                    (f"{total_ram:.2f} GB",    "magenta"),   # FIX v1.1: unit label
                ),
                title="[bold]Pipeline Totals[/bold]",
                border_style="bright_black",
            )
        )