# memory/clawvault.py — v1.0
# Local markdown vault: lessons, decisions, handoffs, checkpoints.
# Vault lives at: free-multiagent-ai/vault/
from __future__ import annotations

import json
import os
from datetime import datetime
from functools import lru_cache
from typing import Any, Dict, List, Optional

# Add near top of memory/clawvault.py after existing imports:
try:
    from memory.chroma_store import (
        remember_lesson   as _chroma_lesson,
        remember_decision as _chroma_decision,
        remember_project  as _chroma_project,
    )
    _CHROMA_OK = True
except Exception:
    _CHROMA_OK = False
    def _chroma_lesson(*a, **k):   pass
    def _chroma_decision(*a, **k): pass
    def _chroma_project(*a, **k):  pass


# Resolves to: free-multiagent-ai/memory/../../vault = free-multiagent-ai/vault/
_HERE       = os.path.dirname(os.path.abspath(__file__))
_VAULT_ROOT = os.path.normpath(os.path.join(_HERE, "..", "vault"))

VAULT_FOLDERS = [
    "decisions", "lessons", "people", "projects",
    "tasks", "backlog", "handoffs", "inbox",
]


def _ts() -> str:
    return datetime.utcnow().strftime("%Y%m%dT%H%M%SZ")


def _vp(*parts: str) -> str:
    """Build a path inside the vault root."""
    return os.path.join(_VAULT_ROOT, *parts)


def init_vault() -> None:
    """Create vault folder structure on first use."""
    for folder in VAULT_FOLDERS:
        os.makedirs(_vp(folder), exist_ok=True)

    idx = _vp("graph-index.json")
    if not os.path.exists(idx):
        with open(idx, "w") as f:
            json.dump({"nodes": [], "edges": []}, f, indent=2)

    cp = _vp("last-checkpoint.json")
    if not os.path.exists(cp):
        with open(cp, "w") as f:
            json.dump({}, f)


# ── Write helpers ─────────────────────────────────────────────

def store_lesson(
    agent:  str,
    domain: str,
    lesson: str,
    run_id: str = "",
    tags:   Optional[List[str]] = None,
) -> str:
    init_vault()
    slug  = f"{_ts()}_{agent}_{domain[:20].replace(' ', '_')}"
    fpath = _vp("lessons", f"{slug}.md")
    with open(fpath, "w", encoding="utf-8") as f:
        f.write(
            f"# Lesson — {agent} / {domain}\n"
            f"**Run:** {run_id}  \n"
            f"**Time:** {datetime.utcnow().isoformat()}Z  \n"
            f"**Tags:** {', '.join(tags or [])}  \n\n"
            f"{lesson.strip()}\n"
        )
    _index_add("lesson", slug, {"agent": agent, "domain": domain, "tags": tags or []})

    if _CHROMA_OK:
        try:
            _chroma_lesson(agent=agent, domain=domain,
                           lesson=lesson, run_id=run_id, tags=tags)
        except Exception:
            pass
    
    return fpath


def store_decision(
    title:    str,
    context:  str,
    decision: str,
    run_id:   str = "",
    agent:    str = "orchestrator",
) -> str:
    init_vault()
    slug  = f"{_ts()}_{title[:30].replace(' ', '_')}"
    fpath = _vp("decisions", f"{slug}.md")
    with open(fpath, "w", encoding="utf-8") as f:
        f.write(
            f"# Decision: {title}\n"
            f"**Run:** {run_id}  \n**Agent:** {agent}  \n"
            f"**Time:** {datetime.utcnow().isoformat()}Z  \n\n"
            f"## Context\n{context.strip()}\n\n"
            f"## Decision\n{decision.strip()}\n"
        )
    _index_add("decision", slug, {"title": title, "agent": agent})
    return fpath


def store_handoff(
    from_agent: str,
    to_agent:   str,
    summary:    str,
    artifacts:  Optional[List[str]] = None,
    run_id:     str = "",
) -> str:
    init_vault()
    slug  = f"{_ts()}_{from_agent}_to_{to_agent}"
    fpath = _vp("handoffs", f"{slug}.md")
    art   = "\n".join(f"- {a}" for a in (artifacts or [])) or "— none —"
    with open(fpath, "w", encoding="utf-8") as f:
        f.write(
            f"# Handoff: {from_agent} → {to_agent}\n"
            f"**Run:** {run_id}  \n"
            f"**Time:** {datetime.utcnow().isoformat()}Z  \n\n"
            f"## Summary\n{summary.strip()}\n\n"
            f"## Artifacts\n{art}\n"
        )
    _index_add("handoff", slug, {"from": from_agent, "to": to_agent})
    return fpath


def store_project_memory(
    project_id: str,
    domain:     str,
    summary:    str,
    tech_stack: Optional[List[str]] = None,
    run_id:     str = "",
) -> str:
    init_vault()
    slug  = f"{project_id}_{domain[:20].replace(' ', '_')}"
    fpath = _vp("projects", f"{slug}.md")
    tech  = ", ".join(tech_stack or []) or "unknown"
    with open(fpath, "w", encoding="utf-8") as f:
        f.write(
            f"# Project: {project_id}\n"
            f"**Domain:** {domain}  \n**Tech Stack:** {tech}  \n"
            f"**Run:** {run_id}  \n"
            f"**Time:** {datetime.utcnow().isoformat()}Z  \n\n"
            f"## Summary\n{summary.strip()}\n"
        )
    _index_add("project", slug, {"project_id": project_id, "domain": domain})
    return fpath


# ── Checkpoint ────────────────────────────────────────────────

def save_checkpoint(state: Dict[str, Any]) -> None:
    init_vault()
    safe = {
        k: v for k, v in state.items()
        if isinstance(v, (str, int, float, bool, list, dict, type(None)))
    }
    with open(_vp("last-checkpoint.json"), "w", encoding="utf-8") as f:
        json.dump({"ts": _ts(), "state": safe}, f, indent=2)


def load_checkpoint() -> Optional[Dict[str, Any]]:
    cp = _vp("last-checkpoint.json")
    if not os.path.exists(cp):
        return None
    with open(cp, "r", encoding="utf-8") as f:
        data = json.load(f)
    return data.get("state")


# ── Keyword search ────────────────────────────────────────────

def search_vault(
    query:  str,
    folder: str = "lessons",
    top_n:  int = 5,
) -> List[Dict]:
    """
    BM25-style keyword search across a vault folder.
    Returns list of {file, score, snippet}.
    """
    init_vault()
    folder_path = _vp(folder)
    results = []
    qwords  = set(query.lower().split())

    for fname in os.listdir(folder_path):
        if not fname.endswith(".md"):
            continue
        fpath = os.path.join(folder_path, fname)
        with open(fpath, "r", encoding="utf-8") as f:
            text = f.read()
        score = sum(1 for w in qwords if w in text.lower())
        if score > 0:
            results.append({
                "file":    fname,
                "score":   score,
                "snippet": text[:300].replace("\n", " "),
            })

    results.sort(key=lambda r: r["score"], reverse=True)
    return results[:top_n]


# ── Index ─────────────────────────────────────────────────────

def _index_add(kind: str, slug: str, meta: Dict) -> None:
    idx_path = _vp("graph-index.json")
    try:
        with open(idx_path, "r", encoding="utf-8") as f:
            idx = json.load(f)
        idx["nodes"].append({"id": slug, "kind": kind, "ts": _ts(), **meta})
        with open(idx_path, "w", encoding="utf-8") as f:
            json.dump(idx, f, indent=2)
    except Exception:
        pass  # Never crash the main pipeline
