# llm/config.py — Consolidated LLM Config v3.1
# ============================================================
# Changes from v3.0:
#   - litellm.request_timeout raised 180→600 (planner was timing out)
#   - stop sequences added to BOTH factories — kills <|im_start|> token bleed
#   - system_prompt added to _ollama() factory (was only in _local())
#   - num_retries=2 added to both factories
#   - local_planner timeout 300→480, local_architect 480→600
#   - LangGraph helper get_llm_for_role() timeout param added
# ============================================================
from __future__ import annotations

import os
import logging
from dotenv import load_dotenv
from crewai import LLM
from core.model_preference import (
    get_model_profile,
    NON_CODE_PROFILES,
    CODER_ROLES,
)
import litellm

# FIX: was 180 — too low for planner (7-section prompt).
# Planner takes 3–6 min on Mistral 7B. Set ceiling at 600.
litellm.request_timeout = 600

load_dotenv()
logger = logging.getLogger(__name__)

# Alias — real logic lives in core/model_preference.py
MODEL_PROFILES = NON_CODE_PROFILES


# ── Endpoints ─────────────────────────────────────────────────
LOCAL_URL  = os.getenv("LMSTUDIO_URL", "http://localhost:1234/v1")
LOCAL_KEY  = os.getenv("LMSTUDIO_KEY", "lm-studio")
OLLAMA_URL = os.getenv("OLLAMA_URL",   "http://localhost:11434")


# ── LM Studio model IDs (non-code roles) ─────────────────────
LMS_PLANNER    = "mistralai/mistral-7b-instruct-v0.3"
LMS_ARCHITECT  = "qwen/qwen3.5-9b"
LMS_REVIEWER   = "google/gemma-2-9b"
LMS_RESEARCHER = "mistralai/mistral-7b-instruct-v0.3"
LMS_PRODUCT    = "mistralai/mistral-7b-instruct-v0.3"


# ── Ollama model IDs (code roles) ────────────────────────────
OL_CODER      = "qwen2.5-coder:7b"         # primary coder + debugger + tester
OL_INFRA      = "granite-code:8b-instruct" # devops / infra / security
OL_HEAVY      = "deepcoder:14b"            # complex tasks only (optional)
OL_DOCUMENTER = "phi4-mini:latest"         # docs / summaries (lightweight)
OL_MARKETING  = "mistral:7b"              # business / marketing fallback


# ── Agents that get LM Studio LLM ────────────────────────────
LMS_AGENTS = {"planner", "architect", "reviewer", "researcher", "product"}


# ── Strict tool-calling system prompt ────────────────────────
STRICT_TOOL_PROMPT = """You are a precise AI agent controlling tools.

You MUST follow this format whenever you call a tool:

Thought: <your reasoning>
Action: <exact_tool_name>
Action Input: {"param1": "value1", "param2": 123}

Rules:
- ONE Action per response (no multiple tools at once).
- Action Input MUST be valid JSON (double quotes, no trailing commas).
- NEVER output code blocks in Final Answer.
- NEVER dump full files in Final Answer (use tools to write them).
- Final Answer = summary of what was built + files written + status.
"""

# FIX: stop sequences kill <|im_start|> / <|im_end|> token bleed.
# These leaked into Action Input in the log and broke tool calls.
_STOP_SEQUENCES: list[str] = [
    "<|im_start|>",
    "<|im_end|>",
    "imend",
    "imstart",
    "<|endoftext|>",
    "<|end|>",
]


# ══════════════════════════════════════════════════════════════
# FACTORIES
# ══════════════════════════════════════════════════════════════

def _local(
    model_id:    str,
    temperature: float = 0.1,
    max_tokens:  int   = 4096,
    ctx:         int   = 16384,
    timeout:     int   = 600,
    num_retries: int   = 2,
) -> LLM:
    """Factory for LM Studio-backed CrewAI LLM objects."""
    return LLM(
        model         = f"openai/{model_id}",
        base_url      = LOCAL_URL,
        api_key       = LOCAL_KEY,
        temperature   = temperature,
        max_tokens    = max_tokens,
        num_ctx       = ctx,
        system_prompt = STRICT_TOOL_PROMPT,
        timeout       = timeout,
        num_retries   = num_retries,
        stop          = _STOP_SEQUENCES,   # FIX: prevents token bleed
    )


def _ollama(
    model_id:    str,
    temperature: float = 0.2,
    max_tokens:  int   = 4096,
    timeout:     int   = 600,
    num_retries: int   = 2,
) -> LLM:
    """Factory for Ollama-backed CrewAI LLM objects."""
    return LLM(
        model         = f"ollama/{model_id}",
        base_url      = OLLAMA_URL,
        temperature   = temperature,
        max_tokens    = max_tokens,
        timeout       = timeout,
        num_retries   = num_retries,
        system_prompt = STRICT_TOOL_PROMPT,  # FIX: was missing in v3.0
        stop          = _STOP_SEQUENCES,     # FIX: prevents token bleed
    )


# ══════════════════════════════════════════════════════════════
# LM STUDIO MODELS  (non-code roles only)
# ══════════════════════════════════════════════════════════════

# FIX: planner timeout raised 300→480 (7-section plan needs time)
# FIX: architect timeout raised 480→600
local_planner    = _local(LMS_PLANNER,    temperature=0.15, max_tokens=2048, ctx=8192,  timeout=480)
local_architect  = _local(LMS_ARCHITECT,  temperature=0.15, max_tokens=4096, ctx=16384, timeout=600)
local_reviewer   = _local(LMS_REVIEWER,   temperature=0.10, max_tokens=4096, ctx=16384, timeout=480)
local_researcher = _local(LMS_RESEARCHER, temperature=0.15, max_tokens=2048, ctx=8192,  timeout=300)
local_product    = _local(LMS_PRODUCT,    temperature=0.20, max_tokens=2048, ctx=8192,  timeout=300)


