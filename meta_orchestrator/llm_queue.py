# ============================================================
# meta_orchestrator/llm_queue.py — v3
#
# FIX: scaffold_override now actually used in _run_task_pipeline().
#      When scaffold_override contains a valid output_dir, it is
#      passed through the entire chain:
#        run_until_done → _run_task → _run_with_semaphore
#                       → _run_task_pipeline → make_initial_state
#
#      The scaffold dir is reused instead of generating a new
#      slug+hash path that orphans the flutter create output.
# ============================================================
from __future__ import annotations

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

import concurrent.futures

DEFAULT_SLOT_TIMEOUT    = int(os.getenv("LLM_SLOT_WAIT_TIMEOUT",   "600"))
SESSION_LLM_BUDGET_SECS = int(os.getenv("SESSION_LLM_BUDGET_SECS", "2700"))


def _get_task_timeout_secs(task: "TaskNode") -> int:
    base   = DEFAULT_SLOT_TIMEOUT
    dept   = (getattr(task, "dept", "") or "").lower()
    length_factor = min(len(task.sub_task or "") / 2000.0, 1.5)
    if dept in {"flutter", "python", "backend", "devops", "security"}:
        base = 900
    elif dept in {"data", "ml", "finance"}:
        base = 900
    elif dept in {"marketing", "content", "sales", "support", "hr"}:
        base = 600
    return max(int(base * (0.75 + 0.5 * length_factor)), 300)


_HERE         = os.path.dirname(os.path.abspath(__file__))
_PROJECT_ROOT = os.path.abspath(os.path.join(_HERE, ".."))
for _p in (_PROJECT_ROOT, _HERE):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from meta_orchestrator.task_dag        import TaskNode, TaskStatus
from meta_orchestrator.dept_blackboard import DeptBlackboard
from core.dept_resource_manager        import DeptResourceManager
from meta_orchestrator.state           import make_initial_state
from core.project_detector             import analyze_request


def _log(msg: str) -> None:
    try:
        from core.utils import log_to_file
        log_to_file(f"[llm_queue] {msg}")
    except Exception:
        pass


@dataclass(order=True)
class LLMJob:
    priority:     int
    enqueue_time: float
    task: TaskNode = field(compare=False)

    @classmethod
    def from_task(cls, task: TaskNode) -> "LLMJob":
        return cls(priority=task.priority, enqueue_time=time.time(), task=task)


def _build_task_context(
    task: TaskNode, blackboard: DeptBlackboard, request: str
) -> str:
    parts: List[str] = []
    parts.append(f"ORIGINAL REQUEST:\n{request[:600]}")
    parts.append(f"\nYOUR TASK:\n{task.sub_task}")
    if task.context_from_deps:
        parts.append("\nCONTEXT FROM PRIOR TASKS:")
        for dep_id, dep_output in task.context_from_deps.items():
            parts.append(dep_output[:600])
    shared = blackboard.get_all_context()
    if shared:
        parts.append("\nSESSION CONTEXT:")
        for k in list(shared.keys())[:3]:
            parts.append(f"[{k}]: {shared[k][:300]}")
    return "\n".join(parts)


_DEPT_MIN_SCORES: Dict[str, float] = {
    "finance": 0.75, "security": 0.80,
    "flutter": 0.70, "python": 0.70, "data": 0.70, "ml": 0.70,
    "marketing": 0.65, "hr": 0.65, "sales": 0.65,
    "content": 0.60, "support": 0.60, "devops": 0.70,
}


def _fast_score(output: str, task: TaskNode) -> float:
    if not output or len(output) < 50:
        return 0.1
    score = 0.0
    low   = output.lower()
    score += min(len(output) / 3000, 1.0) * 0.30
    structure_signals = [
        bool(re.search(r"^#{1,3}\s",   output, re.MULTILINE)),
        bool(re.search(r"^\s*[-*•]\s", output, re.MULTILINE)),
        bool(re.search(r"\|.+\|.+\|",  output)),
        bool(re.search(r"^\d+\.\s",    output, re.MULTILINE)),
        "\n\n" in output,
    ]
    score += sum(0.06 for s in structure_signals if s)
    stub_penalty = sum(0.05 for kw in ("todo", "placeholder", "tbd", "[x]", "...") if kw in low)
    score += max(0.0, 0.20 - stub_penalty)
    specifics = [
        bool(re.search(r"\d{4}",   output)),
        bool(re.search(r"\$[\d,]+", output)),
        bool(re.search(r"\d+%",    output)),
        bool(re.search(r"\b(Q[1-4]|FY\d{2,4})\b", output, re.IGNORECASE)),
    ]
    score += sum(0.05 for s in specifics if s)
    return round(min(score, 1.0), 3)


