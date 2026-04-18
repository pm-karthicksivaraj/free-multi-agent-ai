# ============================================================
# ollama_client.py — Direct Ollama API Client v2.0
#
# Bypasses LiteLLM completely to avoid connection/timeout issues.
# Uses direct HTTP calls to Ollama's native API.
#
# IMPORTANT: Model names MUST match 'ollama list' exactly!
# Your installed models: qwen2.5-coder:7b, mistral:7b, phi4-mini:latest
# ============================================================

import json
import urllib.request
import urllib.error
import time
from dataclasses import dataclass
from typing import Optional, List, Dict, Any

OLLAMA_BASE_URL = "http://localhost:11434"

# Default timeout for all Ollama calls (5 minutes)
DEFAULT_TIMEOUT = 300


@dataclass
class OllamaModel:
    """Information about an Ollama model."""
    name: str
    size: str
    modified: str
    digest: str


@dataclass
class OllamaResponse:
    """Response from Ollama API."""
    content: str
    model: str
    total_duration: float
    load_duration: float
    prompt_eval_count: int
    eval_count: int
    tokens_per_second: float


def ollama_list_models() -> List[OllamaModel]:
    """List all installed Ollama models."""
    try:
        url = f"{OLLAMA_BASE_URL}/api/tags"
        req = urllib.request.Request(url, method="GET")
        
        with urllib.request.urlopen(req, timeout=10) as resp:
            data = json.loads(resp.read().decode())
            
        models = []
        for m in data.get("models", []):
            models.append(OllamaModel(
                name=m.get("name", "unknown"),
                size=_format_size(m.get("size", 0)),
                modified=m.get("modified_at", "unknown"),
                digest=m.get("digest", "")[:12],
            ))
        return models
    except Exception as e:
        print(f"Warning: Could not list Ollama models: {e}")
        return []


def _format_size(size_bytes: int) -> str:
    """Format bytes to human readable size."""
    for unit in ['B', 'KB', 'MB', 'GB']:
        if size_bytes < 1024:
            return f"{size_bytes:.1f} {unit}"
        size_bytes /= 1024
    return f"{size_bytes:.1f} TB"


def ollama_generate(
    model: str,
    prompt: str,
    system: str = "",
    temperature: float = 0.7,
    max_tokens: int = 4096,
    timeout: int = DEFAULT_TIMEOUT,
) -> OllamaResponse:
    """
    Generate a response from Ollama model.
    
    Args:
        model: Model name (MUST match 'ollama list' exactly, e.g., "qwen2.5-coder:7b")
        prompt: User prompt
        system: System prompt (optional)
        temperature: Sampling temperature
        max_tokens: Maximum tokens to generate
        timeout: Request timeout in seconds (default 300s = 5 minutes)
        
    Returns:
        OllamaResponse with content and metadata
        
    Raises:
        RuntimeError: If Ollama connection fails or times out
    """
    url = f"{OLLAMA_BASE_URL}/api/generate"
    
    payload = {
        "model": model,
        "prompt": prompt,
        "stream": False,
        "options": {
            "temperature": temperature,
            "num_predict": max_tokens,
        }
    }
    
    if system:
        payload["system"] = system
    
    data = json.dumps(payload).encode()
    req = urllib.request.Request(
        url,
        data=data,
        method="POST",
        headers={"Content-Type": "application/json"},
    )
    
    start_time = time.time()
    
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            response_data = json.loads(resp.read().decode())
    except urllib.error.URLError as e:
        raise RuntimeError(f"Ollama connection failed: {e.reason}. Is Ollama running? Try: ollama serve")
    except TimeoutError:
        elapsed = time.time() - start_time
        raise RuntimeError(f"Ollama request timed out after {elapsed:.1f}s (limit: {timeout}s). Model may be loading or system is under memory pressure.")
    except json.JSONDecodeError as e:
        raise RuntimeError(f"Ollama returned invalid JSON: {e}")
    
    elapsed = time.time() - start_time
    
    # Parse metrics from Ollama response
    total_duration = response_data.get("total_duration", 0) / 1e9  # nanoseconds to seconds
    load_duration = response_data.get("load_duration", 0) / 1e9
    prompt_eval_count = response_data.get("prompt_eval_count", 0)
    eval_count = response_data.get("eval_count", 0)
    
    # Calculate tokens per second
    tps = eval_count / total_duration if (eval_count > 0 and total_duration > 0) else 0
    
    return OllamaResponse(
        content=response_data.get("response", ""),
        model=model,
        total_duration=total_duration,
        load_duration=load_duration,
        prompt_eval_count=prompt_eval_count,
        eval_count=eval_count,
        tokens_per_second=tps,
    )


