# ============================================================
# engines/strategy_engine/nodes/coder_node.py — v8
#
# FIXES vs v7.3:
#   C6  Prompt truncation limit raised to env-configurable
#       CODER_PROMPT_CHARS (default 16 000). The old hardcoded 5 000
#       caused ALL plan/contract/rules to be silently discarded —
#       that was the direct root cause of the 2/10 output score.
#   C7  Plan + API contract now injected into every coder prompt.
#       Previously build_coder_prompt() only stripped them if found
#       but never inserted them — coder had zero architecture context.
#   C8  switch_for_agent import conflict resolved: module-level import
#       is used; the conflicting re-import inside the function removed.
#   C9  psutil guarded with ImportError fallback so the module loads
#       even when psutil is not installed.
#   C10 build_status added to all result dicts; `succeeded` flag now
#       reads it correctly in Phase 5.
#   L10 Dead plan-stripping code removed from build_coder_prompt().
#   L11 Locale list is now read from state["detected_locales"] (set
#       by planner_node) instead of hardcoding Locale('vi').
#       If the planner did not run, the coder extracts locales from
#       the request itself using the same regex logic.
#   L12 MODEL_PROFILES / AGENT_MODEL_MAP import moved to module level
#       with a guard so it is not re-imported on every call.
#   D6  coder_output stored as full content (no [:12000] truncation)
#       so downstream validators see the complete output.
#   D7  Two-pass Flutter generation: if the current task is an infra
#       task (_infra suffix), only infra files are requested;
#       if it is a feature task (_features suffix), feature files
#       only.  When no split task id is present, falls back to the
#       full single-pass generation.
# ============================================================
from __future__ import annotations

import json
import os
import re
import socket
import sys
import time
import traceback
import urllib.error
import urllib.request
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Tuple, Union

# FIX C9: guard psutil so the module loads even when it is missing
try:
    import psutil
    _PSUTIL_OK = True
except ImportError:
    _PSUTIL_OK = False
    class _FakePsutil:
        class _Mem:
            used  = 0
            total = 16 * 1024 ** 3
        @staticmethod
        def virtual_memory():
            return _FakePsutil._Mem()
    psutil = _FakePsutil()  # type: ignore

from rich.console import Console
from rich.panel   import Panel
from rich.table   import Table
from rich.text    import Text

# ------------------------------------------------------------------
# Project root on sys.path
# ------------------------------------------------------------------
_NODE_DIR     = os.path.dirname(os.path.abspath(__file__))
_PROJECT_ROOT = os.path.abspath(os.path.join(_NODE_DIR, "..", "..", ".."))
if _PROJECT_ROOT not in sys.path:
    sys.path.insert(0, _PROJECT_ROOT)

console = Console()

# ------------------------------------------------------------------
# Safe imports
# ------------------------------------------------------------------
try:
    from meta_orchestrator.state import BuildState, compute_error_hash
except ImportError:
    BuildState = Dict[str, Any]  # type: ignore
    def compute_error_hash(value: str) -> str:
        return str(abs(hash(value)))

try:
    from meta_orchestrator.task_engine import (
        tasks_from_dicts,
        tasks_to_dicts,
        mark_done,
        mark_failed,
    )
    _TASK_ENGINE_OK = True
except ImportError:
    _TASK_ENGINE_OK = False
    tasks_from_dicts = tasks_to_dicts = mark_done = mark_failed = None  # type: ignore

# FIX C8: single authoritative switch_for_agent import — no re-import inside node
try:
    from model_manager import switch_for_agent, resolve_profile_key, get_model_profile
except ImportError:
    def switch_for_agent(*args, **kwargs): return None    # type: ignore
    def resolve_profile_key(role: str, **kwargs) -> str: return role or "coder"  # type: ignore
    def get_model_profile(role: str, **kwargs) -> dict:  # type: ignore
        return {"backend": "lmstudio", "name": "qwen2.5-coder-14b-instruct"}

try:
    from llm.config import get_llm_for_role, get_model_name_for_role, AGENT_MODEL_IDS
except ImportError:
    try:
        from llm_config import get_llm_for_role, get_model_name_for_role
        AGENT_MODEL_IDS = {}
    except ImportError:
        def get_llm_for_role(role: str): return None            # type: ignore
        def get_model_name_for_role(role: str) -> str:          # type: ignore
            return "qwen2.5-coder-14b-instruct"
        AGENT_MODEL_IDS: Dict[str, str] = {}

try:
    from company.registry import get_persona_for_domain
    from company._base    import Persona as _CompanyPersona
    _COMPANY_OK = True
except ImportError:
    _COMPANY_OK = False

try:
    from core.config import get_profile_for_agent
    _CONFIG_OK = True
except ImportError:
    _CONFIG_OK = False

# FIX L12: MODEL_PROFILES imported once at module level
try:
    from core.config import MODEL_PROFILES, AGENT_MODEL_MAP
    _PROFILES_OK = True
except ImportError:
    _PROFILES_OK   = False
    MODEL_PROFILES = {}  # type: ignore
    AGENT_MODEL_MAP: Dict[str, str] = {}

# ------------------------------------------------------------------
# Prompt safety
# ------------------------------------------------------------------
# FIX C6: raise the ceiling and make it env-configurable.
# The old 5 000 was the primary cause of incomplete code generation.
MAX_PROMPT_CHARS = int(os.getenv("CODER_PROMPT_CHARS", "16000"))

def _safe_truncate(text: str, limit: int = MAX_PROMPT_CHARS) -> str:
    if len(text) <= limit:
        return text
    cutoff = max(limit - 200, 0)
    return text[:cutoff] + "\n\n...[PROMPT TRUNCATED — increase CODER_PROMPT_CHARS or reduce request size]..."

# ------------------------------------------------------------------
# Persona dataclass
# ------------------------------------------------------------------
@dataclass
class _FallbackDept:
    value: str = "development"

@dataclass
class Persona:
    role_id:          str       = "senior_fullstack"
    title:            str       = "Senior Full-Stack Developer"
    model_profile:    str       = "coder"
    temperature:      float     = 0.4
    system_prompt:    str       = ""
    department:       Any       = field(default_factory=_FallbackDept)
    seniority:        str       = "senior"
    years_experience: int       = 8
    primary_skills:   List[str] = field(default_factory=list)
    sdlc_phases:      List[str] = field(default_factory=lambda: ["development"])
    collaboration:    List[str] = field(default_factory=list)

try:
    from meta_orchestrator.personas import PERSONAS, get_persona
