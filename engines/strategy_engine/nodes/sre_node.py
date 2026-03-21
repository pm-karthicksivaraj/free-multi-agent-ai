# ============================================================
# engines/strategy_engine/nodes/sre_node.py — Site Reliability Engineering
#
# Purpose:
# - SLO/SLI/SLA definition
# - Incident management
# - Observability setup
# - Runbook creation
# - Capacity planning
# ============================================================

from __future__ import annotations

import os
import sys
import traceback
from meta_orchestrator.persona_manager import select_department_persona

_NODE_DIR = os.path.dirname(os.path.abspath(__file__))
_PROJECT_ROOT = os.path.abspath(os.path.join(_NODE_DIR, "..", "..", ".."))
if _PROJECT_ROOT not in sys.path:
    sys.path.insert(0, _PROJECT_ROOT)

try:
    from model_manager import switch_for_agent
    from core.progress_display import NodeProgress
    from meta_orchestrator.state import BuildState, compute_error_hash
    from meta_orchestrator.personas import PERSONAS, Persona
except ImportError:
    def switch_for_agent(r, **kw): pass
    
    class NodeProgress:
        def __init__(self, *a, **k): pass
        def start(self): pass
        def stop(self, *a): pass
    
    from meta_orchestrator.state import BuildState, compute_error_hash


def _get_sre_llm():
    """Delayed import to avoid circular dependencies."""
    try:
        from llm_client import get_llm_for_role
        return get_llm_for_role("planner_pro")
    except ImportError:
        from langchain_openai import ChatOpenAI
        return ChatOpenAI(model="gpt-4", temperature=0.5)


def build_sre_prompt(request: str, state: BuildState) -> str:
    """Build prompt for SRE tasks."""
    persona = PERSONAS.get("sre", Persona())
    
    return f"""{persona.system_prompt}

━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
SITE RELIABILITY ENGINEERING ENGAGEMENT
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

REQUEST: {request}

DELIVERABLES (produce ALL):

1. SERVICE LEVEL OBJECTIVES (SLOs)
   - Service level indicators (SLIs)
   - Target SLOs (availability, latency, etc.)
   - Error budget calculation
   - Measurement approach

2. OBSERVABILITY STACK
   - Metrics to collect
   - Logging strategy
   - Distributed tracing setup
   - Alerting rules

3. INCIDENT MANAGEMENT
   - Incident classification
   - Escalation procedures
   - Communication templates
   - Response playbooks

4. RUNBOOKS
   - Common failure scenarios
   - Diagnostic procedures
   - Remediation steps
   - Verification checks

5. CAPACITY PLANNING
   - Current capacity analysis
   - Growth projections
   - Scaling triggers
   - Resource recommendations

6. CHAOS ENGINEERING (optional)
   - Failure injection scenarios
   - Game day exercises
   - Resilience validation

PROJECT CONTEXT:
- Framework: {state.get('framework', 'N/A')}
- Project Type: {state.get('project_type', 'Web')}

OUTPUT: Comprehensive reliability documentation and configurations.
⛔ FORBIDDEN: Vague SLIs, incomplete runbooks.
✅ DONE WHEN: Actionable reliability framework.
"""


