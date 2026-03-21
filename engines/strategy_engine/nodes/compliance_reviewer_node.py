# ============================================================
# engines/strategy_engine/nodes/compliance_reviewer_node.py
# v1.0 — Doc-Branch Quality Gate
#
# Calls an LLM to score doc-pipeline output against a checklist.
# Used for sales proposals, finance reports, marketing plans, HR docs.
#
# State keys READ:
#   coder_output, plan, request, request_category,
#   selected_reviewer, domain, output_dir
#
# State keys WRITTEN:
#   reviewer_score     float  0–10
#   reviewer_notes     str    LLM feedback
#   reviewer_flags     List[str]   issues found
#   reviewer_approved  bool   True when score >= APPROVAL_THRESHOLD
#   current_agent      str
# ============================================================
from __future__ import annotations

import json
import os
import re
import socket
import sys
import urllib.error
import urllib.request
from typing import Any, Dict, List, Optional

from rich.console import Console
from rich.panel import Panel
from rich.table import Table

from engines.strategy_engine.nodes.router_node import release_agent_slot
from meta_orchestrator.persona_manager import select_department_persona
console = Console()

# ── Thresholds ────────────────────────────────────────────────
APPROVAL_THRESHOLD = 7.0   # reviewer_score >= this → approved
MAX_FLAGS_SHOWN    = 10

# ── Checklist per category ─────────────────────────────────────
_CHECKLISTS: Dict[str, List[str]] = {
    "sales": [
        "Clear value proposition stated",
        "Pricing or cost estimate included",
        "Timeline or delivery milestones defined",
        "Client name or context referenced",
        "Call-to-action or next steps present",
        "No placeholders or TODO items",
    ],
    "finance": [
        "Revenue or income figures present",
        "Expense or cost breakdown included",
        "Period (Q/year) clearly stated",
        "Variance or delta analysis present",
        "No placeholder numbers (e.g. XXX, TBD)",
        "Conclusion or recommendation provided",
    ],
    "marketing": [
        "Target audience clearly defined",
        "Key message or positioning stated",
        "At least one channel strategy described",
        "KPIs or success metrics mentioned",
        "Timeline or campaign schedule present",
        "Brand guidelines respected",
    ],
    "hr": [
        "Role or policy clearly described",
        "Eligibility or scope defined",
        "Process or steps outlined",
        "Compliance or legal notes present",
        "Contact or ownership assigned",
        "No placeholder text remaining",
    ],
    "documentation": [
        "Purpose clearly stated",
        "Steps or instructions are complete",
        "Examples or code samples included",
        "No broken references or TODOs",
        "Audience level appropriate",
    ],
}
_DEFAULT_CHECKLIST = [
    "Document purpose is clear",
    "Content is complete with no placeholders",
    "Professional tone maintained",
    "Key information is present",
]


def _get_checklist(category: str) -> List[str]:
    return _CHECKLISTS.get(category.lower(), _DEFAULT_CHECKLIST)


def _get_doc_content(state: Dict[str, Any]) -> str:
    """Pick the best content field to review."""
    for key in ("coder_output", "plan", "architecture", "research_brief"):
        val = state.get(key, "")
        if val and len(val.strip()) > 100:
            return val.strip()[:8000]
    return state.get("request", "")[:2000]


def _build_reviewer_prompt(
    content: str,
    checklist: List[str],
    category: str,
    request: str,
) -> str:
    checklist_str = "\n".join(f"  {i+1}. {item}" for i, item in enumerate(checklist))
    return f"""You are a senior compliance reviewer for {category} documents.

ORIGINAL REQUEST:
{request[:300]}

DOCUMENT TO REVIEW:
{content}

CHECKLIST:
{checklist_str}

TASK:
1. Score the document from 0 to 10 (10 = perfect, 7+ = acceptable for delivery).
2. List any checklist items that are missing or incomplete as flags.
3. Write 2-3 sentences of actionable feedback.

RESPOND IN THIS EXACT JSON FORMAT (no markdown, no extra text):
{{
  "score": <number 0-10>,
  "flags": ["flag1", "flag2"],
  "notes": "Your feedback here."
}}""".strip()