except ImportError:
    PERSONAS: Dict[str, Persona] = {
        "senior_fullstack":      Persona(),
        "senior_frontend":       Persona(role_id="senior_frontend",      title="Senior Frontend Developer",   model_profile="senior_frontend"),
        "senior_backend":        Persona(role_id="senior_backend",        title="Senior Backend Developer",    model_profile="senior_backend"),
        "senior_mobile":         Persona(role_id="senior_mobile",         title="Senior Mobile Developer",     model_profile="senior_mobile"),
        "senior_data_engineer":  Persona(role_id="senior_data_engineer",  title="Senior Data Engineer",        model_profile="senior_data_engineer"),
        "senior_data_scientist": Persona(role_id="senior_data_scientist", title="Senior Data Scientist",       model_profile="senior_data_scientist"),
    }
    def get_persona(role: str) -> Optional[Persona]:
        return PERSONAS.get(role)

@dataclass
class _FallbackCategory:
    value: str = "general"

@dataclass
class _FallbackDept2:
    value: str = "development"

@dataclass
class _FallbackDetection:
    primary_role:       str                    = "senior_fullstack"
    detected_roles:     List[Tuple[str, float]] = field(default_factory=lambda: [("senior_fullstack", 0.8)])
    suggested_team:     List[str]              = field(default_factory=list)
    category:           Any                    = field(default_factory=_FallbackCategory)
    sdlc_phase:         str                    = "development"
    primary_department: Any                    = field(default_factory=_FallbackDept2)

try:
    from core.role_detector import detect_required_roles, detect_primary_role
except ImportError:
    def detect_required_roles(request: str) -> _FallbackDetection:  # type: ignore
        return _FallbackDetection()
    def detect_primary_role(request: str) -> str:                   # type: ignore
        lowered = (request or "").lower()
        if any(k in lowered for k in ["flutter", "ios", "android", "mobile", "dart"]):
            return "senior_mobile"
        if any(k in lowered for k in ["react", "vue", "frontend", "ui"]):
            return "senior_frontend"
        if any(k in lowered for k in ["fastapi", "django", "backend", "api", "python"]):
            return "senior_backend"
        if any(k in lowered for k in ["ml", "model", "training", "pytorch"]):
            return "senior_data_scientist"
        return "senior_fullstack"

# ------------------------------------------------------------------
# Role system prompts
# ------------------------------------------------------------------
ROLE_SYSTEM_PROMPTS: Dict[str, str] = {
    "senior_frontend":       "You are a Senior Frontend Developer.\nWrite clean, production-ready frontend code.\nPrioritize UX, accessibility, responsive layout, maintainability, and correctness.\nDo not return placeholders, TODOs, stubs, or partial code.",
    "senior_backend":        "You are a Senior Backend Developer.\nWrite clean, production-ready backend code.\nPrioritize reliability, security, validation, and maintainability.\nDo not return placeholders, TODOs, stubs, or partial code.",
    "senior_mobile":         "You are a Senior Mobile Developer.\nWrite clean, production-ready Flutter/Dart code.\nPrioritize responsive layout, null safety, UX, and maintainable state handling.\nDo not return placeholders, TODOs, stubs, or partial code.",
    "senior_fullstack":      "You are a Senior Full-Stack Developer.\nWrite clean, production-ready code.\nPrioritize correctness, maintainability, practical architecture, and good UX.\nDo not return placeholders, TODOs, stubs, or partial code.",
    "senior_data_engineer":  "You are a Senior Data Engineer.\nWrite clean, production-ready data code and pipelines.\nPrioritize robustness, observability, and correctness.\nDo not return placeholders, TODOs, stubs, or partial code.",
    "senior_data_scientist": "You are a Senior ML/AI Engineer.\nWrite clean, production-ready ML and Python code.\nPrioritize correctness, reproducibility, and maintainability.\nDo not return placeholders, TODOs, stubs, or partial code.",
    "default":               "You are an expert software developer.\nWrite clean, production-ready code with no placeholders, TODOs, or partial output.",
}

# ------------------------------------------------------------------
# Domain → Persona map
# ------------------------------------------------------------------
_DOMAIN_PERSONA_MAP: Dict[str, str] = {
    "flutter":          "senior_mobile",
    "mobile":           "senior_mobile",
    "ios":              "senior_mobile",
    "android":          "senior_mobile",
    "web":              "senior_frontend",
    "frontend":         "senior_frontend",
    "react":            "senior_frontend",
    "vue":              "senior_frontend",
    "backend":          "senior_backend",
    "api":              "senior_backend",
    "fastapi":          "senior_backend",
    "django":           "senior_backend",
    "node":             "senior_backend",
    "data_engineering": "senior_data_engineer",
    "data_science":     "senior_data_scientist",
    "ml":               "senior_data_scientist",
    "devops":           "senior_backend",
    "security":         "senior_backend",
    "general":          "senior_fullstack",
}

# ------------------------------------------------------------------
# Task helpers
# ------------------------------------------------------------------
def _get_current_task_summary(state: Dict[str, Any]) -> str:
    if not _TASK_ENGINE_OK or not tasks_from_dicts:
        return ""
    current_id = state.get("current_task_id") or ""
    tasks_data = state.get("tasks") or []
    if not current_id or not tasks_data:
        return ""
    try:
        tasks = tasks_from_dicts(tasks_data)
    except Exception:
        return ""
    for t in tasks:
        if t.id == current_id:
            dept  = t.department or "-"
            role  = getattr(t, "role_required", "") or "-"
            title = t.title or ""
            return f"[{t.id}] {dept}/{role} — {title}"
    return ""


def _get_task_driven_persona_id(state: Dict[str, Any]) -> Optional[str]:
    if not _TASK_ENGINE_OK or not tasks_from_dicts:
        return None
    current_id = state.get("current_task_id") or ""
    tasks_data = state.get("tasks") or []
    if not current_id or not tasks_data:
        return None
    try:
        tasks = tasks_from_dicts(tasks_data)
    except Exception:
        return None
    for t in tasks:
        if t.id == current_id:
            role_required = (getattr(t, "role_required", "") or "").lower()
            if "flutter" in role_required or "mobile" in role_required:
                return "senior_mobile"
            if "frontend" in role_required or "ui" in role_required:
                return "senior_frontend"
            if "backend" in role_required or "api" in role_required:
                return "senior_backend"
            if "data" in role_required or "ml" in role_required:
                return "senior_data_scientist"
            return role_required or None
    return None


