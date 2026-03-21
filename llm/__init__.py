# llm/__init__.py — LLM package
#
# Re-exports everything so existing imports keep working:
#
#   OLD: from llm_config import local_coder, AGENT_LLMS
#   NEW: from llm import local_coder, AGENT_LLMS
#        — OR keep old file names (see shim files below)
#
# Shim files to create at project root for zero-change backward compat:
#
#   llm_config.py    → from llm.config  import *
#   model_loader.py  → from llm.loader  import *
#   model_manager.py → from llm.manager import *
# ============================================================

from llm.config  import *   # noqa: F401, F403
from llm.loader  import *   # noqa: F401, F403
from llm.manager import *   # noqa: F401, F403

from llm.config  import (   # noqa: F401  — explicit for IDE support
    _local, _ollama,
    ollama_coder, ollama_debugger, ollama_tester, ollama_reviewer,
    ollama_planner, ollama_architect, ollama_security,
    ollama_docwriter, ollama_marketing,
    local_coder, local_debugger, local_tester, local_reviewer,
    local_security, local_planner, local_researcher,
    local_architect, local_docwriter,
    mistral, qwen25_coder, qwen25_coder_7b, llama3,
    TIER_LLMS, AGENT_LLMS, STRICT_TOOL_PROMPT,
    get_llm_for_role, get_model_name_for_role,
)

from llm.loader  import ensure_model_loaded          # noqa: F401
from llm.manager import (                            # noqa: F401
    MODEL_PROFILES, ROLE_ALIASES,
    normalize_agent_name, get_model_profile,
    get_best_model_for_mode, resolve_profile_key,
    switch_for_agent, unload_all_models, print_ram_status,
)