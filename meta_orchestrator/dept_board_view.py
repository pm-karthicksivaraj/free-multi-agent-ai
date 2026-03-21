# ============================================================
# meta_orchestrator/dept_board_view.py — v1
#
# ClawTeam-style Rich Live dashboard for dept sessions.
# Shows all tasks, their status, score, RAM, and timing
# in a real-time updating terminal panel.
#
# Inspired by ClawTeam's `clawteam board attach` tmux view
# and FastAgent's Kanban status board.
#
# Usage in dept_session.py:
#   board = DeptBoardView(dept="finance", session_id="abc123")
#   board.start()
#   board.update_task(task)         # call from any thread
#   board.set_phase("merging")
#   board.stop(stats)
# ============================================================
from __future__ import annotations

import threading
import time
from typing import Dict, List, Optional

try:
    from rich.console    import Console
    from rich.live       import Live
    from rich.table      import Table
    from rich.panel      import Panel
    from rich.columns    import Columns
    from rich.text       import Text
    from rich.layout     import Layout
    from rich.progress   import (
        Progress, SpinnerColumn, BarColumn,
        TextColumn, TimeElapsedColumn,
    )
    from rich            import box as rich_box
    _RICH = True
except ImportError:
    _RICH = False

STATUS_ICONS = {
    "waiting":  "⏳",
    "ready":    "🟡",
    "running":  "🔄",
    "done":     "✅",
    "failed":   "❌",
    "skipped":  "⏭️ ",
}

PRIORITY_ICONS = {
    "critical": "🔴",
    "high":     "🟠",
    "normal":   "🟡",
    "low":      "🟢",
    "post":     "🔵",
}


def _log(msg: str) -> None:
    try:
        from core.utils import log_to_file
        log_to_file(f"[board_view] {msg}")
    except Exception:
        pass


# ══════════════════════════════════════════════════════════════

