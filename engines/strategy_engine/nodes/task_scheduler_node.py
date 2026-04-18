from __future__ import annotations

from typing import Any, Dict, List, Optional, Tuple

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


SCHEDULER_VERSION = "TaskScheduler/v2.0"

_IN_PROGRESS = {"in_progress", "running"}
_READY = {"ready"}
_DONE = {"done", "completed", "complete", "success", "succeeded"}
_FAILED = {"failed", "error"}
_TERMINAL = _DONE | _FAILED | {"cancelled", "canceled", "skipped"}


def _safe_str(value: Any) -> str:
    return str(value or "").strip()


def _task_status(task: Task) -> str:
    return _safe_str(getattr(task, "status", "")).lower()


def _task_department(task: Task) -> str:
    return _safe_str(getattr(task, "department", "") or getattr(task, "dept", ""))


def _task_role(task: Task) -> str:
    return _safe_str(getattr(task, "role_required", "") or getattr(task, "role", ""))


def _task_title(task: Task) -> str:
    return _safe_str(getattr(task, "title", "") or getattr(task, "name", "") or getattr(task, "description", ""))


def _task_agent(task: Task) -> str:
    return _safe_str(
        getattr(task, "assigned_agent", "")
        or getattr(task, "assignee", "")
        or getattr(task, "agent_name", "")
    )


def _count_statuses(tasks: List[Task]) -> Dict[str, int]:
    counts = {
        "ready": 0,
        "in_progress": 0,
        "done": 0,
        "failed": 0,
        "blocked": 0,
        "other": 0,
    }
    for task in tasks:
        st = _task_status(task)
        if st in _READY:
            counts["ready"] += 1
        elif st in _IN_PROGRESS:
            counts["in_progress"] += 1
        elif st in _DONE:
            counts["done"] += 1
        elif st in _FAILED:
            counts["failed"] += 1
        elif st:
            counts["blocked"] += 1
        else:
            counts["other"] += 1
    return counts


def _find_task_index(tasks: List[Task], task_id: str) -> int:
    if not task_id:
        return -1
    for i, task in enumerate(tasks):
        if _safe_str(getattr(task, "id", "")) == task_id:
            return i
    return -1


def _find_existing_in_progress_task(tasks: List[Task], current_task_id: str) -> Tuple[Optional[Task], int]:
    if current_task_id:
        idx = _find_task_index(tasks, current_task_id)
        if idx >= 0 and _task_status(tasks[idx]) in _IN_PROGRESS:
            return tasks[idx], idx

    for i, task in enumerate(tasks):
        if _task_status(task) in _IN_PROGRESS:
            return task, i

    return None, -1


def _fallback_agent_name(task: Task) -> str:
    role = _task_role(task)
    dept = _task_department(task)
    if role:
        return role
    if dept:
        return f"{dept}_agent"
    return "unassigned"


def _infer_engine_for_task(task: Optional[Task], state: Dict[str, Any]) -> str:
    if task is None:
        return _safe_str(state.get("engine") or "flutter_engine") or "flutter_engine"

    dept = _task_department(task).lower()
    role = _task_role(task).lower()
    framework = _safe_str(state.get("framework")).lower()
    domain = _safe_str(state.get("domain")).lower()
    project_type = _safe_str(state.get("project_type")).lower()
    language = _safe_str(state.get("language")).lower()

    hay = " ".join([dept, role, framework, domain, project_type, language])

    if any(k in hay for k in ["devops", "sre", "platform", "infra", "terraform", "docker", "kubernetes", "helm"]):
        return "devops_engine"
    if any(k in hay for k in ["backend", "node", "express", "nestjs", "fastapi", "django", "flask", "api"]):
        return "node_engine"
    if any(k in hay for k in ["frontend", "react", "vue", "angular", "web", "next"]):
        return "react_engine"
    if any(k in hay for k in ["flutter", "dart", "mobile", "android", "ios"]):
        return "flutter_engine"

    return _safe_str(state.get("engine") or "flutter_engine") or "flutter_engine"


def _assign_agent(task: Task) -> str:
    try:
        registry = get_registry()
    except Exception as e:
        log_to_file(f"task_scheduler_node registry unavailable: {e}")
        return _fallback_agent_name(task)

    try:
        candidates = registry.find_candidates(task) or []
    except Exception as e:
        log_to_file(f"task_scheduler_node find_candidates failed: {e}")
        return _fallback_agent_name(task)

    agent = candidates[0] if candidates else None
    agent_name = _safe_str(getattr(agent, "name", "")) or _fallback_agent_name(task)

    if agent is not None:
        try:
            registry.assign_task(agent_name, task.id)
        except Exception as e:
            log_to_file(f"task_scheduler_node assign_task failed | agent={agent_name} task={task.id} err={e}")

    return agent_name


def _build_status(tasks: List[Task], current_task: Optional[Task]) -> str:
    counts = _count_statuses(tasks)

    if not tasks:
        return "scheduler_no_tasks"
    if current_task is not None:
        return "task_scheduled"
    if counts["ready"] > 0:
        return "scheduler_ready_pending"
    if counts["in_progress"] > 0:
        return "scheduler_waiting_in_progress"
    if counts["done"] == len(tasks):
        return "scheduler_all_done"
    if counts["done"] + counts["failed"] == len(tasks):
        return "scheduler_all_terminal"
    return "scheduler_blocked"


def _safe_print_board(tasks: List[Task], project_name: str) -> None:
    try:
        print_task_board(tasks, project_name=project_name)
    except Exception as e:
        log_to_file(f"task_scheduler_node print_task_board failed: {e}")


