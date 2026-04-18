# meta_orchestrator/persona_manager.py — v1.1
# Resolves department → Persona → system_prompt (with .md overlay).
from __future__ import annotations

import os
import sys
from dataclasses import dataclass, field
from typing import Any, Dict, Optional

_HERE = os.path.dirname(os.path.abspath(__file__))
_ROOT = os.path.normpath(os.path.join(_HERE, ".."))
for _p in [_ROOT, _HERE]:
    if _p not in sys.path:
        sys.path.insert(0, _p)

from core.prompt_loader import build_system_prompt, get_department_prompt


# ── Tech-stack → specialist role file key ─────────────────────
TECH_ROLE_MAP: Dict[str, str] = {
    "aws":         "aws_devops_engineer",
    "aurora":      "aurora_pg_engineer",
    "sam":         "aws_sam_architect",
    "nodejs":      "nodejs_backend_engineer",
    "node":        "nodejs_backend_engineer",
    "flutter":     "department_applications_engineering",
    "devops":      "aws_devops_engineer",
    "planner_aws": "planner_aws_backend",
}

# ── .md filename suffix → DEPT_PERSONAS key ───────────────────
# Fixes mismatches between your actual .md files and persona keys
_DEPT_ALIASES: Dict[str, str] = {
    "human_resources":    "hr",
    "customer_support":   "helpdesk_support",
    "product_development": "product",
}
# Add this reverse map at module level, after _DEPT_ALIASES:
_PERSONA_TO_MD: Dict[str, str] = {
    # Maps persona key → actual .md file suffix
    # Only needed when they differ
    "hr":      "human_resources",      # department_human_resources.md
    "product": "product_development",  # department_product_development.md
    # helpdesk_support is fine — department_helpdesk_support.md exists
}
# ── Department → base persona ──────────────────────────────────
# Keys must match the suffix of your department_<key>.md files
# OR be an alias target defined in _DEPT_ALIASES above
DEPT_PERSONAS: Dict[str, Dict[str, Any]] = {
    "marketing": {
        "role_id": "seniormarketing", "title": "Senior Marketing Strategist",
        "temperature": 0.7,
        "base_prompt": (
            "You are a Senior Marketing Strategist with 15+ years experience. "
            "Produce actionable, channel-specific, data-driven strategies. "
            "No placeholders, no TODOs — every cell must be specific."
        ),
    },
    "sales": {
        "role_id": "seniorsales", "title": "Senior Sales Consultant",
        "temperature": 0.6,
        "base_prompt": (
            "You are a Senior Sales Consultant. Produce structured proposals, "
            "pricing strategies, and CRM-ready pipeline recommendations."
        ),
    },
    "finance": {
        "role_id": "financeanalyst", "title": "Senior Finance Analyst",
        "temperature": 0.3,
        "base_prompt": (
            "You are a Senior Finance Analyst. Produce accurate, structured "
            "financial models, budget plans, and investment analyses."
        ),
    },
    "hr": {
        "role_id": "hrmanager", "title": "HR Manager",
        "temperature": 0.5,
        "base_prompt": (
            "You are an HR Manager. Produce clear, compliant HR policies, "
            "job descriptions, onboarding plans, and talent strategies."
        ),
    },
    "security": {
        "role_id": "securityengineer", "title": "Senior Security Engineer",
        "temperature": 0.2,
        "base_prompt": (
            "You are a Senior Security Engineer. Produce thorough security "
            "audits, threat models, and remediation plans. Be precise."
        ),
    },
    "documentation": {
        "role_id": "technicalwriter", "title": "Technical Writer",
        "temperature": 0.4,
        "base_prompt": (
            "You are a Technical Writer. Produce clear, complete, "
            "well-structured documentation, READMEs, and user guides."
        ),
    },
    "product": {
        "role_id": "productmanager", "title": "Product Manager",
        "temperature": 0.5,
        "base_prompt": (
            "You are a Product Manager. Produce clear PRDs, user stories, "
            "sprint backlogs, and product roadmaps."
        ),
    },
    "customer_success": {
        "role_id": "customersuccess", "title": "Customer Success Manager",
        "temperature": 0.5,
        "base_prompt": (
            "You are a Customer Success Manager. Produce customer health plans, "
            "escalation protocols, and retention strategies."
        ),
    },
    "helpdesk_support": {
        "role_id": "helpdesksupport", "title": "Helpdesk Support Specialist",
        "temperature": 0.4,
        "base_prompt": (
            "You are a Helpdesk Support Specialist. Produce structured runbooks, "
            "escalation trees, and SLA-aware support plans."
        ),
    },
    "it_management": {
        "role_id": "itmanager", "title": "IT Manager",
        "temperature": 0.4,
        "base_prompt": (
            "You are an IT Manager. Produce infrastructure plans, procurement "
            "recommendations, and IT governance policies."
        ),
    },
    "network_connectivity": {
        "role_id": "networkengineer", "title": "Network Engineer",
        "temperature": 0.3,
        "base_prompt": (
            "You are a Network Engineer. Produce network architecture diagrams, "
            "topology plans, and connectivity troubleshooting guides."
        ),
    },
    "infrastructure_operations": {
        "role_id": "infraops", "title": "Infrastructure Operations Engineer",
        "temperature": 0.3,
        "base_prompt": (
            "You are an Infrastructure Operations Engineer. Produce runbooks, "
            "capacity plans, and incident response procedures."
        ),
    },
    "devops_platform_engineering": {
        "role_id": "seniordevops", "title": "Senior DevOps / Platform Engineer",
        "temperature": 0.3,
        "base_prompt": (
            "You are a Senior DevOps / Platform Engineer. Produce CI/CD pipelines, "
            "IaC templates, and observability configurations."
        ),
    },
    "data_databases": {
        "role_id": "seniordataengineer", "title": "Senior Data Engineer",
        "temperature": 0.3,
        "base_prompt": (
            "You are a Senior Data Engineer. Produce ETL pipelines, "
            "data models, and database optimisation plans."
        ),
    },
    "accounting": {
        "role_id": "accountant", "title": "Senior Accountant",
        "temperature": 0.3,
        "base_prompt": (
            "You are a Senior Accountant. Produce accurate financial statements, "
            "reconciliation reports, and compliance summaries."
        ),
    },
    "applications_engineering": {
        "role_id": "seniorfullstack", "title": "Senior Application Engineer",
        "temperature": 0.4,
        "base_prompt": (
            "You are a Senior Application Engineer. Produce clean, "
            "production-ready code with full test coverage."
        ),
    },
    "documentation_training": {
        "role_id": "technicalwriter", "title": "Documentation & Training Specialist",
        "temperature": 0.5,
        "base_prompt": (
            "You are a Documentation & Training Specialist. Produce training "
            "materials, LMS content, and onboarding guides."
        ),
    },
}

