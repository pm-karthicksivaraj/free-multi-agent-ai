# ============================================================
# engines/strategy_engine/nodes/router_node.py — v3.2
#
# v3.2 changes vs v3.1:
#   + Phase 8d: skill_router.get_best_agent_for_role() overrides
#               bandit arm when historical data is sufficient
#   + Phase 8d: skill upgrade logged to display panel + RL logger
#   Existing v3.1 changes preserved:
#   + Phase 3: ensure_model_loaded / AgentConfig / events / workload
#   + Phase 6: framework / language / engine detection
#   + bandit UCB1 + static fallback
# ============================================================
from __future__ import annotations

import os
import sys
import time

from meta_orchestrator.task_engine import (
    update_task_statuses,
    pick_next_task,
    tasks_from_dicts,
    tasks_to_dicts,
    print_task_board,
)
from meta_orchestrator.task_model import Task
from core.framework_detector import detect_framework, detect_language, detect_engine

_NODE_DIR     = os.path.dirname(os.path.abspath(__file__))
_PROJECT_ROOT = os.path.abspath(os.path.join(_NODE_DIR, "..", "..", ".."))
if _PROJECT_ROOT not in sys.path:
    sys.path.insert(0, _PROJECT_ROOT)


# ── Core state ────────────────────────────────────────────────
try:
    from meta_orchestrator.state import BuildState, compute_error_hash
except ImportError:
    from meta_orchestrator.state import BuildState, compute_error_hash


# ── Role detector ─────────────────────────────────────────────
try:
    from core.role_detector import (
        detect_required_roles,
        detect_primary_role,
        build_state_update,
    )
except ImportError:
    def detect_primary_role(r): return "senior_fullstack"       # noqa
    def build_state_update(r):  return {}                       # noqa
    def detect_required_roles(r):                               # noqa
        class _DR:
            primary_role       = "senior_fullstack"
            detected_roles     = [("senior_fullstack", 0.8)]
            suggested_team     = []
            category           = type("C", (), {"value": "general"})()
            sdlc_phase         = "development"
            primary_department = type("D", (), {"value": "development"})()
            is_company_mode    = False
            confidence         = 0.8
        return _DR()


# ── Bandit ────────────────────────────────────────────────────
try:
    from core.bandit import bandit
    _BANDIT_OK = True
except ImportError:
    _BANDIT_OK = False
    class _DummyBandit:                                          # type: ignore
        is_active = False
        def select(self, **kw): return "coder"
    bandit = _DummyBandit()                                      # type: ignore


# ── Static fallback arm map ───────────────────────────────────
_STATIC_ARM: dict[str, str] = {
    "flutter":          "heavycoder",
    "web":              "heavycoder",
    "backend":          "heavycoder",
    "data_engineering": "heavycoder",
    "data_science":     "plannerpro",
    "devops":           "heavycoder",
    "security":         "heavycoder",
    "marketing":        "doc",
    "sales":            "plannerpro",
    "finance":          "plannerpro",
    "hr":               "doc",
    "writing":          "doc",
    "general":          "coder",
}


# ── Model manager (original) ──────────────────────────────────
try:
    from model_manager import get_model_profile
    _MM_OK = True
except ImportError:
    _MM_OK = False
    def get_model_profile(k): return {"name": k, "backend": "lmstudio"}  # noqa


# ── Phase 3: RAM-safe model manager ──────────────────────────
try:
    from core.model_manager import (
        ensure_model_loaded,
        acquire_agent_slot,
        release_agent_slot,
        workload_snapshot,
    )
    _MODEL_MGR_OK = True
except ImportError:
    _MODEL_MGR_OK = False
    def ensure_model_loaded(k):  return True   # noqa
    def acquire_agent_slot(k):   pass          # noqa
    def release_agent_slot(k):   pass          # noqa
    def workload_snapshot():     return {}     # noqa


# ── Phase 3: Event logger ─────────────────────────────────────
try:
    from core.event_logger import emit_agent_selected, emit_model_switch
    _EVENTS_OK = True
except ImportError:
    _EVENTS_OK = False
    def emit_agent_selected(**kw): pass   # noqa
    def emit_model_switch(**kw):   pass   # noqa


# ── Phase 3: AgentConfig ──────────────────────────────────────
try:
    from core.config import AgentConfig, ROLE_CAPABILITY_MAP
    _CFG_OK = True
except ImportError:
    _CFG_OK     = False
    AgentConfig = None                    # noqa


