# ============================================================
# meta_orchestrator/llm_queue.py — v4.0
#
# Universal rewrite goals:
# - Preserve scaffold_override output_dir/package/project_mode end-to-end
# - Prevent queue from exiting while futures can still unlock new tasks
# - Canonical state handoff into LangGraph
# - Better output-dir resolution for new + existing projects
# - Better active/queued task tracking (no duplicate enqueue)
# - Safer graph invocation with run_id-aware caching
# - Better pipeline result extraction
# - Cleaner retry / timeout / observability behavior
# ============================================================
from __future__ import annotations

import concurrent.futures
import heapq
import os
import re
import sys
import time
import threading
import traceback
from concurrent.futures import ThreadPoolExecutor, Future
from dataclasses import dataclass, field
from typing import Any, Callable, Dict, List, Optional

DEFAULT_SLOT_TIMEOUT = int(os.getenv("LLM_SLOT_WAIT_TIMEOUT", "600"))
SESSION_LLM_BUDGET_SECS = int(os.getenv("SESSION_LLM_BUDGET_SECS", "2700"))
IDLE_POLL_SECS = float(os.getenv("LLM_QUEUE_IDLE_POLL_SECS", "0.10"))

_HERE = os.path.dirname(os.path.abspath(__file__))
_PROJECT_ROOT = os.path.abspath(os.path.join(_HERE, ".."))
for _p in (_PROJECT_ROOT, _HERE):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from meta_orchestrator.task_dag import TaskNode, TaskStatus
from meta_orchestrator.dept_blackboard import DeptBlackboard
from core.dept_resource_manager import DeptResourceManager
from meta_orchestrator.state import make_initial_state
from core.project_detector import analyze_request


def _log(msg: str) -> None:
    try:
        from core.utils import log_to_file
        log_to_file(f"[llm_queue] {msg}")
    except Exception:
        pass


def _safe_str(value: Any) -> str:
    return str(value or "").strip()


def _slugify(text: str, limit: int = 60) -> str:
    text = re.sub(r"[^a-z0-9]+", "_", (text or "").lower()).strip("_")
    return text[:limit] or "build"


def _session_id(blackboard: DeptBlackboard) -> str:
    meta = getattr(blackboard, "meta", None)
    return _safe_str(getattr(meta, "session_id", ""))


def _get_task_timeout_secs(task: "TaskNode") -> int:
    base = DEFAULT_SLOT_TIMEOUT
    dept = (getattr(task, "dept", "") or "").lower()
    length_factor = min(len(task.sub_task or "") / 2000.0, 1.5)

    if dept in {"flutter", "python", "backend", "devops", "security", "node", "frontend"}:
        base = 900
    elif dept in {"data", "ml", "finance"}:
        base = 900
    elif dept in {"marketing", "content", "sales", "support", "hr"}:
        base = 600

    return max(int(base * (0.75 + 0.5 * length_factor)), 300)


@dataclass(order=True)
class LLMJob:
    priority: int
    enqueue_time: float
    task: TaskNode = field(compare=False)

    @classmethod
    def from_task(cls, task: TaskNode) -> "LLMJob":
        return cls(priority=task.priority, enqueue_time=time.time(), task=task)


def _build_task_context(task: TaskNode, blackboard: DeptBlackboard, request: str) -> str:
    parts: List[str] = []
    parts.append(f"ORIGINAL REQUEST:\n{request[:1200]}")
    parts.append(f"\nYOUR TASK:\n{task.sub_task}")

    if task.context_from_deps:
        parts.append("\nCONTEXT FROM PRIOR TASKS:")
        for dep_id, dep_output in task.context_from_deps.items():
            parts.append(f"[{dep_id}]\n{str(dep_output)[:1200]}")

    shared = blackboard.get_all_context()
    if shared:
        parts.append("\nSESSION CONTEXT:")
        for k in list(shared.keys())[:5]:
            parts.append(f"[{k}]\n{str(shared[k])[:600]}")

    return "\n".join(parts)


