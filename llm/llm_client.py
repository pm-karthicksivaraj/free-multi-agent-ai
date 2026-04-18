# ============================================================
# llm_client.py — LLM Client Interface v2.0
#
# Uses direct Ollama API (bypasses LiteLLM)
# Provides a simple interface for getting LLMs by role.
# ============================================================

import time
import psutil
from typing import Optional, Dict, Any

from rich.console import Console
from rich.panel import Panel
from rich.table import Table

# Import direct Ollama client
from llm.ollama_client import (
    ollama_generate,
    get_model_for_role,
    OllamaLLM,
    get_ollama_llm,
    DEFAULT_TIMEOUT,
)

console = Console()


def get_llm(role: str):
    """
    Get an OllamaLLM instance for a role.
    
    Args:
        role: Role name (e.g., "coder", "planner", "reviewer")
        
    Returns:
        OllamaLLM instance configured for that role
    """
    return get_ollama_llm(role)


def get_model_name(role: str) -> str:
    """
    Get the model name for a role (for display purposes).
    
    Args:
        role: Role name (e.g., "coder", "planner")
        
    Returns:
        Model name string (e.g., "qwen2.5-coder:7b")
    """
    return get_model_for_role(role)


def get_ollama_model(role: str) -> str:
    """
    Get the Ollama model name for a role.
    
    Args:
        role: Role name
        
    Returns:
        Exact Ollama model name from 'ollama list'
    """
    return get_model_for_role(role)


def call_llm_for_role(
    role: str,
    prompt: str,
    system: str = "",
    temperature: float = 0.7,
    max_tokens: int = 4096,
    timeout: int = DEFAULT_TIMEOUT,
    show_progress: bool = True,
) -> tuple[str, Dict[str, Any]]:
    """
    Call LLM for a specific role with rich progress display.
    
    Args:
        role: Role name (e.g., "coder", "planner")
        prompt: User prompt
        system: System prompt (optional)
        temperature: Sampling temperature
        max_tokens: Maximum tokens to generate
        timeout: Request timeout in seconds
        show_progress: Whether to show rich progress display
        
    Returns:
        Tuple of (content, stats_dict)
    """
    # Get model
    model = get_model_for_role(role)
    
    # Get RAM before
    ram_before = psutil.virtual_memory().used / (1024**3)
    start_time = time.time()
    
    if show_progress:
        # Show agent start
        console.print()
        console.print(Panel(
            f"[bold cyan]🤖 AGENT: {role.upper()}[/bold cyan]\n"
            f"[dim]Model: {model} | Backend: Ollama[/dim]",
            title=f"[bold green]Starting Task[/bold green]",
            border_style="green",
        ))
        
        # Show task info
        table = Table(show_header=False, box=None, padding=(0, 2))
        table.add_column("Key", style="cyan", width=15)
        table.add_column("Value", style="white")
        table.add_row("🎯 Model", model)
        table.add_row("💾 RAM Before", f"{ram_before:.2f} GB")
        console.print(table)
        console.print("  [dim]⏳ Generating...[/dim]")
    
    try:
        # Call Ollama
        response = ollama_generate(
            model=model,
            prompt=prompt,
            system=system,
            temperature=temperature,
            max_tokens=max_tokens,
            timeout=timeout,
        )
        
        content = response.content
        duration = time.time() - start_time
        ram_after = psutil.virtual_memory().used / (1024**3)
        ram_delta = ram_after - ram_before
        
        stats = {
            "model": model,
            "backend": "Ollama",
            "duration": duration,
            "ram_before_gb": ram_before,
            "ram_after_gb": ram_after,
            "ram_delta_mb": ram_delta * 1024,
            "input_tokens": response.prompt_eval_count,
            "output_tokens": response.eval_count,
            "tokens_per_second": response.tokens_per_second,
            "total_duration": response.total_duration,
            "status": "success",
        }
        
        if show_progress:
            # Show success
            console.print()
            console.print(Panel(
                f"[bold green]✅ COMPLETED: {role.upper()}[/bold green]\n"
                f"[dim]Duration: {duration:.2f}s | Tokens: {response.eval_count}[/dim]",
                title="[bold green]Task Complete[/bold green]",
                border_style="green",
            ))
            
            # Show stats table
            table = Table(show_header=False, box=None, padding=(0, 2))
            table.add_column("Metric", style="cyan", width=18)
            table.add_column("Value", style="white")
            table.add_row("⏱ Duration", f"{duration:.2f} seconds")
            table.add_row("💾 RAM Delta", f"{ram_delta*1024:+.1f} MB")
            table.add_row("🔤 Input Tokens", str(response.prompt_eval_count))
            table.add_row("📝 Output Tokens", str(response.eval_count))
            table.add_row("⚡ Tokens/sec", f"{response.tokens_per_second:.1f}")
            console.print(table)
        
        return content, stats
        
    except Exception as e:
        duration = time.time() - start_time
        ram_after = psutil.virtual_memory().used / (1024**3)
        
        stats = {
            "model": model,
            "backend": "Ollama",
            "duration": duration,
            "ram_before_gb": ram_before,
            "ram_after_gb": ram_after,
            "ram_delta_mb": (ram_after - ram_before) * 1024,
            "status": "failed",
            "error": str(e),
        }
        
        if show_progress:
            console.print()
            console.print(Panel(
                f"[bold red]❌ FAILED: {role.upper()}[/bold red]\n"
                f"[dim]Error: {str(e)[:100]}[/dim]",
                title="[bold red]Task Failed[/bold red]",
                border_style="red",
            ))
        
        raise

# --- Compatibility wrappers for coder_node v10.0 and higher-level callers ---


def call_model(
    role: str,
    prompt: str,
    system: str = "",
    temperature: float = 0.7,
    max_tokens: int = 4096,
    timeout: int = DEFAULT_TIMEOUT,
    show_progress: bool = True,
):
    """
    Generic LLM call wrapper used by higher-level nodes.

    Delegates to call_llm_for_role, which is the real implementation.
    """
    return call_llm_for_role(
        role=role,
        prompt=prompt,
        system=system,
        temperature=temperature,
        max_tokens=max_tokens,
        timeout=timeout,
        show_progress=show_progress,
    )


def call_llm(
    role: str,
    prompt: str,
    system: str = "",
    temperature: float = 0.7,
    max_tokens: int = 4096,
    timeout: int = DEFAULT_TIMEOUT,
    show_progress: bool = True,
):
    """
    Alias for call_model for compatibility.
    """
    return call_model(
        role=role,
        prompt=prompt,
        system=system,
        temperature=temperature,
        max_tokens=max_tokens,
        timeout=timeout,
        show_progress=show_progress,
    )


def call_ollama(
    role: str,
    prompt: str,
    system: str = "",
    temperature: float = 0.7,
    max_tokens: int = 4096,
    timeout: int = DEFAULT_TIMEOUT,
    show_progress: bool = True,
):
    """
    Alias for call_model; kept for callers that explicitly think in terms of
    Ollama backend.
    """
    return call_model(
        role=role,
        prompt=prompt,
        system=system,
        temperature=temperature,
        max_tokens=max_tokens,
        timeout=timeout,
        show_progress=show_progress,
    )

# ── Export all available functions and variables ──
__all__ = [
    "get_llm",
    "get_model_name",
    "get_ollama_model",
    "call_llm_for_role",
    "call_model",
    "call_llm",
    "call_ollama",
    "OllamaLLM",
    "get_ollama_llm",
    "DEFAULT_TIMEOUT",
]