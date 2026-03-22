# ============================================================
# dept_pipelines.py — v2
#
# Single source of truth for:
#   SESSION_PIPELINE_MAP → nodes run once per session (planning)
#   TASK_PIPELINE_MAP    → nodes run per task (what banners show)
#   DEPT_PIPELINE_MAP    → alias = TASK_PIPELINE_MAP (legacy)
#   DEPT_MODEL_MAP       → which LLM model loads per dept
#   DEPT_DISPLAY_MAP     → human-readable labels + icons
#   DEPT_COMPLEXITY_MAP  → token budget hints per dept
#   DEPT_ALIASES         → alternate names → canonical key
#
# Imported by:
#   dept_supervisor.py  → pick per-task pipeline
#   dept_session.py     → load model + session pipeline at start
#   llm_queue.py        → model name for switch_for_agent()
#   main.py             → dept menu labels
#   product_node.py     → framework-aware PRD sections
#   project_detector.py → zero_condition per stack
#
# Design rules:
#   - Every dept key is lowercase, no spaces, no hyphens
#   - Pipeline lists reference LangGraph node names exactly
#   - Model names match keys in core/config.py MODELPROFILES
#   - Adding a new dept = add one entry to each map below
# ============================================================
from __future__ import annotations

from typing import Dict, List, NamedTuple, Optional

# ══════════════════════════════════════════════════════════════
# SESSION PIPELINE MAP
# Nodes that run ONCE per session before task decomposition.
# Used by DeptSession._run_session_pipeline().
# ══════════════════════════════════════════════════════════════

SESSION_PIPELINE_MAP: Dict[str, List[str]] = {
    # Engineering: session-level planning only
    "flutter":    ["product", "architect", "planner"],
    "python":     ["product", "architect", "planner"],
    "javascript": ["product", "architect", "planner"],
    "devops":     ["product", "planner"],
    "security":   ["product", "planner"],
    "data":       ["product", "planner"],
    "ml":         ["product", "planner"],

    # Business / Content: product + department doc planning
    "marketing":  ["product", "department"],
    "sales":      ["product", "department"],
    "finance":    ["product", "department"],
    "hr":         ["product", "department"],
    "support":    ["product", "department"],
    "accounting": ["product", "department"],
    "itmanagement": ["product", "department"],
    "network":    ["product", "department"],
    "infraops":   ["product", "department"],
    "content":    ["product", "department"],
    "doc":        ["product", "department"],

    # Generic fallback
    "generic":    ["product", "department"],
}

# ══════════════════════════════════════════════════════════════
# TASK PIPELINE MAP
# Nodes that run per task. This is what should appear as the
# "Pipeline :" line in the task list and execution logs.
# ══════════════════════════════════════════════════════════════

TASK_PIPELINE_MAP: Dict[str, List[str]] = {
    # ── Engineering: code output ──────────────────────────────
    "flutter": [
        "coder", "post_coder_hook", "self_eval",
        "validate", "analyze", "doc",
    ],
    "python": [
        "coder", "post_coder_hook", "self_eval",
        "validate", "doc",
    ],
    "javascript": [
        "coder", "post_coder_hook", "self_eval",
        "validate", "doc",
    ],
    "devops": [
        "coder", "validate", "security",
    ],
    "security": [
        "coder", "validate", "security",
    ],
    "data": [
        "coder", "analyze", "doc",
    ],
    "ml": [
        "coder", "analyze", "self_eval", "doc",
    ],

    # ── Business: text / document output ─────────────────────
    # For now these still use product/department/doc per task
    "marketing": [
        "product", "department", "doc",
    ],
    "sales": [
        "product", "department", "doc",
    ],
    "finance": [
        "product", "department", "doc",
    ],
    "hr": [
        "product", "department", "doc",
    ],
    "support": [
        "product", "department", "doc",
    ],
    "accounting": [
        "product", "department", "doc",
    ],
    "itmanagement": [
        "product", "department", "doc",
    ],
    "network": [
        "product", "department", "doc",
    ],
    "infraops": [
        "product", "department", "doc",
    ],

    # ── Content ────────────────────────────────────────────────
    "content": [
        "product", "department", "doc",
    ],
    "doc": [
        "product", "department",
    ],

    # ── Generic fallback ──────────────────────────────────────
    "generic": [
        "product", "department", "doc",
    ],
}

