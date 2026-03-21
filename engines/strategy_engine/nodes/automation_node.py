# ============================================================
# engines/strategy_engine/nodes/automation_node.py — Test Automation
#
# Purpose:
# - Test automation framework design
# - Automated test script generation
# - CI/CD test integration
# - Performance test scripts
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


def _get_automation_llm():
    """Delayed import to avoid circular dependencies."""
    try:
        from llm_client import get_llm_for_role
        return get_llm_for_role("heavy_coder")
    except ImportError:
        from langchain_openai import ChatOpenAI
        return ChatOpenAI(model="gpt-4", temperature=0.4)


def build_automation_prompt(request: str, state: BuildState) -> str:
    """Build prompt for test automation tasks."""
    persona = PERSONAS.get("automation_engineer", Persona())
    framework = state.get("framework", "").lower()
    
    # Detect testing framework
    test_framework = "playwright"
    if "cypress" in request.lower():
        test_framework = "cypress"
    elif "selenium" in request.lower():
        test_framework = "selenium"
    elif "jest" in request.lower() or "react" in framework:
        test_framework = "jest + testing library"
    elif "pytest" in request.lower() or "python" in framework:
        test_framework = "pytest"
    
    return f"""{persona.system_prompt}

━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
TEST AUTOMATION ENGAGEMENT
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

REQUEST: {request}

TARGET FRAMEWORK: {test_framework}

DELIVERABLES (produce ALL):

1. TEST FRAMEWORK SETUP
   - Package dependencies
   - Configuration files
   - Directory structure
   - Page Object Model (if applicable)

2. TEST UTILITIES
   - Helper functions
   - Fixtures and hooks
   - Test data generators
   - Custom assertions

3. AUTOMATED TEST SUITE
   - Smoke tests
   - Critical path tests
   - Integration tests
   - Edge case coverage

4. CI/CD INTEGRATION
   - Pipeline configuration
   - Test execution scripts
   - Report generation
   - Artifact handling

5. BEST PRACTICES
   - Naming conventions
   - Test organization
   - Maintenance guidelines
   - Documentation

PROJECT CONTEXT:
- Framework: {state.get('framework', 'N/A')}
- Test Command: {state.get('test_cmd', 'npm test')}

OUTPUT: Working test code with configuration.
⛔ FORBIDDEN: Placeholder tests, incomplete setup.
✅ DONE WHEN: Complete runnable test suite.
"""


def automation_node(state: BuildState) -> dict:
    
    from core.model_manager import release_agent_slot
    cfg        = state.get("agent_config")
    agent_name = cfg.agent_name if cfg else "automation_engineer"

    try:
    
        """
        Test automation node for framework design and test generation.
        """
        switch_for_agent("heavy_coder")
        
        prog = NodeProgress("automation_engineer", "qa")
        prog.start()
        
        project_path = state.get("output_dir") or state.get("project_path", "")
        request = state.get("request", "")
        iteration = int(state.get("iteration", 0))
        
        try:
            llm = _get_automation_llm()
            prompt = build_automation_prompt(request, state)
            
            response = llm.invoke(prompt)
            content = response.content.strip() if hasattr(response, "content") else str(response).strip()
            
            files_written = []
            
            # Determine output files based on framework
            framework = state.get("framework", "").lower()
            request_lower = request.lower()
            
            if "cypress" in request_lower:
                output_files = [
                    ("cypress.config.ts", content),
                    ("cypress/e2e/spec.cy.ts", content),
                ]
            elif "playwright" in request_lower or "playwright" not in request_lower:
                output_files = [
                    ("playwright.config.ts", content),
                    ("tests/e2e/spec.ts", content),
                ]
            else:
                output_files = [
                    ("tests/test_suite.py", content),
                    ("tests/conftest.py", content),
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
            
            prog.stop("✅ Test automation completed", "green")

            # ── Phase 5: persist artifacts + record outcome ────────
            try:
                from meta_orchestrator.memory.artifacts import save_artifacts
                from meta_orchestrator.memory.agents import record_task_outcome
                _project_id = state.get("run_id") or state.get("project_id", "unknown")
                _active_id  = state.get("active_task_id", "")
                if files_written and _active_id:
                    save_artifacts(_project_id, _active_id, files_written, kind="test")
                record_task_outcome(agent_name, success=True)
            except Exception:
                pass
            # ──────────────────────────────────────────────────────
            
            return {
                "automation_output": content[:4000],
                "test_output": content[:4000],
                "files_written": state.get("files_written", []) + files_written,
                "current_agent": "automation_engineer",
                "iteration": iteration,
            }
            
        except Exception as e:
            error_msg = str(e)
            traceback.print_exc()
            prog.stop(f"❌ Test automation failed: {error_msg}", "red")

             # ── Phase 5: record failure ────────────────────────────
            try:
                from meta_orchestrator.memory.agents import record_task_outcome
                record_task_outcome(agent_name, success=False)
            except Exception:
                pass
            # ──────────────────────────────────────────────────────
            
            return {
                "automation_output": f"Error: {error_msg}",
                "errors": [error_msg],
                "current_agent": "automation_engineer",
            }
    finally:
        release_agent_slot(agent_name)

def performance_node(state: BuildState) -> dict:
    """
    Performance testing node for load/stress tests.
    """
    switch_for_agent("heavy_coder")
    
    prog = NodeProgress("performance_engineer", "qa")
    prog.start()
    
    project_path = state.get("output_dir") or state.get("project_path", "")
    request = state.get("request", "")
    iteration = int(state.get("iteration", 0))
    
    try:
        persona = PERSONAS.get("performance_engineer", Persona())
        
        prompt = f"""{persona.system_prompt}

━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
PERFORMANCE TESTING ENGAGEMENT
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

REQUEST: {request}

DELIVERABLES:

1. PERFORMANCE TEST PLAN
   - Test objectives and SLAs
   - Load profile design
   - Test scenarios

2. LOAD TEST SCRIPTS
   - JMeter or Gatling scripts
   - User journey simulations
   - Ramp-up strategies

3. MONITORING SETUP
   - Key metrics to collect
   - Alerting thresholds
   - Dashboard configuration

4. ANALYSIS FRAMEWORK
   - Bottleneck identification
   - Optimization recommendations
   - Capacity planning

OUTPUT: Working performance test scripts with documentation.
"""
        
        llm = _get_automation_llm()
        response = llm.invoke(prompt)
        content = response.content.strip() if hasattr(response, "content") else str(response).strip()
        
        files_written = []
        output_files = [
            ("performance/test_plan.md", content),
            ("performance/load_test.js", content),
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
        
        prog.stop("✅ Performance testing completed", "green")
        
        return {
            "performance_output": content[:4000],
            "files_written": state.get("files_written", []) + files_written,
            "current_agent": "performance_engineer",
            "iteration": iteration,
        }
        
    except Exception as e:
        error_msg = str(e)
        traceback.print_exc()
        prog.stop(f"❌ Performance testing failed: {error_msg}", "red")
        
        return {
            "performance_output": f"Error: {error_msg}",
            "errors": [error_msg],
            "current_agent": "performance_engineer",
        }


__all__ = ["automation_node", "performance_node", "build_automation_prompt"]