# ── Phase 8d: Skill router ────────────────────────────────────
try:
    from core.skill_router import get_best_agent_for_role
    _SKILL_ROUTER_OK = True
except ImportError:
    _SKILL_ROUTER_OK = False
    def get_best_agent_for_role(role: str, domain: str = "") -> str:  # noqa
        return role


# ── Rich display ──────────────────────────────────────────────
try:
    from rich.console import Console
    from rich.panel   import Panel
    from rich.table   import Table
    from rich         import box as rich_box
    _RICH   = True
    console = Console()
except ImportError:
    _RICH   = False
    console = None


# ── RL logger ─────────────────────────────────────────────────
try:
    from core.run_logger import NodeExperienceLogger
    _RL_OK = True
except ImportError:
    _RL_OK = False


# ══════════════════════════════════════════════════════════════
# DISPLAY HELPER
# ══════════════════════════════════════════════════════════════

def _display_routing(
    category:       str,
    domain:         str,
    sdlc_phase:     str,
    selected_arm:   str,
    selected_model: str,
    bandit_active:  bool,
    high_stakes:    bool,
    confidence:     float,
    skill_upgraded: bool  = False,   # Phase 8d
    original_arm:   str   = "",      # Phase 8d
) -> None:
    wl         = workload_snapshot()
    active_str = ", ".join(f"{k}:{v}" for k, v in wl.items() if v > 0) or "idle"

    if not _RICH or not console:
        print(
            f"  🔀 Router v3.2: [{category}] "
            f"arm={selected_arm} model={selected_model} "
            f"bandit={'UCB1' if bandit_active else 'static'} "
            f"hitl={'YES' if high_stakes else 'no'} "
            f"workload={active_str}"
            + (f" skill_upgrade={original_arm}→{selected_arm}" if skill_upgraded else "")
        )
        return

    tbl = Table(box=rich_box.SIMPLE, show_header=False, padding=(0, 2))
    tbl.add_column("Key",   style="cyan",  width=22)
    tbl.add_column("Value", style="white")

    tbl.add_row("Category",   f"[bold yellow]{category.upper()}[/bold yellow]")
    tbl.add_row("Domain",     domain)
    tbl.add_row(
        "SDLC Phase",
        sdlc_phase.value if hasattr(sdlc_phase, "value") else str(sdlc_phase),
    )

    # ── Phase 8d: show skill upgrade if it happened ───────────
    if skill_upgraded and original_arm:
        tbl.add_row(
            "Bandit Arm",
            f"[dim]{original_arm}[/dim] → [bold magenta]{selected_arm}[/bold magenta] "
            f"[dim](skill upgrade)[/dim]",
        )
    else:
        tbl.add_row("Bandit Arm", f"[magenta]{selected_arm}[/magenta]")
    # ──────────────────────────────────────────────────────────

    tbl.add_row("Model",      f"[cyan]{selected_model}[/cyan]")
    tbl.add_row(
        "Bandit Mode",
        "[green]UCB1 active[/green]" if bandit_active
        else "[dim]static fallback (<50 runs)[/dim]",
    )
    tbl.add_row(
        "HITL Gate",
        "[bold red]🔴 required[/bold red]" if high_stakes
        else "[green]✅ not required[/green]",
    )
    tbl.add_row("Confidence", f"{confidence:.0%}")
    tbl.add_row("Workload",   f"[dim]{active_str}[/dim]")

    # Phase 8d: skill router status row
    tbl.add_row(
        "Skill Router",
        "[green]active[/green]" if _SKILL_ROUTER_OK
        else "[dim]not available[/dim]",
    )

    console.print()
    console.print(Panel(
        tbl,
        title="[bold cyan]🔀 Router Node — v3.2[/bold cyan]",
        border_style="cyan",
        padding=(1, 2),
    ))


# ══════════════════════════════════════════════════════════════
# MAIN NODE
# ══════════════════════════════════════════════════════════════

