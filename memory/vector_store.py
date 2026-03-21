# memory/vector_store.py — Semantic Lesson Retrieval
#
# Uses ChromaDB as the local vector store and
# text-embedding-nomic-embed-text-v1.5 (Ollama) for embeddings.
#
# Install once:
#   pip install chromadb --break-system-packages
#
# Drop this file at project root / memory/ alongside __init__.py.
#
# Public API:
#   store = VectorLessonStore()
#   store.sync_from_file("flutter")           # import .md lessons → vectors
#   store.add_lesson("flutter", text, "WARNING")
#   lessons = store.query_similar("flutter", request, top_k=6)
#   load_lessons_semantic(domain, request, top_k=6)  # drop-in for load_lessons()
#
# Fallback behaviour:
#   If ChromaDB or Ollama is unavailable, every function silently falls back
#   to the file-based load_lessons() from lessons_manager.py — zero crashes.
# ============================================================
from __future__ import annotations

import hashlib
import json
import os
import re
import urllib.request
from typing import List, Optional

# ── Paths ─────────────────────────────────────────────────────
ROOT_DIR     = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CHROMA_DIR   = os.path.join(ROOT_DIR, "output", "vector_db")
LESSONS_DIR  = os.path.join(ROOT_DIR, "output", "lessons")
os.makedirs(CHROMA_DIR,  exist_ok=True)
os.makedirs(LESSONS_DIR, exist_ok=True)

# ── Embedding model (Ollama) ───────────────────────────────────
EMBED_MODEL   = "nomic-embed-text"           # text-embedding-nomic-embed-text-v1.5
OLLAMA_BASE   = os.getenv("OLLAMA_BASE_URL", "http://localhost:11434")
EMBED_URL     = f"{OLLAMA_BASE}/api/embeddings"

# ── ChromaDB collection name per domain ───────────────────────
def _collection_name(domain: str) -> str:
    safe = re.sub(r"[^a-z0-9_-]", "_", domain.lower())
    return f"lessons_{safe}"


# ══════════════════════════════════════════════════════════════
# LOW-LEVEL HELPERS
# ══════════════════════════════════════════════════════════════

def _embed(text: str) -> Optional[List[float]]:
    """
    Call Ollama /api/embeddings to get a vector for `text`.
    Returns None on any error (triggers file-based fallback).
    """
    try:
        payload = json.dumps({"model": EMBED_MODEL, "prompt": text}).encode()
        req = urllib.request.Request(
            EMBED_URL,
            data=payload,
            method="POST",
            headers={"Content-Type": "application/json"},
        )
        with urllib.request.urlopen(req, timeout=15) as resp:
            data = json.loads(resp.read().decode())
        vec = data.get("embedding")
        if not vec or not isinstance(vec, list):
            return None
        return [float(v) for v in vec]
    except Exception:
        return None


def _lesson_id(text: str) -> str:
    """Stable SHA1-based ID for dedup."""
    return hashlib.sha1(text.strip().encode()).hexdigest()[:16]


def _get_chroma_client():
    """Return a chromadb.PersistentClient or raise ImportError."""
    import chromadb  # noqa: PLC0415
    return chromadb.PersistentClient(path=CHROMA_DIR)


# ══════════════════════════════════════════════════════════════
# VECTOR LESSON STORE
# ══════════════════════════════════════════════════════════════

