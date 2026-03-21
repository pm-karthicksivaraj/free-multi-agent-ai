# ============================================================
# meta_orchestrator/dept_short_term_memory.py — v1
#
# Per-session Chroma in-memory collection.
# Each completed task writes its output as an embedding.
# The NEXT task in the same session queries it for context
# before execution — giving agents awareness of prior work.
#
# This implements the "Department Swarm Shared Memory"
# pattern from FastAgent's cross-task knowledge store
# and ClawTeam's shared inbox architecture.
#
# Lifecycle:
#   DeptSession.run() → STM created → tasks write + query
#   DeptSession.close() → STM.clear() frees Chroma collection
#
# Design rules:
#   - In-memory only (no disk persistence between sessions)
#   - Max 1500 chars stored per task (keeps RAM lean)
#   - Graceful no-op if chromadb not installed
#   - Thread-safe: chromadb client is already thread-safe
# ============================================================
from __future__ import annotations

import hashlib
import time
from typing import List, Optional

try:
    import chromadb
    _CHROMA = True
except ImportError:
    _CHROMA = False

MAX_STORE_CHARS = 1500   # max chars stored per task output
MAX_QUERY_RESULTS = 3    # max similar outputs returned


def _log(msg: str) -> None:
    try:
        from core.utils import log_to_file
        log_to_file(f"[stm] {msg}")
    except Exception:
        pass


# ══════════════════════════════════════════════════════════════

class DeptShortTermMemory:
    """
    In-memory Chroma collection scoped to one dept session.

    Usage in dept_session.py:
        stm = DeptShortTermMemory(session_id="abc123", dept="finance")

        # After task completes — write its output
        stm.write(
            task_id  = "task_001",
            sub_task = "Generate FY25 P&L report",
            output   = "... report text ...",
        )

        # Before next task starts — query for context
        context_snippets = stm.query("sales invoice template")
        # returns list of relevant previous outputs

        # On session close
        stm.clear()
    """

    def __init__(self, session_id: str, dept: str) -> None:
        self.session_id = session_id
        self.dept       = dept
        self._col       = None
        self._client    = None
        self._count     = 0
        self._enabled   = _CHROMA

        if _CHROMA:
            try:
                self._client = chromadb.Client()  # in-memory, no disk
                col_name     = self._safe_col_name(session_id)
                self._col    = self._client.create_collection(
                    name     = col_name,
                    metadata = {"dept": dept, "session": session_id},
                )
                _log(f"STM created: {col_name} dept={dept}")
            except Exception as e:
                _log(f"STM init failed: {e} — disabled")
                self._enabled = False
        else:
            _log("chromadb not installed — STM disabled (pip install chromadb)")

    # ── Write ─────────────────────────────────────────────────

    def write(
        self,
        task_id:  str,
        sub_task: str,
        output:   str,
        metadata: Optional[dict] = None,
    ) -> None:
        """
        Store a completed task's output in the collection.
        Truncated to MAX_STORE_CHARS to keep RAM lean.
        """
        if not self._enabled or not self._col:
            return

        doc = output[:MAX_STORE_CHARS]
        if not doc.strip():
            return

        meta = {
            "task_id":   task_id,
            "sub_task":  sub_task[:100],
            "dept":      self.dept,
            "timestamp": int(time.time()),
        }
        if metadata:
            meta.update({
                k: str(v)[:200]
                for k, v in metadata.items()
            })

        try:
            self._col.add(
                documents = [doc],
                ids       = [f"{task_id}_{self._count}"],
                metadatas = [meta],
            )
            self._count += 1
            _log(f"STM write: task={task_id} chars={len(doc)} "
                 f"total={self._count}")
        except Exception as e:
            _log(f"STM write failed: {e}")

    # ── Query ─────────────────────────────────────────────────

    def query(
        self,
        query_text: str,
        n:          int = MAX_QUERY_RESULTS,
    ) -> List[str]:
        """
        Return up to n most relevant previous task outputs.
        Called at the START of each task to inject context.

        Returns empty list if STM empty or disabled.
        """
        if not self._enabled or not self._col or self._count == 0:
            return []

        try:
            results = self._col.query(
                query_texts = [query_text[:500]],
                n_results   = min(n, self._count),
            )
            docs = results.get("documents", [[]])[0]
            _log(f"STM query: '{query_text[:40]}' → {len(docs)} results")
            return docs
        except Exception as e:
            _log(f"STM query failed: {e}")
            return []

    def query_as_context_block(self, query_text: str) -> str:
        """
        Convenience wrapper — returns a formatted context block
        ready to prepend to an LLM prompt.

        Example output:
            ## Context from previous tasks in this session

            ### Previous task 1
            ... output ...

            ### Previous task 2
            ... output ...
        """
        snippets = self.query(query_text)
        if not snippets:
            return ""

        lines = ["## Context from previous tasks in this session\n"]
        for i, snippet in enumerate(snippets, 1):
            lines.append(f"### Previous task {i}")
            lines.append(snippet[:600])
            lines.append("")

        return "\n".join(lines)

    # ── Introspection ─────────────────────────────────────────

    def count(self) -> int:
        return self._count

    def is_empty(self) -> bool:
        return self._count == 0

    def is_enabled(self) -> bool:
        return self._enabled

    # ── Cleanup ───────────────────────────────────────────────

    def clear(self) -> None:
        """
        Delete Chroma collection — called on session.close().
        Frees all in-memory embeddings immediately.
        """
        if not self._enabled or not self._client or not self._col:
            return
        try:
            self._client.delete_collection(self._col.name)
            _log(f"STM cleared: {self._col.name} ({self._count} entries)")
            self._count   = 0
            self._col     = None
            self._enabled = False
        except Exception as e:
            _log(f"STM clear failed: {e}")

    # ── Private ───────────────────────────────────────────────

    @staticmethod
    def _safe_col_name(session_id: str) -> str:
        """Chroma collection names must be alphanumeric + dash/underscore."""
        h = hashlib.md5(session_id.encode()).hexdigest()[:8]
        return f"stm_{h}"
