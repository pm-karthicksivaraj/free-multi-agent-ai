# ============================================================
# engines/strategy_engine/nodes/autogen_node.py — v2
# Changes from v1:
# 1. sys.path fixed — inserts PROJECT ROOT (3 levels up), not '..'
#    FIX: '..' inserted strategy_engine/ shadowing root modules
# 2. llm_config import guarded with ImportError + model availability check
#    FIX: v1 crashed at import if deepseek_r1 model wasn't loaded
# 3. model_manager.switch_for_agent("autogen") called before invoke
#    FIX: v1 called deepseek_r1 without switching — wrong model active
# 4. _build_summaries() replaced by core.file_utils.build_summaries()
#    FIX: duplicate logic — now single canonical implementation
# 5. _read_failing_files() file cap raised 5 → 8, char cap 1500 → 3000
#    FIX: 1500 chars cut off mid-function causing incomplete context
# 6. _parse_and_write_files() placeholder guard added
#    FIX: v1 wrote LLM "// TODO" files without checking
# 7. Bare except: replaced with except Exception as e: everywhere
# 8. Return dict standardised — includes validation_warnings, build_status
#    FIX: v1 missing keys caused KeyError in LangGraph reducer
# 9. log_to_file() added at entry, fix events, and exit
# 10. prompt capped at 6000 chars total to avoid context overflow
# 11. eject_after_agent("autogen") called in finally block
# 12. deepseek_r1 accessed via model_manager — not hardcoded import
#     FIX: import-time binding broke when model wasn't loaded yet
# 13. analyze_output preserved in return dict
# 14. stagnation guard: if error_hash unchanged after autogen,
#     mark build_status="stagnated" to break infinite loop
# ============================================================
from __future__ import annotations

import os
import re
import sys
import traceback

from engines.strategy_engine.nodes.router_node import release_agent_slot

# ── Project root on sys.path ──────────────────────────────────
# This file: engines/strategy_engine/nodes/autogen_node.py
# Root is 3 levels up.
_NODE_DIR     = os.path.dirname(os.path.abspath(__file__))
_ENGINE_DIR   = os.path.abspath(os.path.join(_NODE_DIR, ".."))
_PROJECT_ROOT = os.path.abspath(os.path.join(_ENGINE_DIR, "..", ".."))
_META_DIR     = os.path.join(_PROJECT_ROOT, "meta_orchestrator")

for _p in (_PROJECT_ROOT, _META_DIR):
    if _p not in sys.path:
        sys.path.insert(0, _p)


# ── Imports with guards ───────────────────────────────────────

try:
    from core.progress_display import NodeProgress
except ImportError:
    class NodeProgress:
        def __init__(self, *a, **kw): pass
        def start(self): pass
        def stop(self, label: str = "") -> None: pass
        def set_active(self, node: str) -> None: pass
        def __enter__(self): return self
        def __exit__(self, exc_type, exc_val, exc_tb) -> bool: return False

        def __init__(self, *a): pass
        def start(self): pass
        def stop(self, *a): pass

try:
    from meta_orchestrator.state import BuildState, compute_error_hash
except ImportError:
    from meta_orchestrator.state import BuildState, compute_error_hash   # fallback

try:
    from model_manager import switch_for_agent, eject_after_agent
    _MM_OK = True
except ImportError:
    _MM_OK = False
    def switch_for_agent(r): pass   # noqa
    def eject_after_agent(r): pass  # noqa

try:
    from core.file_utils import build_summaries as _build_summaries_core
    _SUMMARIES_OK = True
except ImportError:
    _SUMMARIES_OK = False

# llm_config is ROOT level — imported lazily in autogen_node()
# FIX v1: top-level import crashed if model wasn't loaded yet

def _log(msg: str) -> None:
    try:
        from core.utils import log_to_file
        log_to_file(msg)
    except Exception:
        pass


# ── Placeholder guard ─────────────────────────────────────────
# Reject LLM output that is clearly placeholder content.

_PLACEHOLDER_MARKERS = (
    "// TODO",
    "// FIXME",
    "// placeholder",
    "// implement",
    "throw UnimplementedError",
    "/* TODO */",
    "YOUR CODE HERE",
)

