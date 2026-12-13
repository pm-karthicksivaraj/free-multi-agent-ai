# ============================================================
# core/capability_profile.py — v1
#
# Adaptive core, part 2 of 2: capability tiers + execution policy.
#
# Derives a hardware CapabilityProfile from the SystemProfile
# (core/system_profiler.py) and maps it to an immutable
# ExecutionPolicy that the orchestrator consults:
#
#   - max_parallel_llm       → LLMQueue semaphore width
#   - max_concurrent_models  → DeptResourceManager loaded-model cap
#   - max_subtasks           → supervisor decomposition cap
#   - *_model_size           → preferred model size in billions of
#                              params (best INSTALLED model is used;
#                              nothing is ever auto-downloaded)
#   - llm_max_tokens         → per-call token ceiling
#
# Override:  --profile {tiny,low,mid,high}  or  FMA_PROFILE env var.
#
# Design rules:
#   - Pure functions, frozen dataclasses → unit-testable without
#     hardware. No probing at import time.
#   - Same machine → same tier, every time (deterministic).
#   - LOW tier reproduces the previous hardcoded 16GB-M1 behavior
#     exactly: 1 parallel slot, 4-subtask cap, 2048 token cap.
# ============================================================
from __future__ import annotations

import os
import re
import threading
from dataclasses import dataclass
from enum import Enum
from typing import Dict, List, Optional, Sequence, Tuple

from core.system_profiler import SystemProfile, get_system_profile


def _log(msg: str) -> None:
    try:
        from core.utils import log_to_file
        log_to_file(f"[capability_profile] {msg}")
    except Exception:
        pass


# ══════════════════════════════════════════════════════════════
# Tiers
# ══════════════════════════════════════════════════════════════

class ProfileTier(str, Enum):
    TINY = "tiny"   # < 8 GB RAM   — one small model, minimal plans
    LOW  = "low"    # 8–16 GB     — serial inference (M1-safe default)
    MID  = "mid"    # 16–32 GB    — 2 parallel slots, larger models
    HIGH = "high"   # >= 32 GB    — 3 parallel slots, 14B-class models


_TIER_BY_NAME: Dict[str, ProfileTier] = {t.value: t for t in ProfileTier}
_ENV_VAR = "FMA_PROFILE"

TINY_MAX_RAM_GB = 8.0
LOW_MAX_RAM_GB  = 16.0
MID_MAX_RAM_GB  = 32.0


def derive_profile(
    system:   SystemProfile,
    override: Optional[str] = None,
) -> ProfileTier:
    """
    Map a SystemProfile to a ProfileTier.

    `override` (or FMA_PROFILE env var) wins when set to a valid
    tier name; "auto"/""/None → derive from total RAM. Unknown RAM
    (0.0) → LOW (safe serial default). Invalid override raises
    ValueError — a bad config should fail loudly, not silently.
    """
    value = (override if override is not None
             else os.getenv(_ENV_VAR, "")).strip().lower()
    if value and value not in ("auto", "none"):
        tier = _TIER_BY_NAME.get(value)
        if tier is None:
            raise ValueError(
                f"Invalid profile override '{value}'. "
                f"Expected one of: {', '.join(t.value for t in ProfileTier)}, auto."
            )
        return tier

    ram = system.total_ram_gb
    if ram <= 0:
        return ProfileTier.LOW
    if ram < TINY_MAX_RAM_GB:
        return ProfileTier.TINY
    if ram < LOW_MAX_RAM_GB:
        return ProfileTier.LOW
    if ram < MID_MAX_RAM_GB:
        return ProfileTier.MID
    return ProfileTier.HIGH


# ══════════════════════════════════════════════════════════════
# Execution policy
# ══════════════════════════════════════════════════════════════

@dataclass(frozen=True)
class ExecutionPolicy:
    tier:                   ProfileTier
    max_parallel_llm:       int      # concurrent LLM calls (semaphore width)
    max_concurrent_models:  int      # distinct loaded models allowed
    max_subtasks:           int      # supervisor decomposition cap
    planner_model_size:     float    # preferred size, billions of params
    coder_model_size:       float
    reviewer_model_size:    float
    llm_max_tokens:         int      # per-call output token ceiling
    context_token_budget:   int      # advisory per-node context budget
    allow_parallel_branches: bool    # DAG branches may fan out
    enable_vlm:             bool     # advisory: local VLM available for OCR etc.
    embedding_model:        str = "nomic-embed-text"