_DEPT_MIN_SCORES: Dict[str, float] = {
    "finance": 0.75,
    "security": 0.80,
    "flutter": 0.70,
    "python": 0.70,
    "backend": 0.70,
    "frontend": 0.70,
    "node": 0.70,
    "data": 0.70,
    "ml": 0.70,
    "marketing": 0.65,
    "hr": 0.65,
    "sales": 0.65,
    "content": 0.60,
    "support": 0.60,
    "devops": 0.70,
}


def _fast_score(output: str, task: TaskNode) -> float:
    if not output or len(output) < 50:
        return 0.1

    score = 0.0
    low = output.lower()

    score += min(len(output) / 3000, 1.0) * 0.30

    structure_signals = [
        bool(re.search(r"^#{1,3}\s", output, re.MULTILINE)),
        bool(re.search(r"^\s*[-*•]\s", output, re.MULTILINE)),
        bool(re.search(r"\|.+\|.+\|", output)),
        bool(re.search(r"^\d+\.\s", output, re.MULTILINE)),
        "\n\n" in output,
    ]
    score += sum(0.06 for s in structure_signals if s)

    stub_penalty = sum(0.05 for kw in ("todo", "placeholder", "tbd", "[x]", "...") if kw in low)
    score += max(0.0, 0.20 - stub_penalty)

    specifics = [
        bool(re.search(r"\d{4}", output)),
        bool(re.search(r"\$[\d,]+", output)),
        bool(re.search(r"\d+%", output)),
        bool(re.search(r"\b(Q[1-4]|FY\d{2,4})\b", output, re.IGNORECASE)),
    ]
    score += sum(0.05 for s in specifics if s)

    return round(min(score, 1.0), 3)


def _extract_pkg_from_context(context: str) -> Optional[str]:
    patterns = [
        r"[Pp]ackage\s+name[:\s=]+([a-z][a-z0-9_]*(?:\.[a-z][a-z0-9_]*)*)",
        r"package_name[:\s=]+([a-z][a-z0-9_]*(?:\.[a-z][a-z0-9_]*)*)",
        r"(?:app.?id|bundle.?id|service.?name|project.?name)[:\s=]+([a-z][a-z0-9_]*(?:\.[a-z][a-z0-9_]*)*)",
    ]
    for pat in patterns:
        m = re.search(pat, context, re.IGNORECASE)
        if m:
            raw = m.group(1).strip()
            if "." in raw:
                raw = raw.split(".")[-1]
            raw = raw.replace("-", "_")
            if re.match(r"^[a-z][a-z0-9_]*$", raw):
                return raw
    return None


def _infer_engine(dept: str, profile: Any) -> str:
    dept_low = (dept or "").lower()
    framework = _safe_str(getattr(profile, "framework", "")).lower()
    project_type = _safe_str(getattr(profile, "project_type", "")).lower()
    language = _safe_str(getattr(profile, "language", "")).lower()
    hay = " ".join([dept_low, framework, project_type, language])

    if any(k in hay for k in ["flutter", "dart", "mobile"]):
        return "flutter_engine"
    if any(k in hay for k in ["react", "vue", "angular", "frontend", "web"]):
        return "react_engine"
    if any(k in hay for k in ["node", "express", "nestjs", "backend", "api", "fastapi", "django", "flask"]):
        return "node_engine"
    if any(k in hay for k in ["devops", "docker", "kubernetes", "terraform", "helm", "cloud", "sre"]):
        return "devops_engine"
    return "flutter_engine"


