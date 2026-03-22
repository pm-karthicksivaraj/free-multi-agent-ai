# ============================================================
# meta_orchestrator/dept_session.py — v3
#
# Full dept session lifecycle orchestrator.
# ============================================================
from __future__ import annotations

import os
import re
import sys
import time
import threading
from typing import Any, Dict, List, Optional
from meta_orchestrator.langgraph_runner import run_pipeline_nodes
from dept_pipelines import get_session_pipeline


# ── Path setup ────────────────────────────────────────────────
_HERE         = os.path.dirname(os.path.abspath(__file__))
_PROJECT_ROOT = os.path.abspath(os.path.join(_HERE, ".."))
for _p in (_PROJECT_ROOT, _HERE):
    if _p not in sys.path:
        sys.path.insert(0, _p)

# ── Rich imports ──────────────────────────────────────────────
try:
    from rich.console import Console
    from rich.panel   import Panel
    from rich.table   import Table
    from rich         import box as rich_box
    _RICH   = True
    console = Console()
except ImportError:
    _RICH   = False
    console = None

# ── Internal imports ──────────────────────────────────────────
from meta_orchestrator.task_dag               import TaskNode, TaskStatus
from meta_orchestrator.dept_blackboard        import DeptBlackboard
from meta_orchestrator.dept_supervisor        import DeptSupervisor
from meta_orchestrator.llm_queue              import LLMQueue
from meta_orchestrator.dept_short_term_memory import DeptShortTermMemory
from meta_orchestrator.dept_board_view        import DeptBoardView


# ══════════════════════════════════════════════════════════════
# HELPERS
# ══════════════════════════════════════════════════════════════

def _log(msg: str) -> None:
    try:
        from core.utils import log_to_file
        log_to_file(f"[dept_session] {msg}")
    except Exception:
        pass


def _print(msg: str, style: str = "") -> None:
    if _RICH and console:
        console.print(msg, style=style or None)
    else:
        print(msg)


# ── Short key → departments.yaml full key ─────────────────────
_DEPT_SHORT_MAP: Dict[str, str] = {
    "flutter":    "applications_engineering",
    "python":     "applications_engineering",
    "javascript": "applications_engineering",
    "devops":     "devops_platform",
    "security":   "security",
    "data":       "data_databases",
    "ml":         "data_databases",
    "marketing":  "marketing",
    "finance":    "finance",
    "accounting": "accounting",
    "hr":         "human_resources",
    "sales":      "sales",
    "content":    "documentation_training",
    "support":    "customer_support",
}


# ══════════════════════════════════════════════════════════════
# DEPT CONFIG LOADER
# ══════════════════════════════════════════════════════════════