def _get_task_required_files(state: Dict[str, Any]) -> Optional[List[str]]:
    """
    FIX D7: If the current task has a required_files list (set by the
    infra/feature splitter in planner_node), return it.  Otherwise None.
    """
    if not _TASK_ENGINE_OK or not tasks_from_dicts:
        return None
    current_id = state.get("current_task_id") or ""
    tasks_data = state.get("tasks") or []
    if not current_id or not tasks_data:
        return None
    try:
        tasks = tasks_from_dicts(tasks_data)
    except Exception:
        return None
    for t in tasks:
        if t.id == current_id:
            meta = getattr(t, "metadata", {}) or {}
            rf   = meta.get("required_files") or getattr(t, "required_files", None)
            if isinstance(rf, list) and rf:
                return rf
    return None

_ALLOWED_NEW_FILE_PATTERNS = re.compile(
    r"^("
    r"lib/features/|"          # feature-first: lib/features/todo/...
    r"lib/screens/|"           # screen-based structure
    r"lib/pages/|"             # page-based structure
    r"lib/widgets/|"           # shared widgets
    r"lib/presentation/|"      # clean-arch presentation layer
    r"lib/ui/|"                # generic UI layer
    r"lib/viewmodels/|"        # MVVM
    r"lib/controllers/|"       # MVC / GetX style
    r"lib/providers/|"         # Provider / Riverpod layer
    r"lib/bloc/|"              # BLoC layer
    r"test/"                   # tests
    r")",
    re.IGNORECASE,
)


def _is_allowed_new_file(rel_path: str) -> bool:
    """
    In EXISTING project mode, only allow new files clearly belonging to
    feature/UI/test layers. Core/infra/config files must already exist.
    """
    rel = rel_path.replace("\\", "/")
    return bool(_ALLOWED_NEW_FILE_PATTERNS.search(rel))


# ------------------------------------------------------------------
# Display helpers
# ------------------------------------------------------------------
def show_agent_start(agent_name, role, task, model, backend, ram_before,
                     current_task_summary: str = ""):
    console.print()
    header_text = Text.assemble(
        ("🤖 AGENT: ", "bold cyan"), (agent_name.upper(), "bold green"),
        ("\n   Role: ",    "dim"), (role,    "yellow"),
        ("\n   Backend: ", "dim"), (backend, "magenta"),
    )
    if current_task_summary:
        header_text.append("\n   Task: ", style="dim")
        header_text.append(current_task_summary, style="white")
    console.print(Panel(header_text, title="[bold blue]▶ Starting Agent Task[/bold blue]",
                        border_style="blue", padding=(1, 2)))
    table = Table(show_header=False, box=None, padding=(0, 2))
    table.add_column("Key",   style="cyan",  width=20)
    table.add_column("Value", style="white")
    table.add_row("📋 Task",       task[:90] + ("..." if len(task) > 90 else ""))
    table.add_row("🎯 Model",      model)
    table.add_row("💾 RAM Before", f"{ram_before:.2f} GB")
    table.add_row("⏰ Started",    time.strftime("%H:%M:%S"))
    console.print(table)
    console.print("  [dim]⏳ Generating response...[/dim]")


def show_agent_end(agent_name, success, duration, ram_before, ram_after,
                   prompt_tokens=0, completion_tokens=0, tps=0, result="", error=""):
    status_icon  = "✅" if success else "❌"
    status_color = "green" if success else "red"
    ram_delta    = (ram_after - ram_before) * 1024
    console.print()
    console.print(Panel(
        Text.assemble(
            (f"{status_icon} ", f"bold {status_color}"),
            ("COMPLETED: ",     f"bold {status_color}"),
            (agent_name.upper(), "bold white"),
            ("\n   Duration: ", "dim"), (f"{duration:.2f}s", "cyan"),
        ),
        title=f"[bold {status_color}]◆ Agent Finished[/bold {status_color}]",
        border_style=status_color, padding=(1, 2),
    ))
    table = Table(show_header=False, box=None, padding=(0, 2))
    table.add_column("Metric", style="cyan",  width=20)
    table.add_column("Value",  style="white")
    table.add_row("⏱ Duration",   f"{duration:.2f} seconds")
    table.add_row("💾 RAM Delta",  f"{ram_delta:+.1f} MB")
    table.add_row("📊 RAM After",  f"{ram_after:.2f} GB")
    if prompt_tokens    > 0: table.add_row("🔤 Input Tokens",  f"{prompt_tokens:,}")
    if completion_tokens > 0: table.add_row("📝 Output Tokens", f"{completion_tokens:,}")
    if tps              > 0: table.add_row("⚡ Tokens/sec",    f"{tps:.1f}")
    if result:               table.add_row("📤 Result",        result[:100])
    if error:                table.add_row("❌ Error",         error[:120])
    console.print(table)

# ------------------------------------------------------------------
# Persona / backend selection
# ------------------------------------------------------------------
def _safe_persona(role_id: str) -> Persona:
    return PERSONAS.get(role_id, PERSONAS.get("senior_fullstack", Persona()))

def select_persona(state: Dict[str, Any]) -> Persona:
    """
    Resolve best Persona for this request.

    Priority:
      1. state["active_persona"]       — explicit override
      2. _DOMAIN_PERSONA_MAP[domain]   — direct dict lookup
      3. get_persona_for_domain(domain) — company.registry
      4. detect_primary_role(request)  — role_detector
      5. project_type / framework      — last resort pattern match
    """
    explicit_persona = state.get("active_persona")
    if explicit_persona:
        return _safe_persona(explicit_persona)

    domain = (state.get("domain") or "").lower()
    if domain and domain in _DOMAIN_PERSONA_MAP:
        return _safe_persona(_DOMAIN_PERSONA_MAP[domain])

    if domain and _COMPANY_OK:
        try:
            return get_persona_for_domain(domain)
        except Exception:
            pass

    request = state.get("request", "")
    try:
        detected_role = detect_primary_role(request)
        if detected_role:
            return _safe_persona(detected_role)
    except Exception:
        pass

    project_type = (state.get("project_type") or "").lower()
    framework    = (state.get("framework")    or "").lower()
    type_mapping = {
        "flutter":      "senior_mobile",
        "react native": "senior_mobile",
        "mobile":       "senior_mobile",
        "react":        "senior_frontend",
        "vue":          "senior_frontend",
        "angular":      "senior_frontend",
        "node":         "senior_backend",
        "python":       "senior_backend",
        "django":       "senior_backend",
        "fastapi":      "senior_backend",
    }
    for key, mapped_role in type_mapping.items():
        if key in project_type or key in framework:
            return _safe_persona(mapped_role)

    return _safe_persona("senior_fullstack")


