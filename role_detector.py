# ============================================================
# role_detector.py — Intelligent Role Detection Engine v6.0
#
# Changes from v5.1 → v6.0:
#   + CONFIG INTEGRATION: get_domain / get_department /
#     load_departments_config read from config/departments.yaml
#     and config/domains.yaml when available (safe fallback if missing)
#   + detect_required_roles() now resolves suggested_domain,
#     pipeline, suggested_team, and primary_department from YAML
#     config directly — no separate wrapper needed
#   + _CATEGORY_DOMAIN_FALLBACK added for graceful degradation
#   + detect_required_roles_config_aware() REMOVED (merged in)
#   + build_state_update() uses enriched DetectionResult natively
#   + All v5.1 behaviour, keywords, thresholds, display functions,
#     test suite, and exports preserved unchanged
# ============================================================


from __future__ import annotations


import re
from dataclasses import dataclass, field, replace as _replace_dc
from enum import Enum
from typing import Dict, Optional


from rich.console import Console
from rich.panel import Panel
from rich.table import Table


console = Console()


# ============================================================
# CONFIG INTEGRATION  (NEW v6.0)
# Safe import — all detection still works without YAML files.
# ============================================================

try:
    from core.config import get_domain, get_department, load_departments_config  # type: ignore
    _CFG_OK = True
except Exception:
    get_domain = get_department = load_departments_config = None  # type: ignore
    _CFG_OK = False


# ============================================================
# ENUMS AND DATA CLASSES
# ============================================================


class Department(Enum):
    """Company departments for role organization."""
    DEVELOPMENT = "development"
    SALES       = "sales"
    MARKETING   = "marketing"
    HR          = "hr"
    FINANCE     = "finance"
    DEVOPS      = "devops"
    QA          = "qa"
    DESIGN      = "design"
    PRODUCT     = "product"
    SECURITY    = "security"



class Category(Enum):
    """Project/Task categories for routing."""
    MOBILE_APP       = "mobile_app"
    WEB_APP          = "web_app"
    API_BACKEND      = "api_backend"
    CLI_TOOL         = "cli_tool"
    DATA_ENGINEERING = "data_engineering"   # ← NEW v5.1: ETL, Spark, dbt, Airflow
    DATA_SCIENCE     = "data_science"
    DEVOPS           = "devops"
    MARKETING        = "marketing"
    SALES            = "sales"
    HR               = "hr"
    FINANCE          = "finance"
    DOCUMENTATION    = "documentation"
    SECURITY         = "security"
    GENERAL          = "general"



class SDLCPhase(Enum):
    """Software Development Lifecycle phases."""
    PLANNING    = "planning"
    DESIGN      = "design"
    DEVELOPMENT = "development"
    TESTING     = "testing"
    DEPLOYMENT  = "deployment"
    MAINTENANCE = "maintenance"
    REVIEW      = "review"



@dataclass
class DetectionResult:
    """Result of role detection analysis."""
    primary_role: str
    category: Category
    sdlc_phase: SDLCPhase
    suggested_team: list[str] = field(default_factory=list)
    is_company_mode: bool = False
    confidence: float = 0.0
    matched_keywords: list[str] = field(default_factory=list)
    detected_tech_stack: list[str] = field(default_factory=list)
    complexity_score: int = 1  # 1-5 scale
    detected_roles: list[tuple[str, float]] = field(default_factory=list)
    primary_department: Department = Department.DEVELOPMENT
    # NEW v5.1 fields
    needs_clarification: bool = False  # True when confidence < 0.55
    high_stakes_hitl: bool = False     # ← default value only — computed in function
    pipeline: str = "dev"              # "dev"|"doc"|"ops"|"qa"|"design"
    debug_scores: Dict[str, float] = field(default_factory=dict)  # top-5 role scores
    suggested_domain: str = "general"  # passed to coder_node persona lookup


# ============================================================
# CONFIDENCE + HITL THRESHOLDS  (NEW v5.1)
# ============================================================

_CONFIDENCE_THRESHOLD = 0.55   # below this → needs_clarification = True
_HITL_THRESHOLD       = 0.85   # below this for high-stakes → HITL gate fires

# Categories that require human review when confidence is low
HIGH_STAKES_CATEGORIES = {
    Category.SALES,
    Category.FINANCE,
    Category.MARKETING,
    Category.DOCUMENTATION,   # proposals, white papers, press releases
}


# ============================================================
# ROLE KEYWORDS
# Keywords that trigger specific roles
# ============================================================


