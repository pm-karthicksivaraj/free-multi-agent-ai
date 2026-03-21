# ============================================================
# core/config.py — Central configuration v3.2 (cleaned)
#
# Runtime policy (14 GB Mac):
# - Reasoning/planning      → LM Studio  Qwen3.5-9B-MLX
# - Coding/debug/test/etc.  → Ollama    qwen2.5-coder:7b
# - Deep review             → LM Studio Gemma-2-9B
# - Marketing/product copy  → LM Studio Mistral-7B-Instruct
# - Lightweight doc polish  → Ollama    Phi4-mini
#
# LM Studio RAM rule:
# - Reasoning, review_pro, marketing share LM Studio RAM.
# - Coder group is on Ollama → no LM Studio RAM conflict.
# ============================================================
from __future__ import annotations

import os
from dataclasses import dataclass, field
from functools import lru_cache
from typing import Any, Dict, List

try:
    import yaml
except ImportError:
    yaml = None


DEBUG_ROUTING = os.getenv("DEBUG_ROUTING", "0") == "1"


def set_debug_routing(enabled: bool) -> None:
    global DEBUG_ROUTING
    DEBUG_ROUTING = bool(enabled)


class ConfigError(RuntimeError):
    pass

PROJECT_ROOT = os.path.dirname(os.path.abspath(__file__))
VAULT_DIR    = os.path.join(PROJECT_ROOT, "..", "vault")
SKILLS_DIR   = os.path.join(PROJECT_ROOT, "..", "skills")
UI_SKILL_DIR = os.path.join(SKILLS_DIR, "ui-ux-pro-max")


# ── YAML-backed configs (departments/domains/models.yaml) ─────

def _config_path(name: str) -> str:
    here = os.path.dirname(os.path.abspath(__file__))
    return os.path.join(here, "..", "config", name)


@lru_cache(maxsize=1)
def load_departments_config() -> Dict[str, Any]:
    path = _config_path("departments.yaml")
    if not os.path.exists(path):
        raise ConfigError(f"departments.yaml not found at {path}")
    if yaml is None:
        raise ConfigError("PyYAML not installed. Run `pip install pyyaml`.")
    with open(path, "r", encoding="utf-8") as f:
        return yaml.safe_load(f) or {}


@lru_cache(maxsize=1)
def load_domains_config() -> Dict[str, Any]:
    path = _config_path("domains.yaml")
    if not os.path.exists(path):
        raise ConfigError(f"domains.yaml not found at {path}")
    if yaml is None:
        raise ConfigError("PyYAML not installed. Run `pip install pyyaml`.")
    with open(path, "r", encoding="utf-8") as f:
        return yaml.safe_load(f) or {}


def get_department(key: str) -> Dict[str, Any]:
    return load_departments_config()["departments"][key]


def get_domain(key: str) -> Dict[str, Any]:
    return load_domains_config()["domains"][key]


def _models_config_path() -> str:
    here = os.path.dirname(os.path.abspath(__file__))
    return os.path.join(here, "..", "config", "models.yaml")


@lru_cache(maxsize=1)
def _load_models_config() -> Dict[str, Any]:
    if yaml is None:
        raise ConfigError("PyYAML not installed. Run `pip install pyyaml`.")
    path = _models_config_path()
    if not os.path.exists(path):
        raise ConfigError(f"models.yaml not found at {path}")
    with open(path, "r", encoding="utf-8") as f:
        data = yaml.safe_load(f) or {}
    return data


def get_profile(name: str) -> Dict[str, Any]:
    cfg = _load_models_config()
    try:
        return cfg["profiles"][name]
    except KeyError:
        raise ConfigError(f"Unknown model profile: {name}")


def get_profile_for_agent(agent: str) -> Dict[str, Any]:
    """
    Backwards-compatible YAML lookup for company-mode.
    For LangGraph agents, use get_model_profile/AgentConfig instead.
    """
    cfg = _load_models_config()
    profile_name = cfg.get("agents", {}).get(agent)
    if not profile_name:
        # Soft fallback instead of hard error.
        return get_profile("general")
    return get_profile(profile_name)


def get_team_for_domain(domain: str) -> List[str]:
    cfg = _load_models_config()
    dom = cfg.get("domains", {}).get(domain.lower())
    if dom is None:
        dom = cfg["domains"]["DEFAULT"]
    return list(dom.get("team", []))


# ── Version ───────────────────────────────────────────────────
VERSION = "3.2.0"

