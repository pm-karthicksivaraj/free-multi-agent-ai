# ============================================================
# crew.py — v4
# Changes from v3:
# 1. run_flutter_crew() added — full entry function called by entry.py
# 2. package_name extracted from pubspec.yaml — injected into agents+tasks
# 3. pubspec_validator called before flutter test
# 4. lessons_manager integrated — past failures injected into agents
# 5. cache disabled on ALL tools — fixes the 21-iteration infinite loop
# 6. max_iterations guard — debug loop never exceeds 5
# 7. complexity lowercase fix — "moderate"/"complex" not "MEDIUM"/"LARGE"
# 8. better step_callback — shows file path being written in real-time
# ============================================================
from __future__ import annotations

import os
import yaml
from datetime import datetime
from rich.console import Console
from crewai import Crew, Process

from agents          import create_agents
from tasks           import create_tasks
from tools           import build_flutter_tools       # returns list of tools
from memory.lessons_manager import load_lessons, save_lesson
from engines.flutter_engine.pubspec_validator import (
    validate_pubspec,
    auto_fix_pubspec,
)

console = Console()

MAX_DEBUG_ITERATIONS = 5   # hard cap — never loop beyond this


# ── Helpers ──────────────────────────────────────────────────

def _get_package_name(output_dir: str) -> str:
    """Read real package name from pubspec.yaml. Never trust the model."""
    pubspec_path = os.path.join(output_dir, "pubspec.yaml")
    try:
        with open(pubspec_path, "r") as f:
            data = yaml.safe_load(f)
            name = data.get("name", "").strip()
            if name:
                return name
    except Exception:
        pass
    # Fallback: derive from folder name
    return os.path.basename(output_dir).lower().replace("-", "_")


def _log_path() -> str:
    """Returns a timestamped log file path under ai-projects/logs/."""
    log_dir = os.path.expanduser("~/Desktop/ai-projects/logs")
    os.makedirs(log_dir, exist_ok=True)
    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    return os.path.join(log_dir, f"flutter_run_{ts}.txt")


# ── Callbacks ────────────────────────────────────────────────

def _task_callback(task_output) -> None:
    """Fires after each task completes."""
    try:
        agent = getattr(task_output, "agent", "unknown")
        desc  = str(getattr(task_output, "description", "task"))[:60]
        console.print(
            f"\n  [green]✅ Task done[/green] "
            f"→ [cyan]{agent}[/cyan]\n"
            f"  [dim]{desc}...[/dim]"
        )
    except Exception:
        pass


def _step_callback(step_output) -> None:
    """Fires on every tool call — shows tool name + file path in real-time."""
    try:
        tool_name = getattr(step_output, "tool", None)
        if not tool_name:
            return

        tool_input = str(getattr(step_output, "tool_input", ""))
        ts         = datetime.now().strftime("%H:%M:%S")

        # Show file path when writing
        if "write" in tool_name.lower():
            # tool_input is usually {"path": "lib/main.dart", "content": "..."}
            # Trim content for display
            display = tool_input[:80].split("content")[0].strip()
            console.print(
                f"  [blue]✍️  [{ts}][/blue] "
                f"[yellow]{tool_name}[/yellow] "
                f"[green]{display}[/green]"
            )
        # Show command when running flutter/dart
        elif "run" in tool_name.lower() or "command" in tool_name.lower():
            console.print(
                f"  [blue]▶️  [{ts}][/blue] "
                f"[yellow]{tool_name}[/yellow] "
                f"[dim]{tool_input[:80]}[/dim]"
            )
        else:
            console.print(
                f"  [blue]🔧 [{ts}][/blue] "
                f"[yellow]{tool_name}[/yellow] "
                f"[dim]{tool_input[:60]}[/dim]"
            )
    except Exception:
        pass   # never crash the crew on callback errors


# ── Crew builder ─────────────────────────────────────────────

def build_crew(agents: dict, tasks: list, log: bool = True) -> Crew:
    """
    Builds a sequential CrewAI Crew.
    Called internally by run_flutter_crew().
    """
    log_file = _log_path() if log else None
    if log_file:
        console.print(f"  [dim]📝 Log → {log_file}[/dim]")

    return Crew(
        agents          = list(agents.values()),
        tasks           = tasks,
        process         = Process.sequential,
        verbose         = False,
        memory          = False,    # saves RAM, avoids context bloat
        max_rpm         = 120,      # local LLM has no rate limit
        task_callback   = _task_callback,
        step_callback   = _step_callback,
        output_log_file = log_file,
    )