# ══════════════════════════════════════════════════════════════
# OLLAMA MODELS  (code + docs roles)
# ══════════════════════════════════════════════════════════════

ollama_coder      = _ollama(OL_CODER,      temperature=0.05, max_tokens=8192, timeout=600)
ollama_infra      = _ollama(OL_INFRA,      temperature=0.05, max_tokens=8192, timeout=600)
ollama_heavy      = _ollama(OL_HEAVY,      temperature=0.05, max_tokens=8192, timeout=900)
ollama_documenter = _ollama(OL_DOCUMENTER, temperature=0.30, max_tokens=2048, timeout=180)
ollama_marketing  = _ollama(OL_MARKETING,  temperature=0.50, max_tokens=2048, timeout=180)


# ── Backward-compat aliases ───────────────────────────────────
local_coder       = ollama_coder
local_debugger    = ollama_coder
local_tester      = ollama_coder
local_security    = ollama_infra
local_docwriter   = ollama_documenter
ollama_docwriter  = ollama_documenter
ollama_debugger   = ollama_coder
ollama_tester     = ollama_coder
ollama_reviewer   = local_reviewer
ollama_planner    = local_planner
ollama_architect  = local_architect
ollama_security   = ollama_infra
mistral           = ollama_marketing
qwen25_coder      = ollama_coder
qwen25_coder_7b   = ollama_coder
llama3            = ollama_coder


# ══════════════════════════════════════════════════════════════
# AGENT → MODEL MAPPING
# ══════════════════════════════════════════════════════════════

AGENT_LLMS: dict[str, LLM] = {
    # ── Ollama (code roles) ───────────────────────────────────
    "coder":      ollama_coder,
    "debugger":   ollama_coder,
    "tester":     ollama_coder,
    "devops":     ollama_infra,
    "security":   ollama_infra,
    "database":   ollama_infra,

    # ── LM Studio (non-code roles) ────────────────────────────
    "planner":    local_planner,
    "architect":  local_architect,
    "reviewer":   local_reviewer,
    "researcher": local_researcher,
    "product":    local_product,

    # ── Ollama (light tasks) ──────────────────────────────────
    "documenter": ollama_documenter,
    "marketing":  ollama_marketing,
}

TIER_LLMS: dict[str, LLM] = {
    "local_mini": ollama_documenter,
    "local":      local_product,
    "small":      local_architect,
    "medium":     ollama_coder,
    "large":      ollama_coder,     # no 14B in default pipeline
}

# ── Agent → raw model ID ──────────────────────────────────────
AGENT_MODEL_IDS: dict[str, str] = {
    "coder":      OL_CODER,
    "debugger":   OL_CODER,
    "tester":     OL_CODER,
    "devops":     OL_INFRA,
    "security":   OL_INFRA,
    "database":   OL_INFRA,
    "planner":    LMS_PLANNER,
    "architect":  LMS_ARCHITECT,
    "reviewer":   LMS_REVIEWER,
    "researcher": LMS_RESEARCHER,
    "product":    LMS_PRODUCT,
    "documenter": OL_DOCUMENTER,
    "marketing":  OL_MARKETING,
}


# ══════════════════════════════════════════════════════════════
# PUBLIC HELPERS — fully delegate to core.model_preference
# ══════════════════════════════════════════════════════════════

def get_llm_for_role(role: str, timeout: int = 300) -> any:
    """
    Returns a LangChain-compatible LLM for the given role.
    Used by LangGraph nodes (not CrewAI crews).
    FIX: added timeout param — was hardcoded 0.4 with no timeout.
    """
    profile = get_model_profile(role)
    backend = profile["backend"]
    model   = profile["name"]

    if backend == "ollama":
        from langchain_community.llms import Ollama
        return Ollama(
            model       = model,
            temperature = 0.4,
            timeout     = timeout,
        )
    else:
        from langchain_openai import ChatOpenAI
        return ChatOpenAI(
            base_url    = os.getenv("LM_STUDIO_BASE_URL", "http://localhost:1234/v1"),
            api_key     = "lm-studio",
            model       = model,
            temperature = 0.4,
            timeout     = timeout,
        )


def get_model_name_for_role(role: str) -> str:
    """Returns the raw model name string for the given role."""
    return get_model_profile(role)["name"]


# ══════════════════════════════════════════════════════════════
__all__ = [
    "_local", "_ollama",
    "local_planner", "local_architect", "local_reviewer",
    "local_researcher", "local_product",
    "local_coder", "local_debugger", "local_tester",
    "local_security", "local_docwriter",
    "ollama_coder", "ollama_infra", "ollama_heavy",
    "ollama_documenter", "ollama_marketing",
    "ollama_debugger", "ollama_tester",
    "ollama_reviewer", "ollama_planner", "ollama_architect",
    "ollama_security", "ollama_docwriter",
    "mistral", "qwen25_coder", "qwen25_coder_7b", "llama3",
    "AGENT_LLMS", "AGENT_MODEL_IDS", "TIER_LLMS",
    "STRICT_TOOL_PROMPT", "LMS_AGENTS", "MODEL_PROFILES",
    "_STOP_SEQUENCES",
    "get_llm_for_role", "get_model_name_for_role",
]