# ── Endpoints ─────────────────────────────────────────────────
OLLAMA_BASE_URL    = os.getenv("OLLAMA_BASE_URL",    "http://localhost:11434")
LM_STUDIO_BASE_URL = os.getenv("LM_STUDIO_BASE_URL", "http://localhost:1234")
LM_STUDIO_API_KEY  = os.getenv("LM_STUDIO_API_KEY",  "lm-studio")

# ── Output directories ────────────────────────────────────────
OUTPUT_BASE_DIR = os.path.expanduser(os.getenv("OUTPUT_DIR", "~/Desktop/ai-projects"))
LOG_DIR         = os.path.join(OUTPUT_BASE_DIR, "logs")
REPORTS_DIR     = os.path.join(OUTPUT_BASE_DIR, "reports")
BUILDS_DIR      = os.path.join(OUTPUT_BASE_DIR, "builds")

# ── Runtime limits ────────────────────────────────────────────
LANGGRAPH_RECURSION_LIMIT = int(os.getenv("RECURSION_LIMIT",      "30"))
MAX_DEBUG_ITERATIONS      = int(os.getenv("MAX_DEBUG_ITERATIONS", "5"))
MAX_RAM_GB                = float(os.getenv("MAX_RAM_GB",          "14.0"))
SAFE_SINGLE_MODEL_GB      = float(os.getenv("SAFE_SINGLE_MODEL_GB","8.5"))

# ── HTTP timeouts ─────────────────────────────────────────────
HTTP_CONNECT_TIMEOUT = 30.0
HTTP_READ_TIMEOUT    = 600.0
HTTP_WRITE_TIMEOUT   = 60.0

# ── Per-backend safe context caps ─────────────────────────────
CONTEXT_LIMITS: dict[str, int] = {
    "lmstudio": 8192,
    "ollama":   4096,
}


# ══════════════════════════════════════════════════════════════
# MODEL PROFILES (LangGraph agents)
# ══════════════════════════════════════════════════════════════

def _qwen35() -> dict:
    return {
        "name":    "Qwen3.5-9B-MLX",
        "path":    "qwen3.5-9b-mlx",
        "ram_gb":  5.98,
        "ctx":     8192,
        "backend": "lmstudio",
    }


def _qwen_coder7b() -> dict:
    return {
        "name":    "Qwen2.5-Coder-7B",
        "path":    "qwen2.5-coder:7b",
        "ram_gb":  4.0,
        "ctx":     4096,
        "backend": "ollama",
    }


MODEL_PROFILES: dict[str, dict] = {
    # ── Primary reasoning / planning (LM Studio) ─────────────
    "planner":      _qwen35(),
    "planner_pro":  _qwen35(),
    "architect":    _qwen35(),
    "researcher":   _qwen35(),
    "autogen":      _qwen35(),
    "general":      _qwen35(),

    # ── Coding / debug / test / review (Ollama) ──────────────
    # All share Qwen2.5-Coder-7B via Ollama /generate.
    "coder":        _qwen_coder7b(),
    "heavy_coder":  _qwen_coder7b(),
    # NOTE: 'heavycoder' is just a bandit-arm alias → mapped in AGENT_MODEL_MAP.
    "debugger":     _qwen_coder7b(),
    "tester":       _qwen_coder7b(),
    "security":     _qwen_coder7b(),
    "reviewer":     _qwen_coder7b(),
    "documenter":   _qwen_coder7b(),

    # ── Specialist review (LM Studio) ────────────────────────
    "review_pro": {
        "name":    "Gemma-2-9B",
        "path":    "google/gemma-2-9b",
        "ram_gb":  5.76,
        "ctx":     8192,
        "backend": "lmstudio",
    },

    # ── Product / marketing copy (LM Studio) ─────────────────
    "product": {
        "name":    "Mistral-7B-Instruct",
        "path":    "mistralai/mistral-7b-instruct-v0.3",
        "ram_gb":  4.37,
        "ctx":     4096,
        "backend": "lmstudio",
    },
    "marketing": {
        "name":    "Mistral-7B-Instruct",
        "path":    "mistralai/mistral-7b-instruct-v0.3",
        "ram_gb":  4.37,
        "ctx":     4096,
        "backend": "lmstudio",
    },

    # ── Lightweight doc/editor (Ollama) ──────────────────────
    "doc": {
        "name":    "Phi4-Mini",
        "path":    "phi4-mini:latest",
        "ram_gb":  2.5,
        "ctx":     4096,
        "backend": "ollama",
    },
}


