# llm/loader.py — Model Loader v1.0
#
# Replaces: model_loader.py
# Auto-loads LM Studio + Ollama models before pipeline starts.
# ============================================================
from __future__ import annotations

import subprocess
import time
from typing import Iterable

import requests
from rich.console import Console

console = Console()

LMSTUDIO_BASE       = "http://localhost:1234"
LMSTUDIO_MODELS_URL = f"{LMSTUDIO_BASE}/v1/models"
LMSTUDIO_LOAD_URL   = f"{LMSTUDIO_BASE}/v1/models/load"


def _lmstudio_models() -> list[str]:
    try:
        resp = requests.get(LMSTUDIO_MODELS_URL, timeout=5)
        resp.raise_for_status()
        return [m.get("id", "").lower() for m in resp.json().get("data", [])]
    except requests.exceptions.ConnectionError:
        console.print(
            "[red]❌ LM Studio not running![/red] "
            "[dim]Open LM Studio → Developer → Start Server (port 1234).[/dim]"
        )
        return []
    except Exception as e:
        console.print(f"[yellow]⚠️  LM Studio model list failed: {e}[/yellow]")
        return []


def _lmstudio_load(model_id: str, ctx: int = 4096) -> None:
    try:
        console.print(f"  📥 LM Studio: loading [cyan]{model_id}[/cyan]...")
        resp = requests.post(
            LMSTUDIO_LOAD_URL,
            json={"model": model_id, "context_length": ctx,
                  "flash_attention": True, "gpu": "max"},
            timeout=45,
        )
        if resp.status_code == 200:
            console.print(f"  ✅ LM Studio: {model_id} loaded")
            time.sleep(3)
        else:
            console.print(
                f"  [yellow]⚠️  LM Studio load failed ({resp.status_code}) "
                f"— load '{model_id}' manually.[/yellow]"
            )
    except Exception as e:
        console.print(f"[yellow]⚠️  LM Studio load error for '{model_id}': {e}[/yellow]")


def _ensure_lmstudio_models(profile) -> None:
    console.print("🔄 Auto-loading LM Studio models...")
    loaded = _lmstudio_models()
    if not loaded:
        return
    loaded_str = " ".join(loaded)
    needed: Iterable[tuple[str, int]] = [("qwen/qwen3-8b", 4096)]
    for model_id, ctx in needed:
        if model_id.lower() in loaded_str or model_id.split("/")[-1].lower() in loaded_str:
            console.print(f"  ✅ LM Studio: {model_id} already loaded")
        else:
            _lmstudio_load(model_id, ctx)
    final = _lmstudio_models()
    console.print(
        f"  ✅ LM Studio running — {len(final)} model(s) loaded: "
        f"[dim]{', '.join(final) or 'none'}[/dim]"
    )
    if getattr(profile, "model_name", None):
        if any(profile.model_name.lower() in m for m in final):
            console.print(f"  ✅ Profile model match: {profile.model_name}")
        else:
            console.print(
                f"  [yellow]⚠️  Expected '{profile.model_name}' but loaded: "
                f"{', '.join(final[:2])}[/yellow]"
            )


def _ensure_ollama_models() -> None:
    console.print("🔄 Auto-checking Ollama models...")
    for model in ["qwen2.5-coder:7b", "mistral:7b"]:
        try:
            console.print(f"  🐙 Ollama: ensuring [cyan]{model}[/cyan]...")
            result = subprocess.run(
                ["ollama", "pull", model],
                capture_output=True, text=True, timeout=120,
            )
            if result.returncode == 0:
                console.print(f"  ✅ Ollama: {model} ready")
            else:
                console.print(
                    f"  [yellow]⚠️  Ollama pull for '{model}' failed:[/yellow] "
                    f"[dim]{result.stderr[:120]}[/dim]"
                )
        except subprocess.TimeoutExpired:
            console.print(f"  [yellow]⚠️  Ollama pull timed out for '{model}'[/yellow]")
        except FileNotFoundError:
            console.print("[red]❌ Ollama not installed.[/red] [dim]brew install ollama[/dim]")
            break
        except Exception as e:
            console.print(f"[yellow]⚠️  Ollama check error for '{model}': {e}[/yellow]")


def ensure_model_loaded(profile) -> None:
    """
    Auto-loads required models before pipeline starts.
    Never crashes — prints guidance instead.
    """
    console.print("\n[bold cyan]Auto Model Loader[/bold cyan]")
    _ensure_lmstudio_models(profile)
    _ensure_ollama_models()
    console.print("✅ [green]All required models checked[/green]\n")


__all__ = ["ensure_model_loaded", "_lmstudio_models", "_ensure_ollama_models"]