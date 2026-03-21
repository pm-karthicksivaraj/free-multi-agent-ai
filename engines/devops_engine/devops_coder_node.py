# engines/devops_engine/devops_coder_node.py
from __future__ import annotations
import os, subprocess, traceback
from typing import Dict, Any, List
from llm.manager import switch_for_agent
from engines.devops_engine.devops_fix_rules import DEVOPS_FIX_RULES


def _run_devops_checks(project: str) -> tuple[bool, List[str]]:
    errors = []

    # Validate docker-compose.yml if present
    compose_file = os.path.join(project, "docker-compose.yml")
    if os.path.exists(compose_file):
        try:
            res = subprocess.run(
                ["docker", "compose", "-f", compose_file, "config"],
                cwd=project, capture_output=True, text=True, timeout=30,
            )
            if res.returncode != 0:
                errors.append(
                    f"docker compose config failed:\n{(res.stdout + res.stderr)[:500]}"
                )
        except FileNotFoundError:
            errors.append("docker not found — skipping compose validation")
        except subprocess.TimeoutExpired:
            errors.append("docker compose config timed out")

    # Validate Dockerfile exists and has basic structure
    dockerfile = os.path.join(project, "Dockerfile")
    if os.path.exists(dockerfile):
        with open(dockerfile) as f:
            content = f.read()
        if "FROM" not in content:
            errors.append("Dockerfile missing FROM instruction")
        if "latest" in content.lower():
            errors.append("Dockerfile uses :latest tag — violates DEVOPS_FIX_RULES")
    else:
        errors.append("Dockerfile not found in project root")

    # Validate GitHub Actions workflow if present
    workflow_dir = os.path.join(project, ".github", "workflows")
    if os.path.exists(workflow_dir):
        for fname in os.listdir(workflow_dir):
            if fname.endswith((".yml", ".yaml")):
                fpath = os.path.join(workflow_dir, fname)
                with open(fpath) as f:
                    wf = f.read()
                if "secrets." not in wf and "password" in wf.lower():
                    errors.append(f"{fname}: hardcoded credentials detected")

    return len(errors) == 0, errors


def devops_coder_node(state: Dict[str, Any]) -> Dict[str, Any]:
    from core.model_manager import release_agent_slot
    cfg        = state.get("agent_config")
    agent_name = cfg.agent_name if cfg else "devops"

    try:
        from core.model_manager import switch_for_agent, eject_after_agent
        from progress_display import NodeProgress
        from meta_orchestrator.state import BuildState, compute_error_hash
        from core.node_helpers import (
            _get_infra_llm, _parse_and_write_files,
            _collect_context, _safe_truncate, _log,
        )
        from meta_orchestrator.task_engine import (
            tasks_from_dicts, tasks_to_dicts, mark_done, mark_failed,
        )

        role = (
        state.get("current_role")
        or state.get("active_persona")
        or state.get("role_required")
        or "senior_devops"
        )
        switch_for_agent(role, state=state)
        prog = NodeProgress("devops_coder", "granite_code")
        prog.start()

        project   = state.get("output_dir") or state.get("project_path", "")
        iteration = int(state.get("iteration", 0))
        max_iter  = int(state.get("max_iterations", 5))
        errors    = state.get("errors", []) or []
        request   = state.get("request", "")
        pkg_name  = state.get("package_name", "my_service")

        llm          = _get_infra_llm()      # granite-code for devops
        file_context = _collect_context(state)
        errors_text  = "\n".join(errors[:15])

        raw_prompt = f"""You are an expert DevOps/Infrastructure engineer.
Write a COMPLETE, production-ready Docker + CI/CD + infrastructure setup.

Service  : {pkg_name}
Project  : {project}
Request  : {request}
Iteration: {iteration}/{max_iter}

ERRORS TO FIX:
{errors_text}

{DEVOPS_FIX_RULES}

CURRENT FILES:
{file_context}

OUTPUT FORMAT:
===FILE: Dockerfile===
[complete file]
===END===

===FILE: docker-compose.yml===
[complete file]
===END===

===FILE: .github/workflows/ci.yml===
[complete file]
===END===

Write ALL infrastructure files needed.
docker compose config must pass. No :latest tags. No hardcoded secrets.
"""

        prompt     = _safe_truncate(raw_prompt)
        result     = llm.call(prompt)
        raw_output = getattr(result, "content", str(result)) or ""

        written, skipped = _parse_and_write_files(raw_output, project, iteration)

        if not written:
            raise RuntimeError(f"DevOps coder produced no files (iter {iteration})")

        ok, check_errors = _run_devops_checks(project)
        new_hash     = compute_error_hash(check_errors)
        build_status = "running" if ok else "debug_needed"

        prog.stop(
            f"✅ DevOps coder wrote {len(written)} files"
            + (f" | ❌ {len(check_errors)} errors" if check_errors else ""),
            "green" if ok else "yellow",
        )

        # ── Task DAG update ───────────────────────────────────────
        try:
            tasks_raw = state.get("tasks", [])
            active_id = state.get("active_task_id")
            if tasks_raw and active_id:
                tasks = tasks_from_dicts(tasks_raw)
                for t in tasks:
                    if t.id == active_id:
                        mark_done(t, agent_name, artifact_paths=written) if ok \
                            else mark_failed(t, check_errors[0] if check_errors else "devops check failed", agent_name)
                        break
                state["tasks"] = tasks_to_dicts(tasks)
        except Exception:
            pass

        # ── Phase 5: persist artifacts + record outcome ───────────
        try:
            from meta_orchestrator.memory.artifacts import save_artifacts
            from meta_orchestrator.memory.agents import record_task_outcome
            _project_id = state.get("run_id") or state.get("project_id", "unknown")
            _active_id  = state.get("active_task_id", "")
            if written and _active_id:
                save_artifacts(_project_id, _active_id, written, kind="config")
            record_task_outcome(agent_name, success=ok)
        except Exception:
            pass

        eject_after_agent("devops")

        return {
            "files_written":   state.get("files_written", []) + written,
            "errors":          check_errors,
            "error_hash":      new_hash,
            "prev_error_hash": state.get("error_hash", ""),
            "build_status":    build_status,
            "iteration":       iteration + 1,
            "framework_used":  f"LangGraph/devops_coder (iter {iteration})",
            "package_name":    pkg_name,
            "done":            ok,
        }

    except Exception as e:
        traceback.print_exc()
        return {
            "files_written":  state.get("files_written", []),
            "errors":         [str(e)],
            "build_status":   "coder_error",
            "iteration":      int(state.get("iteration", 0)) + 1,
            "framework_used": state.get("framework_used", ""),
            "package_name":   state.get("package_name", ""),
            "done":           False,
        }
    finally:
        release_agent_slot(agent_name)
