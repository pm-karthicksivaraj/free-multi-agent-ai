# ============================================================
# meta_orchestrator/dept_session.py — v4
#
# FIX 1+4 (real fix):
#   - _run_scaffold() now stores actual_path + pkg_name into
#     self._board via write_context() — the correct blackboard API.
#     No more AttributeError on .state
#
#   - LLMQueue.run_until_done() receives scaffold_override so
#     run_task_pipeline() uses the scaffold dir instead of
#     regenerating a new slug path.
#
#   - _board.state property shim added as safety fallback
#     (catches any other node that still calls .state).
# ============================================================
from __future__ import annotations

import os
import re
import sys
import time
import threading
import traceback
from typing import Any, Dict, List, Optional

_HERE         = os.path.dirname(os.path.abspath(__file__))
_PROJECT_ROOT = os.path.abspath(os.path.join(_HERE, ".."))
for _p in (_PROJECT_ROOT, _HERE):
    if _p not in sys.path:
        sys.path.insert(0, _p)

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

from meta_orchestrator.task_dag               import TaskNode, TaskStatus
from meta_orchestrator.dept_blackboard        import DeptBlackboard
from meta_orchestrator.dept_supervisor        import DeptSupervisor
from meta_orchestrator.llm_queue              import LLMQueue
from meta_orchestrator.dept_short_term_memory import DeptShortTermMemory
from meta_orchestrator.dept_board_view        import DeptBoardView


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


def _load_dept_config(dept: str) -> Dict[str, Any]:
    dept_key   = _DEPT_SHORT_MAP.get(dept, dept)
    dept_data: Dict[str, Any] = {}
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


