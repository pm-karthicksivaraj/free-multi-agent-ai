# ============================================================
# core/model_manager.py — RAM-safe LM Studio model lifecycle
#
# Ensures only one LM Studio model is hot at a time.
# Uses LM Studio REST API v0:
#   GET  /api/v0/models            → list loaded models
#   POST /api/v0/models/load       → load a model
#   POST /api/v0/models/unload     → unload a model
# Ollama models are lazy-loaded and do not participate in RAM groups.
# ============================================================
from __future__ import annotations

import logging
import time
from collections import defaultdict
from threading import Lock
from typing import Optional

import requests

from core.config import (
    LM_STUDIO_BASE_URL,
    LM_STUDIO_API_KEY,
    MODEL_PROFILES,
    LM_STUDIO_RAM_GROUPS,
    HTTP_CONNECT_TIMEOUT,
    HTTP_READ_TIMEOUT,
    ConfigError,
)

log = logging.getLogger(__name__)

# Module-level state — tracks what is currently loaded in LM Studio
_active_lmstudio_path: Optional[str] = None

# ── Low-level LM Studio API calls ─────────────────────────────


def _headers() -> dict:
    return {
        "Authorization": f"Bearer {LM_STUDIO_API_KEY}",
        "Content-Type": "application/json",
    }


def _loaded_model_paths() -> list[str]:
    """Return list of model paths currently loaded in LM Studio."""
    try:
        r = requests.get(
            f"{LM_STUDIO_BASE_URL}/api/v0/models",
            headers=_headers(),
            timeout=HTTP_CONNECT_TIMEOUT,
        )
        r.raise_for_status()
        return [m.get("path", m.get("id", "")) for m in r.json().get("data", [])]
    except Exception as exc:
        log.warning("LM Studio /api/v0/models unreachable: %s", exc)
        return []


def _load_model(path: str) -> bool:
    """Ask LM Studio to load a model by path. Returns True on success."""
    try:
        r = requests.post(
            f"{LM_STUDIO_BASE_URL}/api/v0/models/load",
            headers=_headers(),
            json={"identifier": path},
            timeout=HTTP_READ_TIMEOUT,
        )
        if r.status_code in (200, 201):
            log.info("✅ Loaded model: %s", path)
            return True
        log.warning("⚠️  Load returned %s: %s", r.status_code, r.text[:200])
        return False
    except Exception as exc:
        log.error("❌ Failed to load model %s: %s", path, exc)
        return False


def _unload_model(path: str) -> bool:
    """Ask LM Studio to unload a model by path. Returns True on success."""
    try:
        r = requests.post(
            f"{LM_STUDIO_BASE_URL}/api/v0/models/unload",
            headers=_headers(),
            json={"identifier": path},
            timeout=HTTP_CONNECT_TIMEOUT,
        )
        if r.status_code in (200, 204):
            log.info("🗑️  Unloaded model: %s", path)
            return True
        log.warning("⚠️  Unload returned %s: %s", r.status_code, r.text[:200])
        return False
    except Exception as exc:
        log.error("❌ Failed to unload model %s: %s", path, exc)
        return False


# ── RAM group helpers ─────────────────────────────────────────


def _group_of(profile_key: str) -> Optional[frozenset]:
    """Return the RAM group that owns this profile key, or None."""
    for group in LM_STUDIO_RAM_GROUPS:
        if profile_key in group:
            return group
    return None


def _conflicting_profiles(target_key: str) -> list[str]:
    """Return profile keys that are in a DIFFERENT LM Studio RAM group."""
    target_group = _group_of(target_key)
    if target_group is None:
        return []
    conflicts: list[str] = []
    for group in LM_STUDIO_RAM_GROUPS:
        if group is not target_group:
            conflicts.extend(group)
    return conflicts


# ── Event logger hook (optional) ─────────────────────────────

try:
    from core.event_logger import emit_model_switch

    _EVENTS_OK = True
except ImportError:
    _EVENTS_OK = False

    def emit_model_switch(**kw):
        pass  # noqa


# ── Public API ────────────────────────────────────────────────


