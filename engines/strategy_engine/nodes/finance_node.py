# ============================================================
# engines/strategy_engine/nodes/finance_node.py
# v1.0 — Finance Department Node
#
# Handles: P&L forecasting, budget analysis, cash flow,
# financial modelling, investment memos, variance reports.
#
# State keys READ:
#   request, output_dir, project_path, selected_documenter,
#   llm_backend, sdlc_phase, hitl_feedback
#
# State keys WRITTEN:
#   coder_output   str   — generated finance document (markdown)
#   files_written  List  — paths of written files
#   plan           str   — summary passed to compliance_reviewer
#   current_agent  str
#   done           bool
# ============================================================
from __future__ import annotations

import json
import os
import re 
import time
import urllib.error
import urllib.request
from datetime import datetime
from typing import Any, Dict, List, Optional

from rich.console import Console
from rich.panel import Panel

from core.model_manager import release_agent_slot

console = Console()

# ── Finance analyst system prompt ─────────────────────────────
_FINANCE_SYSTEM_PROMPT = """You are a Senior Finance Analyst with 12+ years of experience
in corporate finance, FP&A, and investment analysis.

You produce clear, professional financial documents including:
- P&L (Profit & Loss) statements and forecasts
- Budget plans and variance analysis
- Cash flow models and projections
- Investment memos and ROI analysis
- Financial KPI dashboards and summaries

Rules:
- Use realistic placeholder numbers when actuals are not provided
  (label them clearly as "Example figures — replace with actuals")
- Always include time periods (Q1 2026, FY2026, etc.)
- Structure documents with clear sections and headers
- Use markdown tables for financial data
- Never leave TODO or PLACEHOLDER without example values
- Include a summary / recommendation section"""


def _build_finance_prompt(request: str, state: Dict[str, Any]) -> str:
    sdlc_phase   = state.get("sdlc_phase", "development")
    hitl_feedback = state.get("hitl_feedback", "")
    feedback_block = (
        f"\n\nREVIEWER FEEDBACK TO INCORPORATE:\n{hitl_feedback}\n"
        if hitl_feedback and hitl_feedback not in ("", "regenerate")
        else ""
    )
    return f"""Create a professional finance document for the following request:

REQUEST:
{request}

SDLC PHASE: {sdlc_phase}
{feedback_block}
REQUIREMENTS:
1. Use markdown format with clear section headers (##, ###)
2. Include tables for all numerical data
3. Label all example figures clearly
4. Include an Executive Summary at the top
5. Include a Recommendation or Next Steps section at the bottom
6. Be specific — avoid vague statements

Produce the complete document now:""".strip()


