# ============================================================
# engines/strategy_engine/nodes/coder_node.py — v10.1
#
# Changes from v10.0:
# - _parse_file_blocks(): multi-format parser handles ===FILE:===,
#   ```path:file, // FILE:, ## FILE:, --- file --- formats
# - Fallback chain: custom parser → write_generated_files → raw dump
# - System prompt auto-injects ===FILE:=== format instruction
# - Backend/model resolved from state (not hardcoded)
# - _needs_l10n() guard: only patch pubspec for l10n requests
# - Removed self-import cycle (_compact_block defined locally)
# - Cleaned up redundant try/except blocks
# ============================================================
from __future__ import annotations

import os
import re
import time
import traceback
from typing import Any, Dict, List, Optional, Tuple

try:
    import psutil
except ImportError:
    class _FakePsutil:
        class _Mem:
            used = 0
            total = 16 * 1024 ** 3
        @staticmethod
        def virtual_memory():
            return _FakePsutil._Mem()
    psutil = _FakePsutil()  # type: ignore

from rich.console import Console
from rich.table import Table
from rich.panel import Panel
from rich.text import Text

from meta_orchestrator.state import BuildState, compute_error_hash
from meta_orchestrator.langgraph_engine import _resolve_mode, _resolve_engine, _resolve_pipeline
from meta_orchestrator.persona_manager import select_persona as select_department_persona
from meta_orchestrator.persona_manager import ResolvedPersona

from engines.strategy_engine.nodes.prompt_builder import build_coder_prompt
from core.file_utils import write_generated_files

from llm.llm_client import call_model, DEFAULT_TIMEOUT as LLM_DEFAULT_TIMEOUT

try:
    from meta_orchestrator.task_engine import (
        tasks_from_dicts,
        tasks_to_dicts,
        mark_done,
        mark_failed,
    )
    _TASK_ENGINE_OK = True
except ImportError:
    _TASK_ENGINE_OK = False
    tasks_from_dicts = tasks_to_dicts = mark_done = mark_failed = None  # type: ignore

console = Console()

MAX_ERRORS_TRACKED = 20
DEFAULT_MAX_TOKENS = int(os.getenv("CODER_MAX_TOKENS", "4096"))

# ── Safe file extensions ──────────────────────────────────────
_SAFE_EXTENSIONS = {
    ".dart", ".yaml", ".yml", ".json", ".toml", ".md", ".txt",
    ".ts", ".tsx", ".js", ".jsx", ".py", ".go", ".rs", ".java",
    ".kt", ".swift", ".html", ".css", ".scss", ".sh", ".env",
    ".gradle", ".xml", ".plist", ".lock", ".arb", ".sql", ".proto",
}

# ── File block patterns (priority order, first match wins) ───
_FILE_PATTERNS: List[Tuple[str, re.Pattern]] = [
    # ===FILE: lib/main.dart===   ← primary LLM output format
    ("triple_eq", re.compile(
        r"===FILE:\s*(?P<path>[^\n=]+?)===[ \t]*\n"
        r"(?:```[a-zA-Z0-9_]*\n)?"
        r"(?P<body>.*?)"
        r"(?:```[ \t]*\n?)?"
        r"(?====FILE:|\Z)",
        re.DOTALL,
    )),
    # ```dart:lib/main.dart  or  ```lib/main.dart
    ("fenced_colon", re.compile(
        r"```[a-zA-Z0-9_]*:(?P<path>[^\n]+?)\n"
        r"(?P<body>.*?)"
        r"```",
        re.DOTALL,
    )),
    # // FILE: lib/main.dart  or  # FILE: lib/main.dart
    ("comment_file", re.compile(
        r"(?://|##+?)\s*FILE:\s*(?P<path>[^\n]+?)\n"
        r"(?:```[a-zA-Z0-9_]*\n)?"
        r"(?P<body>.*?)"
        r"(?:```[ \t]*\n?)?"
        r"(?=(?://|##+?)\s*FILE:|\Z)",
        re.DOTALL,
    )),
    # --- lib/main.dart ---
    ("dash_header", re.compile(
        r"-{3,}\s*(?P<path>[^\n\-][^\n]+?)\s*-{3,}[ \t]*\n"
        r"(?:```[a-zA-Z0-9_]*\n)?"
        r"(?P<body>.*?)"
        r"(?:```[ \t]*\n?)?"
        r"(?=-{3,}|\Z)",
        re.DOTALL,
    )),
]


