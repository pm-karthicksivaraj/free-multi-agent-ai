# ============================================================
# engines/strategy_engine/nodes/intake_node.py — v2.4
#
# 🏢 Client Intake Node — The IT Company Front Door
#
# FIRST node in every pipeline run. Simulates a real IT company
# intake meeting before any developer touches code.
#
# Changes from v2.3:
#   - Team presets for aws_backend / serverless domains
#   - Role meta labels for AWS cloud experts
#   - Still generic: AWS is just one more department, not the focus
# ============================================================
from __future__ import annotations


import json
import os
import re
import time
from datetime import datetime
from typing import Any, Dict, List, TYPE_CHECKING
from meta_orchestrator.langgraph_engine import validate_state_keys
import logging
log = logging.getLogger(__name__)

# ── Central config (models / agents) ──────────────────────────
try:
    from core.config import get_profile_for_agent
    _CONFIG_OK = True
except ImportError:
    _CONFIG_OK = False

if TYPE_CHECKING:
    from meta_orchestrator.state import BuildState

# NEW: Task/Project model
from meta_orchestrator.task_model import Project

# ── Rich display ───────────────────────────────────────────────
try:
    from rich.console import Console
    from rich.panel   import Panel
    from rich.table   import Table
    from rich.text    import Text
    from rich         import box as rich_box
    _RICH = True
except ImportError:
    _RICH = False

# ── Model switching ────────────────────────────────────────────
try:
    from llm.manager import switch_for_agent
    _SWITCH_OK = True
except ImportError:
    _SWITCH_OK = False
    def switch_for_agent(*a, **kw) -> None:  # type: ignore[override]
        return None

# ── LM Studio direct caller ────────────────────────────────────
try:
    from engines.strategy_engine.nodes.coder_node import call_lm_studio_direct
    _LMS_OK = True
except ImportError:
    _LMS_OK = False
    def call_lm_studio_direct(*a, **kw) -> Dict[str, Any]:  # type: ignore[override]
        return {"content": ""}

# ── Ollama fallback caller ─────────────────────────────────────
try:
    from llm.ollama_client import ollama_generate
    _OLLAMA_OK = True
except ImportError:
    _OLLAMA_OK = False

# ── Progress display ───────────────────────────────────────────
try:
    from core.progress_display import NodeProgress
    _PROGRESS_OK = True
except ImportError:
    _PROGRESS_OK = False
    class NodeProgress:  # type: ignore[override]
        def __init__(self, *a, **kw) -> None: pass
        def start(self) -> None: pass
        def stop(self) -> None:  pass

# ── Role detector ──────────────────────────────────────────────
try:
    from core.role_detector import build_state_update
    _ROLE_DETECTOR_OK = True
except ImportError:
    _ROLE_DETECTOR_OK = False
    def build_state_update(r: str) -> dict:  # type: ignore[override]
        return {}

console = Console() if _RICH else None

# ── Team presets per domain (IT company departments) ───────────
# NOTE: role_detector is the canonical source; this is only a fallback
_TEAM_MAP: Dict[str, List[str]] = {
    # Existing generic presets (examples)
    "flutter_app": [
        "senior_pm", "product_manager", "solution_architect",
        "senior_flutter_dev", "qa_engineer",
    ],
    "backend": [
        "senior_pm", "solution_architect", "backend_engineer",
        "devops_engineer", "qa_engineer",
    ],
    "data_analytics": [
        "senior_pm", "data_analyst", "data_engineer",
        "ml_engineer", "qa_engineer",
    ],

    # NEW: AWS / serverless presets — one more team type
    "aws_backend": [
        "senior_pm", "business_analyst", "aws_sam_architect",
        "aurora_pg_engineer", "nodejs_backend_engineer",
        "aws_devops_engineer", "senior_qa",
    ],
    "serverless": [
        "senior_pm", "aws_sam_architect",
        "nodejs_backend_engineer", "aws_devops_engineer",
        "senior_qa",
    ],
}

# Optional role meta used by TUI / reporting (labels only)
_ROLE_META: Dict[str, tuple[str, str]] = {
    # AWS cloud specialists
    "aws_sam_architect":       ("Cloud/Arch",  "architect → qwen2.5-coder:14b"),
    "aurora_pg_engineer":      ("Database",    "coder → qwen2.5-coder:14b"),
    "nodejs_backend_engineer": ("Development", "coder → qwen2.5-coder:14b"),
    "aws_devops_engineer":     ("DevOps",      "planner → qwen2.5-coder:7b"),
    # (other roles can be added here over time)
}