def _extract_pkg_from_context(context: str) -> Optional[str]:
    patterns = [
        r"[Pp]ackage\s+name[:\s=]+([a-z][a-z0-9_]*(?:\.[a-z][a-z0-9_]*)+)",
        r"package_name[:\s=]+([a-z][a-z0-9_]*(?:\.[a-z][a-z0-9_]*)+)",
        r"(?:app.?id|bundle.?id)[:\s=]+([a-z][a-z0-9_]*(?:\.[a-z][a-z0-9_]*)+)",
    ]
    for pat in patterns:
        m = re.search(pat, context, re.IGNORECASE)
        if m:
            return m.group(1)
    return None


# ══════════════════════════════════════════════════════════════
# PIPELINE RUNNER — THE ONLY FUNCTION THAT NEEDED CHANGING
# ══════════════════════════════════════════════════════════════

def _run_task_pipeline(
    task:              TaskNode,
    context:           str,
    blackboard:        DeptBlackboard,
    model:             str,
    scaffold_override: Optional[Dict[str, str]] = None,   # ← NEW
) -> str:
    dept     = task.dept
    pipeline = task.sub_pipeline

    if "department" in pipeline:
        try:
            from meta_orchestrator.nodes.department_node import run_department_node
            minimal_state: Dict[str, Any] = {
                "request":   context,
                "domain":    dept,
                "output_dir": "",
                "run_id":    blackboard.meta.session_id,
                "errors":    [],
            }
            result = run_department_node(minimal_state, department=dept, model=model)
            return result.get("department_output", result.get("coder_output", ""))
        except Exception as e:
            _log(f"dept pipeline error: {e}")
            raise

    else:
        try:
            from core.config                        import OUTPUT_BASE_DIR
            from core.project_detector              import analyze_request
            from meta_orchestrator.state            import make_initial_state
            from meta_orchestrator.langgraph_engine import get_graph_for_nodes

            profile = analyze_request(context)

            # ── Resolve output_dir ────────────────────────────
            # FIX: if scaffold_override has a real directory, reuse it.
            # This is the line that was missing — output_dir was always
            # regenerated from task.sub_task, orphaning the scaffold.
            scaffolded_dir = (scaffold_override or {}).get("output_dir", "")
            if scaffolded_dir and os.path.isdir(scaffolded_dir):
                output_dir   = scaffolded_dir
                package_name = (
                    (scaffold_override or {}).get("package_name")
                    or os.path.basename(output_dir)
                )
                print(f"  ♻️  [llm_queue] reusing scaffold dir: {output_dir}")
                _log(f"scaffold dir reused: {output_dir} pkg={package_name}")
            else:
                # Fallback: generate slug path as before (existing projects,
                # non-scaffold runs, or scaffold that failed to create dir)
                explicit_package = _extract_pkg_from_context(context)
                package_name     = (
                    explicit_package
                    or getattr(profile, "package_name", None)
                    or "app"
                )
                base_name  = re.sub(
                    r"[^a-z0-9]+", "_", task.sub_task[:50].lower()
                ).strip("_") or "build"
                hash_tag   = hex(abs(hash(task.id)))[-4:]
                safe_name  = f"{base_name}_{hash_tag}"
                output_dir = os.path.join(OUTPUT_BASE_DIR, safe_name)
                _log(f"no scaffold override — using slug dir: {output_dir}")

            os.makedirs(output_dir, exist_ok=True)

            # ── Build state ───────────────────────────────────
            state = make_initial_state(
                request        = context,
                mode           = "new",
                project_path   = output_dir,
                project_type   = getattr(profile, "project_type",   dept or "generic"),
                framework      = getattr(profile, "framework",      "flutter" if dept == "flutter" else "generic"),
                language       = getattr(profile, "language",       "dart"    if dept == "flutter" else "python"),
                validate_cmd   = getattr(profile, "validate_cmd",   ""),
                zero_condition = getattr(profile, "zero_condition",  "All checks pass."),
                install_cmd    = getattr(profile, "install_cmd",    ""),
                lint_cmd       = getattr(profile, "lint_cmd",       ""),
                test_cmd       = getattr(profile, "test_cmd",       ""),
                output_dir     = output_dir,
            )

            state = {
                **state,
                "domain":         getattr(profile, "project_type", dept or "generic"),
                "package_name":   package_name,
                "run_id":         blackboard.meta.session_id,
                "sub_task":       task.sub_task,
                "selected_coder": model,
                "active_nodes":   pipeline,
            }
            state["llm_max_tokens"] = min(int(state.get("llm_max_tokens", 2048)), 2048)

            graph  = get_graph_for_nodes(pipeline)
            result = graph.invoke(state)
            return result.get("coder_output", result.get("prd", ""))

        except Exception as e:
            _log(f"code pipeline error: {e}")
            raise


