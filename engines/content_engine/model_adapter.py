# engines/content_engine/model_adapter.py
from __future__ import annotations

import json
import os
import time
from typing import Any

import requests

DEFAULT_CONTENT_MODEL = os.getenv("CONTENT_MODEL", "mistral:7b")
OLLAMA_BASE_URL = os.getenv("OLLAMA_BASE_URL", "http://localhost:11434").rstrip("/")


def _run_ollama(
    prompt: str,
    model: str | None = None,
    temperature: float = 0.7,
    max_tokens: int = 4096,
    timeout: int = 600,
) -> str:
    """Proper Ollama HTTP call — reliable replacement for subprocess."""
    model_name = model or DEFAULT_CONTENT_MODEL
    url = f"{OLLAMA_BASE_URL}/api/generate"

    payload = {
        "model": model_name,
        "prompt": prompt,
        "stream": False,
        "options": {
            "temperature": temperature,
            "num_predict": max_tokens,
        },
    }

    print(f"  → Calling Ollama: {model_name} (timeout {timeout}s)")

    start = time.time()
    try:
        resp = requests.post(url, json=payload, timeout=timeout)
        resp.raise_for_status()
        data = resp.json()
        return data.get("response", "").strip()
    except requests.Timeout:
        raise RuntimeError(f"Ollama timed out after {time.time()-start:.1f}s")
    except requests.HTTPError as e:
        raise RuntimeError(f"Ollama HTTP error: {e.response.text[:300]}")
    except Exception as e:
        raise RuntimeError(f"Ollama call failed: {e}")


def generate_via_adapter(
    prompt_text: str,
    request: str,
    doc_kind: str,
    profile: Any,
    preferred_backend: str | None = None,
) -> dict:
    backend = (preferred_backend or os.getenv("CONTENT_BACKEND", "template")).lower()

    if backend == "template":
        return {
            "backend": "template",
            "model": None,
            "content": f"# Generated Content\n\n## Request\n{request}\n\n## Draft\nTemplate fallback used.",
            "ok": True,
            "error": None,
        }

    if backend == "ollama":
        model_name = getattr(profile, "model_name", None) or DEFAULT_CONTENT_MODEL
        try:
            content = _run_ollama(
                prompt=prompt_text,
                model=model_name,
                temperature=0.7,
                max_tokens=4096,
                timeout=600,
            )
            return {
                "backend": "ollama",
                "model": model_name,
                "content": content,
                "ok": True,
                "error": None,
            }
        except Exception as e:
            print(f"  ⚠️ Ollama failed, falling back to template: {e}")
            return {
                "backend": "ollama_fallback",
                "model": model_name,
                "content": f"# Generated Content\n\n## Request\n{request}\n\n## Draft\nOllama failed — template fallback used.",
                "ok": False,
                "error": str(e),
            }

    return {
        "backend": "unknown",
        "model": None,
        "content": f"# Generated Content\n\n## Request\n{request}\n\n## Draft\nUnknown backend fallback.",
        "ok": False,
        "error": f"Unsupported backend: {backend}",
    }