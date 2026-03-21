# ============================================================
# llm/manager.py — Model Manager v2.2
#
# Changes from v2.1:
# - Track last-selected model/backend globals:
#     _CURRENT_MODEL_NAME, _CURRENT_BACKEND_NAME
# - Expose getters: current_model_name(), current_backend_name()
# - switch_for_agent() now:
#     * returns selected target model as before
#     * records model/backend into globals
#     * optionally annotates a provided state dict with
#       current_model_name / current_backend_name for UI/logging
# ============================================================
from __future__ import annotations


import time
import urllib.error
import urllib.request
from typing import Optional


from rich.console import Console
from rich.panel import Panel
from rich.text import Text


# Forward to core preference (your existing wrapper)
from core.model_preference import get_model_profile as _mp_get_model_profile


console = Console()


LMSTUDIO_BASE = "http://localhost:1234"
LMSTUDIO_TOKEN = "lm-studio"
TOTAL_RAM_GB = 16.0


# Track last-selected model/backend for UI/debug (NEW v2.2)
_CURRENT_MODEL_NAME: str | None = None
_CURRENT_BACKEND_NAME: str | None = None


def current_model_name() -> str | None:
    """Return last model name selected by switch_for_agent(), if any."""
    return _CURRENT_MODEL_NAME


def current_backend_name() -> str | None:
    """Return last backend selected by switch_for_agent(), if any."""
    return _CURRENT_BACKEND_NAME


# ── Ollama-backed model IDs ───────────────────────────────────
OLLAMA_MODELS = {
    "phi4-mini:latest",
    "mistral:7b",
    "qwen2.5-coder:7b",
}


# ── Model profiles ────────────────────────────────────────────
# "name" must exactly match `lms ls` or `ollama list` output
MODEL_PROFILES = {
    # Core coding / planning stack (LM Studio)
    "coder": {
        "name": "qwen3.5-coder-14b-instruct",   # TODO: replace with your exact ID
        "ram_gb": 9.0,
        "ctx": 32768,
        "backend": "lmstudio",
    },
    "heavy_coder": {
        "name": "qwen3.5-coder-14b-instruct",   # same as coder or a heavier one
        "ram_gb": 9.0,
        "ctx": 32768,
        "backend": "lmstudio",
    },
    "debug": {
        "name": "deepseek-coder-6.7b-instruct", # or new debug model
        "ram_gb": 4.0,
        "ctx": 16384,
        "backend": "lmstudio",
    },
    "tester": {
        "name": "qwen3.5-7b-instruct",          # small but precise for tests
        "ram_gb": 4.7,
        "ctx": 16384,
        "backend": "lmstudio",
    },
    "review": {
        "name": "qwen3.5-9b",                   # strong reasoning reviewer
        "ram_gb": 6.6,
        "ctx": 8192,
        "backend": "lmstudio",
    },
    "review_pro": {
        "name": "qwen3.5-9b",                   # same or a stricter variant
        "ram_gb": 6.6,
        "ctx": 8192,
        "backend": "lmstudio",
    },
    "security": {
        "name": "deepseek-r1-8b-security",      # whatever you use for sec review
        "ram_gb": 6.0,
        "ctx": 8192,
        "backend": "lmstudio",
    },
    "planner": {
        "name": "qwen3.5-9b",                   # good for planning/architecture
        "ram_gb": 6.6,
        "ctx": 8192,
        "backend": "lmstudio",
    },
    "planner_pro": {
        "name": "qwen3.5-9b",
        "ram_gb": 6.6,
        "ctx": 8192,
        "backend": "lmstudio",
    },
    "architect": {
        "name": "qwen3.5-9b",                   # or a dedicated arch model
        "ram_gb": 6.6,
        "ctx": 8192,
        "backend": "lmstudio",
    },
    "autogen": {
        "name": "qwen3.5-9b",
        "ram_gb": 6.6,
        "ctx": 8192,
        "backend": "lmstudio",
    },
    "researcher": {
        "name": "gemma-2-9b-instruct",          # if you still use Gemma 2
        "ram_gb": 5.8,
        "ctx": 8192,
        "backend": "lmstudio",
    },
    "product": {
        "name": "qwen3.5-4b-thinking",          # small thinking model
        "ram_gb": 2.3,
        "ctx": 4096,
        "backend": "lmstudio",
    },
    "intake": {
        "name": "qwen3.5-4b-thinking",          # same as product/intake
        "ram_gb": 2.3,
        "ctx": 4096,
        "backend": "lmstudio",
    },

    # Ollama agents (content / docs / marketing)
    "doc": {
        "name": "phi4:latest",                  # your current phi-4 model ID
        "ram_gb": 2.5,
        "ctx": 8192,
        "backend": "ollama",
    },
    "marketing": {
        "name": "mistral-small-3:7b",           # whatever you have in Ollama
        "ram_gb": 4.4,
        "ctx": 4096,
        "backend": "ollama",
    },

    # Generic fallback
    "general": {
        "name": "qwen3.5-7b-instruct",          # safe default
        "ram_gb": 4.7,
        "ctx": 8192,
        "backend": "lmstudio",
    },
}



