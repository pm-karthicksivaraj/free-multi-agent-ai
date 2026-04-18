# ============================================================
# engines/strategy_engine/nodes/post_coder_hook_node.py — v4
# ============================================================
from __future__ import annotations

import hashlib
import os
import sys
import re
import subprocess
from typing import Any, Dict, List, Tuple

from engines.flutter_engine.pubspec_validator import full_preflight

try:
    from meta_orchestrator.todos_engine import get_engine_from_state
    _TODOS_OK = True
except ImportError:
    _TODOS_OK = False
    def get_engine_from_state(state): return None

_NODE_DIR     = os.path.dirname(os.path.abspath(__file__))
_ENGINE_DIR   = os.path.abspath(os.path.join(_NODE_DIR, ".."))
_PROJECT_ROOT = os.path.abspath(os.path.join(_ENGINE_DIR, "..", ".."))
for _p in (_PROJECT_ROOT,):
    if _p not in sys.path:
        sys.path.insert(0, _p)

try:
    from rich.console import Console
    from rich.table import Table
    from rich import box as rich_box
    _console = Console()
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


def _has_pubspec(project: str) -> bool:
    return os.path.isfile(os.path.join(project, "pubspec.yaml"))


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
    role = state.get("current_role") or state.get("active_persona") or "unknown"
    engine = state.get("pipeline") or state.get("engine") or "generic_engine"
    title = ""
    try:
        from meta_orchestrator.task_engine import tasks_from_dicts
        tasks_data = state.get("tasks") or []
        current_id = state.get("current_task_id") or state.get("active_task_id") or ""
        if tasks_data and current_id:
            for t in tasks_from_dicts(tasks_data):
                if t.id == current_id:
                    title = t.title or ""
                    role = getattr(t, "role_required", role) or role
                    break
    except Exception:
        pass
    return str(role), str(title), str(engine)


def _resolve_original_request(state: Dict[str, Any]) -> str:
    return str(
        state.get("original_request")
        or state.get("user_request")
        or state.get("request")
        or ""
    ).strip()


def _failure_signature(pre) -> str:
    parts = []
    if pre.errors:
        parts.extend(pre.errors)
    if pre.log:
        parts.extend(pre.log)
    blob = "\n".join(parts)[:4000]
    return hashlib.sha1(blob.encode("utf-8", errors="ignore")).hexdigest()


def _is_fatal_pub_get_failure(pre) -> bool:
    if pre.pub_get_ok:
        return False
    joined = "\n".join(pre.errors).lower()
    fatal_markers = [
        "version solving failed",
        "depends on both flutter_test from hosted and flutter_test from sdk",
        "failed to update packages",
        "because ",
        "could not find",
    ]
    return any(m in joined for m in fatal_markers)


def _print_hook_summary(
    task_idx: int,
    role: str,
    title: str,
    engine: str,
    model: str,
    backend: str,
    hook_log: List[str],
    errors_added: int,
) -> None:
    if not _HAS_RICH:
        print(
            f"🧠 post_coder_hook | task #{task_idx} | role={role} "
            f"| title={title or '—'} | engine={engine} "
            f"| model={model} | backend={backend}"
        )
        return

    table = Table(show_header=False, box=rich_box.SIMPLE, padding=(0, 1))
    table.add_column("Key", style="cyan", width=18)
    table.add_column("Value", style="white")
    table.add_row("Task #", str(task_idx))
    table.add_row("Role", role)
    if title:
        table.add_row("Title", title[:80])
    table.add_row("Engine", engine)
    table.add_row("Model", model)
    table.add_row("Backend", backend)
    status_color = "yellow" if errors_added else "green"
    table.add_row("Hook steps", " → ".join(hook_log) if hook_log else "—")
    table.add_row("New errors", f"[{status_color}]{errors_added}[/{status_color}]")
    _console.print(table)

def _extract_user_request(raw: str) -> str:
    """Strip SKILL.md + pipeline context injected after the real user request."""
    for sep in [
        "── DEPT SKILL GUIDE",
        "-- DEPT SKILL GUIDE",
        "SKILL GUIDE",
        "YOUR TASK:",
        "SESSION CONTEXT:",
    ]:
        idx = raw.find(sep)
        if idx != -1:
            raw = raw[:idx]
    return raw.strip()

# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
#  PRIVATE HELPER — Auto-patch pubspec before preflight
# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