def ollama_chat(
    model: str,
    messages: List[Dict[str, str]],
    temperature: float = 0.7,
    max_tokens: int = 4096,
    timeout: int = DEFAULT_TIMEOUT,
) -> OllamaResponse:
    """
    Chat with Ollama model using message format.
    
    Args:
        model: Model name (MUST match 'ollama list' exactly)
        messages: List of {"role": "user/assistant", "content": "..."}
        temperature: Sampling temperature
        max_tokens: Maximum tokens to generate
        timeout: Request timeout in seconds
        
    Returns:
        OllamaResponse with content and metadata
    """
    url = f"{OLLAMA_BASE_URL}/api/chat"
    
    payload = {
        "model": model,
        "messages": messages,
        "stream": False,
        "options": {
            "temperature": temperature,
            "num_predict": max_tokens,
        }
    }
    
    data = json.dumps(payload).encode()
    req = urllib.request.Request(
        url,
        data=data,
        method="POST",
        headers={"Content-Type": "application/json"},
    )
    
    start_time = time.time()
    
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            response_data = json.loads(resp.read().decode())
    except urllib.error.URLError as e:
        raise RuntimeError(f"Ollama connection failed: {e.reason}")
    except TimeoutError:
        elapsed = time.time() - start_time
        raise RuntimeError(f"Ollama request timed out after {elapsed:.1f}s")
    
    elapsed = time.time() - start_time
    
    # Parse response
    total_duration = response_data.get("total_duration", 0) / 1e9
    load_duration = response_data.get("load_duration", 0) / 1e9
    prompt_eval_count = response_data.get("prompt_eval_count", 0)
    eval_count = response_data.get("eval_count", 0)
    
    if eval_count > 0 and total_duration > 0:
        tps = eval_count / total_duration
    else:
        tps = 0.0
    
    # Extract message content
    message = response_data.get("message", {})
    content = message.get("content", "")
    
    return OllamaResponse(
        content=content,
        model=model,
        total_duration=total_duration,
        load_duration=load_duration,
        prompt_eval_count=prompt_eval_count,
        eval_count=eval_count,
        tokens_per_second=tps,
    )


def ollama_show_model(model: str) -> Dict[str, Any]:
    """Get detailed info about a model."""
    try:
        url = f"{OLLAMA_BASE_URL}/api/show"
        payload = {"name": model}
        data = json.dumps(payload).encode()
        req = urllib.request.Request(
            url,
            data=data,
            method="POST",
            headers={"Content-Type": "application/json"},
        )
        
        with urllib.request.urlopen(req, timeout=10) as resp:
            return json.loads(resp.read().decode())
    except Exception:
        return {}


def ollama_is_running() -> bool:
    """Check if Ollama service is running."""
    try:
        url = f"{OLLAMA_BASE_URL}/api/tags"
        req = urllib.request.Request(url, method="GET")
        with urllib.request.urlopen(req, timeout=5) as resp:
            return True
    except Exception:
        return False


# ============================================================
# MODEL ALIASES - Map role names to Ollama models
# IMPORTANT: These MUST match 'ollama list' output exactly!
# ============================================================

MODEL_ALIASES = {
    # Coding models - use qwen2.5-coder:7b (your installed model)
    "coder": "qwen2.5-coder:7b",
    "heavy_coder": "qwen2.5-coder:7b",
    "debug": "qwen2.5-coder:7b",
    "debugger": "qwen2.5-coder:7b",
    "tester": "qwen2.5-coder:7b",
    "security": "qwen2.5-coder:7b",
    
    # Planning models
    "planner": "qwen2.5-coder:7b",
    "planner_pro": "qwen2.5-coder:7b",
    "architect": "qwen2.5-coder:7b",
    "autogen": "qwen2.5-coder:7b",
    
    # Review models
    "review": "qwen2.5-coder:7b",
    "review_pro": "qwen2.5-coder:7b",
    
    # Documentation models - use phi4-mini:latest
    "doc": "phi4-mini:latest",
    "documenter": "phi4-mini:latest",
    "writer": "phi4-mini:latest",
    
    # Marketing models - use mistral:7b
    "marketing": "mistral:7b",
    
    # Fallback
    "general": "qwen2.5-coder:7b",
    "default": "qwen2.5-coder:7b",
}


