# core/model_preference.py
import psutil
import subprocess
import urllib.request, json, time


# ── Coder model constants (Ollama) ────────────────────────────

CODER_STANDARD = "qwen2.5-coder:7b"     # main coder
DOC_FALLBACK   = "phi4-mini:latest"     # emergency when RAM is tight


CODER_ROLES = {
    "coder", "heavycoder", "senior_mobile", "senior_frontend",
    "senior_backend", "senior_fullstack", "senior_data_engineer",
    "senior_data_scientist", "devops", "cloud_engineer", "security",
    "database", "dba", "tester", "qa", "automation_tester",
    "debugger", "refactor", "sre", "infrastructure"
}


def _avail_ram() -> float:
    return psutil.virtual_memory().available / (1024 ** 3)


def _ram_status() -> dict:
    """
    Returns RAM status for Apple Silicon.
    Uses memory pressure % when available, otherwise psutil.
    """
    mem = psutil.virtual_memory()

    # Try macOS memory_pressure tool for most accurate reading
    try:
        result = subprocess.run(
            ["memory_pressure"],
            capture_output=True, text=True, timeout=3
        )
        # Example: "System-wide memory free percentage: 42%"
        for line in result.stdout.splitlines():
            if "free percentage" in line.lower():
                pct_free = int(line.strip().split()[-1].replace("%", ""))
                free_gb  = (pct_free / 100) * (mem.total / (1024**3))
                return {
                    "used_pct":  100 - pct_free,
                    "free_gb":   free_gb,
                    "total_gb":  mem.total / (1024**3),
                    "source":    "memory_pressure",
                }
    except Exception:
        pass

    # Fallback: psutil (less accurate on macOS but usable)
    return {
        "used_pct": mem.percent,
        "free_gb":  mem.available / (1024**3),
        "total_gb": mem.total / (1024**3),
        "source":   "psutil",
    }


def _eject_lmstudio():
    """Unload active LM Studio model (best-effort)."""
    try:
        req = urllib.request.Request(
            "http://localhost:1234/v1/models/unload",
            data=b"{}",
            method="POST",
            headers={
                "Content-Type": "application/json",
                "Authorization": "Bearer lm-studio",
            },
        )
        urllib.request.urlopen(req, timeout=8)
        time.sleep(2)
        print("  🗑️  [model_pref] LM Studio ejected")
    except Exception:
        pass


def get_coder_model(role: str, request: str = "", category: str = "") -> dict:
    """
    Decide which Ollama coder to use.

    For now:
      - Prefer qwen2.5-coder:7b while RAM used_pct < 90%.
      - Fallback to phi4-mini:latest when RAM is very tight.
    """
    ram           = _ram_status()
    used_pct      = ram["used_pct"]
    free_gb       = ram["free_gb"]
    request_lower = (request or "").lower()

    print(
        f"  📊 [model_pref] RAM: {used_pct:.0f}% used  "
        f"{free_gb:.1f}GB free  (via {ram['source']})"
    )

    # Normal path → Qwen2.5-Coder 7B
    if used_pct < 90:
        print(f"  ✅ [model_pref] standard coder → {CODER_STANDARD}")
        return {"name": CODER_STANDARD, "backend": "ollama"}

    # Emergency fallback → Phi-4-Mini
    print(
        f"  🆘 [model_pref] RAM critical ({used_pct:.0f}%) "
        f"→ {DOC_FALLBACK}"
    )
    return {"name": DOC_FALLBACK, "backend": "ollama"}


# ── Non-code profiles — fixed mapping to installed models ─────