def _load_dept_config(dept: str) -> Dict[str, Any]:
    """
    Load pipeline, model, persona, rubric for a dept.
    """
    dept_key = _DEPT_SHORT_MAP.get(dept, dept)

    dept_data:   Dict[str, Any] = {}
    models_data: Dict[str, Any] = {}
    yaml_ok = False

    try:
        import yaml
        dept_yaml_path   = os.path.join(_PROJECT_ROOT, "config", "departments.yaml")
        models_yaml_path = os.path.join(_PROJECT_ROOT, "config", "models.yaml")

        if os.path.exists(dept_yaml_path):
            with open(dept_yaml_path, encoding="utf-8") as f:
                raw = yaml.safe_load(f) or {}
            dept_data = (raw.get("departments") or {}).get(dept_key, {})

        if os.path.exists(models_yaml_path):
            with open(models_yaml_path, encoding="utf-8") as f:
                models_data = yaml.safe_load(f) or {}

        yaml_ok = bool(dept_data)
    except Exception:
        pass

    # Model
    if yaml_ok:
        profile_name = dept_data.get("default_model_profile", "coder_heavy")
        profile      = (models_data.get("profiles") or {}).get(profile_name, {})
        model        = profile.get("model", "qwen3:8b")
    else:
        _MODEL_MAP = {
            "flutter":    "qwen2.5-coder:7b",
            "python":     "qwen2.5-coder:7b",
            "javascript": "qwen2.5-coder:7b",
            "devops":     "qwen2.5-coder:7b",
            "security":   "qwen2.5-coder:7b",
            "data":       "qwen3:8b",
            "ml":         "qwen3:8b",
            "finance":    "qwen3:8b",
            "accounting": "qwen3:8b",
            "marketing":  "mistral:7b",
            "hr":         "mistral:7b",
            "sales":      "mistral:7b",
            "content":    "mistral:7b",
            "support":    "mistral:7b",
        }
        model = _MODEL_MAP.get(dept, "qwen3:8b")

    # Pipeline (legacy; kept for banner display)
    if yaml_ok and dept_data.get("pipeline"):
        pipeline = dept_data["pipeline"]
    else:
        _PIPELINE_MAP = {
            "flutter":    ["product", "planner", "coder", "validate", "doc"],
            "python":     ["product", "planner", "coder", "validate", "doc"],
            "javascript": ["product", "planner", "coder", "validate", "doc"],
            "devops":     ["product", "planner", "coder", "validate"],
            "security":   ["product", "planner", "coder", "validate"],
            "data":       ["product", "planner", "coder", "analyze"],
            "ml":         ["product", "planner", "coder", "analyze", "doc"],
            "marketing":  ["product", "department", "doc"],
            "finance":    ["product", "department", "doc"],
            "hr":         ["product", "department", "doc"],
            "sales":      ["product", "department", "doc"],
            "content":    ["product", "department", "doc"],
            "support":    ["product", "department", "doc"],
            "accounting": ["product", "department", "doc"],
        }
        pipeline = _PIPELINE_MAP.get(dept, ["product", "department", "doc"])

    # Rubric / persona
    rubric_path: Optional[str] = None
    md_key = dept_key

    try:
        prompt_file = dept_data.get("prompt_file", "") if yaml_ok else ""
        if prompt_file:
            full_path = os.path.join(_PROJECT_ROOT, prompt_file)
            if os.path.exists(full_path):
                rubric_path = full_path
                base   = os.path.basename(prompt_file)
                md_key = base.replace("department_", "").replace(".md", "")

        if not rubric_path:
            skill_file = os.path.join(_PROJECT_ROOT, "skills", dept, "SKILL.md")
            if os.path.exists(skill_file):
                rubric_path = skill_file
    except Exception:
        pass

    persona_id = "general"
    try:
        from meta_orchestrator.persona_manager import select_department_persona
        dummy_state: Dict[str, Any] = {"domain": dept, "request": ""}
        persona    = select_department_persona(dummy_state, department=dept_key)
        persona_id = persona.role_id
    except Exception:
        pass

    _log(
        f"_load_dept_config | dept={dept} dept_key={dept_key} "
        f"model={model} yaml_ok={yaml_ok} rubric={rubric_path}"
    )

    return {
        "model":       model,
        "pipeline":    pipeline,
        "persona_id":  persona_id,
        "rubric_path": rubric_path,
        "md_key":      md_key,
    }


# ══════════════════════════════════════════════════════════════
# MERGER AGENT
# ══════════════════════════════════════════════════════════════

def _run_merger(
    outputs:    Dict[str, str],
    dept:       str,
    request:    str,
    model:      str,
    session_id: str,
) -> str:
    if not outputs:
        return "No outputs were produced in this session."

    if len(outputs) == 1:
        return list(outputs.values())[0]

    parts = [
        "You are a senior dept lead preparing a final deliverable package.",
        f"Department: {dept.upper()}",
        f"Original request: {request[:400]}",
        "",
        "The following sub-tasks were completed.",
        "Combine them into one coherent, well-structured final document.",
        "Do not repeat content — integrate it naturally.",
        "Use markdown headers. Be concise. No placeholders.",
        "",
        "── SUB-TASK OUTPUTS ──────────────────────────────────",
    ]
    for sub_task, output in outputs.items():
        parts.append(f"\n### {sub_task}\n{output[:1200]}")

    parts.append("\n── FINAL COMBINED DELIVERABLE ────────────────────────")
    prompt = "\n".join(parts)

    try:
        from llm_config import qwen3_8b as llm
        result = llm.call(prompt)
        merged = getattr(result, "content", str(result)) or ""
        _log(f"merger LLM output: {len(merged)} chars")
        return merged
    except Exception as e:
        _log(f"merger LLM failed: {e} — falling back to concatenation")
        sections = [f"## {sub_task}\n\n{output}"
                    for sub_task, output in outputs.items()]
        return "\n\n---\n\n".join(sections)


