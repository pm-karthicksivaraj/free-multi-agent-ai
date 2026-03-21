# engines/react_engine/react_coder_node.py
from __future__ import annotations
import os, subprocess, traceback
from typing import Dict, Any, List
from llm.manager import switch_for_agent
from engines.react_engine.react_fix_rules import REACT_FIX_RULES


def _run_npm_checks(project: str) -> tuple[bool, List[str]]:
    """
    Run: npm run build + npm run lint
    Returns (ok, list_of_errors)
    """
    errors = []

    for cmd in [["npm", "run", "build"], ["npm", "run", "lint"]]:
        try:
            res = subprocess.run(
                cmd,
                cwd=project,
                capture_output=True,
                text=True,
                timeout=120,
            )
            if res.returncode != 0:
                errors.append(f"{' '.join(cmd)} failed:\n{(res.stdout + res.stderr)[:500]}")
        except subprocess.TimeoutExpired:
            errors.append(f"{' '.join(cmd)} timed out")
        except FileNotFoundError:
            errors.append(f"{cmd[0]} not found — is Node.js installed?")

    return len(errors) == 0, errors


def react_coder_node(state: Dict[str, Any]) -> Dict[str, Any]:
   
    from core.model_manager import release_agent_slot
    cfg        = state.get("agent_config")
    agent_name = cfg.agent_name if cfg else "coder"

    try:
        from model_manager import switch_for_agent, eject_after_agent
        from core.progress_display import NodeProgress
        from meta_orchestrator.state import BuildState, compute_error_hash
        from core.node_helpers import (
            _get_coder_llm, _parse_and_write_files,
            _collect_context, _safe_truncate, _log,
        )
        from meta_orchestrator.task_engine import (
            tasks_from_dicts, tasks_to_dicts, mark_done, mark_failed,
        )

        role = (
        state.get("current_role")
        or state.get("active_persona")
        or state.get("role_required")
        or "senior_frontend"
        )
        switch_for_agent(role, state=state)
        prog = NodeProgress("react_coder", "qwen25_coder")
        prog.start()

        project   = state.get("output_dir") or state.get("project_path", "")
        iteration = int(state.get("iteration", 0))
        max_iter  = int(state.get("max_iterations", 5))
        errors    = state.get("errors", []) or []
        request   = state.get("request", "")
        pkg_name  = state.get("package_name", "my_app")

        llm          = _get_coder_llm()
        file_context = _collect_context(state)
        errors_text  = "\n".join(errors[:15])

        raw_prompt = f"""You are an expert React/TypeScript developer.
Write a COMPLETE, production-ready React 18 + Vite + TypeScript project.

Package : {pkg_name}
Project : {project}
Request : {request}
Iteration: {iteration}/{max_iter}

ERRORS TO FIX:
{errors_text}

{REACT_FIX_RULES}

CURRENT FILES:
{file_context}

OUTPUT FORMAT:
===FILE: src/App.tsx===
[complete file]
===END===

===FILE: package.json===
[complete file]
===END===

Write ALL files needed. Zero ESLint errors. Zero TypeScript errors. npm run build must pass.
"""

        prompt = _safe_truncate(raw_prompt)
        result = llm.call(prompt)
        raw_output = getattr(result, "content", str(result)) or ""

        written, skipped = _parse_and_write_files(raw_output, project, iteration)

        if not written:
            raise RuntimeError(f"React coder produced no files (iter {iteration})")

        ok, npm_errors = _run_npm_checks(project)

        new_hash = compute_error_hash(npm_errors)
        build_status = "running" if ok else "debug_needed"

        prog.stop(
            f"✅ React coder wrote {len(written)} files"
            + (f" | ❌ {len(npm_errors)} build errors" if npm_errors else ""),
            "green" if ok else "yellow",
        )

        # Task DAG update
        try:
            tasks_raw = state.get("tasks", [])
            active_id = state.get("active_task_id")
            if tasks_raw and active_id:
                tasks = tasks_from_dicts(tasks_raw)
                for t in tasks:
                    if t.id == active_id:
                        mark_done(t, agent_name, artifact_paths=written) if ok \
                            else mark_failed(t, npm_errors[0] if npm_errors else "build failed", agent_name)
                        break
                state["tasks"] = tasks_to_dicts(tasks)
        except Exception:
            pass

        # Phase 5 artifacts
        try:
            from meta_orchestrator.memory.artifacts import save_artifacts
            from meta_orchestrator.memory.agents import record_task_outcome
            project_id = state.get("run_id") or state.get("project_id", "unknown")
            active_id  = state.get("active_task_id", "")
            if written and active_id:
                save_artifacts(project_id, active_id, written, kind="code")
            record_task_outcome(agent_name, success=ok)
        except Exception:
            pass

        eject_after_agent("coder")

        return {
            "files_written":    state.get("files_written", []) + written,
            "errors":           npm_errors,
            "error_hash":       new_hash,
            "prev_error_hash":  state.get("error_hash", ""),
            "build_status":     build_status,
            "iteration":        iteration + 1,
            "framework_used":   f"LangGraph/react_coder (iter {iteration})",
            "package_name":     pkg_name,
            "done":             ok,
        }

    except Exception as e:
        tb = traceback.format_exc()
        return {
            "files_written":   state.get("files_written", []),
            "errors":          [str(e)],
            "build_status":    "coder_error",
            "iteration":       int(state.get("iteration", 0)) + 1,
            "framework_used":  state.get("framework_used", ""),
            "package_name":    state.get("package_name", ""),
            "done":            False,
        }
    finally:
        release_agent_slot(agent_name)