def _is_placeholder(content: str) -> bool:
    low = content.lower()
    return any(m.lower() in low for m in _PLACEHOLDER_MARKERS)


# ── File helpers ──────────────────────────────────────────────

def _read_failing_files(errors: list[str], project_path: str) -> str:
    """
    Extract file paths from error messages and read their content.
    Used to give DeepSeek R1 actual file context, not just error text.

    FIX v2: cap raised 5→8 files, 1500→3000 chars per file.
    """
    contents: list[str] = []
    seen:     set[str]  = set()

    for error in errors[:8]:                     # FIX v1: was [:5]
        # Flutter format: "lib/main.dart:42:8 • error • ..."
        # Old format:     "lib/main.dart:42:8: error: ..."
        match = re.search(r"(lib/[\w/]+\.dart)", error)
        if not match:
            match = re.search(r"([\w/]+\.dart)", error)
        if match:
            rel_path  = match.group(1).lstrip("/")
            full_path = os.path.join(project_path, rel_path)
            if full_path not in seen and os.path.exists(full_path):
                seen.add(full_path)
                try:
                    with open(full_path, encoding="utf-8") as f:
                        content = f.read()
                    contents.append(
                        f"\n--- {rel_path} "
                        f"({len(content.splitlines())} lines) ---\n"
                        f"{content[:3000]}"             # FIX v1: was 1500
                    )
                except Exception as e:
                    contents.append(f"\n--- {rel_path} --- (unreadable: {e})")

    return "\n".join(contents) if contents else "(no source files found)"


def _parse_and_write_files(
    llm_output: str,
    project_path: str,
) -> tuple[list[str], list[str]]:
    """
    Parse ===FILE:=== blocks (primary) and fenced code blocks (fallback)
    from DeepSeek R1 output. Write each file to disk.

    Returns (written: list[str], skipped: list[str]).
    FIX v2: placeholder guard prevents writing TODO-only files.
    """
    written: list[str] = []
    skipped: list[str] = []

    # Primary format: ===FILE: lib/x.dart===\n...\n===END===
    matches = re.findall(
        r"===FILE:\s*(.+?)===\n(.*?)===END===",
        llm_output,
        re.DOTALL,
    )

    # Fallback: ```dart\n// lib/x.dart\n...\n```
    if not matches:
        matches = re.findall(
            r"```(?:dart|yaml|json)\s+(?://\s*)?(.+?\.(?:dart|yaml|json))\n(.*?)```",
            llm_output,
            re.DOTALL,
        )

    for raw_path, content in matches:
        file_path = raw_path.strip()
        content   = content.strip()

        if not file_path or not content:
            skipped.append(file_path or "(empty path)")
            continue

        # FIX v2: reject placeholder content
        if _is_placeholder(content):
            skipped.append(f"{file_path} (placeholder — skipped)")
            _log(f"autogen_node: SKIPPED placeholder file: {file_path}")
            print(f"  ⚠️  AutoGen: skipped placeholder file: {file_path}")
            continue

        full_path = os.path.join(project_path, file_path)
        try:
            os.makedirs(os.path.dirname(full_path), exist_ok=True)
            with open(full_path, "w", encoding="utf-8") as f:
                f.write(content)
            written.append(full_path)
            _log(f"autogen_node wrote: {file_path}")
            print(f"  🤖 AutoGen fixed: {file_path}")
        except Exception as e:
            skipped.append(f"{file_path} (write error: {e})")
            _log(f"autogen_node write FAILED: {file_path} — {e}")

    return written, skipped


def _build_summaries(project_path: str) -> dict:
    """
    Delegate to core.file_utils.build_summaries() if available.
    FIX v2: removed duplicate implementation.
    """
    if _SUMMARIES_OK:
        try:
            return _build_summaries_core(project_path)
        except Exception:
            pass

    # Inline fallback — only used if core.file_utils unavailable
    summaries: dict[str, str] = {}
    skip = {".git", "build", ".dart_tool", "__pycache__"}
    for root, dirs, files in os.walk(project_path):
        dirs[:] = [d for d in dirs if d not in skip]
        for f in files:
            if f.endswith((".dart", ".yaml", ".py")):
                fp = os.path.join(root, f)
                try:
                    with open(fp, encoding="utf-8") as fh:
                        summaries[fp] = fh.read()[:300].replace("\n", " ")
                except Exception:
                    pass
    return summaries


