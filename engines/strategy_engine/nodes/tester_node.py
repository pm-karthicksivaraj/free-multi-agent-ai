# ============================================================
# engines/strategy_engine/nodes/tester_node.py — Testing Node
# Generates and runs tests for the project
# ============================================================

from __future__ import annotations
import sys
import os
import subprocess

from core.model_manager import release_agent_slot
from meta_orchestrator.persona_manager import select_department_persona
from meta_orchestrator.task_engine import (
    tasks_from_dicts,
    tasks_to_dicts,
    mark_done,
    mark_failed,
)


_NODE_DIR = os.path.dirname(os.path.abspath(__file__))
_PROJECT_ROOT = os.path.abspath(os.path.join(_NODE_DIR, "..", "..", ".."))
if _PROJECT_ROOT not in sys.path:
    sys.path.insert(0, _PROJECT_ROOT)

try:
    from meta_orchestrator.state import BuildState
    from model_manager import switch_for_agent
    from core.progress_display import NodeProgress
except ImportError:
    from meta_orchestrator.state import BuildState
    def switch_for_agent(r, **kw): pass
    class NodeProgress:
        def __init__(self, *a, **k): pass
        def start(self): pass
        def stop(self, *a): pass


def tester_node(state: BuildState) -> dict:
    from core.model_manager import release_agent_slot
    cfg        = state.get("agent_config")
    agent_name = cfg.agent_name if cfg else "tester"

    result: dict = {}

    try:
        """
        Generate and run tests for the project.
        """
        project_path = state.get("output_dir") or state.get("project_path", "")
        framework    = state.get("framework", "").lower()

        persona = select_department_persona(state, department="applications_engineering")
        switch_for_agent("tester")

        prog = NodeProgress("tester", persona.role_id or "qa")
        prog.start()

        test_results: list[str] = []
        test_passed = 0
        test_failed = 0

        try:
            if "flutter" in framework:
                test_cmd = ["flutter", "test"]
                if os.path.exists(project_path):
                    proc = subprocess.run(
                        test_cmd,
                        cwd=project_path,
                        capture_output=True,
                        text=True,
                        timeout=120,
                    )
                    test_output = proc.stdout + proc.stderr
                    # crude counts; good enough for now
                    test_passed = test_output.count("passed") if "passed" in test_output else 0
                    test_failed = test_output.count("failed") if "failed" in test_output else 0
                    test_results.append(test_output[:2000])
            elif "python" in framework or "fastapi" in framework:
                test_cmd = ["pytest", "-v", "--tb=short"]
                if os.path.exists(project_path):
                    proc = subprocess.run(
                        test_cmd,
                        cwd=project_path,
                        capture_output=True,
                        text=True,
                        timeout=120,
                    )
                    test_output = proc.stdout + proc.stderr
                    test_results.append(test_output[:2000])
            else:
                test_results.append(f"No test framework detected for: {framework}")

            status = "green" if test_failed == 0 else "yellow"
            prog.stop(f"✅ Tests: {test_passed} passed, {test_failed} failed", status)

            result = {
                "current_agent":      persona.role_id,
                "current_department": persona.department,
                "tester_output":  "\n".join(test_results)[:4000],
                "test_passed":    test_passed,
                "test_failed":    test_failed,
                "framework_used": "LangGraph/tester",
                "errors":         state.get("errors", []),
                "done":           test_failed == 0,
            }

        except subprocess.TimeoutExpired:
            prog.stop("⚠️ Tests timed out", "yellow")
            result = {
                "current_agent":      persona.role_id,
                "current_department": persona.department,
                "tester_output":  "Test execution timed out",
                "test_passed":    0,
                "test_failed":    0,
                "errors":         (state.get("errors", []) + ["Test timeout"]),
                "framework_used": "LangGraph/tester",
                "done":           False,
            }
        except Exception as e:
            prog.stop(f"❌ Testing failed: {e}", "red")
            result = {
                "current_agent":      persona.role_id,
                "current_department": persona.department,
                "tester_output":  f"Error: {e}",
                "errors":         (state.get("errors", []) + [str(e)]),
                "framework_used": "LangGraph/tester",
                "done":           False,
            }

        # Phase 4: update Task DAG
        try:
            tasks_raw = state.get("tasks", [])
            active_id = state.get("active_task_id")
            if tasks_raw and active_id:
                tasks = tasks_from_dicts(tasks_raw)
                for t in tasks:
                    if t.id == active_id:
                        if result.get("done"):
                            mark_done(t, agent_name, artifact_paths=[])
                        else:
                            errs = result.get("errors") or []
                            if isinstance(errs, list) and errs:
                                err_msg = str(errs[0])
                            elif isinstance(errs, str):
                                err_msg = errs
                            else:
                                err_msg = "tester_node error"
                            mark_failed(t, err_msg, agent_name)
                        break
                state["tasks"] = tasks_to_dicts(tasks)
        except Exception:
            pass

                # Phase 5: persist artifacts + agent outcome
        try:
            from meta_orchestrator.memory.artifacts import save_artifacts
            from meta_orchestrator.memory.agents import record_task_outcome

            project_id = state.get("run_id") or state.get("project_id", "unknown")
            active_id  = state.get("active_task_id", "")
            written    = result.get("files_written") or []
            succeeded  = result.get("build_status") not in (
                "debug_error", "debug_stuck", "max_iter_reached"
            )

            if written and active_id:
                save_artifacts(
                    project_id = project_id,
                    task_id    = active_id,
                    paths      = written,
                    kind       = "test",   # use "doc" in doc_node
                )

            record_task_outcome(agent_name, success=succeeded)

        except Exception:
            pass  # never break main flow


        return result

    finally:
        release_agent_slot(agent_name)


__all__ = ["tester_node"]
