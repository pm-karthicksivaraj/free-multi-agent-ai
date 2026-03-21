# engines/content_engine/prompts.py
from __future__ import annotations

from typing import Any


def _profile_label(profile: Any) -> str:
    return getattr(profile, "label", "Content")


def _output_format(profile: Any) -> str:
    return getattr(profile, "output_format", "structured_markdown") or "structured_markdown"


def _common_constraints(request: str, mode: str, profile: Any) -> str:
    return f"""
You are generating business-ready content for a local AI content pipeline.

REQUEST:
{request}

MODE:
{mode}

PROFILE:
- label: {_profile_label(profile)}
- output_format: {_output_format(profile)}

GLOBAL RULES:
- Write complete output, not notes about what you plan to write.
- No TODO, TBD, lorem ipsum, or placeholder text.
- Use clear headings.
- Be concrete and practical.
- Keep wording concise and business-friendly.
- If assumptions are needed, state them briefly as assumptions.
- Do not mention AI, model names, system prompts, or internal pipeline details.
""".strip()


def marketing_plan_prompt(request: str, mode: str, profile: Any) -> str:
    base = _common_constraints(request, mode, profile)
    return f"""{base}

TASK:
Write a structured annual marketing plan.

OUTPUT REQUIREMENTS:
- Markdown format.
- Include:
  1. Title
  2. Business context
  3. Objectives
  4. Audience segments
  5. Channel strategy
  6. GT strategy
  7. MT strategy
  8. Digital support plan
  9. KPI framework
  10. Budget allocation
  11. Quarterly or monthly execution cadence
  12. Risks and mitigations
  13. Immediate next steps

STYLE:
- Practical, decision-ready, not academic.
- Use bullets where useful.
- Include at least one KPI table and one budget table.
- If the request mentions GT / MT, explicitly separate them.
""".strip()


def marketing_table_prompt(request: str, mode: str, profile: Any) -> str:
    base = _common_constraints(request, mode, profile)
    return f"""{base}

TASK:
Produce an Excel-ready marketing planning table.

OUTPUT REQUIREMENTS:
- Markdown table format only, plus a short notes section.
- Main table columns:
  Month | Channel | Campaign Theme | Activity | KPI | Budget | Owner
- Create a full 12-month plan.
- Make rows specific enough that a business team can copy them into Excel.
- Use concise values in each cell.
- After the table, add a short "Notes" section with 3-6 bullets.

STYLE:
- Operational and spreadsheet-friendly.
- Avoid long paragraphs.
- Keep wording compact and readable.
""".strip()


def blog_prompt(request: str, mode: str, profile: Any) -> str:
    base = _common_constraints(request, mode, profile)
    return f"""{base}

TASK:
Write a blog article draft.

OUTPUT REQUIREMENTS:
- Markdown format.
- Include:
  1. Title
  2. Subtitle or hook
  3. Introduction
  4. 3 to 5 main sections with useful subheadings
  5. Practical takeaways
  6. Closing section
- Use clear, readable paragraphs and some bullets where helpful.

STYLE:
- Natural, informative, and easy to read.
- Avoid hype and generic filler.
- Make the article useful for real readers, not just SEO.
- If the request implies SEO, naturally include relevant keywords without keyword stuffing.
""".strip()


def proposal_prompt(request: str, mode: str, profile: Any) -> str:
    base = _common_constraints(request, mode, profile)
    return f"""{base}

TASK:
Write a business proposal draft.

OUTPUT REQUIREMENTS:
- Markdown format.
- Include:
  1. Title
  2. Executive overview
  3. Problem or opportunity
  4. Proposed approach
  5. Scope / deliverables
  6. Timeline
  7. Success metrics
  8. Assumptions
  9. Next steps
- Include at least one simple timeline table.

STYLE:
- Clear, professional, and approval-oriented.
- Sound like a consultant or strategy lead.
- Keep it concise but complete.
""".strip()


def linkedin_post_prompt(request: str, mode: str, profile: Any) -> str:
    base = _common_constraints(request, mode, profile)
    return f"""{base}

TASK:
Write a LinkedIn post draft.

OUTPUT REQUIREMENTS:
- Produce:
  1. One primary LinkedIn post
  2. Three alternate hooks
  3. Five suggested hashtags
- Main post should be structured with short paragraphs.
- Keep the post concise and readable on mobile.
- End with a soft engagement line if appropriate.

STYLE:
- Professional, sharp, and human.
- Avoid cringe, buzzword spam, or exaggerated claims.
- Use plain language.
""".strip()


def general_content_prompt(request: str, mode: str, profile: Any) -> str:
    base = _common_constraints(request, mode, profile)
    return f"""{base}

TASK:
Generate structured business content that best fits the request.

OUTPUT REQUIREMENTS:
- Markdown format.
- Include:
  1. Title
  2. Objective
  3. Audience
  4. Main content body
  5. Action steps
  6. Success measure or KPI
- Choose the most suitable structure based on the request.

STYLE:
- Clear, practical, and complete.
- No placeholders.
""".strip()


def get_prompt(doc_kind: str, request: str, mode: str, profile: Any) -> str:
    kind = (doc_kind or "").lower()

    if kind == "marketing_table":
        return marketing_table_prompt(request, mode, profile)
    if kind == "marketing_plan":
        return marketing_plan_prompt(request, mode, profile)
    if kind == "blog":
        return blog_prompt(request, mode, profile)
    if kind == "proposal":
        return proposal_prompt(request, mode, profile)
    if kind == "linkedin_post":
        return linkedin_post_prompt(request, mode, profile)

    return general_content_prompt(request, mode, profile)
