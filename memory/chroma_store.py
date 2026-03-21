# memory/chroma_store.py — v1.0
# Semantic vector memory using ChromaDB (local, persistent, no API key).
# Sits alongside clawvault.py — ClawVault handles markdown files,
# Chroma handles semantic search.
from __future__ import annotations

import os
import json
import hashlib
from datetime import datetime
from typing import Any, Dict, List, Optional

# ── Vault root (same as clawvault.py) ────────────────────────
_HERE       = os.path.dirname(os.path.abspath(__file__))
_VAULT_ROOT = os.path.normpath(os.path.join(_HERE, "..", "vault"))
_CHROMA_DIR = os.path.join(_VAULT_ROOT, "chroma")

# ── ChromaDB client (lazy init) ───────────────────────────────
_client: Any = None
_collections: Dict[str, Any] = {}


def _get_client():
    global _client
    if _client is None:
        try:
            import chromadb
            os.makedirs(_CHROMA_DIR, exist_ok=True)
            _client = chromadb.PersistentClient(path=_CHROMA_DIR)
        except ImportError:
            raise ImportError(
                "chromadb not installed. Run: pip install chromadb"
            )
    return _client


def _get_collection(name: str):
    """Get or create a named collection. Cached per process."""
    if name not in _collections:
        client = _get_client()
        _collections[name] = client.get_or_create_collection(
            name=name,
            metadata={"hnsw:space": "cosine"},
        )
    return _collections[name]


def _make_id(content: str, prefix: str = "") -> str:
    """Stable unique ID from content hash."""
    h = hashlib.md5(content.encode()).hexdigest()[:12]
    ts = datetime.utcnow().strftime("%Y%m%d%H%M%S")
    return f"{prefix}_{ts}_{h}" if prefix else f"{ts}_{h}"


def _ts() -> str:
    return datetime.utcnow().isoformat() + "Z"


# ══════════════════════════════════════════════════════════════
# WRITE HELPERS
# ══════════════════════════════════════════════════════════════

def remember_lesson(
    agent:   str,
    domain:  str,
    lesson:  str,
    run_id:  str = "",
    tags:    Optional[List[str]] = None,
) -> str:
    """
    Store a lesson in the 'lessons' collection for semantic search.
    Mirrors clawvault.store_lesson() but adds vector embedding.
    Returns the doc ID.
    """
    col    = _get_collection("lessons")
    doc_id = _make_id(lesson, prefix=f"{agent}_{domain[:10]}")

    col.add(
        documents=[lesson],
        ids=[doc_id],
        metadatas=[{
            "agent":  agent,
            "domain": domain,
            "run_id": run_id,
            "tags":   json.dumps(tags or []),
            "ts":     _ts(),
        }],
    )
    return doc_id


def remember_decision(
    title:    str,
    context:  str,
    decision: str,
    run_id:   str = "",
    agent:    str = "orchestrator",
) -> str:
    """
    Store a decision in the 'decisions' collection.
    Mirrors clawvault.store_decision().
    """
    col     = _get_collection("decisions")
    content = f"{title}\n\nContext: {context}\n\nDecision: {decision}"
    doc_id  = _make_id(content, prefix="dec")

    col.add(
        documents=[content],
        ids=[doc_id],
        metadatas=[{
            "title":  title,
            "agent":  agent,
            "run_id": run_id,
            "ts":     _ts(),
        }],
    )
    return doc_id


def remember_project(
    project_id: str,
    domain:     str,
    summary:    str,
    tech_stack: Optional[List[str]] = None,
    run_id:     str = "",
) -> str:
    """
    Store a project summary in the 'projects' collection.
    Mirrors clawvault.store_project_memory().
    """
    col     = _get_collection("projects")
    tech    = ", ".join(tech_stack or [])
    content = f"Project: {project_id}\nDomain: {domain}\nStack: {tech}\n\n{summary}"
    doc_id  = _make_id(content, prefix=f"proj_{project_id[:8]}")

    col.add(
        documents=[content],
        ids=[doc_id],
        metadatas=[{
            "project_id": project_id,
            "domain":     domain,
            "tech_stack": tech,
            "run_id":     run_id,
            "ts":         _ts(),
        }],
    )
    return doc_id


# ══════════════════════════════════════════════════════════════
# SEARCH — 3-LAYER PROGRESSIVE (claude-mem pattern)
# ══════════════════════════════════════════════════════════════

def search(
    query:      str,
    collection: str = "lessons",
    n:          int = 5,
) -> List[Dict[str, Any]]:
    """
    Layer 1 — Compact index search (~50-100 tokens per result).
    Fast semantic search, returns summaries only.

    Usage:
        results = search("Flutter MVVM error handling")
        for r in results:
            print(r["snippet"], r["score"])
    """
    col     = _get_collection(collection)
    results = col.query(
        query_texts=[query],
        n_results=min(n, col.count() or 1),
        include=["documents", "metadatas", "distances"],
    )

    output = []
    docs      = results.get("documents",  [[]])[0]
    metas     = results.get("metadatas",  [[]])[0]
    distances = results.get("distances",  [[]])[0]

    for doc, meta, dist in zip(docs, metas, distances):
        output.append({
            "snippet":  doc[:200],          # compact — Layer 1
            "score":    round(1 - dist, 3), # cosine similarity 0-1
            "agent":    meta.get("agent",  ""),
            "domain":   meta.get("domain", ""),
            "run_id":   meta.get("run_id", ""),
            "ts":       meta.get("ts",     ""),
            "_full":    doc,                 # available but not shown in Layer 1
        })

    output.sort(key=lambda x: x["score"], reverse=True)
    return output