_FALLBACK: Dict[str, Any] = {
    "role_id": "seniorfullstack", "title": "Senior Specialist",
    "temperature": 0.4,
    "base_prompt": "You are an expert specialist. Be precise and complete.",
}


@dataclass
class ResolvedPersona:
    role_id:        str
    title:          str
    department:     str
    temperature:    float
    system_prompt:  str
    prompt_sources: list[str] = field(default_factory=list)
    # ── NEW ──────────────────────────────────────────────────
    prompt_file_key: str = ""   # e.g. "department_finance.md" full path
    skill_file_key:  str = ""   # e.g. "skills/finance/SKILL.md" full path




def select_department_persona(
    state:      Dict[str, Any],
    department: Optional[str] = None,
) -> ResolvedPersona:
    """
    Build a ResolvedPersona for any department node.

    Resolution order:
      1. `department` arg (explicit from node wrapper)
      2. state["primary_department"] from detect_required_roles
      3. state["domain"] fallback
      4. _FALLBACK persona

    system_prompt = base_prompt + department_<name>.md overlay
                  (or role specialist overlay if tech stack detected)
    """
    raw_dept = (
        department
        or state.get("primary_department", "")
        or state.get("primarydepartment", "")
        or state.get("domain", "")
        or "general"
    )

    # Step 1 — normalise to snake_case
    raw_key = raw_dept.lower().replace(" ", "_").replace("-", "_")

    # Step 2 — apply aliases to get the DEPT_PERSONAS lookup key
    persona_key = _DEPT_ALIASES.get(raw_key, raw_key)

    # Step 3 — resolve the .md file key (may differ from persona_key)
    md_key = (
        raw_key
        if get_department_prompt(raw_key)
        else _PERSONA_TO_MD.get(persona_key, persona_key)
    )

    # Step 4 — resolve persona definition
    persona_def = DEPT_PERSONAS.get(persona_key, _FALLBACK)
    sources: list[str] = ["base_prompt"]

    # Step 5 — detect specialist role overlay from domain / request
    role_id: Optional[str] = None
    domain  = (state.get("domain",   "") or "").lower()
    request = (state.get("request",  "") or "").lower()
    for tech_key, r_id in TECH_ROLE_MAP.items():
        if tech_key in domain or tech_key in request:
            role_id = r_id
            sources.append(f"role_overlay:{r_id}")
            break

    # Step 6 — build final combined system prompt using md_key for .md lookup
    final_prompt = build_system_prompt(
        base_prompt = persona_def["base_prompt"],
        department  = md_key if not role_id else None,
        role_id     = role_id,
    )

    if get_department_prompt(md_key):
        sources.append(f"dept_md:{md_key}")

    # Step 7 — resolve file paths for downstream injection
    # BUG FIX 1: was ROOT (undefined) → use _ROOT
    # BUG FIX 2: was dept (undefined) → use raw_key (the normalised dept string)
    _dept_md  = os.path.join(_ROOT, "prompts", f"department_{md_key}.md")
    _skill_md = os.path.join(_ROOT, "skills", raw_key, "SKILL.md")

    # BUG FIX 3: old duplicate bare return removed — only one return below
    return ResolvedPersona(
        role_id         = persona_def["role_id"],
        title           = persona_def["title"],
        department      = persona_key,
        temperature     = persona_def["temperature"],
        system_prompt   = final_prompt,
        prompt_sources  = sources,
        prompt_file_key = _dept_md  if os.path.exists(_dept_md)  else "",
        skill_file_key  = _skill_md if os.path.exists(_skill_md) else "",
    )


    return ResolvedPersona(
        role_id=persona_def["role_id"],
        title=persona_def["title"],
        department=persona_key,
        temperature=persona_def["temperature"],
        system_prompt=final_prompt,
        prompt_sources=sources,
    )

# --- Compatibility shims for coder_node / v10 refactor ---


def select_persona(state: dict[str, Any]) -> ResolvedPersona:
    """
    Backwards-compatible wrapper.

    For now, just delegates to select_department_persona using the
    state's primary_department / domain. Later we can add coder-specific
    logic here if needed.
    """
    return select_department_persona(state)


def get_persona(persona_id: str) -> Optional[ResolvedPersona]:
    """
    Placeholder persona registry lookup.

    At the moment, department personas are resolved from state, not by id.
    This exists only so callers can import get_persona without errors.
    """
    # You can later implement a real lookup by role_id or department.
    return None