def _auto_fix_pubspec(project_path: str, request: str, hook_log: List[str]) -> None:
    """
    Auto-patch pubspec.yaml before preflight runs.

    FIX 1 — Dart SDK min too low for dot-shorthand syntax (needs >=3.7.0).
    FIX 2 — flutter_localizations + intl missing when lib/l10n/ dir exists.
    """
    pubspec_path = os.path.join(project_path, "pubspec.yaml")
    if not os.path.exists(pubspec_path):
        return

    with open(pubspec_path, "r", encoding="utf-8") as f:
        content = f.read()

    changed = False

    # ── FIX 1: Force SDK min → 3.7.0 for any 3.x range ─────────────
    # Matches both single or double quotes, any 3.x.y lower bound.
    patched, n = re.subn(
        r'sdk:\s*["\']>=3\.[0-9.]+\s*<4\.0\.0["\']',
        "sdk: '>=3.7.0 <4.0.0'",
        content,
    )
    if n:
        content = patched
        changed = True
        hook_log.append("pubspec auto-fix: bumped Dart SDK min → 3.7.0 (dot-shorthands)")
        _log("auto_fix_pubspec: SDK bumped to >=3.7.0")

    # ── FIX 2: Add flutter_localizations + intl when lib/l10n/ exists ────────
    l10n_dir = os.path.join(project_path, "lib", "l10n")
    if os.path.isdir(l10n_dir):
        if "flutter_localizations" not in content:
            content = content.replace(
                "  flutter:\n    sdk: flutter\n",
                "  flutter:\n    sdk: flutter\n  flutter_localizations:\n    sdk: flutter\n",
            )
            changed = True
            hook_log.append("pubspec auto-fix: added flutter_localizations (l10n dir exists)")
            _log("auto_fix_pubspec: flutter_localizations added")

        if "intl:" not in content:
            content = content.replace(
                "  flutter_localizations:\n    sdk: flutter\n",
                "  flutter_localizations:\n    sdk: flutter\n  intl: any\n",
            )
            changed = True
            hook_log.append("pubspec auto-fix: added intl: any (l10n dir exists)")
            _log("auto_fix_pubspec: intl added")

    if not changed:
        return

    with open(pubspec_path, "w", encoding="utf-8") as f:
        f.write(content)

    result = subprocess.run(
        ["flutter", "pub", "get"],
        cwd=project_path,
        capture_output=True,
        text=True,
    )
    if result.returncode == 0:
        hook_log.append("pubspec auto-fix: flutter pub get ✅")
        _log("auto_fix_pubspec: pub get OK")
    else:
        hook_log.append(f"pubspec auto-fix: flutter pub get ⚠️ {result.stderr[:120]}")
        _log(f"auto_fix_pubspec: pub get warning: {result.stderr[:120]}")


# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
# PRIVATE HELPER — Normalize lib/main.dart (no dot‑shorthands)
# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

def _normalize_flutter_main(project_path: str, hook_log: List[str]) -> None:
    """Overwrite lib/main.dart with a conservative, dot‑shorthand‑free template."""
    lib_dir = os.path.join(project_path, "lib")
    main_path = os.path.join(lib_dir, "main.dart")
    if not os.path.exists(main_path):
        return

    safe_main = """\
import 'package:flutter/material.dart';
import 'package:provider/provider.dart';

void main() {
  runApp(const MinimalCounterApp());
}

class MinimalCounterApp extends StatelessWidget {
  const MinimalCounterApp({super.key});

  @override
  Widget build(BuildContext context) {
    return ChangeNotifierProvider<CounterViewModel>(
      create: (BuildContext context) => CounterViewModel(),
      child: MaterialApp(
        title: 'Minimal Counter',
        theme: ThemeData(
          colorScheme: ColorScheme.fromSeed(seedColor: Colors.blue),
          useMaterial3: true,
        ),
        home: const CounterScreen(),
      ),
    );
  }
}

class CounterViewModel extends ChangeNotifier {
  int _value = 0;

  int get value => _value;

  void increment() {
    _value += 1;
    notifyListeners();
  }

  void decrement() {
    _value -= 1;
    notifyListeners();
  }
}

class CounterScreen extends StatelessWidget {
  const CounterScreen({super.key});

  @override
  Widget build(BuildContext context) {
    final CounterViewModel vm = Provider.of<CounterViewModel>(context);
    return Scaffold(
      appBar: AppBar(
        title: const Text('Minimal Counter'),
      ),
      body: Center(
        child: Text(
          vm.value.toString(),
          style: Theme.of(context).textTheme.displayLarge,
        ),
      ),
      floatingActionButton: Column(
        mainAxisAlignment: MainAxisAlignment.end,
        children: <Widget>[
          FloatingActionButton(
            heroTag: 'increment',
            onPressed: vm.increment,
            child: const Icon(Icons.add),
          ),
          SizedBox(height: 8),
          FloatingActionButton(
            heroTag: 'decrement',
            onPressed: vm.decrement,
            child: const Icon(Icons.remove),
          ),
        ],
      ),
    );
  }
}
"""
    with open(main_path, "w", encoding="utf-8") as f:
        f.write(safe_main)
    hook_log.append("main.dart normalized: dot‑shorthands removed")
    _log("post_coder_hook: main.dart normalized to safe template")