def _is_safe_path(rel_path: str) -> bool:
    if ".." in rel_path or rel_path.startswith("/"):
        return False
    _, ext = os.path.splitext(rel_path)
    return not ext or ext.lower() in _SAFE_EXTENSIONS


def _parse_file_blocks(content: str, project_path: str) -> List[str]:
    """
    Multi-format file block parser.
    Tries each pattern in _FILE_PATTERNS in priority order.
    Returns list of absolute paths written to disk.
    """
    print("[parse_and_write_files] start")
    best_matches: Dict[str, str] = {}

    for pattern_name, pattern in _FILE_PATTERNS:
        matches = list(pattern.finditer(content))
        if not matches:
            continue
        for m in matches:
            rel_path = m.group("path").strip().lstrip("/")
            body = m.group("body").strip()
            if not rel_path or not body:
                continue
            if not _is_safe_path(rel_path):
                print(f"[parse_and_write_files] skipped unsafe path: {rel_path}")
                continue
            if rel_path not in best_matches:
                best_matches[rel_path] = body
        if best_matches:
            print(f"[parse_and_write_files] pattern={pattern_name} matched {len(best_matches)} blocks")
            break

    print(f"[parse_and_write_files] blocks: {len(best_matches)}")

    written: List[str] = []
    proj_norm = os.path.normpath(project_path)

    for rel_path, body in best_matches.items():
        abs_path = os.path.normpath(os.path.join(project_path, rel_path))
        if not abs_path.startswith(proj_norm):
            print(f"[parse_and_write_files] rejected path outside project: {abs_path}")
            continue
        try:
            os.makedirs(os.path.dirname(abs_path), exist_ok=True)
            with open(abs_path, "w", encoding="utf-8") as f:
                f.write(body)
                if not body.endswith("\n"):
                    f.write("\n")
            written.append(abs_path)
        except OSError as exc:
            print(f"[parse_and_write_files] write error {abs_path}: {exc}")

    return written


def _compact_block(text: str, max_chars: int = 2000) -> str:
    if not text:
        return ""
    return text[:max_chars] + ("…" if len(text) > max_chars else "")


def _resolve_request(state: Dict[str, Any]) -> str:
    for key in ("original_request", "user_request", "request", "prompt"):
        value = state.get(key)
        if isinstance(value, str) and value.strip():
            return value.strip()
    return ""


def _resolve_project_path(state: Dict[str, Any]) -> str:
    for key in ("output_dir", "project_path"):
        value = state.get(key)
        if isinstance(value, str) and value.strip():
            return value.strip()
    return ""


def _resolve_backend_and_model(state: Dict[str, Any]) -> Tuple[str, str]:
    backend = (
        state.get("current_backend_name") or state.get("backend") or "Ollama"
    )
    model = (
        state.get("current_model_name") or state.get("model_name") or "qwen2.5-coder:7b"
    )
    return str(backend), str(model)


def _unique_keep_order(items: List[str]) -> List[str]:
    out: List[str] = []
    seen: set = set()
    for item in items:
        if item and item not in seen:
            seen.add(item)
            out.append(item)
    return out


def _get_current_task_summary(state: Dict[str, Any]) -> str:
    if not _TASK_ENGINE_OK or not tasks_from_dicts:
        return ""
    current_id = state.get("current_task_id") or state.get("active_task_id") or ""
    tasks_data = state.get("tasks") or []
    if not current_id or not tasks_data:
        return ""
    try:
        tasks = tasks_from_dicts(tasks_data)
    except Exception:
        return ""
    for t in tasks:
        if t.id == current_id:
            dept = t.department or "-"
            role = getattr(t, "role_required", "") or "-"
            return f"[{t.id}] {dept}/{role} — {t.title or ''}"
    return ""


def _log(msg: str) -> None:
    try:
        from core.utils import log_to_file
        log_to_file(msg)
    except Exception:
        pass


def _needs_l10n(request: str) -> bool:
    return any(k in request.lower() for k in (
        "l10n", "localiz", "localise", "i18n",
        "multilang", "multi-language", "vietnamese", "translation",
    ))


_FILE_FORMAT_INSTRUCTION = (
    "\n\nIMPORTANT — Output every file using this EXACT format:\n"
    "===FILE: relative/path/to/file.ext===\n"
    "<full file contents here>\n\n"
    "===FILE: another/file.ext===\n"
    "<full file contents here>\n\n"
    "Rules:\n"
    "- Use ===FILE: path=== headers, NOT markdown code fences\n"
    "- Output EVERY file needed (never truncate or summarise)\n"
    "- Relative paths from project root (e.g. lib/main.dart, pubspec.yaml)\n"
)


