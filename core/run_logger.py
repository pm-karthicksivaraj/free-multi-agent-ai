# ============================================================
# core/run_logger.py — JSON Run Logger + RL Training Data Collector
# v2.0
#
# TWO output files:
#
#   output/run_logs/runs.jsonl           ← one record per pipeline run
#                                           (stats, scores, durations)
#
#   output/run_logs/rl_experiences.jsonl ← one record per NODE per run
#                                           (request, model, prompt,
#                                            response, self_eval_score)
#                                           → GRPO/DPO training data
#
# Usage in main.py:
#
#   from core.run_logger import RunLogger
#   log = RunLogger()
#   log.start(request=request, domain=domain, mode=mode, model=model)
#   state["run_id"] = log._record["run_id"]
#   # ... run pipeline ...
#   log.finish(state=final_state, success=True)
#
# Usage in any node (coder_node, planner_node, etc.):
#
#   from core.run_logger import NodeExperienceLogger
#   NodeExperienceLogger.record(
#       run_id          = state.get("run_id", ""),
#       node            = "coder",
#       model           = model,
#       prompt          = prompt[:4000],
#       response        = response[:4000],
#       self_eval_score = state.get("self_eval_score"),
#       domain          = state.get("domain", ""),
#       category        = state.get("request_category", ""),
#       persona         = state.get("active_persona", ""),
#   )
#
# Changes from v1.0 → v2.0:
#   + NodeExperienceLogger (RL training data per node)
#   + rl_experiences.jsonl (second output file)
#   + _node_traces + record_node() + _flush_traces() on RunLogger
#   + set_active_logger() / clear_active_logger() singleton
#   + uuid run_id (collision-safe)
#   + sha256 prompt_hash (dedup detection)
#   + _rotate_if_needed() (50 MB log rotation)
#   + tags dict (A/B test groups, prompt variants)
#   + load_rl_experiences() + compute_rl_stats() helpers
#   FIX: start() changed from @classmethod to instance method
#   FIX: set_active_logger() moved to last line of start()
#   FIX: "\n" single backslash in all file writes
# ============================================================
from __future__ import annotations

import json
import os
import time
import uuid
from datetime import datetime, timezone
from hashlib import sha256
from typing import Any, Dict, List, Optional


ROOT_DIR             = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LOGS_DIR             = os.path.join(ROOT_DIR, "output", "run_logs")
RUNS_FILE            = os.path.join(LOGS_DIR, "runs.jsonl")
RL_EXPERIENCES_FILE  = os.path.join(LOGS_DIR, "rl_experiences.jsonl")
os.makedirs(LOGS_DIR, exist_ok=True)


# ── Log rotation — 50 MB cap ─────────────────────────────────
_LOG_ROTATE_BYTES = 50 * 1024 * 1024


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _safe_int(val, default: int = 0) -> int:
    try:
        return int(val or 0)
    except (TypeError, ValueError):
        return default


def _safe_float(val, default: float = 0.0) -> float:
    try:
        return float(val or 0.0)
    except (TypeError, ValueError):
        return default


def _rotate_if_needed(filepath: str) -> None:
    """
    Rename file to <file>.YYYYMMDD_HHMM.bak when it exceeds 50 MB.
    Never raises — silently skips on any error.
    """
    try:
        if os.path.exists(filepath) and os.path.getsize(filepath) > _LOG_ROTATE_BYTES:
            stamp   = datetime.now().strftime("%Y%m%d_%H%M")
            rotated = f"{filepath}.{stamp}.bak"
            os.rename(filepath, rotated)
    except Exception:
        pass


# ═══════════════════════════════════════════════════════════════
# RUN LOGGER
# ═══════════════════════════════════════════════════════════════

