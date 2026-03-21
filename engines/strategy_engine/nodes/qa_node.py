# ============================================================
# engines/strategy_engine/nodes/qa_node.py — QA & Testing Node
#
# Purpose:
# - Test planning and strategy
# - Test case generation
# - Quality metrics
# - Manual testing guidance
# ============================================================

from __future__ import annotations

import os
import sys
import traceback

from engines.strategy_engine.nodes.router_node import release_agent_slot
from meta_orchestrator.persona_manager import select_department_persona

_NODE_DIR = os.path.dirname(os.path.abspath(__file__))
_PROJECT_ROOT = os.path.abspath(os.path.join(_NODE_DIR, "..", "..", ".."))
if _PROJECT_ROOT not in sys.path:
    sys.path.insert(0, _PROJECT_ROOT)

try:
    from model_manager import switch_for_agent
    from progress_display import NodeProgress
    from meta_orchestrator.state import BuildState, compute_error_hash
    from personas import PERSONAS, Persona
except ImportError:
    def switch_for_agent(r, **kw): pass
    
    class NodeProgress:
        def __init__(self, *a, **k): pass
        def start(self): pass
        def stop(self, *a): pass
    
    from meta_orchestrator.state import BuildState, compute_error_hash


def _get_qa_llm():
    """Delayed import to avoid circular dependencies."""
    try:
        from llm_client import get_llm_for_role
        return get_llm_for_role("review_pro")
    except ImportError:
        from langchain_openai import ChatOpenAI
        return ChatOpenAI(model="gpt-4", temperature=0.5)


def build_qa_prompt(request: str, state: BuildState) -> str:
    """Build prompt for QA testing tasks."""
    persona = PERSONAS.get("senior_qa", Persona())
    
    return f"""{persona.system_prompt}

━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
QA TEST PLANNING ENGAGEMENT
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

REQUEST: {request}

DELIVERABLES (produce ALL):

1. TEST STRATEGY
   - Testing scope and objectives
   - Test levels (unit, integration, e2e)
   - Risk-based testing approach
   - Entry/exit criteria

2. TEST PLAN
   - Test environment requirements
   - Test data requirements
   - Tools and frameworks
   - Timeline and resources

3. TEST CASES
   - Functional test cases (organized by feature)
   - Edge cases and boundary conditions
   - Negative test scenarios
   - Format: ID | Description | Steps | Expected Result

4. QUALITY METRICS
   - Test coverage targets
   - Defect density thresholds
   - Pass/fail criteria
   - Quality gates

5. RISK ASSESSMENT
   - High-risk areas
   - Mitigation strategies
   - Test priority matrix

PROJECT CONTEXT:
- Framework: {state.get('framework', 'N/A')}
- Validate Command: {state.get('validate_cmd', 'N/A')}
- Test Command: {state.get('test_cmd', 'N/A')}

OUTPUT FORMAT: Markdown with organized test documentation.
⛔ FORBIDDEN: Placeholder test cases, vague strategies.
✅ DONE WHEN: Complete test plan with actionable test cases.
"""


def qa_node(state: BuildState) -> dict:
    from core.model_manager import release_agent_slot
    cfg        = state.get("agent_config")
    agent_name = cfg.agent_name if cfg else "qa_node"

    try:
        """
        QA node for test planning and strategy.
        """
        persona = select_department_persona(state, department="applications_engineering")
        switch_for_agent("review_pro")
        
        prog = NodeProgress("senior_qa", persona.role_id or "qa")
        prog.start()
        
        project_path = state.get("output_dir") or state.get("project_path", "")
        request = state.get("request", "")
        iteration = int(state.get("iteration", 0))
        
        try:
            llm = _get_qa_llm()
            prompt = build_qa_prompt(request, state)
            
            response = llm.invoke(prompt)
            content = response.content.strip() if hasattr(response, "content") else str(response).strip()
            
            files_written = []
            
            output_files = [
                ("qa/test_plan.md", content),
                ("qa/test_cases.md", "# Test Cases\n\n" + (content.split("3. TEST CASES")[1].split("4.")[0] if "3. TEST CASES" in content else content)),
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
            
            prog.stop("✅ QA planning completed", "green")
            
            return {
                "qa_output": content[:4000],
                "test_output": content[:4000],
                "files_written": state.get("files_written", []) + files_written,
                "current_agent": "senior_qa",
                "current_agent":      persona.role_id,         # was hardcoded "senior_qa"
                "current_department": persona.department,       # ADD THIS
                "iteration": iteration,
            }
            
        except Exception as e:
            error_msg = str(e)
            traceback.print_exc()
            prog.stop(f"❌ QA planning failed: {error_msg}", "red")
            
            return {
                "qa_output": f"Error: {error_msg}",
                "errors": [error_msg],
                "current_agent":      persona.role_id,         # was hardcoded "senior_qa"
                "current_department": persona.department,       # ADD THIS
                
            }
    finally:
        release_agent_slot(agent_name)


__all__ = ["qa_node", "build_qa_prompt"]