NON_CODE_PROFILES = {
    # ── Architect / Reasoning (Qwen3.5-9B-MLX, LM Studio) ─────
    "architect": {
        "name": "qwen3.5-9b-mlx",
        "backend": "lmstudio",
    },
    "system_designer": {
        "name": "qwen3.5-9b-mlx",
        "backend": "lmstudio",
    },
    "tech_lead": {
        "name": "qwen3.5-9b-mlx",
        "backend": "lmstudio",
    },
    "solution_architect": {
        "name": "qwen3.5-9b-mlx",
        "backend": "lmstudio",
    },
    "api_designer": {
        "name": "qwen3.5-9b-mlx",
        "backend": "lmstudio",
    },

    # ── Planner / Research / Strategy (Qwen3.5-9B-MLX) ─────────
    "planner": {
        "name": "qwen3.5-9b-mlx",
        "backend": "lmstudio",
    },
    "intake": {
        "name": "qwen3.5-9b-mlx",
        "backend": "lmstudio",
    },
    "researcher": {
        "name": "qwen3.5-9b-mlx",
        "backend": "lmstudio",
    },
    "business_analyst": {
        "name": "qwen3.5-9b-mlx",
        "backend": "lmstudio",
    },

    # ── Product / Marketing / Go-to-market (Mistral-7B) ────────
    "product_manager": {
        "name": "mistralai/mistral-7b-instruct-v0.3",
        "backend": "lmstudio",
    },
    "marketer": {
        "name": "mistralai/mistral-7b-instruct-v0.3",
        "backend": "lmstudio",
    },
    "marketing": {
        "name": "mistralai/mistral-7b-instruct-v0.3",
        "backend": "lmstudio",
    },
    "sales": {
        "name": "mistralai/mistral-7b-instruct-v0.3",
        "backend": "lmstudio",
    },
    "customer_success": {
        "name": "mistralai/mistral-7b-instruct-v0.3",
        "backend": "lmstudio",
    },
    "scrum_master": {
        "name": "mistralai/mistral-7b-instruct-v0.3",
        "backend": "lmstudio",
    },
    "project_manager": {
        "name": "mistralai/mistral-7b-instruct-v0.3",
        "backend": "lmstudio",
    },

    # ── Docs / HR / Support (Phi-4-Mini, Ollama) ───────────────
    "docs": {
        "name": "phi4-mini:latest",
        "backend": "ollama",
    },
    "documentation": {
        "name": "phi4-mini:latest",
        "backend": "ollama",
    },
    "technical_writer": {
        "name": "phi4-mini:latest",
        "backend": "ollama",
    },
    "summarizer": {
        "name": "phi4-mini:latest",
        "backend": "ollama",
    },
    "changelog": {
        "name": "phi4-mini:latest",
        "backend": "ollama",
    },
    "readme": {
        "name": "phi4-mini:latest",
        "backend": "ollama",
    },

    # ── General leadership / unknown business roles (planner) ──
    "finance": {
        "name": "qwen3.5-9b-mlx",
        "backend": "lmstudio",
    },
    "legal": {
        "name": "qwen3.5-9b-mlx",
        "backend": "lmstudio",
    },
    "compliance": {
        "name": "qwen3.5-9b-mlx",
        "backend": "lmstudio",
    },
    "hr": {
        "name": "qwen3.5-9b-mlx",
        "backend": "lmstudio",
    },
    "cto": {
        "name": "qwen3.5-9b-mlx",
        "backend": "lmstudio",
    },
    "ceo": {
        "name": "qwen3.5-9b-mlx",
        "backend": "lmstudio",
    },

    # Generic reviewer (Qwen3.5-9B-MLX as strict reviewer)
    "reviewer": {
        "name": "qwen3.5-9b-mlx",
        "backend": "lmstudio",
    },
    "self_eval": {
        "name": "qwen3.5-9b-mlx",
        "backend": "lmstudio",
    },
    "code_reviewer": {
        "name": "qwen3.5-9b-mlx",
        "backend": "lmstudio",
    },
}


def get_model_profile(role: str, request: str = "", category: str = "") -> dict:
    """
    Single entry point for all role → model resolution.
    Returns dict: {"name": <model_id>, "backend": "lmstudio"|"ollama"}.
    """
    role_lower = (role or "").lower()

    # 1) Explicit coder roles → Ollama coder selection
    if role_lower in CODER_ROLES:
        return get_coder_model(role, request, category)

    # 2) Explicit non-code profile mapping
    if role_lower in NON_CODE_PROFILES:
        return NON_CODE_PROFILES[role_lower]

    # 3) Smart keyword fallback for unknown roles
    if any(k in role_lower for k in ["code", "dev", "engineer", "mobile", "test", "debug", "qa"]):
        return get_coder_model(role, request, category)

    if any(k in role_lower for k in ["review", "eval", "design", "ux", "ui", "critic"]):
        return NON_CODE_PROFILES["reviewer"]

    if any(k in role_lower for k in ["doc", "write", "readme", "summary", "changelog"]):
        return NON_CODE_PROFILES["docs"]

    if any(k in role_lower for k in ["architect", "system", "solution", "tech_lead"]):
        return NON_CODE_PROFILES["architect"]

    # 4) Default fallback → planner brain (Qwen3.5-9B-MLX)
    return NON_CODE_PROFILES["planner"]