class RunLogger:
    """
    Logs one pipeline run to runs.jsonl.
    Also collects per-node RL experiences and flushes them to
    rl_experiences.jsonl at run end.

    Schema (runs.jsonl — one JSON object per line):
    {
        "run_id":              "flutter_new_a3f92b1c_20260310143021",
        "timestamp":           "2026-03-10T14:30:21.000Z",
        "request":             "Build a Flutter weather app",
        "domain":              "flutter",
        "mode":                "new",
        "model":               "qwen2.5-coder-7b",
        "backend":             "Ollama",
        "tags":                {"prompt_variant": "v2"},
        "success":             true,
        "duration_s":          87.4,
        "iterations":          3,
        "files_written":       12,
        "errors_final":        0,
        "quality_score":       8,
        "prompt_tokens":       4200,
        "completion_tokens":   1800,
        "self_eval_score":     7,
        "used_fallback":       false,
        "node_count":          6,
        "checkpoint_run_id":   "flutter_new_a3f92b1c_20260310143021"
    }
    """

    def __init__(self) -> None:
        self._record:      Dict[str, Any]       = {}
        self._start_time:  float                = 0.0
        self._node_traces: List[Dict[str, Any]] = []

    def start(
        self,
        request:  str  = "",
        domain:   str  = "",
        mode:     str  = "new",
        model:    str  = "",
        backend:  str  = "",
        run_id:   str  = "",
        tags:     Optional[Dict[str, str]] = None,
    ) -> "RunLogger":
        """
        Begin timing and initialise the run record.
        Returns self so callers can chain:
            log = RunLogger().start(request=..., domain=...)
        """
        self._start_time = time.time()
        ts  = _now_iso()
        # UUID suffix prevents collisions when two runs start in the same second
        rid = run_id or (
            f"{domain or 'run'}_{mode}_{uuid.uuid4().hex[:8]}_"
            f"{datetime.now().strftime('%Y%m%d%H%M%S')}"
        )
        self._record = {
            "run_id":            rid,
            "timestamp":         ts,
            "request":           (request or "")[:200],
            "domain":            domain or "",
            "mode":              mode or "new",
            "model":             model or "",
            "backend":           backend or "",
            "tags":              tags or {},
            "success":           None,
            "duration_s":        0.0,
            "iterations":        0,
            "files_written":     0,
            "errors_final":      0,
            "quality_score":     0,
            "prompt_tokens":     0,
            "completion_tokens": 0,
            "self_eval_score":   None,
            "used_fallback":     False,
            "node_count":        0,
            "checkpoint_run_id": "",
        }
        # FIX v2.0: set_active_logger AFTER _record is fully built
        set_active_logger(self)
        return self

    def record_node(
        self,
        node:                     str,
        model:                    str   = "",
        prompt:                   str   = "",
        response:                 str   = "",
        self_eval_score:          Optional[int]   = None,
        domain:                   str   = "",
        project_type:             str   = "",
        duration_s:               float = 0.0,
        category:                 str   = "",
        framework:                str   = "",
        persona:                  str   = "",
        temperature:              float = 0.7,
        max_tokens:               int   = 2048,
        prompt_tokens_actual:     int   = 0,
        completion_tokens_actual: int   = 0,
        inference_time_s:         float = 0.0,
        tags:                     Optional[Dict[str, str]] = None,
        extra:                    Optional[Dict[str, Any]] = None,
    ) -> None:
        """
        Queue one node's (prompt, response, score) as an RL experience.
        All traces are flushed atomically to rl_experiences.jsonl in finish().

        RL signal:
          self_eval_score >= 7  → positive  (reinforce)
          self_eval_score <= 4  → negative  (avoid)
          4 < score < 7         → neutral
          None                  → backfilled in finish() when score arrives
        """
        run_id       = self._record.get("run_id", "")
        prompt_str   = (prompt   or "")[:4000]
        response_str = (response or "")[:4000]
        label        = (
            "positive" if (self_eval_score or 0) >= 7
            else "negative" if (self_eval_score or 10) <= 4
            else "neutral"
        )
        trace = {
            # ── Identity ──────────────────────────────────────
            "run_id":                   run_id,
            "timestamp":                _now_iso(),
            "node":                     node,
            "model":                    model,
            "domain":                   domain or self._record.get("domain", ""),
            "project_type":             project_type,
            # ── Contextual features (bandit) ──────────────────
            "category":                 category,
            "framework":                framework,
            "persona":                  persona,
            "temperature":              temperature,
            "max_tokens":               max_tokens,
            # ── RL training tuple ─────────────────────────────
            "prompt":                   prompt_str,
            "prompt_hash":              sha256(prompt_str.encode()).hexdigest()[:16],
            "response":                 response_str,
            "self_eval_score":          self_eval_score,
            "rl_label":                 label,
            # ── Cost & performance signals ────────────────────
            "duration_s":               round(duration_s, 2),
            "inference_time_s":         round(inference_time_s, 2),
            "prompt_tokens_actual":     prompt_tokens_actual,
            "completion_tokens_actual": completion_tokens_actual,
            # ── Preference training stubs (fill during curation)
            "chosen":                   None,
            "rejected":                 [],
            # ── Tags for A/B tests, prompt variants ───────────
            "tags": {
                **(self._record.get("tags") or {}),
                **(tags or {}),
            },
        }
        if extra:
            trace.update(extra)
        self._node_traces.append(trace)

    def finish(
        self,
        state:   Dict[str, Any] | None = None,
        success: bool = True,
        extra:   Dict[str, Any] | None = None,
    ) -> Dict[str, Any]:
        """
        Finalise run record, backfill RL scores, flush node traces.
        Returns the completed record dict.
        """
        duration = time.time() - self._start_time

        if state:
            # Backfill self_eval_score into traces recorded before eval ran
            final_score = state.get("self_eval_score")
            if final_score is not None:
                for trace in self._node_traces:
                    if trace.get("self_eval_score") is None:
                        trace["self_eval_score"] = final_score
                        trace["rl_label"] = (
                            "positive" if final_score >= 7
                            else "negative" if final_score <= 4
                            else "neutral"
                        )

            self._record.update({
                "success":           success,
                "duration_s":        round(duration, 2),
                "iterations":        _safe_int(state.get("iteration")),
                "files_written":     len(state.get("files_written") or []),
                "errors_final":      len(state.get("errors") or []),
                "quality_score":     _safe_int(state.get("quality_score")),
                "prompt_tokens":     _safe_int(state.get("prompt_tokens")),
                "completion_tokens": _safe_int(state.get("completion_tokens")),
                "self_eval_score":   state.get("self_eval_score"),
                "used_fallback":     bool(state.get("used_fallback", False)),
                "checkpoint_run_id": state.get("_run_id", ""),
                "model":             state.get("last_model") or self._record.get("model", ""),
                "backend":           state.get("llm_backend") or self._record.get("backend", ""),
                "node_count":        len(self._node_traces),
            })
        else:
            self._record["success"]    = success
            self._record["duration_s"] = round(duration, 2)
            self._record["node_count"] = len(self._node_traces)

        if extra:
            self._record.update(extra)

        # Write run summary to runs.jsonl
        self._append(self._record)

        # Flush all node traces to rl_experiences.jsonl
        self._flush_traces()

        # Deregister so NodeExperienceLogger falls back to direct writes
        clear_active_logger()

        return dict(self._record)

    def _append(self, record: Dict[str, Any]) -> None:
        try:
            _rotate_if_needed(RUNS_FILE)
            with open(RUNS_FILE, "a", encoding="utf-8") as f:
                # FIX v2.0: single backslash \n (not \\n)
                f.write(json.dumps(record, default=str) + "\n")
        except Exception as e:
            print(f"  ⚠️  RunLogger: failed to write run log — {e}")

    def _flush_traces(self) -> None:
        """Write all queued node traces to rl_experiences.jsonl."""
        if not self._node_traces:
            return
        try:
            _rotate_if_needed(RL_EXPERIENCES_FILE)
            with open(RL_EXPERIENCES_FILE, "a", encoding="utf-8") as f:
                for trace in self._node_traces:
                    # FIX v2.0: single backslash \n (not \\n)
                    f.write(json.dumps(trace, default=str) + "\n")
        except Exception as e:
            print(f"  ⚠️  RunLogger: failed to write RL experiences — {e}")
        finally:
            self._node_traces.clear()

    @classmethod
    def run(
        cls,
        request: str = "",
        domain:  str = "",
        mode:    str = "new",
        model:   str = "",
        backend: str = "",
    ) -> "RunLogger":
        """Convenience factory: create and start in one call."""
        logger = cls()
        logger.start(
            request=request, domain=domain,
            mode=mode, model=model, backend=backend,
        )
        return logger