def task_scheduler_node(state: BuildState) -> Dict[str, Any]:
    """
    Scheduler node:
    - loads serialized tasks from state
    - updates dependency-driven statuses
    - preserves an already in-progress task when present
    - otherwise picks the next READY task
    - assigns an agent if possible
    - marks the task in progress
    - writes task/routing metadata back into state
    """
    out: Dict[str, Any] = dict(state or {})
    out["current_agent"] = "task_scheduler"
    out["framework_used"] = SCHEDULER_VERSION

    tasks_data = out.get("tasks") or []
    project = out.get("project") or {}
    project_name = _safe_str(project.get("name")) or _safe_str(out.get("package_name"))
    project_id = _safe_str(project.get("id")) or _safe_str(out.get("run_id"))

    log_to_file(f"task_scheduler_node START | project_id={project_id} tasks={len(tasks_data)}")

    try:
        tasks: List[Task] = tasks_from_dicts(tasks_data)
    except Exception as e:
        msg = f"task_scheduler_node failed to deserialize tasks: {e}"
        log_to_file(msg)
        out["errors"] = list(out.get("errors") or []) + [msg]
        out["build_status"] = "scheduler_error"
        out["current_task_id"] = ""
        out["current_task_index"] = -1
        out["current_role"] = ""
        out["current_department"] = ""
        out["active_persona"] = ""
        return out

    if not tasks:
        print("  🧠 Scheduler: no tasks defined yet — passthrough.")
        out["tasks"] = []
        out["current_task_id"] = ""
        out["current_task_index"] = -1
        out["current_role"] = ""
        out["current_department"] = ""
        out["active_persona"] = ""
        out["build_status"] = "scheduler_no_tasks"
        out["done"] = bool(out.get("done", False))
        return out

    try:
        update_task_statuses(tasks)
    except Exception as e:
        msg = f"task_scheduler_node update_task_statuses failed: {e}"
        log_to_file(msg)
        out["errors"] = list(out.get("errors") or []) + [msg]
        out["build_status"] = "scheduler_error"
        out["tasks"] = tasks_to_dicts(tasks)
        out["current_task_id"] = ""
        out["current_task_index"] = -1
        out["current_role"] = ""
        out["current_department"] = ""
        out["active_persona"] = ""
        return out

    existing_task, existing_idx = _find_existing_in_progress_task(
        tasks,
        _safe_str(out.get("current_task_id")),
    )

    chosen_task: Optional[Task] = None
    chosen_idx = -1
    chosen_agent = ""

    if existing_task is not None:
        chosen_task = existing_task
        chosen_idx = existing_idx
        chosen_agent = _task_agent(existing_task) or _fallback_agent_name(existing_task)

        log_to_file(
            f"task_scheduler_node preserving in-progress task={chosen_task.id} "
            f"dept={_task_department(chosen_task)} role={_task_role(chosen_task)} "
            f"agent={chosen_agent}"
        )
        print(
            f"  🧠 Scheduler → keep task {chosen_task.id} "
            f"({_task_department(chosen_task)}/{_task_role(chosen_task)}) "
            f"agent={chosen_agent}"
        )
    else:
        next_task = pick_next_task(tasks)
        if next_task is not None:
            chosen_task = next_task
            chosen_idx = _find_task_index(tasks, _safe_str(next_task.id))
            chosen_agent = _assign_agent(next_task)

            try:
                mark_in_progress(next_task, chosen_agent)
            except Exception as e:
                msg = f"task_scheduler_node mark_in_progress failed for {next_task.id}: {e}"
                log_to_file(msg)
                out["errors"] = list(out.get("errors") or []) + [msg]

            log_to_file(
                f"task_scheduler_node picked task={next_task.id} "
                f"dept={_task_department(next_task)} role={_task_role(next_task)} "
                f"agent={chosen_agent}"
            )
            print(
                f"  🧠 Scheduler → task {next_task.id} "
                f"({_task_department(next_task)}/{_task_role(next_task)}) "
                f"agent={chosen_agent}"
            )
        else:
            log_to_file("task_scheduler_node: no READY task available")
            print("  🧠 Scheduler: no READY task — passthrough.")

    _safe_print_board(tasks, project_name=project_name)

    current_task_id = _safe_str(getattr(chosen_task, "id", "")) if chosen_task else ""
    current_role = _task_role(chosen_task) if chosen_task else ""
    current_department = _task_department(chosen_task) if chosen_task else ""
    engine = _infer_engine_for_task(chosen_task, out)
    build_status = _build_status(tasks, chosen_task)

    counts = _count_statuses(tasks)
    all_done = bool(tasks) and counts["done"] == len(tasks)

    out["tasks"] = tasks_to_dicts(tasks)
    out["current_task_id"] = current_task_id
    out["current_task_index"] = chosen_idx
    out["current_role"] = current_role
    out["current_department"] = current_department
    out["active_persona"] = chosen_agent if current_task_id else ""
    out["engine"] = engine
    out["build_status"] = build_status
    out["done"] = all_done

    if chosen_task is not None:
        out["active_task_id"] = current_task_id
        out["sub_task"] = _safe_str(getattr(chosen_task, "description", "") or _task_title(chosen_task))
    else:
        out["active_task_id"] = ""
        out["sub_task"] = ""

    log_to_file(
        f"task_scheduler_node END | current_task_id={current_task_id or '-'} "
        f"index={chosen_idx} role={current_role or '-'} dept={current_department or '-'} "
        f"engine={engine} build_status={build_status} "
        f"counts={counts}"
    )

    return out