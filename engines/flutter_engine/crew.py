# ============================================================
# engines/flutter_engine/crew.py — v3
# Changes from v2:
# 1. FAST MODE added — simple complexity skips architect entirely
#    simple:   planner → coder → debugger          (3 agents)
#    moderate: architect → planner → coder → debugger → reviewer (5 agents)
#    complex:  all 7 agents
# 2. complexity auto-upgrade guard removed — was forcing moderate→complex
# 3. Debugger max_iter=3 injected via agent max_iter param
# 4. flutter pub get cache — skips if pubspec.lock is current
# 5. Crew max_rpm=4 added — prevents LLM rate hammering on local models
# 6. temperature lowered to 0.05 for coder/debugger — less hallucination
# 7. researcher removed entirely — never needed for code tasks
# ============================================================
from __future__ import annotations


import os
import subprocess
import time
from pathlib import Path


from rich.console import Console


console = Console()


try:
    from crewai import Agent, Crew, LLM, Process, Task
    CREWAI_OK = True
except ImportError:
    CREWAI_OK = False



# ── Late imports ──────────────────────────────────────────────


def _import_deps():
    from core.config import (
        OLLAMA_BASE_URL, LM_STUDIO_BASE_URL,
        LM_STUDIO_API_KEY, AGENT_MODEL_MAP,
        MODEL_PROFILES, get_model_profile,
    )
    from core.utils      import extract_json, sanitize_package_name, log_to_file
    from core.file_utils import count_flutter_errors, build_summaries
    from tools            import get_tools_for_agent, set_project_path
    from core.progress_display import NodeProgress
    from core.project_detector import ProjectProfile
    from meta_orchestrator.tasks            import create_tasks

    return (
        OLLAMA_BASE_URL, LM_STUDIO_BASE_URL, LM_STUDIO_API_KEY,
        AGENT_MODEL_MAP, MODEL_PROFILES, get_model_profile,
        get_tools_for_agent, set_project_path,
        NodeProgress, ProjectProfile, create_tasks,
        extract_json, sanitize_package_name, log_to_file,
        count_flutter_errors, build_summaries,
    )


# ── LLM factory ───────────────────────────────────────────────


def _llm(agent_name: str, temperature: float | None = None):
    if not CREWAI_OK:
        return None

    from core.config import get_model_profile, OLLAMA_BASE_URL, \
                            LM_STUDIO_BASE_URL, LM_STUDIO_API_KEY

    profile = get_model_profile(agent_name)
    backend = profile["backend"]
    path    = profile["path"]
    ctx     = profile["ctx"]

    # Code agents get very low temperature — reduces hallucination
    _CODER_AGENTS = {"coder", "debugger", "tester", "security", "heavy_coder"}
    temp = temperature if temperature is not None else (
        0.05 if agent_name in _CODER_AGENTS else 0.1
    )

    if backend == "ollama":
        return LLM(
            model       = f"ollama/{path}",
            base_url    = OLLAMA_BASE_URL,
            api_key     = "ollama",
            temperature = temp,
            num_ctx     = ctx,
        )

    return LLM(
        model       = f"openai/{path}",
        base_url    = f"{LM_STUDIO_BASE_URL}/v1",
        api_key     = LM_STUDIO_API_KEY,
        temperature = temp,
        max_tokens  = ctx,
    )


# ── pub get cache ─────────────────────────────────────────────


def _pub_get_if_needed(output_dir: str) -> str:
    """
    Run flutter pub get only if pubspec.yaml is newer than pubspec.lock.
    Saves 15-30s per run on repeated builds.
    """
    lock = os.path.join(output_dir, "pubspec.lock")
    spec = os.path.join(output_dir, "pubspec.yaml")

    if os.path.exists(lock) and os.path.exists(spec):
        if os.path.getmtime(spec) < os.path.getmtime(lock):
            console.print("  ⚡ [dim]flutter pub get skipped — pubspec.lock is current[/dim]")
            return "skipped"

    console.print("  ⏳ [dim]Running flutter pub get...[/dim]")
    result = subprocess.run(
        ["flutter", "pub", "get"],
        cwd=output_dir, capture_output=True, text=True, timeout=120,
    )
    out = result.stdout + result.stderr
    if "Got dependencies" in out or result.returncode == 0:
        console.print("  ✅ [green]flutter pub get succeeded[/green]")
        return "ok"
    console.print(f"  ⚠️  [yellow]flutter pub get issues: {out[:200]}[/yellow]")
    return "warn"


# ── Agent factory ─────────────────────────────────────────────


