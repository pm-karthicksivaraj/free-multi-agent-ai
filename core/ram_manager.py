# ============================================================
# ram_manager.py — FULL LOCAL v6
# Changes from v5:
# 1. Phi-4-Mini removed — replaced with Mistral-7B (confirmed in stack)
# 2. RamProfile.suggested_agents added — used by agents.py to skip heavy agents
# 3. RamProfile.lmstudio_ctx / ollama_ctx split — each backend gets right ctx
# 4. get_profile() returns named tier string — used by master_router + engines
# 5. can_run_complex() helper added — gates complex pipelines on available RAM
# 6. ram_warning() prints a Rich panel if RAM is dangerously low
# 7. All model names aligned with llm_config.py / model_manager.py
# ============================================================
from __future__ import annotations

import psutil
from dataclasses import dataclass, field
from rich.console import Console
from rich.panel   import Panel
from rich.text    import Text

console = Console()

TOTAL_RAM_GB = 16.0   # M1 MacBook Pro — update if different machine


# ── RamProfile ───────────────────────────────────────────────

@dataclass
class RamProfile:
    tier:            str          # "turbo" | "standard" | "minimal" | "emergency"
    model_name:      str          # human label shown in banner
    size_gb:         float        # RAM used by primary model
    lmstudio_ctx:    int          # context length for LM Studio (qwen3-8b)
    ollama_ctx:      int          # context length for Ollama (qwen2.5-coder)
    agent_count:     int          # max agents to spin up
    ram_effective:   float        # available RAM at detection time
    suggested_agents: list[str]   = field(default_factory=list)
    warnings:        list[str]    = field(default_factory=list)


# ── Raw RAM stats ─────────────────────────────────────────────

def get_ram_stats() -> dict:
    """Return total and available RAM in GB."""
    vm = psutil.virtual_memory()
    return {
        "total":     round(vm.total     / (1024 ** 3), 1),
        "available": round(vm.available / (1024 ** 3), 1),
        "used":      round(vm.used      / (1024 ** 3), 1),
        "percent":   vm.percent,
    }


# ── Profile selector ──────────────────────────────────────────

def get_profile() -> tuple[dict, RamProfile]:
    """
    Returns (stats, RamProfile) based on currently available RAM.

    Tiers:
      turbo    ≥ 10 GB free  — full 7-agent crew, max context
      standard ≥  7 GB free  — 5 agents, reduced context
      minimal  ≥  4 GB free  — 3 agents, tight context, skip heavy models
      emergency < 4 GB free  — 2 agents, survival mode

    All model names aligned with llm_config.py + model_manager.py.
    """
    stats = get_ram_stats()
    ram   = stats["available"]

    # ── TURBO — full pipeline, all agents ────────────────────
    if ram >= 10:
        profile = RamProfile(
            tier          = "turbo",
            model_name    = "Qwen2.5-Coder-7B (Ollama) + Qwen3-8B (LM Studio)",
            size_gb       = 5.0,
            lmstudio_ctx  = 4096,
            ollama_ctx    = 8192,
            agent_count   = 7,
            ram_effective = round(ram, 1),
            suggested_agents = [
                "architect", "planner", "coder", "debugger",
                "tester", "reviewer", "documenter",
            ],
        )

    # ── STANDARD — reduced crew, safe context ────────────────
    elif ram >= 7:
        profile = RamProfile(
            tier          = "standard",
            model_name    = "Qwen2.5-Coder-7B (Ollama) + Qwen3-8B (LM Studio)",
            size_gb       = 5.0,
            lmstudio_ctx  = 4096,
            ollama_ctx    = 8192,
            agent_count   = 5,
            ram_effective = round(ram, 1),
            suggested_agents = [
                "planner", "coder", "debugger", "tester", "reviewer",
            ],
            warnings = ["Skipping documenter to conserve RAM"],
        )

    # ── MINIMAL — essential agents only, short context ───────
    elif ram >= 4:
        profile = RamProfile(
            tier          = "minimal",
            model_name    = "Qwen3-8B (LM Studio) — minimal pipeline",
            size_gb       = 5.0,
            lmstudio_ctx  = 2048,
            ollama_ctx    = 4096,
            agent_count   = 3,
            ram_effective = round(ram, 1),
            suggested_agents = ["planner", "coder", "debugger"],
            warnings = [
                "Low RAM — skipping tester, reviewer, documenter",
                "Consider closing other apps to free RAM",
            ],
        )

    # ── EMERGENCY — survival mode, no heavy models ───────────
    else:
        profile = RamProfile(
            tier          = "emergency",
            # FIX: phi4-mini removed — mistral:7b is lightest confirmed model
            model_name    = "Mistral-7B (Ollama) — emergency mode",
            size_gb       = 4.4,
            lmstudio_ctx  = 2048,
            ollama_ctx    = 2048,
            agent_count   = 2,
            ram_effective = round(ram, 1),
            suggested_agents = ["coder", "debugger"],
            warnings = [
                "⚠️  CRITICAL: <4GB RAM available",
                "Close Chrome, Slack, and other apps immediately",
                "Only coder + debugger agents will run",
                "Quality and tests will be skipped",
            ],
        )

    return stats, profile


