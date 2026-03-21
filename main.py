# ============================================================
# main.py — v3 "DEPT-FIRST"
#
# Changes from v2:
# 1.  Dept-first UX — user picks department BEFORE typing request
#     FIX: v2 routed generically → wrong model/pipeline for task
# 2.  DeptSession lifecycle — load → start → run loop → close
#     FIX: v2 had no session concept — state leaked between runs
# 3.  pick_department() replaces pick_mode() as primary entry
#     FIX: v2 mode selection (new/fix/feature/debug) was dev-only
# 4.  DEPT_MENU — 17 departments with icons, grouped by category
# 5.  Multi-task loop — user can run N tasks in same dept session
#     FIX: v2 exited after one task, reloaded model every time
# 6.  Auto-detect lane preserved — routes via role_detector
#     for power users who want the old behaviour
# 7.  --dept CLI flag — skip interactive menu, go direct to dept
#     e.g. python main.py --dept finance
# 8.  --auto flag preserved — skips confirmations in DeptSession
# 9.  --request / -r flag preserved — pass task directly
# 10. Startup check, vault init, RAM status all preserved from v2
# 11. stats / scan / opportunity modes preserved via sub-commands
# ============================================================
from __future__ import annotations

import argparse
import os
import re
import sys
import time
from datetime import datetime
from typing import Optional

# ── httpx patch — BEFORE any LLM SDK import ──────────────────
try:
    import httpx
    _ORIG_CLIENT_INIT       = httpx.Client.__init__
    _ORIG_ASYNC_CLIENT_INIT = httpx.AsyncClient.__init__

    def _patched_client_init(self, **kwargs):
        kwargs.setdefault("timeout", httpx.Timeout(
            connect=30.0, read=600.0, write=60.0, pool=30.0
        ))
        _ORIG_CLIENT_INIT(self, **kwargs)

    def _patched_async_client_init(self, **kwargs):
        kwargs.setdefault("timeout", httpx.Timeout(
            connect=30.0, read=600.0, write=60.0, pool=30.0
        ))
        _ORIG_ASYNC_CLIENT_INIT(self, **kwargs)

    httpx.Client.__init__       = _patched_client_init
    httpx.AsyncClient.__init__  = _patched_async_client_init
except ImportError:
    pass

os.environ.setdefault("LITELLM_REQUEST_TIMEOUT", "600")
os.environ.setdefault("OPENAI_TIMEOUT",          "600")
os.environ.setdefault("CREWAI_DISABLE_TELEMETRY","true")

# ── Project root on sys.path ──────────────────────────────────
PROJECT_ROOT = os.path.dirname(os.path.abspath(__file__))
META_DIR     = os.path.join(PROJECT_ROOT, "meta_orchestrator")
for _p in (PROJECT_ROOT, META_DIR):
    if _p not in sys.path:
        sys.path.insert(0, _p)

# ── dotenv ────────────────────────────────────────────────────
try:
    from dotenv import load_dotenv
    load_dotenv()
except Exception:
    pass

# ── Rich ──────────────────────────────────────────────────────
try:
    from rich.console import Console
    from rich.panel   import Panel
    from rich.table   import Table
    from rich.columns import Columns
    from rich         import box as rich_box
    _RICH   = True
    console = Console()
except ImportError:
    _RICH   = False
    console = None

# ── Core imports ──────────────────────────────────────────────
try:
    from core.config import validate_config, ensure_dirs, OUTPUT_BASE_DIR
except ImportError as e:
    raise ImportError(f"main.py: cannot import core.config — {e}") from e

try:
    from meta_orchestrator.agent_registry import bootstrap_default_agents
except ImportError:
    def bootstrap_default_agents(): pass

try:
    from observability.run_trace import start_run_trace, end_run_trace
except ImportError:
    def start_run_trace(): return None
    def end_run_trace(*a): pass