def _make_agents(
    fw:         str,
    zero:       str,
    output_dir: str,
    complexity: str,
    mode:       str,
) -> dict[str, Agent]:
    """
    Agent set by complexity + mode:

    debug/fix (any complexity):
        coder → debugger   (2 agents, fastest possible)

    simple + new/feature:
        planner → coder → debugger   (3 agents, ~15-25 min)

    moderate + new/feature:
        architect → planner → coder → debugger → reviewer   (5 agents, ~35-50 min)

    complex + new/feature:
        architect → planner → coder → debugger → reviewer → tester → security → documenter
        (8 agents, ~60-80 min)
    """
    (_, _, _, _, _, _, get_tools_for_agent, set_project_path, *_) = _import_deps()
    set_project_path(output_dir)

    # ── debug/fix: bare minimum ───────────────────────────────
    if mode in ("debug", "fix"):
        return {
            "coder": Agent(
                role     = f"{fw} Developer",
                goal     = f"Fix all issues. Achieve: {zero}. No TODOs.",
                backstory= f"Production {fw} specialist. Never writes placeholder code.",
                llm      = _llm("coder"),
                tools    = get_tools_for_agent("coder"),
                verbose  = True,
                allow_delegation = False,
                max_iter = 5,
            ),
            "debugger": Agent(
                role     = "Debug Engineer",
                goal     = f"Achieve: {zero}. Stop after 3 fix attempts.",
                backstory= "Flutter debugging specialist. Stops at 3 iterations max.",
                llm      = _llm("debugger"),
                tools    = get_tools_for_agent("debugger"),
                verbose  = True,
                allow_delegation = False,
                max_iter = 3,   # ← hard cap: 3 attempts max
            ),
        }

    # ── Core agents — always present for new/feature ──────────
    agents: dict[str, Agent] = {}

    # Architect — skip for simple mode (saves ~10-15 min)
    if complexity in ("moderate", "complex"):
        agents["architect"] = Agent(
            role     = f"{fw} Architect",
            goal     = "Produce concise architecture plan. TEXT OUTPUT ONLY. Max 200 words.",
            backstory= f"Senior {fw} engineer with 10 years production experience.",
            llm      = _llm("architect"),
            tools    = get_tools_for_agent("architect"),
            verbose  = True,
            allow_delegation = False,
            max_iter = 2,
        )

    # Planner — always present
    agents["planner"] = Agent(
        role     = f"{fw} Planner",
        goal     = "Produce PUBSPEC_DEPS + FILES sections only. Max 200 words.",
        backstory= f"Expert {fw} project planner.",
        llm      = _llm("planner"),
        tools    = get_tools_for_agent("planner"),
        verbose  = True,
        allow_delegation = False,
        max_iter = 2,
    )

    # Coder — always present
    agents["coder"] = Agent(
        role     = f"{fw} Developer",
        goal     = "Implement every file with production code — ZERO TODOs.",
        backstory= f"Production {fw} specialist. Never writes placeholder code.",
        llm      = _llm("coder"),
        tools    = get_tools_for_agent("coder"),
        verbose  = True,
        allow_delegation = False,
        max_iter = 8,
    )

    # Debugger — always present, capped at 3 iterations
    agents["debugger"] = Agent(
        role     = "Debug Engineer",
        goal     = f"Achieve: {zero}. Stop after 3 fix attempts — report remaining errors.",
        backstory= "Flutter debugging specialist. Hard stops at 3 iterations.",
        llm      = _llm("debugger"),
        tools    = get_tools_for_agent("debugger"),
        verbose  = True,
        allow_delegation = False,
        max_iter = 3,   # ← THIS is what stops the 96-min debug loop
    )

    # Reviewer — moderate + complex only
    if complexity in ("moderate", "complex"):
        agents["reviewer"] = Agent(
            role     = "Code Quality Reviewer",
            goal     = (
                'Review code quality. Return ONLY valid JSON: '
                '{"quality_score": int, "notes": str, "passed": bool}'
            ),
            backstory= "Senior Flutter reviewer. Outputs JSON only.",
            llm      = _llm("reviewer"),
            tools    = get_tools_for_agent("reviewer"),
            verbose  = True,
            allow_delegation = False,
            max_iter = 2,
        )

    # Tester — complex only
    if complexity == "complex":
        agents["tester"] = Agent(
            role     = "Flutter Tester",
            goal     = "Write widget tests. Ensure flutter test passes.",
            backstory= "Flutter testing specialist. Uses findsOneWidget.",
            llm      = _llm("tester"),
            tools    = get_tools_for_agent("tester"),
            verbose  = True,
            allow_delegation = False,
            max_iter = 3,
        )

    # Security + Documenter — complex only
    if complexity == "complex":
        agents["security"] = Agent(
            role     = "Security Auditor",
            goal     = "Find and fix CRITICAL + HIGH issues. Score ≥ 8/10.",
            backstory= "Flutter security specialist.",
            llm      = _llm("security"),
            tools    = get_tools_for_agent("security"),
            verbose  = True,
            allow_delegation = False,
            max_iter = 2,
        )
        agents["documenter"] = Agent(
            role     = "Technical Writer",
            goal     = "Write complete README.md — no placeholders, no TODOs.",
            backstory= "Technical writer who knows Flutter stack deeply.",
            llm      = _llm("documenter"),
            tools    = get_tools_for_agent("documenter"),
            verbose  = True,
            allow_delegation = False,
            max_iter = 2,
        )

    return agents


