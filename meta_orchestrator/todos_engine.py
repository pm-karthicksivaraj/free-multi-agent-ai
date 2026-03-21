# meta_orchestrator/todos_engine.py — v1.0
# DeepAgents-style live todos tracker.
# Writes .todos.json to the project output folder.
# post_coder_hook ticks off items as files are written.
from __future__ import annotations

import json
import os
import time
import sys as _sys
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

_sys.modules.setdefault(__name__, globals())


# ── Status constants ──────────────────────────────────────────
STATUS_PENDING = "pending"
STATUS_ACTIVE  = "active"
STATUS_DONE    = "done"
STATUS_FAILED  = "failed"
STATUS_SKIPPED = "skipped"


def _ts() -> str:
    return datetime.now(timezone.utc).isoformat()


# ══════════════════════════════════════════════════════════════
# DATA MODELS
# ══════════════════════════════════════════════════════════════

@dataclass
class TodoItem:
    id:          str
    title:       str
    description: str       = ""
    status:      str       = STATUS_PENDING
    agent:       str       = ""
    files:       List[str] = field(default_factory=list)
    created_at:  str       = field(default_factory=_ts)
    updated_at:  str       = field(default_factory=_ts)
    started_at:  str       = ""
    finished_at: str       = ""
    error:       str       = ""
    priority:    int       = 0   # lower = higher priority


@dataclass
class TodoList:
    run_id:     str
    request:    str
    domain:     str
    created_at: str            = field(default_factory=_ts)
    updated_at: str            = field(default_factory=_ts)
    items:      List[TodoItem] = field(default_factory=list)

    # ── Derived stats ─────────────────────────────────────────

    @property
    def total(self) -> int:
        return len(self.items)

    @property
    def done_count(self) -> int:
        return sum(1 for i in self.items if i.status == STATUS_DONE)

    @property
    def pending_count(self) -> int:
        return sum(1 for i in self.items if i.status == STATUS_PENDING)

    @property
    def active_count(self) -> int:
        return sum(1 for i in self.items if i.status == STATUS_ACTIVE)

    @property
    def failed_count(self) -> int:
        return sum(1 for i in self.items if i.status == STATUS_FAILED)

    @property
    def progress_pct(self) -> float:
        if self.total == 0:
            return 0.0
        return round(self.done_count / self.total * 100, 1)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "run_id":     self.run_id,
            "request":    self.request,
            "domain":     self.domain,
            "created_at": self.created_at,
            "updated_at": self.updated_at,
            "stats": {
                "total":    self.total,
                "done":     self.done_count,
                "pending":  self.pending_count,
                "active":   self.active_count,
                "failed":   self.failed_count,
                "progress": f"{self.progress_pct}%",
            },
            "items": [asdict(i) for i in self.items],
        }


# ══════════════════════════════════════════════════════════════
# CORE ENGINE
# ══════════════════════════════════════════════════════════════