class DeptSession:

    def __init__(self, dept: str) -> None:
        self.dept = dept.lower().strip()
        self._cfg:             Optional[Dict[str, Any]]      = None
        self._board:           Optional[DeptBlackboard]      = None
        self._board_view:      Optional[DeptBoardView]       = None
        self._queue:           Optional[LLMQueue]            = None
        self._supervisor:      Optional[DeptSupervisor]      = None
        self._stm:             Optional[DeptShortTermMemory] = None
        self._session_outputs: List[str]                     = []

        # ── FIX: scaffold override stored here, passed to queue ──
        # This is the single source of truth for the project dir.
        # It is set by _run_scaffold() and read by run() when
        # calling queue.run_until_done(). The queue passes it into
        # make_initial_state() so coder/validate/doc all use the
        # same folder that flutter create actually built.
        self._scaffold_override: Optional[Dict[str, str]] = None

    def load(self) -> "DeptSession":
        self._cfg = _load_dept_config(self.dept)
        _log(f"load | dept={self.dept} model={self._cfg['model']} pipeline={self._cfg['pipeline']}")
        return self

    def start(self) -> None:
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
                title="[bold green]✦ DEPT SESSION STARTED[/bold green]",
                border_style="green",
            ))
        else:
            print(f"\n=== DEPT SESSION: {self.dept.upper()} ===")
            print(f"  Model    : {cfg['model']}")
            print(f"  Pipeline : {' → '.join(cfg['pipeline'])}")

    def run(self, request: str) -> Dict[str, Any]:
        if not self._cfg:
            self.load()

        cfg        = self._cfg
        start_time = time.time()
        _log(f"run START | dept={self.dept} request_len={len(request)}")

        self._board = DeptBlackboard(
            dept        = self.dept,
            model       = cfg["model"],
            persona_id  = cfg["persona_id"],
            pipeline    = cfg["pipeline"],
            rubric_path = cfg.get("rubric_path"),
        )
        self._queue = LLMQueue(model=cfg["model"], max_threads=1)
        self._supervisor = DeptSupervisor(dept=self.dept, model=cfg["model"])

        self._stm = DeptShortTermMemory(
            session_id=self._board.meta.session_id,
            dept=self.dept,
        )
        self._board.stm = self._stm

        # Reset scaffold override for this request
        self._scaffold_override = None

        project_mode = self._pick_project_mode()

        scaffold_context = ""
        if project_mode == "new":
            scaffold_context = self._run_scaffold(request)

        enriched_request = request
        if scaffold_context:
            enriched_request = request + scaffold_context

        _print("\n[bold cyan]🔍 Analyzing request...[/bold cyan]")
        try:
            tasks = self._supervisor.decompose(
                enriched_request, self._board,
                project_mode=project_mode,
            )
        except Exception as e:
            _log(f"supervisor.decompose failed: {e}")
            tasks = []

        if not tasks:
            return self._error_result("Task decomposition produced no tasks.", start_time)

        self._supervisor.display_plan(tasks)
        self._board.display_dag()

        if len(tasks) > 1 and sys.stdin.isatty():
            try:
                confirm = input(f"  ▶ Run {len(tasks)} tasks? [Y/n] ").strip().lower()
                if confirm == "n":
                    _print("[yellow]Session task cancelled by user.[/yellow]")
                    return self._error_result("Cancelled by user.", start_time)
            except (EOFError, KeyboardInterrupt):
                pass

        self._board_view = DeptBoardView(
            dept=self.dept,
            session_id=self._board.meta.session_id,
            total=len(tasks),
        )
        for t in tasks:
            self._board_view.register_task(t)
        self._board_view.start()
        self._board_view.set_phase("executing")

        _print(f"\n[bold green]🚀 Executing {len(tasks)} task(s)...[/bold green]\n")
        try:
            self._queue.run_until_done(
                blackboard        = self._board,
                request           = request,
                # ── FIX: pass scaffold_override so LLMQueue injects
                # output_dir/project_path/package_name into every
                # make_initial_state() call, overriding the slug path
                # that run_task_pipeline() would otherwise generate.
                scaffold_override = self._scaffold_override,
                on_task_start     = lambda t:    self._board_view.update_task(t),
                on_task_done      = lambda t, s: self._board_view.update_task(t),
                on_task_failed    = lambda t, e: self._board_view.update_task(t),
            )
        except KeyboardInterrupt:
            _print("\n[yellow]⚠️  Session interrupted by user.[/yellow]")
            self._queue.stop()

        completed_outputs = self._board.get_completed_outputs()
        stats             = self._board.stats()

        self._board_view.set_phase("merging")

        final_output = ""
        if completed_outputs:
            _print(f"\n[bold cyan]🔗 Merging {len(completed_outputs)} output(s)...[/bold cyan]")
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
                final_output = "\n\n---\n\n".join(completed_outputs.values())

        self._board_view.stop(stats=stats)

        output_path = self._write_output(final_output, request)
        if output_path:
            self._board.register_artifact(output_path)

        elapsed = round(time.time() - start_time, 1)
        self._print_result(stats, elapsed, output_path)

        threading.Thread(
            target=self._vault_write,
            args=(request, final_output, stats),
            daemon=True,
        ).start()

        self._session_outputs.append(final_output)
        _log(f"run END | elapsed={elapsed}s tasks={stats.get('total_tasks')}")

        return {
            "final_output": final_output,
            "tasks":        self._board.dag.all_tasks(),
            "stats":        stats,
            "avg_score":    stats.get("avg_score"),
            "artifacts":    self._board.get_artifacts(),
            "warnings":     self._board.get_warnings(),
            "elapsed":      elapsed,
        }

    def _pick_project_mode(self) -> str:
        if not sys.stdin.isatty():
            return "new"
        if _RICH and console:
            console.print(
                "\n[bold cyan]Project mode?[/bold cyan]  "
                "[dim](N = new scaffold   E = existing codebase)[/dim]"
            )
        else:
            print("\nProject mode? [N]ew or [E]xisting")
        try:
            choice = input("  → ").strip().lower()
        except (EOFError, KeyboardInterrupt):
            choice = ""
        mode = "existing" if choice in ("e", "existing") else "new"
        _print(f"  [dim]Project mode set to [bold]{mode.upper()}[/bold][/dim]")
        _log(f"project_mode={mode}")
        return mode

    def _run_scaffold(self, request: str) -> str:
        """
        Run scaffold_node and store results in self._scaffold_override.

        self._scaffold_override is a plain dict:
            { "output_dir": "/path/counter", "package_name": "counter" }

        It is passed to LLMQueue.run_until_done() → run_task_pipeline()
        → make_initial_state(), which uses it instead of generating a
        new slug-based path. This is the only place that needs changing
        — no .state attribute, no board mutation required.
        """
        try:
            from core.config import OUTPUT_BASE_DIR
            base = OUTPUT_BASE_DIR
        except ImportError:
            base = os.path.join(_PROJECT_ROOT, "output")

        _SLUG_STOPWORDS = frozenset([
            'a', 'an', 'the', 'app', 'create', 'build', 'make',
            'simple', 'basic', 'demo', 'test', 'new', 'flutter',
            'dart', 'with', 'for', 'and', 'or', 'using', 'in', 'my',
        ])
        words = [
            w for w in re.split(r'\W+', request.lower())
            if w and len(w) > 1 and w not in _SLUG_STOPWORDS
        ]
        slug = "_".join(words[:2]) or "my_app"
        slug = re.sub(r"[^a-z0-9_]", "", slug)[:20]
        if not slug or not slug[0].isalpha():
            slug = "my_app"

        project_path = os.path.join(base, slug)

        try:
            from engines.strategy_engine.nodes.scaffold_node import scaffold_node

            _print(
                f"\n[bold cyan]🧱 Scaffolding project...[/bold cyan] "
                f"[dim]{project_path}[/dim]"
            )

            scaffold_state: Dict[str, Any] = {
                "dept":         self.dept,
                "domain":       self.dept,
                "framework":    self.dept,
                "project_name": slug,
                "package_name": slug,
                "project_path": project_path,
                "output_dir":   project_path,
                "request":      request,
                "project_mode": "new",
            }

            result_state = scaffold_node(scaffold_state)
            manifest     = result_state.get("scaffold_manifest", {})
            verified     = manifest.get("verified",      False)
            cmds         = manifest.get("commands_run",  [])
            files_count  = manifest.get("files_created", 0)
            notes        = manifest.get("notes",         [])

            # ── THE REAL FIX ──────────────────────────────────────
            # Read the actual path that scaffold_node used.
            # Store it in self._scaffold_override (a plain dict).
            # DO NOT touch self._board.state — that attribute doesn't exist.
            # run() will pass this dict to queue.run_until_done() which
            # injects it into make_initial_state() for every task.
            actual_path = (
                result_state.get("output_dir")        # scaffold_node sets this
                or manifest.get("project_path")
                or project_path
            )
            pkg_name = (
                result_state.get("package_name")
                or manifest.get("package_name")
                or slug
            )

            self._scaffold_override = {
                "output_dir":   actual_path,
                "project_path": actual_path,
                "package_name": pkg_name,
                "scaffolded":   "true",               # sentinel for pipeline
            }

            # Also write into blackboard context so task prompts can read it
            self._board.write_context("output_dir",   actual_path)
            self._board.write_context("project_path", actual_path)
            self._board.write_context("package_name", pkg_name)
            self._board.write_context("scaffolded",   "true")

            _log(
                f"scaffold_override set | "
                f"actual_path={actual_path} pkg_name={pkg_name}"
            )

            if verified:
                _print(
                    f"  [green]✅ Scaffold complete[/green]  "
                    f"[dim]{files_count} files  "
                    f"cmds: {', '.join(cmds[:3])}[/dim]"
                )
            else:
                _print(
                    f"  [yellow]⚠ Scaffold finished with issues[/yellow]  "
                    f"[dim]{'; '.join(notes[:2])}[/dim]"
                )

            existing_files = result_state.get("existing_files", [])
            file_summary   = ", ".join(existing_files[:12]) or "none"

            context = (
                f"\n\n[SCAFFOLD ALREADY COMPLETE — DO NOT RECREATE]\n"
                f"Project path   : {actual_path}\n"
                f"Package name   : {pkg_name}\n"
                f"Framework      : {self.dept}\n"
                f"Commands run   : {', '.join(cmds)}\n"
                f"Files created  : {files_count} ({file_summary})\n"
                f"\nCRITICAL PLANNING RULES:\n"
                f"- NEVER generate tasks for: flutter create, pub get, npm init,\n"
                f"  project setup, folder structure, pubspec.yaml, package.json.\n"
                f"  These are already done.\n"
                f"- ONLY generate tasks for the business logic/features requested.\n"
                f"- If the request is simple (counter, demo, basic, hello world):\n"
                f"  return EXACTLY 1 task covering all logic.\n"
                f"- If medium complexity: max 3 tasks.\n"
                f"- Never exceed 4 tasks unless the user explicitly asked for\n"
                f"  multiple distinct features.\n"
            )

            _log(f"scaffold done: verified={verified} files={files_count} path={actual_path}")
            return context

        except ImportError:
            _log("scaffold_node not importable — skipping")
            _print("  [yellow]⚠ scaffold_node not found — coder will handle files[/yellow]")
            return ""
        except Exception as e:
            _log(f"_run_scaffold error: {e}")
            _print(f"  [yellow]⚠ Scaffold failed ({e}) — continuing[/yellow]")
            return ""

    def close(self) -> None:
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

    def _write_output(self, content: str, request: str) -> Optional[str]:
        if not content:
            return None
        try:
            from core.config import OUTPUT_BASE_DIR
            base = OUTPUT_BASE_DIR
        except ImportError:
            base = os.path.join(_PROJECT_ROOT, "output")
        try:
            slug = re.sub(r"[^a-z0-9]+", "_", request[:40].lower()).strip("_") or "output"
            ts   = time.strftime("%Y%m%d_%H%M%S")
            path = os.path.join(base, f"{self.dept}_{slug}_{ts}.md")
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, "w", encoding="utf-8") as f:
                f.write(f"# {self.dept.upper()} Session Output\n\n")
                f.write(f"**Request:** {request[:200]}\n\n")
                f.write(f"**Generated:** {time.strftime('%Y-%m-%d %H:%M:%S')}\n\n")
                f.write("---\n\n")
                f.write(content)
            _log(f"output written: {path}")
            return path
        except Exception as e:
            _log(f"_write_output failed: {e}")
            return None

    def _vault_write(self, request: str, output: str, stats: Dict[str, Any]) -> None:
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
                run_id = self._board.meta.session_id if self._board else "",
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
        if not _RICH or not console:
            print(f"\nDone: {stats.get('done')}/{stats.get('total_tasks')} tasks in {elapsed}s")
            return

        failed = stats.get("failed", 0)
        colour = "green" if failed == 0 else "yellow"
        lines = [
            f"[bold]Tasks[/bold]     : "
            f"{stats.get('done')}/{stats.get('total_tasks')} done  "
            f"{failed} failed  "
            f"{stats.get('skipped', 0)} skipped",
            f"[bold]Avg score[/bold] : {stats.get('avg_score') or '—'}",
            f"[bold]Time[/bold]      : {elapsed}s",
            f"[bold]Output[/bold]    : {output_path or 'none'}",
        ]
        if stats.get("artifacts", 0) > 1:
            lines.append(f"[bold]Artifacts[/bold] : {stats['artifacts']} files written")
        console.print(Panel(
            "\n".join(lines),
            title=(
                "[bold green]✦ SESSION COMPLETE[/bold green]"
                if failed == 0
                else "[bold yellow]⚠ SESSION PARTIAL[/bold yellow]"
            ),
            border_style=colour,
        ))

    def _error_result(self, msg: str, start_time: float) -> Dict[str, Any]:
        _print(f"[red]❌ {msg}[/red]")
        _log(f"error_result: {msg}")
        return {
            "final_output": f"Error: {msg}",
            "tasks":        [],
            "stats":        {},
            "avg_score":    None,
            "artifacts":    [],
            "warnings":     [msg],
            "elapsed":      round(time.time() - start_time, 1),
        }