def _call_llm_for_review(
    prompt:   str,
    model:    str = "qwen2.5-coder-7b-instruct",
    backend:  str = "lmstudio",
    timeout:  int = 120,
) -> str:
    """Call LM Studio or Ollama for the review. Returns raw response text."""

    # ── LM Studio ─────────────────────────────────────────────
    if backend in ("lmstudio", "lm_studio", "lm-studio", "LM Studio"):
        base = os.getenv("LM_STUDIO_BASE_URL", "http://localhost:1234/v1").rstrip("/")
        url  = f"{base}/chat/completions"
        payload = {
            "model":       model,
            "messages":    [
                {"role": "system", "content": "You are a strict compliance reviewer. Respond in JSON only."},
                {"role": "user",   "content": prompt},
            ],
            "temperature": 0.1,
            "max_tokens":  512,
        }
        data = json.dumps(payload).encode()
        req  = urllib.request.Request(
            url, data=data, method="POST",
            headers={"Content-Type": "application/json", "Authorization": "Bearer lm-studio"},
        )
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                body = json.loads(resp.read().decode("utf-8", errors="replace"))
                return body["choices"][0]["message"]["content"]
        except Exception as e:
            raise RuntimeError(f"LM Studio review call failed: {e}")

    # ── Ollama ────────────────────────────────────────────────
    base = os.getenv("OLLAMA_BASE_URL", "http://localhost:11434").rstrip("/")
    url  = f"{base}/api/generate"
    payload = {
        "model":  model,
        "prompt": prompt,
        "system": "You are a strict compliance reviewer. Respond in JSON only.",
        "stream": False,
        "options": {"temperature": 0.1, "num_predict": 512},
    }
    data = json.dumps(payload).encode()
    req  = urllib.request.Request(
        url, data=data, method="POST",
        headers={"Content-Type": "application/json"},
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            body = json.loads(resp.read().decode("utf-8", errors="replace"))
            return body.get("response", "")
    except Exception as e:
        raise RuntimeError(f"Ollama review call failed: {e}")


def _parse_review_response(raw: str) -> Dict[str, Any]:
    """
    Parse LLM JSON response.
    Returns {"score": float, "flags": List[str], "notes": str}.
    Falls back to safe defaults on any parse error.
    """
    # Strip markdown fences if present
    clean = re.sub(r"```(?:json)?", "", raw).strip().strip("`").strip()
    # Extract first JSON object
    match = re.search(r"\{.*\}", clean, re.DOTALL)
    if match:
        try:
            parsed = json.loads(match.group())
            score  = max(0.0, min(10.0, float(parsed.get("score", 5.0))))
            flags  = [str(f) for f in parsed.get("flags", [])][:MAX_FLAGS_SHOWN]
            notes  = str(parsed.get("notes", "")).strip()
            return {"score": score, "flags": flags, "notes": notes}
        except (json.JSONDecodeError, TypeError, ValueError):
            pass

    # Fallback: extract score with regex
    score_match = re.search(r'"score"\s*:\s*(\d+(?:\.\d+)?)', clean)
    score = float(score_match.group(1)) if score_match else 5.0
    return {
        "score": max(0.0, min(10.0, score)),
        "flags": ["Could not parse full review response"],
        "notes": raw[:300],
    }


def compliance_reviewer_node(state: Dict[str, Any]) -> Dict[str, Any]:
    from core.model_manager import release_agent_slot
    cfg        = state.get("agent_config")
    agent_name = cfg.agent_name if cfg else "compliance_reviewer"

    

    try:
        """
        Score doc-pipeline output for quality and completeness.
        Approved (score >= 7.0)  → reviewer_approved=True → route to END
        Rejected (score <  7.0)  → reviewer_approved=False → route back to human_review
        """
        persona = select_department_persona(state, department="security")

        category = state.get("request_category", "general")
        request  = state.get("request", "")
        content  = _get_doc_content(state)
        checklist = _get_checklist(category)

        console.print()
        console.print(Panel(
            f"[cyan]Category:[/cyan] {category}\n"
            f"[cyan]Checklist items:[/cyan] {len(checklist)}\n"
            f"[cyan]Content length:[/cyan] {len(content)} chars",
            title="[bold blue]🔍 Compliance Reviewer[/bold blue]",
            border_style="blue",
            padding=(1, 2),
        ))

        # ── Try LLM review ─────────────────────────────────────────
        score    = 5.0
        flags:   List[str] = []
        notes    = ""

        try:
            # Determine model/backend from state
            profile_key = state.get("selected_reviewer", "reviewer")
            backend     = state.get("llm_backend", os.getenv("CODER_BACKEND", "lmstudio"))
            try:
                from model_manager import get_model_profile
                profile = get_model_profile(profile_key)
                model   = profile.get("name", "qwen2.5-coder-7b-instruct")
                backend = profile.get("backend", backend)
            except Exception:
                model = "qwen2.5-coder-7b-instruct"

            prompt   = _build_reviewer_prompt(content, checklist, category, request)
            raw_resp = _call_llm_for_review(prompt, model=model, backend=backend)
            parsed   = _parse_review_response(raw_resp)
            score    = parsed["score"]
            flags    = parsed["flags"]
            notes    = parsed["notes"]

        except Exception as e:
            console.print(f"  [yellow]⚠️  LLM review failed — using rule-based fallback: {e}[/yellow]")
            # Rule-based fallback: check for obvious placeholder patterns
            bad_patterns = ["TODO", "PLACEHOLDER", "XXX", "TBD", "...", "<insert>"]
            flags = [f"Contains placeholder: '{p}'" for p in bad_patterns if p in content]
            score = max(4.0, 8.0 - len(flags) * 1.5)
            notes = f"Rule-based review (LLM unavailable). Found {len(flags)} placeholder(s)."

        approved = score >= APPROVAL_THRESHOLD

        # ── Display result ─────────────────────────────────────────
        table = Table(show_header=False, box=None, padding=(0, 2))
        table.add_column("Key",   style="cyan",  width=20)
        table.add_column("Value", style="white")

        score_color = "green" if approved else "red"
        table.add_row("Score",    f"[{score_color}]{score:.1f}/10[/{score_color}]")
        table.add_row("Approved", f"[{'green' if approved else 'red'}]{approved}[/{'green' if approved else 'red'}]")
        table.add_row("Notes",    notes[:200] if notes else "—")

        if flags:
            table.add_row("Flags", "\n".join(f"• {f}" for f in flags[:5]))

        console.print(Panel(
            table,
            title=f"[bold {'green' if approved else 'red'}]"
                f"{'✅ Compliance Passed' if approved else '❌ Compliance Failed'}"
                f"[/bold {'green' if approved else 'red'}]",
            border_style="green" if approved else "red",
            padding=(1, 2),
        ))

        # ── Write output dir if approved ──────────────────────────
        if approved:
            output_dir = state.get("output_dir") or state.get("project_path", "")
            if output_dir:
                try:
                    os.makedirs(output_dir, exist_ok=True)
                    review_path = os.path.join(output_dir, "COMPLIANCE_REVIEW.md")
                    with open(review_path, "w", encoding="utf-8") as f:
                        f.write(f"# Compliance Review\n\n")
                        f.write(f"**Category:** {category}\n")
                        f.write(f"**Score:** {score:.1f}/10\n")
                        f.write(f"**Approved:** {approved}\n\n")
                        f.write(f"## Notes\n{notes}\n\n")
                        if flags:
                            f.write("## Flags\n")
                            for flag in flags:
                                f.write(f"- {flag}\n")
                except Exception:
                    pass

        return {
            "reviewer_score":    score,
            "reviewer_notes":    notes,
            "reviewer_flags":    flags,
            "reviewer_approved": approved,
            "current_agent":      persona.role_id,         # was hardcoded "compliance_reviewer"
            "current_department": persona.department,       # ADD THIS
        }
    finally:
        release_agent_slot(agent_name)

__all__ = ["compliance_reviewer_node"]
