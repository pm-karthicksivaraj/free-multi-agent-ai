# core/skill_loader.py — v1.0
# Loads domain SKILL.md files and injects into system prompts.
from __future__ import annotations

import os
from functools import lru_cache
from typing import Optional

_HERE       = os.path.dirname(os.path.abspath(__file__))
_SKILLS_DIR = os.path.normpath(os.path.join(_HERE, "..", "skills"))

# Maps project_type / framework / domain → skills/ subfolder
_DOMAIN_MAP: dict[str, str] = {
    # Dev
    "flutter":          "flutter",
    "mobile":           "flutter",
    "dart":             "flutter",
    "fastapi":          "backend",
    "django":           "backend",
    "laravel":          "backend",
    "backend":          "backend",
    "api":              "backend",
    "nodejs":           "backend",
    "node":             "backend",
    "devops":           "devops",
    "docker":           "devops",
    "kubernetes":       "devops",
    "terraform":        "devops",
    "ci_cd":            "devops",
    "data_engineering": "data_engineering",
    "data":             "data_engineering",
    "etl":              "data_engineering",
    "analytics":        "data_engineering",
    "database":         "data_engineering",
    # Business
    "marketing":        "marketing",
    "sales":            "marketing",
    "content":          "content",
    "documentation":    "content",
    "security":         "security",
    # Domain-specific
    "agritech":         "agritech",
    "agriculture":      "agritech",
    "farm":             "agritech",
    "gis":              "agritech",
    "geospatial":       "agritech",
}


@lru_cache(maxsize=32)
def _read_skill(skill_folder: str) -> str:
    """Read and cache a SKILL.md file."""
    path = os.path.join(_SKILLS_DIR, skill_folder, "SKILL.md")
    if not os.path.exists(path):
        return ""
    try:
        with open(path, "r", encoding="utf-8") as f:
            return f.read().strip()
    except OSError:
        return ""


def load_skill_for_domain(domain: str) -> str:
    """
    Load SKILL.md for a given domain/framework/project_type.

    Usage:
        skill = load_skill_for_domain("flutter")
        skill = load_skill_for_domain("laravel")
        skill = load_skill_for_domain("agritech")

    Returns "" if no skill file found — never raises.
    """
    if not domain:
        return ""
    key    = domain.lower().replace(" ", "_").replace("-", "_")
    folder = _DOMAIN_MAP.get(key, key)  # try mapped name, fallback to raw key
    return _read_skill(folder)


def load_skills_for_request(request: str) -> str:
    """
    Auto-detect all relevant skills from a raw request string.
    Returns concatenated SKILL.md blocks, deduplicated.

    Usage:
        skills = load_skills_for_request(
            "Flutter app with FastAPI backend and DevOps pipeline"
        )
        # Returns: flutter/SKILL.md + backend/SKILL.md + devops/SKILL.md
    """
    if not request:
        return ""

    req_lower = request.lower()
    seen_folders: set[str] = set()
    blocks: list[str] = []

    for keyword, folder in _DOMAIN_MAP.items():
        if keyword in req_lower and folder not in seen_folders:
            content = _read_skill(folder)
            if content:
                seen_folders.add(folder)
                blocks.append(
                    f"## {folder.replace('_', ' ').title()} Skill\n{content}"
                )

    return "\n\n---\n\n".join(blocks)


def inject_skill_into_prompt(
    system_prompt: str,
    domain:  Optional[str] = None,
    request: Optional[str] = None,
) -> str:
    """
    Append relevant SKILL.md content to an existing system prompt.

    Priority:
      1. domain  → load single skill file
      2. request → auto-detect multiple skills from text
      3. nothing matched → return system_prompt unchanged

    Usage (in any node):
        system = inject_skill_into_prompt(system, domain="flutter")
        system = inject_skill_into_prompt(system, request=state["request"])
    """
    if domain:
        skill = load_skill_for_domain(domain)
    elif request:
        skill = load_skills_for_request(request)
    else:
        return system_prompt

    if not skill:
        return system_prompt

    return (
        f"{system_prompt.rstrip()}\n\n"
        f"---\n"
        f"## Skill Guidelines (follow strictly)\n\n"
        f"{skill}"
    )


def list_available_skills() -> list[str]:
    """Debug helper — list all skill folders that have a SKILL.md."""
    if not os.path.isdir(_SKILLS_DIR):
        return []
    result = []
    for folder in sorted(os.listdir(_SKILLS_DIR)):
        skill_path = os.path.join(_SKILLS_DIR, folder, "SKILL.md")
        if os.path.exists(skill_path):
            result.append(folder)
    return result


def reload_skills() -> None:
    """Force re-read all skill files (useful during dev)."""
    _read_skill.cache_clear()


# ── Quick self-test when run directly ────────────────────────
if __name__ == "__main__":
    print("Skills dir:", _SKILLS_DIR)
    print("Available skills:", list_available_skills())
    print()

    tests = [
        ("flutter",   "flutter"),
        ("laravel",   "backend"),
        ("agritech",  "agritech"),
        ("marketing", "marketing"),
        ("devops",    "devops"),
    ]

    all_ok = True
    for domain, expected_folder in tests:
        skill = load_skill_for_domain(domain)
        ok    = len(skill) > 50
        if not ok:
            all_ok = False
        print(f"{'✅' if ok else '❌'} {domain:20s} → {len(skill):>5} chars")

    print()
    multi = load_skills_for_request(
        "Flutter app with FastAPI backend DevOps CI/CD and agritech GIS"
    )
    print(
        f"{'✅' if multi else '❌'} Multi-skill detect → {len(multi)} chars "
        f"({'ok' if multi else 'EMPTY'})"
    )

    print()
    print("🎉 skill_loader OK" if all_ok else "❌ Some skills missing — check skills/ folder")