# ── Helper functions ──────────────────────────────────────────

def can_run_complex(min_gb: float = 8.0) -> bool:
    """
    Returns True if there is enough RAM to run a complex pipeline.
    Called by master_router before routing to heavy engines.

    Default threshold: 8GB (enough for LM Studio + Ollama simultaneously).
    """
    stats = get_ram_stats()
    return stats["available"] >= min_gb


def get_available_gb() -> float:
    """Quick helper — returns available RAM as float."""
    return round(psutil.virtual_memory().available / (1024 ** 3), 1)


def ram_warning() -> None:
    """
    Print a Rich warning panel if RAM is dangerously low (< 5GB).
    Called by main.py and master_router at startup + between runs.
    """
    stats = get_ram_stats()
    avail = stats["available"]
    total = stats["total"]
    pct   = stats["percent"]

    if avail >= 8:
        return   # plenty of RAM — no warning needed

    color = "yellow" if avail >= 5 else "red"
    bar_filled = int(((total - avail) / total) * 20)
    bar = "█" * bar_filled + "░" * (20 - bar_filled)

    lines = [
        f"Available: {avail:.1f} GB / {total:.1f} GB ({pct}% used)\n",
        f"[{color}]{bar}[/{color}]\n",
    ]

    if avail < 5:
        lines += [
            "\n[bold red]⚠️  LOW RAM DETECTED[/bold red]\n",
            "[dim]Recommended actions:[/dim]\n",
            "  1. Close Chrome / Slack / other apps\n",
            "  2. Type 'ram' in REPL to re-check after closing\n",
            "  3. Only simple pipelines will run reliably\n",
        ]

    console.print(Panel(
        Text.assemble(*[(l, "") for l in lines]),
        title=f"[bold {color}]RAM Status[/bold {color}]",
        border_style=color,
        padding=(0, 2),
    ))


def print_ram_bar() -> None:
    """
    Compact single-line RAM bar.
    Used by model_manager.print_ram_status() as a fallback
    when no LM Studio models are loaded.
    """
    stats  = get_ram_stats()
    avail  = stats["available"]
    total  = stats["total"]
    used   = total - avail
    filled = int((used / total) * 20)
    bar    = "█" * filled + "░" * (20 - filled)
    color  = "green" if avail >= 8 else "yellow" if avail >= 5 else "red"

    console.print(
        f"  System RAM: [{color}]{bar}[/{color}] "
        f"[bold]{used:.1f}[/bold]/{total:.1f}GB "
        f"[dim]({avail:.1f}GB free)[/dim]"
    )
