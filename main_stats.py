# main_stats.py — Run Stats Dashboard
#
# Usage:
#   python main_stats.py               → show last 20 runs
#   python main_stats.py --limit 50    → show last 50 runs
#   python main_stats.py --domain flutter  → filter by domain
#   python main_stats.py --json        → output raw JSON
#
# Drop this file at project root. Integrate into main.py like this:
#
#   # In main.py, add near the top:
#   if "--stats" in sys.argv:
#       from main_stats import show_stats
#       show_stats()
#       sys.exit(0)
# ============================================================
from __future__ import annotations

import argparse
import json
import os
import sys

ROOT = os.path.dirname(os.path.abspath(__file__))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from core.run_logger import load_runs, compute_stats   # noqa: E402

try:
    from core.bandit import bandit, _BANDIT_ACTIVE_AFTER
    _BANDIT_OK = True
except ImportError:
    _BANDIT_OK = False

def _duration_str(seconds: float) -> str:
    if seconds < 60:
        return f"{seconds:.0f}s"
    m, s = divmod(int(seconds), 60)
    return f"{m}m{s:02d}s"


def show_stats(limit: int = 20, domain_filter: str = "", as_json: bool = False) -> None:
    """Print a rich stats dashboard to the terminal."""
    try:
        from rich.console import Console
        from rich.table   import Table
        from rich.panel   import Panel
        from rich         import box
        _rich = True
    except ImportError:
        _rich = False

    runs = load_runs()

    if domain_filter:
        runs = [r for r in runs if r.get("domain", "").lower() == domain_filter.lower()]

    stats = compute_stats(runs)
    recent = runs[:limit]

    if as_json:
        print(json.dumps({"stats": stats, "recent_runs": recent}, indent=2, default=str))
        return

    if not _rich:
        _print_plain(stats, recent)
        return

    console = Console()

    # ── Summary panel ─────────────────────────────────────────
    sr   = stats.get("success_rate", 0)
    col  = "green" if sr >= 80 else ("yellow" if sr >= 50 else "red")
    title_suffix = f" [domain={domain_filter}]" if domain_filter else ""

    summary_lines = [
        f"  Total runs:       [bold]{stats.get('total', 0)}[/bold]",
        f"  Success rate:     [{col}]{sr}%[/{col}]"
        f"  ([green]{stats.get('successful',0)} ✅[/green]"
        f"  [red]{stats.get('failed',0)} ❌[/red])",
        f"  Avg duration:     {_duration_str(stats.get('avg_duration_s', 0))}",
        f"  Avg quality:      {stats.get('avg_quality', 0)}/10",
        f"  Avg files written:{stats.get('avg_files', 0)}",
        f"  Avg iterations:   {stats.get('avg_iterations', 0)}",
        f"  Fallback rate:    {stats.get('fallback_rate', 0)}%",
        f"  Total tokens:     {stats.get('total_prompt_tokens',0):,} prompt"
        f" + {stats.get('total_completion_tokens',0):,} completion",
    ]
    console.print(Panel(
        "\n".join(summary_lines),
        title=f"[bold cyan]📊 Run Stats{title_suffix}[/bold cyan]",
        border_style="cyan", padding=(1, 2),
    ))
    # ── Bandit / RL panel ─────────────────────────────────────
    if _rich and _BANDIT_OK:
        bs = bandit.stats()
        runs_left = bs.get("runs_until_active", 0)
        total_p   = bs.get("total_pulls", 0)

        bandit_lines = [
            f"  Status:       "
            f"{'[green]UCB1 ACTIVE[/green]' if bs['is_active'] else f'[yellow]WARMUP — {runs_left} runs until active[/yellow]'}",
            f"  Total pulls:  [bold]{total_p}[/bold]",
            f"  Active after: {_BANDIT_ACTIVE_AFTER} runs",
        ]
        console.print(Panel(
            "\n".join(bandit_lines),
            title="[bold magenta]🎰 UCB1 Bandit Status[/bold magenta]",
            border_style="magenta", padding=(1, 2),
        ))

        if bs.get("top_contexts"):
            bt = Table(
                title="Top Bandit Contexts (by pulls)",
                box=box.SIMPLE, show_header=True,
            )
            bt.add_column("Context",       style="cyan",    min_width=20)
            bt.add_column("Pulls",         style="white",   justify="right")
            bt.add_column("Best Arm",      style="magenta", min_width=12)
            bt.add_column("Avg Reward",    style="green",   justify="right")

            for ctx_info in bs["top_contexts"][:8]:
                ctx   = ctx_info["context"]
                pulls = ctx_info["pulls"]
                arms  = ctx_info.get("arms", {})
                if arms:
                    best_arm = max(arms, key=lambda a: arms[a].get("avg_reward", 0))
                    best_rwd = arms[best_arm].get("avg_reward", 0)
                else:
                    best_arm, best_rwd = "—", 0.0
                bt.add_row(
                    ctx, str(pulls), best_arm,
                    f"{best_rwd:.3f}" if best_rwd else "—",
                )
            console.print(bt)

    # ── RL Experiences breakdown ───────────────────────────────
    rl_path = os.path.join(
        ROOT, "output", "run_logs", "rl_experiences.jsonl"
    )
    if _rich and os.path.exists(rl_path):
        import json as _json
        model_scores: dict[str, list[float]] = {}
        try:
            with open(rl_path, encoding="utf-8") as f:
                for line in f:
                    line = line.strip()
                    if not line:
                        continue
                    try:
                        rec   = _json.loads(line)
                        model = rec.get("model", "unknown") or "unknown"
                        score = rec.get("self_eval_score")
                        if score is not None:
                            model_scores.setdefault(model, []).append(float(score))
                    except Exception:
                        continue
        except Exception:
            pass

        if model_scores:
            rt2 = Table(
                title="RL Experiences — Model Quality Scores",
                box=box.SIMPLE, show_header=True,
            )
            rt2.add_column("Model",      style="magenta", min_width=30)
            rt2.add_column("Runs",       style="white",   justify="right")
            rt2.add_column("Avg Score",  style="green",   justify="right")
            rt2.add_column("Min",        style="dim",     justify="right")
            rt2.add_column("Max",        style="cyan",    justify="right")

            for model, scores in sorted(
                model_scores.items(),
                key=lambda x: -sum(x[1]) / len(x[1]),
            ):
                avg = sum(scores) / len(scores)
                rt2.add_row(
                    model[:40],
                    str(len(scores)),
                    f"{avg:.2f}",
                    f"{min(scores):.1f}",
                    f"{max(scores):.1f}",
                )
            console.print(rt2)

    # ── Domain breakdown ──────────────────────────────────────
    if stats.get("domain_counts"):
        dt = Table(title="Domain Distribution", box=box.SIMPLE, show_header=True)
        dt.add_column("Domain",  style="cyan",  min_width=16)
        dt.add_column("Runs",    style="white",  justify="right")
        dt.add_column("Share",   style="dim",    justify="right")
        total = stats.get("total", 1)
        for d, count in stats["domain_counts"].items():
            dt.add_row(d, str(count), f"{count/total*100:.0f}%")
        console.print(dt)

    # ── Model usage ───────────────────────────────────────────
    if stats.get("model_counts"):
        mt = Table(title="Model Usage", box=box.SIMPLE, show_header=True)
        mt.add_column("Model",  style="magenta", min_width=30)
        mt.add_column("Runs",   style="white",   justify="right")
        for m, count in stats["model_counts"].items():
            mt.add_row(m, str(count))
        console.print(mt)

    # ── Recent runs ───────────────────────────────────────────
    if recent:
        rt = Table(
            title=f"Recent Runs (last {len(recent)})",
            box=box.SIMPLE_HEAVY, show_header=True,
        )
        rt.add_column("#",         style="dim",     width=4,  justify="right")
        rt.add_column("Time",      style="dim",     width=8)
        rt.add_column("Domain",    style="cyan",    width=12)
        rt.add_column("Mode",      style="yellow",  width=8)
        rt.add_column("Status",    style="white",   width=5,  justify="center")
        rt.add_column("Duration",  style="white",   width=9,  justify="right")
        rt.add_column("Itr",       style="dim",     width=4,  justify="right")
        rt.add_column("Files",     style="dim",     width=5,  justify="right")
        rt.add_column("Q",         style="white",   width=4,  justify="right")
        rt.add_column("Request",   style="white",   min_width=30)

        for i, r in enumerate(recent, 1):
            ok      = r.get("success", False)
            status  = "✅" if ok else "❌"
            ts      = (r.get("timestamp") or "")[:16].replace("T", " ")[-8:]
            dur     = _duration_str(r.get("duration_s", 0))
            q       = str(r.get("quality_score") or "—")
            request = (r.get("request") or "")[:45]
            itr     = str(r.get("iterations") or "—")
            files   = str(r.get("files_written") or "—")

            rt.add_row(
                str(i), ts,
                r.get("domain", "?"),
                r.get("mode", "?"),
                status, dur, itr, files, q, request,
            )
        console.print(rt)
    else:
        console.print("[dim]  No runs recorded yet.[/dim]")