def choose_backend_and_model(persona: Persona, state: Dict[str, Any]) -> Tuple[str, str]:
    """Resolve (backend_label, model_path) from MODEL_PROFILES."""
    # FIX L12: use module-level MODEL_PROFILES / AGENT_MODEL_MAP
    if not _PROFILES_OK:
        return "Ollama", "qwen2.5-coder:7b"

    bandit_arm  = state.get("selected_coder") or state.get("bandit_arm") or ""
    profile_key = AGENT_MODEL_MAP.get(bandit_arm, bandit_arm) if bandit_arm else ""

    _PERSONA_TO_PROFILE: Dict[str, str] = {
        "senior_mobile":         "coder",
        "senior_frontend":       "coder",
        "senior_backend":        "coder",
        "senior_fullstack":      "coder",
        "senior_data_engineer":  "coder",
        "senior_data_scientist": "coder",
        "coder":                 "coder",
        "heavy_coder":           "heavy_coder",
        "heavycoder":            "heavycoder",
    }

    if not profile_key or profile_key not in MODEL_PROFILES:
        profile_key = _PERSONA_TO_PROFILE.get(
            persona.model_profile,
            AGENT_MODEL_MAP.get(persona.model_profile, "coder"),
        )

    if profile_key not in MODEL_PROFILES:
        profile_key = "coder"

    if profile_key not in MODEL_PROFILES:
        return "Ollama", "qwen2.5-coder:7b"

    profile     = MODEL_PROFILES[profile_key]
    raw_backend = profile.get("backend", "ollama")
    model_path  = profile.get("path", "qwen2.5-coder:7b")

    if raw_backend == "lmstudio":
        return "LM Studio", model_path
    return "Ollama", model_path


# ------------------------------------------------------------------
# Locale helpers (mirrors planner_node logic so coder is self-sufficient)
# ------------------------------------------------------------------
_LANG_NAME_MAP: Dict[str, str] = {
    "english": "en", "vietnamese": "vi", "french": "fr",
    "german": "de", "spanish": "es", "portuguese": "pt",
    "japanese": "ja", "chinese": "zh", "korean": "ko",
    "arabic": "ar", "hindi": "hi", "italian": "it",
    "russian": "ru", "turkish": "tr", "thai": "th",
    "dutch": "nl", "polish": "pl", "swedish": "sv",
    "norwegian": "no", "danish": "da", "finnish": "fi",
    "indonesian": "id", "malay": "ms", "hebrew": "he",
}

def _detect_locales(request: str) -> List[str]:
    """FIX L11: detect all locales from the request text."""
    found: List[str] = []
    for m in re.finditer(r"\b([a-z]{2})(?:-[A-Z]{2})?\b", request, re.IGNORECASE):
        code = m.group(1).lower()
        if code in _LANG_NAME_MAP.values() and code not in found:
            found.append(code)
    for name, code in _LANG_NAME_MAP.items():
        if name in request.lower() and code not in found:
            found.append(code)
    i18n_keywords = ["localiz", "localis", "i18n", "l10n", "arb", "intl",
                     "translation", "language", "multilingual"]
    if any(k in request.lower() for k in i18n_keywords) and "en" not in found:
        found.insert(0, "en")
    return found


# ------------------------------------------------------------------
# Prompt builder — FIX C7: plan + contract injected; FIX L10: dead strip removed
# ------------------------------------------------------------------
def build_coder_prompt(request: str, persona: Persona, state: Dict[str, Any]) -> str:
    project_path   = state.get("output_dir") or state.get("project_path", "")
    framework      = state.get("framework", "")
    language       = state.get("language", "")
    mode           = state.get("mode", "new")
    domain         = state.get("domain", "")
    existing_files = state.get("existing_files", [])
    project_type   = state.get("project_type", "")
    package_name   = state.get("package_name", "")
    checklist      = state.get("checklist") or []

    # NEW: project-mode specific context from planner/session nodes
    scaffold_manifest = state.get("scaffold_manifest")
    project_context   = state.get("project_context")

    # FIX D7: if the current task has a specific required_files list, use it;
    # otherwise fall back to the full list from the planner
    task_files     = _get_task_required_files(state)
    required_files = task_files if task_files is not None else (state.get("required_files") or [])

    # FIX L11: use locales from state (set by planner) or detect from request
    detected_locales: List[str] = (
        state.get("detected_locales")
        or _detect_locales(request)
    )

    existing_files_preview = (
        "\n".join(f"- {p}" for p in existing_files[:30])
        if existing_files else "- (no existing files)"
    )

    persona_context = (
        getattr(persona, "system_prompt", "").strip()
        or f"You are a {persona.title} with {persona.years_experience}+ years of experience."
    )

    checklist_block = (
        "\n".join(f"- {item}" for item in checklist[:30])
        if checklist else "- (derive feature checklist from the request)"
    )

        # Existing vs new wording
    if required_files:
        if mode == "existing":
            files_block = "\n".join(
                f"- {path}  (update or extend this file; preserve unrelated code)"
                for path in required_files[:40]
            )
        else:
            files_block = "\n".join(f"- {path}" for path in required_files[:40])
    else:
        if mode == "existing":
            files_block = "- (analyze existing project files and only touch files that are clearly related to this feature)"
        else:
            files_block = "- (design the minimal correct file structure for this request — no over-engineering)"


    # NEW: project-mode extra context
    project_mode_lines: List[str] = [f"- Mode         : {mode}"]
    if mode == "existing" and project_context:
        project_mode_lines.append(
            f"- Existing project context: {str(project_context)[:4000]}"
        )
    elif mode == "new" and scaffold_manifest:
        project_mode_lines.append(
            f"- Scaffold manifest: {str(scaffold_manifest)[:4000]}"
        )
        project_mode_lines: List[str] = [f"- Mode         : {mode}"]

    if mode == "existing":
        project_mode_lines.append("- Project type : EXISTING CODEBASE — DO NOT scaffold from scratch.")
        if project_context:
            project_mode_lines.append(
                f"- Existing project context: {str(project_context)[:1000]}"
            )
        if existing_files:
            project_mode_lines.append(
                "- Rule: Prefer MODIFYING these existing files instead of creating new ones, "
                "unless a new file is clearly required for the requested feature."
            )
    else:
        project_mode_lines.append("- Project type : NEW PROJECT — scaffold full structure as needed.")
        if scaffold_manifest:
            project_mode_lines.append(
                f"- Scaffold manifest: {str(scaffold_manifest)[:1000]}"
            )

    project_mode_block = "\n".join(project_mode_lines)


    # FIX C7: inject plan + API contract from planner output
    plan_block     = (state.get("plan")         or "").strip()
    contract_block = (state.get("api_contract") or "").strip()
    architecture_section = ""
    if plan_block or contract_block:
        architecture_section = "\n".join(filter(None, [
            "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━",
            "ARCHITECTURE PLAN (from planner — follow exactly)",
            "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━",
            plan_block[:4000] if plan_block else "",
            "",
            "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━",
            "API CONTRACT (implement every class defined here)",
            "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━",
            contract_block[:3000] if contract_block else "",
        ])) + "\n"

    # FIX D7: label for this pass (helps LLM understand scope)
    current_task_id = state.get("current_task_id", "")
    pass_label = ""
    if current_task_id.endswith("_infra"):
        pass_label = "\nPASS: INFRASTRUCTURE ONLY — write pubspec.yaml, models, config, l10n, main.dart, app.dart. Do NOT write screens or providers yet.\n"
    elif current_task_id.endswith("_features"):
        pass_label = "\nPASS: FEATURES ONLY — write providers, screens, widgets, repositories. Infrastructure files already exist.\n"

    locale_instruction = ""
    if detected_locales:
        locale_instruction = (
            f"\nLOCALISATION: Generate ARB files for ALL of these locales: "
            f"{', '.join(detected_locales)}. "
            "Every ARB file must have identical keys. "
            "Access all strings via AppLocalizations.of(context)!.key.\n"
        )

    framework_rules = _build_framework_rules(
        framework    = framework,
        project_type = project_type,
        domain       = domain,
        package_name = package_name,
        request      = request,
    )

    prompt = f"""
{persona_context}
{pass_label}
TASK:
{request}

PROJECT CONTEXT:
- Domain       : {domain or "(auto-detect from request)"}
- Path         : {project_path}
- Framework    : {framework or "(auto-detect from request)"}
- Language     : {language or "(auto-detect from request)"}
- Project Type : {project_type or "(auto-detect from request)"}
- Package Name : {package_name or "(extract from request or derive from project name)"}
{project_mode_block}
{locale_instruction}
{architecture_section}
FEATURE CHECKLIST — EVERY ITEM MUST BE IMPLEMENTED:
{checklist_block}

REQUIRED FILES — CREATE ALL OF THESE:
{files_block}

EXISTING FILES:
{existing_files_preview}
{framework_rules}
UNIVERSAL RULES:
1. Read the request carefully — implement exactly what is asked, nothing more, nothing less.
2. Detect all required languages/locales from the request and implement all of them.
3. Choose the latest stable versions of all required packages based on what features are needed.
4. ALWAYS write infrastructure files first (pubspec.yaml, config, schemas) before feature files.
5. Write COMPLETE files — no TODOs, no stubs, no ellipses (...), no placeholders.
6. Every file must be immediately runnable without manual editing.
7. For Hive models: the part directive must match the filename exactly.
   e.g. todo_model.dart → part 'todo_model.g.dart';  (NOT 'todo.g.dart')
8. If Mode is EXISTING CODEBASE: prefer MODIFYING existing files over creating new ones.
   Only create a new file when it is clearly required for the requested feature or architecture.


OUTPUT FORMAT — USE THIS EXACT FORMAT:

===FILE: relative/path/to/file===
<complete file contents>

===FILE: another/path/to/file===
<complete file contents>

CRITICAL: Write files in dependency order — pubspec.yaml and config files FIRST.
""".strip()

    # FIX C6: use env-configurable limit (default 16 000)
    return _safe_truncate(prompt, limit=MAX_PROMPT_CHARS)


