# ============================================================
# engines/strategy_engine/nodes/analyze_node.py — v3
#
# Changes from v2:
# 1.  BuildState "Variable not allowed in type expression" FIXED
#     BUG: BuildState inside try/except — Pylance cannot resolve types
#          that are conditionally assigned. All function signatures
#          using BuildState showed a red underline in the IDE.
#     FIX: TYPE_CHECKING guard. Pylance resolves BuildState through the
#          static-analysis-only import. At runtime, `from __future__
#          import annotations` makes all annotations lazy strings —
#          BuildState is never resolved at runtime, so no ImportError.
#          compute_error_hash (actually called at runtime) keeps the
#          try/except with a genuine importlib fallback.
#
# 2.  Duplicate ImportError bug FIXED
#     BUG: both try + except branches had identical imports.
#     FIX: except branch uses importlib path-based load.
#          Raises clear RuntimeError if that also fails.
#
# All other logic unchanged from v2.
# ============================================================
from __future__ import annotations

import os
import shlex
import subprocess
import sys
import traceback
from typing import TYPE_CHECKING
from meta_orchestrator.persona_manager import select_department_persona

# ── Project root on sys.path ──────────────────────────────────
_NODE_DIR     = os.path.dirname(os.path.abspath(__file__))
_ENGINE_DIR   = os.path.abspath(os.path.join(_NODE_DIR, ".."))
_PROJECT_ROOT = os.path.abspath(os.path.join(_ENGINE_DIR, "..", ".."))
_META_DIR     = os.path.join(_PROJECT_ROOT, "meta_orchestrator")

for _p in (_PROJECT_ROOT, _META_DIR):
    if _p not in sys.path:
        sys.path.insert(0, _p)


# ── Type-checking-only import (FIX v3) ───────────────────────
# Pylance/Pyright resolve BuildState statically through this block.
# This import NEVER runs at runtime — annotations are lazy strings
# because of `from __future__ import annotations` at the top.
if TYPE_CHECKING:
    from meta_orchestrator.state import BuildState


# ── Runtime imports ───────────────────────────────────────────

try:
    from core.progress_display import NodeProgress
    _PROGRESS_OK = True
except ImportError:
    _PROGRESS_OK = False
    class NodeProgress:                          # noqa: E302
        def __init__(self, *a): pass
        def start(self): pass
        def stop(self, *a): pass

# compute_error_hash is called at runtime → keep try/except with real fallback
# BuildState is NOT imported here (resolved by TYPE_CHECKING block above)
try:
    from meta_orchestrator.state import compute_error_hash
except ImportError:
    try:
        import importlib.util as _ilu
        _spec = _ilu.spec_from_file_location(
            "meta_orchestrator.state",
            os.path.join(_META_DIR, "state.py"),
        )
        _mod = _ilu.module_from_spec(_spec)       # type: ignore[arg-type]
        _spec.loader.exec_module(_mod)            # type: ignore[union-attr]
        compute_error_hash = _mod.compute_error_hash
    except Exception as _e:
        raise RuntimeError(
            f"analyze_node: cannot import compute_error_hash.\n"
            f"  Looked in: {_META_DIR}/state.py\n"
            f"  Error: {_e}"
        ) from _e

try:
    from engines.flutter_engine.pubspec_validator import (
        full_preflight,
        check_required_files,
    )
    _PREFLIGHT_OK = True
except ImportError:
    _PREFLIGHT_OK = False
    def full_preflight(path, **kw): return type("R", (), {"ok": True, "errors": [], "log": [], "pubspec_fixed": False, "l10n_fixed": False})()  # noqa
    def check_required_files(path, files): return files, []  # noqa

try:
    from core.file_utils import build_summaries
    _SUMMARIES_OK = True
except ImportError:
    _SUMMARIES_OK = False
    def build_summaries(path): return {}   # noqa

def _log(msg: str) -> None:
    try:
        from core.utils import log_to_file
        log_to_file(msg)
    except Exception:
        pass


# ── Error patterns ────────────────────────────────────────────

_ERROR_MARKERS: tuple[str, ...] = (
    "error •", "• error •", " error:",
    "uri_does_not_exist", "undefined_function", "undefined_class",
    "undefined_method", "undefined_identifier", "extends_non_class",
    "undefined_named_parameter", "not_enough_positional_arguments",
    "missing_required_argument", "invalid_assignment",
    "return_of_invalid_type", "argument_type_not_assignable",
    "type_mismatch", "const_initialized_with_non_constant_value",
    "non_constant_value_in_initializer", "invalid_override",
    "getter_not_subtype_setter_types", "override_on_non_overriding_member",
    "use_of_void_result", "dead_code", "import_of_non_library",
    "part_of_different_library", "ambiguous_import",
)

_WARNING_MARKERS: tuple[str, ...] = (
    "warning •", "• warning •", " warning:",
    "info •", "• info •", "hint •", "• hint •",
)


# ── Command helpers ───────────────────────────────────────────

def _default_cmd(state: BuildState) -> list[str]:
    lang = (state.get("language") or "").lower()
    if lang == "dart":
        return ["flutter", "analyze", "--no-pub"]
    return [sys.executable, "-m", "compileall", "-q", "."]


