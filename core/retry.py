# core/retry.py — Model Fallback on Node Failure
#
# Strategy: LM Studio → Ollama (switch backend on error/timeout)
#
# Fallback matrix (mirrors core/config.py MODEL_PROFILES):
#   Role            LM Studio (primary)           Ollama (fallback)
#   ─────────────   ─────────────────────────────  ─────────────────
#   heavy_coder     qwen2.5-coder-14b-instruct     qwen2.5-coder:7b
#   planner_pro     qwen/qwen3.5-9b                mistral:7b
#   review_pro      google/gemma-2-9b              qwen2.5-coder:7b
#   doc             phi-4-mini-instruct            phi4-mini:latest
#
# Public API:
#   call_with_fallback(primary_fn, fallback_fn, label="")
#     → tries primary_fn(), on failure tries fallback_fn()
#     → returns (result, used_fallback: bool)
#
#   NodeRetry — context manager wrapping a coder_node call
#     with NodeRetry(state) as nr:
#         result = nr.call(call_lm_studio_direct, **kwargs)
#     if nr.used_fallback:
#         print("ran on Ollama fallback")
# ============================================================
from __future__ import annotations

import os
import time
from typing import Any, Callable, Optional

# ── Fallback model mapping ─────────────────────────────────────
# primary model id (lower-case substring) → ollama fallback model
_FALLBACK_MAP: dict[str, str] = {
    "qwen2.5-coder-14b":      "qwen2.5-coder:7b",
    "qwen2.5-coder-7b":       "qwen2.5-coder:7b",   # already ollama-size
    "qwen3.5-9b":             "mistral:7b",
    "qwen3-8b":               "mistral:7b",
    "gemma-2-9b":             "qwen2.5-coder:7b",
    "gemma-3":                "qwen2.5-coder:7b",
    "phi-4-mini":             "phi4-mini:latest",
    "phi4-mini":              "phi4-mini:latest",
    "mistral-7b":             "mistral:7b",
    "deepseek":               "qwen2.5-coder:7b",
}

# Role → ollama fallback (used when model string is unknown)
_ROLE_FALLBACK: dict[str, str] = {
    "heavy_coder":  "qwen2.5-coder:7b",
    "planner_pro":  "mistral:7b",
    "review_pro":   "qwen2.5-coder:7b",
    "doc":          "phi4-mini:latest",
    "general":      "qwen2.5-coder:7b",
}

# Errors that should trigger a fallback (not user errors)
_RETRYABLE_ERRORS = (
    "timeout", "timed out", "connection", "connect", "refused",
    "502", "503", "504", "503 service", "unavailable",
    "memory", "oom", "cuda", "out of memory",
    "model not loaded", "no model", "not running",
)

# ──────────────────────────────────────────────────────────────


def _is_retryable(exc: Exception) -> bool:
    msg = str(exc).lower()
    return any(kw in msg for kw in _RETRYABLE_ERRORS)


def _ollama_fallback_model(primary_model: str, model_profile: str = "") -> str:
    """
    Resolve the Ollama fallback model from either the primary model string
    or the role's model_profile.
    """
    m = primary_model.lower()
    for fragment, fallback in _FALLBACK_MAP.items():
        if fragment in m:
            return fallback
    # Fall back by role profile
    if model_profile in _ROLE_FALLBACK:
        return _ROLE_FALLBACK[model_profile]
    return "qwen2.5-coder:7b"


# ══════════════════════════════════════════════════════════════
# SIMPLE CALL-WITH-FALLBACK
# ══════════════════════════════════════════════════════════════

def call_with_fallback(
    primary_fn:  Callable[[], Any],
    fallback_fn: Callable[[], Any],
    label:       str = "",
    print_fn:    Callable[[str], None] = print,
) -> tuple[Any, bool]:
    """
    Try primary_fn(). On retryable failure, try fallback_fn().

    Returns (result, used_fallback).
    Raises the fallback exception if both fail.

    Example:
        result, used_fallback = call_with_fallback(
            primary_fn  = lambda: call_lm_studio_direct(model="qwen2.5-coder-14b", ...),
            fallback_fn = lambda: call_ollama_direct(model="qwen2.5-coder:7b", ...),
            label       = "coder",
        )
    """
    try:
        return primary_fn(), False
    except Exception as primary_exc:
        if not _is_retryable(primary_exc):
            raise  # non-retryable — don't mask it

        if label:
            print_fn(f"  ⚠️  [{label}] LM Studio failed ({type(primary_exc).__name__}: "
                     f"{str(primary_exc)[:120]}) — switching to Ollama fallback...")
        else:
            print_fn(f"  ⚠️  LM Studio failed — switching to Ollama fallback...")

        try:
            return fallback_fn(), True
        except Exception as fallback_exc:
            print_fn(f"  ❌  Ollama fallback also failed: {fallback_exc}")
            raise RuntimeError(
                f"Both LM Studio and Ollama failed for '{label}'.\n"
                f"Primary:  {primary_exc}\n"
                f"Fallback: {fallback_exc}"
            ) from fallback_exc


