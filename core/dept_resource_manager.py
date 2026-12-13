# ============================================================
# core/dept_resource_manager.py — v1
#
# Singleton that tracks RAM + active model + thread count.
# Called before every model load in llm_queue.py and
# dept_session.py to prevent OOM on local machines.
#
# Guarantees:
#   - Never >1 Ollama model loaded at once
#   - Hard block when RAM > RAM_HARD_LIMIT_PCT
#   - Soft throttle when RAM > RAM_SOFT_LIMIT_PCT
#   - Thread-safe: all state behind a single RLock
#
# Inspired by ClawWork economic_tracker + FastAgent
# session pooling patterns.
# ============================================================
from __future__ import annotations

import threading
import time
import os
from typing import Optional

try:
    import psutil
    _PSUTIL = True
except ImportError:
    _PSUTIL = False

# ── Thresholds ────────────────────────────────────────────────
RAM_SOFT_LIMIT_PCT  = 80   # warn + throttle
RAM_HARD_LIMIT_PCT  = 90   # block spawn entirely
THROTTLE_SLEEP_SEC  = 2.0  # poll interval during throttle
MAX_THROTTLE_WAIT   = 60   # give up after 60s
MAX_CONCURRENT_LLMS = 1    # never load >1 Ollama model


def _log(msg: str) -> None:
    try:
        from core.utils import log_to_file
        log_to_file(f"[resource_mgr] {msg}")
    except Exception:
        pass


# ══════════════════════════════════════════════════════════════