# Backwards-compatible alias for existing imports
DEPT_PIPELINE_MAP: Dict[str, List[str]] = TASK_PIPELINE_MAP

# ══════════════════════════════════════════════════════════════
# MODEL MAP
# One model per dept. Loaded at session start, ejected after
# each node via eject_after_agent().
# ══════════════════════════════════════════════════════════════

DEPT_MODEL_MAP: Dict[str, str] = {
    # ── Engineering (code-heavy) ─────────────────────────────
    "flutter":      "qwen2.5-coder:7b",
    "python":       "qwen2.5-coder:7b",
    "javascript":   "qwen2.5-coder:7b",
    "devops":       "qwen2.5-coder:7b",
    "security":     "qwen2.5-coder:7b",

    # Data / ML use reasoning model rather than pure coder
    "data":         "qwen3.5-9b-mlx",
    "ml":           "qwen3.5-9b-mlx",

    # ── Business (reasoning + some narrative) ────────────────
    "marketing":    "mistral:7b",
    "sales":        "mistral:7b",
    "finance":      "qwen3.5-9b-mlx",
    "hr":           "mistral:7b",
    "support":      "mistral:7b",
    "accounting":   "qwen3.5-9b-mlx",
    "itmanagement": "qwen3.5-9b-mlx",
    "network":      "qwen3.5-9b-mlx",
    "infraops":     "qwen3.5-9b-mlx",

    # ── Content / docs ───────────────────────────────────────
    "content":      "mistral:7b",
    "doc":          "mistral:7b",

    # ── Fallback ─────────────────────────────────────────────
    "generic":      "qwen3.5-9b-mlx",
}

# ══════════════════════════════════════════════════════════════
# DISPLAY MAP
# Human-readable labels and icons for terminal UI.
# Used by main.py dept menu.
# ══════════════════════════════════════════════════════════════

class DeptDisplay(NamedTuple):
    icon:  str
    label: str
    group: str   # ENGINEERING | BUSINESS | CONTENT | ADVANCED

DEPT_DISPLAY_MAP: Dict[str, DeptDisplay] = {
    # Engineering
    "flutter":      DeptDisplay("📱", "Flutter / Mobile",        "ENGINEERING"),
    "python":       DeptDisplay("🐍", "Python / Backend",        "ENGINEERING"),
    "javascript":   DeptDisplay("🌐", "JavaScript / Frontend",   "ENGINEERING"),
    "devops":       DeptDisplay("⚙️ ", "DevOps / Infrastructure","ENGINEERING"),
    "security":     DeptDisplay("🔒", "Security / Audit",        "ENGINEERING"),
    "data":         DeptDisplay("📊", "Data / Analytics",        "ENGINEERING"),
    "ml":           DeptDisplay("🤖", "ML / AI Models",          "ENGINEERING"),

    # Business
    "marketing":    DeptDisplay("📣", "Marketing / Campaigns",   "BUSINESS"),
    "sales":        DeptDisplay("💼", "Sales / Proposals",       "BUSINESS"),
    "finance":      DeptDisplay("💰", "Finance / Accounting",    "BUSINESS"),
    "hr":           DeptDisplay("👥", "HR / Talent",             "BUSINESS"),
    "support":      DeptDisplay("🎧", "Customer Support",        "BUSINESS"),
    "accounting":   DeptDisplay("🧾", "Accounting / Ledger",     "BUSINESS"),
    "itmanagement": DeptDisplay("🖥️ ", "IT Management",          "BUSINESS"),
    "network":      DeptDisplay("🔗", "Network / Connectivity",  "BUSINESS"),
    "infraops":     DeptDisplay("🏗️ ", "Infrastructure Ops",     "BUSINESS"),

    # Content
    "content":      DeptDisplay("✍️ ", "Content / Copywriting",  "CONTENT"),
    "doc":          DeptDisplay("📄", "Documentation / Training","CONTENT"),

    # Advanced
    "generic":      DeptDisplay("⚡", "Generic / Auto-detect",   "ADVANCED"),
}

