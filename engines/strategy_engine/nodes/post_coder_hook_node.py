# ============================================================
# engines/strategy_engine/nodes/post_coder_hook_node.py — v3
#
# Fixes applied:
# C16: flutter pub get / build_runner run WITHOUT cwd guard for pubspec.yaml
#       → now checks for pubspec.yaml before running any Flutter commands
# C17: build_runner step used deprecated "flutter pub run" — updated to "dart run"
# C18: project path guard checked os.path.exists but not pubspec.yaml presence
# C19: _run_cmd returns empty string cwd="" silently — added assertion
# L16: gen-l10n should use "flutter gen-l10n" but also fall back to intl tool
# L17: errors_added used len() arithmetic — simplified with before/after snapshot
# L18: hook_log join used ":" split to abbreviate — now uses full step names
# ============================================================
from __future__ import annotations

import os
import subprocess
import sys
from typing import Any, Dict, List, Tuple

try:
    from meta_orchestrator.todos_engine import get_engine_from_state
    _TODOS_OK = True
except ImportError:
    _TODOS_OK = False
    def get_engine_from_state(state): return None

_NODE_DIR    = os.path.dirname(os.path.abspath(__file__))
_ENGINE_DIR  = os.path.abspath(os.path.join(_NODE_DIR, ".."))
_PROJECT_ROOT= os.path.abspath(os.path.join(_ENGINE_DIR, "..", ".."))
for _p in (_PROJECT_ROOT,):
    if _p not in sys.path:
        sys.path.insert(0, _p)

try:
    from rich.console import Console
    from rich.table   import Table
    from rich         import box as rich_box
    _console  = Console()
    _HAS_RICH = True
except ImportError:
    _HAS_RICH = False

try:
    from core.progress_display import NodeProgress
except ImportError:
    class NodeProgress:
        def __init__(self, *a, **kw): pass
        def start(self): pass
        def stop(self, label="", colour=""): pass
        def __enter__(self): return self
        def __exit__(self, *a): return False

try:
    from core.model_manager import release_agent_slot as _release_agent_slot
except ImportError:
    def _release_agent_slot(name: str) -> None: pass

_hook_task_counter = 0

def _log(msg: str) -> None:
    try:
        from core.utils import log_to_file
        log_to_file(msg)
    except Exception:
        pass

def _run_cmd(cmd: List[str], cwd: str, timeout: int = 120) -> Tuple[bool, str]:
    """Run a shell command, return (success, output)."""
    # C19 FIX: assert cwd is non-empty and exists before attempting subprocess
    if not cwd:
        return False, "Command skipped — cwd is empty"
    if not os.path.isdir(cwd):
        return False, f"Command skipped — cwd does not exist: {cwd}"
    try:
        result = subprocess.run(
            cmd, cwd=cwd,
            capture_output=True, text=True,
            timeout=timeout,
        )
        output = (result.stdout + result.stderr).strip()
        return result.returncode == 0, output[:1000]
    except subprocess.TimeoutExpired:
        return False, f"Command timed out after {timeout}s: {' '.join(cmd)}"
    except FileNotFoundError as e:
        return False, f"Command not found: {e}"
    except Exception as e:
        return False, f"Exception: {e}"

def _has_pubspec(project: str) -> bool:
    """C16 FIX: check pubspec.yaml exists before any Flutter command."""
    return os.path.isfile(os.path.join(project, "pubspec.yaml"))

def _has_hive_models(project: str) -> bool:
    skip = {".dart_tool", "build", ".git"}
    lib_path = os.path.join(project, "lib")
    if not os.path.isdir(lib_path):
        return False
    for root, dirs, files in os.walk(lib_path):
        dirs[:] = [d for d in dirs if d not in skip]
        for fname in files:
            if fname.endswith(".dart") and not fname.endswith(".g.dart"):
                try:
                    with open(os.path.join(root, fname), encoding="utf-8") as f:
                        if "@HiveType" in f.read():
                            return True
                except Exception:
                    pass
    return False

def _has_l10n(project: str) -> bool:
    return os.path.isfile(os.path.join(project, "l10n.yaml"))