class VectorLessonStore:
    """
    Thin wrapper around a ChromaDB collection for one project's lessons.

    Usage:
        store = VectorLessonStore()
        store.sync_from_file("flutter")
        results = store.query_similar("flutter", "pubspec.yaml error", top_k=5)
    """

    def __init__(self) -> None:
        self._client = None    # lazy-init
        self._available: bool | None = None   # None = not yet tested

    # ── Availability check (cached) ───────────────────────────

    def _is_available(self) -> bool:
        if self._available is not None:
            return self._available
        try:
            self._client = _get_chroma_client()
            # Quick probe: embed a tiny string
            vec = _embed("test")
            self._available = vec is not None
        except Exception:
            self._available = False
        return self._available

    def _collection(self, domain: str):
        """Get or create ChromaDB collection for domain."""
        return self._client.get_or_create_collection(
            name=_collection_name(domain),
            metadata={"hnsw:space": "cosine"},
        )

    # ── Public: add a lesson ──────────────────────────────────

    def add_lesson(
        self,
        domain:   str,
        text:     str,
        severity: str = "WARNING",
    ) -> bool:
        """
        Embed and store a single lesson string.
        Returns True on success, False on any failure.
        """
        if not self._is_available():
            return False
        try:
            vec = _embed(text)
            if vec is None:
                return False
            col = self._collection(domain)
            lesson_id = _lesson_id(text)
            # get() raises if not found — use try/except for dedup check
            existing_ids = col.get(ids=[lesson_id])["ids"]
            if lesson_id in existing_ids:
                return True   # already stored
            col.add(
                ids=[lesson_id],
                embeddings=[vec],
                documents=[text],
                metadatas=[{"domain": domain, "severity": severity}],
            )
            return True
        except Exception:
            return False

    # ── Public: query similar lessons ────────────────────────

    def query_similar(
        self,
        domain:  str,
        request: str,
        top_k:   int = 6,
    ) -> List[str]:
        """
        Return up to `top_k` lesson strings most semantically similar to `request`.
        Returns [] on any failure (caller uses file-based fallback).
        """
        if not self._is_available():
            return []
        try:
            vec = _embed(request)
            if vec is None:
                return []
            col = self._collection(domain)
            count = col.count()
            if count == 0:
                return []
            k = min(top_k, count)
            results = col.query(
                query_embeddings=[vec],
                n_results=k,
                include=["documents", "metadatas", "distances"],
            )
            docs      = results.get("documents", [[]])[0]
            metas     = results.get("metadatas",  [[]])[0]
            distances = results.get("distances",  [[]])[0]

            # Filter by cosine distance threshold (< 0.6 = reasonably similar)
            DIST_THRESHOLD = 0.6
            ordered: list[tuple[str, str, float]] = []
            for doc, meta, dist in zip(docs, metas, distances):
                if dist < DIST_THRESHOLD:
                    severity = meta.get("severity", "INFO") if meta else "INFO"
                    ordered.append((severity, doc, dist))

            # Sort: CRITICAL first, then WARNING, then INFO, then by distance
            sev_rank = {"CRITICAL": 0, "WARNING": 1, "INFO": 2}
            ordered.sort(key=lambda x: (sev_rank.get(x[0], 3), x[2]))

            return [doc for _, doc, _ in ordered]
        except Exception:
            return []

    # ── Public: sync from markdown file ──────────────────────

    def sync_from_file(self, domain: str) -> int:
        """
        Import all bullet lessons from the domain .md file into ChromaDB.
        Skips lessons already stored (dedup by ID).
        Returns count of newly added lessons.
        """
        if not self._is_available():
            return 0
        md_path = os.path.join(LESSONS_DIR, f"{domain}_lessons.md")
        if not os.path.exists(md_path):
            return 0
        try:
            content = open(md_path, encoding="utf-8").read()
        except Exception:
            return 0

        lines = [
            ln.strip()[2:].strip()
            for ln in content.splitlines()
            if ln.strip().startswith("- ")
        ]

        added = 0
        for line in lines:
            if not line:
                continue
            # Detect severity tag
            severity = "INFO"
            if line.startswith("[CRITICAL]"):
                severity = "CRITICAL"
                line = line[len("[CRITICAL]"):].strip()
            elif line.startswith("[WARNING]"):
                severity = "WARNING"
                line = line[len("[WARNING]"):].strip()
            elif line.startswith("[INFO]"):
                severity = "INFO"
                line = line[len("[INFO]"):].strip()

            if self.add_lesson(domain, line, severity):
                added += 1

        if added:
            print(f"  🧠 VectorStore: synced {added} new lessons for domain='{domain}'")
        return added

    # ── Public: status ────────────────────────────────────────

    def status(self, domain: str) -> dict:
        if not self._is_available():
            return {"available": False, "count": 0, "domain": domain}
        try:
            col = self._collection(domain)
            return {"available": True, "count": col.count(), "domain": domain}
        except Exception:
            return {"available": False, "count": 0, "domain": domain}


# ── Singleton ─────────────────────────────────────────────────
_store = VectorLessonStore()


# ══════════════════════════════════════════════════════════════
# PUBLIC DROP-IN REPLACEMENT FOR load_lessons()
# ══════════════════════════════════════════════════════════════

def load_lessons_semantic(
    domain:    str = "",
    request:   str = "",
    top_k:     int = 6,
    max_chars: int = 2000,
) -> str:
    """
    Semantic drop-in for lessons_manager.load_lessons().
    Always returns a plain str ready for prompt injection.

    Priority:
      1. ChromaDB semantic query  (when request is provided)
      2. File-based load_lessons  (fallback)
      3. Empty string             (silent, never crashes)
    """
    if request:
        try:
            _store.sync_from_file(domain)
            results = _store.query_similar(domain, request, top_k=top_k)
            if results:
                return "\n".join(results)[:max_chars]
        except Exception:
            pass  # fall through to file-based

    # Fallback: file-based
    try:
        from lessons_manager import load_lessons  # noqa: PLC0415
        raw = load_lessons(domain)
        # load_lessons may return str or list — normalise both
        if isinstance(raw, list):
            return "\n".join(raw)[:max_chars]
        return str(raw)[:max_chars]
    except Exception:
        return ""



def get_store() -> VectorLessonStore:
    """Access the module-level singleton."""
    return _store

def ingest_lessons_file(path: str, domain: str) -> int:
    """
    Import lessons from any .md file path into ChromaDB for `domain`.
    Parses bullet lines and respects [CRITICAL]/[WARNING]/[INFO] tags.
    """
    if not os.path.exists(path):
        print(f"  ⚠  Lesson file not found: {path}")
        return 0
    try:
        content = open(path, encoding="utf-8").read()
    except Exception as e:
        print(f"  ⚠  Could not read {path}: {e}")
        return 0

    lines = [
        ln.strip()[2:].strip()
        for ln in content.splitlines()
        if ln.strip().startswith("- ")
    ]

    added = 0
    for line in lines:
        if not line:
            continue
        severity = "INFO"
        if line.startswith("[CRITICAL]"):
            severity, line = "CRITICAL", line[len("[CRITICAL]"):].strip()
        elif line.startswith("[WARNING]"):
            severity, line = "WARNING",  line[len("[WARNING]"):].strip()
        elif line.startswith("[INFO]"):
            severity, line = "INFO",     line[len("[INFO]"):].strip()
        if _store.add_lesson(domain, line, severity):
            added += 1

    if added:
        print(f"  🧠 Ingested {added} new lessons → domain='{domain}'")
    return added


__all__ = [
    "VectorLessonStore",
    "load_lessons_semantic",
    "ingest_lessons_file",   # ← add this line
    "get_store",
]