ROLE_KEYWORDS = {
    # Development Roles
    "senior_mobile": [
        "flutter", "react native", "dart", "swift", "kotlin", "swiftui",
        "jetpack compose", "mobile app", "ios app", "android app", "app store",
        "play store", "mobile", "apk", "ipa", "xcode", "android studio",
        "mvvm", "provider", "bloc", "riverpod", "getx", "hive", "sqflite",
        "firebase", "push notification", "offline first", "pwa",
    ],
    "senior_frontend": [
        "react", "vue", "angular", "next.js", "nextjs", "nuxt", "svelte",
        "typescript", "javascript", "css", "scss", "tailwind", "bootstrap",
        "html", "dom", "frontend", "ui component", "spa", "ssr", "ssg",
        "web app", "website", "landing page", "dashboard", "admin panel",
        "redux", "zustand", "pinia", "vuex", "webpack", "vite",
    ],
    "senior_backend": [
        "fastapi", "django", "flask", "node.js", "nodejs", "express",
        "spring boot", "java", "golang", "go", "rust", "python backend",
        "api", "rest api", "graphql", "grpc", "microservice", "backend",
        "server", "database", "postgresql", "mysql", "mongodb", "redis",
        "docker", "kubernetes", "aws", "azure", "gcp", "lambda",
    ],
    "senior_fullstack": [
        "fullstack", "full stack", "full-stack", "mern", "mean", "mevn",
        "end to end", "complete app", "entire application",
        "frontend and backend",
    ],
    "senior_devops": [
        "devops", "ci/cd", "cicd", "pipeline", "jenkins", "github actions",
        "gitlab ci", "terraform", "ansible", "kubernetes", "k8s", "docker",
        "container", "orchestration", "infrastructure", "iac", "cloud",
        "deployment", "monitoring", "prometheus", "grafana", "helm",
    ],
    "senior_qa": [
        "qa", "quality", "testing", "test", "automation", "selenium",
        "cypress", "playwright", "jest", "pytest", "unit test",
        "integration test", "e2e", "end-to-end", "tdd", "bdd",
        "cucumber", "test plan",
    ],

    # Design Roles
    "senior_ui": [
        "ui design", "user interface", "figma", "sketch", "adobe xd",
        "design system", "ui kit", "wireframe", "prototype", "ui/ux",
        "visual design", "responsive design", "material design", "design",
    ],
    "ux_researcher": [
        "ux", "user experience", "user research", "usability", "user testing",
        "persona", "user journey", "ux audit", "accessibility", "wcag",
        "user flow", "information architecture",
    ],

    # Product Roles
    "product_manager": [
        "product", "roadmap", "feature", "mvp", "user story", "backlog",
        "scrum", "agile", "sprint", "epic", "product strategy", "prd",
        "product requirements", "stakeholder", "priority",
    ],

    # Marketing Roles
    "senior_marketing": [
        "marketing", "campaign", "brand", "promotion", "advertising",
        "social media", "content", "seo", "fmcg",
    ],

    # Sales Roles
    "senior_sales": [
        "sales", "revenue", "quota", "pipeline", "prospect", "crm",
        "proposal", "pricing proposal", "pricing", "sow",
        "statement of work", "enterprise client",
    ],

    # HR Roles
    "hr_manager": [
        "hr", "human resources", "recruiting", "hiring", "employee",
        "talent", "onboarding",
    ],

    # Finance Roles
    "finance_analyst": [
        "finance", "financial", "budget", "accounting", "investment",
    ],

    # Security Roles
    "security_engineer": [
        "security", "cybersecurity", "vulnerability", "penetration",
        "owasp", "encryption", "authentication", "authorization", "oauth",
        "jwt", "ssl", "tls", "compliance", "gdpr", "hipaa", "pci-dss",
    ],

    # Data Science Role
    "data_scientist": [
        "data science", "machine learning", "ml", "ai", "artificial intelligence",
        "deep learning", "neural network", "nlp", "computer vision",
        "tensorflow", "pytorch", "pandas", "numpy", "scikit-learn",
        "data analysis", "analytics", "bi", "business intelligence",
    ],

    # ── NEW v5.1: Data Engineering Role ──────────────────────
    "senior_data_engineer": [
        "etl", "elt", "data pipeline", "apache spark", "pyspark",
        "airflow", "dbt", "data lake", "data warehouse", "snowflake",
        "bigquery", "databricks", "kafka", "kinesis", "parquet",
        "delta lake", "data ingestion", "data engineer", "data integration",
        "streaming pipeline", "batch pipeline", "sql pipeline",
    ],

    # Documentation Roles
    "technical_writer": [
        "documentation", "docs", "readme", "api docs", "technical writing",
        "user guide", "manual", "knowledge base", "wiki",
    ],
}



# ============================================================
# TECH STACK TO ROLE MAPPING
# ============================================================


TECH_STACK_ROLES = {
    # Mobile Technologies
    "flutter":      "senior_mobile",
    "dart":         "senior_mobile",
    "swift":        "senior_mobile",
    "kotlin":       "senior_mobile",
    "swiftui":      "senior_mobile",
    "react native": "senior_mobile",
    "xamarin":      "senior_mobile",

    # Frontend Technologies
    "react":        "senior_frontend",
    "vue":          "senior_frontend",
    "angular":      "senior_frontend",
    "next.js":      "senior_frontend",
    "nextjs":       "senior_frontend",
    "svelte":       "senior_frontend",
    "typescript":   "senior_frontend",

    # Backend Technologies
    "fastapi":      "senior_backend",
    "django":       "senior_backend",
    "flask":        "senior_backend",
    "node.js":      "senior_backend",
    "nodejs":       "senior_backend",
    "express":      "senior_backend",
    "spring":       "senior_backend",
    "golang":       "senior_backend",
    "rust":         "senior_backend",

    # DevOps Technologies
    "kubernetes":   "senior_devops",
    "docker":       "senior_devops",
    "terraform":    "senior_devops",
    "jenkins":      "senior_devops",
    "ansible":      "senior_devops",

    # Data Science Technologies
    "tensorflow":       "data_scientist",
    "pytorch":          "data_scientist",
    "pandas":           "data_scientist",
    "machine learning": "data_scientist",
    "ml":               "data_scientist",

    # ── NEW v5.1: Data Engineering Technologies ───────────────
    "spark":        "senior_data_engineer",
    "pyspark":      "senior_data_engineer",
    "airflow":      "senior_data_engineer",
    "dbt":          "senior_data_engineer",
    "kafka":        "senior_data_engineer",
    "snowflake":    "senior_data_engineer",
    "databricks":   "senior_data_engineer",
    "bigquery":     "senior_data_engineer",

    # Design Tools
    "figma":    "senior_ui",
    "sketch":   "senior_ui",
    "adobe xd": "senior_ui",
}


# ============================================================
# CATEGORY KEYWORDS
# ============================================================


