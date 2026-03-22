# ============================================================
# meta_orchestrator/langgraph_runner.py
#
# Runs session-level planning nodes once before per-task coding.
# Supports current strategy_engine node locations:
#   product_node
#   architect_node
#   planner_node
# ============================================================
from __future__ import annotations

import os
import re
import sys
from typing import Any, Dict, List

_HERE         = os.path.dirname(os.path.abspath(__file__))
_PROJECT_ROOT = os.path.abspath(os.path.join(_HERE, ".."))
for _p in (_PROJECT_ROOT, _HERE):
    if _p not in sys.path:
        sys.path.insert(0, _p)


def _log(msg: str) -> None:
    try:
        from core.utils import log_to_file
        log_to_file(f"[langgraph_runner] {msg}")
    except Exception:
        pass


def run_pipeline_nodes(
    nodes: List[str],
    request: str,
    dept: str,
    model: str,
    blackboard: Any,
) -> Dict[str, Any]:
    """
    Run selected planning nodes once at session level and store
    their outputs back into the blackboard.
    """
    state = _build_initial_state(
        nodes=nodes,
        request=request,
        dept=dept,
        model=model,
        blackboard=blackboard,
    )

    node_map = {
        "product": _load_node(
            "engines.strategy_engine.nodes.product_node",
            "product_node",
        ),
        "architect": _load_node(
            "engines.strategy_engine.nodes.architect_node",
            "architect_node",
        ),
        "planner": _load_node(
            "engines.strategy_engine.nodes.planner_node",
            "planner_node",
        ),
    }

    _log(f"session pipeline start | dept={dept} nodes={nodes}")

    for node_name in nodes:
        fn = node_map.get(node_name)
        if not fn:
            _log(f"node not found: {node_name}")
            continue
        try:
            _log(f"running node: {node_name}")
            result = fn(state)
            if isinstance(result, dict):
                state.update(result)
            _log(f"node complete: {node_name}")
        except Exception as e:
            _log(f"node failed: {node_name} | {e}")

    _write_to_blackboard(state, blackboard)

    _log("session pipeline end")
    return state


def _build_initial_state(
    nodes: List[str],
    request: str,
    dept: str,
    model: str,
    blackboard: Any,
) -> Dict[str, Any]:
    package_name = _extract_package_name(request)

    framework = "Generic"
    language  = ""
    platform  = "generic"

    if dept == "flutter":
        framework = "Flutter"
        language  = "Dart"
        platform  = "iOS + Android"
    elif dept == "python":
        framework = "Python"
        language  = "Python"
        platform  = "server"
    elif dept == "javascript":
        framework = "JavaScript"
        language  = "JavaScript"
        platform  = "web"

    session_id = ""
    persona_id = ""
    rubric_path = ""

    try:
        if blackboard and hasattr(blackboard, "meta"):
            session_id  = getattr(blackboard.meta, "session_id", "") or ""
            persona_id  = getattr(blackboard.meta, "persona_id", "") or ""
            rubric_path = getattr(blackboard.meta, "rubric_path", "") or ""
    except Exception:
        pass

    return {
        "request": request,
        "domain": dept,
        "dept": dept,
        "project_type": dept,
        "framework": framework,
        "framework_used": framework,
        "language": language,
        "platform": platform,
        "complexity": "medium",
        "target_audience": "general users",
        "package_name": package_name,
        "pipeline": nodes,
        "iteration": 0,
        "output_dir": "",
        "project_path": "",
        "output": "",
        "prd": "",
        "architecture": "",
        "arch": "",
        "design": "",
        "plan": "",
        "checklist": [],
        "required_files": [],
        "artifacts": [],
        "warnings": [],
        "run_id": session_id,
        "session_id": session_id,
        "chat_session_id": session_id,
        "interactive_mode": False,
        "persona_id": persona_id,
        "rubric_path": rubric_path,
        "agent_config": {
            "model": model,
            "dept": dept,
            "persona_id": persona_id,
        },
        "project": {
            "id": session_id,
        },
    }


def _extract_package_name(request: str) -> str:
    m = re.search(r"package name:\s*([a-zA-Z0-9_.]+)", request, re.I)
    if m:
        return m.group(1).strip()
    return ""


def _load_node(module_path: str, fn_name: str):
    try:
        import importlib
        mod = importlib.import_module(module_path)
        fn = getattr(mod, fn_name, None)
        if callable(fn):
            return fn
    except Exception as e:
        _log(f"_load_node failed | {module_path}.{fn_name} | {e}")
    return None


def _write_to_blackboard(state: Dict[str, Any], blackboard: Any) -> None:
    if not blackboard:
        return

    try:
        values = {
            "session_plan_state": state,
            "session_prd": state.get("prd", ""),
            "session_arch": state.get("arch", "") or state.get("architecture", ""),
            "session_architecture": state.get("architecture", "") or state.get("arch", ""),
            "session_design": state.get("design", ""),
            "session_plan": state.get("plan", ""),
            "session_checklist": state.get("checklist", []),
            "session_required_files": state.get("required_files", []),
            "session_output": state.get("output", ""),
        }

        if hasattr(blackboard, "set") and callable(getattr(blackboard, "set")):
            for k, v in values.items():
                blackboard.set(k, v)
        else:
            if not hasattr(blackboard, "shared_context") or blackboard.shared_context is None:
                blackboard.shared_context = {}
            blackboard.shared_context.update(values)

        _log("_write_to_blackboard: done")
    except Exception as e:
        _log(f"_write_to_blackboard failed (non-fatal): {e}")
