#engines/strategy_engine/nodes/project_reader_node.py
from typing import Any, Dict
from meta_orchestrator.state import BuildState

def project_reader_node(state: BuildState) -> Dict[str, Any]:
    """
    EXISTING PROJECT: scan codebase and build project_context.
    For now, just stub with the path.
    """
    project_path = state.get("project_path") or state.get("output_dir") or ""
    context = {
        "project_path": project_path,
        "health_score": 50,
        "issues": ["project_reader_node stub not implemented yet"],
        "tech_stack": state.get("framework") or state.get("projecttype"),
        "existing_files": [],
    }
    state["project_context"] = context
    state["project_mode"] = state.get("project_mode", "existing")
    if project_path:
        state["project_path"] = project_path
    return state