def _build_framework_rules(
    framework: str,
    project_type: str,
    domain: str,
    package_name: str,
    request: str,
) -> str:
    """Framework-specific rules — auto-detected, never hardcoded."""
    req_lower = request.lower()
    fw_lower  = (framework or project_type or domain or "").lower()

    is_flutter  = "flutter" in fw_lower or "dart" in fw_lower or "flutter" in req_lower
    is_react    = "react"   in fw_lower or "next" in fw_lower or "react"   in req_lower
    is_fastapi  = "fastapi" in fw_lower or "fastapi" in req_lower
    is_django   = "django"  in fw_lower or "django"  in req_lower
    is_node     = "node"    in fw_lower or "express" in fw_lower

    if is_flutter:
        pkg = package_name or "(derive from project name in request)"
        return f"""
FLUTTER RULES (ALL MANDATORY — VIOLATIONS = TASK FAILURE):

PACKAGE NAME:
- Use exactly: {pkg}
- Must match `name:` in pubspec.yaml and ALL `package:` imports.
- ❌ NEVER use relative imports across lib/ subdirectories.
  ✅ import 'package:{pkg}/models/todo_model.dart';

FILE OUTPUT ORDER (write in this order — dependency order):
1. pubspec.yaml         ← ALWAYS FIRST
2. analysis_options.yaml
3. l10n.yaml            ← only if localisation is requested
4. lib/main.dart
5. lib/app.dart
6. lib/core/ files      (theme, router, constants)
7. lib/models/ files    (Hive models — @HiveType/@HiveField)
8. lib/l10n/ files      (one .arb per locale — identical keys)
9. lib/data/ or lib/repositories/ files
10. lib/providers/ or lib/viewmodels/ files
11. lib/screens/ files
12. lib/widgets/ files
13. test/ files         ← only if requested

HIVE RULES:
- part directive MUST exactly match the model filename:
  todo_model.dart → part 'todo_model.g.dart';
- @HiveType(typeId: N) — each model needs a unique typeId.
- Register adapter AND open box in main() before runApp().

PUBSPEC.YAML RULES:
- Package name must match {pkg} exactly.
- Include flutter: generate: true if localisation is needed.
- Use latest stable versions — do NOT pin to specific version numbers.
- Include hive_generator and build_runner in dev_dependencies ONLY if the app uses local persistence/storage (e.g. @HiveType models). NEVER add for simple/counter/basic apps.
- intl: any (never pinned).

LOCALISATION RULES:
- ONLY add localisation if the request explicitly mentions multi-language, i18n, or specific locales.
- Default is English only (app_en.arb). NEVER generate app_vi.arb, app_it.arb, app_no.arb unless explicitly requested.
- Access strings ONLY via AppLocalizations.of(context)!.key.

STATE MANAGEMENT:
- Use whatever is requested. If not specified, use Provider for simplicity
  or Riverpod for complex apps.

ARCHITECTURE:
- Follow the architecture described in the request exactly.
- Do not add layers not mentioned.
"""

    if is_react:
        return """
REACT / NEXT.JS RULES (ALL MANDATORY):

FILE OUTPUT ORDER:
1. package.json    ← ALWAYS FIRST
2. tsconfig.json / config files
3. Core / layout files
4. Types
5. API / service layer
6. State management
7. Components
8. Pages / routes
9. Tests — only if requested

RULES:
- TypeScript unless JavaScript is explicitly requested.
- No `any` types without justification.
- If i18n requested, detect all locale codes and implement all of them.
- Use requested CSS solution (Tailwind, CSS Modules, styled-components, etc.).
"""

    if is_fastapi or is_django or is_node:
        return """
BACKEND RULES (ALL MANDATORY):

FILE OUTPUT ORDER:
1. requirements.txt / package.json / pyproject.toml    ← ALWAYS FIRST
2. Config / .env.example
3. Database models / schemas
4. Repository / data access
5. Service / business logic
6. Routes / controllers / endpoints
7. Middleware
8. Entry point (main.py / app.py / server.js)
9. Tests — only if requested

RULES:
- Follow REST conventions unless otherwise specified.
- No hardcoded secrets — use environment variables.
- Implement auth/DB/cache exactly as described in the request.
"""

    return """
FRAMEWORK RULES:

DEPENDENCY MANIFEST (write FIRST):
- package.json / requirements.txt / pubspec.yaml / Cargo.toml — ALWAYS first.
- Latest stable versions — do not pin to specific version numbers.

FILE OUTPUT ORDER:
1. Dependency manifest
2. Configuration files
3. Core utilities
4. Data layer
5. Business logic
6. Presentation / API layer
7. Tests — only if requested

UNIVERSAL CODE RULES:
- Implement exactly what the request describes — no more, no less.
- All files must be complete and immediately runnable.
- No hardcoded secrets, URLs, or environment-specific values.
"""


