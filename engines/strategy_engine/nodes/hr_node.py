# ============================================================
# engines/strategy_engine/nodes/hr_node.py — Senior HR & Talent Manager
# Role: Senior HR Business Partner & Talent Manager (10+ years)
# Handles: Job descriptions, onboarding, team structure, performance
# ============================================================

from __future__ import annotations

import os
import sys
import traceback

from engines.strategy_engine.nodes.router_node import release_agent_slot

# Project root setup (same as other nodes)
_NODE_DIR = os.path.dirname(os.path.abspath(__file__))
_PROJECT_ROOT = os.path.abspath(os.path.join(_NODE_DIR, "..", "..", ".."))
if _PROJECT_ROOT not in sys.path:
    sys.path.insert(0, _PROJECT_ROOT)

try:
    from model_manager import switch_for_agent
    from core.progress_display import NodeProgress
    from meta_orchestrator.state import BuildState
except ImportError:
    def switch_for_agent(r): pass
    class NodeProgress:
        def __init__(self, *a, **k): pass
        def start(self): pass
        def stop(self, *a): pass
    from meta_orchestrator.state import BuildState

from meta_orchestrator.persona_manager import select_department_persona

def hr_node(state: BuildState) -> dict:
    from core.model_manager import release_agent_slot
    cfg        = state.get("agent_config")
    agent_name = cfg.agent_name if cfg else "hr_manager"

    try:
        # Resolve HR persona (department_human_resources.md)
        persona = select_department_persona(state, department="human_resources")

        switch_for_agent("hr")

        prog = NodeProgress("hr", persona.role_id or "hr")
        prog.start()

        project_path = state.get("output_dir") or state.get("project_path", "")
        request      = state.get("request", "")
        iteration    = int(state.get("iteration", 0))

        try:
            prompt = f"""You are a Senior HR Business Partner & Talent Manager with 10+ years of experience in fast-growing IT companies.

Client/Project Context:
{request}

Create the following HR deliverables:
1. Detailed Job Description for the required role(s)
2. Team Structure & Reporting Lines
3. Onboarding Plan (30-60-90 days)
4. Interview Questions + Evaluation Rubric
5. Offer Letter Template (with salary range)

Output in professional, ready-to-use Markdown format.
"""

            # TODO: replace with real LLM call using persona.system_prompt
            content = (
                "# HR Deliverables for Project\n\n"
                f"**Role:** Senior {request[:50]}...\n\n"
                "HR documents generated."
            )

            files: list[str] = []
            for name in ["job_description.md", "team_structure.md", "onboarding_plan.md"]:
                path = os.path.join(project_path, name)
                with open(path, "w", encoding="utf-8") as f:
                    f.write(content)
                files.append(path)

            prog.stop("✅ HR deliverables created", "green")

            return {
                "hr_output":         content[:4000],
                "files_written":     state.get("files_written", []) + files,
                "current_agent":     persona.role_id,
                "current_department": persona.department,
                "iteration":         iteration,
            }

        except Exception as e:
            prog.stop("❌ HR node failed", "red")
            return {
                "hr_output":         f"Error: {e}",
                "errors":            [str(e)],
                "current_agent":     "hr",
                "current_department": "human_resources",
            }

        finally:
            pass
    finally:
        release_agent_slot(agent_name)
