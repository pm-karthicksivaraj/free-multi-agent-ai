#!/usr/bin/env python
"""
Quick sanity check for coder_node v10 refactor dependencies.

Run from project root:

    (venv) python verify_coder_dependencies.py
"""

import importlib
import os
import sys
from types import ModuleType
from typing import Any

PROJECT_ROOT = os.path.dirname(os.path.abspath(__file__))
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)


def check_import(path: str) -> ModuleType | None:
    try:
        mod = importlib.import_module(path)
        print(f"[OK]   import {path}")
        return mod
    except Exception as e:
        print(f"[FAIL] import {path} -> {e.__class__.__name__}: {e}")
        return None


def check_attr(mod: ModuleType | None, name: str) -> Any | None:
    if mod is None:
        print(f"[SKIP] {name} (module missing)")
        return None
    if hasattr(mod, name):
        print(f"[OK]   {mod.__name__}.{name}")
        return getattr(mod, name)
    print(f"[FAIL] {mod.__name__}.{name} (missing)")
    return None


def main() -> None:
    print("=== Verifying core modules ===")

    # 1) State & config
    m_state = check_import("meta_orchestrator.state")
    for fn in ["BuildState", "compute_error_hash"]:
        check_attr(m_state, fn)

    m_config = check_import("core.config")
    for name in ["MODEL_PROFILES", "AGENT_MODEL_MAP"]:
        check_attr(m_config, name)

    # 2) Persona manager
    m_persona = check_import("meta_orchestrator.persona_manager")
    # Functions we expect to use / extend
    for fn in [
        "select_persona",          # may already exist
        "select_department_persona",
        "get_persona",             # if present
    ]:
        check_attr(m_persona, fn)

    # 3) LLM clients
    m_llm_client = check_import("llm.llm_client")
    m_ollama = check_import("llm.ollama_client")

    # Try some common call names – adjust based on your actual API
    for fn in ["call_model", "call_llm", "call_ollama"]:
        check_attr(m_llm_client, fn)
    for fn in ["call_ollama", "generate"]:
        check_attr(m_ollama, fn)

    # 4) File utilities
    m_file_utils = check_import("core.file_utils")
    for fn in [
        "write_text_atomic",
        "read_text",
        "is_safe_relative_path",
        "extract_file_blocks",
        "write_generated_files",
    ]:
        check_attr(m_file_utils, fn)

    # 5) Existing coder node (v9) – make sure it still imports
    m_coder = check_import("engines.strategy_engine.nodes.coder_node")
    for fn in [
        "coder_node",
        "build_coder_prompt",
    ]:
        check_attr(m_coder, fn)

    # 6) LangGraph engine helpers we rely on
    m_engine = check_import("meta_orchestrator.langgraph_engine")
    for fn in [
        "route_after_router",
        "route_after_self_eval",
        "_resolve_mode",
        "_resolve_pipeline",
        "_resolve_engine",
    ]:
        check_attr(m_engine, fn)

    # 7) New modules we plan to add (should be FAIL for now; useful after refactor)
    print("\n=== Optional (expected to FAIL before refactor) ===")
    check_import("engines.strategy_engine.nodes.prompt_builder")
    check_import("engines.strategy_engine.nodes.file_policy")

    print("\n=== Done ===")


if __name__ == "__main__":
    main()