# ── Agent → profile key map ───────────────────────────────────
AGENT_MODEL_MAP: dict[str, str] = {
    "architect":    "architect",
    "planner":      "planner",
    "planner_pro":  "planner_pro",
    "researcher":   "researcher",
    "reviewer":     "reviewer",
    "review_pro":   "review_pro",
    "documenter":   "documenter",
    "coder":        "coder",
    "heavy_coder":  "heavy_coder",
    "heavycoder":   "heavy_coder",      # alias for bandit arm
    "debugger":     "debugger",
    "tester":       "tester",
    "security":     "security",
    "marketing":    "marketing",
    "doc":          "doc",
    "product":      "product",
    "autogen":      "autogen",
    "general":      "general",
}


# ── Mode → best profile key ───────────────────────────────────
MODE_BEST_MODEL: dict[str, str] = {
    "new":     "planner_pro",
    "fix":     "debugger",
    "feature": "planner_pro",
    "debug":   "debugger",
}


# ══════════════════════════════════════════════════════════════
# DOMAIN CONSTANTS + KEYWORD LISTS (single source)
# ══════════════════════════════════════════════════════════════

DOMAIN_FLUTTER      = "flutter"
DOMAIN_REACT_NATIVE = "react_native"
DOMAIN_PYTHON       = "python"
DOMAIN_JAVASCRIPT   = "javascript"
DOMAIN_WRITING      = "writing"
DOMAIN_DATA         = "data"
DOMAIN_ML           = "ml"
DOMAIN_DEVOPS       = "devops"
DOMAIN_MOBILE       = "mobile"
DOMAIN_STRATEGY     = "strategy"
DOMAIN_GENERIC      = "generic"

DOMAIN_KEYWORD_REGISTRY: dict[str, list[str]] = {
    DOMAIN_FLUTTER: [
        "android app", "bloc", "cross platform app", "cupertino",
        "dart", "flutter", "flutter page", "flutter screen", "flutter ui",
        "flutter_bloc", "getx", "go_router", "hive", "ios app",
        "isar", "material app", "mobile app", "provider",
        "pubspec", "riverpod", "scaffold", "stateful", "statefulwidget",
        "stateless", "statelesswidget", "widget",
    ],
    DOMAIN_REACT_NATIVE: [
        "expo", "expo router", "metro bundler", "native base",
        "nativewind", "react native", "react-native", "react_native",
        "rn", "rnc", "stylesheet", "usenavigation",
    ],
    DOMAIN_PYTHON: [
        "api server", "argparse", "asyncio", "celery", "click",
        "cli", "command line", "data pipeline", "django", "etl",
        "fastapi", "flask", "graphql", "machine learning", "numpy",
        "pandas", "pydantic", "pytest", "python", "pytorch",
        "rest api", "scikit", "script", "sqlalchemy", "tensorflow",
        "typer", "uvicorn", "websocket",
    ],
    DOMAIN_JAVASCRIPT: [
        "angular", "api route", "bun", "deno", "drizzle",
        "express", "frontend", "fullstack", "javascript",
        "netlify", "next.js", "nextjs", "node", "nodejs",
        "nuxt", "prisma", "react", "shadcn", "spa",
        "ssr", "tailwind", "typescript", "vercel", "vite",
        "vue", "webpack",
    ],
    DOMAIN_DATA: [
        "airflow", "analytics", "bigquery", "chart", "csv",
        "dashboard", "data analysis", "data pipeline", "data warehouse",
        "database", "dbt", "etl", "elt",
        "excel", "jupyter", "matplotlib", "notebook", "pandas", "plotly",
        "powerbi", "pyspark", "query", "seaborn", "snowflake", "spark",
        "spreadsheet", "sql", "tableau", "visualisation", "visualization",
    ],
    DOMAIN_ML: [
        "classification", "computer vision", "fine-tune", "finetune",
        "huggingface", "inference", "lora", "model training",
        "neural", "neural network", "nlp", "ocr", "paddleocr",
        "pytorch", "rag", "sentiment", "stable diffusion",
        "tensorflow", "train model", "training", "transformer",
        "transformers", "vector store", "yolo",
    ],
    DOMAIN_DEVOPS: [
        "ansible", "aws", "azure", "caddy", "cert", "ci/cd",
        "cloud", "deploy", "deployment", "digitalocean", "docker",
        "docker-compose", "dockerfile", "gcp", "github actions",
        "gitlab ci", "helm", "infrastructure", "jenkins",
        "k8s", "kubernetes", "nginx", "ssl", "terraform", "vps",
    ],
    DOMAIN_MOBILE: [
        "android", "app store", "biometric", "capacitor",
        "deep link", "expo", "in-app purchase", "ios",
        "kotlin", "mobile", "play store", "push notification",
        "react native", "swift", "swiftui",
    ],
    DOMAIN_STRATEGY: [
        "angular", "api", "backend", "blog", "express",
        "fastapi", "flask", "frontend", "full stack", "fullstack",
        "laravel", "linkedin", "marketing", "nestjs", "next",
        "nuxt", "proposal", "react", "substack", "svelte", "vue",
        "marketing plan", "marketing strategy", "go-to-market",
        "consultant", "fmcg", "brand", "branding", "campaign",
        "general trade", "modern trade", "retail", "distribution",
        "excel", "spreadsheet", "table", "presentation", "slide",
        "business plan", "business strategy", "business case",
        "revenue", "budget", "kpi", "roi", "target audience",
        "value proposition", "positioning", "segmentation",
        "above the line", "below the line", "atl", "btl",
        "promotion", "pricing strategy", "product strategy",
        "quarterly", "q1", "q2", "q3", "q4", "annual plan",
        "coffee", "beverage", "food", "cpg", "consumer goods",
    ],
    DOMAIN_WRITING: [
        "write", "draft", "article", "blog", "essay", "report",
        "proposal", "whitepaper", "documentation", "readme",
        "email", "letter", "script", "story", "content",
        "copywrite", "marketing copy", "press release",
        "technical writing", "user guide", "manual",
        "marketing plan", "strategy document", "business plan",
        "consultant", "comprehensive plan", "structured",
        "actionable", "format as", "create a plan", "act as",
    ],
}


