# core/checkpoint.py — BuildState Checkpoint & Resume
#
# Saves BuildState to JSON after each node completes so a crashed run can
# resume mid-pipeline instead of starting from scratch.
#
# File layout:
#   output/checkpoints/{run_id}/
#       manifest.json          ← run metadata + list of completed nodes
#       01_router.json         ← state after router_node
#       02_architect.json      ← state after architect_node
#       03_coder.json          ← ...
#       ...
#
# Public API:
#   mgr = CheckpointManager(run_id)          ← run_id auto-generated from request hash
#   mgr.save(state, node_name)               ← call at end of each node wrapper
#   state, resume_after = mgr.load_latest()  ← None = start fresh
#   mgr.list_checkpoints()                   ← [(step, node_name, path), ...]
#
# LangGraph integration — wrap each node function:
#   from core.checkpoint import checkpoint_node
#   wrapped_coder = checkpoint_node("coder", run_id)(coder_node)
#
# CLI resume (future):
#   python main.py --resume <run_id>
# ============================================================
from __future__ import annotations

import hashlib
import json
import os
import re
import time
from datetime import datetime
from typing import Any, Callable, Optional

# ── Paths ─────────────────────────────────────────────────────
ROOT_DIR       = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CHECKPOINT_DIR = os.path.join(ROOT_DIR, "output", "checkpoints")
os.makedirs(CHECKPOINT_DIR, exist_ok=True)

# Keys to EXCLUDE from checkpoints (non-serialisable or too large)
_SKIP_KEYS = frozenset({
    "llm",
    "tools",
    "agents",
    "graph",
    # add any crewai/langgraph runtime objects here
})

# Max size of any single string value saved to JSON (truncated to keep files small)
_MAX_STRING_LEN = 8_000


# ══════════════════════════════════════════════════════════════
# HELPERS
# ══════════════════════════════════════════════════════════════

def _run_id_from_state(state: dict) -> str:
    """Generate a stable run_id from request + mode + timestamp."""
    request = str(state.get("request", "unknown"))[:120]
    mode    = str(state.get("mode", "new"))
    ts      = datetime.now().strftime("%Y%m%d_%H%M%S")
    slug    = re.sub(r"[^a-z0-9]", "_", request.lower())[:40]
    return f"{slug}_{mode}_{ts}"


def _sanitize_state(state: dict) -> dict:
    """
    Return a JSON-serialisable copy of state:
      - skip _SKIP_KEYS
      - truncate long strings
      - convert non-serialisable values to str
    """
    out: dict = {}
    for k, v in state.items():
        if k in _SKIP_KEYS:
            continue
        if isinstance(v, str) and len(v) > _MAX_STRING_LEN:
            v = v[:_MAX_STRING_LEN] + f"...[truncated {len(v) - _MAX_STRING_LEN} chars]"
        try:
            json.dumps(v)   # probe serialisability
            out[k] = v
        except (TypeError, ValueError):
            out[k] = str(v)
    return out


def _manifest_path(run_dir: str) -> str:
    return os.path.join(run_dir, "manifest.json")


def _step_filename(step: int, node_name: str) -> str:
    safe = re.sub(r"[^a-z0-9_]", "_", node_name.lower())
    return f"{step:02d}_{safe}.json"


# ══════════════════════════════════════════════════════════════
# CHECKPOINT MANAGER
# ══════════════════════════════════════════════════════════════