def _print_plain(stats: dict, recent: list) -> None:
    """Fallback plain-text output if rich is not installed."""
    print(f"\n{'='*60}")
    print(f"  Run Stats")
    print(f"{'='*60}")
    print(f"  Total:        {stats.get('total', 0)}")
    print(f"  Success rate: {stats.get('success_rate', 0)}%")
    print(f"  Avg duration: {_duration_str(stats.get('avg_duration_s', 0))}")
    print(f"  Avg quality:  {stats.get('avg_quality', 0)}/10")
    print(f"\n  Recent runs ({len(recent)}):")
    for r in recent:
        ok  = "✅" if r.get("success") else "❌"
        dur = _duration_str(r.get("duration_s", 0))
        print(f"    {ok} [{r.get('domain','?')}] {r.get('request','')[:50]} — {dur}")


# ── CLI entrypoint ────────────────────────────────────────────

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="FREE-MULTIAGENT-AI run stats dashboard")
    parser.add_argument("--limit",  type=int, default=20,  help="Max recent runs to show")
    parser.add_argument("--domain", type=str, default="",  help="Filter by domain")
    parser.add_argument("--json",   action="store_true",   help="Output raw JSON")
    args = parser.parse_args()

    show_stats(limit=args.limit, domain_filter=args.domain, as_json=args.json)