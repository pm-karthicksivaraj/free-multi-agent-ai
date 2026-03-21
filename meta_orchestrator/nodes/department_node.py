# meta_orchestrator/nodes/department_node.py — v1.0
# Single reusable node powering ALL 17 department nodes.
# Thin wrappers at bottom: marketing_node, sales_node, etc.
from __future__ import annotations

import json
import os
import sys
import time
import urllib.error
import urllib.request
from typing import Any, Dict

_HERE = os.path.dirname(os.path.abspath(__file__))
_ROOT = os.path.normpath(os.path.join(_HERE, "..", ".."))
for _p in [_ROOT, os.path.join(_ROOT, "meta_orchestrator")]:
    if _p not in sys.path:
        sys.path.insert(0, _p)

from rich.console import Console
from rich.panel import Panel

from core.config import (
    OLLAMA_BASE_URL, LM_STUDIO_BASE_URL, LM_STUDIO_API_KEY,
    MODEL_PROFILES,
)
from meta_orchestrator.persona_manager import select_department_persona
from memory.clawvault import (
    init_vault, save_checkpoint, store_lesson, store_handoff,
)

console = Console()

# Department → model profile key (from your config.py MODEL_PROFILES)
DEPT_MODEL_MAP: Dict[str, str] = {
    "marketing":                   "marketing",
    "sales":                       "marketing",
    "product":                     "product",
    "hr":                          "marketing",
    "documentation":               "doc",
    "documentation_training":      "doc",
    "security":                    "security",
    "finance":                     "planner",
    "accounting":                  "planner",
    "customer_success":            "marketing",
    "helpdesk_support":            "doc",
    "it_management":               "planner",
    "network_connectivity":        "coder",
    "infrastructure_operations":   "coder",
    "devops_platform_engineering": "coder",
    "data_databases":              "coder",
    "applications_engineering":    "coder",
}


