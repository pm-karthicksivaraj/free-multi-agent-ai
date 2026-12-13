# ============================================================
# core/system_profiler.py — v1
#
# Adaptive core, part 1 of 2: hardware + inference server probe.
#
# One-time (cached) detection of the machine the multi-agent
# system is running on, so that orchestration no longer assumes
# a 16GB M1 laptop. Everything downstream (parallel LLM slots,
# model size tiers, subtask caps, token budgets) derives from
# the SystemProfile produced here — see core/capability_profile.py.
#
# Design rules:
#   - Pure stdlib + optional psutil. No new dependencies.
#   - NEVER raises: every probe degrades to a safe default.
#   - Probe once per process, cache behind a lock (HTTP probes
#     cost up to ~2s each when servers are absent).
#   - Override endpoints via OLLAMA_BASE_URL / LM_STUDIO_BASE_URL
#     (same names used by llm/ and .env.example).
# ============================================================
from __future__ import annotations

import json
import os
import platform
import subprocess
import threading
import time
import urllib.error
import urllib.request
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple

try:
    import psutil
    _PSUTIL = True
except ImportError:
    _PSUTIL = False

DEFAULT_OLLAMA_URL   = "http://localhost:11434"
DEFAULT_LMSTUDIO_URL = "http://localhost:1234"
PROBE_TIMEOUT_SEC    = 2.0
_GPU_SMI_TIMEOUT_SEC = 2.0


def _log(msg: str) -> None:
    try:
        from core.utils import log_to_file
        log_to_file(f"[system_profiler] {msg}")
    except Exception:
        pass


# ══════════════════════════════════════════════════════════════
# Data structures
# ══════════════════════════════════════════════════════════════

@dataclass(frozen=True)
class InferenceServer:
    """A local model server (Ollama / LM Studio) and its models."""
    name:      str                 # "ollama" | "lmstudio"
    base_url:  str
    reachable: bool
    models:    Tuple[str, ...] = ()


@dataclass(frozen=True)
class SystemProfile:
    """
    Immutable snapshot of the host machine.

    Tier derivation uses total RAM as the primary axis (Apple
    Silicon shares RAM between CPU/GPU, so unified memory is the
    honest resource signal). gpu_backend is recorded for the
    doctor report; edge cases can be forced with --profile.
    """
    os_name:          str
    os_version:       str
    arch:             str          # "arm64", "x86_64", ...
    machine:          str
    cpu_count:        int
    total_ram_gb:     float
    available_ram_gb: float
    gpu_backend:      str          # "metal" | "cuda" | "none"
    servers:          Tuple[InferenceServer, ...] = ()
    probed_at:        float        = 0.0

    @property
    def installed_models(self) -> Tuple[str, ...]:
        """Models from the first reachable server (Ollama preferred)."""
        for server in self.servers:
            if server.reachable and server.models:
                return server.models
        return ()


# ══════════════════════════════════════════════════════════════
# Individual probes (each degrades safely)
# ══════════════════════════════════════════════════════════════

def _total_ram_gb() -> float:
    if _PSUTIL:
        try:
            return psutil.virtual_memory().total / (1024 ** 3)
        except Exception as e:
            _log(f"psutil RAM probe failed ({e}) — trying sysconf")
    try:
        page_size  = os.sysconf("SC_PAGE_SIZE")
        page_count = os.sysconf("SC_PHYS_PAGES")
        return (page_size * page_count) / (1024 ** 3)
    except (ValueError, OSError, AttributeError):
        return 0.0   # unknown → capability_profile falls back to LOW tier


def _available_ram_gb() -> float:
    if _PSUTIL:
        try:
            return psutil.virtual_memory().available / (1024 ** 3)
        except Exception:
            return 0.0
    try:
        page_size  = os.sysconf("SC_PAGE_SIZE")
        page_count = os.sysconf("SC_AVAIL_PAGES")
        return (page_size * page_count) / (1024 ** 3)
    except (ValueError, OSError, AttributeError):
        return 0.0