# ------------------------------------------------------------------
# File extraction / writing
# ------------------------------------------------------------------
FILE_BLOCK_PATTERN = re.compile(
    r"===FILE:\s*(?P<path>.*?)===\s*\n(?P<body>.*?)(?=\n===FILE:|\Z)",
    re.DOTALL,
)

def extract_file_blocks(content: str) -> List[Tuple[str, str]]:
    files: List[Tuple[str, str]] = []
    for match in FILE_BLOCK_PATTERN.finditer(content):
        rel_path = match.group("path").strip().replace("\\", "/")
        body     = match.group("body")
        if rel_path:
            files.append((rel_path, body.rstrip() + "\n"))
    return files

def _is_safe_relative_path(path: str) -> bool:
    normalized = os.path.normpath(path).replace("\\", "/")
    if normalized.startswith("../") or normalized == "..":
        return False
    if os.path.isabs(path):
        return False
    return True

def _strip_fences(content: str) -> str:
    import re as _re
    content = _re.sub(r'^```[a-zA-Z0-9_-]*\s*\n?', '', content, flags=_re.MULTILINE)
    content = _re.sub(r'\n?```\s*$', '', content, flags=_re.MULTILINE)
    content = _re.sub(r'^```\s*$', '', content, flags=_re.MULTILINE)
    return content.strip()

def write_generated_files(project_path: str, content: str) -> List[str]:
    written: List[str] = []
    file_blocks = extract_file_blocks(content)

    if not file_blocks:
        fallback_file = os.path.join(project_path, "generated_code.txt")
        os.makedirs(project_path, exist_ok=True)
        with open(fallback_file, "w", encoding="utf-8") as f:
            f.write(content)
        return [fallback_file]

    for rel_path, file_content in file_blocks:
        if os.path.isabs(rel_path):
            try:
                rel_path = os.path.relpath(rel_path, project_path)
            except ValueError:
                rel_path = os.path.basename(rel_path)

        if not _is_safe_relative_path(rel_path):
            raise ValueError(f"Unsafe output path rejected: {rel_path}")

        abs_path = os.path.join(project_path, rel_path)
        os.makedirs(os.path.dirname(abs_path), exist_ok=True)
        with open(abs_path, "w", encoding="utf-8") as f:
            f.write(_strip_fences(file_content))
        written.append(abs_path)

    return written

# ------------------------------------------------------------------
# Direct model callers
# ------------------------------------------------------------------
def call_ollama_direct(
    model:       str,
    prompt:      str,
    system:      str             = "",
    temperature: float           = 0.4,
    max_tokens:  int             = 8192,
    timeout:     int             = int(os.getenv("CODER_LLM_TIMEOUT", "600")),
    keep_alive:  Union[str, int] = "30m",
    base_url:    Optional[str]   = None,
) -> Dict[str, Any]:
    base    = (base_url or os.getenv("OLLAMA_BASE_URL") or "http://localhost:11434").rstrip("/")
    url     = f"{base}/api/generate"
    prompt  = _safe_truncate(prompt)   # safety net — prompt should already be truncated

    payload: Dict[str, Any] = {
        "model":      model,
        "prompt":     prompt,
        "stream":     True,
        "keep_alive": keep_alive,
        "options":    {"temperature": temperature, "num_predict": max_tokens},
    }
    if system:
        payload["system"] = system

    data = json.dumps(payload).encode("utf-8")
    req  = urllib.request.Request(
        url, data=data, method="POST",
        headers={"Content-Type": "application/json"},
    )

    start_time = time.time()
    print(f"  ⏳ Starting Ollama generation ({model}) — timeout {timeout}s ...")
    
    chunks:     List[str] = []
    eval_count        = 0
    prompt_eval_count = 0
    total_duration    = 0.0
    last_tick         = time.time()
    TICK_INTERVAL     = 15  # print progress every 15s
    
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            for raw_line in resp:
                line = raw_line.decode("utf-8", errors="replace").strip()
                if not line:
                    continue
                try:
                    obj = json.loads(line)
                except json.JSONDecodeError:
                    continue

                token = obj.get("response", "")
                if token:
                    chunks.append(token)

                if obj.get("done"):
                    eval_count        = obj.get("eval_count", 0)
                    prompt_eval_count = obj.get("prompt_eval_count", 0)
                    total_duration    = obj.get("total_duration", 0) / 1e9
                    break

                # progress tick
                now = time.time()
                if now - last_tick >= TICK_INTERVAL:
                    elapsed = now - start_time
                    tokens_so_far = len(chunks)
                    tps = tokens_so_far / elapsed if elapsed > 0 else 0
                    print(
                        f"  🔄 Ollama generating... {elapsed:.0f}s elapsed | "
                        f"{tokens_so_far} tokens | {tps:.1f} t/s"
                    )
                    last_tick = now

    except (urllib.error.URLError, socket.timeout) as e:
        elapsed = time.time() - start_time
        raise RuntimeError(
            f"Ollama timed out or connection failed after {elapsed:.1f}s "
            f"(timeout was {timeout}s): {e}"
        )

    content  = "".join(chunks)
    elapsed  = time.time() - start_time
    tps      = eval_count / total_duration if (eval_count > 0 and total_duration > 0) else 0.0

    print(
        f"  ✅ Ollama finished in {elapsed:.1f}s | {tps:.1f} t/s | "
        f"{prompt_eval_count} prompt + {eval_count} completion tokens"
    )

    return {
        "content":           content,
        "model":             model,
        "duration":          elapsed,
        "total_duration":    total_duration,
        "prompt_tokens":     prompt_eval_count,
        "completion_tokens": eval_count,
        "tokens_per_second": tps,
        "backend":           "Ollama",
        "raw":               {},
    }