# ══════════════════════════════════════════════════════════════
# LLM QUEUE
# ══════════════════════════════════════════════════════════════

class LLMQueue:
    def __init__(self, model: str, max_threads: int = 4) -> None:
        self.model      = model
        self._dept      = model.replace(":", "_").replace(".", "_")
        self._semaphore = threading.Semaphore(1)
        self._heap: List[LLMJob] = []
        self._heap_lock = threading.Lock()
        self._active_tasks: set = set()
        self._active_lock  = threading.Lock()
        workers = min(max_threads, max(1, (os.cpu_count() or 4)))
        self._pool = ThreadPoolExecutor(
            max_workers=workers,
            thread_name_prefix=f"llmq_{self._dept}",
        )
        self._stop_event = threading.Event()

    def run_until_done(
        self,
        blackboard:        DeptBlackboard,
        request:           str,
        scaffold_override: Optional[Dict[str, str]] = None,
        on_task_start:     Optional[Callable] = None,
        on_task_done:      Optional[Callable] = None,
        on_task_failed:    Optional[Callable] = None,
    ) -> None:
        meta = getattr(blackboard, "meta", None)
        if meta is not None:
            meta.llm_wall_time = getattr(meta, "llm_wall_time", 0.0)
            meta.llm_calls     = getattr(meta, "llm_calls",     0)
            meta.failed_tasks  = getattr(meta, "failed_tasks",  0)

        self._enqueue_ready_tasks(blackboard)

        futures: Dict[Future, TaskNode] = {}
        futures_lock = threading.Lock()

        while not self._stop_event.is_set():
            if meta is not None and meta.llm_wall_time >= SESSION_LLM_BUDGET_SECS:
                _log(f"session budget reached ({meta.llm_wall_time:.1f}s) — stopping")
                break

            job = self._pop_next_job_with_aging()
            if job is None:
                break

            future = self._pool.submit(
                self._run_task,
                job.task,
                blackboard,
                request,
                scaffold_override,    # ← threaded through
                on_task_start,
                on_task_done,
                on_task_failed,
            )
            with futures_lock:
                futures[future] = job.task

            done_set, _ = concurrent.futures.wait(
                list(futures.keys()),
                timeout=0.1,
                return_when=concurrent.futures.FIRST_COMPLETED,
            )
            for f in done_set:
                with futures_lock:
                    futures.pop(f, None)
                try:
                    f.result()
                except Exception as e:
                    _log(f"task future raised: {e}")
                    if meta is not None:
                        meta.failed_tasks += 1

            self._enqueue_ready_tasks(blackboard)

        for f in list(futures.keys()):
            try:
                f.result()
            except Exception:
                pass

    def stop(self) -> None:
        self._stop_event.set()

    def _enqueue_ready_tasks(self, blackboard: DeptBlackboard) -> None:
        ready = blackboard.dag.get_ready_tasks()
        if not ready:
            return
        existing_ids: set = set()
        with self._heap_lock:
            for job in self._heap:
                existing_ids.add(job.task.id)
        for task in ready:
            if task.id in existing_ids or task.status != TaskStatus.READY:
                continue
            job = LLMJob.from_task(task)
            with self._heap_lock:
                heapq.heappush(self._heap, job)

    def _pop_next_job_with_aging(self) -> Optional[LLMJob]:
        with self._heap_lock:
            if not self._heap:
                return None
            now = time.time()
            best_idx, best_score = 0, None
            for idx, job in enumerate(self._heap):
                wait_minutes = max((now - job.enqueue_time) / 60.0, 0.0)
                effective    = job.priority - 0.1 * wait_minutes
                if best_score is None or effective < best_score:
                    best_score = effective
                    best_idx   = idx
            self._heap[0], self._heap[best_idx] = self._heap[best_idx], self._heap[0]
            return heapq.heappop(self._heap)

    def _run_task(
        self,
        task:              TaskNode,
        blackboard:        DeptBlackboard,
        request:           str,
        scaffold_override: Optional[Dict[str, str]],
        on_start:          Optional[Callable],
        on_done:           Optional[Callable],
        on_failed:         Optional[Callable],
    ) -> None:
        task_id = task.id
        _log(f"_run_task START | task={task_id} sub={task.sub_task[:40]}")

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
            with self._active_lock:                # ADD THIS
                self._active_tasks.add(task_id)    # ADD THIS
            context = _build_task_context(task, blackboard, request)
            stm     = getattr(blackboard, "stm", None)
            context = self._build_enriched_prompt(
                base_prompt=context,
                dept=task.dept,
                stm=stm,
                task_context=task.sub_task,
            )

            output = self._run_with_semaphore(
                task, context, blackboard, scaffold_override   # ← pass down
            )
            score  = _fast_score(output, task)

            if meta is not None:
                meta.llm_calls     += 1
                meta.llm_wall_time += max(time.time() - start_ts, 0.0)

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

            # ── MAX RETRY GUARD ──────────────────────────────
            task.retry_count += 1
            if task.retry_count <= task.max_retries:
                print(
                    f"  🔁 [llm_queue] Retrying task {task.id[:8]} "
                    f"(attempt {task.retry_count}/{task.max_retries})"
                )
                _log(f"retry {task.retry_count}/{task.max_retries} | task={task_id}")
                task.mark_retrying()               # reset to READY
                self._enqueue_ready_tasks(blackboard)  # re-queue immediately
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
            # ── END MAX RETRY GUARD ──────────────────────────

        finally:
            with self._active_lock:                  # ADD THIS
             self._active_tasks.discard(task_id)  # ADD THIS
            mgr.release_model(self.model)
            mgr.dec_threads()

    def _build_enriched_prompt(
        self, base_prompt: str, dept: str, stm: Any, task_context: str,
    ) -> str:
        sections = [base_prompt]
        try:
            from core.prompt_loader import get_skill_prompt
            skill = get_skill_prompt(dept)
            if skill:
                sections.append(
                    f"\n── DEPT SKILL GUIDE (skills/{dept}/SKILL.md) ──\n{skill[:1500]}"
                )
        except Exception:
            pass
        try:
            if stm:
                hits = stm.query(task_context, n_results=3)
                if hits:
                    ctx = "\n".join(hits)
                    sections.append(f"\n── RECENT SESSION CONTEXT (STM) ──\n{ctx[:800]}")
        except Exception:
            pass
        return "\n\n".join(sections)

    def _run_with_semaphore(
        self,
        task:              TaskNode,
        context:           str,
        blackboard:        DeptBlackboard,
        scaffold_override: Optional[Dict[str, str]] = None,   # ← NEW
    ) -> str:
        _log(f"waiting for LLM semaphore | task={task.id}")
        timeout  = _get_task_timeout_secs(task)
        acquired = self._semaphore.acquire(timeout=timeout)
        if not acquired:
            raise TimeoutError(
                f"Task {task.id} waited >{timeout}s for LLM slot — aborting"
            )
        _log(f"semaphore acquired | task={task.id}")
        try:
            try:
                from core.model_manager import switch_for_agent
                switch_for_agent(task.dept)
            except Exception as e:
                _log(f"switch_for_agent warning: {e}")
            return _run_task_pipeline(
                task, context, blackboard, self.model,
                scaffold_override=scaffold_override,   # ← final destination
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
        task:      TaskNode,
        output:    str,
        score:     float,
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
                run_id=blackboard.meta.session_id,
                tags=[task.dept, f"score_{int(score * 10)}"],
            )
            _log(f"vault write done | task={task.id}")
        except Exception as e:
            _log(f"vault write failed (non-fatal): {e}")

    def queue_depth(self) -> int:
        with self._heap_lock:
            return len(self._heap)

    # ── Replace the stub active_count() ─────────────────────────────────
    def active_count(self) -> int:
        # L15 FIX: returns true in-flight count, not stale heap size
        with self._active_lock:
            return len(self._active_tasks)