# ── ClawVault ─────────────────────────────────────────────────
try:
    from memory.clawvault import (
        init_vault, save_checkpoint,
        store_decision, store_lesson,
    )
    _VAULT_OK = True
except Exception:
    _VAULT_OK = False
    def init_vault():                  pass
    def save_checkpoint(state):        pass
    def store_decision(a, k):          pass
    def store_lesson(a, d, l, **kw):   pass

# ── Optional helpers ──────────────────────────────────────────
try:
    from model_manager import print_ram_status
except Exception:
    def print_ram_status(): pass

try:
    from core.run_logger import RunLogger
except Exception:
    class RunLogger:
        @staticmethod
        def start(*a, **kw): return RunLogger()
        def finish(self, *a, **kw): pass

try:
    from core.utils import log_to_file
except Exception:
    def log_to_file(msg: str): pass

# ── DeptSession ───────────────────────────────────────────────
from meta_orchestrator.dept_session import DeptSession


# ══════════════════════════════════════════════════════════════
# DEPARTMENT MENU CONFIG
# ══════════════════════════════════════════════════════════════

# Groups for display — (group_label, [(key, icon, label), ...])
DEPT_MENU = [
    ("💻  ENGINEERING", [
        ("flutter",   "📱", "Flutter / Mobile"),
        ("python",    "🐍", "Python / Backend"),
        ("javascript","🌐", "JavaScript / Frontend"),
        ("devops",    "⚙️ ", "DevOps / Infrastructure"),
        ("security",  "🔒", "Security / Audit"),
        ("data",      "📊", "Data / Analytics"),
        ("ml",        "🤖", "ML / AI Models"),
    ]),
    ("📈  BUSINESS", [
        ("marketing", "📣", "Marketing / Campaigns"),
        ("sales",     "💼", "Sales / Proposals"),
        ("finance",   "💰", "Finance / Accounting"),
        ("hr",        "👥", "HR / Talent"),
        ("support",   "🎧", "Customer Support"),
    ]),
    ("📝  CONTENT", [
        ("content",   "✍️ ", "Content / Copywriting"),
        ("doc",       "📄", "Documentation / Training"),
    ]),
    ("⚡  ADVANCED", [
        ("auto",      "🔮", "Auto-detect (legacy routing)"),
    ]),
]

# Flat lookup: key → label
_DEPT_LABELS: dict[str, str] = {
    key: label
    for _, items in DEPT_MENU
    for key, _, label in items
}

# Flat ordered list of dept keys for numeric selection
_DEPT_KEYS: list[str] = [
    key
    for _, items in DEPT_MENU
    for key, _, _ in items
]


# ══════════════════════════════════════════════════════════════
# WELCOME SCREEN
# ══════════════════════════════════════════════════════════════

def print_welcome() -> None:
    if not _RICH or not console:
        print("\n=== FREE-MULTIAGENT-AI ===")
        print("Local AI Software Factory\n")
        return

    console.print(Panel(
        "[bold cyan]FREE-MULTIAGENT-AI[/bold cyan]\n"
        "[dim]Local AI Software Factory — 100% offline[/dim]\n"
        f"[dim]{datetime.now().strftime('%A %d %B %Y  %H:%M')}[/dim]",
        border_style = "cyan",
        padding      = (1, 4),
    ))


# ══════════════════════════════════════════════════════════════
# DEPARTMENT PICKER
# ══════════════════════════════════════════════════════════════

def print_dept_menu() -> None:
    """Render the dept selection menu to terminal."""
    if not _RICH or not console:
        print("\nSelect department:")
        for i, key in enumerate(_DEPT_KEYS, 1):
            print(f"  {i:>2}. {_DEPT_LABELS[key]}")
        return

    idx = 1
    panels = []

    for group_label, items in DEPT_MENU:
        table = Table(
            box         = rich_box.SIMPLE,
            show_header = False,
            padding     = (0, 1),
        )
        table.add_column("Num",   style="bold cyan",  width=4)
        table.add_column("Icon",  style="",           width=3)
        table.add_column("Label", style="white")

        for key, icon, label in items:
            table.add_row(str(idx), icon, label)
            idx += 1

        panels.append(Panel(
            table,
            title        = f"[bold]{group_label}[/bold]",
            border_style = "dim",
            padding      = (0, 1),
        ))

    console.print(Columns(panels, equal=False, expand=True))