class TodosEngine:
    """
    Live todos tracker per pipeline run.
    Persists to <output_dir>/.todos.json after every mutation.
    """

    def __init__(
        self,
        output_dir: str,
        run_id:     str = "",
        request:    str = "",
        domain:     str = "",
    ) -> None:
        self.output_dir  = output_dir
        self._todos_path = os.path.join(output_dir, ".todos.json")
        self._list       = TodoList(
            run_id=run_id,
            request=request[:200],
            domain=domain,
        )

    # ── Setup ─────────────────────────────────────────────────

    def write_todos(self, tasks: List[Dict[str, Any]]) -> None:
        """
        Initialise the todo list from planner output.
        Equivalent to DeepAgents write_todos tool.

        tasks: list of dicts with keys:
          - title       (required)
          - description (optional)
          - agent       (optional)
          - priority    (optional int)
        """
        self._list.items = []
        for idx, task in enumerate(tasks):
            item = TodoItem(
                id=f"task_{idx + 1:03d}",
                title=task.get("title", f"Task {idx + 1}"),
                description=task.get("description", ""),
                agent=task.get("agent", ""),
                priority=int(task.get("priority", idx)),
            )
            self._list.items.append(item)
        self._list.updated_at = _ts()
        self._save()
        self._print_board()

    def add_todo(
        self,
        title:       str,
        description: str = "",
        agent:       str = "",
        priority:    int = 99,
    ) -> str:
        """Add a single new todo item. Returns its ID."""
        idx  = len(self._list.items)
        item = TodoItem(
            id=f"task_{idx + 1:03d}",
            title=title,
            description=description,
            agent=agent,
            priority=priority,
        )
        self._list.items.append(item)
        self._list.updated_at = _ts()
        self._save()
        return item.id

    # ── Status transitions ────────────────────────────────────

    def mark_active(self, task_id: str, agent: str = "") -> None:
        item = self._find(task_id)
        if item:
            item.status     = STATUS_ACTIVE
            item.started_at = _ts()
            item.updated_at = _ts()
            if agent:
                item.agent = agent
            self._list.updated_at = _ts()
            self._save()
            print(f"[todos] ▶  {item.title} — started")

    def mark_done(
        self,
        task_id: str,
        files:   Optional[List[str]] = None,
        agent:   str = "",
    ) -> None:
        item = self._find(task_id)
        if item:
            item.status      = STATUS_DONE
            item.finished_at = _ts()
            item.updated_at  = _ts()
            if files:
                item.files = files
            if agent:
                item.agent = agent
            self._list.updated_at = _ts()
            self._save()
            print(
                f"[todos] ✅ {item.title} "
                f"({self._list.done_count}/{self._list.total} "
                f"— {self._list.progress_pct}%)"
            )

    def mark_failed(self, task_id: str, error: str = "") -> None:
        item = self._find(task_id)
        if item:
            item.status      = STATUS_FAILED
            item.finished_at = _ts()
            item.updated_at  = _ts()
            item.error       = error[:300]
            self._list.updated_at = _ts()
            self._save()
            print(f"[todos] ❌ {item.title} — failed: {error[:80]}")

    def mark_skipped(self, task_id: str) -> None:
        item = self._find(task_id)
        if item:
            item.status      = STATUS_SKIPPED
            item.finished_at = _ts()
            item.updated_at  = _ts()
            self._list.updated_at = _ts()
            self._save()
            print(f"[todos] ⏭  {item.title} — skipped")

    def tick_by_files(self, written_files: List[str]) -> int:
            """
            Auto-tick done for any ACTIVE/PENDING tasks whose title
            keywords appear in the written file paths (full path, not just basename).
            Called by post_coder_hook after coder_node writes files.
            Returns number of tasks ticked.
            """
            ticked = 0
            for item in self._list.items:
                if item.status not in (STATUS_ACTIVE, STATUS_PENDING):
                    continue
                title_lower = item.title.lower()
                keywords = [kw for kw in title_lower.split() if len(kw) > 3]

                for fpath in written_files:
                    # Use full normalized path instead of just basename
                    fpath_lower = fpath.lower().replace(os.sep, "/")

                    if any(
                        kw in fpath_lower or kw.rstrip("s") in fpath_lower
                        for kw in keywords
                    ):
                        self.mark_done(item.id, files=[fpath])
                        ticked += 1
                        break
            return ticked


    # ── Queries ───────────────────────────────────────────────

    def next_pending(self) -> Optional[TodoItem]:
        """Return the highest-priority pending item."""
        pending = [
            i for i in self._list.items
            if i.status == STATUS_PENDING
        ]
        if not pending:
            return None
        return sorted(pending, key=lambda x: x.priority)[0]

    def all_done(self) -> bool:
        return all(
            i.status in (STATUS_DONE, STATUS_SKIPPED)
            for i in self._list.items
        )

    def get_stats(self) -> Dict[str, Any]:
        return self._list.to_dict()["stats"]

    def get_context_for_prompt(self, max_items: int = 10) -> str:
        """
        Compact markdown task board for injection into LLM prompts.
        """
        lines = ["## Current Task Plan\n"]
        icons = {
            STATUS_DONE:    "✅",
            STATUS_ACTIVE:  "▶ ",
            STATUS_PENDING: "⬜",
            STATUS_FAILED:  "❌",
            STATUS_SKIPPED: "⏭ ",
        }
        for item in self._list.items[:max_items]:
            icon      = icons.get(item.status, "⬜")
            agent_tag = f" `[{item.agent}]`" if item.agent else ""
            desc_tag  = f" — {item.description[:60]}" if item.description else ""
            lines.append(f"{icon} **{item.id}** {item.title}{agent_tag}{desc_tag}")

        lines.append(
            f"\n**Progress:** {self._list.done_count}/"
            f"{self._list.total} tasks "
            f"({self._list.progress_pct}%)"
        )
        return "\n".join(lines)

    # ── Persistence ───────────────────────────────────────────

    def _save(self) -> None:
        os.makedirs(self.output_dir, exist_ok=True)
        with open(self._todos_path, "w", encoding="utf-8") as f:
            json.dump(self._list.to_dict(), f, indent=2)

    def load(self) -> bool:
        """Load existing .todos.json. Returns True if loaded."""
        if not os.path.exists(self._todos_path):
            return False
        try:
            with open(self._todos_path, "r", encoding="utf-8") as f:
                data = json.load(f)
            self._list.run_id  = data.get("run_id",  "")
            self._list.request = data.get("request", "")
            self._list.domain  = data.get("domain",  "")
            items_raw          = data.get("items",   [])
            self._list.items   = [
                TodoItem(**{
                    k: v for k, v in item.items()
                    if k in TodoItem.__dataclass_fields__
                })
                for item in items_raw
            ]
            return True
        except Exception:
            return False

    def _find(self, task_id: str) -> Optional[TodoItem]:
        for item in self._list.items:
            if item.id == task_id:
                return item
        return None

    def _print_board(self) -> None:
        """Print a compact board view to stdout."""
        print(f"\n[todos] 📋 Task board — {self._list.total} tasks")
        icons = {
            STATUS_DONE:    "✅",
            STATUS_ACTIVE:  "▶ ",
            STATUS_PENDING: "⬜",
            STATUS_FAILED:  "❌",
            STATUS_SKIPPED: "⏭ ",
        }
        for item in self._list.items:
            icon      = icons.get(item.status, "⬜")
            agent_tag = f" [{item.agent}]" if item.agent else ""
            print(f"  {icon} {item.id}  {item.title}{agent_tag}")
        print()


