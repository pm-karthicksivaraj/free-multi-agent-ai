# company/__init__.py — Backward-compatible persona package
#
# All symbols from the old company/personas.py are re-exported here
# so existing imports like `from company.personas import PERSONAS`
# and `from company import PERSONAS` keep working without changes.
#
# Submodule layout:
#   _base.py        — Department, Seniority, ModelProfile enums + Persona
#   development.py  — 12 Development + Data/AI personas
#   qa.py           —  4 QA + Security personas
#   devops.py       —  4 DevOps + Infra personas
#   design.py       —  3 Design personas
#   business.py     — 13 Product / Sales / HR / Ops / Support personas
#   registry.py     — assembled PERSONAS dict + all helper functions
# ============================================================
from __future__ import annotations

# ── Base types ────────────────────────────────────────────────
from company._base import (
    Department,
    Seniority,
    ModelProfile,
    Persona,
)

# ── Full registry + helpers ───────────────────────────────────
from company.registry import (
    PERSONAS,
    DOMAIN_PERSONA_MAP,
    MODEL_PROFILE_MAPPING,
    get_persona,
    get_persona_for_domain,
    list_personas_by_department,
    list_personas_by_seniority,
    get_collaborators,
    get_all_departments,
    get_all_seniority_levels,
    count_personas,
    get_personas_for_phase,
    get_personas_by_skill,
    get_personas_by_tech,
    validate_collaboration_graph,
    get_team_for_roles,
    get_default_persona,
    get_persona_summary,
    get_model_profile_for_role,
)

__all__ = [
    # Classes
    "Persona",
    # Enums
    "Department",
    "Seniority",
    "ModelProfile",
    # Registry
    "PERSONAS",
    "DOMAIN_PERSONA_MAP",
    # Lookup functions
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
    "MODEL_PROFILE_MAPPING",
    "get_model_profile_for_role",
]