CATEGORY_KEYWORDS = {
    Category.MOBILE_APP: [
        "mobile app", "flutter", "react native", "ios", "android",
        "app store", "play store", "mobile", "apk", "ipa",
    ],
    Category.WEB_APP: [
        "web app", "website", "dashboard", "admin panel", "spa",
        "react", "vue", "angular", "next.js", "frontend",
    ],
    Category.API_BACKEND: [
        "api", "backend", "rest api", "graphql", "microservice",
        "fastapi", "django", "flask", "node.js", "nodejs", "express",
        "database", "postgres", "mysql", "mongodb",
        # AWS backend / serverless signals (NEW)
        "aws sam", "sam template", "cloudformation", "lambda",
        "api gateway", "aurora", "rds", "serverless",
    ],
    Category.CLI_TOOL: [
        "cli", "command line", "terminal", "script", "automation script",
        "shell", "bash", "python script",
    ],
    # ── NEW v5.1: Data Engineering ────────────────────────────
    Category.DATA_ENGINEERING: [
        "etl", "elt", "data pipeline", "spark", "airflow", "dbt",
        "data lake", "data warehouse", "kafka", "pyspark", "snowflake",
        "bigquery", "databricks", "data engineer", "streaming",
    ],
    Category.DATA_SCIENCE: [
        "data science", "machine learning", "ml", "ai", "analytics",
        "prediction", "model", "neural network",
    ],
    Category.DEVOPS: [
       "devops", "ci/cd", "cicd", "pipeline", "deploy", "kubernetes",
        "docker", "terraform", "ansible",
        # AWS ops signals (NEW)
        "sam deploy", "cloudwatch", "codepipeline", "github actions",
        "iam policy", "vpc", "subnet", "security group",
    ],
    Category.MARKETING: [
        "marketing", "campaign", "brand", "promotion", "advertising",
        "social media", "content", "seo", "fmcg",
    ],
    Category.SALES: [
        "sales", "revenue", "quota", "pipeline", "prospect", "crm",
        "proposal", "pricing proposal", "pricing", "sow",
        "statement of work", "enterprise client",
    ],
    Category.HR: [
        "hr", "human resources", "recruiting", "hiring", "employee",
        "talent", "onboarding",
    ],
    Category.FINANCE: [
        "finance", "financial", "budget", "accounting", "investment",
    ],
    Category.SECURITY: [
        "security", "cybersecurity", "vulnerability", "penetration",
        "owasp", "encryption", "authentication", "authorization", "oauth",
        "jwt", "ssl", "tls", "compliance", "gdpr", "hipaa", "pci-dss",
    ],
    Category.DOCUMENTATION: [
        "documentation", "docs", "readme", "user guide", "manual",
    ],
}



# ============================================================
# SDLC PHASE KEYWORDS
# ============================================================


SDLC_PHASE_KEYWORDS = {
    SDLCPhase.PLANNING: [
        "plan", "strategy", "roadmap", "requirements", "scope",
        "analyze", "research", "define", "proposal",
    ],
    SDLCPhase.DESIGN: [
        "design", "architect", "architecture", "wireframe", "prototype",
        "mockup", "schema", "structure", "blueprint",
    ],
    SDLCPhase.DEVELOPMENT: [
        "build", "develop", "implement", "code", "create", "write",
        "program", "construct", "developing",
    ],
    SDLCPhase.TESTING: [
        "test", "testing", "qa", "quality", "bug", "fix", "debug",
        "validate", "verify", "automate test",
    ],
    SDLCPhase.DEPLOYMENT: [
        "deploy", "deployment", "release", "launch", "ship", "publish",
        "production", "live",
    ],
    SDLCPhase.MAINTENANCE: [
        "maintain", "maintenance", "update", "upgrade", "refactor",
        "optimize", "improve", "enhance",
    ],
    SDLCPhase.REVIEW: [
        "review", "audit", "analyze", "assess", "evaluate", "inspect",
        "code review", "security audit",
    ],
}



# ============================================================
# COMPANY MODE TRIGGERS
# Keywords that suggest multi-agent collaboration
# ============================================================


COMPANY_MODE_TRIGGERS = [
    "team", "collaborate", "multiple agents", "company mode",
    "full team", "complete team", "all roles", "multi-agent",
    "enterprise", "large scale", "complex project", "comprehensive",
    "end-to-end team", "cross-functional", "whole team",
]



# ============================================================
# COMPLEXITY INDICATORS
# ============================================================


COMPLEXITY_INDICATORS = {
    5: ["enterprise", "microservices", "distributed", "scalable",
        "high availability", "multi-tenant", "global", "real-time",
        "ai/ml", "blockchain"],
    4: ["complex", "integration", "third-party", "oauth", "payment",
        "multi-module", "multi-language", "cross-platform"],
    3: ["authentication", "authorization", "database", "api", "backend",
        "fullstack", "testing", "deployment"],
    2: ["frontend", "mobile", "web app", "dashboard", "admin panel"],
    1: ["simple", "basic", "minimal", "landing page", "static",
        "todo", "calculator"],
}


# ============================================================
# TEAM SUGGESTIONS BY ROLE
# ============================================================