# ══════════════════════════════════════════════════════════════
# HELPERS
# ══════════════════════════════════════════════════════════════

def get_model_profile(agent_name: str) -> dict:
    key = AGENT_MODEL_MAP.get(agent_name, agent_name)
    if key not in MODEL_PROFILES:
        print(f"  ⚠️  No profile for '{agent_name}' (key: '{key}') — using 'general'")
        return MODEL_PROFILES["general"]
    return MODEL_PROFILES[key]


def get_base_url(backend: str) -> str:
    return LM_STUDIO_BASE_URL if backend == "lmstudio" else OLLAMA_BASE_URL


def detect_domain(request: str) -> str:
    text = request.lower()
    scores: dict[str, int] = {
        domain: sum(1 for kw in keywords if kw in text)
        for domain, keywords in DOMAIN_KEYWORD_REGISTRY.items()
    }
    best = max(scores, key=lambda d: scores[d])
    return best if scores[best] > 0 else DOMAIN_GENERIC


def validate_config() -> list[str]:
    warnings: list[str] = []

    try:
        os.makedirs(OUTPUT_BASE_DIR, exist_ok=True)
    except OSError as e:
        warnings.append(f"OUTPUT_DIR not writable: {OUTPUT_BASE_DIR} — {e}")

    try:
        import psutil
        avail_gb = psutil.virtual_memory().available / (1024 ** 3)
        if avail_gb < 6.0:
            warnings.append(
                f"Low RAM: {avail_gb:.1f} GB available — "
                f"complex pipelines may fail. Close other apps."
            )
    except ImportError:
        warnings.append("psutil not installed — RAM checks disabled")

    for key, profile in MODEL_PROFILES.items():
        for field_name in ("name", "path", "ram_gb", "ctx", "backend"):
            if field_name not in profile:
                warnings.append(f"MODEL_PROFILES['{key}'] missing field '{field_name}'")
        if profile.get("backend") not in ("lmstudio", "ollama"):
            warnings.append(
                f"MODEL_PROFILES['{key}']['backend'] must be "
                f"'lmstudio' or 'ollama', got '{profile.get('backend')}'"
            )

    for agent, key in AGENT_MODEL_MAP.items():
        if key not in MODEL_PROFILES:
            warnings.append(
                f"AGENT_MODEL_MAP['{agent}'] = '{key}' "
                f"but MODEL_PROFILES has no '{key}' entry"
            )

    return warnings


def ensure_dirs() -> None:
    for d in [OUTPUT_BASE_DIR, LOG_DIR, REPORTS_DIR, BUILDS_DIR]:
        os.makedirs(d, exist_ok=True)


# ══════════════════════════════════════════════════════════════
# RAM GROUPS (for LM Studio swap logic)
# ══════════════════════════════════════════════════════════════

RAM_GROUP_REASONING = frozenset({
    "planner", "planner_pro", "architect",
    "researcher", "autogen", "general",
})