# ── Constants (model names) ────────────────────────────────────
_DEFAULT_INTAKE_LMS_MODEL    = "qwen/qwen3-4b-thinking-2507"  # 2.28 GB
_DEFAULT_INTAKE_OLLAMA_MODEL = "phi4-mini:latest"             # 2.5 GB fallback

if _CONFIG_OK:
    try:
        _intake_profile = get_profile_for_agent("businessanalyst")
        _INTAKE_LMS_MODEL = _intake_profile.get("model", _DEFAULT_INTAKE_LMS_MODEL)
    except Exception:
        _INTAKE_LMS_MODEL = _DEFAULT_INTAKE_LMS_MODEL
else:
    _INTAKE_LMS_MODEL = _DEFAULT_INTAKE_LMS_MODEL

_INTAKE_OLLAMA_MODEL = _DEFAULT_INTAKE_OLLAMA_MODEL

_INTAKE_SYSTEM = """\
You are Sarah Chen, Senior Business Analyst at FREE-MULTIAGENT-AI, a virtual IT company.
Your job is to run the client intake meeting — the first step before ANY code is written.

Rules:
- Extract user stories from the client request (3–7 stories)
- Write acceptance criteria (3–6 items)
- Identify the tech stack clearly
- Estimate complexity: simple / medium / complex
- Write a 2-sentence executive summary
- Be concrete, not vague
- Output ONLY valid JSON, no markdown, no preamble, no explanation
"""

_INTAKE_PROMPT = """\
CLIENT REQUEST:
{request}

PROJECT CONTEXT:
- Domain:      {domain}
- Framework:   {framework}
- Language:    {language}
- Output path: {output_dir}

Return EXACTLY this JSON structure and nothing else:
{
  "client_name": "string (product or company name from request, or 'Client')",
  "exec_summary": "string (2 sentences: what will be built and how)",
  "user_stories": [
    "As a user, I can ...",
    "As a user, I can ..."
  ],
  "acceptance_criteria": [
    "Given X, When Y, Then Z",
    "..."
  ],
  "tech_stack": ["Flutter", "Dart", "Hive", "Provider"],
  "estimated_complexity": "simple",
  "key_risks": ["...", "..."],
  "out_of_scope": ["...", "..."]
}
"""

# ─────────────────────────────────────────────────────────────
# SPRINT ESTIMATOR
# ─────────────────────────────────────────────────────────────

def _estimate_sprints(request: str, complexity: str) -> int:
    r = request.lower()
    if complexity == "simple" or len(r) < 80:
        return 1
    if any(kw in r for kw in [
        "full", "complete", "entire", "all", "offline",
        "auth", "mvvm", "bloc", "enterprise",
    ]):
        return 3
    return 2

# ─────────────────────────────────────────────────────────────
# PROMPTS
# ─────────────────────────────────────────────────────────────

def _parse_json_from_raw(raw: str) -> dict:
    """Strip think tags, find JSON block, parse."""
    raw = re.sub(r"<think>.*?</think>", "", raw, flags=re.DOTALL).strip()
    m = re.search(r"\{.*\}", raw, re.DOTALL)
    if m:
        try:
            return json.loads(m.group(0))
        except json.JSONDecodeError:
            pass
    return {}