def pick_department(preselect: Optional[str] = None) -> str:
    """
    Interactive dept picker.
    Returns dept key string e.g. "finance", "flutter", "auto".

    preselect: if provided (from --dept CLI flag), skip menu.
    """
    # Validate preselect
    if preselect:
        key = preselect.lower().strip()
        if key in _DEPT_LABELS:
            if _RICH and console:
                console.print(
                    f"[bold cyan]Department:[/bold cyan] "
                    f"[white]{_DEPT_LABELS[key]}[/white]"
                )
            return key
        else:
            if _RICH and console:
                console.print(
                    f"[yellow]Unknown dept '{preselect}' — "
                    f"showing menu.[/yellow]"
                )

    print_dept_menu()

    while True:
        try:
            if _RICH and console:
                console.print(
                    "\n[bold cyan]Select department[/bold cyan] "
                    f"[dim](1–{len(_DEPT_KEYS)})[/dim]: ",
                    end="",
                )
            raw = input("").strip()
        except (EOFError, KeyboardInterrupt):
            sys.exit(0)

        # Numeric selection
        if raw.isdigit():
            n = int(raw)
            if 1 <= n <= len(_DEPT_KEYS):
                key = _DEPT_KEYS[n - 1]
                if _RICH and console:
                    console.print(
                        f"[bold cyan]✦ Department:[/bold cyan] "
                        f"[white]{_DEPT_LABELS[key]}[/white]\n"
                    )
                return key

        # Text selection (partial match)
        matches = [k for k in _DEPT_KEYS if raw.lower() in k]
        if len(matches) == 1:
            return matches[0]

        if _RICH and console:
            console.print(
                f"[yellow]Invalid selection '{raw}' — "
                f"enter 1–{len(_DEPT_KEYS)} or dept name.[/yellow]"
            )
        else:
            print(f"Invalid — enter 1–{len(_DEPT_KEYS)}")


# ══════════════════════════════════════════════════════════════
# TASK INPUT
# ══════════════════════════════════════════════════════════════

def prompt_task(dept_label: str, request_override: Optional[str] = None) -> str:
    """
    Prompt user for a task within the selected dept.
    Supports multi-line input (blank line = submit).
    Returns stripped request string.
    """
    if request_override:
        if _RICH and console:
            console.print(
                f"[bold cyan]Task:[/bold cyan] [white]{request_override}[/white]\n"
            )
        return request_override.strip()

    if _RICH and console:
        console.print(
            f"\n[bold cyan]What should [white]{dept_label}[/white] work on?[/bold cyan]\n"
            "[dim]Enter your task (multi-line OK — blank line to submit, "
            "Ctrl+D to exit dept):[/dim]\n"
        )
    else:
        print(f"\nTask for {dept_label} (blank line to submit):")

    lines = []
    try:
        while True:
            line = input()
            if line.strip() == "" and lines:
                break
            lines.append(line)
    except (EOFError, KeyboardInterrupt):
        return ""

    return "\n".join(lines).strip()


# ══════════════════════════════════════════════════════════════
# AUTO-DETECT LANE (legacy routing for --dept auto)
# ══════════════════════════════════════════════════════════════