def _resolve_output_dir(
    task: TaskNode,
    context: str,
    profile: Any,
    scaffold_override: Optional[Dict[str, Any]],
) -> tuple[str, str, str]:
    from core.config import OUTPUT_BASE_DIR

    override = scaffold_override or {}
    candidate = _safe_str(override.get("output_dir") or override.get("project_path"))
    override_mode = _safe_str(override.get("project_mode")).lower()

    if candidate:
        if os.path.exists(candidate) and not os.path.isdir(candidate):
            _log(f"override path is not a directory, ignoring: {candidate}")
        else:
            output_dir = candidate
            package_name = (
                _safe_str(override.get("package_name"))
                or os.path.basename(output_dir.rstrip("/\\"))
                or _extract_pkg_from_context(context)
                or _safe_str(getattr(profile, "package_name", ""))
                or "app"
            )
            project_mode = override_mode or ("existing" if os.path.isdir(output_dir) and os.listdir(output_dir) else "new")
            return output_dir, package_name, project_mode

    explicit_package = _extract_pkg_from_context(context)
    package_name = explicit_package or _safe_str(getattr(profile, "package_name", "")) or "app"

    base_name = _slugify(task.sub_task[:60] or package_name)
    hash_tag = hex(abs(hash(task.id)))[-4:]
    safe_name = f"{base_name}_{hash_tag}"
    output_dir = os.path.join(OUTPUT_BASE_DIR, safe_name)

    return output_dir, package_name, (override_mode or "new")


def _extract_pipeline_output(result: Dict[str, Any]) -> str:
    for key in (
        "coder_output",
        "department_output",
        "doc_output",
        "marketing_output",
        "planner_output",
        "review_notes",
        "analyze_output",
        "prd",
        "plan",
        "api_contract",
        "security_report",
        "verification_report",
    ):
        value = result.get(key)
        if isinstance(value, str) and value.strip():
            return value
    return ""


def _run_task_pipeline(
    task: TaskNode,
    context: str,
    blackboard: DeptBlackboard,
    model: str,
    scaffold_override: Optional[Dict[str, Any]] = None,
) -> str:
    dept = task.dept
    pipeline = list(task.sub_pipeline or [])
    run_id = _session_id(blackboard)

    if "department" in pipeline:
        try:
            from meta_orchestrator.nodes.department_node import run_department_node

            minimal_state: Dict[str, Any] = {
                "request": context,
                "original_request": context,
                "user_request": task.sub_task,
                "session_request": context,
                "domain": dept,
                "output_dir": _safe_str((scaffold_override or {}).get("output_dir")),
                "project_mode": _safe_str((scaffold_override or {}).get("project_mode") or "new"),
                "run_id": run_id,
                "errors": [],
                "active_nodes": pipeline,
            }
            result = run_department_node(minimal_state, department=dept, model=model)
            return _extract_pipeline_output(result)
        except Exception as e:
            _log(f"department pipeline error: {e}")
            raise

    try:
        from meta_orchestrator.langgraph_engine import get_graph_for_nodes

        profile = analyze_request(context)

        output_dir, package_name, project_mode = _resolve_output_dir(
            task=task,
            context=context,
            profile=profile,
            scaffold_override=scaffold_override,
        )

        if output_dir:
            os.makedirs(output_dir, exist_ok=True)

        pipeline_nodes = list(task.sub_pipeline or [])
        if "intake" not in [str(n).lower() for n in pipeline_nodes]:
            pipeline_nodes = ["intake"] + pipeline_nodes

        print(f"[DEBUG] Final active_nodes (with intake): {pipeline_nodes}")

        state = make_initial_state(
            request=context,
            mode="fix" if project_mode == "existing" else "new",
            project_path=output_dir,
            project_type=_safe_str(getattr(profile, "project_type", "")) or dept or "generic",
            framework=_safe_str(getattr(profile, "framework", "")) or ("flutter" if dept == "flutter" else "generic"),
            language=_safe_str(getattr(profile, "language", "")) or ("dart" if dept == "flutter" else "python"),
            validate_cmd=_safe_str(getattr(profile, "validate_cmd", "")),
            zero_condition=_safe_str(getattr(profile, "zero_condition", "")) or "All checks pass.",
            install_cmd=_safe_str(getattr(profile, "install_cmd", "")),
            lint_cmd=_safe_str(getattr(profile, "lint_cmd", "")),
            test_cmd=_safe_str(getattr(profile, "test_cmd", "")),
            output_dir=output_dir,
            domain=_safe_str(getattr(profile, "project_type", "")) or dept or "generic",
            package_name=package_name,
            project_mode=project_mode,
            active_nodes=pipeline_nodes,
            run_id=run_id,
        )

        state.update({
            "request": context,
            "original_request": context,
            "user_request": task.sub_task,
            "session_request": context,
            "task_request": task.sub_task,
            "domain": _safe_str(getattr(profile, "project_type", "")) or dept or "generic",
            "package_name": package_name,
            "run_id": run_id,
            "sub_task": task.sub_task,
            "selected_coder": model,
            "active_nodes": pipeline,
            "engine": _infer_engine(dept, profile),
            "project_mode": project_mode,
            "current_task_id": task.id,
            "active_task_id": task.id,
        })

        override = scaffold_override or {}
        if "scaffold_manifest" in override:
            state["scaffold_manifest"] = override.get("scaffold_manifest")
        if "project_context" in override:
            state["project_context"] = override.get("project_context")

        state["llm_max_tokens"] = min(int(state.get("llm_max_tokens", 2048) or 2048), 2048)

        # ✅ PATCH: always ensure intake is the entry point
        if "intake" not in pipeline:
            pipeline = ["intake"] + pipeline
            state["active_nodes"] = pipeline

        graph = get_graph_for_nodes(pipeline, run_id=run_id)
        print("[DEBUG] active_nodes:", state.get("active_nodes"))
        print("[DEBUG] graph entry:", graph.get_graph().nodes)
        print("[DEBUG] build_status:", state.get("build_status"))
        print("[DEBUG] current_task_id:", state.get("current_task_id"))
        result = graph.invoke(state)
        return _extract_pipeline_output(result)

    except Exception as e:
        _log(f"code pipeline error: {e}")
        raise


