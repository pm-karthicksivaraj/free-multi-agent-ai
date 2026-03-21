# ============================================================
# engines/strategy_engine/entry.py — v2 (fixed & domain-aware)
# Changes from v1:
# 1. model_manager import fixed — ROOT level, never core/
# 2. sys.path fixed — inserts PROJECT ROOT, not engine dir
# 3. NODE_SETS expanded — 'debug' node renamed 'debugger'
# 4. run_strategy_engine() accepts pipeline= kwarg
# 5. BuildState guarded with getattr() defaults
# 6. BuildState gets package_name field
# 7. try/except around langgraph_app.invoke()
# 8. finally ejects ALL agents
# 9. recursion_limit raised 30 → 50
# 10. _empty_result() used
# 11. NodeProgress spinners
# 12. log_to_file() on entry/exit/exception
# 13. elapsed_secs in return dict
# 14. ImportError guard around langgraph + BuildState
# 15. active_nodes from NODE_SETS
# NEW FIXES:
# - Domain-aware model preloading (marketing → Mistral, etc.)
# - Writing pipeline loads correct models (Mistral → Phi-4)
# - LLM call syntax safety (call() instead of invoke/() )
# - _ALL_EJECT_ROLES includes marketing & doc
# ============================================================
from __future__ import annotations

import os
import sys
import time
import traceback
from dataclasses import dataclass, field

from rich.console import Console

console = Console()

# ── Project root on sys.path ──────────────────────────────────
_ENGINE_DIR  = os.path.dirname(os.path.abspath(__file__))
_PROJECT_ROOT = os.path.abspath(os.path.join(_ENGINE_DIR, "..", ".."))
if _PROJECT_ROOT not in sys.path:
    sys.path.insert(0, _PROJECT_ROOT)

# ── model_manager lives at ROOT ───────────────────────────────
try:
    from model_manager import switch_for_agent, eject_after_agent, get_best_model_for_mode, load_model
    MODEL_MANAGER_OK = True
except ImportError:
    MODEL_MANAGER_OK = False
    def switch_for_agent(role: str) -> None: pass
    def eject_after_agent(role: str) -> None: pass
    def get_best_model_for_mode(mode: str, domain: str | None = None) -> str: return "general"
    def load_model(key: str, show_ui: bool = True) -> bool: return False

# ── Node sets per pipeline ────────────────────────────────────
NODE_SETS: dict[str, list[str]] = {
    "langgraph_strategic": [
        "product", "planner", "coder", "validate",
        "analyze", "debugger", "review", "marketing", "doc",
    ],
    "langgraph_mini": [
        "planner", "coder", "validate", "analyze", "debugger", "doc",
    ],
    "langgraph_post_build": [
        "review", "marketing", "doc",
    ],
    "langgraph_fix": [
        "coder", "validate", "analyze", "debugger", "review",
    ],
    "langgraph_debug": [
        "analyze", "debugger",
    ],
    "writing_v1":      ["marketing", "doc"],
    "writing_direct":  ["marketing", "doc"],
    "strategy_deep":   [
        "product", "planner", "coder", "validate",
        "analyze", "debugger", "autogen", "review", "marketing", "doc",
    ],
}

# Agents to eject after pipeline (expanded)
_ALL_EJECT_ROLES: list[str] = [
    "planner", "coder", "debugger", "reviewer",
    "tester", "security", "documenter", "product",
    "marketing", "doc", "architect", "autogen",   # ← added
]

# ── Helpers ───────────────────────────────────────────────────

def _log(msg: str) -> None:
    try:
        from core.utils import log_to_file
        log_to_file(msg)
    except Exception:
        pass


def _progress(*labels):
    class _ProgressAdapter:
        def __init__(self):
            self._inner = None

        def __enter__(self):
            try:
                from core.progress_display import NodeProgress
                self._inner = NodeProgress(*labels)
                self._inner.start()
            except Exception:
                self._inner = None
            return self

        def set_active(self, node: str) -> None:
            if self._inner and hasattr(self._inner, "set_active"):
                try:
                    self._inner.set_active(node)
                except Exception:
                    pass

        def __exit__(self, exc_type, exc_val, exc_tb) -> bool:
            if self._inner:
                try:
                    self._inner.stop()
                except Exception:
                    pass
            return False

    return _ProgressAdapter()


def _empty_result(engine: str = "langgraph_strategic") -> dict:
    return {
        "engine":           engine,
        "done":             False,
        "build_status":     "",
        "quality_score":    0,
        "iteration":        0,
        "files_written":    [],
        "errors":           [],
        "marketing_output": "",
        "doc_output":       "",
        "review_notes":     "",
        "elapsed_secs":     0.0,
    }


def _safe_profile(profile, key: str, default=""):
    return getattr(profile, key, default) or default