def call_lm_studio_direct(
    prompt:      str,
    system:      str           = "",
    temperature: float         = 0.4,
    max_tokens:  int           = 8192,
    timeout:     int           = 600,
    base_url:    Optional[str] = None,
    model:       str           = "local-model",
) -> Dict[str, Any]:
    base = (base_url or os.getenv("LM_STUDIO_BASE_URL") or "http://localhost:1234/v1").rstrip("/")
    url  = f"{base}/chat/completions"
    prompt = _safe_truncate(prompt)   # safety net

    messages: List[Dict[str, str]] = []
    if system:
        messages.append({"role": "system", "content": system})
    messages.append({"role": "user", "content": prompt})

    payload = {
        "model":       model,
        "messages":    messages,
        "temperature": temperature,
        "max_tokens":  max_tokens,
    }
    data = json.dumps(payload).encode("utf-8")
    req  = urllib.request.Request(
        url, data=data, method="POST",
        headers={
            "Content-Type":  "application/json",
            "Authorization": "Bearer lm-studio",
        },
    )

    start_time = time.time()
    print(f"  ⏳ Starting LM Studio generation ({model}) — timeout {timeout}s ...")

    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            response_data = json.loads(resp.read().decode("utf-8", errors="replace"))
    except urllib.error.HTTPError as e:
        raise RuntimeError(f"LM Studio HTTP {e.code}: {e.read().decode()[:500]}")
    except (urllib.error.URLError, socket.timeout) as e:
        raise RuntimeError(f"LM Studio timed out after {timeout}s: {e}")
    except json.JSONDecodeError as e:
        raise RuntimeError(f"LM Studio returned invalid JSON: {e}")

    elapsed           = time.time() - start_time
    content           = response_data.get("choices", [{}])[0].get("message", {}).get("content", "")
    usage             = response_data.get("usage", {})
    completion_tokens = usage.get("completion_tokens", 0)

    print(f"  ✅ LM Studio finished in {elapsed:.1f}s | {completion_tokens} completion tokens")

    return {
        "content":           content,
        "model":             model,
        "duration":          elapsed,
        "prompt_tokens":     usage.get("prompt_tokens", 0),
        "completion_tokens": completion_tokens,
        "tokens_per_second": (completion_tokens / elapsed) if elapsed > 0 else 0.0,
        "backend":           "LM Studio",
        "raw":               response_data,
    }