# Coder group now on Ollama; kept only for bookkeeping.
RAM_GROUP_CODER = frozenset({
    "coder", "heavy_coder", "debugger",
    "tester", "security", "reviewer", "documenter",
})

RAM_GROUP_REVIEW = frozenset({
    "review_pro",
})

RAM_GROUP_MARKETING = frozenset({
    "product", "marketing",
})

RAM_GROUP_LITE = frozenset({
    "doc",
})

# Only LM Studio-backed groups participate in RAM ejection.
LM_STUDIO_RAM_GROUPS: list[frozenset] = [
    RAM_GROUP_REASONING,
    RAM_GROUP_REVIEW,
    RAM_GROUP_MARKETING,
]


# ══════════════════════════════════════════════════════════════
# AgentConfig + Role Capability Map
# ══════════════════════════════════════════════════════════════

@dataclass
class AgentConfig:
    """
    Built by role_router_node and passed through state.
    Workers read this to know which model/backend/instructions to use.
    """
    agent_name:   str
    profile_key:  str
    model_name:   str
    backend:      str
    instructions: str            = ""
    context:      str            = ""
    tools:        list[str]      = field(default_factory=list)
    metadata:     dict[str, str] = field(default_factory=dict)

    @classmethod
    def from_profile(cls, agent_name: str, **kwargs) -> "AgentConfig":
        profile_key = AGENT_MODEL_MAP.get(agent_name, "general")
        profile     = MODEL_PROFILES.get(profile_key, MODEL_PROFILES["general"])
        return cls(
            agent_name=agent_name,
            profile_key=profile_key,
            model_name=profile["path"],
            backend=profile["backend"],
            **kwargs,
        )

    def display_header(self, task: str = "", project: str = "") -> str:
        width = 60
        bar   = "═" * width
        return (
            f"\n╔{bar}╗\n"
            f"║  🤖 AGENT     : {self.agent_name:<41}║\n"
            f"║  🧠 MODEL     : {self.model_name:<41}║\n"
            f"║  🖥️  BACKEND   : {self.backend:<41}║\n"
            f"║  📁 PROJECT   : {(project or 'N/A'):<41}║\n"
            f"║  📋 TASK      : {(task[:40] or 'N/A'):<41}║\n"
            f"╚{bar}╝\n"
        )


ROLE_CAPABILITY_MAP: dict[str, dict] = {
    # Planning / reasoning
    "plan":       {"profile": "planner",     "worker": "planner_node"},
    "plan_pro":   {"profile": "planner_pro", "worker": "planner_node"},
    "architect":  {"profile": "architect",   "worker": "architect_node"},
    "research":   {"profile": "researcher",  "worker": "researcher_node"},
    "autogen":    {"profile": "autogen",     "worker": "autogen_node"},
    "general":    {"profile": "general",     "worker": "general_node"},

    # Engineering (coder group on Ollama)
    "code":       {"profile": "coder",       "worker": "coder_node"},
    "heavy_code": {"profile": "heavy_coder", "worker": "coder_node"},
    "debug":      {"profile": "debugger",    "worker": "debug_node"},
    "test":       {"profile": "tester",      "worker": "tester_node"},
    "security":   {"profile": "security",    "worker": "security_node"},
    "review":     {"profile": "reviewer",    "worker": "review_node"},
    "doc":        {"profile": "documenter",  "worker": "documenter_node"},

    # Marketing / product
    "marketing":  {"profile": "marketing",   "worker": "marketing_node"},
    "product":    {"profile": "product",     "worker": "product_node"},

    # Review pro
    "review_pro": {"profile": "review_pro",  "worker": "review_pro_node"},
}


def resolve_role(task_text: str) -> str:
    """
    Map a task string to a role key using domain detection + keyword fallback.
    Returns a key from ROLE_CAPABILITY_MAP (e.g. 'code', 'marketing').
    """
    domain = detect_domain(task_text)
    DOMAIN_TO_ROLE: dict[str, str] = {
        DOMAIN_FLUTTER:      "code",
        DOMAIN_REACT_NATIVE: "code",
        DOMAIN_PYTHON:       "code",
        DOMAIN_JAVASCRIPT:   "code",
        DOMAIN_DEVOPS:       "code",
        DOMAIN_ML:           "code",
        DOMAIN_DATA:         "research",
        DOMAIN_MOBILE:       "code",
        DOMAIN_WRITING:      "doc",
        DOMAIN_STRATEGY:     "marketing",
    }
    return DOMAIN_TO_ROLE.get(domain, "general")