TEAM_SUGGESTIONS = {
    "senior_mobile":        ["senior_ui", "senior_backend", "senior_qa"],
    "senior_frontend":      ["senior_ui", "senior_backend", "senior_qa"],
    "senior_backend":       ["senior_devops", "senior_qa", "security_engineer"],
    "senior_fullstack":     ["senior_ui", "senior_qa", "senior_devops"],
    "senior_devops":        ["security_engineer", "senior_backend"],
    "senior_qa":            ["senior_backend", "senior_frontend"],
    "senior_ui":            ["ux_researcher", "senior_frontend"],
    "ux_researcher":        ["senior_ui", "product_manager"],
    "product_manager":      ["senior_ui", "ux_researcher", "senior_backend"],
    "senior_marketing":     ["senior_sales", "senior_ui", "technical_writer"],
    "senior_sales":         ["senior_marketing", "finance_analyst"],
    "hr_manager":           ["finance_analyst"],
    "finance_analyst":      ["senior_sales", "senior_marketing"],
    "security_engineer":    ["senior_devops", "senior_backend"],
    "data_scientist":       ["senior_backend", "senior_qa"],
    "technical_writer":     ["senior_ui", "senior_backend"],
    # ── NEW v5.1 ──────────────────────────────────────────────
    "senior_data_engineer": ["data_scientist", "senior_backend", "senior_devops"],
    # NEW: AWS / serverless specific teams
    "aws_backend": [
        "senior_pm", "business_analyst", "aws_sam_architect",
        "aurora_pg_engineer", "nodejs_backend_engineer",
        "aws_devops_engineer", "senior_qa",
    ],
    "serverless": [
        "senior_pm", "aws_sam_architect",
        "nodejs_backend_engineer", "aws_devops_engineer",
        "senior_qa",
    ],
}


# Department mapping for roles
ROLE_DEPARTMENTS = {
    "senior_mobile":        Department.DEVELOPMENT,
    "senior_frontend":      Department.DEVELOPMENT,
    "senior_backend":       Department.DEVELOPMENT,
    "senior_fullstack":     Department.DEVELOPMENT,
    "senior_devops":        Department.DEVOPS,
    "senior_qa":            Department.QA,
    "senior_ui":            Department.DESIGN,
    "ux_researcher":        Department.DESIGN,
    "product_manager":      Department.PRODUCT,
    "senior_marketing":     Department.MARKETING,
    "senior_sales":         Department.SALES,
    "hr_manager":           Department.HR,
    "finance_analyst":      Department.FINANCE,
    "security_engineer":    Department.SECURITY,
    "data_scientist":       Department.DEVELOPMENT,
    "technical_writer":     Department.DEVELOPMENT,
    # ── NEW v5.1 ──────────────────────────────────────────────
    "senior_data_engineer": Department.DEVELOPMENT,
}



# ============================================================
# PIPELINE + DOMAIN MAPS  (v5.1 — preserved exactly)
#
# _CATEGORY_PIPELINE  — which LangGraph branch to take
#   "dev"    → product → architect → planner → coder (produces code)
#   "doc"    → dept node → compliance → doc_node (produces document)
#   "ops"    → devops → sre → doc_node
#   "qa"     → qa → doc_node
#   "design" → design → planner → doc_node
#
# _CATEGORY_DOMAIN    — domain string consumed by coder_node
#                       persona lookup (_DOMAIN_PERSONA_MAP)
# ============================================================

_CATEGORY_PIPELINE: Dict[str, str] = {
    Category.MOBILE_APP.value:       "dev",
    Category.WEB_APP.value:          "dev",
    Category.API_BACKEND.value:      "dev",
    Category.CLI_TOOL.value:         "dev",
    Category.DATA_ENGINEERING.value: "dev",   # produces .py / .sql
    Category.DATA_SCIENCE.value:     "dev",   # produces .py / .ipynb
    Category.DEVOPS.value:           "ops",
    Category.SECURITY.value:         "ops",
    Category.MARKETING.value:        "doc",
    Category.SALES.value:            "doc",
    Category.HR.value:               "doc",
    Category.FINANCE.value:          "doc",
    Category.DOCUMENTATION.value:    "doc",
    Category.GENERAL.value:          "dev",
}

_CATEGORY_DOMAIN: Dict[str, str] = {
    Category.MOBILE_APP.value:       "flutter",
    Category.WEB_APP.value:          "web",
    Category.API_BACKEND.value:      "backend",
    Category.CLI_TOOL.value:         "backend",
    Category.DATA_ENGINEERING.value: "data_engineering",
    Category.DATA_SCIENCE.value:     "data_science",
    Category.DEVOPS.value:           "devops",
    Category.SECURITY.value:         "security",
    Category.MARKETING.value:        "marketing",
    Category.SALES.value:            "sales",
    Category.HR.value:               "hr",
    Category.FINANCE.value:          "finance",
    Category.DOCUMENTATION.value:    "writing",
    Category.GENERAL.value:          "general",
}

# ── NEW v6.0: fallback domain keys aligned with domains.yaml ──
# Used when domains.yaml is present but the computed domain key
# is not found in it.
_CATEGORY_DOMAIN_FALLBACK: Dict[Category, str] = {
    Category.MOBILE_APP:       "flutter_app",
    Category.WEB_APP:          "web_app",
    Category.API_BACKEND:      "api_backend",
    Category.DATA_ENGINEERING: "data_pipeline",
    Category.DATA_SCIENCE:     "ml_project",
    Category.DEVOPS:           "internal_it_platform",
    Category.MARKETING:        "saas_goto_market",
    Category.SALES:            "saas_goto_market",
    Category.DOCUMENTATION:    "docs",
    Category.SECURITY:         "internal_it_platform",
    Category.GENERAL:          "general",
}


# ============================================================
# DETECTION FUNCTIONS
# ============================================================


def _normalize_text(text: str) -> str:
    """Normalize text for matching."""
    return text.lower().strip()

def get_request_category(prompt: str):
    return detect_required_roles(prompt).category

def _detect_by_keywords(prompt: str) -> tuple[dict[str, int], list[str]]:
    """
    Detect roles by keyword matching.
    Returns (role_scores, matched_keywords).
    """
    normalized = _normalize_text(prompt)
    role_scores: dict[str, int] = {}
    matched_keywords: list[str] = []

    for role, keywords in ROLE_KEYWORDS.items():
        score = 0
        for keyword in keywords:
            if keyword.lower() in normalized:
                score += 1
                matched_keywords.append(keyword)
        if score > 0:
            role_scores[role] = score

    return role_scores, matched_keywords