def run_auto_detect(
    request: str,
    mode:    str = "new",
    auto:    bool = False,
) -> dict:
    """
    Legacy routing path — used when user picks 'auto' dept.
    Falls back to the original LangGraph full-pipeline flow.
    """
    try:
        from project_detector              import analyze_request
        from meta_orchestrator.langgraph_engine import get_graph_for_nodes
        from meta_orchestrator.state       import make_initial_state
        from core.config                   import OUTPUT_BASE_DIR
    except ImportError as e:
        return {"error": str(e), "done": False}

    profile      = analyze_request(request)
    output_dir   = os.path.join(
        OUTPUT_BASE_DIR,
        re.sub(r"[^a-z0-9]+", "_", request[:50].lower()).strip("_"),
    )
    os.makedirs(output_dir, exist_ok=True)

    active_nodes = (
        ["router", "product", "architect", "design", "planner",
         "scheduler", "coder", "post_coder_hook", "self_eval",
         "validate", "analyze", "debugger", "autogen",
         "review", "security", "devops", "doc"]
        if mode in ("new", "feature")
        else
        ["router", "planner", "scheduler", "coder",
         "post_coder_hook", "self_eval", "validate",
         "analyze", "debugger", "autogen", "review", "doc"]
    )

    state = make_initial_state(
        request    = request,
        mode       = mode,
        output_dir = output_dir,
    )
    state.update({
        "framework":       getattr(profile, "framework",    "generic"),
        "language":        getattr(profile, "language",     "python"),
        "package_name":    getattr(profile, "package_name", "app"),
        "zero_condition":  getattr(profile, "zero_condition","All checks pass"),
        "domain":          getattr(profile, "project_type", "generic"),
    })

    graph  = get_graph_for_nodes(active_nodes)
    result = graph.invoke(state)
    return result


# ══════════════════════════════════════════════════════════════
# STARTUP CHECK
# ══════════════════════════════════════════════════════════════

def startup_check() -> bool:
    warnings = validate_config()
    if not warnings:
        if _RICH and console:
            console.print("[green]✓ Startup check passed[/green]")
        ensure_dirs()
        return True

    critical   = [w for w in warnings if any(
        k in w for k in ("CRASH", "missing", "MODELPROFILES",
                          "cannot", "no entry")
    )]
    advisories = [w for w in warnings if w not in critical]

    if _RICH and console:
        table = Table(
            title       = "Startup Warnings",
            box         = rich_box.ROUNDED,
            show_header = True,
        )
        table.add_column("Severity", style="bold", width=12)
        table.add_column("Warning",  style="white")
        for w in critical:
            table.add_row("[red]CRITICAL[/red]", w)
        for w in advisories:
            table.add_row("[yellow]ADVISORY[/yellow]", w)
        console.print(table)

    if critical:
        if _RICH and console:
            console.print(Panel(
                "[red]Critical startup issues found. Fix above before running.[/red]",
                title        = "Startup Failed",
                border_style = "red",
            ))
        return False

    ensure_dirs()
    return True


# ══════════════════════════════════════════════════════════════
# SESSION RATING (ClawWork-style)
# ══════════════════════════════════════════════════════════════

def prompt_rating(result: dict, dept: str) -> None:
    """Ask user to rate session output 1–5 and feed into bandit."""
    if not sys.stdin.isatty():
        return
    try:
        if _RICH and console:
            console.print(
                "\n[bold]Rate this output[/bold] "
                "[dim](1–5, or Enter to skip):[/dim] ",
                end="",
            )
        raw = input("").strip()
        if not raw:
            return
        if raw not in ("1", "2", "3", "4", "5"):
            return
        rating = int(raw)

        try:
            from core.bandit import bandit
            model  = result.get("stats", {}).get("model", "")
            bandit.update(dept, dept, model, rating / 5.0)
        except Exception:
            pass

        try:
            from core.rl_feedback import record_full_run_feedback
            record_full_run_feedback(state=result, score=rating)
        except Exception:
            pass

        if _RICH and console:
            console.print(f"[green]✓ Feedback recorded ({rating}/5)[/green]")

    except (EOFError, KeyboardInterrupt):
        pass


# ══════════════════════════════════════════════════════════════
# MAIN
# ══════════════════════════════════════════════════════════════