# ------------------------------------------------------------------
# Main node
# ------------------------------------------------------------------
def coder_node(state: Dict[str, Any]) -> Dict[str, Any]:
    """
    LangGraph node: calls the LLM to generate code files.

    Two-pass Flutter support (FIX D7):
      - If current_task_id ends with _infra  → infra files only
      - If current_task_id ends with _features → feature files only
      - Otherwise → full single-pass generation
    """
    # FIX C2: guard the slot release
    try:
        from core.model_manager import release_agent_slot as _local_release
    except ImportError:
        _local_release = lambda name: None  # noqa

    cfg        = state.get("agent_config")
    agent_name = cfg.agent_name if cfg else "coder"

    result: Dict[str, Any] = {}
    iteration = int(state.get("iteration", 0))
    persona   = None

    try:
        request          = state.get("request", "")
         # NEW: align coder mode with planner/session project_mode
        project_mode = state.get("project_mode", "new")
        # keep old 'mode' key for backward compatibility
        state["mode"] = project_mode
        detection_result = detect_required_roles(request)

        task_persona_id = _get_task_driven_persona_id(state)
        if task_persona_id:
            state = {**state, "active_persona": task_persona_id}

        persona        = select_persona(state)
        backend, model = choose_backend_and_model(persona, state)

        if backend == "LM Studio":
            try:
                from engines.model_swap_manager import model_swap_manager
                model_swap_manager.ensure_loaded(model)
            except Exception as e:
                console.print(f"  ⚠️  [yellow]ModelSwapManager unavailable: {e}[/yellow]")

        # FIX C8: use the module-level switch_for_agent — no re-import
        role = (
            state.get("current_role")
            or state.get("active_persona")
            or state.get("agent_name")
            or "coder"
        )
        try:
            switch_for_agent(role, state=state)
        except TypeError:
            try:
                switch_for_agent(role)
            except Exception:
                pass
        except Exception:
            pass

        ram_before = psutil.virtual_memory().used / (1024 ** 3)
        framework  = state.get("framework", "project")
        task_desc  = f"Generate {framework} code"

        current_task_summary = _get_current_task_summary(state)

        show_agent_start(
            agent_name=agent_name,
            role=persona.role_id,
            task=task_desc,
            model=model,
            backend=backend,
            ram_before=ram_before,
            current_task_summary=current_task_summary,
        )

        prompt = build_coder_prompt(request, persona, state)
        system = (
            getattr(persona, "system_prompt", "").strip()
            or ROLE_SYSTEM_PROMPTS.get(persona.role_id, ROLE_SYSTEM_PROMPTS["default"])
        )

        design_system = state.get("design_system", "")
        if design_system and len(design_system) > 50:
            system = system + f"\n\n## Design System\n{design_system[:3000]}"
            print("[coder_node] ✅ Design system injected from design_node")

        skill_context = state.get("skill_context", "")
        if skill_context and len(skill_context) > 50:
            system = system + f"\n\n---\n## Skill Guidelines\n{skill_context}"
            print("[coder_node] ✅ Skill context injected from project_detector")
        else:
            try:
                from core.skill_loader import inject_skill_into_prompt
                system = inject_skill_into_prompt(
                    system,
                    domain=state.get("domain", ""),
                    request=state.get("request", ""),
                )
            except Exception:
                pass

        try:
            from memory.chroma_store import build_memory_context
            memory_ctx = build_memory_context(state.get("request", ""), n=2, max_tokens=300)
            if memory_ctx:
                system = system + f"\n\n{memory_ctx}"
                print("[coder_node] ✅ Semantic memory context injected")
        except Exception:
            pass

        start_time   = time.time()
        project_path = state.get("output_dir") or state.get("project_path", "")

        timeout    = int(state.get("llm_timeout",    os.getenv("CODER_LLM_TIMEOUT", "600")))
        max_tokens = int(state.get("llm_max_tokens", os.getenv("CODER_MAX_TOKENS",  "4096")))
        keep_alive = state.get("ollama_keep_alive",  os.getenv("OLLAMA_KEEP_ALIVE", "30m"))

        try:
            if backend == "LM Studio":
                response = call_lm_studio_direct(
                    prompt=prompt,
                    system=system,
                    temperature=getattr(persona, "temperature", 0.4),
                    max_tokens=max_tokens,
                    timeout=timeout,
                    model=model if model else "local-model",
                )
            else:
                response = call_ollama_direct(
                    model=model,
                    prompt=prompt,
                    system=system,
                    temperature=getattr(persona, "temperature", 0.4),
                    max_tokens=max_tokens,
                    timeout=timeout,
                    keep_alive=keep_alive,
                )

            content   = response["content"]
            duration  = time.time() - start_time
            ram_after = psutil.virtual_memory().used / (1024 ** 3)

            files_written: List[str] = []
            if project_path and content:
                os.makedirs(project_path, exist_ok=True)

                mode = state.get("mode", state.get("project_mode", "new"))
                existing_files = set(state.get("existing_files", []))

                candidate_files = write_generated_files(project_path, content)

                if mode == "existing" and existing_files:
                    rel_candidates = [
                        os.path.relpath(p, project_path).replace("\\", "/")
                        for p in candidate_files
                    ]
                    new_non_feature_files = [
                        p for p in rel_candidates
                        if p not in existing_files and not _is_allowed_new_file(p)
                    ]
                    if new_non_feature_files:
                        console.print(
                            "[yellow]⚠ Existing project mode: new NON-FEATURE files "
                            f"created: {new_non_feature_files[:8]}[/yellow]"
                        )

                files_written = candidate_files




            show_agent_end(
                agent_name=agent_name,
                success=True,
                duration=duration,
                ram_before=ram_before,
                ram_after=ram_after,
                prompt_tokens=response.get("prompt_tokens", 0),
                completion_tokens=response.get("completion_tokens", 0),
                tps=response.get("tokens_per_second", 0.0),
                result=f"{len(files_written)} files written, {len(content)} chars returned",
            )

            try:
                from core.run_logger import NodeExperienceLogger
                NodeExperienceLogger.record(
                    run_id                   = state.get("run_id", ""),
                    node                     = "coder",
                    model                    = model,
                    prompt                   = prompt[:500],
                    response                 = content[:500],
                    domain                   = state.get("domain", ""),
                    category                 = state.get("request_category", ""),
                    persona                  = persona.role_id,
                    inference_time_s         = response.get("duration", 0.0),
                    prompt_tokens_actual     = response.get("prompt_tokens", 0),
                    completion_tokens_actual = response.get("completion_tokens", 0),
                    temperature              = getattr(persona, "temperature", 0.4),
                )
            except Exception:
                pass

            result = {
                "coder_output":         content,              # FIX D6: no [:12000] truncation
                "files_written":        state.get("files_written", []) + files_written,
                "current_agent":        persona.role_id,
                "iteration":            iteration + 1,
                "active_persona":       getattr(detection_result, "primary_role", persona.role_id),
                "llm_backend":          backend,
                "last_model":           model,
                "current_model_name":   model,
                "current_backend_name": backend,
                "last_error_hash":      None,
                "errors":               state.get("errors", []),
                "done":                 True,
                "build_status":         "coded",               # FIX C10
            }

        except Exception as e:
            error_msg = str(e)
            duration  = time.time() - start_time
            ram_after = psutil.virtual_memory().used / (1024 ** 3)

            show_agent_end(
                agent_name=agent_name,
                success=False,
                duration=duration,
                ram_before=ram_before,
                ram_after=ram_after,
                error=error_msg,
            )
            traceback.print_exc()

            existing_errors = list(state.get("errors", []))
            existing_errors.append(error_msg)

            result = {
                "coder_output":         f"Error: {error_msg}",
                "errors":               existing_errors,
                "current_agent":        persona.role_id if persona else "coder",
                "iteration":            iteration + 1,
                "last_error_hash":      compute_error_hash(error_msg),
                "llm_backend":          backend,
                "last_model":           model,
                "current_model_name":   model,
                "current_backend_name": backend,
                "done":                 False,
                "build_status":         "coder_error",         # FIX C10
            }

        # ── Phase 4: update Task DAG ──────────────────────────────
        if _TASK_ENGINE_OK and tasks_from_dicts:
            try:
                tasks_raw = state.get("tasks", [])
                active_id = state.get("active_task_id")
                if tasks_raw and active_id:
                    tasks = tasks_from_dicts(tasks_raw)
                    for t in tasks:
                        if t.id == active_id:
                            if result.get("done"):
                                mark_done(t, agent_name,
                                          artifact_paths=result.get("files_written") or [])
                            else:
                                errs = result.get("errors") or []
                                err_msg = (
                                    str(errs[0]) if isinstance(errs, list) and errs
                                    else str(errs) if isinstance(errs, str)
                                    else "unknown coder error"
                                )
                                mark_failed(t, err_msg, agent_name)
                            break
                    state["tasks"] = tasks_to_dicts(tasks)
            except Exception:
                pass

        # ── Phase 5: persist artifacts + record outcome ───────────
        try:
            from meta_orchestrator.memory.artifacts import save_artifacts
            from meta_orchestrator.memory.agents import record_task_outcome

            project_id = state.get("run_id") or state.get("project_id", "unknown")
            active_id  = state.get("active_task_id", "")
            written    = result.get("files_written") or []

            # FIX C10: read build_status which is now always set
            succeeded = result.get("build_status") not in (
                "coder_error", "debug_error", "debug_stuck", "max_iter_reached"
            )

            if written and active_id:
                save_artifacts(
                    project_id = project_id,
                    task_id    = active_id,
                    paths      = written,
                    kind       = "code",
                )

            record_task_outcome(agent_name, success=succeeded)

        except Exception:
            pass

        return result

    finally:
        _local_release(agent_name)


# ------------------------------------------------------------------
# Specialized node variants
# ------------------------------------------------------------------
def frontend_node(state): return coder_node({**state, "active_persona": "senior_frontend"})
def backend_node(state):  return coder_node({**state, "active_persona": "senior_backend"})
def mobile_node(state):   return coder_node({**state, "active_persona": "senior_mobile"})
def data_node(state):     return coder_node({**state, "active_persona": "senior_data_engineer"})
def ml_node(state):       return coder_node({**state, "active_persona": "senior_data_scientist"})

__all__ = [
    "coder_node", "frontend_node", "backend_node",
    "mobile_node", "data_node", "ml_node",
    "select_persona", "build_coder_prompt",
    "extract_file_blocks", "write_generated_files",
    "call_ollama_direct", "call_lm_studio_direct",
    "_safe_truncate", "_detect_locales",
]