def _resolve_model_backend(state: Dict[str, Any]) -> Tuple[str, str]:
    model = (
        state.get("current_model_name")
        or state.get("last_model")
        or state.get("selected_coder")
        or "n/a"
    )
    backend = (
        state.get("current_backend_name")
        or state.get("llm_backend")
        or "n/a"
    )
    return str(model), str(backend)

def _resolve_task_info(state: Dict[str, Any]) -> Tuple[str, str, str]:
    role   = state.get("current_role") or state.get("active_persona") or "unknown"
    engine = state.get("pipeline") or state.get("engine") or "generic_engine"
    title  = ""
    try:
        from meta_orchestrator.task_engine import tasks_from_dicts
        tasks_data = state.get("tasks") or []
        current_id = state.get("current_task_id") or state.get("active_task_id") or ""
        if tasks_data and current_id:
            for t in tasks_from_dicts(tasks_data):
                if t.id == current_id:
                    title = t.title or ""
                    role  = getattr(t, "role_required", role) or role
                    break
    except Exception:
        pass
    return str(role), str(title), str(engine)

def _print_hook_summary(
    task_idx: int, role: str, title: str, engine: str,
    model: str, backend: str, hook_log: List[str], errors_added: int,
) -> None:
    if not _HAS_RICH:
        print(
            f"🧠 post_coder_hook | task #{task_idx} | role={role} "
            f"| title={title or '—'} | engine={engine} "
            f"| model={model} | backend={backend}"
        )
        return
    table = Table(show_header=False, box=rich_box.SIMPLE, padding=(0, 1))
    table.add_column("Key",   style="cyan",  width=18)
    table.add_column("Value", style="white")
    table.add_row("Task #",   str(task_idx))
    table.add_row("Role",     role)
    if title:
        table.add_row("Title", title[:80])
    table.add_row("Engine",  engine)
    table.add_row("Model",   model)
    table.add_row("Backend", backend)
    status_color = "yellow" if errors_added else "green"
    # L18 FIX: join full step names, not truncated by ":" split
    table.add_row("Hook steps",  " → ".join(hook_log))
    table.add_row("New errors", f"[{status_color}]{errors_added}[/{status_color}]")
    _console.print(table)

