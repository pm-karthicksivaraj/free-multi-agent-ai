# ============================================================
# simple_llm.py — Simple LLM Interface for All Nodes
# Direct Ollama API calls with rich display
# ============================================================

import os
import time
import psutil
from typing import Optional, Tuple
from rich.console import Console
from rich.panel import Panel
from rich.table import Table

from llm.ollama_client import ollama_generate, ollama_list_models


console = Console()

# Available models (auto-detected from Ollama)
AVAILABLE_MODELS = {}

# Default model assignments by role type
ROLE_MODELS = {
    # Coding roles
    "coder": "qwen2.5-coder:7b",
    "heavy_coder": "qwen2.5-coder:7b",
    "debug": "qwen2.5-coder:7b",
    "tester": "qwen2.5-coder:7b",
    "security": "qwen2.5-coder:7b",
    
    # Planning roles
    "planner": "qwen2.5-coder:7b",
    "architect": "qwen2.5-coder:7b",
    "autogen": "qwen2.5-coder:7b",
    
    # Review roles
    "review": "qwen2.5-coder:7b",
    "review_pro": "qwen2.5-coder:7b",
    
    # Documentation
    "doc": "mistral:7b",
    "marketing": "mistral:7b",
    
    # Default
    "default": "qwen2.5-coder:7b",
}


def detect_available_models():
    """Detect available Ollama models."""
    global AVAILABLE_MODELS
    models = ollama_list_models()
    AVAILABLE_MODELS = {m.name: m for m in models}
    return AVAILABLE_MODELS


def get_model_for_role(role: str) -> str:
    """Get the best available model for a role."""
    # Ensure models are detected
    if not AVAILABLE_MODELS:
        detect_available_models()
    
    # Get preferred model for role
    preferred = ROLE_MODELS.get(role, ROLE_MODELS["default"])
    
    # Check if preferred model is available
    if preferred in AVAILABLE_MODELS:
        return preferred
    
    # Fall back to first available model
    if AVAILABLE_MODELS:
        return list(AVAILABLE_MODELS.keys())[0]
    
    return "qwen2.5-coder:7b"  # Last resort default


def call_llm(
    role: str,
    task: str,
    prompt: str,
    system_prompt: str = "",
    temperature: float = 0.7,
    max_tokens: int = 2048,
    timeout: int = 120,
    show_progress: bool = True,
) -> Tuple[str, dict]:
    """
    Call LLM with rich progress display.
    
    Args:
        role: Agent role (e.g., "coder", "planner")
        task: Task description for display
        prompt: The actual prompt to send
        system_prompt: System prompt for the LLM
        temperature: Sampling temperature
        max_tokens: Maximum tokens to generate
        timeout: Request timeout
        show_progress: Whether to show rich progress
    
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
        table.add_row("📋 Task", task[:70])
        table.add_row("🎯 Model", model)
        table.add_row("💾 RAM Before", f"{ram_before:.1f} GB")
        console.print(table)
        console.print("  [dim]⏳ Generating...[/dim]")
    
    try:
        # Call Ollama
        response = ollama_generate(
            model=model,
            prompt=prompt,
            system=system_prompt,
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


# Initialize models on import
detect_available_models()


__all__ = ["call_llm", "get_model_for_role", "detect_available_models", "AVAILABLE_MODELS"]