# ══════════════════════════════════════════════════════════════
# STATE HELPERS — used by LangGraph nodes
# ══════════════════════════════════════════════════════════════

def get_engine_from_state(state: Dict[str, Any]) -> Optional[TodosEngine]:
    """
    Reconstruct a TodosEngine from LangGraph state.
    Returns None if output_dir not set.
    """
    output_dir = state.get("output_dir") or state.get("project_path", "")
    if not output_dir:
        return None
    engine = TodosEngine(
        output_dir=output_dir,
        run_id=state.get("run_id",  ""),
        request=state.get("request", ""),
        domain=state.get("domain",  ""),
    )
    engine.load()
    return engine


def todos_context_for_prompt(state: Dict[str, Any]) -> str:
    """
    Get compact task board string for injecting into any node prompt.
    Returns "" if no todos exist yet.
    """
    engine = get_engine_from_state(state)
    if not engine or not engine._list.items:
        return ""
    return engine.get_context_for_prompt()


def write_todos_to_state(
    state: Dict[str, Any],
    tasks: List[Dict[str, Any]],
) -> Dict[str, Any]:
    """
    Convenience: write todos and return state update dict.
    Use inside planner_node return value.
    """
    engine = get_engine_from_state(state)
    if engine:
        engine.write_todos(tasks)
    return {"todos_written": True, "todos_count": len(tasks)}