def _normalize_flutter_tests(project_path: str, hook_log: List[str]) -> None:
    """Align widget_test.dart with the generated root widget."""
    test_path = os.path.join(project_path, "test", "widget_test.dart")
    if not os.path.exists(test_path):
        return

    try:
        with open(test_path, "r", encoding="utf-8") as f:
            content = f.read()
    except Exception:
        return

    # Replace default MyApp reference with MinimalCounterApp (or generic root)
    patched = content.replace("MyApp()", "MinimalCounterApp()")
    if patched == content:
        return

    with open(test_path, "w", encoding="utf-8") as f:
        f.write(patched)

    hook_log.append("widget_test.dart normalized: MyApp → MinimalCounterApp")
    _log("post_coder_hook: widget_test.dart normalized")

def _run_dart_fix(project_path: str, hook_log: List[str]) -> None:
    """Optional lint clean-up: run dart fix --apply (non-fatal)."""
    try:
        result = subprocess.run(
            ["dart", "fix", "--apply"],
            cwd=project_path,
            capture_output=True,
            text=True,
            timeout=300,
        )
    except Exception as e:
        hook_log.append(f"dart fix skipped (error starting process: {e})")
        _log(f"dart fix failed to start: {e}")
        return

    out = (result.stdout or "") + (result.stderr or "")
    if result.returncode == 0:
        hook_log.append("dart fix --apply ✅ (lint clean-up)")
        _log(f"dart fix OK: {out[:200]}")
    else:
        # Non-fatal: just log
        hook_log.append("dart fix --apply ⚠️ (non-fatal, see logs)")
        _log(f"dart fix non-zero exit: {out[:500]}")

# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
#  MAIN NODE
# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