def _normalize_cmd(state: BuildState) -> list[str]:
    """Resolve validate_cmd from state. Guards against LLM placeholder strings."""
    raw = state.get("validate_cmd", "")
    if isinstance(raw, list) and raw:
        return raw
    if not raw:
        return _default_cmd(state)
    bad_markers = ("run_flutter", "execute_python", "<<", "{{", "}}", "TODO")
    if any(m in raw for m in bad_markers):
        return _default_cmd(state)
    try:
        parts = shlex.split(raw)
        return parts if parts else _default_cmd(state)
    except ValueError:
        return _default_cmd(state)


# ── Issue parsers ─────────────────────────────────────────────

def _parse_issues(output: str) -> tuple[list[str], list[str]]:
    """Returns (errors[:50], warnings[:20]) from flutter analyze output."""
    errors:   list[str] = []
    warnings: list[str] = []
    for line in (output or "").splitlines():
        s   = line.strip()
        low = s.lower()
        if not s or len(s) < 8:
            continue
        is_error   = any(m in low for m in _ERROR_MARKERS)
        is_warning = any(m in low for m in _WARNING_MARKERS) and not is_error
        if is_error:
            errors.append(s)
        elif is_warning:
            warnings.append(s)
    return errors[:50], warnings[:20]


def _count_errors(output: str) -> int:
    errors, _ = _parse_issues(output)
    return len(errors)


# ── Main node ─────────────────────────────────────────────────

def analyze_node(state: BuildState) -> dict:
    from core.model_manager import release_agent_slot
    cfg        = state.get("agent_config")
    agent_name = cfg.agent_name if cfg else "analyzer"

    try:
        # Department persona: applications_engineering
        persona = select_department_persona(state, department="applications_engineering")

        """
        LangGraph node: runs flutter analyze / py_compile.

        Pipeline:
        1. full_preflight()       — fix pubspec, run pub get, gen-l10n
        2. check_required_files() — warn about missing files
        3. run analyzer command   — parse errors + warnings
        4. build_summaries()      — populate files_summary
        """
        prog = NodeProgress("analyze", persona.role_id or state.get("framework", ""))
        prog.start()

        project   = state.get("output_dir") or state.get("project_path", "")
        iteration = int(state.get("iteration", 0))

        _log(f"analyze_node START | iter={iteration} project={project}")

        try:
            # ── Step 1: preflight ─────────────────────────────────
            preflight_errors: list[str] = []
            if _PREFLIGHT_OK:
                required_files = state.get("required_files") or []
                pf = full_preflight(project, required_files=required_files)
                if not pf.ok:
                    preflight_errors = pf.errors

            # ── Step 2: check required files ──────────────────────
            required_files = state.get("required_files") or []
            missing: list[str] = []
            if _PREFLIGHT_OK and required_files:
                missing, _ = check_required_files(project, required_files)

            # ── Step 3: run analyzer ──────────────────────────────
            cmd     = _normalize_cmd(state)
            timeout = 300   # raised from 180s — M1 cold run needs this

            try:
                result = subprocess.run(
                    cmd, capture_output=True, text=True,
                    timeout=timeout, cwd=project,
                )
                raw_output = (result.stdout + result.stderr).strip()
            except subprocess.TimeoutExpired:
                raw_output = f"TIMEOUT: {' '.join(cmd)} did not complete in {timeout}s"
            except FileNotFoundError:
                raw_output = f"COMMAND NOT FOUND: {cmd[0]} — ensure it is in PATH"

            errors, warnings = _parse_issues(raw_output)
            all_errors = list(dict.fromkeys(preflight_errors + errors))

            for mf in missing:
                warnings.append(f"MISSING REQUIRED FILE: {mf}")

            # Truncate to prevent LangGraph state serialisation errors
            out = raw_output[:8000] if len(raw_output) > 8000 else raw_output

            # ── Step 4: summaries ─────────────────────────────────
            summaries = build_summaries(project) if _SUMMARIES_OK else {}

            is_clean = len(all_errors) == 0
            status   = (f"✅ Clean ({len(warnings)} warnings)"
                        if is_clean else
                        f"❌ {len(all_errors)} error(s), {len(warnings)} warning(s)")
            prog.stop(status, "green" if is_clean else "red")
            _log(f"analyze_node END | errors={len(all_errors)} warnings={len(warnings)}")

            return {
                "errors":              all_errors,
                "validation_warnings": warnings,
                "analyze_output":      out,
                "files_summary":       summaries,
                "files_written":       state.get("files_written", []),
                "done":                is_clean,
                "error_hash":          compute_error_hash(all_errors),
                "prev_error_hash":     state.get("error_hash", ""),
                "iteration":           iteration,
                "framework_used":      f"LangGraph/analyze (iter {iteration})",
                "build_status":        "clean" if is_clean else "analyze_errors",
                "current_agent":       persona.role_id,
                "current_department":  persona.department,
            }

        except Exception as e:
            prog.stop(f"❌ Analyze failed: {str(e)[:80]}", "red")
            _log(f"analyze_node EXCEPTION:\n{traceback.format_exc()}")
            return {
                "errors":              [str(e)],
                "validation_warnings": [],
                "analyze_output":      str(e)[:8000],
                "files_summary":       state.get("files_summary", {}),
                "files_written":       state.get("files_written", []),
                "done":                False,
                "error_hash":          compute_error_hash([str(e)]),
                "prev_error_hash":     state.get("error_hash", ""),
                "iteration":           iteration,
                "framework_used":      state.get("framework_used", ""),
                "build_status":        "analyze_error",
                "current_agent":       persona.role_id,
                "current_department":  persona.department,
            }
    finally:
        release_agent_slot(agent_name)