def _call_lmstudio(
    model: str, system: str, prompt: str,
    temperature: float, timeout: int = 300,
) -> str:
    messages = [
        {"role": "system", "content": system},
        {"role": "user",   "content": prompt},
    ]
    payload = json.dumps({
        "model": model, "messages": messages,
        "temperature": temperature, "max_tokens": 8192,
        "stream": False,
    }).encode()
    req = urllib.request.Request(
        f"{LM_STUDIO_BASE_URL}/v1/chat/completions",
        data=payload, method="POST",
        headers={
            "Content-Type": "application/json",
            "Authorization": f"Bearer {LM_STUDIO_API_KEY}",
        },
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        data = json.loads(resp.read())
    return data["choices"][0]["message"]["content"]


def _call_ollama(
    model: str, system: str, prompt: str,
    temperature: float, timeout: int = 300,
) -> str:
    payload = json.dumps({
        "model": model, "prompt": prompt, "system": system,
        "stream": False,
        "options": {"temperature": temperature, "num_predict": 8192},
    }).encode()
    req = urllib.request.Request(
        f"{OLLAMA_BASE_URL}/api/generate",
        data=payload, method="POST",
        headers={"Content-Type": "application/json"},
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        data = json.loads(resp.read())
    return data.get("response", "")


def run_department_node(
    state:      Dict[str, Any],
    department: str,
    timeout:    int = 300,
) -> Dict[str, Any]:
    """
    Core execution for all department nodes.
    1. Resolve persona  (base + dept_<name>.md overlay)
    2. Pick model from MODEL_PROFILES via DEPT_MODEL_MAP
    3. Call LM Studio or Ollama
    4. Write output file + vault entries
    """
    init_vault()
    persona    = select_department_persona(state, department=department)
    request    = state.get("request", "")
    run_id     = state.get("run_id", "")
    hitl_notes = state.get("hitl_notes", "")

    user_prompt = request
    if hitl_notes:
        user_prompt = (
            f"HUMAN REVIEWER NOTES:\n{hitl_notes}\n\n"
            f"---\nORIGINAL REQUEST:\n{request}"
        )

    # Resolve model profile
    profile_key  = DEPT_MODEL_MAP.get(department, "marketing")
    profile      = MODEL_PROFILES.get(profile_key, MODEL_PROFILES["marketing"])
    model_path   = profile["path"]
    backend      = profile["backend"]   # "lmstudio" or "ollama"

    console.print(Panel(
        f"[bold cyan]🏢 {persona.title}[/bold cyan]  "
        f"[yellow]{department.upper()}[/yellow]\n"
        f"[dim]model: {profile['name']} | "
        f"backend: {backend} | "
        f"sources: {', '.join(persona.prompt_sources)}[/dim]",
        border_style="cyan",
    ))

    start = time.time()
    try:
        if backend == "ollama":
            output = _call_ollama(
                model_path, persona.system_prompt,
                user_prompt, persona.temperature, timeout,
            )
        else:
            output = _call_lmstudio(
                model_path, persona.system_prompt,
                user_prompt, persona.temperature, timeout,
            )

        elapsed = time.time() - start
        console.print(
            f"[green]✅ {persona.title} done in {elapsed:.1f}s[/green]"
        )

        # ── Vault: store lesson ───────────────────────────────
        if output and len(output) > 80:
            store_lesson(
                agent=department, domain=state.get("domain", department),
                lesson=(
                    f"Task completed in {elapsed:.1f}s.\n"
                    f"Model: {profile['name']} ({backend})\n"
                    f"Preview: {output[:300]}"
                ),
                run_id=run_id,
                tags=[department, persona.role_id, backend],
            )

        save_checkpoint(state)

        # ── Write output file ─────────────────────────────────
        output_dir  = state.get("output_dir") or state.get("project_path", "")
        output_file = ""
        if output_dir and output:
            os.makedirs(output_dir, exist_ok=True)
            output_file = os.path.join(output_dir, f"{department}_output.md")
            with open(output_file, "w", encoding="utf-8") as f:
                f.write(f"# {persona.title} Output\n\n{output}\n")

        return {
            f"{department}_output": output,
            "coder_output":          output,       # pipeline compatibility
            "files_written":         [output_file] if output_file else [],
            "current_agent":         persona.role_id,
            "active_persona":        persona.role_id,
            "llm_backend":           backend,
            "last_model":            model_path,
            "done":                  True,
            "errors":                state.get("errors", []),
            "_prompt_sources":       persona.prompt_sources,
        }

    except Exception as e:
        elapsed = time.time() - start
        errmsg  = str(e)
        console.print(f"[red]❌ {persona.title} failed ({elapsed:.1f}s): {errmsg}[/red]")
        store_lesson(
            agent=department, domain=state.get("domain", department),
            lesson=f"FAILURE after {elapsed:.1f}s:\n{errmsg}",
            run_id=run_id, tags=[department, "failure"],
        )
        errs = list(state.get("errors", []))
        errs.append(errmsg)
        return {
            f"{department}_output": f"Error: {errmsg}",
            "done": False, "errors": errs,
        }


# ── Thin wrappers — one per department ───────────────────────
# These are the node functions registered in langgraph_engine.py

def marketing_node(state):             return run_department_node(state, "marketing")
def sales_node(state):                 return run_department_node(state, "sales")
def finance_node(state):               return run_department_node(state, "finance")
def hr_node(state):                    return run_department_node(state, "hr")
def security_node(state):              return run_department_node(state, "security")
def doc_node(state):                   return run_department_node(state, "documentation")
def productmanager_node(state):        return run_department_node(state, "product")
def support_node(state):               return run_department_node(state, "helpdesk_support")
def it_management_node(state):         return run_department_node(state, "it_management")
def network_node(state):               return run_department_node(state, "network_connectivity")
def infra_ops_node(state):             return run_department_node(state, "infrastructure_operations")
def devops_platform_node(state):       return run_department_node(state, "devops_platform_engineering")
def data_db_node(state):               return run_department_node(state, "data_databases")
def accounting_node(state):            return run_department_node(state, "accounting")
def customer_success_node(state):      return run_department_node(state, "customer_success")
def documentation_training_node(state):return run_department_node(state, "documentation_training")
def applications_engineering_node(state): return run_department_node(state, "applications_engineering")
