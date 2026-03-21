# engines/content_engine/generator.py
# v2.0 — LLM-first, request-faithful, no hardcoded templates
from __future__ import annotations

from typing import Any

from .model_adapter import generate_via_adapter


# ── System prompt for ALL content tasks ──────────────────────
# The agent is a skilled senior consultant. It reads the request
# and executes it exactly as specified — no substitutions.
_SYSTEM_PROMPT = """You are a senior consultant and document specialist \
working in a virtual IT company.

Your job is to produce exactly what the client requested — no more, no less.

RULES:
- Read the client's request carefully and follow their output format EXACTLY.
- If they specify columns, use those exact column names and order.
- If they specify rows or sections, include all of them in that exact order.
- If they say "no prose outside the table", write NOTHING outside the table.
- If they say "Excel-ready", output clean markdown table only.
- Never substitute your own template or structure for what the client asked for.
- Never use placeholder text: no TBD, TODO, lorem ipsum, or empty cells.
- Every cell, section, and row must be specific, complete, and immediately usable.
- Do not mention AI, model names, or internal pipeline details in the output."""


def _detect_doc_kind(request: str, profile: Any) -> str:
    """
    Lightweight classifier used only for metadata/logging.
    Never used to select a template — LLM handles the actual output.
    """
    r = (request or "").lower()
    output_format = getattr(profile, "output_format", None)

    if output_format == "excel_ready_table":
        return "excel_table"
    if any(k in r for k in ["marketing plan", "marketing strategy", "gt strategy", "mt strategy"]):
        return "marketing_plan"
    if any(k in r for k in ["blog", "article", "newsletter", "substack", "seo"]):
        return "blog"
    if any(k in r for k in ["linkedin post", "linkedin"]):
        return "linkedin_post"
    if any(k in r for k in ["proposal", "pitch deck", "sales deck", "case study"]):
        return "proposal"
    if any(k in r for k in ["financial model", "budget", "forecast", "p&l"]):
        return "financial_document"
    if any(k in r for k in ["hr", "job description", "onboarding", "policy"]):
        return "hr_document"

    return "general_content"


def _build_prompt(request: str) -> str:
    """
    Build the full prompt sent to the LLM.
    The system prompt enforces faithful execution.
    The user message is the client's request — unmodified.
    """
    return f"""{_SYSTEM_PROMPT}

---

CLIENT REQUEST:
{request}

---

Produce the complete output now. Follow the client's format specification exactly."""


def _minimal_fallback(request: str, doc_kind: str) -> str:
    """
    True last-resort fallback — used only when LLM is unavailable entirely.
    Returns an honest placeholder, not fake pre-filled content.
    """
    return (
        f"# {doc_kind.replace('_', ' ').title()}\n\n"
        f"**Status:** LLM unavailable — output could not be generated.\n\n"
        f"**Request:**\n{request}\n\n"
        f"**Action required:** Ensure Ollama is running and retry."
    )


def generate_content(request: str, mode: str, profile: Any, **kwargs) -> dict:
    """
    Generate content by sending the full user request to the LLM.
    Falls back to a minimal placeholder only if LLM is completely unreachable.

    kwargs are accepted for forward-compatibility (e.g. format_hints from entry.py)
    but the request itself already contains all format instructions from the user.
    """
    doc_kind = _detect_doc_kind(request, profile)
    prompt_text = _build_prompt(request)

    adapter_result = generate_via_adapter(
        prompt_text=prompt_text,
        request=request,
        doc_kind=doc_kind,
        profile=profile,
        preferred_backend="ollama",   # LLM first — always
    )

    if adapter_result["ok"] and adapter_result["content"].strip():
        content = adapter_result["content"]
        generator_name = f'{adapter_result["backend"]}:{adapter_result["model"]}'
    else:
        # LLM truly unavailable — honest empty state, not fake content
        content = _minimal_fallback(request, doc_kind)
        generator_name = f'fallback_after_{adapter_result["backend"]}_failure'

    return {
        "doc_kind": doc_kind,
        "prompt_used": prompt_text,
        "content": content,
        "generator": generator_name,
    }