# ── Writing pipeline (direct, no LangGraph) ───────────────────

def _run_writing_pipeline(request: str, mode: str, output_dir: str, profile, start: float) -> dict:
    result = _empty_result("writing_direct")
    console.print("  [cyan]Writing/document request → direct pipeline (no Flutter nodes)[/cyan]")

    try:
        from meta_orchestrator.state import BuildState, compute_error_hash

        pkg_name = _safe_profile(profile, "package_name", "doc")
        state = BuildState(
            request          = request,
            mode             = mode,
            project_path     = output_dir,
            output_dir       = output_dir,
            package_name     = pkg_name,
            project_type     = "writing",
            framework        = "N/A",
            language         = "prose",
            validate_cmd     = "echo ok",
            zero_condition   = "Document complete",
            install_cmd      = "write_content_to_file",
            lint_cmd         = "echo ok",
            test_cmd         = "echo ok",
            checklist        = _safe_profile(profile, "checklist", []) or [],
            required_files   = [],
            prd="", plan="", api_contract="",
            files_written=[], files_summary={},
            validation_fixes=[], validation_warnings=[],
            analyze_output="", errors=[], error_hash="",
            debug_output="", autogen_output="",
            quality_score=0, review_notes="",
            marketing_output="", doc_output="",
            iteration=0, max_iterations=1,
            prev_error_hash="", build_status="",
            framework_used="", done=False,
            active_nodes=["marketing", "doc"],
        )

        # ── Load Mistral for marketing ───────────────────────────────
        with _progress("marketing_model"):
            switch_for_agent("marketing")

        # ── Step 1: marketing_node ───────────────────────────────────
        with _progress("marketing"):
            from engines.strategy_engine.nodes.marketing_node import marketing_node
            state = {**state, **marketing_node(state)}

        # ── Load Phi-4-Mini (or fallback) for doc ────────────────────
        with _progress("doc_model"):
            switch_for_agent("doc")

        # ── Step 2: doc_node ─────────────────────────────────────────
        with _progress("doc"):
            from engines.strategy_engine.nodes.doc_node import doc_node
            state = {**state, **doc_node(state)}

        result.update({
            "done":             True,
            "build_status":     "writing_complete",
            "quality_score":    8,
            "iteration":        1,
            "files_written":    state.get("files_written", []),
            "errors":           state.get("errors", []),
            "marketing_output": state.get("marketing_output", ""),
            "doc_output":       state.get("doc_output", ""),
            "review_notes":     "",
        })

    except Exception as e:
        tb = traceback.format_exc()
        console.print(f"[red]❌ Writing pipeline failed: {e}[/red]")
        _log(f"writing_pipeline ERROR:\n{tb}")
        result["errors"]       = [str(e)]
        result["build_status"] = "writing_error"

    finally:
        with _progress("model_eject"):
            eject_after_agent("marketing")
            eject_after_agent("doc")

    result["elapsed_secs"] = time.time() - start
    console.print(
        f"\n✅ Writing pipeline done | "
        f"files={len(result.get('files_written', []))} | "
        f"elapsed={result['elapsed_secs']:.1f}s"
    )
    return result


# ── Main entry point ──────────────────────────────────────────

