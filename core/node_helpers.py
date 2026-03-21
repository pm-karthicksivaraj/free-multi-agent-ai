# core/node_helpers.py
# Shared helper functions used by all engine coder nodes.
from __future__ import annotations

import os
import re
import hashlib
import logging
from typing import Any, Dict, List, Tuple

logger = logging.getLogger(__name__)


def _log(msg: str) -> None:
    logger.debug(msg)
    print(f"  [node] {msg}")


def _safe_truncate(text: str, limit: int = 12000) -> str:
    return text[:limit] if len(text) > limit else text


def _collect_context(state: Dict[str, Any], max_files: int = 8) -> str:
    """Returns a short summary of already-written files for LLM context."""
    written = state.get("files_written") or []
    if not written:
        return "(no files written yet)"
    lines = []
    for path in written[-max_files:]:
        try:
            size = os.path.getsize(path)
            lines.append(f"  {path}  ({size} bytes)")
        except OSError:
            lines.append(f"  {path}  (not found)")
    return "\n".join(lines)


def _parse_and_write_files(
    raw_output: str,
    project_dir: str,
    iteration: int = 0,
) -> Tuple[List[str], List[str]]:
    """
    Parse ===FILE: path=== ... ===END=== blocks and write them to disk.
    Returns (written_paths, skipped_paths).
    """
    pattern = re.compile(
        r"===FILE:\s*(.+?)===\s*\n(.*?)===END===",
        re.DOTALL,
    )
    written: List[str]  = []
    skipped: List[str]  = []

    for match in pattern.finditer(raw_output):
        rel_path = match.group(1).strip()
        content  = match.group(2)

        # Guard: skip placeholder-only files
        placeholder_signals = [
            "// TODO", "throw UnimplementedError", "# TODO",
            "/* TODO */", "PLACEHOLDER",
        ]
        if any(sig in content for sig in placeholder_signals):
            skipped.append(rel_path)
            continue

        full_path = os.path.join(project_dir, rel_path)
        try:
            os.makedirs(os.path.dirname(full_path), exist_ok=True)
            with open(full_path, "w", encoding="utf-8") as f:
                f.write(content)
            written.append(full_path)
        except OSError as e:
            _log(f"_parse_and_write_files: could not write {rel_path}: {e}")
            skipped.append(rel_path)

    return written, skipped


def _get_coder_llm():
    """Returns the primary coder LLM (qwen2.5-coder:7b via Ollama)."""
    from llm.config import ollama_coder
    return ollama_coder


def _get_infra_llm():
    """Returns the infra LLM (granite-code via Ollama)."""
    from llm.config import ollama_infra
    return ollama_infra


def _build_summaries(project_dir: str) -> Dict[str, int]:
    """Walk project dir and return {rel_path: file_size} for all non-binary files."""
    summaries: Dict[str, int] = {}
    skip_dirs = {".git", "__pycache__", "node_modules", ".dart_tool", "build", ".gradle"}
    for root, dirs, files in os.walk(project_dir):
        dirs[:] = [d for d in dirs if d not in skip_dirs]
        for fname in files:
            full = os.path.join(root, fname)
            rel  = os.path.relpath(full, project_dir)
            try:
                summaries[rel] = os.path.getsize(full)
            except OSError:
                pass
    return summaries