# ── Role aliases ─────────────────────────────────────────────
ROLE_ALIASES = {
    # debug family
    "debugger": "debug",
    "fixer": "debug",
    # doc family
    "writer": "doc",
    "documenter": "doc",
    "docs": "doc",
    # review family
    "architect_pro": "architect",
    "code_reviewer": "review",
    "validator": "review_pro",
    # coder family
    "implementer": "coder",
    "senior_mobile": "coder",
    "senior_frontend": "coder",
    "senior_backend": "coder",
    # planner family
    "senior_ux": "planner",
    "senior_ui": "planner",
    # researcher family
    "analyst": "researcher",
    # ── bandit arm aliases ──
    "heavycoder": "heavy_coder",
    "plannerpro": "planner_pro",
    "reviewpro": "review_pro",
    # ── intake / product aliases (NEW) ──
    "intake": "intake",
    "business_analyst": "intake",
    "product_owner": "product",
    # ── persona roles → model profile key ──────────────────────
    "senior_mobile": "coder",
    "senior_frontend": "coder",
    "senior_backend": "coder",
    "senior_fullstack": "coder",
    "senior_data_engineer": "coder",
    "senior_data_scientist": "researcher",
}


# ══════════════════════════════════════════════════════════════
# HELPERS
# ══════════════════════════════════════════════════════════════
def normalize_agent_name(agent_name: str) -> str:
    if not agent_name:
        return "general"
    return ROLE_ALIASES.get(agent_name.lower().strip(), agent_name.lower().strip())


def get_model_profile(role: str, request: str = "", category: str = "") -> dict:
    """
    Resolve model profile with fallback.
    - First try core.model_preference
    - Then fall back to local MODEL_PROFILES
    """
    key = normalize_agent_name(role or "general")

    # Try core preference first
    try:
        profile = _mp_get_model_profile(key, request, category)
        if profile:
            return profile
    except Exception as e:
        console.print(f"  ⚠️ core.model_preference failed for '{key}': {e}")

    # Local fallback
    return MODEL_PROFILES.get(key, MODEL_PROFILES["general"])


def get_best_model_for_mode(mode: str, domain: Optional[str] = None) -> str:
    mode = (mode or "new").strip().lower()
    domain = (domain or "").strip().lower()

    content_overrides = {
        "writing": "doc",
        "docs": "doc",
        "documentation": "doc",
        "marketing": "marketing",
        "copy": "marketing",
        "strategy": "architect",
    }
    if domain in content_overrides:
        return content_overrides[domain]

    mode_map = {
        "1": "coder",
        "new": "coder",
        "2": "debug",
        "fix": "debug",
        "3": "coder",
        "feature": "coder",
        "4": "debug",
        "debug": "debug",
    }
    return mode_map.get(mode, "general")