def sre_node(state: BuildState) -> dict:
    from core.model_manager import release_agent_slot
    cfg        = state.get("agent_config")
    agent_name = cfg.agent_name if cfg else "sre"

    try:
        """
        SRE node for reliability engineering.
        """
        persona = select_department_persona(state, department="devops_platform_engineering")
        switch_for_agent("planner_pro")
        
        prog = NodeProgress("sre", persona.role_id or "devops")
        prog.start()
        
        project_path = state.get("output_dir") or state.get("project_path", "")
        request = state.get("request", "")
        iteration = int(state.get("iteration", 0))
        
        try:
            llm = _get_sre_llm()
            prompt = build_sre_prompt(request, state)
            
            response = llm.invoke(prompt)
            content = response.content.strip() if hasattr(response, "content") else str(response).strip()
            
            files_written = []
            
            output_files = [
                ("sre/slo.md", content),
                ("sre/runbook.md", "# Runbook\n\n" + (content.split("4. RUNBOOKS")[1].split("5.")[0] if "4. RUNBOOKS" in content else content)),
                ("sre/incident_response.md", "# Incident Response\n\n" + (content.split("3. INCIDENT")[1].split("4.")[0] if "3. INCIDENT" in content else "")),
                ("sre/monitoring.yaml", "# Monitoring Configuration\n# Placeholder - implement based on your stack"),
            ]
            
            for filename, file_content in output_files:
                if file_content and file_content.strip():
                    filepath = os.path.join(project_path, filename)
                    try:
                        os.makedirs(os.path.dirname(filepath), exist_ok=True)
                        with open(filepath, "w", encoding="utf-8") as f:
                            f.write(file_content.strip())
                        files_written.append(filepath)
                    except Exception as write_err:
                        print(f"[WARN] Could not write {filename}: {write_err}")
            
            prog.stop("✅ SRE completed", "green")

            # ── Phase 5: persist artifacts + record outcome ────────
            try:
                from meta_orchestrator.memory.artifacts import save_artifacts
                from meta_orchestrator.memory.agents import record_task_outcome
                _project_id = state.get("run_id") or state.get("project_id", "unknown")
                _active_id  = state.get("active_task_id", "")
                if files_written and _active_id:
                    save_artifacts(_project_id, _active_id, files_written, kind="config")
                record_task_outcome(agent_name, success=True)
            except Exception:
                pass
            # ──────────────────────────────────────────────────────
            
            return {
                "sre_output": content[:4000],
                "reliability_output": content[:4000],
                "files_written": state.get("files_written", []) + files_written,                
                "current_agent":      persona.role_id,         # was hardcoded "sre"
                "current_department": persona.department,       # ADD THIS
                "iteration": iteration,
            }
            
        except Exception as e:
            error_msg = str(e)
            traceback.print_exc()
            prog.stop(f"❌ SRE failed: {error_msg}", "red")

            # ── Phase 5: record failure ────────────────────────────
            try:
                from meta_orchestrator.memory.agents import record_task_outcome
                record_task_outcome(agent_name, success=False)
            except Exception:
                pass
            # ──────────────────────────────────────────────────────
            
            return {
                "sre_output": f"Error: {error_msg}",
                "errors": [error_msg],
                "current_agent":      persona.role_id,         # was hardcoded "sre"
                "current_department": persona.department,       # ADD THIS
            }
    finally:
        release_agent_slot(agent_name)


def support_node(state: BuildState) -> dict:
    """
    Support engineering node for troubleshooting and documentation.
    """
    switch_for_agent("debug")
    
    prog = NodeProgress("senior_support", "support")
    prog.start()
    
    project_path = state.get("output_dir") or state.get("project_path", "")
    request = state.get("request", "")
    iteration = int(state.get("iteration", 0))
    
    try:
        persona = PERSONAS.get("senior_support", Persona())
        
        prompt = f"""{persona.system_prompt}

━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
SUPPORT ENGINEERING ENGAGEMENT
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

REQUEST: {request}

DELIVERABLES:

1. TROUBLESHOOTING GUIDE
   - Common issues and solutions
   - Diagnostic procedures
   - Escalation criteria

2. KNOWLEDGE BASE ARTICLES
   - FAQ documentation
   - How-to guides
   - Known issues

3. SUPPORT PROCEDURES
   - Ticket handling workflow
   - SLA definitions
   - Communication templates

4. MONITORING ALERTS
   - Alert definitions
   - Response procedures
   - Documentation links

OUTPUT: Support documentation and troubleshooting guides.
"""
        
        llm = _get_sre_llm()
        response = llm.invoke(prompt)
        content = response.content.strip() if hasattr(response, "content") else str(response).strip()
        
        files_written = []
        output_files = [
            ("support/troubleshooting.md", content),
            ("support/knowledge_base.md", content),
        ]
        
        for filename, file_content in output_files:
            if file_content:
                filepath = os.path.join(project_path, filename)
                try:
                    os.makedirs(os.path.dirname(filepath), exist_ok=True)
                    with open(filepath, "w", encoding="utf-8") as f:
                        f.write(file_content.strip())
                    files_written.append(filepath)
                except Exception as write_err:
                    print(f"[WARN] Could not write {filename}: {write_err}")
        
        prog.stop("✅ Support documentation completed", "green")
        
        return {
            "support_output": content[:4000],
            "files_written": state.get("files_written", []) + files_written,
            "current_agent": "senior_support",
            "iteration": iteration,
        }
        
    except Exception as e:
        error_msg = str(e)
        traceback.print_exc()
        prog.stop(f"❌ Support failed: {error_msg}", "red")
        
        return {
            "support_output": f"Error: {error_msg}",
            "errors": [error_msg],
            "current_agent": "senior_support",
        }


__all__ = ["sre_node", "support_node", "build_sre_prompt"]