from __future__ import annotations

from typing import Any, Dict, List

from engines.strategy_engine.nodes.router_node import release_agent_slot
from meta_orchestrator.state import BuildState
from meta_orchestrator.task_model import Task
from meta_orchestrator.task_engine import (
    update_task_statuses,
    pick_next_task,
    print_task_board,
    tasks_from_dicts,
    tasks_to_dicts,
    mark_in_progress,
)
from meta_orchestrator.agent_registry import get_registry

try:
    from core.utils import log_to_file
except Exception:
    def log_to_file(msg: str) -> None:  # type: ignore
        pass


def task_scheduler_node(state: BuildState) -> Dict[str, Any]:
    from core.model_manager import release_agent_slot
    cfg        = state.get("agent_config")
    agent_name = cfg.agent_name if cfg else "task_scheduler"

    try:
        """
        Scheduler node (COO loop):
        - reads state["tasks"] (list of dicts or empty)
        - updates statuses based on dependencies
        - picks a READY task (if any)
        - assigns an agent via AgentRegistry
        - marks it in_progress
        - prints a CLI task board
        - writes updated tasks + current_task_id back into state
        """
        # 1) Load tasks from state (can be empty)
        tasks_data = state.get("tasks") or []
        tasks: List[Task] = tasks_from_dicts(tasks_data)

        project = state.get("project") or {}
        project_name = project.get("name", "") or state.get("package_name", "")
        project_id   = project.get("id", "")   or state.get("run_id", "")

        log_to_file(f"task_scheduler_node START | project_id={project_id} tasks={len(tasks)}")

        # If no tasks yet, just print and passthrough
        if not tasks:
            print("  🧠 Scheduler: no tasks defined yet — passthrough.")
            state["framework_used"] = "TaskScheduler/v1"
            state["current_task_id"] = ""
            return state

        # 2) Update dependency-based statuses
        update_task_statuses(tasks)

        # 3) Pick next READY task
        next_task = pick_next_task(tasks)
        registry  = get_registry()

        current_task_id = ""
        if next_task:
            # Find candidate agents for this task
            candidates = registry.find_candidates(next_task)
            agent = candidates[0] if candidates else None
            agent_name = agent.name if agent else "unassigned"

            # Mark task in progress and assign agent
            mark_in_progress(next_task, agent_name)
            if agent:
                registry.assign_task(agent.name, next_task.id)

            log_to_file(
                f"task_scheduler_node picked task={next_task.id} "
                f"dept={next_task.department} role={next_task.role_required} "
                f"agent={agent_name}"
            )
            print(
                f"  🧠 Scheduler → task {next_task.id} "
                f"({next_task.department}/{next_task.role_required}) "
                f"agent={agent_name}"
            )
            current_task_id = next_task.id
        else:
            log_to_file("task_scheduler_node: no READY task available")
            print("  🧠 Scheduler: no READY task — passthrough.")

        # 4) Print CLI task board
        print_task_board(tasks, project_name=project_name)

        # 5) Write back to state
        state["tasks"] = tasks_to_dicts(tasks)
        state["current_task_id"] = current_task_id
        state["framework_used"] = "TaskScheduler/v1"

        return state
    finally:
        release_agent_slot(agent_name)
