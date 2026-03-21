# company/registry.py — Central persona registry + helper functions
#
# Assembles PERSONAS from all department submodules.
# Contains MODEL_PROFILE_MAPPING and all lookup helpers.
# Single source of truth for persona retrieval.
# ============================================================
from __future__ import annotations

from typing import Dict, List, Optional

from company._base import Department, Seniority, Persona
from company.development import DEVELOPMENT_PERSONAS
from company.qa          import QA_PERSONAS
from company.devops      import DEVOPS_PERSONAS
from company.design      import DESIGN_PERSONAS
from company.business    import BUSINESS_PERSONAS


# ══════════════════════════════════════════════════════════════
# REGISTRY — all 33 personas in one dict
# ══════════════════════════════════════════════════════════════

PERSONAS: Dict[str, Persona] = {
    **DEVELOPMENT_PERSONAS,  # 12 personas
    **QA_PERSONAS,           #  4 personas
    **DEVOPS_PERSONAS,       #  4 personas
    **DESIGN_PERSONAS,       #  3 personas
    **BUSINESS_PERSONAS,     # 13 personas
}

# ──────────────────────────────────────────────────────────────
# Domain → persona shortcut map (used by coder_node + agents.py)
# Maps routing domain strings to the best-fit persona role_id.
# ──────────────────────────────────────────────────────────────
DOMAIN_PERSONA_MAP: Dict[str, str] = {
    "flutter":       "senior_mobile",
    "react_native":  "senior_mobile",
    "mobile":        "senior_mobile",
    "web":           "senior_frontend",
    "frontend":      "senior_frontend",
    "backend":       "senior_backend",
    "api":           "senior_backend",
    "strategy":      "senior_fullstack",   # generic/fullstack default
    "data":          "senior_data_engineer",
    "ml":            "ml_engineer",
    "devops":        "senior_devops",
    "writing":       "technical_writer",
    "design":        "senior_ux",
    "qa":            "senior_qa",
    "security":      "security_tester",
    "cloud":         "cloud_architect",
    "gis":           "gis_developer",
}


# ══════════════════════════════════════════════════════════════
# MODEL PROFILE MAPPING
# ══════════════════════════════════════════════════════════════

MODEL_PROFILE_MAPPING: Dict[str, List[str]] = {
    "heavy_coder": [
        "senior_frontend", "senior_backend", "senior_mobile", "gis_developer",
        "senior_data_engineer", "ml_engineer", "automation_engineer",
        "performance_engineer", "senior_devops", "dba",
    ],
    "planner_pro": [
        "senior_fullstack", "powerbi_developer", "tech_lead", "solution_architect",
        "senior_data_scientist", "senior_analyst", "sre", "cloud_architect",
        "senior_ux", "senior_ui", "design_lead",
        "senior_pm", "senior_po", "business_analyst", "scrum_master",
        "senior_sales", "account_executive", "ops_manager",
    ],
    "review_pro": [
        "senior_qa", "security_tester", "senior_support", "noc_engineer",
    ],
    "doc": [
        "technical_writer", "senior_marketing", "senior_hr", "recruiter",
    ],
}


# ══════════════════════════════════════════════════════════════
# LOOKUP HELPERS
# ══════════════════════════════════════════════════════════════

def get_persona(role_id: str) -> Optional[Persona]:
    """Get a persona by role ID, or None if not found."""
    return PERSONAS.get(role_id)


def get_persona_for_domain(domain: str) -> Persona:
    """
    Get the best-fit persona for a routing domain.
    Falls back to senior_fullstack if domain is unmapped.
    """
    role_id = DOMAIN_PERSONA_MAP.get(domain, "senior_fullstack")
    return PERSONAS.get(role_id, PERSONAS["senior_fullstack"])


def list_personas_by_department(department: Department) -> List[Persona]:
    """List all personas in a given department."""
    return [p for p in PERSONAS.values() if p.department == department]


def list_personas_by_seniority(seniority: Seniority) -> List[Persona]:
    """List all personas at a given seniority level."""
    return [p for p in PERSONAS.values() if p.seniority == seniority]


def get_collaborators(role_id: str) -> List[Persona]:
    """Get the personas that a given role collaborates with."""
    persona = PERSONAS.get(role_id)
    if not persona:
        return []
    return [PERSONAS[r] for r in persona.collaboration if r in PERSONAS]


def get_all_departments() -> List[Department]:
    """Get list of all departments."""
    return list(Department)


def get_all_seniority_levels() -> List[Seniority]:
    """Get list of all seniority levels."""
    return list(Seniority)


def count_personas() -> Dict[str, int]:
    """Count personas by department."""
    counts: Dict[str, int] = {}
    for dept in Department:
        counts[dept.value] = len(list_personas_by_department(dept))
    return counts


def get_personas_for_phase(phase: str) -> List[Persona]:
    """Get all personas that can handle a specific SDLC phase."""
    return [p for p in PERSONAS.values() if p.can_handle_phase(phase)]


def get_personas_by_skill(skill: str) -> List[Persona]:
    """Get all personas that have a specific skill."""
    skill_lower = skill.lower()
    return [
        p for p in PERSONAS.values()
        if any(skill_lower in s.lower() for s in p.primary_skills + p.secondary_skills)
    ]


def get_personas_by_tech(tech: str) -> List[Persona]:
    """Get all personas that are associated with a specific technology."""
    tech_lower = tech.lower()
    return [
        p for p in PERSONAS.values()
        if any(tech_lower in t.lower()
               for t in p.tech_keywords + p.primary_skills + p.tools)
    ]


def validate_collaboration_graph() -> Dict[str, List[str]]:
    """
    Validate collaboration graph for consistency.
    Returns dict of role_id -> list of invalid collaborator references.
    """
    issues: Dict[str, List[str]] = {}
    for role_id, persona in PERSONAS.items():
        invalid = [c for c in persona.collaboration if c not in PERSONAS]
        if invalid:
            issues[role_id] = invalid
    return issues


def get_team_for_roles(role_ids: List[str]) -> List[Persona]:
    """Get a list of Persona objects for a list of role IDs."""
    return [PERSONAS[r] for r in role_ids if r in PERSONAS]


def get_default_persona() -> Persona:
    """Get the default fallback persona (senior_fullstack)."""
    return PERSONAS.get("senior_fullstack", list(PERSONAS.values())[0])


def get_persona_summary() -> str:
    """Get a summary string of all personas."""
    lines = ["PERSONA REGISTRY SUMMARY", "=" * 40]
    counts = count_personas()
    for dept, count in sorted(counts.items()):
        lines.append(f"  {dept}: {count} personas")
    lines.append(f"\nTotal: {len(PERSONAS)} personas")
    return "\n".join(lines)


def get_model_profile_for_role(role_id: str) -> str:
    """Get the recommended model profile for a role."""
    persona = PERSONAS.get(role_id)
    if persona:
        return persona.model_profile
    return "general"


__all__ = [
    # Registry
    "PERSONAS",
    "DOMAIN_PERSONA_MAP",
    "MODEL_PROFILE_MAPPING",
    # Lookups
    "get_persona",
    "get_persona_for_domain",
    "list_personas_by_department",
    "list_personas_by_seniority",
    "get_collaborators",
    "get_all_departments",
    "get_all_seniority_levels",
    "count_personas",
    "get_personas_for_phase",
    "get_personas_by_skill",
    "get_personas_by_tech",
    "get_team_for_roles",
    "get_default_persona",
    "get_persona_summary",
    # Validation
    "validate_collaboration_graph",
    # Model profile
    "get_model_profile_for_role",
]