def search_timeline(
    domain:     str,
    collection: str = "lessons",
    limit:      int = 10,
) -> List[Dict[str, Any]]:
    """
    Layer 2 — Chronological context window for a domain.
    Returns entries ordered by time for a specific domain.

    Usage:
        timeline = search_timeline("flutter")
    """
    col   = _get_collection(collection)
    count = col.count()
    if count == 0:
        return []

    results = col.get(
        where={"domain": domain},
        include=["documents", "metadatas"],
        limit=limit,
    )

    docs  = results.get("documents", [])
    metas = results.get("metadatas", [])

    entries = [
        {
            "snippet": doc[:300],
            "agent":   meta.get("agent",  ""),
            "domain":  meta.get("domain", ""),
            "run_id":  meta.get("run_id", ""),
            "ts":      meta.get("ts",     ""),
        }
        for doc, meta in zip(docs, metas)
    ]

    # Sort by timestamp string (ISO format sorts correctly)
    entries.sort(key=lambda x: x["ts"])
    return entries[-limit:]


def get_full_entry(
    query:      str,
    collection: str = "lessons",
    n:          int = 3,
) -> List[str]:
    """
    Layer 3 — Full detail fetch for top N matches.
    Use only after Layer 1 identifies relevant entries.
    Token-expensive — use sparingly.

    Usage:
        full = get_full_entry("Flutter Provider state management")
    """
    results = search(query, collection=collection, n=n)
    return [r["_full"] for r in results]


def search_all_collections(
    query: str,
    n:     int = 3,
) -> Dict[str, List[Dict]]:
    """
    Search across lessons, decisions, and projects simultaneously.
    Returns dict of collection_name → results.

    Usage:
        all_results = search_all_collections("FastAPI JWT auth error")
    """
    return {
        "lessons":   search(query, "lessons",   n),
        "decisions": search(query, "decisions", n),
        "projects":  search(query, "projects",  n),
    }


# ══════════════════════════════════════════════════════════════
# CONTEXT BUILDER — inject memory into prompts
# ══════════════════════════════════════════════════════════════

def build_memory_context(
    query:   str,
    n:       int = 3,
    max_tokens: int = 800,
) -> str:
    """
    Build a compact memory context block for injection into system prompts.
    Uses Layer 1 search across all collections, stays under max_tokens budget.

    Usage (in any node):
        memory_ctx = build_memory_context(state["request"])
        system = system + memory_ctx
    """
    all_results = search_all_collections(query, n=n)

    lines: list[str] = ["## Relevant Past Experience\n"]
    char_budget = max_tokens * 4  # rough chars-to-tokens ratio

    for collection, results in all_results.items():
        if not results:
            continue
        lines.append(f"### {collection.title()}")
        for r in results:
            if r["score"] < 0.3:       # skip low-relevance results
                continue
            entry = (
                f"- [{r['score']:.2f}] {r['snippet'][:150].strip()}"
                f" ({r['domain']} / {r['ts'][:10]})"
            )
            lines.append(entry)
            if sum(len(l) for l in lines) > char_budget:
                break

    if len(lines) <= 1:
        return ""     # nothing relevant found — return empty, don't pollute prompt

    return "\n".join(lines) + "\n"


# ══════════════════════════════════════════════════════════════
# STATS / DEBUG
# ══════════════════════════════════════════════════════════════

def vault_stats() -> Dict[str, int]:
    """Return count of entries per collection."""
    stats = {}
    for name in ["lessons", "decisions", "projects"]:
        try:
            stats[name] = _get_collection(name).count()
        except Exception:
            stats[name] = 0
    return stats


def reset_collection(name: str) -> None:
    """Delete and recreate a collection (dev use only)."""
    client = _get_client()
    try:
        client.delete_collection(name)
    except Exception:
        pass
    if name in _collections:
        del _collections[name]
    print(f"[chroma_store] Collection '{name}' reset.")


# ── Self-test ─────────────────────────────────────────────────
if __name__ == "__main__":
    print("ChromaDB path:", _CHROMA_DIR)
    print()

    # Write test entries
    remember_lesson(
        agent="coder", domain="flutter",
        lesson="Always use const constructors in Flutter widgets for performance.",
        run_id="test-001", tags=["flutter", "performance"],
    )
    remember_lesson(
        agent="coder", domain="backend",
        lesson="FastAPI: always use Pydantic v2 BaseModel for request validation.",
        run_id="test-001", tags=["fastapi", "validation"],
    )
    remember_decision(
        title="Use Riverpod over Provider",
        context="Complex state management needed for multi-screen Flutter app",
        decision="Riverpod chosen for better testability and async support",
        run_id="test-001", agent="planner",
    )

    print("Stats after write:", vault_stats())
    print()

    # Layer 1 search
    results = search("Flutter state management best practices", n=3)
    print(f"Layer 1 search ({len(results)} results):")
    for r in results:
        print(f"  [{r['score']:.2f}] {r['snippet'][:80]}...")
    print()

    # Layer 2 timeline
    timeline = search_timeline("flutter", limit=5)
    print(f"Layer 2 timeline ({len(timeline)} entries):")
    for t in timeline:
        print(f"  {t['ts'][:19]} | {t['snippet'][:60]}...")
    print()

    # Memory context for prompt injection
    ctx = build_memory_context("Flutter widget performance")
    print(f"Memory context for prompt ({len(ctx)} chars):")
    print(ctx[:400])
    print()
    print("🎉 chroma_store OK")