def eject_conflicting_models(target_profile_key: str) -> None:
    """
    Unload any LM Studio model that belongs to a different RAM group
    than the target profile. Safe to call before every agent invocation.
    """
    global _active_lmstudio_path

    target_profile = MODEL_PROFILES.get(target_profile_key)
    if not target_profile:
        raise ConfigError(f"Unknown profile: {target_profile_key}")

    if target_profile.get("backend") != "lmstudio":
        return  # Ollama profiles do not participate in LM Studio RAM groups

    conflict_keys = _conflicting_profiles(target_profile_key)
    conflict_paths = {
        MODEL_PROFILES[k]["path"]
        for k in conflict_keys
        if k in MODEL_PROFILES
    }

    loaded = _loaded_model_paths()
    for path in loaded:
        if path in conflict_paths:
            log.info("⚡ Ejecting conflicting model: %s", path)
            _unload_model(path)
            if _active_lmstudio_path == path:
                _active_lmstudio_path = None
            time.sleep(1.0)  # give LM Studio time to release RAM


def ensure_model_loaded(profile_key: str, *, retry: int = 2) -> bool:
    """
    Ensure the model for profile_key is loaded in its backend.
    For LM Studio: ejects conflicting RAM group first, then loads.
    For Ollama: no-op (Ollama lazy-loads on first call).
    Returns True if ready, False if load failed.
    """
    global _active_lmstudio_path

    profile = MODEL_PROFILES.get(profile_key)
    if not profile:
        raise ConfigError(f"Unknown profile: {profile_key}")

    backend = profile["backend"]
    path = profile["path"]

    # Ollama models: nothing to do, they load on first request.
    if backend == "ollama":
        log.debug("Ollama model %s — lazy-loaded on first call.", path)
        return True

    # LM Studio path
    if _active_lmstudio_path == path:
        log.debug("Model already active: %s", path)
        return True

    eject_conflicting_models(profile_key)

    loaded = _loaded_model_paths()
    if path in loaded:
        # Model is already loaded in LM Studio but not tracked here.
        # Emit switch only if we're changing from a different model.
        if _EVENTS_OK and _active_lmstudio_path and _active_lmstudio_path != path:
            emit_model_switch(
                from_model=_active_lmstudio_path,
                to_model=path,
                reason="ram_group_switch",
            )
        _active_lmstudio_path = path
        return True

    for attempt in range(1, retry + 1):
        log.info("🔄 Loading model (attempt %d/%d): %s", attempt, retry, path)
        if _load_model(path):
            # Model was freshly loaded — always emit the switch event.
            if _EVENTS_OK:
                emit_model_switch(
                    from_model=_active_lmstudio_path,
                    to_model=path,
                    reason="ram_group_switch",
                )
            _active_lmstudio_path = path
            time.sleep(2.0)  # warm-up pause
            return True
        time.sleep(3.0)

    log.error("❌ Could not load model after %d attempts: %s", retry, path)
    return False


def current_lmstudio_model() -> Optional[str]:
    """Return the path of the currently active LM Studio model."""
    return _active_lmstudio_path


def ram_status() -> dict:
    """
    Return a snapshot of current RAM usage by loaded LM Studio models.
    Uses MODEL_PROFILES[*]['ram_gb'] only for profiles with backend == 'lmstudio'.
    """
    loaded = _loaded_model_paths()
    total = sum(
        MODEL_PROFILES[k]["ram_gb"]
        for k in MODEL_PROFILES
        if MODEL_PROFILES[k].get("backend") == "lmstudio"
        and MODEL_PROFILES[k]["path"] in loaded
    )
    return {
        "loaded_models": loaded,
        "estimated_gb": round(total, 2),
        "active": _active_lmstudio_path,
    }


# ═════════════════════════════════════════════════════════════=
# Workload metrics — per-agent concurrency tracking
# ═════════════════════════════════════════════════════════════=

_workload_lock = Lock()
_tasks_in_progress: dict[str, int] = defaultdict(int)


def acquire_agent_slot(agent_name: str) -> None:
    """Mark one task as in-progress for this agent/role."""
    with _workload_lock:
        _tasks_in_progress[agent_name] += 1
    log.info(
        "📊 [workload] %s → %d task(s) in progress",
        agent_name,
        _tasks_in_progress[agent_name],
    )


def release_agent_slot(agent_name: str) -> None:
    """Mark one task as completed for this agent/role."""
    with _workload_lock:
        _tasks_in_progress[agent_name] = max(
            0, _tasks_in_progress[agent_name] - 1
        )
    log.info(
        "📊 [workload] %s → %d task(s) in progress",
        agent_name,
        _tasks_in_progress[agent_name],
    )


def workload_snapshot() -> dict[str, int]:
    """Return current tasks_in_progress per agent."""
    with _workload_lock:
        return dict(_tasks_in_progress)


def is_overloaded(agent_name: str, max_concurrent: int = 1) -> bool:
    """Return True if this agent is already at or above max_concurrent tasks."""
    return _tasks_in_progress.get(agent_name, 0) >= max_concurrent