# ══════════════════════════════════════════════════════════════
# COMPLEXITY MAP
# Token budget hints per dept.
# Used by dept_supervisor.py to set estimated_tokens fallback
# ══════════════════════════════════════════════════════════════

DEPT_COMPLEXITY_MAP: Dict[str, int] = {
    "flutter":      3500,
    "python":       2800,
    "javascript":   2800,
    "devops":       2200,
    "security":     2500,
    "data":         2500,
    "ml":           3500,
    "marketing":    2500,
    "sales":        2000,
    "finance":      3000,
    "hr":           2000,
    "support":      1500,
    "accounting":   2800,
    "itmanagement": 2000,
    "network":      2000,
    "infraops":     2200,
    "content":      2000,
    "doc":          1800,
    "generic":      2000,
}

# ══════════════════════════════════════════════════════════════
# ALIASES
# Maps alternate/shorthand names → canonical dept key.
# Used by pick_department() for text-based selection.
# ══════════════════════════════════════════════════════════════

DEPT_ALIASES: Dict[str, str] = {
    # Flutter
    "mobile":           "flutter",
    "dart":             "flutter",
    "app":              "flutter",

    # Python
    "backend":          "python",
    "fastapi":          "python",
    "django":           "python",
    "flask":            "python",
    "api":              "python",

    # JavaScript
    "js":               "javascript",
    "ts":               "javascript",
    "typescript":       "javascript",
    "react":            "javascript",
    "vue":              "javascript",
    "next":             "javascript",
    "frontend":         "javascript",

    # DevOps
    "docker":           "devops",
    "k8s":              "devops",
    "kubernetes":       "devops",
    "infra":            "devops",
    "infrastructure":   "devops",
    "ci":               "devops",
    "cd":               "devops",
    "cicd":             "devops",

    # Security
    "audit":            "security",
    "pentest":          "security",
    "vulnerability":    "security",

    # Data
    "analytics":        "data",
    "pandas":           "data",
    "sql":              "data",
    "dashboard":        "data",
    "report":           "data",
    "notebook":         "data",

    # ML
    "ai":               "ml",
    "model":            "ml",
    "yolo":             "ml",
    "training":         "ml",
    "nlp":              "ml",
    "cv":               "ml",
    "computer vision":  "ml",

    # Marketing
    "campaign":         "marketing",
    "brand":            "marketing",
    "ads":              "marketing",
    "seo":              "marketing",
    "gtm":              "marketing",
    "go to market":     "marketing",

    # Sales
    "proposal":         "sales",
    "crm":              "sales",
    "pipeline":         "sales",
    "deal":             "sales",

    # Finance
    "financial":        "finance",
    "budget":           "finance",
    "forecast":         "finance",
    "p&l":              "finance",
    "revenue":          "finance",
    "fy25":             "finance",
    "fy2025":           "finance",

    # HR
    "human resources":  "hr",
    "recruitment":      "hr",
    "talent":           "hr",
    "onboarding":       "hr",
    "payroll":          "hr",

    # Support
    "customer":         "support",
    "helpdesk":         "support",
    "ticket":           "support",
    "sla":              "support",

    # Accounting
    "ledger":           "accounting",
    "invoice":          "accounting",
    "tax":              "accounting",
    "reconciliation":   "accounting",
    "bookkeeping":      "accounting",

    # IT Management
    "it":               "itmanagement",
    "itsm":             "itmanagement",
    "procurement":      "itmanagement",

    # Content
    "blog":             "content",
    "article":          "content",
    "copy":             "content",
    "newsletter":       "content",
    "substack":         "content",
    "linkedin":         "content",
    "copywriting":      "content",

    # Doc
    "docs":             "doc",
    "readme":           "doc",
    "manual":           "doc",
    "guide":            "doc",
    "training":         "doc",
}

