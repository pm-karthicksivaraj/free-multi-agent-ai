# ============================================================
# engines/strategy_engine/nodes/devops_node.py — DevOps & Infrastructure
#
# Purpose:
# - CI/CD pipeline design
# - Infrastructure as Code
# - Container orchestration
# - Deployment automation
# ============================================================

from __future__ import annotations

import os
import sys
import traceback

from core.model_manager import release_agent_slot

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


def _get_devops_llm():
    """Delayed import to avoid circular dependencies."""
    try:
        from llm_client import get_llm_for_role
        return get_llm_for_role("heavy_coder")
    except ImportError:
        from langchain_openai import ChatOpenAI
        return ChatOpenAI(model="gpt-4", temperature=0.4)


def build_devops_prompt(request: str, state: BuildState) -> str:
    """Build prompt for DevOps tasks."""
    persona = PERSONAS.get("senior_devops", Persona())
    
    return f"""{persona.system_prompt}

━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
DEVOPS ENGINEERING ENGAGEMENT
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

REQUEST: {request}

DELIVERABLES (produce ALL):

1. CI/CD PIPELINE
   - Pipeline configuration (GitHub Actions/GitLab CI/Jenkins)
   - Build stages and jobs
   - Test integration
   - Deployment stages

2. CONTAINERIZATION
   - Dockerfile(s)
   - Docker Compose (if applicable)
   - Container registry setup
   - Multi-stage builds

3. KUBERNETES (if applicable)
   - Deployment manifests
   - Service definitions
   - ConfigMaps and Secrets
   - Ingress configuration

4. INFRASTRUCTURE AS CODE
   - Terraform configuration
   - Resource definitions
   - State management
   - Module structure

5. DEPLOYMENT AUTOMATION
   - Deployment scripts
   - Rollback procedures
   - Blue/green or canary strategy
   - Environment configuration

6. MONITORING & LOGGING
   - Health checks
   - Log aggregation
   - Alerting rules
   - Dashboard definitions

PROJECT CONTEXT:
- Framework: {state.get('framework', 'N/A')}
- Project Type: {state.get('project_type', 'Web')}

OUTPUT: Working infrastructure code with documentation.
⛔ FORBIDDEN: Placeholder configs, incomplete pipelines.
✅ DONE WHEN: Complete, deployable infrastructure.
"""
from meta_orchestrator.persona_manager import select_department_persona


def devops_node(state: BuildState) -> dict:
    from core.model_manager import release_agent_slot
    cfg        = state.get("agent_config")
    agent_name = cfg.agent_name if cfg else "devops_engineer"

    try:
        """
        DevOps node for CI/CD, containers, and infrastructure.
        """
        persona = select_department_persona(state, department="devops_platform_engineering")
        switch_for_agent("heavy_coder")
        
        prog = NodeProgress("senior_devops", persona.role_id or "devops")

        prog.start()
        
        project_path = state.get("output_dir") or state.get("project_path", "")
        request = state.get("request", "")
        iteration = int(state.get("iteration", 0))
        
        try:
            llm = _get_devops_llm()
            prompt = build_devops_prompt(request, state)
            
            response = llm.invoke(prompt)
            content = response.content.strip() if hasattr(response, "content") else str(response).strip()
            
            files_written = []
            
            output_files = [
                ("Dockerfile", content),
                ("docker-compose.yml", content),
                (".github/workflows/ci.yml", content),
                ("deploy/README.md", content),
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
            
            prog.stop("✅ DevOps completed", "green")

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
                "devops_output": content[:4000],
                "files_written": state.get("files_written", []) + files_written,
                "current_agent":      persona.role_id,        # was hardcoded "senior_devops"
                "current_department": persona.department,      # ADD THIS
                "iteration": iteration,
            }

        except Exception as e:
            error_msg = str(e)
            traceback.print_exc()
            prog.stop(f"❌ DevOps failed: {error_msg}", "red")

            # ── Phase 5: record failure ────────────────────────────
            try:
                from meta_orchestrator.memory.agents import record_task_outcome
                record_task_outcome(agent_name, success=False)
            except Exception:
                pass
            # ──────────────────────────────────────────────────────

            return {
                "devops_output": f"Error: {error_msg}",
                "errors": [error_msg],
                "current_agent":      persona.role_id,         # was hardcoded "senior_devops"
                "current_department": persona.department,       # ADD THIS
            }

    finally:
        release_agent_slot(agent_name)

__all__ = ["devops_node", "build_devops_prompt"]