def resolve_profile_key(role: str, **_) -> str:
    return normalize_agent_name(role or "general")


# ══════════════════════════════════════════════════════════════
# SWITCH — uses ModelSwapManager for LM Studio, skips for Ollama
# ══════════════════════════════════════════════════════════════
def switch_for_agent(
    agent_name: str,
    model: str = "",
    state: dict | None = None,
    **_,
) -> Optional[str]:
    """
    Switch to correct model for agent role.
    - LM Studio agents → ModelSwapManager.ensure_loaded()
    - Ollama agents → no-op
    - NEW v2.2:
        * Records selected model/backend into globals so UI can show them.
        * If `state` is provided (BuildState-like dict), annotates:
              state["current_model_name"]
              state["current_backend_name"]
    """
    global _CURRENT_MODEL_NAME, _CURRENT_BACKEND_NAME

    profile = get_model_profile(agent_name)
    target = model or profile.get("name", "")
    backend = profile.get("backend", "lmstudio")

    if not target:
        console.print(f"  ⚠️ No model target for '{agent_name}'")
        return None

    # record for UI/debug
    _CURRENT_MODEL_NAME = target
    _CURRENT_BACKEND_NAME = backend

    if state is not None:
        try:
            state["current_model_name"] = target
            state["current_backend_name"] = backend
        except TypeError:
            # if state is immutable mapping, ignore
            pass

    # ── Ollama — skip, Ollama auto-loads ──────────────────────
    if backend == "ollama" or target in OLLAMA_MODELS:
        console.print(
            f" ⏭️ [dim]Ollama model — no swap needed:[/dim] [cyan]{target}[/cyan]"
        )
        return target

    # ── LM Studio — use ModelSwapManager ──────────────────────
    try:
        from engines.model_swap_manager import model_swap_manager

        model_swap_manager.ensure_loaded(target)
        console.print(
            f" 🔄 Switched to [cyan]{target}[/cyan] "
            f"for role [yellow]{agent_name}[/yellow]"
        )
        return target
    except Exception as e:
        console.print(f" ⚠️ [yellow]switch_for_agent failed (non-fatal): {e}[/yellow]")
        return None


# ══════════════════════════════════════════════════════════════
# UTILITY
# ══════════════════════════════════════════════════════════════
def unload_all_models() -> None:
    """Eject all LM Studio models to free RAM."""
    try:
        from engines.model_swap_manager import model_swap_manager

        model_swap_manager.force_eject_all()
        console.print(" 🗑️ All LM Studio models unloaded")
    except Exception:
        pass


def print_ram_status() -> None:
    """Print current RAM usage via psutil."""
    try:
        import psutil

        vm = psutil.virtual_memory()
        used_gb = vm.used / (1024 ** 3)
        total_gb = vm.total / (1024 ** 3)
        pct = vm.percent
        colour = "green" if pct < 70 else ("yellow" if pct < 85 else "red")
        console.print(
            Panel(
                Text.assemble(
                    ("RAM: ", "dim"),
                    (f"{used_gb:.1f}", f"bold {colour}"),
                    (f" / {total_gb:.1f} GB ", "dim"),
                    (f"({pct:.0f}% used)", colour),
                ),
                title="💾 Memory",
                border_style=colour,
                padding=(0, 2),
            )
        )
    except ImportError:
        console.print(" 💾 RAM status: psutil not available")


__all__ = [
    "MODEL_PROFILES",
    "ROLE_ALIASES",
    "OLLAMA_MODELS",
    "normalize_agent_name",
    "get_model_profile",
    "get_best_model_for_mode",
    "resolve_profile_key",
    "switch_for_agent",
    "unload_all_models",
    "print_ram_status",
    "current_model_name",
    "current_backend_name",
]