def _call_llm(
    prompt:   str,
    system:   str,
    model:    str  = "qwen2.5-coder-7b-instruct",
    backend:  str  = "lmstudio",
    timeout:  int  = 300,
) -> str:
    """Call LM Studio or Ollama. Returns content string."""

    # ── LM Studio ─────────────────────────────────────────────
    if backend in ("lmstudio", "lm_studio", "lm-studio", "LM Studio"):
        base = os.getenv("LM_STUDIO_BASE_URL", "http://localhost:1234/v1").rstrip("/")
        url  = f"{base}/chat/completions"
        payload = {
            "model":       model,
            "messages":    [
                {"role": "system", "content": system},
                {"role": "user",   "content": prompt},
            ],
            "temperature": 0.3,
            "max_tokens":  4096,
        }
        data = json.dumps(payload).encode()
        req  = urllib.request.Request(
            url, data=data, method="POST",
            headers={"Content-Type": "application/json", "Authorization": "Bearer lm-studio"},
        )
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                body = json.loads(resp.read().decode("utf-8", errors="replace"))
                return body["choices"]["message"]["content"]
        except Exception as e:
            raise RuntimeError(f"LM Studio finance call failed: {e}")

    # ── Ollama ────────────────────────────────────────────────
    base = os.getenv("OLLAMA_BASE_URL", "http://localhost:11434").rstrip("/")
    url  = f"{base}/api/generate"
    payload = {
        "model":  model,
        "prompt": prompt,
        "system": system,
        "stream": False,
        "options": {"temperature": 0.3, "num_predict": 4096},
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
        raise RuntimeError(f"Ollama finance call failed: {e}")


def _slugify(text: str, max_len: int = 50) -> str:
    s = re.sub(r"[^a-zA-Z0-9]+", "_", text.lower().strip())
    return s.strip("_")[:max_len] or "finance_doc"


def _write_finance_doc(content: str, output_dir: str, request: str) -> List[str]:
    """Write the finance document as a markdown file."""
    os.makedirs(output_dir, exist_ok=True)
    slug      = _slugify(request[:40])
    timestamp = datetime.now().strftime("%Y%m%d_%H%M")
    filename  = f"{slug}_{timestamp}.md"
    filepath  = os.path.join(output_dir, filename)
    with open(filepath, "w", encoding="utf-8") as f:
        f.write(content)
    return [filepath]

from meta_orchestrator.persona_manager import select_department_persona


def finance_node(state: Dict[str, Any]) -> Dict[str, Any]:
    from core.model_manager import release_agent_slot
    cfg        = state.get("agent_config")
    agent_name = cfg.agent_name if cfg else "finance_analyst"

    try:
        """
        Finance department node — generates financial documents using LLM.
        Output is routed to doc_node → compliance_reviewer → END.
        """
        request = state.get("request", "")
        console.print()
        console.print(Panel(
            f"[cyan]Request:[/cyan] {request[:120]}\n"
            f"[cyan]Phase:[/cyan]   {state.get('sdlc_phase', 'development')}",
            title="[bold blue]💰 Finance Analyst Node[/bold blue]",
            border_style="blue",
            padding=(1, 2),
        ))

        # ── Resolve finance persona (department_finance.md) ──────
        persona = select_department_persona(state, department="finance")

        # ── Resolve model / backend ───────────────────────────────
        profile_key = state.get("selected_documenter", "doc")
        backend     = state.get("llm_backend", os.getenv("CODER_BACKEND", "lmstudio"))
        model       = "qwen2.5-coder-7b-instruct"

        try:
            from model_manager import get_model_profile
            profile = get_model_profile(profile_key)
            model   = profile.get("name", model)
            backend = profile.get("backend", backend)
        except Exception:
            pass

        # ── Build prompt and call LLM ─────────────────────────────
        prompt    = _build_finance_prompt(request, state)
        start_ts  = time.time()
        content   = ""
        error_msg = ""

        try:
            console.print("  [dim]⏳ Finance Analyst generating document...[/dim]")
            # Use persona.system_prompt as system; keep prompt as user content
            content  = _call_llm(
                prompt,
                persona.system_prompt,
                model=model,
                backend=backend,
            )
            duration = round(time.time() - start_ts, 2)
            console.print(f"  [green]✅ Generated {len(content)} chars in {duration}s[/green]")
        except Exception as e:
            error_msg = str(e)
            duration  = round(time.time() - start_ts, 2)
            console.print(f"  [red]❌ Finance LLM call failed after {duration}s: {e}[/red]")
            content = f"""# Finance Document

**Request:** {request}

**Status:** Document generation failed — LLM unavailable.

**Error:** {error_msg}

**Action required:** Please regenerate or complete manually.
"""

        # ── Write to output dir ───────────────────────────────────
        output_dir    = state.get("output_dir") or state.get("project_path", "output")
        files_written: List[str] = []
        try:
            files_written = _write_finance_doc(content, output_dir, request)
            console.print(f"  [cyan]📄 Written to: {files_written}[/cyan]")
        except Exception as e:
            console.print(f"  [yellow]⚠️  Could not write finance doc: {e}[/yellow]")

        # ── RL logging ────────────────────────────────────────────
        try:
            from core.run_logger import NodeExperienceLogger
            NodeExperienceLogger.record(
                run_id   = state.get("run_id", ""),
                node     = "finance",
                model    = model,
                prompt   = prompt,
                response = content,
                domain   = state.get("domain", "finance"),
                category = state.get("request_category", "finance"),
                persona  = persona.role_id,
                inference_time_s = duration,
            )
        except Exception:
            pass

        return {
            "coder_output":      content,          # compliance_reviewer reads this
            "plan":              content[:2000],   # summary for state visibility
            "files_written":     state.get("files_written", []) + files_written,
            "current_agent":     persona.role_id,
            "current_department": persona.department,
            "done":              False,            # compliance_reviewer decides done
            **({"errors": state.get("errors", []) + [error_msg]} if error_msg else {}),
        }
    finally:
        release_agent_slot(agent_name)
