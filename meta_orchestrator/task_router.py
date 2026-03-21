# ============================================================
# task_router.py — Dynamic routing brain v2
# Changes from v1:
# 1. select_pipeline() added — called by master_router.route()
# 2. complexity values lowercase: "simple"/"moderate"/"complex"
#    (was "SMALL"/"MEDIUM"/"LARGE" — never matched master_router)
# 3. get_routing_summary() fixed — lowercase complexity keys
# 4. Agent names aligned to AGENT_LLMS: "debugger" not "debug"
# 5. react_native domain added to select_pipeline()
# 6. PIPELINE_REGISTRY added — single source of truth for pipeline keys
# 7. get_model_tier() tester minimum raised to "medium" (same as debugger)
# ============================================================
from __future__ import annotations


# ── Complexity keyword signals ────────────────────────────────

COMPLEXITY_SIGNALS: dict[str, list[str]] = {
    "complex": [
        "machine learning", "neural network", "deep learning",
        "algorithm", "optimize", "architecture", "database schema",
        "authentication", "async", "concurrent", "distributed",
        "microservice", "security", "encryption", "performance",
        "complex", "advanced", "agritech", "ocr", "computer vision",
        "yolo", "transformer", "blockchain", "geospatial", "satellite",
        "carbon", "traceability", "real-time", "websocket", "kafka",
        "celery", "redis", "elasticsearch", "payment", "oauth",
        "full app", "complete app", "mvvm", "provider", "bloc",
        "hive", "sqlite", "firebase", "supabase",
        "dark mode", "light mode", "theme",
        "localization", "intl", "i18n", "multilingual",
        "offline", "sync", "auth",
        "material 3", "material design",
        "add edit delete", "crud",
        "flutter", "dart",
    ],
    "moderate": [
        "api", "rest", "crud", "fastapi", "flask", "django",
        "script", "automation", "parser", "crawler", "scraper",
        "test", "unit test", "fix", "debug", "bug", "error",
        "class", "function", "module", "refactor", "update",
        "feature", "database", "postgres", "mysql",
        "orm", "migration", "route", "endpoint", "middleware",
        "screen", "widget", "page", "navigation",
        "stateful", "stateless", "http",
    ],
    "simple": [
        "list", "summarize", "explain", "describe", "document",
        "readme", "comment", "rename", "format", "sort", "filter",
        "simple", "basic", "hello world", "quick", "small", "print",
        "convert", "parse", "read", "write", "calculate", "count",
        "minor", "fix", "update", "change",
    ],
}


# ── Tier ordering ─────────────────────────────────────────────

TIER_ORDER = ["local", "small", "medium", "large"]

AGENT_BASE_TIER: dict[str, str] = {
    "researcher": "local",
    "architect":  "local",
    "planner":    "local",
    "coder":      "large",       # never downgrades
    "debugger":   "medium",      # minimum medium
    "tester":     "medium",      # minimum medium (was missing — now explicit)
    "reviewer":   "local",
    "security":   "medium",
    "documenter": "local",       # local_mini equivalent
    "marketing":  "local",
}


# ── Model display labels ──────────────────────────────────────

MODEL_DISPLAY: dict[str, tuple[str, str]] = {
    "local":      ("Qwen3-8B",         "LM Studio"),
    "small":      ("Qwen3-8B",         "LM Studio"),
    "medium":     ("Qwen2.5-Coder-7B", "Ollama"),
    "large":      ("Qwen2.5-Coder-7B", "Ollama"),
}

COMPLEXITY_LABELS: dict[str, tuple[str, str]] = {
    "simple":   ("🟢 SIMPLE",  "Local models handle everything"),
    "moderate": ("🟠 MODERATE","Mid-size local models"),
    "complex":  ("🔴 COMPLEX", "Full power — all local specialists engaged"),
}


# ── Pipeline registry ─────────────────────────────────────────
# Single source of truth for pipeline key strings.
# crew.py + engines read these to decide which task set to run.

PIPELINE_REGISTRY: dict[str, str] = {
    # Flutter
    "flutter_simple":   "flutter_3agent",    # planner + coder + debugger
    "flutter_moderate": "flutter_5agent",    # + tester + reviewer
    "flutter_complex":  "flutter_elite",     # all 7 agents
    "flutter_debug":    "flutter_debug",     # coder + debugger only

    # React Native
    "rn_simple":        "rn_3agent",
    "rn_moderate":      "rn_5agent",
    "rn_complex":       "rn_elite",
    "rn_debug":         "rn_debug",

    # Strategy / fullstack / backend
    "strategy_simple":  "strategy_light",
    "strategy_moderate":"strategy_v2",
    "strategy_complex": "strategy_deep",
    "strategy_debug":   "strategy_debug",

    # Data / ML
    "data_simple":      "data_light",
    "data_moderate":    "data_v1",
    "data_complex":     "data_deep",

    # Post-build (always runs after flutter/strategy build)
    "post_build":       "langgraph_post_build",
}


# ── Core functions ────────────────────────────────────────────