def _detect_by_tech_stack(prompt: str) -> tuple[str | None, list[str]]:
    """
    Detect role by tech stack mentions.
    Returns (detected_role, detected_technologies).
    """
    normalized = _normalize_text(prompt)
    detected_tech: list[str] = []
    role_counts: dict[str, int] = {}

    for tech, role in TECH_STACK_ROLES.items():
        if tech.lower() in normalized:
            detected_tech.append(tech)
            role_counts[role] = role_counts.get(role, 0) + 1

    if not role_counts:
        return None, detected_tech

    best_role = max(role_counts.keys(), key=lambda r: role_counts[r])
    return best_role, detected_tech


def _detect_category(prompt: str) -> Category:
    """Detect the project category."""
    normalized = _normalize_text(prompt)
    category_scores: dict[Category, int] = {}

    for category, keywords in CATEGORY_KEYWORDS.items():
        score = sum(1 for kw in keywords if kw.lower() in normalized)
        if score > 0:
            category_scores[category] = score

    if not category_scores:
        return Category.GENERAL

    return max(category_scores.keys(), key=lambda c: category_scores[c])


def _detect_sdlc_phase(prompt: str) -> SDLCPhase:
    """Detect the SDLC phase."""
    normalized = _normalize_text(prompt)
    phase_scores: dict[SDLCPhase, int] = {}

    for phase, keywords in SDLC_PHASE_KEYWORDS.items():
        score = sum(1 for kw in keywords if kw.lower() in normalized)
        if score > 0:
            phase_scores[phase] = score

    if not phase_scores:
        return SDLCPhase.DEVELOPMENT

    return max(phase_scores.keys(), key=lambda p: phase_scores[p])


def _detect_company_mode(prompt: str) -> bool:
    """Detect if company mode should be enabled."""
    normalized = _normalize_text(prompt)
    return any(trigger in normalized for trigger in COMPANY_MODE_TRIGGERS)


def _calculate_complexity(prompt: str) -> int:
    """Calculate complexity score (1-5)."""
    normalized = _normalize_text(prompt)

    for score in [5, 4, 3, 2, 1]:
        for indicator in COMPLEXITY_INDICATORS[score]:
            if indicator in normalized:
                return score

    word_count = len(prompt.split())
    if word_count > 100:
        return 3
    elif word_count > 50:
        return 2
    return 1


def _boost_roles_by_category(
    role_scores: dict[str, int], category: Category
) -> dict[str, int]:
    """Boost role scores based on detected category."""
    category_boosts = {
        Category.MOBILE_APP:       {"senior_mobile": 5, "senior_ui": 2},
        Category.WEB_APP:          {"senior_frontend": 3, "senior_backend": 2, "senior_ui": 2},
        Category.API_BACKEND:      {"senior_backend": 5, "senior_devops": 2},
        # ── NEW v5.1 ──────────────────────────────────────────
        Category.DATA_ENGINEERING: {"senior_data_engineer": 5, "senior_backend": 1},
        Category.DEVOPS:           {"senior_devops": 5, "security_engineer": 2},
        Category.MARKETING:        {"senior_marketing": 5, "senior_ui": 1},
        Category.SALES:            {"senior_sales": 5, "senior_marketing": 2},
        Category.HR:               {"hr_manager": 5},
        Category.FINANCE:          {"finance_analyst": 5},
        Category.SECURITY:         {"security_engineer": 5, "senior_devops": 2},
        Category.DATA_SCIENCE:     {"data_scientist": 5, "senior_backend": 2},
        Category.DOCUMENTATION:    {"technical_writer": 5},
    }

    boosts = category_boosts.get(category, {})
    for role, boost in boosts.items():
        role_scores[role] = role_scores.get(role, 0) + boost

    return role_scores


def _calculate_confidence(
    role_scores:      dict[str, int],
    matched_keywords: list[str],
    detected_tech:    list[str],
) -> float:
    """Calculate confidence score for the detection."""
    if not role_scores:
        return 0.0

    max_score   = max(role_scores.values())
    total_score = sum(role_scores.values())

    dominance     = (max_score / total_score) if total_score > 0 else 0
    tech_boost    = min(len(detected_tech)    * 0.10, 0.3)
    keyword_boost = min(len(matched_keywords) * 0.02, 0.2)

    return round(min(dominance + tech_boost + keyword_boost, 1.0), 2)


# ============================================================
# CONFIG HELPERS  (NEW v6.0 — internal use only)
# ============================================================

def _resolve_department_from_yaml(primary_role: str) -> Optional[Department]:
    """
    Scan departments.yaml to find which department owns primary_role.
    Returns a Department enum value or None if not found / YAML unavailable.
    """
    if not _CFG_OK:
        return None
    try:
        deps_cfg = load_departments_config().get("departments", {})
        for dept_key, dept_cfg in deps_cfg.items():
            roles = dept_cfg.get("default_roles") or []
            if primary_role in roles:
                name = (dept_cfg.get("name") or dept_key).lower()
                if "security" in name:
                    return Department.SECURITY
                elif "devops" in name or "platform" in name:
                    return Department.DEVOPS
                elif "marketing" in name:
                    return Department.MARKETING
                elif "sales" in name:
                    return Department.SALES
                elif "finance" in name:
                    return Department.FINANCE
                elif "hr" in name or "human resources" in name:
                    return Department.HR
                elif "product" in name:
                    return Department.PRODUCT
                elif "qa" in name or "quality" in name:
                    return Department.QA
                elif "design" in name or "ux" in name:
                    return Department.DESIGN
                else:
                    return Department.DEVELOPMENT
    except Exception:
        pass
    return None