# ══════════════════════════════════════════════════════════════
# NODE RETRY CONTEXT MANAGER
# ══════════════════════════════════════════════════════════════

class NodeRetry:
    """
    Context manager that wraps a coder_node (or any node) LLM call with
    automatic LM Studio → Ollama fallback.

    Usage in coder_node:

        from core.retry import NodeRetry

        with NodeRetry(state, model=model, model_profile=persona.model_profile) as nr:
            if backend == "LM Studio":
                response = nr.call_lm_studio(
                    prompt=prompt, system=system,
                    temperature=temp, max_tokens=max_tokens,
                    timeout=timeout, model=model,
                )
            else:
                response = call_ollama_direct(model=model, ...)

        if nr.used_fallback:
            state["llm_backend"] = "Ollama"
            state["last_model"]  = nr.fallback_model
    """

    def __init__(
        self,
        state:         dict,
        model:         str  = "",
        model_profile: str  = "",
        print_fn:      Callable[[str], None] = print,
    ) -> None:
        self.state         = state
        self.model         = model
        self.model_profile = model_profile
        self.print_fn      = print_fn
        self.used_fallback = False
        self.fallback_model: str = _ollama_fallback_model(model, model_profile)

    def __enter__(self) -> "NodeRetry":
        return self

    def __exit__(self, *_) -> bool:
        return False   # don't suppress exceptions

    def call_lm_studio(self, **kwargs) -> dict:
        """
        Call LM Studio with kwargs. On retryable failure, automatically
        reruns via Ollama with the resolved fallback model.

        Imports call_lm_studio_direct and call_ollama_direct lazily so
        this module has no hard dependency on coder_node internals.
        """
        # Import lazily to avoid circular imports
        try:
            from engines.strategy_engine.nodes.coder_node import (  # noqa: PLC0415
                call_lm_studio_direct,
                call_ollama_direct,
            )
        except ImportError:
            # Fallback import path
            from coder_node import call_lm_studio_direct, call_ollama_direct  # type: ignore

        label = f"coder/{self.model or 'unknown'}"

        def primary():
            return call_lm_studio_direct(**kwargs)

        def fallback():
            # Build Ollama kwargs from LM Studio kwargs
            ollama_kwargs = {
                "model":       self.fallback_model,
                "prompt":      kwargs.get("prompt", ""),
                "system":      kwargs.get("system", ""),
                "temperature": kwargs.get("temperature", 0.4),
                "max_tokens":  kwargs.get("max_tokens", 2048),
                "timeout":     kwargs.get("timeout", 240),
            }
            return call_ollama_direct(**ollama_kwargs)

        result, self.used_fallback = call_with_fallback(
            primary_fn  = primary,
            fallback_fn = fallback,
            label       = label,
            print_fn    = self.print_fn,
        )
        return result


# ══════════════════════════════════════════════════════════════
# DECORATOR (for wrapping entire node functions)
# ══════════════════════════════════════════════════════════════

def with_ollama_fallback(
    primary_model:  str,
    fallback_model: str = "",
    model_profile:  str = "",
    max_attempts:   int = 2,
):
    """
    Decorator factory. Wraps a function that accepts `model` and `backend`
    kwargs and retries with Ollama on LM Studio failure.

    Example:
        @with_ollama_fallback(primary_model="qwen2.5-coder-14b-instruct",
                              model_profile="heavy_coder")
        def run_coder(model, backend, **kwargs):
            ...
    """
    resolved_fallback = fallback_model or _ollama_fallback_model(
        primary_model, model_profile
    )

    def decorator(fn: Callable) -> Callable:
        def wrapper(*args, **kwargs):
            last_exc: Optional[Exception] = None
            for attempt in range(max_attempts):
                try:
                    if attempt == 0:
                        return fn(*args, **kwargs)
                    else:
                        # Override model + backend for fallback attempt
                        new_kwargs = dict(kwargs)
                        new_kwargs["model"]   = resolved_fallback
                        new_kwargs["backend"] = "Ollama"
                        print(f"  🔄 Retry {attempt}/{max_attempts - 1}: "
                              f"switching to Ollama/{resolved_fallback}")
                        return fn(*args, **new_kwargs)
                except Exception as exc:
                    last_exc = exc
                    if not _is_retryable(exc):
                        raise
                    print(f"  ⚠️  Attempt {attempt + 1} failed: {exc}")
                    time.sleep(1)
            raise RuntimeError(
                f"All {max_attempts} attempts failed."
            ) from last_exc
        return wrapper
    return decorator


__all__ = [
    "call_with_fallback",
    "NodeRetry",
    "with_ollama_fallback",
    "_ollama_fallback_model",
    "_is_retryable",
]