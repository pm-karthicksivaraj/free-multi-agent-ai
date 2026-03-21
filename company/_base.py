# company/_base.py — Shared base types for the persona registry
#
# Contains:
#   - Department, Seniority, ModelProfile enums
#   - Persona dataclass
#
# Imported by every company/*.py submodule — keep dependency-free.
# ============================================================
from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Dict, List, Optional, TYPE_CHECKING


# ══════════════════════════════════════════════════════════════
# ENUMERATIONS
# ══════════════════════════════════════════════════════════════

class Department(Enum):
    """Company departments for persona classification."""
    DEVELOPMENT = "development"
    DATA        = "data"
    QA          = "qa"
    DEVOPS      = "devops"
    DESIGN      = "design"
    PRODUCT     = "product"
    SALES       = "sales"
    HR          = "hr"
    OPERATIONS  = "operations"
    SUPPORT     = "support"


class Seniority(Enum):
    """Seniority levels with typical years of experience."""
    JUNIOR    = "junior"      # 0-2 years
    MID       = "mid"         # 2-5 years
    SENIOR    = "senior"      # 5-10 years
    LEAD      = "lead"        # 10-15 years
    PRINCIPAL = "principal"   # 15+ years


class ModelProfile(Enum):
    """LLM model profiles for different task types."""
    HEAVY_CODER = "heavy_coder"   # Code generation, implementation
    PLANNER_PRO = "planner_pro"   # Planning, architecture, strategy
    REVIEW_PRO  = "review_pro"    # Review, QA, security analysis
    DOC         = "doc"           # Documentation, writing
    GENERAL     = "general"       # General purpose fallback


# ══════════════════════════════════════════════════════════════
# PERSONA DATA CLASS
# ══════════════════════════════════════════════════════════════

@dataclass
class Persona:
    """
    Complete persona definition for an IT professional.

    Each persona represents a senior-level professional with specific:
    - Skills and tools proficiency
    - SDLC phase responsibilities
    - Deliverable types
    - Communication and decision-making styles
    - Model profile for LLM routing
    - Collaboration graph for team assembly
    """

    # ── Identity ─────────────────────────────────────────────
    role_id:          str          # e.g., "senior_frontend"
    title:            str          # e.g., "Senior Frontend Developer"
    department:       Department
    seniority:        Seniority
    years_experience: int

    # ── Capabilities ─────────────────────────────────────────
    primary_skills:   List[str]   # Core technical skills
    secondary_skills: List[str]   # Supporting skills
    tools:            List[str]   # Tools/frameworks proficient in
    certifications:   List[str]   # Relevant certifications

    # ── Responsibilities ──────────────────────────────────────
    sdlc_phases:      List[str]   # SDLC phases they participate in
    deliverables:     List[str]   # Typical deliverables
    collaboration:    List[str]   # Who they work with (role_ids)

    # ── Behavioral ───────────────────────────────────────────
    communication_style: str
    decision_making:     str
    leadership_scope:    Optional[str] = None

    # ── AI Configuration ─────────────────────────────────────
    model_profile: str   = "heavy_coder"  # Which LLM profile to use
    temperature:   float = 0.6            # Creativity level (0.0-1.0)
    max_tokens:    int   = 4096           # Maximum output length

    # ── Prompts ──────────────────────────────────────────────
    system_prompt:  str                   = ""
    task_templates: Dict[str, str]        = field(default_factory=dict)

    # ── Tech Keywords for Detection ──────────────────────────
    tech_keywords: List[str] = field(default_factory=list)

    # ──────────────────────────────────────────────────────────
    # Methods
    # ──────────────────────────────────────────────────────────

    def get_full_prompt(self, task: str) -> str:
        """Generate a complete prompt for this persona."""
        prompt = (
            f"{self.system_prompt}\n\n"
            f"YOUR ROLE: {self.title} ({self.years_experience}+ years experience)\n"
            f"DEPARTMENT: {self.department.value}\n"
            f"SENIORITY: {self.seniority.value}\n\n"
            f"PRIMARY SKILLS: {', '.join(self.primary_skills[:5])}\n"
            f"TOOLS: {', '.join(self.tools[:3])}\n\n"
            f"COMMUNICATION STYLE: {self.communication_style}\n"
            f"DECISION MAKING: {self.decision_making}\n\n"
            f"YOUR DELIVERABLES:\n"
        )
        for d in self.deliverables:
            prompt += f"- {d}\n"
        prompt += f"\nTASK: {task}\n"
        return prompt

    def get_collaboration_prompt(self, collab_roles: List["Persona"]) -> str:
        """Generate collaboration context with other roles."""
        if not collab_roles:
            return ""
        prompt = "\nCOLLABORATING WITH:\n"
        for role in collab_roles:
            prompt += f"- {role.title} ({role.department.value})\n"
            prompt += f"  Skills: {', '.join(role.primary_skills[:3])}\n"
        return prompt

    def get_task_prompt(self, task_type: str, context: str = "") -> str:
        """Generate a task-specific prompt using templates."""
        template = self.task_templates.get(task_type, "{context}\n\n{task}")
        return template.format(context=context, task_type=task_type)

    def can_handle_phase(self, phase: str) -> bool:
        """Check if this persona can handle a specific SDLC phase."""
        return phase in self.sdlc_phases

    def get_collaborator_ids(self) -> List[str]:
        """Get list of collaborator role IDs (validated against registry at call time)."""
        return list(self.collaboration)


__all__ = [
    "Department",
    "Seniority",
    "ModelProfile",
    "Persona",
]