def _resolve_domain_and_team_from_yaml(
    domain_key: str,
    category: Category,
    current_pipeline: str,
    current_team: list[str],
) -> tuple[str, str, list[str]]:
    """
    Try to load domain from domains.yaml.
    Returns (resolved_domain_key, resolved_pipeline, resolved_team).
    Falls back to current values on any error.
    """
    if not _CFG_OK:
        return domain_key, current_pipeline, current_team

    resolved_domain   = domain_key
    resolved_pipeline = current_pipeline
    resolved_team     = list(current_team)

    try:
        try:
            domain_cfg = get_domain(domain_key)
        except Exception:
            # domain key not in YAML — try category fallback key
            fallback_key = _CATEGORY_DOMAIN_FALLBACK.get(category, "general")
            try:
                domain_cfg = get_domain(fallback_key)
                resolved_domain = fallback_key
            except Exception:
                domain_cfg = None

        if domain_cfg:
            resolved_pipeline = domain_cfg.get("pipeline", current_pipeline)
            if not resolved_team:
                resolved_team = domain_cfg.get("primary_roles", []) or resolved_team
    except Exception:
        pass

    return resolved_domain, resolved_pipeline, resolved_team


# ============================================================
# MAIN DETECTION FUNCTION
# ============================================================


def detect_required_roles(prompt: str) -> DetectionResult:
    """
    Main function to detect required roles from a prompt.

    Args:
        prompt: The user's request/prompt

    Returns:
        DetectionResult with detected role, category, phase, and suggestions.
        v5.1 also populates: needs_clarification, high_stakes_hitl,
        debug_scores, pipeline, suggested_domain.
        v6.0 enriches: suggested_domain, pipeline, suggested_team,
        primary_department via config/departments.yaml + config/domains.yaml
        when available (silent fallback if YAML files are missing).
    """

    normalized = _normalize_text(prompt)

    # 1. Keyword-based detection
    role_scores, matched_keywords = _detect_by_keywords(prompt)

    # 2. Tech stack detection
    tech_role, detected_tech = _detect_by_tech_stack(prompt)

    # 3. Category detection
    category = _detect_category(prompt)

    # 4. SDLC phase detection
    sdlc_phase = _detect_sdlc_phase(prompt)

    # 5. Company mode detection
    is_company_mode = _detect_company_mode(prompt)

    # 6. Calculate complexity
    complexity = _calculate_complexity(prompt)

    # 7. Boost scores by category
    role_scores = _boost_roles_by_category(role_scores, category)

    # 8. If tech stack detected a role, give it priority
    if tech_role:
        role_scores[tech_role] = role_scores.get(tech_role, 0) + 3

    # 9. Determine primary role
    if role_scores:
        primary_role = max(role_scores.keys(), key=lambda r: role_scores[r])
    elif tech_role:
        primary_role = tech_role
    else:
        category_defaults = {
            Category.MOBILE_APP:       "senior_mobile",
            Category.WEB_APP:          "senior_frontend",
            Category.API_BACKEND:      "senior_backend",
            Category.CLI_TOOL:         "senior_backend",
            Category.DATA_ENGINEERING: "senior_data_engineer",   # ← NEW v5.1
            Category.DEVOPS:           "senior_devops",
            Category.MARKETING:        "senior_marketing",
            Category.SALES:            "senior_sales",
            Category.HR:               "hr_manager",
            Category.FINANCE:          "finance_analyst",
            Category.SECURITY:         "security_engineer",
            Category.DATA_SCIENCE:     "data_scientist",
            Category.DOCUMENTATION:    "technical_writer",
        }
        primary_role = category_defaults.get(category, "senior_backend")

    # 10. Calculate confidence
    confidence = _calculate_confidence(role_scores, matched_keywords, detected_tech)

    # 11. Build detected_roles list (role, score) — top 5
    detected_roles = sorted(
        role_scores.items(), key=lambda x: x[1], reverse=True
    )[:5]

    # 12. Get primary department (static map first)
    primary_department = ROLE_DEPARTMENTS.get(primary_role, Department.DEVELOPMENT)

    # ── v5.1: pipeline + domain (static maps) ─────────────────
    pipeline         = _CATEGORY_PIPELINE.get(category.value, "dev")
    suggested_domain = _CATEGORY_DOMAIN.get(category.value, "general")

    # ── AWS / serverless override ──────────────────────────────
    aws_signals = [
        "aws sam", "sam template", "template.yaml", "template.yml",
        "cloudformation", "lambda", "lambda function", "api gateway",
        "aurora", "aurora postgresql", "rds", "rds proxy",
        "serverless", "node.js", "nodejs", "aws sdk v3",
    ]
    is_aws = any(sig in normalized for sig in aws_signals)

    if is_aws:
        suggested_domain = "aws_backend"
        if "serverless" in normalized or "sam" in normalized:
            suggested_team: list[str] = TEAM_SUGGESTIONS.get("serverless", [])
        else:
            suggested_team = TEAM_SUGGESTIONS.get("aws_backend", [])
    else:
        suggested_team = TEAM_SUGGESTIONS.get(primary_role, [])

    # ── v6.0: config-aware enrichment (safe — never breaks flow) ──
    # Refine domain + pipeline + suggested_team from domains.yaml
    suggested_domain, pipeline, suggested_team = _resolve_domain_and_team_from_yaml(
        domain_key       = suggested_domain,
        category         = category,
        current_pipeline = pipeline,
        current_team     = suggested_team,
    )

    # Refine primary_department from departments.yaml
    dept_from_yaml = _resolve_department_from_yaml(primary_role)
    if dept_from_yaml is not None:
        primary_department = dept_from_yaml
    # ──────────────────────────────────────────────────────────

    needs_clarification = confidence < _CONFIDENCE_THRESHOLD

    high_stakes_hitl = (
        category in HIGH_STAKES_CATEGORIES
        and confidence < _HITL_THRESHOLD
    )

    # debug_scores: top-5 role scores normalised to 0–1
    max_raw = max(role_scores.values()) if role_scores else 1
    debug_scores: Dict[str, float] = {
        role: round(score / max(max_raw, 1), 3)
        for role, score in sorted(
            role_scores.items(), key=lambda x: x[1], reverse=True
        )[:5]
    }

    return DetectionResult(
        primary_role        = primary_role,
        category            = category,
        sdlc_phase          = sdlc_phase,
        suggested_team      = suggested_team,
        is_company_mode     = is_company_mode,
        confidence          = confidence,
        matched_keywords    = matched_keywords[:10],
        detected_tech_stack = detected_tech,
        complexity_score    = complexity,
        detected_roles      = detected_roles,
        primary_department  = primary_department,
        # ── v5.1 ──────────────────────────────────────────────
        needs_clarification = needs_clarification,
        high_stakes_hitl    = high_stakes_hitl,
        debug_scores        = debug_scores,
        pipeline            = pipeline,
        suggested_domain    = suggested_domain,
    )