def _detect_gpu_backend() -> str:
    system = platform.system().lower()
    if system == "darwin" and platform.machine() == "arm64":
        return "metal"          # Apple Silicon unified memory
    try:
        result = subprocess.run(
            ["nvidia-smi", "--query-gpu=name", "--format=csv,noheader"],
            capture_output=True,
            timeout=_GPU_SMI_TIMEOUT_SEC,
        )
        if result.returncode == 0 and result.stdout.strip():
            return "cuda"
    except (OSError, subprocess.TimeoutExpired):
        pass
    return "none"


def _fetch_json(url: str, timeout: float) -> Optional[dict]:
    """GET a JSON document; None on any transport/parse failure."""
    try:
        request = urllib.request.Request(
            url, headers={"User-Agent": "free-multi-agent-ai/system-profiler"}
        )
        with urllib.request.urlopen(request, timeout=timeout) as response:
            return json.loads(response.read().decode("utf-8", errors="replace"))
    except (urllib.error.URLError, TimeoutError, OSError, ValueError):
        return None


def _probe_ollama(base_url: str, timeout: float) -> InferenceServer:
    data = _fetch_json(f"{base_url.rstrip('/')}/api/tags", timeout)
    if not data or not isinstance(data.get("models"), list):
        return InferenceServer("ollama", base_url, False)
    names: List[str] = []
    for entry in data["models"]:
        if isinstance(entry, dict):
            name = str(entry.get("name") or entry.get("model") or "").strip()
            if name:
                names.append(name)
    return InferenceServer("ollama", base_url, True, tuple(names))


def _probe_lmstudio(base_url: str, timeout: float) -> InferenceServer:
    data = _fetch_json(f"{base_url.rstrip('/')}/v1/models", timeout)
    if not data or not isinstance(data.get("data"), list):
        return InferenceServer("lmstudio", base_url, False)
    ids: List[str] = []
    for entry in data["data"]:
        if isinstance(entry, dict):
            model_id = str(entry.get("id") or "").strip()
            if model_id:
                ids.append(model_id)
    return InferenceServer("lmstudio", base_url, True, tuple(ids))


# ══════════════════════════════════════════════════════════════
# Full probe + process-wide cache
# ══════════════════════════════════════════════════════════════

def probe_system(
    ollama_url:   Optional[str] = None,
    lmstudio_url: Optional[str] = None,
    timeout:      float        = PROBE_TIMEOUT_SEC,
) -> SystemProfile:
    """
    Detect OS, CPU, RAM, GPU class and local inference servers.

    Never raises. Safe to call anywhere; prefer get_system_profile()
    which caches the result for the process lifetime.
    """
    ollama_url   = ollama_url   or os.getenv("OLLAMA_BASE_URL",   DEFAULT_OLLAMA_URL)
    lmstudio_url = lmstudio_url or os.getenv("LM_STUDIO_BASE_URL", DEFAULT_LMSTUDIO_URL)

    profile = SystemProfile(
        os_name          = platform.system() or "unknown",
        os_version       = platform.version() or "unknown",
        arch             = platform.machine() or "unknown",
        machine          = platform.node() or "unknown",
        cpu_count        = os.cpu_count() or 1,
        total_ram_gb     = round(_total_ram_gb(), 2),
        available_ram_gb = round(_available_ram_gb(), 2),
        gpu_backend      = _detect_gpu_backend(),
        servers          = (
            _probe_ollama(ollama_url, timeout),
            _probe_lmstudio(lmstudio_url, timeout),
        ),
        probed_at        = time.time(),
    )
    _log(
        f"probe_system | os={profile.os_name} arch={profile.arch} "
        f"cpu={profile.cpu_count} ram={profile.total_ram_gb}GB "
        f"gpu={profile.gpu_backend} "
        f"servers={[s.name for s in profile.servers if s.reachable]}"
    )
    return profile


_cached_system: Optional[SystemProfile] = None
_system_lock = threading.Lock()


def get_system_profile(refresh: bool = False) -> SystemProfile:
    """Cached probe — one HTTP sweep per process unless refresh=True."""
    global _cached_system
    with _system_lock:
        if _cached_system is None or refresh:
            _cached_system = probe_system()
        return _cached_system


def reset_system_cache() -> None:
    """Test hook: forget the cached probe."""
    global _cached_system
    with _system_lock:
        _cached_system = None