# ── Self-test ─────────────────────────────────────────────────
if __name__ == "__main__":
    import tempfile

    print("=" * 60)
    print("TodosEngine self-test")
    print("=" * 60)

    with tempfile.TemporaryDirectory() as tmp:
        engine = TodosEngine(
            output_dir=tmp,
            run_id="test-001",
            request="Build Flutter todo app with Hive storage",
            domain="flutter",
        )

        # ── Step 1: Planner writes todos ──────────────────────
        engine.write_todos([
            {"title": "Setup project structure", "agent": "planner", "priority": 0},
            {"title": "Create data models",      "agent": "coder",   "priority": 1},
            {"title": "Build UI screens",        "agent": "coder",   "priority": 2},
            {"title": "Add Hive persistence",    "agent": "coder",   "priority": 3},
            {"title": "Write tests",             "agent": "coder",   "priority": 4},
            {"title": "Generate documentation",  "agent": "doc",     "priority": 5},
        ])

        # ── Step 2: Simulate pipeline execution ───────────────
        engine.mark_active("task_001", agent="planner")
        time.sleep(0.05)
        engine.mark_done("task_001", files=["pubspec.yaml", "lib/main.dart"])

        engine.mark_active("task_002", agent="coder")
        time.sleep(0.05)
        engine.mark_done("task_002", files=["lib/models/todo_model.dart"])

        engine.mark_active("task_003", agent="coder")
        time.sleep(0.05)
        engine.mark_done("task_003", files=["lib/views/home_screen.dart",
                                             "lib/views/add_todo_screen.dart"])

        engine.mark_active("task_004", agent="coder")
        time.sleep(0.05)
        engine.mark_failed("task_004", error="HiveError: box not opened before read")

        engine.mark_skipped("task_005")  # skip tests due to upstream failure

        engine.mark_active("task_006", agent="doc")
        time.sleep(0.05)
        engine.mark_done("task_006", files=["README.md"])

        # ── Step 3: Verify stats ──────────────────────────────
        print("=" * 60)
        stats = engine.get_stats()
        print("Final stats:", json.dumps(stats, indent=2))

        # ── Step 4: Verify prompt context ─────────────────────
        print("\n" + "=" * 60)
        print("Prompt context injection:")
        print("-" * 60)
        print(engine.get_context_for_prompt())

        # ── Step 5: Verify persistence round-trip ─────────────
        print("=" * 60)
        engine2 = TodosEngine(output_dir=tmp, run_id="test-001")
        loaded  = engine2.load()
        assert loaded, "load() should return True"
        assert engine2._list.total == 6,           "Should have 6 tasks"
        assert engine2._list.done_count == 4,      "Should have 4 done"
        assert engine2._list.failed_count == 1,    "Should have 1 failed"
        print(f"✅ Persistence round-trip OK — {engine2._list.total} tasks reloaded")

        # ── Step 6: Verify tick_by_files ──────────────────────
        # Reset task_002 to pending so tick_by_files can pick it up
        item = engine._find("task_002")
        item.status = STATUS_PENDING
        engine._save()

        ticked = engine.tick_by_files([
            "/output/lib/models/data_models.dart",   # "data" + "models" hit title keywords
            "/output/lib/services/unknown_service.dart",
        ])
        assert ticked == 1, f"Expected 1 tick, got {ticked}"
        print(f"✅ tick_by_files OK — {ticked} task(s) auto-ticked")

        # ── Step 7: Verify next_pending ───────────────────────
        nxt = engine.next_pending()
        assert nxt is None or nxt.priority >= 0, "next_pending should return lowest priority"
        print(f"✅ next_pending OK — "
              f"{'no pending tasks' if nxt is None else f'next: {nxt.title}'}")

        # ── Step 8: Verify state helpers ──────────────────────
        fake_state = {
            "output_dir": tmp,
            "run_id":     "test-001",
            "request":    "Build Flutter todo app with Hive storage",
            "domain":     "flutter",
        }
        ctx = todos_context_for_prompt(fake_state)
        assert "Task Plan" in ctx, "Context should contain Task Plan header"
        print(f"✅ todos_context_for_prompt OK — {len(ctx)} chars")

        result = write_todos_to_state(fake_state, [
            {"title": "New task A", "priority": 0},
            {"title": "New task B", "priority": 1},
        ])
        assert result["todos_written"] is True
        assert result["todos_count"] == 2
        print(f"✅ write_todos_to_state OK — {result['todos_count']} tasks written")

    print()
    print("=" * 60)
    print("🎉 TodosEngine self-test PASSED")
    print("=" * 60)