# ══════════════════════════════════════════════════════════════
# DEPT SESSION
# ══════════════════════════════════════════════════════════════

class DeptSession:
    """
    Full dept session lifecycle.
    """

    def _get_session_pipeline(self) -> List[str]:
        """
        Return the session-level planning pipeline for this dept.
        Example (flutter): ["product", "architect", "planner"]
        """
        return get_session_pipeline(self.dept)


    def __init__(self, dept: str) -> None:
        self.dept = dept.lower().strip()

        self._cfg:             Optional[Dict[str, Any]]      = None
        self._board:           Optional[DeptBlackboard]      = None
        self._board_view:      Optional[DeptBoardView]       = None
        self._queue:           Optional[LLMQueue]            = None
        self._supervisor:      Optional[DeptSupervisor]      = None
        self._stm:             Optional[DeptShortTermMemory] = None
        self._session_outputs: List[str]                     = []

    # ── Step 1 ────────────────────────────────────────────────

    def load(self) -> "DeptSession":
        """Load dept config. Call once after construction."""
        self._cfg = _load_dept_config(self.dept)
        _log(
            f"load | dept={self.dept} "
            f"model={self._cfg['model']} "
            f"pipeline={self._cfg['pipeline']}"
        )
        return self

    # ── Step 2 ────────────────────────────────────────────────

    def start(self) -> None:
        """Print dept session welcome banner."""
        if not self._cfg:
            self.load()

        cfg = self._cfg

        if _RICH and console:
            table = Table(box=rich_box.SIMPLE, show_header=False)
            table.add_column("Key",   style="bold cyan", min_width=16)
            table.add_column("Value", style="white")
            table.add_row("Department", self.dept.upper())
            table.add_row("Model",      cfg["model"])
            table.add_row("Persona",    cfg["persona_id"])
            table.add_row("Pipeline",   " → ".join(cfg["pipeline"]))
            table.add_row("Rubric",     cfg["rubric_path"] or "built-in fast scorer")
            console.print(Panel(
                table,
                title        = "[bold green]✦ DEPT SESSION STARTED[/bold green]",
                border_style = "green",
            ))
        else:
            print(f"\n=== DEPT SESSION: {self.dept.upper()} ===")
            print(f"  Model    : {cfg['model']}")
            print(f"  Pipeline : {' → '.join(cfg['pipeline'])}")

    # ── Step 3 ────────────────────────────────────────────────

    def run(self, request: str) -> Dict[str, Any]:
        """
        Execute a full request in this dept session.
        """
        if not self._cfg:
            self.load()

        cfg        = self._cfg
        start_time = time.time()
        _log(f"run START | dept={self.dept} request_len={len(request)}")

        # ── Fresh state per request ─────────────────────────────
        self._board = DeptBlackboard(
            dept        = self.dept,
            model       = cfg["model"],
            persona_id  = cfg["persona_id"],
            pipeline    = cfg["pipeline"],
            rubric_path = cfg.get("rubric_path"),
        )
        self._queue = LLMQueue(
            model       = cfg["model"],
            max_threads = 4,
        )
        self._supervisor = DeptSupervisor(
            dept  = self.dept,
            model = cfg["model"],
        )

        # Short-term memory
        self._stm = DeptShortTermMemory(
            session_id=self._board.meta.session_id,
            dept=self.dept,
        )
        self._board.stm = self._stm

             # ── Session-level pipeline (product/architect/design/planner) ──
        self._run_session_pipeline(request)

        # ── Decompose request → TaskDAG ───────────────────────
        _print("\n[bold cyan]🔍 Analyzing request...[/bold cyan]")
        try:
            tasks = self._supervisor.decompose(request, self._board)
        except Exception as e:
            _log(f"supervisor.decompose failed: {e}")
            tasks = []

        if not tasks:
            return self._error_result(
                "Task decomposition produced no tasks.", start_time
            )

        self._supervisor.display_plan(tasks)
        self._board.display_dag()

        # ── Confirm multi-task ────────────────────────────────
        if len(tasks) > 1 and sys.stdin.isatty():
            try:
                confirm = input(
                    f"  ▶ Run {len(tasks)} tasks? [Y/n] "
                ).strip().lower()
                if confirm == "n":
                    _print("[yellow]Session task cancelled by user.[/yellow]")
                    return self._error_result("Cancelled by user.", start_time)
            except (EOFError, KeyboardInterrupt):
                pass

        # ── Start Live board view ─────────────────────────────
        self._board_view = DeptBoardView(
            dept       = self.dept,
            session_id = self._board.meta.session_id,
            total      = len(tasks),
        )
        for t in tasks:
            self._board_view.register_task(t)
        self._board_view.start()
        self._board_view.set_phase("executing")

        # ── Execute all tasks via queue ───────────────────────
        _print(
            f"\n[bold green]🚀 Executing {len(tasks)} task(s)...[/bold green]\n"
        )
        try:
            self._queue.run_until_done(
                blackboard     = self._board,
                request        = request,
                on_task_start  = lambda t:    self._board_view.update_task(t),
                on_task_done   = lambda t, s: self._board_view.update_task(t),
                on_task_failed = lambda t, e: self._board_view.update_task(t),
            )
        except KeyboardInterrupt:
            _print("\n[yellow]⚠️  Session interrupted by user.[/yellow]")
            self._queue.stop()

        # ── Collect outputs ───────────────────────────────────
        completed_outputs = self._board.get_completed_outputs()
        stats             = self._board.stats()

        # ── Derive session status ─────────────────────────────
        tasks_total  = stats.get("total", stats.get("total_tasks", 0))
        tasks_done   = stats.get("done", 0)
        tasks_failed = stats.get("failed", 0)
        avg_score    = stats.get("avg_score", 0.0)

        any_invalid = False
        for task in self._board.dag.all_tasks():
            s = getattr(task, "state", {}) or {}
            bs = s.get("build_status", "")
            d  = s.get("done", False)
            if bs.startswith("validation_") or bs.startswith("review_"):
                if bs not in ("validated", "success") or not d:
                    any_invalid = True
                    break

        if tasks_failed > 0 or tasks_done < tasks_total or any_invalid:
            session_status = "FAILED"
        elif avg_score is not None and avg_score < 0.75:
            session_status = "WARNING"
        else:
            session_status = "SUCCESS"

        # ── Update board to merging phase ─────────────────────
        self._board_view.set_phase("merging")

        # ── Merge ─────────────────────────────────────────────
        final_output = ""
        if completed_outputs:
            _print(
                f"\n[bold cyan]🔗 Merging "
                f"{len(completed_outputs)} output(s)...[/bold cyan]"
            )
            try:
                final_output = _run_merger(
                    outputs    = completed_outputs,
                    dept       = self.dept,
                    request    = request,
                    model      = cfg["model"],
                    session_id = self._board.meta.session_id,
                )
            except Exception as e:
                _log(f"merger failed: {e}")
                final_output = "\n\n---\n\n".join(
                    completed_outputs.values()
                )

        # ── Stop board view ───────────────────────────────────
        stats["session_status"] = session_status
        self._board_view.stop(stats=stats)

        # ── Write output file ─────────────────────────────────
        output_path = self._write_output(final_output, request)
        if output_path:
            self._board.register_artifact(output_path)

        # ── Print result panel ────────────────────────────────
        elapsed = round(time.time() - start_time, 1)
        self._print_result(stats, elapsed, output_path)

        # ── Background vault write ────────────────────────────
        threading.Thread(
            target = self._vault_write,
            args   = (request, final_output, stats),
            daemon = True,
        ).start()

        self._session_outputs.append(final_output)
        _log(
            f"run END | elapsed={elapsed}s tasks={stats.get('total_tasks')} "
            f"status={session_status}"
        )

        return {
            "final_output": final_output,
            "tasks":        self._board.dag.all_tasks(),
            "stats":        stats,
            "avg_score":    stats.get("avg_score"),
            "artifacts":    self._board.get_artifacts(),
            "warnings":     self._board.get_warnings(),
            "elapsed":      elapsed,
        }

    # ── Step 4 ────────────────────────────────────────────────

    def close(self) -> None:
        """Graceful shutdown."""
        _print(f"\n[dim]Closing {self.dept.upper()} session...[/dim]")

        if getattr(self, "_board_view", None):
            try:
                self._board_view.stop()
            except Exception as e:
                _log(f"board_view.stop error (non-fatal): {e}")

        if getattr(self, "_stm", None):
            try:
                self._stm.clear()
            except Exception as e:
                _log(f"stm.clear error (non-fatal): {e}")

        try:
            from core.model_manager import eject_after_agent
            eject_after_agent(self.dept)
        except Exception as e:
            _log(f"eject_after_agent error (non-fatal): {e}")

        if getattr(self, "_queue", None):
            try:
                self._queue.stop()
            except Exception as e:
                _log(f"queue.stop error (non-fatal): {e}")

        try:
            from core.dept_resource_manager import DeptResourceManager
            if self._cfg:
                DeptResourceManager.get().release_model(self._cfg["model"])
        except Exception as e:
            _log(f"resource_manager.release error (non-fatal): {e}")

        _log(f"session closed | dept={self.dept}")
        _print("[green]✦ Session closed.[/green]\n")

    # ══════════════════════════════════════════════════════════
    # INTERNAL HELPERS
    # ══════════════════════════════════════════════════════════

    def _write_output(
        self,
        content: str,
        request: str,
    ) -> Optional[str]:
        if not content:
            return None

        try:
            from core.config import OUTPUT_BASE_DIR
            base = OUTPUT_BASE_DIR
        except ImportError:
            base = os.path.join(_PROJECT_ROOT, "output")

        try:
            slug = re.sub(
                r"[^a-z0-9]+", "_", request[:40].lower()
            ).strip("_") or "output"
            ts   = time.strftime("%Y%m%d_%H%M%S")
            path = os.path.join(base, f"{self.dept}_{slug}_{ts}.md")
            os.makedirs(os.path.dirname(path), exist_ok=True)

            with open(path, "w", encoding="utf-8") as f:
                f.write(f"# {self.dept.upper()} Session Output\n\n")
                f.write(f"**Request:** {request[:200]}\n\n")
                f.write(
                    f"**Generated:** "
                    f"{time.strftime('%Y-%m-%d %H:%M:%S')}\n\n"
                )
                f.write("---\n\n")
                f.write(content)

            _log(f"output written: {path}")
            return path
        except Exception as e:
            _log(f"_write_output failed: {e}")
            return None

    def _vault_write(
        self,
        request: str,
        output:  str,
        stats:   Dict[str, Any],
    ) -> None:
        try:
            from memory.clawvault import store_lesson
            store_lesson(
                agent  = self.dept,
                domain = self.dept,
                lesson = (
                    f"Session: {stats.get('total_tasks')} tasks, "
                    f"score={stats.get('avg_score')}, "
                    f"time={stats.get('total_seconds')}s\n"
                    f"Request: {request[:200]}\n"
                    f"Output preview: {output[:400]}"
                ),
                run_id = (
                    self._board.meta.session_id
                    if self._board else ""
                ),
                tags   = [self.dept, "session_complete"],
            )
            _log("vault session write done")
        except Exception as e:
            _log(f"_vault_write background failed: {e}")

    def _print_result(
        self,
        stats:       Dict[str, Any],
        elapsed:     float,
        output_path: Optional[str],
    ) -> None:
        session_status = stats.get("session_status", "")
        failed         = stats.get("failed", 0)
        avg_score      = stats.get("avg_score")

        if not session_status:
            if failed > 0:
                session_status = "FAILED"
            elif avg_score is not None and avg_score < 0.75:
                session_status = "WARNING"
            else:
                session_status = "SUCCESS"

        if not _RICH or not console:
            print(
                f"\n[{session_status}] "
                f"Done: {stats.get('done')}/{stats.get('total_tasks')} "
                f"tasks in {elapsed}s"
            )
            return

        if session_status == "SUCCESS":
            border_style = "green"
            title        = "[bold green]✦ SESSION COMPLETE — SUCCESS ✦[/bold green]"
            status_line  = "[bold green]✅ All tasks passed review and validation[/bold green]"
        elif session_status == "WARNING":
            border_style = "yellow"
            title        = "[bold yellow]⚠  SESSION COMPLETE — WITH WARNINGS ⚠[/bold yellow]"
            status_line  = "[bold yellow]⚠  Build passed but avg score below threshold[/bold yellow]"
        else:
            border_style = "red"
            title        = "[bold red]✦ SESSION FAILED ✦[/bold red]"
            status_line  = "[bold red]❌ One or more tasks failed validation or review[/bold red]"

        lines = [
            status_line,
            "",
            f"[bold]Tasks[/bold]     : "
            f"{stats.get('done')}/{stats.get('total_tasks')} done  "
            f"{failed} failed  "
            f"{stats.get('skipped', 0)} skipped",
            f"[bold]Avg score[/bold] : {avg_score or '—'}",
            f"[bold]Time[/bold]      : {elapsed}s",
            f"[bold]Output[/bold]    : {output_path or 'none'}",
        ]
        llm_time  = stats.get("llm_wall_time")
        llm_calls = stats.get("llm_calls")
        if llm_time is not None:
            lines.append(
                f"[bold]LLM[/bold]       : {llm_time}s over {llm_calls} calls"
            )

        if stats.get("artifacts", 0) > 1:
            lines.append(
                f"[bold]Artifacts[/bold] : {stats['artifacts']} files written"
            )

        if session_status == "FAILED":
            failed_tasks = [
                t for t in self._board.dag.all_tasks()
                if (getattr(t, "state", {}) or {}).get("done") is False
            ]
            if failed_tasks:
                lines.append("")
                lines.append("[bold red]Failed tasks:[/bold red]")
                for t in failed_tasks[:5]:
                    s     = getattr(t, "state", {}) or {}
                    bs    = s.get("build_status", "unknown")
                    errs  = s.get("errors", []) or []
                    first = errs[0][:80] if errs else "no error detail"
                    lines.append(f"  • [red]{t.title}[/red] ({bs}) — {first}")

        console.print(Panel(
            "\n".join(lines),
            title        = title,
            border_style = border_style,
        ))

    def _error_result(
        self,
        msg:        str,
        start_time: float,
    ) -> Dict[str, Any]:
        _print(f"[red]❌ {msg}[/red]")
        _log(f"error_result: {msg}")
        return {
            "final_output": f"Error: {msg}",
            "tasks":        [],
            "stats":        {"session_status": "FAILED"},
            "avg_score":    None,
            "artifacts":    [],
            "warnings":     [msg],
            "elapsed":      round(time.time() - start_time, 1),
        }
    
    def _run_session_pipeline(self, request: str) -> None:
            """
            Run session-level planning nodes once before task decomposition.
            For Flutter this is:
                product → architect → planner
            """
            full = self._get_session_pipeline()

            pre_task_nodes: List[str] = []
            for node in full:
                if node in ("coder", "department", "validate", "analyze", "doc"):
                    break
                pre_task_nodes.append(node)

            if not pre_task_nodes:
                _log(f"_run_session_pipeline skipped | dept={self.dept}")
                return

            _print(
                f"\n[bold cyan]📐 Session planning: "
                f"{' → '.join(pre_task_nodes)}[/bold cyan]"
            )

            try:
                run_pipeline_nodes(
                    nodes=pre_task_nodes,
                    request=request,
                    dept=self.dept,
                    model=self._cfg["model"],
                    blackboard=self._board,
                )
                _log(f"_run_session_pipeline complete | nodes={pre_task_nodes}")
            except Exception as e:
                _log(f"_run_session_pipeline failed (non-fatal): {e}")
                _print(f"[yellow]⚠ Session planning skipped: {e}[/yellow]")