# ── Main node ─────────────────────────────────────────────────
def post_coder_hook_node(state: Dict[str, Any]) -> Dict[str, Any]:
    global _hook_task_counter

    cfg        = state.get("agent_config")
    agent_name = cfg.agent_name if cfg else "post_coder_hook"

    try:
        prog = NodeProgress("post_coder_hook", "tooling")
        prog.start()

        project    = state.get("output_dir") or state.get("project_path", "")
        iteration  = int(state.get("iteration", 0))
        hook_log:   List[str] = []

        # L17 FIX: snapshot errors before hook to compute delta correctly
        errors_before: List[str] = list(state.get("errors", []) or [])
        new_errors:    List[str] = list(errors_before)

        _hook_task_counter += 1
        model, backend = _resolve_model_backend(state)
        role, title, engine = _resolve_task_info(state)

        _log(
            f"post_coder_hook START | task=#{_hook_task_counter} "
            f"iter={iteration} role={role} model={model} "
            f"backend={backend} project={project}"
        )

        # C18 FIX: guard on both path existence AND pubspec.yaml
        if not project or not os.path.isdir(project):
            msg = f"No project directory — skipping hook (expected: {project or '?'})"
            prog.stop(f"⚠️ {msg}", "yellow")
            _print_hook_summary(
                _hook_task_counter, role, title, engine,
                model, backend, ["skipped: no project dir"], 0,
            )
            return {**state, "post_coder_hook_log": [msg]}

        if not _has_pubspec(project):
            msg = f"No pubspec.yaml found — skipping Flutter tooling (project: {project})"
            print(f"  ⚠️ {msg}")
            _log(msg)
            prog.stop(f"⚠️ {msg}", "yellow")
            hook_log.append("pub_get: skipped (no pubspec.yaml)")
            hook_log.append("build_runner: skipped (no pubspec.yaml)")
            hook_log.append("gen_l10n: skipped (no pubspec.yaml)")
            _print_hook_summary(
                _hook_task_counter, role, title, engine,
                model, backend, hook_log, 0,
            )
            return {**state, "post_coder_hook_log": hook_log}

        # ── todos: auto-tick by written files ──────────────────
        if _TODOS_OK:
            try:
                written = state.get("files_written") or []
                if written:
                    _eng = get_engine_from_state(state)
                    if _eng and _eng._list.items:
                        ticked = _eng.tick_by_files(written)
                        if ticked:
                            print(f"[post_coder_hook] ✅ Auto-ticked {ticked} todos")
                            hook_log.append(f"todos: {ticked} ticked")
            except Exception as _te:
                _log(f"post_coder_hook: todos tick failed (non-fatal): {_te}")

        # ── Step 1: flutter pub get ────────────────────────────
        print("  📦 Running flutter pub get...")
        ok, output = _run_cmd(["flutter", "pub", "get"], project, timeout=120)
        hook_log.append(f"pub_get: {'OK' if ok else 'FAILED'}")
        if ok:
            print("  ✅ pub get succeeded")
        else:
            print(f"  ❌ pub get failed: {output[:150]}")
            new_errors.append(f"[PUB GET FAILED] {output[:200]}")
        _log(f"post_coder_hook pub_get: ok={ok}")

        # ── Step 2: build_runner (only if Hive models found) ──
        if _has_hive_models(project):
            print("  🔨 @HiveType found — running build_runner...")
            # C17 FIX: use "dart run build_runner build" (not deprecated "flutter pub run")
            ok, output = _run_cmd(
                ["dart", "run", "build_runner", "build", "--delete-conflicting-outputs"],
                project, timeout=180,
            )
            hook_log.append(f"build_runner: {'OK' if ok else 'FAILED'}")
            if ok:
                print("  ✅ build_runner succeeded")
            else:
                print(f"  ❌ build_runner failed: {output[:150]}")
                new_errors.append(f"[BUILD_RUNNER FAILED] {output[:200]}")
            _log(f"post_coder_hook build_runner: ok={ok}")
        else:
            print("  ⏭️ No @HiveType models — skipping build_runner")
            hook_log.append("build_runner: skipped (no @HiveType)")

        # ── Step 3: gen-l10n (only if l10n.yaml found) ────────
        if _has_l10n(project):
            print("  🌐 l10n.yaml found — running flutter gen-l10n...")
            ok, output = _run_cmd(["flutter", "gen-l10n"], project, timeout=60)
            hook_log.append(f"gen_l10n: {'OK' if ok else 'FAILED'}")
            if ok:
                print("  ✅ gen-l10n succeeded")
            else:
                print(f"  ❌ gen-l10n failed: {output[:150]}")
                # L16 FIX: attempt intl fallback if flutter gen-l10n fails
                print("  🔄 Retrying with dart run intl_translation...")
                ok2, output2 = _run_cmd(
                    ["dart", "run", "intl_translation:generate_from_arb",
                     "--output-dir=lib/l10n", "lib/l10n/*.arb"],
                    project, timeout=60,
                )
                if ok2:
                    print("  ✅ intl fallback succeeded")
                    hook_log[-1] = "gen_l10n: OK (intl fallback)"
                else:
                    new_errors.append(f"[GEN-L10N FAILED] {output[:200]}")
            _log(f"post_coder_hook gen-l10n: ok={ok}")
        else:
            print("  ⏭️ No l10n.yaml — skipping gen-l10n")
            hook_log.append("gen_l10n: skipped (no l10n.yaml)")

        # ── Summary ───────────────────────────────────────────
        # L17 FIX: delta computed from before-snapshot, not arithmetic on len()
        errors_added = len(new_errors) - len(errors_before)
        errors_added = max(0, errors_added)

        prog.stop(
            f"✅ post_coder_hook done — {errors_added} new errors",
            "yellow" if errors_added else "green",
        )
        _print_hook_summary(
            _hook_task_counter, role, title, engine,
            model, backend, hook_log, errors_added,
        )
        _log(
            f"post_coder_hook END | task=#{_hook_task_counter} "
            f"errors_added={errors_added} model={model} backend={backend}"
        )

        return {
            **state,
            "errors":             new_errors,
            "post_coder_hook_log":hook_log,
        }

    finally:
        _release_agent_slot(agent_name)

__all__ = ["post_coder_hook_node"]