def _rule_based_brief(request: str, framework: str, domain: str) -> dict:
    r = request.lower()

    feature_kws = {
        "add":     "add items",
        "edit":    "edit items",
        "delete":  "delete items",
        "search":  "search and filter",
        "offline": "use the app offline",
        "auth":    "log in and authenticate",
        "dark":    "toggle dark and light mode",
        "notif":   "receive push notifications",
        "map":     "view maps and locations",
        "payment": "process payments",
        "i18n":    "switch between languages",
        "profile": "manage their profile",
        "upload":  "upload files or images",
        "chart":   "view charts and analytics",
    }
    found = [v for k, v in feature_kws.items() if k in r]

    stories = [f"As a user, I can {f}" for f in found[:6]]
    if not stories:
        stories = [
            "As a user, I can access all core features of the application",
            "As a user, I can navigate between screens intuitively",
            "As a user, I receive clear feedback for every action",
        ]

    client = "Client"
    words = request.split()
    for i, w in enumerate(words):
        if w.lower() in ("called", "named", "for") and i + 1 < len(words):
            client = words[i + 1].strip(".,\"'")
            break

    criteria = [
        f"{framework} project builds and runs without errors",
        "All listed features are fully implemented with no stubs",
        "No placeholder comments or TODOs remain in the final code",
    ]
    if any(k in r for k in ["offline", "hive", "sqlite"]):
        criteria.append("Data persists correctly between app restarts")
    if "test" in r:
        criteria.append("All widget / unit tests pass")
    if "dark" in r:
        criteria.append("Dark and light themes both render correctly")
    if "i18n" in r or "intl" in r or "vi" in r:
        criteria.append("All localisation keys exist in every .arb file")

    complexity = "complex" if len(request) > 300 else "medium" if len(request) > 100 else "simple"

    return {
        "client_name":           client,
        "exec_summary":          (
            f"Build a {framework} application as specified in the client request. "
            f"The system will follow {domain} best practices with full feature implementation."
        ),
        "user_stories":          stories,
        "acceptance_criteria":   criteria,
        "tech_stack":            [framework],
        "estimated_complexity":  complexity,
        "key_risks":             ["LLM may require multiple iterations for complex UI"],
        "out_of_scope":          ["Backend server (unless requested)", "App Store submission"],
    }

def _call_llm_for_brief(
    request:    str,
    domain:     str,
    framework:  str,
    language:   str,
    output_dir: str,
) -> dict:
    prompt = _INTAKE_PROMPT.format(
        request=request[:1200],
        domain=domain,
        framework=framework,
        language=language,
        output_dir=output_dir,
    )

    if _SWITCH_OK:
        switch_for_agent("intake")

    if _LMS_OK:
        try:
            resp = call_lm_studio_direct(
                prompt=prompt,
                system=_INTAKE_SYSTEM,
                temperature=0.1,
                max_tokens=900,
                timeout=90,
                model=_INTAKE_LMS_MODEL,
            )
            result = _parse_json_from_raw(resp.get("content", ""))
            if result.get("user_stories"):
                return result
        except Exception as e:
            if console:
                console.print(f"  [dim]⚠️ LM Studio intake: {e} — trying Ollama[/dim]")

    if _OLLAMA_OK:
        try:
            raw = ollama_generate(
                model=_INTAKE_OLLAMA_MODEL,
                prompt=prompt,
                system=_INTAKE_SYSTEM,
                temperature=0.1,
                max_tokens=900,
                timeout=90,
            )
            result = _parse_json_from_raw(raw)
            if result.get("user_stories"):
                return result
        except Exception as e:
            if console:
                console.print(f"  [yellow]⚠️ Ollama intake failed: {e} — using rule-based[/yellow]")

    return _rule_based_brief(request, framework, domain)