# ═══════════════════════════════════════════════════════════════
# ACTIVE LOGGER SINGLETON
# RunLogger.start() registers itself here.
# NodeExperienceLogger.record() routes through it when set.
# RunLogger.finish() clears it.
# ═══════════════════════════════════════════════════════════════

_active_logger: Optional["RunLogger"] = None


def set_active_logger(logger: "RunLogger") -> None:
    global _active_logger
    _active_logger = logger


def clear_active_logger() -> None:
    global _active_logger
    _active_logger = None


# ═══════════════════════════════════════════════════════════════
# NODE EXPERIENCE LOGGER
# Drop-in helper for individual nodes — no RunLogger instance needed.
# ═══════════════════════════════════════════════════════════════

class NodeExperienceLogger:
    """
    Static helper — add ~5 lines to any node after the LLM call:

        from core.run_logger import NodeExperienceLogger
        NodeExperienceLogger.record(
            run_id          = state.get("run_id", ""),
            node            = "coder",
            model           = model,
            prompt          = prompt,
            response        = content,
            domain          = state.get("domain", ""),
            category        = state.get("request_category", ""),
            persona         = state.get("active_persona", ""),
            inference_time_s = elapsed,
        )

    Routing logic:
      • If a RunLogger is active → trace is queued and flushed atomically
        at run end (consistent run_id, backfilled scores).
      • If no active RunLogger → writes directly to rl_experiences.jsonl
        so no data is lost even in partially-failed pipelines.

    rl_label values written:
      "positive"  self_eval_score >= 7  → reinforce this behaviour
      "negative"  self_eval_score <= 4  → avoid this behaviour
      "neutral"   4 < score < 7         → store but don't weight heavily
      (None score is backfilled by RunLogger.finish())
    """

    @staticmethod
    def record(
        run_id:                   str   = "",
        node:                     str   = "",
        model:                    str   = "",
        prompt:                   str   = "",
        response:                 str   = "",
        self_eval_score:          Optional[int]   = None,
        domain:                   str   = "",
        project_type:             str   = "",
        duration_s:               float = 0.0,
        category:                 str   = "",
        framework:                str   = "",
        persona:                  str   = "",
        temperature:              float = 0.7,
        max_tokens:               int   = 2048,
        prompt_tokens_actual:     int   = 0,
        completion_tokens_actual: int   = 0,
        inference_time_s:         float = 0.0,
        tags:                     Optional[Dict[str, str]] = None,
        extra:                    Optional[Dict[str, Any]] = None,
    ) -> None:
        """
        Record one (prompt, response, score) RL experience.
        Thread-safe: each call is a single atomic append.
        Never raises — silently skips on any error.
        """
        global _active_logger

        # Route through active RunLogger if registered
        if _active_logger is not None:
            _active_logger.record_node(
                node=node, model=model, prompt=prompt,
                response=response, self_eval_score=self_eval_score,
                domain=domain, project_type=project_type,
                duration_s=duration_s, category=category,
                framework=framework, persona=persona,
                temperature=temperature, max_tokens=max_tokens,
                prompt_tokens_actual=prompt_tokens_actual,
                completion_tokens_actual=completion_tokens_actual,
                inference_time_s=inference_time_s, tags=tags, extra=extra,
            )
            return

        # No active logger — write directly so no data is lost
        prompt_str   = (prompt   or "")[:4000]
        response_str = (response or "")[:4000]
        label = (
            "positive" if (self_eval_score or 0) >= 7
            else "negative" if (self_eval_score or 10) <= 4
            else "neutral"
        )
        trace = {
            "run_id":                   run_id,
            "timestamp":                _now_iso(),
            "node":                     node,
            "model":                    model,
            "domain":                   domain,
            "project_type":             project_type,
            "category":                 category,
            "framework":                framework,
            "persona":                  persona,
            "temperature":              temperature,
            "max_tokens":               max_tokens,
            "prompt":                   prompt_str,
            "prompt_hash":              sha256(prompt_str.encode()).hexdigest()[:16],
            "response":                 response_str,
            "self_eval_score":          self_eval_score,
            "rl_label":                 label,
            "duration_s":               round(duration_s, 2),
            "inference_time_s":         round(inference_time_s, 2),
            "prompt_tokens_actual":     prompt_tokens_actual,
            "completion_tokens_actual": completion_tokens_actual,
            "chosen":                   None,
            "rejected":                 [],
            "tags":                     tags or {},
        }
        if extra:
            trace.update(extra)
        try:
            _rotate_if_needed(RL_EXPERIENCES_FILE)
            with open(RL_EXPERIENCES_FILE, "a", encoding="utf-8") as f:
                f.write(json.dumps(trace, default=str) + "\n")
        except Exception:
            pass  # Never break the pipeline for logging