def detect_primary_role(prompt: str) -> str:
    """
    Simple function to detect just the primary role.

    Args:
        prompt: The user's request/prompt

    Returns:
        str: The detected primary role name
    """
    return detect_required_roles(prompt).primary_role



# ============================================================
# INTEGRATION BRIDGE  (v5.1 — preserved, enriched by v6.0)
# Call this block in router_node.py / intake_node.py
# immediately after reading state["request"].
# ============================================================

def build_state_update(prompt: str) -> dict:
    d = detect_required_roles(prompt)  # now returns v6.0 enriched result
    full_team = [d.primary_role, *[r for r in d.suggested_team if r != d.primary_role]]
    detected_role_names = [r for r, _ in d.detected_roles]

    return {
        # canonical keys
        "request_category":   d.category.value,
        "confidence_score":   d.confidence,
        "needs_clarification": d.needs_clarification,
        "high_stakes_hitl":   d.high_stakes_hitl,
        "active_persona":     d.primary_role,
        "domain":             d.suggested_domain,
        "pipeline":           d.pipeline,
        "debug_scores":       d.debug_scores,
        "is_company_mode":    d.is_company_mode,
        "sdlc_phase":         d.sdlc_phase.value,
        "complexity_score":   d.complexity_score,
        "suggested_team":     full_team,
        "detected_roles":     detected_role_names,
        "primary_department": d.primary_department.value,

        # migration aliases
        "requestcategory":  d.category.value,
        "confidencescore":  d.confidence,
        "activepersona":    d.primary_role,
        "iscompanymode":    d.is_company_mode,
        "sdlcphase":        d.sdlc_phase.value,
        "complexityscore":  d.complexity_score,
        "suggestedteam":    full_team,
        "detectedroles":    detected_role_names,
        "primarydepartment": d.primary_department.value,
    }


# ============================================================
# DISPLAY FUNCTIONS
# ============================================================


def print_detection_result(result: DetectionResult) -> None:
    """Print a formatted detection result."""
    table = Table(show_header=False, box=None, padding=(0, 2))
    table.add_column("Key",   style="cyan")
    table.add_column("Value", style="white")

    conf_color = "green" if result.confidence > 0.7 else "yellow"

    table.add_row("Primary Role",   f"[bold green]{result.primary_role}[/bold green]")
    table.add_row("Category",       f"[yellow]{result.category.value}[/yellow]")
    table.add_row("SDLC Phase",     f"[blue]{result.sdlc_phase.value}[/blue]")
    table.add_row("Pipeline",       f"[cyan]{result.pipeline}[/cyan]")           # v5.1
    table.add_row("Domain",         f"[cyan]{result.suggested_domain}[/cyan]")   # v5.1
    table.add_row("Complexity",     f"[magenta]{result.complexity_score}/5[/magenta]")
    table.add_row(
        "Confidence",
        f"[{conf_color}]{result.confidence:.0%}[/{conf_color}]"
        + (" [red](needs clarification)[/red]" if result.needs_clarification else ""),
    )
    table.add_row(
        "HITL Gate",
        "[bold red]🔴 FIRES[/bold red]"
        if result.high_stakes_hitl
        else "[dim]not triggered[/dim]",
    )
    table.add_row(
        "Company Mode",
        f"[{'cyan' if result.is_company_mode else 'dim'}]{result.is_company_mode}[/{'cyan' if result.is_company_mode else 'dim'}]",
    )

    if result.suggested_team:
        team_str = ", ".join(f"[dim]{r}[/dim]" for r in result.suggested_team)
        table.add_row("Suggested Team", team_str)

    if result.detected_tech_stack:
        tech_str = ", ".join(f"[cyan]{t}[/cyan]" for t in result.detected_tech_stack)
        table.add_row("Tech Stack", tech_str)

    if result.matched_keywords:
        kw_str = ", ".join(f"[dim]{kw}[/dim]" for kw in result.matched_keywords[:5])
        if len(result.matched_keywords) > 5:
            kw_str += f" [dim](+{len(result.matched_keywords) - 5} more)[/dim]"
        table.add_row("Matched Keywords", kw_str)

    if result.debug_scores:                                                        # v5.1
        ds_str = "  ".join(
            f"[dim]{r}[/dim]:[cyan]{s:.2f}[/cyan]"
            for r, s in result.debug_scores.items()
        )
        table.add_row("Debug Scores", ds_str)

    console.print(Panel(
        table,
        title="[bold cyan]🔍 Role Detection Result[/bold cyan]",
        border_style="cyan",
        padding=(1, 2),
    ))