def _display_intake(
    brief: dict,
    team: List[str],
    sprints: int,
    duration_s: float,
) -> None:
    if not _RICH or not console:
        _display_plain(brief, team, sprints)
        return

    now        = datetime.now().strftime("%Y-%m-%d %H:%M")
    client     = brief.get("client_name", "Client")
    summary    = brief.get("exec_summary", "")
    stories    = brief.get("user_stories", [])
    criteria   = brief.get("acceptance_criteria", [])
    stack      = brief.get("tech_stack", [])
    risks      = brief.get("key_risks", [])
    complexity = brief.get("estimated_complexity", "medium")
    oos        = brief.get("out_of_scope", [])

    complexity_colour = {
        "simple": "green", "medium": "yellow", "complex": "red"
    }.get(complexity, "yellow")

    console.print()
    console.print(Panel(
        Text.assemble(
            ("🏢  FREE-MULTIAGENT-AI  ",  "bold white"),
            ("│  ",                       "dim"),
            ("Client Intake Meeting\n",   "bold cyan"),
            ("👤  Sarah Chen",            "cyan"),
            ("  •  ",                     "dim"),
            ("Senior Business Analyst\n", "white"),
            ("📅  ", "dim"), (now, "dim"),
            ("  │  Complexity: ",         "dim"),
            (complexity.upper(),          f"bold {complexity_colour}"),
            (f"  │  {sprints} Sprint{'s' if sprints > 1 else ''}", "dim"),
        ),
        border_style="cyan",
        padding=(0, 2),
    ))

    console.print(Panel(
        f"[bold white]📋 Project:[/bold white] [cyan]{client}[/cyan]\n\n"
        f"[dim]{summary}[/dim]\n\n"
        f"[bold]Tech Stack:[/bold] [green]{', '.join(stack)}[/green]",
        title="[bold]Executive Summary[/bold]",
        border_style="blue",
        padding=(0, 2),
    ))

    lines: List[str] = []
    lines.append("[bold yellow]📌 User Stories[/bold yellow]")
    for s in stories:
        lines.append(f"  [green]✓[/green] {s}")

    lines += ["", "[bold yellow]✅ Acceptance Criteria[/bold yellow]"]
    for c in criteria:
        lines.append(f"  [cyan]•[/cyan] {c}")

    if risks:
        lines += ["", "[bold yellow]⚠️  Key Risks[/bold yellow]"]
        for r in risks[:3]:
            lines.append(f"  [red]![/red] {r}")

    if oos:
        lines += ["", "[bold yellow]🚫 Out of Scope[/bold yellow]"]
        for o in oos[:3]:
            lines.append(f"  [dim]✗ {o}[/dim]")

    console.print(Panel(
        "\n".join(lines),
        title="[bold]Requirements[/bold]",
        border_style="yellow",
        padding=(0, 2),
    ))

    sprint_lines: List[str] = []
    for i in range(sprints):
        if i == 0:
            sprint_lines.append(
                f"  [bold cyan]Sprint {i+1}[/bold cyan]  "
                f"[dim]intake → router → product → architect → design → planner[/dim]"
            )
        elif i == sprints - 1:
            sprint_lines.append(
                f"  [bold cyan]Sprint {i+1}[/bold cyan]  "
                f"[dim]coder → self_eval → validate → qa → review → security → doc[/dim]"
            )
        else:
            sprint_lines.append(
                f"  [bold cyan]Sprint {i+1}[/bold cyan]  "
                f"[dim]coder → self_eval → validate → debugger loop[/dim]"
            )

    sprint_lines += [
        "",
        "  [bold white]Full pipeline:[/bold white]  [dim]initake → router → product "
        "→ architect → design → planner → coder → self_eval "
        "→ validate → qa → review → security → doc[/dim]",
    ]

    console.print(Panel(
        "\n".join(sprint_lines),
        title=f"[bold]📅 Sprint Plan ({sprints} Sprint{'s' if sprints > 1 else ''})[/bold]",
        border_style="green",
        padding=(0, 2),
    ))

    console.print(
        f"  [dim]✅  Intake complete in {duration_s:.1f}s  "
        f"({_INTAKE_LMS_MODEL})  →  handing off to Product Manager[/dim]\n"
    )

def _display_plain(brief: dict, team: List[str], sprints: int) -> None:
    print(f"\n{'='*60}")
    print(f"  🏢  CLIENT INTAKE — {brief.get('client_name','Client')}")
    print(f"{'='*60}")
    print(f"  {brief.get('exec_summary','')}")
    print(f"\n  User Stories ({len(brief.get('user_stories',[]))}):")
    for s in brief.get("user_stories", []):
        print(f"    ✓ {s}")
    print(f"\n  Team:    {', '.join(team)}")
    print(f"  Sprints: {sprints}")
    print(f"{'='*60}\n")

# ─────────────────────────────────────────────────────────────
# MAIN NODE
# ─────────────────────────────────────────────────────────────