# ══════════════════════════════════════════════════════════════
# ZERO CONDITION MAP
# Per-dept "done when" criteria for analyze_node + product_node.
# Keeps project_detector.py and product_node.py in sync.
# ══════════════════════════════════════════════════════════════

DEPT_ZERO_CONDITION: Dict[str, str] = {
    "flutter":      "ZERO flutter analyze errors",
    "python":       "All checks pass with zero critical errors",
    "javascript":   "All checks pass with zero critical errors",
    "devops":       "All checks pass with zero critical errors",
    "security":     "All checks pass with zero critical errors",
    "data":         "All checks pass with zero critical errors",
    "ml":           "All checks pass with zero critical errors",
    "marketing":    "Structured content complete",
    "sales":        "Structured content complete",
    "finance":      "Structured content complete",
    "hr":           "Structured content complete",
    "support":      "Structured content complete",
    "accounting":   "Structured content complete",
    "itmanagement": "Structured content complete",
    "network":      "Structured content complete",
    "infraops":     "Structured content complete",
    "content":      "Structured content complete",
    "doc":          "Structured content complete",
    "generic":      "All checks pass with zero critical errors",
}

# ══════════════════════════════════════════════════════════════
# HELPER FUNCTIONS
# ══════════════════════════════════════════════════════════════

def get_session_pipeline(dept: str) -> List[str]:
    """Return session pipeline (planning) for dept."""
    key = resolve_dept(dept)
    return SESSION_PIPELINE_MAP.get(key, SESSION_PIPELINE_MAP["generic"])

def get_pipeline(dept: str) -> List[str]:
    """Return per-task pipeline for dept (legacy name)."""
    key = resolve_dept(dept)
    return TASK_PIPELINE_MAP.get(key, TASK_PIPELINE_MAP["generic"])

def get_model(dept: str) -> str:
    """Return model name for dept. Falls back to qwen3:8b."""
    key = resolve_dept(dept)
    return DEPT_MODEL_MAP.get(key, "qwen3:8b")

def get_zero_condition(dept: str) -> str:
    """Return done-criteria string for dept."""
    key = resolve_dept(dept)
    return DEPT_ZERO_CONDITION.get(key, "All checks pass with zero critical errors")

def get_complexity(dept: str) -> int:
    """Return default token budget for dept."""
    key = resolve_dept(dept)
    return DEPT_COMPLEXITY_MAP.get(key, 2000)

def get_display(dept: str) -> Optional[DeptDisplay]:
    """Return DeptDisplay (icon, label, group) for dept."""
    key = resolve_dept(dept)
    return DEPT_DISPLAY_MAP.get(key)

def resolve_dept(dept: str) -> str:
    """
    Resolve dept string to canonical key.
    Checks aliases first, then direct key lookup.
    Returns 'generic' if no match found.
    """
    if not dept:
        return "generic"
    key = dept.lower().strip()
    if key in TASK_PIPELINE_MAP:
        return key
    if key in DEPT_ALIASES:
        return DEPT_ALIASES[key]
    # Partial match on aliases
    for alias, canonical in DEPT_ALIASES.items():
        if key in alias or alias in key:
            return canonical
    return "generic"

def list_depts(group: Optional[str] = None) -> List[str]:
    """
    Return dept keys, optionally filtered by group.
    Groups: ENGINEERING | BUSINESS | CONTENT | ADVANCED
    """
    if group:
        return [
            k for k, d in DEPT_DISPLAY_MAP.items()
            if d.group.upper() == group.upper()
        ]
    return list(TASK_PIPELINE_MAP.keys())

def is_code_dept(dept: str) -> bool:
    """True if dept produces code output (not document/text)."""
    key = resolve_dept(dept)
    return key in {
        "flutter", "python", "javascript",
        "devops", "security", "data", "ml",
    }

def is_content_dept(dept: str) -> bool:
    """True if dept produces document/text output."""
    return not is_code_dept(dept)