class DeptBoardView:
    """
    Real-time Rich Live board showing all task statuses.

    Thread-safe — update_task() can be called from worker threads.
    Renders at ~4fps via Rich Live.
    """

    def __init__(
        self,
        dept:       str,
        session_id: str,
        total:      int = 0,
    ) -> None:
        self.dept       = dept.upper()
        self.session_id = session_id[:8]
        self.total      = total
        self._start_ts  = time.time()
        self._phase     = "initialising"

        self._lock  = threading.Lock()
        self._rows: Dict[str, dict] = {}      # task_id → display dict
        self._stats_override: Optional[dict] = None

        self._live:   Optional["Live"] = None
        self._thread: Optional[threading.Thread] = None
        self._stop_evt = threading.Event()

    # ── Lifecycle ─────────────────────────────────────────────

    def start(self) -> None:
        """Start Live render loop in background thread."""
        if not _RICH:
            return
        self._stop_evt.clear()
        self._thread = threading.Thread(
            target   = self._render_loop,
            daemon   = True,
            name     = f"board_{self.dept}",
        )
        self._thread.start()
        _log(f"board started: dept={self.dept}")

    def stop(self, stats: Optional[dict] = None) -> None:
        """Stop Live render — print final static table."""
        self._stats_override = stats
        self._set_phase("complete")
        self._stop_evt.set()
        if self._thread:
            self._thread.join(timeout=3.0)
        if _RICH:
            self._print_final(stats)
        _log(f"board stopped: dept={self.dept}")

    # ── Task update API ───────────────────────────────────────

    def register_task(self, task) -> None:
        """Register a new task row."""
        with self._lock:
            self._rows[task.id] = {
                "id":       task.id,
                "sub_task": task.sub_task[:50],
                "status":   "waiting",
                "priority": getattr(task, "priority", "normal"),
                "score":    None,
                "duration": None,
                "tokens":   getattr(task, "estimated_tokens", None),
            }

    def update_task(self, task) -> None:
        """Update task row from any thread."""
        with self._lock:
            if task.id not in self._rows:
                self._rows[task.id] = {"sub_task": task.sub_task[:50]}

            status = str(task.status.value
                         if hasattr(task.status, "value")
                         else task.status).lower()

            self._rows[task.id].update({
                "status":   status,
                "score":    getattr(task, "score", None),
                "duration": getattr(task, "duration", None),
            })

    def set_phase(self, phase: str) -> None:
        self._set_phase(phase)

    def _set_phase(self, phase: str) -> None:
        with self._lock:
            self._phase = phase

    # ── Render ────────────────────────────────────────────────

    def _render_loop(self) -> None:
        """Background thread — refreshes Live display at 4fps."""
        if not _RICH:
            return
        console = Console()
        try:
            with Live(
                self._build_panel(),
                console     = console,
                refresh_per_second = 4,
                screen      = False,
                transient   = True,   # clears when stopped
            ) as live:
                self._live = live
                while not self._stop_evt.is_set():
                    live.update(self._build_panel())
                    time.sleep(0.25)
        except Exception as e:
            _log(f"render_loop error: {e}")
        finally:
            self._live = None

    def _build_panel(self) -> Panel:
        """Build the full Rich panel — called at 4fps."""
        elapsed = round(time.time() - self._start_ts, 1)

        with self._lock:
            rows      = list(self._rows.values())
            phase     = self._phase
            total     = self.total or len(rows)

        done    = sum(1 for r in rows if r.get("status") == "done")
        failed  = sum(1 for r in rows if r.get("status") == "failed")
        running = sum(1 for r in rows if r.get("status") == "running")

        # ── Header strip ──────────────────────────────────────
        header = Text()
        header.append(f"  DEPT: ", style="bold cyan")
        header.append(f"{self.dept}", style="bold white")
        header.append(f"  │  SESSION: ", style="dim")
        header.append(f"{self.session_id}", style="dim white")
        header.append(f"  │  PHASE: ", style="dim")
        header.append(f"{phase.upper()}", style="bold yellow")
        header.append(f"  │  ⏱ {elapsed}s", style="dim")

        # ── Task table ────────────────────────────────────────
        task_table = Table(
            box         = rich_box.SIMPLE_HEAD,
            show_header = True,
            header_style= "bold dim",
            padding     = (0, 1),
            expand      = True,
        )
        task_table.add_column("#",         width=3,  style="dim")
        task_table.add_column("Sub-task",  min_width=38, style="white")
        task_table.add_column("Pri",       width=4)
        task_table.add_column("Status",    width=12)
        task_table.add_column("Score",     width=7,  style="green")
        task_table.add_column("Time",      width=7,  style="yellow")

        for i, row in enumerate(rows, 1):
            status_raw = row.get("status", "waiting")
            icon       = STATUS_ICONS.get(status_raw, "?")
            p_icon     = PRIORITY_ICONS.get(
                row.get("priority", "normal"), "🟡"
            )
            score_str  = (
                f"{row['score']:.2f}" if row.get("score") else "—"
            )
            dur_str    = (
                f"{row['duration']}s" if row.get("duration") else "—"
            )
            status_str = f"{icon} {status_raw}"

            # Colour status cell
            if status_raw == "running":
                status_cell = Text(status_str, style="bold cyan")
            elif status_raw == "done":
                status_cell = Text(status_str, style="bold green")
            elif status_raw == "failed":
                status_cell = Text(status_str, style="bold red")
            else:
                status_cell = Text(status_str, style="dim")

            task_table.add_row(
                str(i),
                row.get("sub_task", "")[:50],
                p_icon,
                status_cell,
                score_str,
                dur_str,
            )

        # ── Stats strip ───────────────────────────────────────
        from core.dept_resource_manager import DeptResourceManager
        mgr = DeptResourceManager.get()
        ram = mgr.ram_pct()
        ram_style = (
            "bold red"    if ram > 88
            else "yellow" if ram > 78
            else "green"
        )

        stats_table = Table(
            box         = rich_box.SIMPLE,
            show_header = False,
            padding     = (0, 2),
        )
        stats_table.add_column("k", style="bold cyan")
        stats_table.add_column("v", style="white")
        stats_table.add_row("Tasks",   f"{done}/{total} done  {failed} failed  {running} running")
        stats_table.add_row("RAM",     Text(f"{ram:.1f}%", style=ram_style))
        stats_table.add_row("Models",  str(mgr.active_model_count()))

        from rich.rule import Rule
        from rich.console import Group as RGroup
        body = RGroup(header, Rule(style="dim"), task_table, Rule(style="dim"), stats_table)

        border_style = (
            "red"    if failed > 0
            else "green" if done == total and total > 0
            else "cyan"
        )

        return Panel(
            body,
            title        = f"[bold]✦ FREE-MULTIAGENT-AI[/bold]",
            border_style = border_style,
            padding      = (0, 1),
        )

    def _print_final(self, stats: Optional[dict]) -> None:
        """Print a static final summary after Live stops."""
        if not _RICH:
            return
        console = Console()
        elapsed = round(time.time() - self._start_ts, 1)

        with self._lock:
            rows = list(self._rows.values())

        done   = sum(1 for r in rows if r.get("status") == "done")
        failed = sum(1 for r in rows if r.get("status") == "failed")
        total  = self.total or len(rows)

        avg_score = None
        if stats:
            avg_score = stats.get("avg_score")

        colour = "green" if failed == 0 else "yellow"
        lines  = [
            f"[bold]Tasks[/bold]      : {done}/{total} done  {failed} failed",
            f"[bold]Avg score[/bold]  : {avg_score or '—'}",
            f"[bold]Total time[/bold] : {elapsed}s",
        ]
        console.print(Panel(
            "\n".join(lines),
            title        = "[bold green]✦ SESSION COMPLETE[/bold green]"
                           if failed == 0
                           else "[bold yellow]⚠ SESSION PARTIAL[/bold yellow]",
            border_style = colour,
        ))