class LLMQueue:
    def __init__(self, model: str, max_threads: int = 4) -> None:
        self.model = model
        self._dept = model.replace(":", "_").replace(".", "_")
        self._semaphore = threading.Semaphore(1)
        self._heap: List[LLMJob] = []
        self._heap_lock = threading.Lock()
        self._active_tasks: set[str] = set()
        self._active_lock = threading.Lock()
        self._max_workers = min(max_threads, max(1, (os.cpu_count() or 4)))
        self._pool = ThreadPoolExecutor(
            max_workers=self._max_workers,
            thread_name_prefix=f"llmq_{self._dept}",
        )
        self._stop_event = threading.Event()

    def stop(self) -> None:
        self._stop_event.set()

    def queue_depth(self) -> int:
        with self._heap_lock:
            return len(self._heap)

    def active_count(self) -> int:
        with self._active_lock:
            return len(self._active_tasks)

    def _queued_or_active_ids(self) -> set[str]:
        ids: set[str] = set()
        with self._heap_lock:
            ids.update(job.task.id for job in self._heap)
        with self._active_lock:
            ids.update(self._active_tasks)
        return ids

    def _enqueue_ready_tasks(self, blackboard: DeptBlackboard) -> None:
        ready = blackboard.dag.get_ready_tasks()
        if not ready:
            return

        seen = self._queued_or_active_ids()
        with self._heap_lock:
            for task in ready:
                if not task:
                    continue
                if task.id in seen:
                    continue
                if task.status != TaskStatus.READY:
                    continue
                heapq.heappush(self._heap, LLMJob.from_task(task))
                seen.add(task.id)

    def _pop_next_job_with_aging(self) -> Optional[LLMJob]:
        with self._heap_lock:
            if not self._heap:
                return None

            now = time.time()
            best_idx = 0
            best_score = None

            for idx, job in enumerate(self._heap):
                wait_minutes = max((now - job.enqueue_time) / 60.0, 0.0)
                effective = job.priority - 0.1 * wait_minutes
                if best_score is None or effective < best_score:
                    best_score = effective
                    best_idx = idx

            self._heap[0], self._heap[best_idx] = self._heap[best_idx], self._heap[0]
            return heapq.heappop(self._heap)

    def _has_live_work(self, blackboard: DeptBlackboard, futures: Dict[Future, TaskNode]) -> bool:
        if futures:
            return True
        if self.queue_depth() > 0:
            return True
        ready = blackboard.dag.get_ready_tasks() or []
        return any(getattr(t, "status", None) == TaskStatus.READY for t in ready)

    def run_until_done(
        self,
        blackboard: DeptBlackboard,
        request: str,
        scaffold_override: Optional[Dict[str, Any]] = None,
        on_task_start: Optional[Callable] = None,
        on_task_done: Optional[Callable] = None,
        on_task_failed: Optional[Callable] = None,
    ) -> None:
        meta = getattr(blackboard, "meta", None)
        if meta is not None:
            meta.llm_wall_time = getattr(meta, "llm_wall_time", 0.0)
            meta.llm_calls = getattr(meta, "llm_calls", 0)
            meta.failed_tasks = getattr(meta, "failed_tasks", 0)

        futures: Dict[Future, TaskNode] = {}
        idle_rounds = 0

        while not self._stop_event.is_set():
            if meta is not None and meta.llm_wall_time >= SESSION_LLM_BUDGET_SECS:
                _log(f"session budget reached ({meta.llm_wall_time:.1f}s) — stopping")
                break

            self._enqueue_ready_tasks(blackboard)

            while len(futures) < self._max_workers:
                job = self._pop_next_job_with_aging()
                if job is None:
                    break

                future = self._pool.submit(
                    self._run_task,
                    job.task,
                    blackboard,
                    request,
                    scaffold_override,
                    on_task_start,
                    on_task_done,
                    on_task_failed,
                )
                futures[future] = job.task

            if not futures:
                self._enqueue_ready_tasks(blackboard)
                if not self._has_live_work(blackboard, futures):
                    idle_rounds += 1
                    if idle_rounds >= 2:
                        break
                else:
                    idle_rounds = 0
                time.sleep(IDLE_POLL_SECS)
                continue

            idle_rounds = 0

            done_set, _ = concurrent.futures.wait(
                list(futures.keys()),
                timeout=IDLE_POLL_SECS,
                return_when=concurrent.futures.FIRST_COMPLETED,
            )

            if not done_set:
                continue

            for fut in done_set:
                futures.pop(fut, None)
                try:
                    fut.result()
                except Exception as e:
                    _log(f"task future raised: {e}")
                    if meta is not None:
                        meta.failed_tasks += 1

        for fut in list(futures.keys()):
            try:
                fut.result()
            except Exception as e:
                _log(f"final future raised: {e}")

    def _run_task(
        self,
        task: TaskNode,
        blackboard: DeptBlackboard,
        request: str,
        scaffold_override: Optional[Dict[str, Any]],
        on_start: Optional[Callable],
        on_done: Optional[Callable],
        on_failed: Optional[Callable],
    ) -> None:
        task_id = task.id
        _log(f"_run_task START | task={task_id} sub={task.sub_task[:80]}")

        mgr = DeptResourceManager.get()
        mgr.wait_for_capacity(model=self.model)
        mgr.register_model(self.model)
        mgr.inc_threads()

        meta = getattr(blackboard, "meta", None)

        if on_start:
            try:
                on_start(task)
            except Exception:
                pass

        start_ts = time.time()

        try:
            with self._active_lock:
                self._active_tasks.add(task_id)

            context = _build_task_context(task, blackboard, request)
            stm = getattr(blackboard, "stm", None)

            context = self._build_enriched_prompt(
                base_prompt=context,
                dept=task.dept,
                stm=stm,
                task_context=task.sub_task,
            )

            output = self._run_with_semaphore(
                task=task,
                context=context,
                blackboard=blackboard,
                scaffold_override=scaffold_override,
            )
            score = _fast_score(output, task)

            duration = max(time.time() - start_ts, 0.0)
            try:
                setattr(task, "duration", duration)
            except Exception:
                pass

            if meta is not None:
                meta.llm_calls += 1
                meta.llm_wall_time += duration

            if stm and output:
                try:
                    stm.write(
                        task_id=task.id,
                        sub_task=task.sub_task,
                        output=output,
                        metadata={"score": str(score), "dept": task.dept},
                    )
                except Exception as e:
                    _log(f"stm write failed (non-fatal): {e}")

            self._pool.submit(self._write_to_vault, task, output, score, blackboard)
            blackboard.task_done(task_id, output, score)
            mgr.record_task(success=True)

            _log(f"_run_task DONE | task={task_id} score={score}")

            if on_done:
                try:
                    on_done(task, score)
                except Exception:
                    pass

        except Exception as e:
            tb = traceback.format_exc()
            print(f"\n[LLM_QUEUE ERROR] Task {task.id} ({task.sub_task[:80]}) failed:\n{e}\n")
            traceback.print_exc()
            _log(f"_run_task FAILED | task={task_id} error={e}\n{tb}")

            task.retry_count += 1
            if task.retry_count <= task.max_retries:
                print(
                    f"  🔁 [llm_queue] Retrying task {task.id[:8]} "
                    f"(attempt {task.retry_count}/{task.max_retries})"
                )
                _log(f"retry {task.retry_count}/{task.max_retries} | task={task_id}")
                task.mark_retrying()
                self._enqueue_ready_tasks(blackboard)
            else:
                print(
                    f"  ⛔ [llm_queue] Task {task.id[:8]} exceeded "
                    f"max_retries={task.max_retries} — marking FAILED permanently"
                )
                _log(f"max retries exceeded | task={task_id}")
                blackboard.task_failed(task_id, str(e))

                if meta is not None:
                    meta.failed_tasks += 1

                mgr.record_task(success=False)

                if on_failed:
                    try:
                        on_failed(task, str(e))
                    except Exception:
                        pass

        finally:
            with self._active_lock:
                self._active_tasks.discard(task_id)
            mgr.release_model(self.model)
            mgr.dec_threads()

    def _build_enriched_prompt(
        self,
        base_prompt: str,
        dept: str,
        stm: Any,
        task_context: str,
    ) -> str:
        sections = [base_prompt]

        try:
            from core.prompt_loader import get_skill_prompt
            skill = get_skill_prompt(dept)
            if skill:
                sections.append(f"\n── DEPT SKILL GUIDE (skills/{dept}/SKILL.md) ──\n{skill[:1500]}")
        except Exception:
            pass

        try:
            if stm:
                hits = stm.query(task_context, n_results=3)
                if hits:
                    ctx = "\n".join(str(h) for h in hits)
                    sections.append(f"\n── RECENT SESSION CONTEXT (STM) ──\n{ctx[:800]}")
        except Exception:
            pass

        return "\n\n".join(sections)

    def _run_with_semaphore(
        self,
        task: TaskNode,
        context: str,
        blackboard: DeptBlackboard,
        scaffold_override: Optional[Dict[str, Any]] = None,
    ) -> str:
        _log(f"waiting for LLM semaphore | task={task.id}")
        timeout = _get_task_timeout_secs(task)
        acquired = self._semaphore.acquire(timeout=timeout)
        if not acquired:
            raise TimeoutError(f"Task {task.id} waited >{timeout}s for LLM slot — aborting")

        _log(f"semaphore acquired | task={task.id}")
        try:
            try:
                from core.model_manager import switch_for_agent
                switch_for_agent(task.dept)
            except Exception as e:
                _log(f"switch_for_agent warning: {e}")

            return _run_task_pipeline(
                task=task,
                context=context,
                blackboard=blackboard,
                model=self.model,
                scaffold_override=scaffold_override,
            )
        finally:
            try:
                from core.model_manager import eject_after_agent
                eject_after_agent(task.dept)
            except Exception as e:
                _log(f"eject_after_agent warning: {e}")

            self._semaphore.release()
            _log(f"semaphore released | task={task.id}")

    def _write_to_vault(
        self,
        task: TaskNode,
        output: str,
        score: float,
        blackboard: DeptBlackboard,
    ) -> None:
        try:
            from memory.clawvault import store_lesson
            duration = getattr(task, "duration", 0)
            store_lesson(
                agent=task.dept,
                domain=task.dept,
                lesson=(
                    f"Task: {task.sub_task}\n"
                    f"Score: {score}\n"
                    f"Duration: {duration}s\n"
                    f"Preview: {output[:400]}"
                ),
                run_id=_session_id(blackboard),
                tags=[task.dept, f"score_{int(score * 10)}"],
            )
            _log(f"vault write done | task={task.id}")
        except Exception as e:
            _log(f"vault write failed (non-fatal): {e}")