def get_model_for_role(role: str) -> str:
    """
    Get the Ollama model name for a role.
    
    Args:
        role: Role name (e.g., "coder", "planner", "architect")
        
    Returns:
        Exact Ollama model name from 'ollama list'
    """
    role = (role or "coder").lower().strip()
    return MODEL_ALIASES.get(role, MODEL_ALIASES["default"])


# ============================================================
# SIMPLE LLM WRAPPER CLASS
# ============================================================

class OllamaLLM:
    """
    Simple LLM wrapper that uses direct Ollama API calls.
    No LiteLLM or OpenAI dependencies.
    """
    
    def __init__(
        self,
        model: str = "qwen2.5-coder:7b",
        temperature: float = 0.7,
        max_tokens: int = 4096,
        system_prompt: str = "",
        timeout: int = DEFAULT_TIMEOUT,
    ):
        self.model = model
        self.temperature = temperature
        self.max_tokens = max_tokens
        self.system_prompt = system_prompt
        self.timeout = timeout
        
        # Stats from last call
        self.last_response: Optional[OllamaResponse] = None
    
    def __call__(self, prompt: str) -> str:
        """Call the LLM with a prompt."""
        return self.generate(prompt)
    
    def generate(self, prompt: str) -> str:
        """Generate a response."""
        self.last_response = ollama_generate(
            model=self.model,
            prompt=prompt,
            system=self.system_prompt,
            temperature=self.temperature,
            max_tokens=self.max_tokens,
            timeout=self.timeout,
        )
        return self.last_response.content
    
    def chat(self, messages: List[Dict[str, str]]) -> str:
        """Chat with message format."""
        self.last_response = ollama_chat(
            model=self.model,
            messages=messages,
            temperature=self.temperature,
            max_tokens=self.max_tokens,
            timeout=self.timeout,
        )
        return self.last_response.content
    
    @property
    def stats(self) -> Dict[str, Any]:
        """Get stats from last response."""
        if not self.last_response:
            return {}
        return {
            "model": self.last_response.model,
            "total_duration": f"{self.last_response.total_duration:.2f}s",
            "load_duration": f"{self.last_response.load_duration:.2f}s",
            "prompt_tokens": self.last_response.prompt_eval_count,
            "completion_tokens": self.last_response.eval_count,
            "tokens_per_second": f"{self.last_response.tokens_per_second:.1f}",
        }


def get_ollama_llm(role: str, **kwargs) -> OllamaLLM:
    """
    Get an OllamaLLM instance for a role.
    
    Args:
        role: Role name (e.g., "coder", "planner")
        **kwargs: Additional arguments passed to OllamaLLM
        
    Returns:
        OllamaLLM instance configured for that role
    """
    model = get_model_for_role(role)
    return OllamaLLM(model=model, **kwargs)


# --- Compatibility wrappers for higher-level callers ---


def call_ollama(
    model: str,
    prompt: str,
    system: str = "",
    temperature: float = 0.7,
    max_tokens: int = 4096,
    timeout: int = DEFAULT_TIMEOUT,
):
    """
    Backwards-compatible wrapper so callers can use
    llm.ollama_client.call_ollama(...).
    """
    return ollama_generate(
        model=model,
        prompt=prompt,
        system=system,
        temperature=temperature,
        max_tokens=max_tokens,
        timeout=timeout,
    )


def generate(
    model: str,
    prompt: str,
    system: str = "",
    temperature: float = 0.7,
    max_tokens: int = 4096,
    timeout: int = DEFAULT_TIMEOUT,
):
    """
    Alias for call_ollama; kept for simple generate-style APIs.
    """
    return call_ollama(
        model=model,
        prompt=prompt,
        system=system,
        temperature=temperature,
        max_tokens=max_tokens,
        timeout=timeout,
    )

__all__ = [
    "ollama_list_models",
    "ollama_generate",
    "ollama_chat",
    "ollama_show_model",
    "ollama_is_running",
    "get_model_for_role",
    "OllamaLLM",
    "get_ollama_llm",
    "MODEL_ALIASES",
    "OllamaModel",
    "OllamaResponse",
    "DEFAULT_TIMEOUT",
    "call_ollama",
    "generate",
]