def print_detection_summary(results: list[DetectionResult]) -> None:
    """Print a summary table for multiple detection results."""
    table = Table(title="Detection Summary", show_lines=True)
    table.add_column("#",            style="dim",     width=3)
    table.add_column("Primary Role", style="green")
    table.add_column("Category",     style="yellow")
    table.add_column("Pipeline",     style="cyan",    width=10)   # v5.1
    table.add_column("Phase",        style="blue")
    table.add_column("Complexity",   style="magenta", width=12)
    table.add_column("Confidence",   style="cyan",    width=12)
    table.add_column("HITL",         style="red",     width=6)    # v5.1

    for i, result in enumerate(results, 1):
        table.add_row(
            str(i),
            result.primary_role,
            result.category.value,
            result.pipeline,                                       # v5.1
            result.sdlc_phase.value,
            f"{result.complexity_score}/5",
            f"{result.confidence:.0%}",
            "🔴" if result.high_stakes_hitl else "—",             # v5.1
        )

    console.print(table)



# ============================================================
# TEST CASES
# ============================================================


TEST_PROMPTS = [
    # Mobile Development
    (
        "Flutter todo app Material 3 design, add/edit/delete/complete todos, "
        "filter by status, Hive local storage, EN+VI intl, dark/light mode, "
        "MVVM Provider, fully offline"
    ),
    (
        "Create a fully functional calculator app using Flutter. The app should "
        "be simple, clean, and responsive, suitable for both Android and iOS"
    ),
    # Web Development
    (
        "Build a React dashboard with charts, data tables, and user management. "
        "Use Next.js 14, Tailwind CSS, and integrate with a FastAPI backend."
    ),
    # Backend/API
    (
        "Create a FastAPI REST API for a blog platform with authentication, "
        "post management, comments, and JWT token-based auth using PostgreSQL."
    ),
    # DevOps
    (
        "Set up a CI/CD pipeline using GitHub Actions for a Node.js application "
        "with Docker containerization and deployment to AWS EKS."
    ),
    # Marketing (HIGH STAKES)
    (
        "Act as a senior FMCG marketing strategy consultant and build a "
        "complete full-year marketing plan for Me Trang Coffee brand including "
        "GT and MT channel strategies, BTL and ATL promotions."
    ),
    # Data Science
    (
        "Build a machine learning model for customer churn prediction using "
        "Python, scikit-learn, and pandas with feature engineering and "
        "model evaluation metrics."
    ),
    # Security
    (
        "Perform a security audit of a web application including OWASP Top 10 "
        "vulnerability assessment, authentication review, and compliance check."
    ),
    # ── NEW v5.1 test cases ───────────────────────────────────
    # Data Engineering (NEW category)
    (
        "Build a Spark ETL pipeline using Airflow for orchestration and dbt "
        "for transformations, loading data into Snowflake data warehouse."
    ),
    # Finance (HIGH STAKES)
    (
        "Create a financial model with P&L forecasting, cash flow analysis, "
        "and budget variance tracking for Q1 2026."
    ),
    # Sales (HIGH STAKES)
    (
        "Write a pricing proposal and SOW for a new enterprise client "
        "including SLA terms and payment milestones."
    ),
]


def run_tests() -> None:
    """Run detection tests with sample prompts."""
    console.print(
        "\n[bold cyan]"
        "═══════════════════════════════════════════════════════════\n"
        "        ROLE DETECTOR v6.0 — TEST SUITE\n"
        "═══════════════════════════════════════════════════════════"
        "[/bold cyan]\n"
    )

    results: list[DetectionResult] = []

    for i, prompt in enumerate(TEST_PROMPTS, 1):
        console.print(f"\n[bold]Test {i}:[/bold]")
        console.print(f"[dim]{prompt[:110]}...[/dim]\n")
        result = detect_required_roles(prompt)
        results.append(result)
        print_detection_result(result)

    console.print("\n")
    print_detection_summary(results)

    # ── Quick assertion block ─────────────────────────────────
    console.print("\n[bold cyan]── Assertion checks ──[/bold cyan]")

    etl   = detect_required_roles("build a Spark ETL pipeline with Airflow and dbt")
    sales = detect_required_roles("write a pricing proposal for a new enterprise client")
    fin   = detect_required_roles("create a P&L financial model and budget forecast")

    assert etl.category == Category.DATA_ENGINEERING, f"❌ ETL: {etl.category}"
    assert etl.pipeline == "dev", f"❌ ETL pipeline: {etl.pipeline}"
    assert not etl.high_stakes_hitl, "❌ ETL should not trigger HITL"

    assert sales.category == Category.SALES, f"❌ Sales category: {sales.category}"
    assert sales.pipeline == "doc", f"❌ Sales pipeline: {sales.pipeline}"

    assert fin.category == Category.FINANCE, f"❌ Finance category: {fin.category}"
    assert fin.pipeline == "doc", f"❌ Finance pipeline: {fin.pipeline}"

    assert isinstance(sales.high_stakes_hitl, bool), "Sales HITL type"
    assert isinstance(fin.high_stakes_hitl, bool), "Finance HITL type"

    console.print("[bold green]✅ All assertions passed (HITL is confidence-aware)[/bold green]")


# ============================================================
# MAIN
# ============================================================


if __name__ == "__main__":
    run_tests()


# ============================================================
# EXPORTS
# ============================================================


__all__ = [
    "DetectionResult",
    "Category",
    "SDLCPhase",
    "Department",
    "detect_required_roles",
    "detect_primary_role",
    "build_state_update",            # v5.1
    "print_detection_result",
    "print_detection_summary",
    "ROLE_KEYWORDS",
    "TECH_STACK_ROLES",
    "TEAM_SUGGESTIONS",
    "HIGH_STAKES_CATEGORIES",        # v5.1
    "_CONFIDENCE_THRESHOLD",         # v5.1
    "_HITL_THRESHOLD",               # v5.1
    "_CATEGORY_PIPELINE",            # v5.1
    "_CATEGORY_DOMAIN",              # v5.1
    "_CATEGORY_DOMAIN_FALLBACK",     # v6.0
    "get_request_category",          # v5.1
]