def _coder_system_prompt(state: Dict[str, Any]) -> str:
    mode   = _resolve_mode(state)
    engine = _resolve_engine(state)

    if mode in {"fix", "debug"}:
        base = (
            "You are a senior engineer performing a bugfix/debug pass.\n"
            "Given existing code, tests, and errors, identify the minimal, "
            "safe change that resolves the issue without rewriting everything.\n"
        )
    elif engine == "react_engine":
        base = (
            "You are a senior React/frontend engineer.\n"
            "Implement new UI features using idiomatic React and the existing "
            "architecture, keeping components small and testable.\n"
        )
    elif engine == "node_engine":
        base = (
            "You are a senior Node.js/backend engineer.\n"
            "Implement clean REST/HTTP handlers and services that fit the "
            "existing project structure and error-handling patterns.\n"
        )
    elif engine == "devops_engine":
        base = (
            "You are a senior DevOps/SRE engineer.\n"
            "Design or modify infra-as-code, CI/CD, and observability configs "
            "to support the requested behavior safely.\n"
        )
    else:
        base = (
            "You are a senior software engineer.\n"
            "Design and implement the requested functionality in a way that fits "
            "the existing project architecture and style.\n"
        )

    return base + _FILE_FORMAT_INSTRUCTION


def _show_agent_start(agent_name, persona, task, model, backend, ram_before, current_task_summary=""):
    console.print()
    header = Text.assemble(
        ("🤖 AGENT: ", "bold cyan"), (agent_name.upper(), "bold green"),
        ("\n   Role: ", "dim"), (persona.title if persona else "Coder", "yellow"),
        ("\n   Backend: ", "dim"), (backend, "magenta"),
    )
    if current_task_summary:
        header.append("\n   Task: ", style="dim")
        header.append(current_task_summary, style="white")
    console.print(Panel(header, title="[bold blue]▶ Starting Agent Task[/bold blue]",
                        border_style="blue", padding=(1, 2)))
    table = Table(show_header=False, box=None, padding=(0, 2))
    table.add_column("Key", style="cyan", width=20)
    table.add_column("Value", style="white")
    table.add_row("📋 Task",       task[:90] + ("..." if len(task) > 90 else ""))
    table.add_row("🎯 Model",      model)
    table.add_row("💡 Backend",    backend)
    table.add_row("💾 RAM Before", f"{ram_before:.2f} GB")
    table.add_row("⏰ Started",    time.strftime("%H:%M:%S"))
    console.print(table)
    console.print("  [dim]⏳ Generating response...[/dim]")


def _show_agent_end(agent_name, success, duration, ram_before, ram_after,
                    prompt_tokens=0, completion_tokens=0, tps=0.0, result="", error=""):
    color = "green" if success else "red"
    icon  = "✅" if success else "❌"
    delta = (ram_after - ram_before) * 1024
    console.print()
    console.print(Panel(
        Text.assemble(
            (f"{icon} ", f"bold {color}"), ("COMPLETED: ", f"bold {color}"),
            (agent_name.upper(), "bold white"), ("\n   Duration: ", "dim"),
            (f"{duration:.2f}s", "cyan"),
        ),
        title=f"[bold {color}]◆ Agent Finished[/bold {color}]",
        border_style=color, padding=(1, 2),
    ))
    table = Table(show_header=False, box=None, padding=(0, 2))
    table.add_column("Metric", style="cyan", width=20)
    table.add_column("Value",  style="white")
    table.add_row("⏱ Duration",  f"{duration:.2f} seconds")
    table.add_row("💾 RAM Delta", f"{delta:+.1f} MB")
    table.add_row("📊 RAM After", f"{ram_after:.2f} GB")
    if prompt_tokens    > 0: table.add_row("🔤 Input Tokens",  f"{prompt_tokens:,}")
    if completion_tokens > 0: table.add_row("📝 Output Tokens", f"{completion_tokens:,}")
    if tps              > 0: table.add_row("⚡ Tokens/sec",    f"{tps:.1f}")
    if result:               table.add_row("📤 Result",        result[:120])
    if error:                table.add_row("❌ Error",         error[:140])
    console.print(table)


def _build_result_base(state, iteration, backend, model, persona):
    return {
        "current_agent":        getattr(persona, "role_id", "coder"),
        "iteration":            iteration + 1,
        "llm_backend":          backend,
        "last_model":           model,
        "current_model_name":   model,
        "current_backend_name": backend,
        "done":                 False,
    }