_POLICIES: Dict[ProfileTier, ExecutionPolicy] = {
    ProfileTier.TINY: ExecutionPolicy(
        tier=ProfileTier.TINY,
        max_parallel_llm=1, max_concurrent_models=1, max_subtasks=3,
        planner_model_size=3, coder_model_size=3, reviewer_model_size=3,
        llm_max_tokens=1024, context_token_budget=4096,
        allow_parallel_branches=False, enable_vlm=False,
    ),
    # LOW == previous hardcoded 16GB-M1 behavior, exactly:
    ProfileTier.LOW: ExecutionPolicy(
        tier=ProfileTier.LOW,
        max_parallel_llm=1, max_concurrent_models=1, max_subtasks=4,
        planner_model_size=8, coder_model_size=7, reviewer_model_size=7,
        llm_max_tokens=2048, context_token_budget=6144,
        allow_parallel_branches=False, enable_vlm=False,
    ),
    ProfileTier.MID: ExecutionPolicy(
        tier=ProfileTier.MID,
        max_parallel_llm=2, max_concurrent_models=2, max_subtasks=6,
        planner_model_size=8, coder_model_size=14, reviewer_model_size=7,
        llm_max_tokens=3072, context_token_budget=8192,
        allow_parallel_branches=True, enable_vlm=False,
    ),
    ProfileTier.HIGH: ExecutionPolicy(
        tier=ProfileTier.HIGH,
        max_parallel_llm=3, max_concurrent_models=2, max_subtasks=8,
        planner_model_size=14, coder_model_size=14, reviewer_model_size=8,
        llm_max_tokens=4096, context_token_budget=16384,
        allow_parallel_branches=True, enable_vlm=True,
    ),
}


def policy_for(tier: ProfileTier) -> ExecutionPolicy:
    policy = _POLICIES.get(tier)
    if policy is None:
        raise ValueError(f"No execution policy defined for tier {tier!r}")
    return policy


# ══════════════════════════════════════════════════════════════
# Active policy (cached, override-aware)
# ══════════════════════════════════════════════════════════════

_policy_lock  = threading.Lock()
_cached_policy: Optional[ExecutionPolicy] = None


def get_active_policy(refresh: bool = False) -> ExecutionPolicy:
    """
    The policy for THIS machine: probe once (cached), apply any
    override. Cheap after the first call — safe inside hot paths.
    """
    global _cached_policy
    with _policy_lock:
        if refresh or _cached_policy is None:
            system = get_system_profile(refresh=refresh)
            tier   = derive_profile(system)
            _cached_policy = policy_for(tier)
            _log(f"active policy | tier={tier.value} "
                 f"parallel={_cached_policy.max_parallel_llm} "
                 f"max_subtasks={_cached_policy.max_subtasks}")
        return _cached_policy


def reset_policy_cache() -> None:
    """Test hook: forget the cached policy."""
    global _cached_policy
    with _policy_lock:
        _cached_policy = None


def set_profile_override(tier: str) -> None:
    """
    Persist an explicit tier override (used by `--profile`).
    Sets FMA_PROFILE so CLI flag and env var share one code path.
    """
    value = (tier or "").strip().lower()
    if value not in _TIER_BY_NAME:
        raise ValueError(
            f"Invalid profile '{tier}'. "
            f"Expected one of: {', '.join(t.value for t in ProfileTier)}."
        )
    os.environ[_ENV_VAR] = value
    reset_policy_cache()
    _log(f"profile override set → {value}")


# ══════════════════════════════════════════════════════════════
# Model selection (never downloads anything)
# ══════════════════════════════════════════════════════════════

_SIZE_RE = re.compile(r"(\d+(?:\.\d+)?)\s*b\b", re.IGNORECASE)


def parse_model_size(name: str) -> Optional[float]:
    """
    Parameter size in billions, parsed from the model tag:
    "qwen3:8b" → 8.0, "llama3.2:3b" → 3.0, "qwen2.5-coder:14b" → 14.0,
    "nomic-embed-text" → None (not size-addressable).
    """
    match = _SIZE_RE.search(name or "")
    return float(match.group(1)) if match else None


@dataclass(frozen=True)
class ModelChoice:
    model:      Optional[str]   # None when nothing suitable is installed
    suggestion: Optional[str]   # what the user could pull (advisory only)
    reason:     str


def select_model(
    installed:      Sequence[str],
    preferred_size: float,
    role:           str = "coder",
) -> ModelChoice:
    """
    Pick the best INSTALLED model near the preferred size.

    Preference: the candidate closest to preferred_size by distance
    (ties break to the smaller model — RAM friendlier). A slightly
    larger model beats a much smaller one (qwen3:8b is the right
    stand-in for a missing 7B, not a 3B). Nothing is ever downloaded:
    when nothing size-addressable is installed → None + a pull
    suggestion. Models without a parsable size (embedders) are skipped.
    """
    sized: List[Tuple[float, str]] = []
    for name in installed or []:
        size = parse_model_size(name)
        if size is not None:
            sized.append((size, name))

    if not sized:
        return ModelChoice(
            model=None,
            suggestion=(
                f"for '{role}', pull a ~{preferred_size:g}B model "
                f"(e.g. qwen3:{preferred_size:g}b) with: ollama pull qwen3:{preferred_size:g}b"
            ),
            reason=f"no size-addressable model installed for role '{role}'",
        )

    size, name = min(sized, key=lambda sn: (abs(sn[0] - preferred_size), sn[0]))
    if size <= preferred_size:
        return ModelChoice(
            model=name,
            suggestion=None,
            reason=(f"closest installed to {preferred_size:g}B "
                    f"for '{role}' ({name}, {size:g}B)"),
        )
    return ModelChoice(
        model=name,
        suggestion=(f"for better '{role}' fit, pull a ~{preferred_size:g}B model "
                    f"(e.g. qwen3:{preferred_size:g}b)"),
        reason=(f"closest installed to {preferred_size:g}B "
                f"for '{role}' ({name}, {size:g}B)"),
    )