# ── Main node ─────────────────────────────────────────────────

def autogen_node(state: BuildState) -> dict:
    from core.model_manager import release_agent_slot
    cfg        = state.get("agent_config")
    agent_name = cfg.agent_name if cfg else "autogen"

    try:

        """
        LangGraph node: DeepSeek R1 escalation for stagnated errors.

        Triggered ONLY when qwen2.5-coder failed to fix the same errors
        across 2+ iterations (error_hash == prev_error_hash).

        Pipeline:
        1. switch_for_agent("autogen") — load DeepSeek R1
        2. Build deep-analysis prompt with actual file contents
        3. Invoke DeepSeek R1 chain-of-thought
        4. Parse + write fixed files (with placeholder guard)
        5. eject_after_agent("autogen") — free VRAM
        6. Detect stagnation: if hash still unchanged → "stagnated"
        """
        prog = NodeProgress("autogen", "deepseek_r1")
        prog.start()

        project   = state.get("output_dir") or state.get("project_path", "")
        iteration = int(state.get("iteration", 0))
        curr_hash = state.get("error_hash", "")
        prev_hash = state.get("prev_error_hash", "")

        _log(
            f"autogen_node START | iter={iteration} "
            f"hash_same={curr_hash == prev_hash} dir={project}"
        )

        # ── Load DeepSeek R1 model ────────────────────────────────
        # FIX v2: switch model BEFORE importing llm_config
        switch_for_agent("autogen")

        try:
            # Lazy import — avoids crash if model not loaded at startup
            from llm_config import deepseek_r1
        except ImportError as e:
            prog.stop("❌ deepseek_r1 not available", "red")
            _log(f"autogen_node IMPORT ERROR: {e}")
            return {
                "autogen_output":      f"deepseek_r1 import failed: {e}",
                "errors":              state.get("errors", []),
                "validation_warnings": state.get("validation_warnings", []),
                "analyze_output":      state.get("analyze_output", ""),
                "prev_error_hash":     prev_hash,
                "error_hash":          curr_hash,
                "done":                False,
                "iteration":           iteration + 1,
                "build_status":        "autogen_unavailable",
                "framework_used":      state.get("framework_used", ""),
            }

        try:
            errors_text = "\n".join(state.get("errors", [])[:10])
            files_text  = "\n".join(
                list(state.get("files_summary", {}).keys())[:15]
            )
            framework   = state.get("framework", "Flutter")

            # Actual file contents for deep context
            file_contents = _read_failing_files(
                state.get("errors", []), project
            )

            # ── Build prompt (capped at 6000 chars total) ─────────
            # FIX v2: v1 had no cap — context overflow on large projects
            prompt_body = f"""
                CRITICAL ESCALATION — DEEP ROOT CAUSE ANALYSIS REQUIRED

                The fast debug agent (qwen2.5-coder) has FAILED to fix these errors
                across {iteration} iterations. The error hash is identical — it is STUCK.

                PROJECT:   {project}
                FRAMEWORK: {framework}
                ITERATION: {iteration} (stagnation confirmed)

                ERRORS (same across 2+ iterations):
                {errors_text}

                ACTUAL FILE CONTENTS:
                {file_contents}

                ALL FILES IN PROJECT:
                {files_text}

                DEEP ANALYSIS PROTOCOL:
                STEP 1 — THINK through every possible root cause:
                - Import path issues (wrong package name, missing part of)
                - Type mismatches / null safety violations
                - Missing deps in pubspec.yaml
                - Package version conflicts
                - Wrong class/method signatures
                - Missing generated files (.g.dart from build_runner)

                STEP 2 — Identify THE real root cause (not just the symptom)

                STEP 3 — Write COMPLETE fixed file contents:
                ===FILE: lib/filename.dart===
                [complete corrected Dart file — no TODOs, no placeholders]
                ===END===

                STEP 4 — Explain why previous fix attempts failed

                FORBIDDEN: partial fixes, "change line X to Y" without full file,
                        writing // TODO, throw UnimplementedError, or any placeholder.
                DONE WHEN: Every error above has a COMPLETE file fix written out.
                """
            # Trim to 6000 chars to avoid context overflow
            prompt = prompt_body[:6000]

            # ── Invoke DeepSeek R1 ────────────────────────────────
            llm_result   = deepseek_r1.invoke(prompt)
            llm_content  = getattr(llm_result, "content", str(llm_result))

            # ── Parse + write fixed files ─────────────────────────
            written, skipped = _parse_and_write_files(llm_content, project)

            if skipped:
                _log(f"autogen_node skipped files: {skipped}")

            # ── Rebuild file summaries ────────────────────────────
            summaries = _build_summaries(project)

            # ── Stagnation detection ──────────────────────────────
            # If no files were written AND errors unchanged → stagnated
            new_errors = state.get("errors", [])
            new_hash   = compute_error_hash(new_errors)
            stagnated  = (len(written) == 0) or (new_hash == curr_hash)
            build_status = "stagnated" if stagnated else "running"

            if stagnated:
                _log(f"autogen_node STAGNATED — no new files written or hash unchanged")

            prog.stop(
                f"✅ AutoGen fixed {len(written)} file(s)"
                + (f" | ⚠️  skipped {len(skipped)}" if skipped else ""),
                "green" if written else "yellow",
            )

            _log(
                f"autogen_node END | written={len(written)} skipped={len(skipped)} "
                f"stagnated={stagnated}"
            )
        # ── Phase 5: persist artifacts + record outcome ────────
            try:
                from meta_orchestrator.memory.artifacts import save_artifacts
                from meta_orchestrator.memory.agents import record_task_outcome
                _project_id = state.get("run_id") or state.get("project_id", "unknown")
                _active_id  = state.get("active_task_id", "")
                _succeeded  = not stagnated and len(written) > 0
                if written and _active_id:
                    save_artifacts(_project_id, _active_id, written, kind="code")
                record_task_outcome(agent_name, success=_succeeded)
            except Exception:
                pass
            # ──────────────────────────────────────────────────────

            return {
                "autogen_output":      llm_content[:4000],   # cap to avoid state bloat
                "files_written":       state.get("files_written", []) + written,
                "files_summary":       summaries,
                "errors":              new_errors,
                "validation_warnings": state.get("validation_warnings", []),
                "analyze_output":      state.get("analyze_output", ""),
                "prev_error_hash":     curr_hash,   # reset stagnation tracker
                "error_hash":          new_hash,
                "done":                False,        # analyze_node decides done
                "iteration":           iteration + 1,
                "build_status":        build_status,
                "framework_used":      f"AutoGen/deepseek-r1 (iter {iteration})",
            }

        except Exception as e:
            tb = traceback.format_exc()
            prog.stop(f"❌ AutoGen failed: {str(e)[:60]}", "red")
            _log(f"autogen_node EXCEPTION:\n{tb}")
            # Don't re-raise — return error state so graph continues
             # ── Phase 5: record failure ────────────────────────────
            try:
                from meta_orchestrator.memory.agents import record_task_outcome
                record_task_outcome(agent_name, success=False)
            except Exception:
                pass
            # ──────────────────────────────────────────────────────
            return {
                "autogen_output":      f"AutoGen exception: {e}\n{tb[:500]}",
                "files_written":       state.get("files_written", []),
                "files_summary":       state.get("files_summary", {}),
                "errors":              state.get("errors", []),
                "validation_warnings": state.get("validation_warnings", []),
                "analyze_output":      state.get("analyze_output", ""),
                "prev_error_hash":     prev_hash,
                "error_hash":          curr_hash,
                "done":                False,
                "iteration":           iteration + 1,
                "build_status":        "autogen_error",
                "framework_used":      state.get("framework_used", ""),
            }

        finally:
            # Always eject AutoGen model — it uses most VRAM
            eject_after_agent("autogen")
    finally:
        release_agent_slot(agent_name)