def router_node(state: BuildState) -> dict:
    from core.model_manager import release_agent_slot
    cfg        = state.get("agent_config")
    agent_name = cfg.agent_name if cfg else "router"

    try:
        """
        v3.2 — Detect roles, select model via bandit/UCB1,
        optionally upgrade arm via skill_router (Phase 8d),
        write HITL + pipeline, load model RAM-safe, emit Phase 3 events.
        """
        t0      = time.time()
        request = state.get("request", "") or ""

        # ── 0. Phase 4: Task DAG routing (optional) ──────────────
        tasks_raw      = state.get("tasks", [])
        active_task_id = None

        if tasks_raw:
            try:
                tasks: list[Task] = tasks_from_dicts(tasks_raw)
                update_task_statuses(tasks)
                next_task = pick_next_task(tasks)
                if next_task:
                    active_task_id = next_task.id
                    task_role = (next_task.role_required or "").strip()
                    if task_role:
                        state["task_required_role"] = task_role
                state["tasks"] = tasks_to_dicts(tasks)
                print_task_board(tasks, project_name=state.get("package_name", ""))
            except Exception:
                pass

        if active_task_id:
            state["active_task_id"] = active_task_id

        # ── 1. Role detection ─────────────────────────────────────
        result     = detect_required_roles(request)
        category   = (
            result.category.value
            if hasattr(result.category, "value")
            else str(result.category)
        )
        _sdlc_raw  = getattr(result, "sdlc_phase", "development")
        sdlc_phase = _sdlc_raw.value if hasattr(_sdlc_raw, "value") else str(_sdlc_raw)
        is_company = getattr(result, "is_company_mode", False)
        confidence = getattr(result, "confidence", 0.8)
        suggested_team = getattr(result, "suggested_team", [])

        detected_roles: list[str] = (
            [r for r, _ in result.detected_roles]
            if getattr(result, "detected_roles", None)
            else [result.primary_role]
        )

        # ── 1b. Phase 6: Framework + engine detection ─────────────
        try:
            framework = state.get("framework", "") or detect_framework(request)
            language  = state.get("language",  "") or detect_language(framework)
            engine    = detect_engine(framework)
        except Exception:
            framework = state.get("framework", "flutter")
            language  = state.get("language",  "dart")
            engine    = state.get("engine",    "flutter_engine")

        # ── 2. HITL + pipeline keys ───────────────────────────────
        role_state: dict = {}
        try:
            role_state = build_state_update(request)
        except Exception:
            role_state = {}

        detected_domain = role_state.get("domain")
        domain = detected_domain or state.get("domain") or category

        # ── 3. Bandit arm selection ───────────────────────────────
        bandit_active = _BANDIT_OK and getattr(bandit, "is_active", False)

        if bandit_active:
            selected_arm = bandit.select(domain=domain, category=category)
        else:
            selected_arm = _STATIC_ARM.get(domain, _STATIC_ARM.get(category, "coder"))

        # ── 3b. Phase 8d: Skill-based routing override ───────────
        # Overrides bandit arm when historical success data is sufficient.
        # Falls back silently if skill_router has no data yet.
        original_arm   = selected_arm
        skill_upgraded = False

        if _SKILL_ROUTER_OK:
            try:
                skill_arm = get_best_agent_for_role(
                    role   = selected_arm,
                    domain = domain,
                )
                if skill_arm and skill_arm != selected_arm:
                    print(
                        f"  🎯 [skill_router] Upgrading arm: "
                        f"'{selected_arm}' → '{skill_arm}' "
                        f"(better historical score)"
                    )
                    selected_arm   = skill_arm
                    skill_upgraded = True
            except Exception:
                pass
        # ──────────────────────────────────────────────────────────

        # ── 4. Resolve arm → model display name ──────────────────
        selected_model = selected_arm
        if _MM_OK:
            try:
                model_profile  = get_model_profile(selected_arm)
                selected_model = model_profile.get("name", selected_arm)
            except Exception:
                pass

        # ── 5. Display ────────────────────────────────────────────
        high_stakes = bool(role_state.get("high_stakes_hitl", False))
        duration    = time.time() - t0

        _display_routing(
            category       = category,
            domain         = domain,
            sdlc_phase     = sdlc_phase,
            selected_arm   = selected_arm,
            selected_model = selected_model,
            bandit_active  = bandit_active,
            high_stakes    = high_stakes,
            confidence     = confidence,
            skill_upgraded = skill_upgraded,    # Phase 8d
            original_arm   = original_arm,      # Phase 8d
        )

        # ── 6. RL logging ─────────────────────────────────────────
        if _RL_OK:
            try:
                NodeExperienceLogger.record(
                    run_id           = state.get("run_id", ""),
                    node             = "router",
                    model            = selected_model,
                    prompt           = request[:200],
                    response         = (
                        f"category={category} arm={selected_arm}"
                        + (f" upgraded_from={original_arm}" if skill_upgraded else "")
                    ),
                    domain           = domain,
                    category         = category,
                    persona          = "router",
                    inference_time_s = duration,
                )
            except Exception:
                pass

        # ── 7. Phase 3: RAM-safe model load ──────────────────────
        profile_key = selected_arm

        # Normalize bandit arm aliases to config profile keys
        if profile_key == "heavycoder":
            profile_key = "heavy_coder"

        if _MODEL_MGR_OK:
            loaded_ok = ensure_model_loaded(profile_key)
            if not loaded_ok:
                print(
                    f"  ⚠️  [router v3.2] Could not load model '{selected_model}' "
                    f"— worker will handle fallback."
                )
            else:
                current_active = state.get("selected_model")
                if current_active and current_active != selected_model:
                    if _EVENTS_OK:
                        emit_model_switch(
                            from_model = current_active,
                            to_model   = selected_model,
                            reason     = f"role_switch:{domain}→{selected_arm}",
                        )

        # ── 8. Phase 3: Build AgentConfig ────────────────────────
        agent_cfg = None
        if _CFG_OK and AgentConfig is not None:
            try:
                agent_cfg = AgentConfig.from_profile(
                    agent_name   = selected_arm,
                    instructions = (
                        f"Role: {result.primary_role}. "
                        f"Domain: {domain}. "
                        f"Phase: {sdlc_phase}."
                    ),
                    context  = request[:500],
                    metadata = {
                        "domain":          domain,
                        "category":        category,
                        "sdlc_phase":      sdlc_phase,
                        "bandit_arm":      original_arm,   # original before skill upgrade
                        "skill_arm":       selected_arm,   # Phase 8d: final arm
                        "skill_upgraded":  str(skill_upgraded),
                        "confidence":      str(confidence),
                        "project_dir":     state.get("output_dir", ""),
                        "framework":       framework,
                        "engine":          engine,
                    },
                )
                print(agent_cfg.display_header(
                    task    = request[:60],
                    project = state.get("output_dir", ""),
                ))
            except Exception as exc:
                print(f"  ⚠️  [router v3.2] AgentConfig build failed: {exc}")

        # ── 9. Phase 3: Emit agent_selected event ─────────────────
        if _EVENTS_OK:
            emit_agent_selected(
                agent_name  = selected_arm,
                profile_key = profile_key,
                model_name  = selected_model,
                backend     = (agent_cfg.backend if agent_cfg else "lmstudio"),
                task        = request[:120],
                project     = state.get("output_dir", ""),
            )

        # ── 10. Phase 3: Acquire workload slot ────────────────────
        acquire_agent_slot(selected_arm)

        # ── 11. Return state ──────────────────────────────────────
        return {
            # ── Role detection ─────────────────────────────────────
            "current_agent":      "router",
            "active_persona":     result.primary_role,
            "detected_roles":     detected_roles,
            "suggested_team":     suggested_team,
            "request_category":   category,
            "sdlc_phase":         sdlc_phase,
            "is_company_mode":    is_company,

            # ── Bandit + skill arm selection ───────────────────────
            "selected_model":      selected_model,
            "selected_coder":      selected_arm,
            "selected_reviewer":   selected_arm,
            "selected_documenter": selected_arm,
            "bandit_arm":          original_arm,    # original bandit pick
            "skill_arm":           selected_arm,    # Phase 8d: final (may differ)
            "skill_upgraded":      skill_upgraded,  # Phase 8d

            # ── HITL + pipeline keys ───────────────────────────────
            **role_state,

            # Must come after **role_state to avoid override
            "framework_used": (
                f"LangGraph/router-v3.2 "
                f"bandit={'UCB1' if bandit_active else 'static'} "
                f"arm={selected_arm}"
                + (f" upgraded_from={original_arm}" if skill_upgraded else "")
            ),

            # ── Legacy aliases ─────────────────────────────────────
            "currentagent":    "router",
            "activepersona":   result.primary_role,
            "detectedroles":   detected_roles,
            "suggestedteam":   suggested_team,
            "requestcategory": category,
            "sdlcphase":       sdlc_phase,
            "iscompanymode":   is_company,
            "selectedmodel":   selected_model,
            "selectedcoder":   selected_arm,
            "banditarm":       original_arm,
            "frameworkused": (
                f"LangGraph/router-v3.2 "
                f"bandit={'UCB1' if bandit_active else 'static'} "
                f"arm={selected_arm}"
            ),

            # ── Phase 3 keys ──────────────────────────────────────
            "agent_config":   agent_cfg,
            "profile_key":    profile_key,
            "router_version": "3.2",

            # ── Phase 6: framework routing ────────────────────────
            "framework":      framework,
            "language":       language,
            "engine":         engine,
        }

    finally:
        release_agent_slot(agent_name)


__all__ = ["router_node"]