def intake_node(state: Any) -> dict:
    from core.model_manager import release_agent_slot
    cfg        = state.get("agent_config")
    agent_name = cfg.agent_name if cfg else "intake_agent"

    # NEW: state key audit
    unknown = validate_state_keys(state)
    if unknown:
        log.warning("Unknown state keys detected at intake: %s", unknown)


    try:
        """
        LangGraph node — always runs FIRST.

        Simulates the IT company client intake meeting.
        Produces a structured ProjectBrief injected into state so
        every downstream node (product, architect, planner, coder)
        has full BA context before making any decisions.
        """
        t0 = time.time()

        request    = (state.get("request")    or "").strip()
        output_dir = (state.get("output_dir") or "")

        # Guard — don't re-run on pipeline resume
        if state.get("intake_complete"):
            return {}

        # ── Role detection (canonical source) ─────────────────────
        role_state: dict = {}
        if _ROLE_DETECTOR_OK:
            try:
                role_state = build_state_update(request)
            except Exception as e:
                if console:
                    console.print(f"  [yellow]⚠️ Role detector failed: {e}[/yellow]")

        domain     = role_state.get("domain", state.get("domain", "strategy"))
        framework  = state.get("framework", "Unknown")
        language   = state.get("language", "")
        complexity = role_state.get("complexity_score", "medium")

        # ── Load smallest thinking model for intake ───────────────
        if _SWITCH_OK:
            switch_for_agent("intake")

        prog = NodeProgress("intake", f"intake → {_INTAKE_LMS_MODEL}")
        prog.start()

        brief: dict = {}
        try:
            brief = _call_llm_for_brief(
                request=request,
                domain=domain,
                framework=framework,
                language=language,
                output_dir=output_dir,
            )
            if not brief or not brief.get("user_stories"):
                brief = _rule_based_brief(request, framework, domain)
        finally:
            prog.stop()

        # ── Team selection ────────────────────────────────────────
        # 1. Prefer role_detector's suggested_team if present.
        team = role_state.get("suggested_team")
        # 2. Fallback to domain-based presets (includes aws_backend/serverless).
        if not team:
            team = _TEAM_MAP.get(domain, ["senior_fullstack"])
        # 3. Final safety fallback.
        if not team:
            team = ["senior_fullstack"]

        # ── Sprint estimate ───────────────────────────────────────
        sprints = _estimate_sprints(request, brief.get("estimated_complexity", complexity))

        duration = time.time() - t0
        _display_intake(brief, team, sprints, duration)

        # ── Build Project object for state["project"] ─────────────
        project = Project(
            name=brief.get("client_name", "Client"),
            client_name=brief.get("client_name", "Client"),
            description=request,
            origin="client",
            status="intake",
            metadata={
                "exec_summary": brief.get("exec_summary", ""),
                "estimated_complexity": brief.get("estimated_complexity", complexity),
                "tech_stack": brief.get("tech_stack", []),
            },
        )

        # ── Build rich context for downstream nodes ───────────────
        stories_text  = "\n".join(f"  - {s}" for s in brief.get("user_stories", []))
        criteria_text = "\n".join(f"  - {c}" for c in brief.get("acceptance_criteria", []))
        risks_text    = "\n".join(f"  - {r}" for r in brief.get("key_risks", []))
        oos_text      = "\n".join(f"  - {o}" for o in brief.get("out_of_scope", []))

        enriched_context = (
            "\n\n"
            "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━\n"
            "CLIENT INTAKE BRIEF  (Senior BA — Sarah Chen)\n"
            "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━\n"
            f"Client:      {brief.get('client_name', 'Client')}\n"
            f"Summary:     {brief.get('exec_summary', '')}\n"
            f"Complexity:  {brief.get('estimated_complexity', 'medium')}\n"
            f"Tech Stack:  {', '.join(brief.get('tech_stack', [framework]))}\n"
            f"\nUSER STORIES:\n{stories_text}"
            f"\n\nACCEPTANCE CRITERIA:\n{criteria_text}"
            f"\n\nKEY RISKS:\n{risks_text}"
            f"\n\nOUT OF SCOPE:\n{oos_text}\n"
            "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━"
        )

        # RL logging (unchanged)
        try:
            from core.run_logger import NodeExperienceLogger
            NodeExperienceLogger.record(
                run_id           = state.get("run_id", ""),
                node             = "intake",
                model            = _INTAKE_LMS_MODEL,
                prompt           = _INTAKE_PROMPT.format(
                                    request=request[:200], domain=domain,
                                    framework=framework, language=language,
                                    output_dir=output_dir),
                response         = str(brief),
                domain           = domain,
                category         = role_state.get("request_category", domain),
                persona          = "business_analyst",
                inference_time_s = duration,
            )
        except Exception:
            pass

        return {
            # Core brief fields
            "project_brief":       str(brief),
            "user_stories":        brief.get("user_stories",        []),
            "acceptance_criteria": brief.get("acceptance_criteria", []),
            "client_name":         brief.get("client_name",         "Client"),
            "intake_summary":      brief.get("exec_summary",        ""),
            "complexity":          brief.get("estimated_complexity", complexity),

            # Downstream context
            "intake_context":      enriched_context,

            # Team from detector / presets
            "suggested_team":      team,
            "assigned_team":       team,

            # Sprint tracking
            "sprint_count":        sprints,
            "current_sprint":      1,
            "intake_complete":     True,

            # NEW: Project object for Phase 1 task engine
            "project":             project.to_dict(),

            # Merge role detection fields
            **role_state,

            # Override current agent for display
            "current_agent":       "business_analyst",
        }
    finally:
        release_agent_slot(agent_name)


__all__ = ["intake_node"]