# ── Main entry point ──────────────────────────────────────────


def run_flutter_crew(
    request:    str,
    complexity: str,
    output_dir: str,
    profile=None,
    mode:       str = "new",
) -> dict:
    if not CREWAI_OK:
        console.print("[red]crewai not installed → pip install crewai crewai-tools[/red]")
        return {"done": False, "errors": ["crewai not installed"]}

    (OLLAMA_BASE_URL, LM_STUDIO_BASE_URL, LM_STUDIO_API_KEY,
     AGENT_MODEL_MAP, MODEL_PROFILES, get_model_profile,
     get_tools_for_agent, set_project_path,
     NodeProgress, ProjectProfile, create_tasks,
     extract_json, sanitize_package_name, log_to_file,
     count_flutter_errors, build_summaries) = _import_deps()

    fw   = profile.framework      if profile else "Flutter"
    zero = profile.zero_condition  if profile else "ZERO flutter analyze errors"
    inst = profile.install_cmd    if profile else "flutter pub get"
    val  = profile.validate_cmd   if profile else "flutter analyze"
    tst  = profile.test_cmd       if profile else "flutter test"

    pkg_name = getattr(profile, "package_name", None) or \
               sanitize_package_name(request)

    if profile:
        profile.output_dir = output_dir

    set_project_path(output_dir)
    log_to_file(f"run_flutter_crew: mode={mode} complexity={complexity} dir={output_dir}")

    # ── Pre-flight: pub get with cache ────────────────────────
    _pub_get_if_needed(output_dir)

    # ── Log pipeline shape ────────────────────────────────────
    _AGENT_COUNT = {
        "debug": 2, "fix": 2,
        "simple": 3, "moderate": 5, "complex": 8,
    }
    expected = _AGENT_COUNT.get(mode if mode in ("debug","fix") else complexity, 5)
    console.print(
        f"\n  🚀 [bold cyan]Pipeline: {complexity.upper()} mode "
        f"→ {expected} agents[/bold cyan]\n"
    )

    # ── Build agents ──────────────────────────────────────────
    with NodeProgress("router", "planner"):
        agents = _make_agents(fw, zero, output_dir, complexity, mode)

    # ── Build tasks ───────────────────────────────────────────
    tasks: list[Task] = create_tasks(
        mode         = mode,
        request      = request,
        profile      = profile,
        agents       = agents,
        p            = profile,
        package_name = pkg_name,
    )

    if not tasks:
        return {"done": False, "errors": ["No tasks generated — check mode/profile"]}

    # ── Run Crew ──────────────────────────────────────────────
    crew = Crew(
        agents   = list(agents.values()),
        tasks    = tasks,
        process  = Process.sequential,
        verbose  = True,
        max_rpm  = 4,   # ← prevents hammering local LLM server
    )

    start  = time.time()
    output = crew.kickoff()

    # ── Parse quality score ───────────────────────────────────
    quality_score = 0
    review_notes  = ""
    passed        = False

    raw  = str(output) if output else ""
    data = extract_json(raw)
    if data:
        quality_score = int(data.get("quality_score", 0))
        review_notes  = str(data.get("notes", ""))
        passed        = bool(data.get("passed", False))

    if not passed and quality_score == 0:
        analyze_result = subprocess.run(
            ["flutter", "analyze"],
            cwd=output_dir, capture_output=True, text=True, timeout=60,
        )
        analyze_out = analyze_result.stdout + analyze_result.stderr
        err_count   = count_flutter_errors(analyze_out)
        passed        = (err_count == 0)
        quality_score = 8 if passed else 4
        review_notes  = f"flutter analyze: {err_count} error(s)"

    # ── Collect files ─────────────────────────────────────────
    files_written: list[str] = []
    skip_dirs = {".dart_tool", "build", ".git", "__pycache__"}
    for root, dirs, fs in os.walk(output_dir):
        dirs[:] = [d for d in dirs if d not in skip_dirs]
        for f in fs:
            files_written.append(os.path.join(root, f))

    elapsed = time.time() - start
    done    = passed or quality_score >= 7

    log_to_file(
        f"crew finished: done={done} score={quality_score} "
        f"files={len(files_written)} elapsed={elapsed:.1f}s"
    )

    if done:
        build_status = "clean"
    elif quality_score >= 5:
        build_status = "review_needed"
    else:
        build_status = "failed"

    errors: list[str] = []
    if not done:
        if quality_score < 7:
            errors.append(f"Quality score {quality_score}/10 below threshold")
        if review_notes:
            errors.append(review_notes)

    return {
        "done":          done,
        "quality_score": quality_score,
        "review_notes":  review_notes,
        "files_written": files_written,
        "build_status":  build_status,
        "errors":        errors,
        "iteration":     1,
        "elapsed_secs":  elapsed,
        "package_name":  pkg_name,
        "output_dir":    output_dir,
    }
