from __future__ import annotations
import time
import threading
from typing import Optional

try:
    from rich.console import Console
    from rich.live import Live
    from rich.table import Table
    from rich import box
    _RICH = True
except ImportError:
    _RICH = False

console = Console() if _RICH else None


class NodeProgress:
    def __init__(self, *node_labels: str) -> None:
        self._labels    = list(node_labels)
        self._active    = node_labels[0] if node_labels else ""
        self._start     = time.time()
        self._live: Optional[Live] = None
        self._running   = False
        self._lock      = threading.Lock()

    def set_active(self, node: str) -> None:
        with self._lock:
            self._active = node

    def _make_table(self):
        if not _RICH:
            return ""
        t = Table(box=box.SIMPLE, show_header=False, padding=(0, 1), expand=False)
        t.add_column(width=3); t.add_column(width=20)
        t.add_column(width=20); t.add_column(width=12)
        elapsed = int(time.time() - self._start)
        m, s = divmod(elapsed, 60)
        ts = f"{m}m {s}s" if m else f"{s}s"
        with self._lock:
            active = self._active
        for label in self._labels:
            on = label == active
            t.add_row(
                "⚙️ " if on else "   ",
                f"[bold green]{label}[/bold green]" if on else f"[dim]{label}[/dim]",
                "[bold green]Running[/bold green]" if on else "[dim]waiting[/dim]",
                f"[dim]⏱  {ts}[/dim]" if on else "",
            )
        return t

    def start(self) -> None:
        if not _RICH or not console:
            return
        self._running = True
        self._live = Live(self._make_table(), console=console,
                          refresh_per_second=2, transient=True)
        self._live.start()
        threading.Thread(target=self._loop, daemon=True).start()

    def _loop(self) -> None:
        while self._running:
            if self._live:
                self._live.update(self._make_table())
            time.sleep(0.5)

    # ← KEY FIX: stop() takes only optional label, NOT exc_type/exc_val/exc_tb
    def stop(self, label: str = "", color: str = "") -> None:
        self._running = False
        if self._live:
            try: self._live.stop()
            except Exception: pass
            self._live = None

    def __enter__(self) -> "NodeProgress":
        self.start()
        return self

    # ← KEY FIX: __exit__ is separate — absorbs all 3 Python exception args
    def __exit__(self, exc_type, exc_val, exc_tb) -> bool:
        self.stop()
        return False
