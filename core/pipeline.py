# ============================================================
# core/pipeline.py — Flutter build pipeline gatekeeper
#
# Phase 3 — runs each build stage in order, gates on success.
# Wraps: pub_get → build_runner → gen_l10n → analyze → test
# ============================================================
from __future__ import annotations

import logging
import os
import subprocess
import time
from dataclasses import dataclass, field
from typing import Optional

from core.config import PIPELINE_STAGES
from core.preflight import PreflightResult, run_preflight

log = logging.getLogger(__name__)


@dataclass
class StageResult:
    stage_id:   str
    label:      str
    success:    bool
    returncode: int
    stdout:     str
    stderr:     str
    duration_s: float
    fix_hint:   Optional[str] = None

    def __str__(self) -> str:
        icon = "✅" if self.success else "❌"
        return (
            f"{icon} [{self.stage_id}] {self.label} "
            f"(exit {self.returncode}, {self.duration_s:.1f}s)"
        )


@dataclass
class PipelineResult:
    project_dir:    str
    stages:         list[StageResult] = field(default_factory=list)
    preflight:      Optional[PreflightResult] = None
    blocked_at:     Optional[str] = None

    @property
    def passed(self) -> bool:
        return self.blocked_at is None and all(s.success for s in self.stages if _is_gated(s.stage_id))

    @property
    def analyze_clean(self) -> bool:
        return any(s.stage_id == "analyze" and s.success for s in self.stages)

    def summary(self) -> str:
        lines = [f"Pipeline {'✅ PASSED' if self.passed else '❌ FAILED'} — {self.project_dir}"]
        if self.preflight:
            lines.append(self.preflight.summary())
        for s in self.stages:
            lines.append(f"  {s}")
            if not s.success and s.fix_hint:
                lines.append(f"    💡 {s.fix_hint}")
            if not s.success and s.stderr:
                lines.append(f"    stderr: {s.stderr[:300]}")
        if self.blocked_at:
            lines.append(f"⛔ Blocked at stage: {self.blocked_at}")
        return "\n".join(lines)

    def failed_stages(self) -> list[StageResult]:
        return [s for s in self.stages if not s.success]

    def errors_for_stage(self, stage_id: str) -> str:
        for s in self.stages:
            if s.stage_id == stage_id:
                return s.stdout + "\n" + s.stderr
        return ""


def _is_gated(stage_id: str) -> bool:
    for s in PIPELINE_STAGES:
        if s["id"] == stage_id:
            return s.get("gate", True)
    return True


def _run_command(cmd: str, cwd: str, timeout: int = 300) -> tuple[int, str, str]:
    """Run shell command; return (returncode, stdout, stderr)."""
    try:
        proc = subprocess.run(
            cmd,
            shell=True,
            cwd=cwd,
            capture_output=True,
            text=True,
            timeout=timeout,
        )
        return proc.returncode, proc.stdout, proc.stderr
    except subprocess.TimeoutExpired:
        return -1, "", f"Command timed out after {timeout}s: {cmd}"
    except Exception as exc:
        return -1, "", str(exc)


def run_stage(
    stage_id:    str,
    project_dir: str,
    *,
    timeout:     int = 300,
) -> StageResult:
    """Run a single named pipeline stage. Returns StageResult."""
    stage_cfg = next((s for s in PIPELINE_STAGES if s["id"] == stage_id), None)
    if not stage_cfg:
        return StageResult(
            stage_id=stage_id, label=stage_id,
            success=False, returncode=-1,
            stdout="", stderr=f"Unknown stage: {stage_id}",
            duration_s=0.0,
        )

    log.info("▶️  Running stage: %s — %s", stage_id, stage_cfg["cmd"])
    t0 = time.monotonic()
    rc, stdout, stderr = _run_command(stage_cfg["cmd"], project_dir, timeout=timeout)
    elapsed = round(time.monotonic() - t0, 2)

    success = rc == 0
    if not success:
        log.warning("❌ Stage %s failed (exit %d)", stage_id, rc)
        log.debug("stdout: %s", stdout[:500])
        log.debug("stderr: %s", stderr[:500])
    else:
        log.info("✅ Stage %s passed in %.1fs", stage_id, elapsed)

    return StageResult(
        stage_id=stage_id,
        label=stage_cfg["label"],
        success=success,
        returncode=rc,
        stdout=stdout,
        stderr=stderr,
        duration_s=elapsed,
        fix_hint=stage_cfg.get("fix_hint"),
    )


def run_pipeline(
    project_dir: str,
    *,
    stages:         Optional[list[str]] = None,
    skip_preflight: bool = False,
    force:          bool = False,
    timeout_per_stage: int = 300,
    request:           str = "",          # ← ADD THIS
) -> PipelineResult:
    """
    Run the full Flutter build pipeline (or a subset of stages).

    Args:
        project_dir:       Absolute path to the Flutter project.
        stages:            Subset of stage IDs to run (default: all).
        skip_preflight:    Skip static preflight checks (not recommended).
        force:             Run all stages even if a gated stage fails.
        timeout_per_stage: Per-stage timeout in seconds.

    Returns:
        PipelineResult with per-stage results and overall pass/fail.
    """
    result = PipelineResult(project_dir=project_dir)

    # ── Preflight static checks ───────────────────────────────
    if not skip_preflight:
        pf = run_preflight(project_dir, request=request)   # ← ADD request=request
        result.preflight = pf
        log.info(pf.summary())
        if not pf.passed:
            result.blocked_at = "preflight"
            log.error("⛔ Preflight failed — fix CRITICAL issues before running pipeline.")
            return result

    # ── Determine stage list ──────────────────────────────────
    ordered = [s["id"] for s in PIPELINE_STAGES]
    run_ids = stages if stages else ordered
    run_ids = [sid for sid in ordered if sid in run_ids]  # preserve order

    # ── Execute stages in order ───────────────────────────────
    for stage_id in run_ids:
        sr = run_stage(stage_id, project_dir, timeout=timeout_per_stage)
        result.stages.append(sr)

        if not sr.success and _is_gated(stage_id) and not force:
            result.blocked_at = stage_id
            log.error(
                "⛔ Gated stage '%s' failed — pipeline blocked. Fix errors, then retry.",
                stage_id,
            )
            return result

    return result


def run_analyze_only(project_dir: str) -> StageResult:
    """Convenience: run only `flutter analyze`."""
    return run_stage("analyze", project_dir)


def run_test_only(project_dir: str) -> StageResult:
    """Convenience: run only `flutter test`."""
    return run_stage("test", project_dir)


def assert_clean(project_dir: str) -> None:
    """
    Raise RuntimeError if `flutter analyze` has errors.
    Use as a hard gate in agent pipelines before shipping.
    """
    result = run_analyze_only(project_dir)
    if not result.success:
        raise RuntimeError(
            f"flutter analyze failed — fix all errors before continuing.\n"
            f"{result.stdout}\n{result.stderr}"
        )