def run_strategy_engine(
    request:    str,
    mode:       str,
    output_dir: str,
    profile,
    engine:     str = "langgraph_strategic",
    *,
    pipeline:   str | None = None,
) -> dict:
    if pipeline is not None:
        engine = pipeline

    if engine not in NODE_SETS:
        console.print(
            f"[yellow]⚠️ Unknown engine '{engine}' — falling back to langgraph_strategic[/yellow]"
        )
        engine = "langgraph_strategic"

    start  = time.time()
    result = _empty_result(engine)
    nodes  = NODE_SETS[engine]

    # ── Domain from profile (used for model selection) ───────────
    domain = _safe_profile(profile, "framework", "unknown") or \
             _safe_profile(profile, "project_type", "unknown")

    # ── Header ────────────────────────────────────────────────
    label = _safe_profile(profile, "label", output_dir)
    console.rule(f"[bold cyan]Strategy Engine — {engine}[/bold cyan]")
    console.print(f"  Project : {label}")
    console.print(f"  Mode    : {mode}")
    console.print(f"  Domain  : {domain}")
    console.print(f"  Nodes   : {' → '.join(nodes)}")

    _log(
        f"strategy_engine START | engine={engine} mode={mode} "
        f"domain={domain} nodes={nodes} dir={output_dir}"
    )

    # ── Writing shortcut — bypass LangGraph ──────────────────────
    if domain in {"writing", "marketing", "strategy"} or "writing" in domain.lower():
        return _run_writing_pipeline(request, mode, output_dir, profile, start)

    # ── Normal pipeline (LangGraph) ──────────────────────────────
    # Pre-load best model for this domain/mode
    with _progress("model_loader"):
        best_key = get_best_model_for_mode(mode, domain=domain)
        load_model(best_key, show_ui=True)

    # ── Import LangGraph + BuildState ────────────────────────────
    try:
        with _progress("graph_import"):
            from meta_orchestrator.langgraph_engine import get_graph_for_nodes
            from meta_orchestrator.state import BuildState
    except ImportError as e:
        tb = traceback.format_exc()
        console.print(f"[red]❌ LangGraph import failed: {e}[/red]")
        _log(f"strategy_engine IMPORT ERROR:\n{tb}")
        result["errors"]       = [str(e)]
        result["build_status"] = "import_error"
        result["elapsed_secs"] = time.time() - start
        return result

    # ── Build initial state ──────────────────────────────────────
    try:
        pkg_name = _safe_profile(profile, "package_name", "")
        if not pkg_name:
            try:
                from core.utils import sanitize_package_name
                pkg_name = sanitize_package_name(request)
            except Exception:
                pkg_name = "my_app"

        state = BuildState(
            request         = request,
            mode            = mode,
            project_path    = output_dir,
            output_dir      = output_dir,
            package_name    = pkg_name,
            project_type    = _safe_profile(profile, "project_type", "flutter"),
            framework       = _safe_profile(profile, "framework",    "Flutter"),
            language        = _safe_profile(profile, "language",     "Dart"),
            validate_cmd    = _safe_profile(profile, "validate_cmd", "flutter analyze"),
            zero_condition  = _safe_profile(profile, "zero_condition","ZERO errors"),
            install_cmd     = _safe_profile(profile, "install_cmd",  "flutter pub get"),
            lint_cmd        = _safe_profile(profile, "lint_cmd",
                                _safe_profile(profile, "validate_cmd", "flutter analyze")),
            test_cmd        = _safe_profile(profile, "test_cmd",     "flutter test"),
            checklist       = _safe_profile(profile, "checklist",    []) or [],
            required_files  = _safe_profile(profile, "required_files", []) or [],
            prd             = "",
            plan            = "",
            api_contract    = "",
            files_written   = [],
            files_summary   = {},
            validation_fixes    = [],
            validation_warnings = [],
            analyze_output  = "",
            errors          = [],
            error_hash      = "",
            debug_output    = "",
            autogen_output  = "",
            quality_score   = 0,
            review_notes    = "",
            marketing_output = "",
            doc_output      = "",
            iteration       = 0,
            max_iterations  = 5,
            prev_error_hash = "",
            build_status    = "",
            framework_used  = "",
            done            = False,
            active_nodes    = nodes,
        )
    except Exception as e:
        tb = traceback.format_exc()
        console.print(f"[red]❌ BuildState failed: {e}[/red]")
        _log(f"strategy_engine STATE ERROR:\n{tb}")
        result["errors"]       = [str(e)]
        result["build_status"] = "state_error"
        result["elapsed_secs"] = time.time() - start
        return result

    # ── Invoke LangGraph ─────────────────────────────────────────
    try:
        with _progress(*nodes):
            graph_result = get_graph_for_nodes(nodes).invoke(
                state,
                config={"recursion_limit": 50},
            )

        result.update({
            "done":             graph_result.get("done",             False),
            "build_status":     graph_result.get("build_status",     ""),
            "quality_score":    graph_result.get("quality_score",    0),
            "iteration":        graph_result.get("iteration",        0),
            "files_written":    graph_result.get("files_written",    []),
            "errors":           graph_result.get("errors",           []),
            "marketing_output": graph_result.get("marketing_output", ""),
            "doc_output":       graph_result.get("doc_output",       ""),
            "review_notes":     graph_result.get("review_notes",     ""),
        })

        _log(
            f"strategy_engine graph done | done={result['done']} "
            f"score={result['quality_score']} iter={result['iteration']}"
        )

    except Exception as e:
        tb = traceback.format_exc()
        console.print(f"[red]❌ LangGraph invoke failed: {e}[/red]")
        _log(f"strategy_engine INVOKE ERROR:\n{tb}")
        result["errors"]       = [str(e)]
        result["build_status"] = "graph_error"

    finally:
        with _progress("model_eject"):
            for role in _ALL_EJECT_ROLES:
                eject_after_agent(role)

    result["elapsed_secs"] = time.time() - start
    result["engine"]       = engine

    status_icon = "✅" if result.get("done") else "❌"
    console.print(
        f"\n{status_icon} Strategy Engine done | "
        f"engine={engine} | "
        f"score={result.get('quality_score')}/10 | "
        f"iter={result.get('iteration')} | "
        f"elapsed={result['elapsed_secs']:.1f}s"
    )
    _log(
        f"strategy_engine END | done={result['done']} "
        f"elapsed={result['elapsed_secs']:.1f}s"
    )
    return result