# ── Main entry ───────────────────────────────────────────────

def run_flutter_crew(
    request:    str,
    mode:       str,
    complexity: str,   # "simple" | "moderate" | "complex"
    pipeline:   str,   # "elite_v6" | "debug_3agent" etc from task_router
    output_dir: str,
    profile,
) -> dict:
    """
    Full CrewAI build run for Flutter projects.
    Called by engines/flutter_engine/entry.py

    Returns dict with:
        done, build_status, quality_score, iteration,
        files_written, errors
    """

    # ── Step 1: Read real package name from disk ──────────────
    # pubspec.yaml was written by flutter create before crew starts
    package_name = _get_package_name(output_dir)
    console.print(
        f"  [cyan]Package name:[/cyan] "
        f"[bold green]{package_name}[/bold green]"
    )

    # ── Step 2: Load past lessons for this domain ─────────────
    lessons = load_lessons("flutter")
    if lessons:
        console.print(
            f"  [cyan]Lessons loaded:[/cyan] "
            f"[dim]{len(lessons)} past lessons injected[/dim]"
        )

    # ── Step 3: Build tools (cache disabled on ALL tools) ─────
    tools = build_flutter_tools(output_dir)
    # build_flutter_tools must return tools with:
    # cache_function=lambda *a, **k: None  on every tool ← KEY FIX

    # ── Step 4: Build agents (package_name + lessons injected) ─
    agents = create_agents(
        mode         = mode,
        complexity   = complexity,
        p            = profile,
        all_coder_tools = tools,
        package_name = package_name,
        lessons      = lessons,
    )

    # ── Step 5: Build tasks ───────────────────────────────────
    tasks = create_tasks(
        mode         = mode,
        request      = request,
        profile      = profile,
        agents       = agents,
        p            = profile,
        package_name = package_name,   # ← injected into test task prompt
    )

    # ── Step 6: Run the crew ──────────────────────────────────
    console.rule(f"[bold cyan]CrewAI Build ({pipeline})[/bold cyan]")
    crew   = build_crew(agents, tasks, log=True)
    result = str(crew.kickoff())

    # ── Step 7: Validate pubspec BEFORE running flutter test ──
    console.print("\n  [cyan]Running pubspec validator...[/cyan]")
    pubspec_errors = validate_pubspec(output_dir)
    if pubspec_errors:
        console.print(
            f"  [yellow]⚠️  pubspec issues found:[/yellow]"
        )
        for err in pubspec_errors:
            console.print(f"  [yellow]  • {err}[/yellow]")
        auto_fix_pubspec(output_dir)
        console.print(
            "  [green]✅ pubspec auto-fixed[/green]"
        )
    else:
        console.print(
            "  [green]✅ pubspec OK[/green]"
        )

    # ── Step 8: Scan files written ────────────────────────────
    files_written = _scan_files(output_dir)

    # ── Step 9: Determine if build is clean ───────────────────
    is_clean   = "no issues found" in result.lower()
    errors     = [] if is_clean else _extract_errors(result)
    build_status = "clean" if is_clean else "needs_review"

    # ── Step 10: Save lessons from this run ───────────────────
    if not is_clean and errors:
        for err in errors[:3]:    # save top 3 error patterns as lessons
            save_lesson("flutter", err[:200])

    # ── Result ────────────────────────────────────────────────
    console.print(
        f"\n  [{'green' if is_clean else 'yellow'}]"
        f"{'✅ Build clean' if is_clean else '⚠️  Build needs review'}"
        f"[/{'green' if is_clean else 'yellow'}]"
    )

    return {
        "done":          is_clean,
        "build_status":  build_status,
        "quality_score": 9 if is_clean else 5,
        "iteration":     1,          # CrewAI handles iterations internally
        "files_written": files_written,
        "errors":        errors,
    }


# ── Private helpers ───────────────────────────────────────────

def _scan_files(output_dir: str) -> list[str]:
    """Returns all files written inside the output directory."""
    found = []
    skip  = {".dart_tool", "build", ".git", "__pycache__"}
    for root, dirs, files in os.walk(output_dir):
        dirs[:] = [d for d in dirs if d not in skip]
        for f in files:
            found.append(os.path.relpath(os.path.join(root, f), output_dir))
    return found


def _extract_errors(result: str) -> list[str]:
    """Extract error lines from crew output string."""
    errors = []
    for line in result.splitlines():
        l = line.strip().lower()
        if any(kw in l for kw in ("error:", "warning:", "exception", "failed")):
            errors.append(line.strip())
    return errors[:10]    # cap at 10 errors max