def detect_complexity(user_request: str) -> str:
    """
    Score-based complexity detection with context awareness.
    Returns: "simple" | "moderate" | "complex"

    Rules:
      complex  : score >= 2, or (score == 1 AND moderate >= 1)
      moderate : any moderate signal OR lone complex keyword
      simple   : only simple signals matched
      moderate : default when nothing matches
    """
    text   = user_request.lower()
    scores = {"complex": 0, "moderate": 0, "simple": 0}

    for level, keywords in COMPLEXITY_SIGNALS.items():
        for kw in keywords:
            if kw in text:
                scores[level] += 1

    # Context-aware: "simple login button" → simple cancels lone complex
    small_cancels = (
        scores["simple"] >= 2 and scores["complex"] == 1
    )

    if scores["complex"] >= 2 and not small_cancels:
        return "complex"
    if scores["complex"] == 1 and not small_cancels and scores["moderate"] >= 1:
        return "complex"    # complex + moderate signal = confirmed complex
    if scores["complex"] == 1 and not small_cancels:
        return "moderate"   # lone complex keyword → downgrade to moderate
    if scores["moderate"] >= 1:
        return "moderate"
    if scores["simple"] >= 1:
        return "simple"

    return "moderate"       # safe default


def select_pipeline(
    domain:     str,
    complexity: str,
    mode:       str = "new",
) -> str:
    """
    Returns a pipeline key string from PIPELINE_REGISTRY.
    Called by master_router.route() to select the task set.

    Parameters
    ----------
    domain     : "flutter" | "react_native" | "strategy" | "data" | "ml"
    complexity : "simple" | "moderate" | "complex"
    mode       : "new" | "fix" | "feature" | "debug"
    """
    # Debug mode always uses the lightweight debug pipeline
    if mode == "debug":
        if domain in {"flutter"}:           return PIPELINE_REGISTRY["flutter_debug"]
        if domain in {"react_native"}:      return PIPELINE_REGISTRY["rn_debug"]
        return PIPELINE_REGISTRY["strategy_debug"]

    # Map domain aliases
    if domain == "ml":
        domain = "data"

    if domain == "react_native":
        key = f"rn_{complexity}"
        return PIPELINE_REGISTRY.get(key, PIPELINE_REGISTRY["rn_moderate"])

    if domain == "flutter":
        key = f"flutter_{complexity}"
        return PIPELINE_REGISTRY.get(key, PIPELINE_REGISTRY["flutter_moderate"])

    if domain == "data":
        key = f"data_{complexity}"
        return PIPELINE_REGISTRY.get(key, PIPELINE_REGISTRY["data_moderate"])

    # strategy / fullstack / backend / cli / writing all use strategy pipeline
    key = f"strategy_{complexity}"
    return PIPELINE_REGISTRY.get(key, PIPELINE_REGISTRY["strategy_moderate"])


def get_model_tier(agent_name: str, task_complexity: str) -> str:
    """
    Return the right tier for an agent given task complexity.

    Rules:
      - coder      → always "large"
      - documenter → always "local"
      - debugger   → minimum "medium"
      - tester     → minimum "medium"
      - others     → lower of task vs agent base (saves tokens)
    """
    if agent_name == "coder":
        return "large"
    if agent_name == "documenter":
        return "local"

    agent_base = AGENT_BASE_TIER.get(agent_name, "medium")

    # Map complexity → tier (complexity names differ from tier names)
    complexity_to_tier = {
        "simple":   "small",
        "moderate": "medium",
        "complex":  "large",
    }
    task_tier = complexity_to_tier.get(task_complexity, "medium")

    if agent_name in {"debugger", "tester"}:
        task_idx = TIER_ORDER.index(task_tier)
        base_idx = TIER_ORDER.index("medium")
        return TIER_ORDER[max(task_idx, base_idx)]

    # Everyone else: use lower of task vs base (cheaper tokens)
    task_idx = TIER_ORDER.index(task_tier)
    base_idx = TIER_ORDER.index(agent_base)
    return TIER_ORDER[min(task_idx, base_idx)]


def get_llm(agent_name: str, task_complexity: str, llm_map: dict):
    """Returns the LLM object for an agent at given complexity."""
    tier = get_model_tier(agent_name, task_complexity)
    return llm_map.get(tier, llm_map.get("medium"))


def get_routing_summary(complexity: str) -> dict:
    """
    Returns display info for the routing table shown in main.py banner.

    FIX: was using "MEDIUM"/"LARGE" — now uses lowercase "moderate"/"complex"
    to match master_router.detect_complexity() output.

    UPDATED: Core roles (tester, architect, security, documenter, marketing)
    are now ALWAYS included — no complexity gate.
    Reviewer & autogen still gated for moderate/complex.
    """
    base: dict[str, dict] = {
        "coder":      {"model": "Qwen2.5-Coder-7B", "provider": "Ollama",    "tier": "large"},
        "planner":    {"model": "DeepSeek-R1-Qwen3-8B", "provider": "LM Studio", "tier": "local"},
    }

    # Always include these core roles (no complexity gate)
    base["tester"]     = {"model": "Qwen2.5-Coder-7B", "provider": "Ollama",    "tier": "medium"}
    base["architect"]  = {"model": "Qwen3-8B",          "provider": "LM Studio", "tier": "local"}
    base["security"]   = {"model": "Qwen2.5-Coder-7B", "provider": "Ollama",    "tier": "medium"}
    base["documenter"] = {"model": "Phi-4-Mini",        "provider": "Ollama",    "tier": "mini"}    # lightweight docs
    base["marketing"]  = {"model": "Mistral-7B",        "provider": "Ollama",    "tier": "medium"}

    # Only add reviewer & autogen for moderate/complex tasks
    if complexity in ("moderate", "complex"):
        base["reviewer"] = {"model": "Qwen3.5-9B", "provider": "LM Studio", "tier": "local"}

    if complexity == "complex":
        base["autogen"] = {"model": "DeepSeek-R1-Qwen3-8B", "provider": "LM Studio", "tier": "local"}

    return base