class CheckpointManager:
    """
    Manages checkpoints for one pipeline run.

    Typical usage in a node wrapper:
        mgr = CheckpointManager.from_state(state)
        # ... run node ...
        mgr.save(updated_state, "coder")
    """

    def __init__(self, run_id: str) -> None:
        self.run_id  = run_id
        self.run_dir = os.path.join(CHECKPOINT_DIR, run_id)
        os.makedirs(self.run_dir, exist_ok=True)
        self._step   = self._load_current_step()

    @classmethod
    def from_state(cls, state: dict) -> "CheckpointManager":
        """Create or re-attach a manager using run_id from state (or generate one)."""
        run_id = state.get("_run_id") or _run_id_from_state(state)
        return cls(run_id)

    # ── Step tracking ─────────────────────────────────────────

    def _load_current_step(self) -> int:
        manifest = self._read_manifest()
        return manifest.get("step", 0)

    def _read_manifest(self) -> dict:
        path = _manifest_path(self.run_dir)
        if not os.path.exists(path):
            return {}
        try:
            return json.loads(open(path, encoding="utf-8").read())
        except Exception:
            return {}

    def _write_manifest(self, node_name: str, extra: dict | None = None) -> None:
        manifest = self._read_manifest()
        manifest["run_id"]       = self.run_id
        manifest["step"]         = self._step
        manifest["last_node"]    = node_name
        manifest["updated_at"]   = datetime.now().isoformat()
        if "nodes" not in manifest:
            manifest["nodes"] = []
        manifest["nodes"].append({
            "step": self._step,
            "node": node_name,
            "ts":   datetime.now().isoformat(),
        })
        if extra:
            manifest.update(extra)
        with open(_manifest_path(self.run_dir), "w", encoding="utf-8") as f:
            json.dump(manifest, f, indent=2)

    # ── Save ──────────────────────────────────────────────────

    def save(self, state: dict, node_name: str) -> str:
        """
        Checkpoint BuildState after `node_name` completed.
        Returns the path of the saved file.
        """
        self._step += 1
        filename = _step_filename(self._step, node_name)
        path     = os.path.join(self.run_dir, filename)

        clean_state = _sanitize_state(state)
        clean_state["_run_id"]    = self.run_id
        clean_state["_node_name"] = node_name
        clean_state["_step"]      = self._step
        clean_state["_saved_at"]  = datetime.now().isoformat()

        with open(path, "w", encoding="utf-8") as f:
            json.dump(clean_state, f, indent=2)

        self._write_manifest(node_name)
        return path

    # ── Load ──────────────────────────────────────────────────

    def load_latest(self) -> tuple[Optional[dict], Optional[str]]:
        """
        Load the most recently saved checkpoint.
        Returns (state_dict, node_name) or (None, None) if no checkpoints exist.
        """
        checkpoints = self.list_checkpoints()
        if not checkpoints:
            return None, None
        _, node_name, path = checkpoints[-1]
        try:
            state = json.loads(open(path, encoding="utf-8").read())
            return state, node_name
        except Exception:
            return None, None

    def load_after_node(self, node_name: str) -> Optional[dict]:
        """
        Load the checkpoint saved immediately after `node_name`.
        Returns None if not found.
        """
        for _, n, path in self.list_checkpoints():
            if n == node_name:
                try:
                    return json.loads(open(path, encoding="utf-8").read())
                except Exception:
                    return None
        return None

    # ── Introspection ─────────────────────────────────────────

    def list_checkpoints(self) -> list[tuple[int, str, str]]:
        """
        Returns sorted list of (step, node_name, filepath).
        """
        results: list[tuple[int, str, str]] = []
        try:
            for fname in os.listdir(self.run_dir):
                if fname == "manifest.json":
                    continue
                m = re.match(r"^(\d+)_(.+)\.json$", fname)
                if m:
                    step      = int(m.group(1))
                    node_name = m.group(2)
                    results.append((step, node_name, os.path.join(self.run_dir, fname)))
        except Exception:
            pass
        return sorted(results, key=lambda x: x[0])

    def completed_nodes(self) -> list[str]:
        """Return list of node names that have been checkpointed."""
        return [n for _, n, _ in self.list_checkpoints()]

    def is_node_done(self, node_name: str) -> bool:
        safe = re.sub(r"[^a-z0-9_]", "_", node_name.lower())
        return safe in self.completed_nodes()

    def __repr__(self) -> str:
        return (f"CheckpointManager(run_id={self.run_id!r}, "
                f"step={self._step}, dir={self.run_dir!r})")


# ══════════════════════════════════════════════════════════════
# LANGGRAPH NODE WRAPPER
# ══════════════════════════════════════════════════════════════

def checkpoint_node(
    node_name: str,
    run_id:    str = "",
) -> Callable[[Callable], Callable]:
    """
    Decorator factory. Wraps a LangGraph node function so BuildState is
    automatically checkpointed after it returns.

    Usage in langgraph_engine.py:
        from core.checkpoint import checkpoint_node

        RUN_ID = ""   # set once at pipeline start from state["_run_id"]

        @checkpoint_node("coder", RUN_ID)
        def coder_node(state):
            ...

    Or apply dynamically in build_graph():
        wrapped = checkpoint_node("coder", run_id)(original_coder_node)
    """
    def decorator(fn: Callable) -> Callable:
        def wrapper(state: dict) -> dict:
            result = fn(state)
            try:
                rid = run_id or state.get("_run_id", "") or _run_id_from_state(state)
                mgr = CheckpointManager(rid)
                saved_path = mgr.save(result, node_name)
                # Inject run_id into state so downstream nodes can use it
                result["_run_id"] = rid
            except Exception as e:
                # Checkpoint failure must NEVER break the pipeline
                print(f"  ⚠️  Checkpoint save failed for '{node_name}': {e}")
            return result
        return wrapper
    return decorator


# ══════════════════════════════════════════════════════════════
# RESUME HELPER (for main.py --resume)
# ══════════════════════════════════════════════════════════════

def find_resumable_runs(limit: int = 10) -> list[dict]:
    """
    Return metadata of recent incomplete runs that can be resumed.
    Sorted newest-first.
    """
    runs: list[dict] = []
    try:
        for run_id in os.listdir(CHECKPOINT_DIR):
            run_dir = os.path.join(CHECKPOINT_DIR, run_id)
            if not os.path.isdir(run_dir):
                continue
            manifest_path = _manifest_path(run_dir)
            if not os.path.exists(manifest_path):
                continue
            try:
                manifest = json.loads(open(manifest_path).read())
                # Only surface runs that didn't complete (no "done" in last state)
                mgr = CheckpointManager(run_id)
                last_state, last_node = mgr.load_latest()
                if last_state and not last_state.get("done", False):
                    runs.append({
                        "run_id":    run_id,
                        "last_node": last_node,
                        "step":      manifest.get("step", 0),
                        "updated":   manifest.get("updated_at", ""),
                        "request":   last_state.get("request", "")[:80],
                    })
            except Exception:
                continue
    except Exception:
        pass

    runs.sort(key=lambda r: r["updated"], reverse=True)
    return runs[:limit]


__all__ = [
    "CheckpointManager",
    "checkpoint_node",
    "find_resumable_runs",
    "_run_id_from_state",
]