# ═══════════════════════════════════════════════════════════════
# READ / AGGREGATE HELPERS  (used by --stats dashboard)
# ═══════════════════════════════════════════════════════════════

def load_runs(limit: int = 0) -> List[Dict[str, Any]]:
    """Load all run records from runs.jsonl. Returns newest-first."""
    if not os.path.exists(RUNS_FILE):
        return []
    records: List[Dict[str, Any]] = []
    try:
        with open(RUNS_FILE, encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if line:
                    try:
                        records.append(json.loads(line))
                    except json.JSONDecodeError:
                        continue
    except Exception:
        return []
    records.sort(key=lambda r: r.get("timestamp", ""), reverse=True)
    return records[:limit] if limit else records


def compute_stats(runs: List[Dict[str, Any]]) -> Dict[str, Any]:
    """Aggregate statistics from a list of run records."""
    if not runs:
        return {"total": 0}

    total        = len(runs)
    successful   = sum(1 for r in runs if r.get("success"))
    failed       = total - successful
    success_rate = successful / total if total else 0.0

    durations      = [_safe_float(r.get("duration_s"))   for r in runs if r.get("duration_s")]
    quality_scores = [_safe_int(r.get("quality_score"))   for r in runs if r.get("quality_score")]
    files_counts   = [_safe_int(r.get("files_written"))   for r in runs if r.get("files_written")]
    iterations     = [_safe_int(r.get("iterations"))      for r in runs if r.get("iterations")]

    prompt_tokens     = sum(_safe_int(r.get("prompt_tokens"))     for r in runs)
    completion_tokens = sum(_safe_int(r.get("completion_tokens")) for r in runs)

    domain_counts: Dict[str, int] = {}
    for r in runs:
        d = r.get("domain") or "unknown"
        domain_counts[d] = domain_counts.get(d, 0) + 1

    model_counts: Dict[str, int] = {}
    for r in runs:
        m = r.get("model") or "unknown"
        model_counts[m] = model_counts.get(m, 0) + 1

    fallback_count = sum(1 for r in runs if r.get("used_fallback"))

    def _avg(lst):
        return round(sum(lst) / len(lst), 2) if lst else 0

    def _med(lst):
        if not lst:
            return 0
        s = sorted(lst)
        mid = len(s) // 2
        return s[mid] if len(s) % 2 else (s[mid - 1] + s[mid]) / 2

    return {
        "total":                    total,
        "successful":               successful,
        "failed":                   failed,
        "success_rate":             round(success_rate * 100, 1),
        "avg_duration_s":           _avg(durations),
        "avg_quality":              _avg(quality_scores),
        "avg_files":                _avg(files_counts),
        "avg_iterations":           _avg(iterations),
        "median_duration":          _med(durations),
        "total_prompt_tokens":      prompt_tokens,
        "total_completion_tokens":  completion_tokens,
        "domain_counts":  dict(sorted(domain_counts.items(), key=lambda x: -x[1])),
        "model_counts":   dict(sorted(model_counts.items(),  key=lambda x: -x[1])),
        "fallback_runs":  fallback_count,
        "fallback_rate":  round(fallback_count / total * 100, 1) if total else 0.0,
    }


# ═══════════════════════════════════════════════════════════════
# RL EXPERIENCE HELPERS
# ═══════════════════════════════════════════════════════════════

def load_rl_experiences(
    limit:        int = 0,
    node_filter:  str = "",   # e.g. "coder" → only coder_node traces
    label_filter: str = "",   # "positive" | "negative" | "neutral"
    min_score:    int = 0,    # e.g. 7 → only high-quality samples
) -> List[Dict[str, Any]]:
    """
    Load RL training samples from rl_experiences.jsonl.
    Returns newest-first. Useful for GRPO/DPO prep and bandit analysis.
    """
    if not os.path.exists(RL_EXPERIENCES_FILE):
        return []
    records: List[Dict[str, Any]] = []
    try:
        with open(RL_EXPERIENCES_FILE, encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if not line:
                    continue
                try:
                    r = json.loads(line)
                    if node_filter  and r.get("node")     != node_filter:
                        continue
                    if label_filter and r.get("rl_label") != label_filter:
                        continue
                    if (r.get("self_eval_score") or 0) < min_score:
                        continue
                    records.append(r)
                except json.JSONDecodeError:
                    continue
    except Exception:
        return []
    records.sort(key=lambda r: r.get("timestamp", ""), reverse=True)
    return records[:limit] if limit else records


def compute_rl_stats(experiences: List[Dict[str, Any]]) -> Dict[str, Any]:
    """
    Summarise RL training data.
    Rule of thumb: need >= 30 positive + 30 negative per (node, domain)
    pair before GRPO/DPO is worth attempting.
    """
    if not experiences:
        return {"total": 0, "ready_to_train": False}

    total    = len(experiences)
    positive = sum(1 for e in experiences if e.get("rl_label") == "positive")
    negative = sum(1 for e in experiences if e.get("rl_label") == "negative")
    neutral  = total - positive - negative

    model_scores: Dict[str, List[float]] = {}
    for e in experiences:
        m = e.get("model") or "unknown"
        s = e.get("self_eval_score")
        if s is not None:
            model_scores.setdefault(m, []).append(float(s))

    model_avg = {
        m: round(sum(scores) / len(scores), 2)
        for m, scores in model_scores.items()
    }

    pair_counts: Dict[str, int] = {}
    for e in experiences:
        key = f"{e.get('node','?')}:{e.get('domain','?')}"
        pair_counts[key] = pair_counts.get(key, 0) + 1

    bandit_ready = any(v >= 20 for v in pair_counts.values())
    grpo_ready   = positive >= 30 and negative >= 30

    max_pair = max(pair_counts.values(), default=0)
    return {
        "total":             total,
        "positive":          positive,
        "negative":          negative,
        "neutral":           neutral,
        "model_avg_score":   dict(sorted(model_avg.items(), key=lambda x: -x[1])),
        "pair_counts":       dict(sorted(pair_counts.items(), key=lambda x: -x[1])),
        "bandit_ready":      bandit_ready,
        "grpo_ready":        grpo_ready,
        "recommendation": (
            "Ready for GRPO/DPO training" if grpo_ready
            else "Ready for bandit" if bandit_ready
            else f"Collecting data — need {max(0, 20 - max_pair)} more runs"
        ),
    }


__all__ = [
    "RunLogger",
    "NodeExperienceLogger",
    "set_active_logger",
    "clear_active_logger",
    "load_runs",
    "load_rl_experiences",
    "compute_stats",
    "compute_rl_stats",
    "RL_EXPERIENCES_FILE",
    "RUNS_FILE",
]