def resolve_session_model(
    configured:     str,
    installed:       Sequence[str],
    preferred_size:  float,
) -> Tuple[str, Optional[str]]:
    """
    Decide which model a dept session should use.

    Rules (explicit user config always wins over automation):
      1. configured model is installed        → keep it
      2. no server / no models detected        → keep configured
         (the server may be remote or appear later)
      3. configured not installed, others are  → best installed
         near the preferred size, with a logged note
    """
    configured   = (configured or "").strip()
    installed_list = [m.strip() for m in (installed or []) if m and m.strip()]

    if not configured:
        if installed_list:
            choice = select_model(installed_list, preferred_size, role="session")
            if choice.model:
                return choice.model, f"no model configured — selected {choice.model}"
        return "qwen3:8b", None

    if not installed_list:
        return configured, "no local models detected — keeping configured model"

    if configured in installed_list:
        return configured, None

    choice = select_model(installed_list, preferred_size, role="session")
    if choice.model and choice.model != configured:
        return choice.model, (
            f"{configured} is not installed — switched to {choice.model} "
            f"({choice.reason})"
        )
    return configured, None


# ══════════════════════════════════════════════════════════════
# Doctor report (python main.py --doctor)
# ══════════════════════════════════════════════════════════════

def render_doctor_report() -> str:
    """Plain-text doctor report (rich version in print_doctor_report)."""
    system = get_system_profile(refresh=True)
    policy = get_active_policy(refresh=True)
    lines: List[str] = []
    lines.append("SYSTEM")
    lines.append(f"  OS / arch      : {system.os_name} {system.arch} ({system.os_version[:40]})")
    lines.append(f"  CPU cores      : {system.cpu_count}")
    lines.append(f"  RAM total/avail: {system.total_ram_gb} GB / {system.available_ram_gb} GB")
    lines.append(f"  GPU backend    : {system.gpu_backend}")
    lines.append("")
    lines.append("INFERENCE SERVERS")
    for server in system.servers:
        state = "reachable" if server.reachable else "NOT REACHABLE"
        lines.append(f"  {server.name:9s} ({state}) {server.base_url}")
        if server.reachable:
            models = ", ".join(server.models[:12]) or "(no models)"
            lines.append(f"             models: {models}")
    lines.append("")
    override = os.getenv(_ENV_VAR, "").strip().lower()
    source = f" (override: {_ENV_VAR}={override})" if override else " (auto-detected from RAM)"
    lines.append(f"CAPABILITY TIER: {policy.tier.value.upper()}{source}")
    lines.append(f"  parallel LLM slots       : {policy.max_parallel_llm}")
    lines.append(f"  concurrent models        : {policy.max_concurrent_models}")
    lines.append(f"  max subtasks / request   : {policy.max_subtasks}")
    lines.append(f"  model sizes (plan/code/rev): {policy.planner_model_size:g}B / "
                 f"{policy.coder_model_size:g}B / {policy.reviewer_model_size:g}B")
    lines.append(f"  max output tokens        : {policy.llm_max_tokens}")
    lines.append(f"  context budget           : {policy.context_token_budget}")
    lines.append(f"  local VLM enabled        : {policy.enable_vlm}")
    lines.append("")
    lines.append("MODEL RECOMMENDATIONS (best installed — nothing is downloaded)")
    installed = system.installed_models
    for role, size in (("planner", policy.planner_model_size),
                       ("coder",   policy.coder_model_size),
                       ("reviewer", policy.reviewer_model_size)):
        if not installed:
            lines.append(f"  {role:9s}: no local models — start Ollama, then re-run --doctor")
            break
        choice = select_model(installed, size, role=role)
        if choice.model:
            extra = f" ({choice.suggestion})" if choice.suggestion else ""
            lines.append(f"  {role:9s}: {choice.model}{extra}")
        else:
            lines.append(f"  {role:9s}: {choice.suggestion}")
    return "\n".join(lines)


def print_doctor_report() -> None:
    """Pretty-print the doctor report (rich if available)."""
    text = render_doctor_report()
    try:
        from rich.console import Console
        from rich.panel   import Panel
        Console().print(Panel(text, title="System Doctor", border_style="cyan"))
    except ImportError:
        print(text)