def coder_node(state: Dict[str, Any]) -> Dict[str, Any]:
    try:
        from core.model_manager import release_agent_slot as _release_agent_slot
    except ImportError:
        _release_agent_slot = lambda name: None  # noqa

    agent_cfg  = state.get("agent_config")
    agent_name = agent_cfg.agent_name if agent_cfg else "coder"
    iteration  = int(state.get("iteration", 0) or 0)
    persona: Optional[ResolvedPersona] = None
    backend, model = _resolve_backend_and_model(state)
    start_time_for_error = time.time()

    try:
        request      = _resolve_request(state)
        project_path = _resolve_project_path(state)
        project_mode = _resolve_mode(state)

        if not request:      raise ValueError("No request found in state")
        if not project_path: raise ValueError("No project path found in state")

        working_state         = dict(state)
        working_state["mode"] = project_mode

        persona      = select_department_persona(working_state)
        role_for_llm = getattr(persona, "role_id", "coder")

        system_prompt_core = persona.system_prompt or _coder_system_prompt(working_state)
        if "===FILE:" not in system_prompt_core:
            system_prompt_core += _FILE_FORMAT_INSTRUCTION
        system = system_prompt_core

        skill_context = str(working_state.get("skill_context", "") or "").strip()
        if skill_context:
            system += f"\n\n## Skill Context\n{_compact_block(skill_context, 2000)}"
        else:
            try:
                from core.skill_loader import inject_skill_into_prompt
                system = inject_skill_into_prompt(
                    system, domain=working_state.get("domain", ""), request=request)
            except Exception:
                pass

        try:
            from memory.chroma_store import build_memory_context
            memory_ctx = build_memory_context(request, n=2, max_tokens=300)
            if memory_ctx:
                system += f"\n\n## Relevant Memory Context\n{memory_ctx}"
        except Exception:
            pass

        ram_before           = psutil.virtual_memory().used / (1024 ** 3)
        current_task_summary = _get_current_task_summary(working_state)
        task_desc            = f"Generate {working_state.get('framework', 'project')} code"

        _show_agent_start(agent_name=agent_name, persona=persona, task=task_desc,
                          model=model, backend=backend, ram_before=ram_before,
                          current_task_summary=current_task_summary)

        prompt     = build_coder_prompt(request, persona, working_state)
        timeout    = int(working_state.get("llm_timeout",    LLM_DEFAULT_TIMEOUT))
        max_tokens = int(working_state.get("llm_max_tokens", DEFAULT_MAX_TOKENS))

        start_time = time.time()
        content, stats = call_model(
            role=role_for_llm, prompt=prompt, system=system,
            temperature=getattr(persona, "temperature", 0.3),
            max_tokens=max_tokens, timeout=timeout, show_progress=False,
        )
        duration  = time.time() - start_time
        ram_after = psutil.virtual_memory().used / (1024 ** 3)

        if not content or not content.strip():
            raise ValueError("Model returned empty content")

        # Stage 1: custom multi-format parser
        files_written = _parse_file_blocks(content, project_path)

        # Stage 2: fallback to core.file_utils
        if not files_written:
            print("[coder_node] custom parser: 0 blocks — trying write_generated_files")
            try:
                files_written = write_generated_files(project_path=project_path, content=content)
                print(f"[coder_node] write_generated_files: {len(files_written)} files")
            except Exception as fe:
                print(f"[coder_node] write_generated_files failed: {fe}")
                files_written = []

        # Stage 3: raw dump for debugging
        if not files_written:
            dump_path = os.path.join(project_path, "coder_output_raw.txt")
            try:
                with open(dump_path, "w", encoding="utf-8") as f:
                    f.write(content)
                print(f"[coder_node] WARNING: 0 files written — raw dump → {dump_path}")
            except OSError:
                pass

        print(f"[coder_node] files_written ({len(files_written)}): {files_written[:5]}")

        _show_agent_end(agent_name=agent_name, success=True, duration=duration,
                        ram_before=ram_before, ram_after=ram_after,
                        prompt_tokens=int(stats.get("input_tokens", 0)),
                        completion_tokens=int(stats.get("output_tokens", 0)),
                        tps=float(stats.get("tokens_per_second", 0.0)),
                        result=f"{len(files_written)} files written, {len(content)} chars returned")

        try:
            from core.run_logger import NodeExperienceLogger
            NodeExperienceLogger.record(
                run_id=working_state.get("run_id", ""), node="coder",
                model=stats.get("model", model), prompt=prompt[:4000],
                response=content[:4000], domain=working_state.get("domain", ""),
                category=working_state.get("request_category", ""), persona=role_for_llm,
                inference_time_s=float(stats.get("duration", duration)),
                prompt_tokens_actual=int(stats.get("input_tokens", 0)),
                completion_tokens_actual=int(stats.get("output_tokens", 0)),
                temperature=float(getattr(persona, "temperature", 0.3)),
            )
        except Exception:
            pass

        result: Dict[str, Any] = {
            **_build_result_base(working_state, iteration, backend,
                                 stats.get("model", model), persona),
            "coder_output":   content,
            "files_written":  _unique_keep_order(
                list(state.get("files_written", [])) + files_written),
            "active_persona": role_for_llm,
            "last_error_hash": None,
            "errors":         list(state.get("errors", []))[:MAX_ERRORS_TRACKED],
            "build_status":   "coded",
            "done":           True,
        }

        if _TASK_ENGINE_OK and tasks_from_dicts:
            try:
                tasks_raw = working_state.get("tasks", [])
                active_id = (working_state.get("active_task_id")
                             or working_state.get("current_task_id"))
                if tasks_raw and active_id:
                    tasks = tasks_from_dicts(tasks_raw)
                    for t in tasks:
                        if t.id == active_id:
                            mark_done(t, agent_name,
                                      artifact_paths=result.get("files_written") or [])
                            break
                    working_state["tasks"] = tasks_to_dicts(tasks)
                    result["tasks"] = working_state["tasks"]
            except Exception:
                pass

        try:
            from meta_orchestrator.memory.artifacts import save_artifacts
            from meta_orchestrator.memory.agents import record_task_outcome
            project_id = working_state.get("run_id") or working_state.get("project_id", "unknown")
            active_id  = (working_state.get("active_task_id")
                          or working_state.get("current_task_id") or "")
            if result.get("files_written") and active_id:
                save_artifacts(project_id=project_id, task_id=active_id,
                               paths=result["files_written"], kind="code")
            record_task_outcome(agent_name, success=True)
        except Exception:
            pass

        return result

    except Exception as e:
        error_msg = str(e)
        duration  = time.time() - start_time_for_error
        ram_after = psutil.virtual_memory().used / (1024 ** 3)
        _show_agent_end(agent_name=agent_name, success=False, duration=duration,
                        ram_before=psutil.virtual_memory().used / (1024 ** 3),
                        ram_after=ram_after, error=error_msg)
        traceback.print_exc()
        _log(f"coder_node EXCEPTION:\n{traceback.format_exc()}")

        existing_errors = list(state.get("errors", []))
        existing_errors.append(error_msg)
        existing_errors = existing_errors[-MAX_ERRORS_TRACKED:]

        result: Dict[str, Any] = {
            **_build_result_base(state, iteration, backend, model, persona),
            "coder_output":    f"Error: {error_msg}",
            "errors":          existing_errors,
            "last_error_hash": compute_error_hash(error_msg),
            "build_status":    "coder_error",
            "done":            False,
        }

        if _TASK_ENGINE_OK and tasks_from_dicts:
            try:
                tasks_raw = state.get("tasks", [])
                active_id = state.get("active_task_id") or state.get("current_task_id")
                if tasks_raw and active_id:
                    tasks = tasks_from_dicts(tasks_raw)
                    for t in tasks:
                        if t.id == active_id:
                            mark_failed(t, error_msg, agent_name)
                            break
                    result["tasks"] = tasks_to_dicts(tasks)
            except Exception:
                pass

        try:
            from meta_orchestrator.memory.agents import record_task_outcome
            record_task_outcome(agent_name, success=False)
        except Exception:
            pass

        return result

    finally:
        _release_agent_slot(agent_name)


def frontend_node(state: Dict[str, Any]) -> Dict[str, Any]:
    return coder_node({**state, "domain": "frontend"})

def backend_node(state: Dict[str, Any]) -> Dict[str, Any]:
    return coder_node({**state, "domain": "backend"})

def mobile_node(state: Dict[str, Any]) -> Dict[str, Any]:
    return coder_node({**state, "domain": "mobile"})

def devops_node(state: Dict[str, Any]) -> Dict[str, Any]:
    return coder_node({**state, "domain": "devops"})

def data_node(state: Dict[str, Any]) -> Dict[str, Any]:
    return coder_node({**state, "domain": "data_engineering"})

def ml_node(state: Dict[str, Any]) -> Dict[str, Any]:
    return coder_node({**state, "domain": "data_science"})


__all__ = [
    "coder_node",
    "frontend_node", "backend_node", "mobile_node",
    "devops_node", "data_node", "ml_node",
]