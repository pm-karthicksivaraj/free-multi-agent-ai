# ============================================================
# progress_display.py — Modern Rich Node Progress v2
# ============================================================
from __future__ import annotations

import time
import threading
from typing import Optional

from rich.console import Console
from rich.live import Live
from rich.table import Table
from rich.progress import Progress, SpinnerColumn, TextColumn, BarColumn, TimeElapsedColumn, TimeRemainingColumn
from rich import box

console = Console()


class NodeProgress:
    def __init__(self, *node_labels: str, total_steps: int = 10) -> None:
        self._labels = list(node_labels)
        self._active = node_labels[0] if node_labels else "Processing"
        self._start = time.time()
        self._live: Optional[Live] = None
        self._running = False
        self._lock = threading.Lock()
        self._progress = Progress(
            SpinnerColumn(spinner_name="dots9"),
            TextColumn("[progress.description]{task.description}"),
            BarColumn(bar_width=None),
            "[progress.percentage]{task.percentage:>3.0f}%",
            TimeElapsedColumn(),
            TimeRemainingColumn(),
            transient=True
        )
        self._task_id = self._progress.add_task(
            description=f"[cyan]{self._active}[/cyan]",
            total=total_steps,
            completed=0
        )

    def set_active(self, node: str) -> None:
        with self._lock:
            self._active = node
            self._progress.update(
                self._task_id,
                description=f"[cyan]{node}[/cyan]",
                completed=self._progress.tasks[self._task_id].completed + 1
            )

    def advance(self, amount: float = 1.0) -> None:
        with self._lock:
            self._progress.advance(self._task_id, amount)

    def start(self) -> None:
        if self._running:
            return
        self._running = True
        self._live = Live(
            self._progress,
            console=console,
            refresh_per_second=8,
            transient=True
        )
        self._live.start()
        threading.Thread(target=self._refresh_loop, daemon=True).start()

    def _refresh_loop(self) -> None:
        while self._running:
            if self._live:
                self._live.update(self._progress)
            time.sleep(0.4)

    def stop(self, label: str = "", color: str = "green") -> None:
        self._running = False
        if self._live:
            try:
                self._progress.update(
                    self._task_id,
                    description=f"[{color}]{label or 'Completed'}[/{color}]",
                    completed=self._progress.tasks[self._task_id].total
                )
                self._live.update(self._progress)
                time.sleep(0.6)  # brief flash of completion
                self._live.stop()
            except Exception:
                pass
            self._live = None

    def __enter__(self) -> "NodeProgress":
        self.start()
        return self

    def __exit__(self, exc_type, exc_val, exc_tb) -> bool:
        self.stop("Failed" if exc_type else "Done", "red" if exc_type else "green")
        return False


# Quick usage example (for testing)
if __name__ == "__main__":
    with NodeProgress("Intake", "Planner", "Coder", total_steps=12) as prog:
        for i in range(12):
            time.sleep(0.6)
            prog.set_active(["Intake", "Planner", "Coder", "Validate"][i % 4])
            prog.advance()