class DeptResourceManager:
    """
    Singleton resource manager for all dept sessions.

    Usage:
        mgr = DeptResourceManager.get()
        mgr.wait_for_capacity(model="qwen3:8b")   # blocks if RAM tight
        mgr.register_model("qwen3:8b")            # mark as loaded
        ...
        mgr.release_model("qwen3:8b")             # mark as unloaded
    """

    _instance: Optional["DeptResourceManager"] = None
    _init_lock = threading.Lock()

    @classmethod
    def get(cls) -> "DeptResourceManager":
        if cls._instance is None:
            with cls._init_lock:
                if cls._instance is None:
                    cls._instance = cls()
        return cls._instance

    def __init__(self) -> None:
        self._lock          = threading.RLock()
        self._active_models: dict[str, int] = {}   # model → load count
        self._active_threads: int           = 0
        self._total_tasks_run: int          = 0
        self._total_tasks_ok:  int          = 0
        self._total_tasks_fail: int         = 0
        # Adaptive: how many DISTINCT models may stay loaded at once.
        # Default = 1 (the old M1-safe assumption); dept_session raises
        # this from the ExecutionPolicy on bigger machines.
        self._max_concurrent_llms = MAX_CONCURRENT_LLMS

    # ── RAM status ────────────────────────────────────────────

    def ram_pct(self) -> float:
        """Return current RAM usage percentage. 0.0 if psutil missing."""
        if not _PSUTIL:
            return 0.0
        try:
            return psutil.virtual_memory().percent
        except Exception:
            return 0.0

    def ram_available_gb(self) -> float:
        """Return available RAM in GB."""
        if not _PSUTIL:
            return 999.0
        try:
            return psutil.virtual_memory().available / (1024 ** 3)
        except Exception:
            return 999.0

    def is_ram_safe(self) -> bool:
        return self.ram_pct() < RAM_HARD_LIMIT_PCT

    def is_ram_comfortable(self) -> bool:
        return self.ram_pct() < RAM_SOFT_LIMIT_PCT

    # ── Model slot management ─────────────────────────────────

    def set_max_concurrent_llms(self, count: int) -> None:
        """
        Adaptive core hook (core/capability_profile.py): allow more
        distinct loaded models on machines with enough RAM.
        Parallel calls to the SAME loaded model were always allowed.
        """
        with self._lock:
            self._max_concurrent_llms = max(1, int(count))
        _log(f"max_concurrent_llms set to {self._max_concurrent_llms}")

    def active_model_count(self) -> int:
        with self._lock:
            return sum(self._active_models.values())

    def register_model(self, model: str) -> None:
        with self._lock:
            self._active_models[model] = (
                self._active_models.get(model, 0) + 1
            )
        _log(f"register_model: {model} | "
             f"total active={self.active_model_count()} "
             f"ram={self.ram_pct():.1f}%")

    def release_model(self, model: str) -> None:
        with self._lock:
            count = self._active_models.get(model, 0)
            if count <= 1:
                self._active_models.pop(model, None)
            else:
                self._active_models[model] = count - 1
        _log(f"release_model: {model} | "
             f"total active={self.active_model_count()}")

    # ── Capacity gate ─────────────────────────────────────────

    def wait_for_capacity(
        self,
        model:        str   = "",
        timeout_sec:  float = MAX_THROTTLE_WAIT,
    ) -> bool:
        """
        Block until it's safe to load/use a model.
        Returns True if capacity granted, False if timed out.

        Called before every LLM call in llm_queue.py.
        """
        start = time.time()

        while True:
            ram = self.ram_pct()
            active = self.active_model_count()

            # Hard block — RAM critical
            if ram >= RAM_HARD_LIMIT_PCT:
                _log(f"wait_for_capacity: RAM {ram:.1f}% > hard limit "
                     f"— throttling model={model}")
                self._try_eject_idle()

            # Hard block — too many distinct models loaded. Requests for
            # a model that is ALREADY loaded share it (that is the cheap
            # parallelism); only NEW models wait for a free slot.
            elif (
                active >= self._max_concurrent_llms
                and model
                and model not in self._active_models
            ):
                already = list(self._active_models.keys())
                _log(f"wait_for_capacity: {active} models active "
                     f"({already}) — waiting for slot")

            else:
                # Soft warn — but allow
                if ram >= RAM_SOFT_LIMIT_PCT:
                    _log(f"wait_for_capacity: RAM {ram:.1f}% "
                         f"(soft limit) — proceeding with caution")
                return True

            # Timeout check
            if time.time() - start > timeout_sec:
                _log(f"wait_for_capacity: TIMEOUT after {timeout_sec}s "
                     f"— proceeding anyway")
                return False

            time.sleep(THROTTLE_SLEEP_SEC)

    # ── Thread counter ────────────────────────────────────────

    def inc_threads(self) -> int:
        with self._lock:
            self._active_threads += 1
            return self._active_threads

    def dec_threads(self) -> int:
        with self._lock:
            self._active_threads = max(0, self._active_threads - 1)
            return self._active_threads

    # ── Task stats ────────────────────────────────────────────

    def record_task(self, success: bool) -> None:
        with self._lock:
            self._total_tasks_run += 1
            if success:
                self._total_tasks_ok += 1
            else:
                self._total_tasks_fail += 1

    def stats(self) -> dict:
        with self._lock:
            return {
                "active_models":  dict(self._active_models),
                "active_threads": self._active_threads,
                "ram_pct":        self.ram_pct(),
                "ram_avail_gb":   round(self.ram_available_gb(), 2),
                "tasks_run":      self._total_tasks_run,
                "tasks_ok":       self._total_tasks_ok,
                "tasks_fail":     self._total_tasks_fail,
            }

    def print_status(self) -> None:
        s = self.stats()
        try:
            from rich.console import Console
            from rich.table   import Table
            from rich         import box as rich_box
            c = Console()
            t = Table(
                title       = "Resource Status",
                box         = rich_box.SIMPLE,
                show_header = False,
            )
            t.add_column("Key",   style="bold cyan")
            t.add_column("Value", style="white")
            t.add_row("RAM usage",       f"{s['ram_pct']:.1f}%")
            t.add_row("RAM available",   f"{s['ram_avail_gb']} GB")
            t.add_row("Active models",   str(s["active_models"]))
            t.add_row("Active threads",  str(s["active_threads"]))
            t.add_row("Tasks run",       str(s["tasks_run"]))
            t.add_row("Success / Fail",  f"{s['tasks_ok']} / {s['tasks_fail']}")
            c.print(t)
        except ImportError:
            print(s)

    # ── Private helpers ───────────────────────────────────────

    def _try_eject_idle(self) -> None:
        """Best-effort: call Ollama to unload idle models."""
        try:
            from core.model_manager import eject_all_idle
            eject_all_idle()
        except Exception:
            pass