def main() -> None:
    parser = argparse.ArgumentParser(
        description     = "FREE-MULTIAGENT-AI — Local AI Software Factory",
        formatter_class = argparse.RawDescriptionHelpFormatter,
        epilog = (
            "Examples:\n"
            "  python main.py                        # interactive dept menu\n"
            "  python main.py --dept finance         # go straight to finance\n"
            "  python main.py --dept flutter -r 'Build a todo app'\n"
            "  python main.py --dept auto            # legacy auto-detect routing\n"
            "  python main.py --auto                 # skip confirmations\n"
            "  python main.py --stats                # show run statistics\n"
            "  python main.py --scan                 # opportunity scan mode\n"
        ),
    )

    parser.add_argument(
        "--dept", "-d",
        type    = str,
        default = None,
        help    = "Department to select (skips menu). e.g. finance, flutter, auto",
    )
    parser.add_argument(
        "--request", "-r",
        type    = str,
        default = None,
        help    = "Task request (skips task prompt)",
    )
    parser.add_argument(
        "--auto", "-a",
        action  = "store_true",
        default = False,
        help    = "Skip all confirmation prompts (autonomous mode)",
    )
    parser.add_argument(
        "--mode",
        choices = ["new", "fix", "feature", "debug"],
        default = "new",
        help    = "Build mode (used in auto-detect lane only)",
    )
    parser.add_argument(
        "--stats",
        action  = "store_true",
        default = False,
        help    = "Show run statistics and exit",
    )
    parser.add_argument(
        "--scan",
        action  = "store_true",
        default = False,
        help    = "Run opportunity scan mode",
    )
    parser.add_argument(
        "--scan-top",
        type    = int,
        default = 3,
        dest    = "scan_top",
        help    = "Number of top ideas to build in --scan mode",
    )
    parser.add_argument(
        "--scan-only",
        action  = "store_true",
        default = False,
        dest    = "scan_only",
        help    = "Scan and rank only — do not build",
    )
    parser.add_argument(
        "--debug-routing",
        action  = "store_true",
        default = False,
        help    = "Print LangGraph routing trace",
    )

    args, _ = parser.parse_known_args()

    # ── Debug routing ──────────────────────────────────────────
    if args.debug_routing:
        try:
            from core.config import set_debug_routing
            set_debug_routing(True)
        except Exception:
            pass

    # ── Stats mode ─────────────────────────────────────────────
    if args.stats:
        try:
            from main_stats import show_stats
            show_stats()
        except ImportError:
            print("main_stats.py not found — no stats yet.")
        sys.exit(0)

    # ── Scan mode ──────────────────────────────────────────────
    if args.scan:
        try:
            from engines.opportunity_engine import run_opportunity_scan
            run_opportunity_scan(
                top_ideas  = args.scan_top,
                auto_build = not args.scan_only,
                verbose    = True,
            )
        except Exception as e:
            print(f"Opportunity scan failed: {e}")
        sys.exit(0)

    # ── Startup ────────────────────────────────────────────────
    if not startup_check():
        sys.exit(1)

    # Bootstrap agents + vault
    try:
        bootstrap_default_agents()
    except Exception:
        pass

    if _VAULT_OK:
        try:
            init_vault()
        except Exception:
            pass

    try:
        start_run_trace()
    except Exception:
        pass

    # ── Welcome ────────────────────────────────────────────────
    print_welcome()

    if _RICH and console:
        console.print(
            "[dim]Tip: pick a department, then describe your task(s).\n"
            "Multi-task requests are automatically decomposed and "
            "executed in priority order.[/dim]\n"
        )

    # ══════════════════════════════════════════════════════════
    # MAIN LOOP — dept selection → task loop
    # ══════════════════════════════════════════════════════════

    while True:
        # ── Pick department ────────────────────────────────────
        try:
            dept = pick_department(preselect=args.dept)
        except KeyboardInterrupt:
            break

        # ── Auto-detect lane ───────────────────────────────────
        if dept == "auto":
            request = prompt_task(
                dept_label       = "Auto-detect",
                request_override = args.request,
            )
            if not request:
                break

            if _RICH and console:
                console.print("[dim]Running legacy auto-detect pipeline...[/dim]")

            result = run_auto_detect(
                request = request,
                mode    = args.mode,
                auto    = args.auto,
            )
            prompt_rating(result, dept="auto")

            # After one auto run, ask if continue
            if not _ask_continue():
                break
            args.dept    = None
            args.request = None
            continue

        # ── Dept session lane ──────────────────────────────────
        session = DeptSession(dept=dept)
        session.load()
        session.start()

        print_ram_status()

        # ── Task loop inside dept ─────────────────────────────
        
        task_count    = 0

        while True:
            request = prompt_task(
                dept_label       = _DEPT_LABELS.get(dept, dept),
                request_override = None,
            )
                 

            if not request:
                if _RICH and console:
                    console.print(
                        "[dim]No task entered — exiting dept session.[/dim]"
                    )
                break

            # Run the task
            log_to_file(f"main | dept={dept} request={request[:80]}")

            result     = session.run(request)
            task_count += 1

            # Print final output to terminal
            final = result.get("final_output", "")
            if final and not final.startswith("Error:"):
                if _RICH and console:
                    console.print(Panel(
                        final[:3000]
                        + ("\n\n[dim]... (truncated — see output file)[/dim]"
                           if len(final) > 3000 else ""),
                        title        = "[bold green]Output[/bold green]",
                        border_style = "green",
                        padding      = (1, 2),
                    ))
                else:
                    print("\n" + final[:3000])

            # Rate this output
            prompt_rating(result, dept=dept)

            # Save checkpoint to vault
            if _VAULT_OK:
                try:
                    save_checkpoint({
                        "dept":       dept,
                        "request":    request,
                        "task_count": task_count,
                        "avg_score":  result.get("avg_score"),
                    })
                except Exception:
                    pass

            # Ask: another task in same dept, or exit?
            if args.auto:
                # Autonomous mode — exit after one task
                break

            if not _ask_another_task(dept):
                break

        # ── Close session ─────────────────────────────────────
        session.close()
        print_ram_status()

        # ── Ask: switch dept or exit? ──────────────────────────
        if args.dept and not args.auto:
            # --dept was specified — one dept run then exit
            break

        if not _ask_continue():
            break

        # Reset CLI args for next dept loop iteration
        args.dept    = None
        args.request = None

    # ── Shutdown ───────────────────────────────────────────────
    try:
        end_run_trace(project_id="", success=True)
    except Exception:
        pass

    if _RICH and console:
        console.print("\n[bold cyan]✦ FREE-MULTIAGENT-AI — session ended.[/bold cyan]\n")
    else:
        print("\nSession ended.")


# ══════════════════════════════════════════════════════════════
# LOOP HELPERS
# ══════════════════════════════════════════════════════════════

def _ask_another_task(dept: str) -> bool:
    """Ask if user wants to run another task in the same dept."""
    if not sys.stdin.isatty():
        return False
    try:
        if _RICH and console:
            console.print(
                f"\n[bold cyan]Run another task in "
                f"[white]{_DEPT_LABELS.get(dept, dept)}[/white]?[/bold cyan] "
                "[dim][Y/n][/dim]: ",
                end="",
            )
        ans = input("").strip().lower()
        return ans in ("", "y", "yes")
    except (EOFError, KeyboardInterrupt):
        return False


def _ask_continue() -> bool:
    """Ask if user wants to switch to another dept or exit."""
    if not sys.stdin.isatty():
        return False
    try:
        if _RICH and console:
            console.print(
                "\n[bold cyan]Switch to another department?[/bold cyan] "
                "[dim][Y/n][/dim]: ",
                end="",
            )
        ans = input("").strip().lower()
        return ans in ("", "y", "yes")
    except (EOFError, KeyboardInterrupt):
        return False


# ══════════════════════════════════════════════════════════════

if __name__ == "__main__":
    main()