def post_coder_hook_node(state: Dict[str, Any]) -> Dict[str, Any]:
    global _hook_task_counter

    cfg = state.get("agent_config")
    agent_name = cfg.agent_name if cfg else "post_coder_hook"

    try:
        prog = NodeProgress("post_coder_hook", "tooling")
        prog.start()

        project = state.get("output_dir") or state.get("project_path", "")
        iteration = int(state.get("iteration", 0))
        hook_log: List[str] = []

        errors_before: List[str] = list(state.get("errors", []) or [])
        new_errors: List[str] = list(errors_before)

        _hook_task_counter += 1
        model, backend = _resolve_model_backend(state)
        role, title, engine = _resolve_task_info(state)
        original_request = _resolve_original_request(state)
        print(f"[post_coder_hook DEBUG] original_request = {original_request!r}")

        _log(
            f"post_coder_hook START | task=#{_hook_task_counter} "
            f"iter={iteration} role={role} model={model} backend={backend} "
            f"project={project} request={original_request[:120]}"
        )

        # ── Guard: project dir must exist ────────────────────────────────────
        if not project or not os.path.isdir(project):
            msg = f"No project directory — skipping hook (expected: {project or '?'})"
            prog.stop(f"⚠️ {msg}", "yellow")
            _print_hook_summary(
                _hook_task_counter, role, title, engine,
                model, backend, ["skipped: no project dir"], 0,
            )
            return {**state, "post_coder_hook_log": [msg]}

        # ── Guard: pubspec must exist ────────────────────────────────────────
        if not _has_pubspec(project):
            msg = f"No pubspec.yaml found — skipping Flutter tooling (project: {project})"
            prog.stop(f"⚠️ {msg}", "yellow")
            hook_log.extend(["preflight: skipped (no pubspec.yaml)"])
            _print_hook_summary(
                _hook_task_counter, role, title, engine,
                model, backend, hook_log, 0,
            )
            return {**state, "post_coder_hook_log": hook_log}

        # ── AUTO-FIX: Patch pubspec BEFORE preflight runs ────────────────────
        # Fixes SDK min (3.0→3.7 for dot-shorthands) and adds
        # flutter_localizations + intl when lib/l10n/ dir exists.
        # Must run here — after pubspec existence is confirmed,
        # before full_preflight() calls flutter analyze.
        _auto_fix_pubspec(project, original_request, hook_log)
        # ── END AUTO-FIX ─────────────────────────────────────────────────────
        # ── AUTO-FIX: Normalize lib/main.dart BEFORE preflight ───────────────
        
        # ── END MAIN NORMALIZE ───────────────────────────────────────────────

        # ── Tick TODOs if engine available ───────────────────────────────────
        if _TODOS_OK:
            try:
                written = state.get("files_written") or []
                if written:
                    eng = get_engine_from_state(state)
                    if eng and eng._list.items:
                        ticked = eng.tick_by_files(written)
                        if ticked:
                            hook_log.append(f"todos: {ticked} ticked")
            except Exception as te:
                _log(f"post_coder_hook todos tick failed (non-fatal): {te}")

        # ── Full preflight (now sees patched pubspec) ─────────────────────────
        required_files = state.get("required_files") or []
        pre = full_preflight(
            project_path=project,
            required_files=required_files,
            request=original_request,
        )

        hook_log.extend(pre.log or [])

        sig = _failure_signature(pre)
        previous_sig = state.get("last_post_coder_failure_signature")
        repeat_count = int(state.get("post_coder_repeat_count", 0))

        if pre.errors:
            if sig == previous_sig:
                repeat_count += 1
            else:
                repeat_count = 1

        # ── Abort: fatal pub get failure ─────────────────────────────────────
        if _is_fatal_pub_get_failure(pre):
            new_errors.append(f"[POST_CODER_FATAL] {pre.errors[0][:250]}")
            hook_log.append("abort: fatal pub get failure")
            prog.stop("❌ post_coder_hook aborted — fatal pub get failure", "red")
            _print_hook_summary(
                _hook_task_counter, role, title, engine,
                model, backend, hook_log,
                max(0, len(new_errors) - len(errors_before)),
            )
            return {
                **state,
                "errors": new_errors,
                "post_coder_hook_log": hook_log,
                "last_post_coder_failure_signature": sig,
                "post_coder_repeat_count": repeat_count,
                "stop_reason": "fatal_pub_get_failure",
            }

        # ── Abort: repeated failure loop ─────────────────────────────────────
        if repeat_count >= 2 and pre.errors:
            new_errors.append(
                f"[POST_CODER_LOOP] repeated failure pattern: {pre.errors[0][:220]}"
            )
            hook_log.append("abort: repeated failure signature")
            prog.stop("❌ post_coder_hook aborted — repeated failure", "red")
            _print_hook_summary(
                _hook_task_counter, role, title, engine,
                model, backend, hook_log,
                max(0, len(new_errors) - len(errors_before)),
            )
            return {
                **state,
                "errors": new_errors,
                "post_coder_hook_log": hook_log,
                "last_post_coder_failure_signature": sig,
                "post_coder_repeat_count": repeat_count,
                "stop_reason": "repeated_post_coder_failure",
            }

        # ── Collect preflight errors ──────────────────────────────────────────
        if pre.errors:
            for err in pre.errors:
                new_errors.append(f"[POST_CODER_PRECHECK] {err[:300]}")

        # ── Optional lint clean-up (non-fatal) ────────────────────────────────
        if not pre.errors:
            _run_dart_fix(project, hook_log)

        errors_added = max(0, len(new_errors) - len(errors_before))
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
            f"errors_added={errors_added} repeat_count={repeat_count} "
            f"model={model} backend={backend}"
        )

        return {
            **state,
            "errors": new_errors,
            "post_coder_hook_log": hook_log,
            "last_post_coder_failure_signature": sig if pre.errors else "",
            "post_coder_repeat_count": repeat_count if pre.errors else 0,
        }

    finally:
        _release_agent_slot(agent_name)


__all__ = ["post_coder_hook_node"]