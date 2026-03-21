# core/model_preference.py
import psutil
import subprocess
import urllib.request, json, time

def should_use_heavy_coder(self_eval_score: float | None) -> bool:
    """
    Decide whether to trigger DeepCoder 14B.
    Only if:
      - self_eval_score is not None and < 8, AND
      - memory pressure used_pct < 50% (plenty of free RAM).
    """
    if self_eval_score is None:
        return False

    ram = _ram_status()
    used_pct = ram["used_pct"]

    return (self_eval_score < 8.0) and (used_pct < 50.0)


CODER_STANDARD = "qwen2.5-coder:7b"
CODER_INFRA    = "granite-code:8b-instruct"
CODER_HEAVY    = "deepcoder:14b"

INFRA_ROLES = {
    "devops", "sre", "cloud", "dba",
    "database", "security", "infrastructure", "cloud_engineer"
}

INFRA_KEYWORDS = [
    "dockerfile", "docker", "terraform", "ansible",
    "kubernetes", "k8s", "ci/cd", "github actions",
    "nginx", "yaml", "helm", "pipeline", "deploy",
    "sql schema", "migration", "firewall",
    "security audit", "penetration", "vulnerability"
]

HEAVY_KEYWORDS = [
    "full project", "entire app", "multi-file", "architecture",
    "refactor entire", "rewrite", "from scratch",
    "complex logic", "competitive", "algorithm"
]

NON_CODE_PROFILES = {
    # ── Architect / Reasoning ─────────────────────────────────────
    "architect":       {"name": "qwen/qwen3.5-9b",                    "backend": "lmstudio"},
    "system_designer": {"name": "qwen/qwen3.5-9b",                    "backend": "lmstudio"},
    "tech_lead":       {"name": "qwen/qwen3.5-9b",                    "backend": "lmstudio"},
    "solution_architect": {"name": "qwen/qwen3.5-9b",                 "backend": "lmstudio"},
    "api_designer":    {"name": "qwen/qwen3.5-9b",                    "backend": "lmstudio"},

    # ── Business / Strategy ───────────────────────────────────────
    "planner":         {"name": "mistralai/mistral-7b-instruct-v0.3", "backend": "lmstudio"},
    "intake":          {"name": "mistralai/mistral-7b-instruct-v0.3", "backend": "lmstudio"},
    "researcher":      {"name": "mistralai/mistral-7b-instruct-v0.3", "backend": "lmstudio"},
    "product_manager": {"name": "mistralai/mistral-7b-instruct-v0.3", "backend": "lmstudio"},
    "business_analyst":{"name": "mistralai/mistral-7b-instruct-v0.3", "backend": "lmstudio"},
    "marketer":        {"name": "mistralai/mistral-7b-instruct-v0.3", "backend": "lmstudio"},
    "marketing":       {"name": "mistralai/mistral-7b-instruct-v0.3", "backend": "lmstudio"},
    "finance":         {"name": "mistralai/mistral-7b-instruct-v0.3", "backend": "lmstudio"},
    "legal":           {"name": "mistralai/mistral-7b-instruct-v0.3", "backend": "lmstudio"},
    "compliance":      {"name": "mistralai/mistral-7b-instruct-v0.3", "backend": "lmstudio"},
    "hr":              {"name": "mistralai/mistral-7b-instruct-v0.3", "backend": "lmstudio"},
    "sales":           {"name": "mistralai/mistral-7b-instruct-v0.3", "backend": "lmstudio"},
    "scrum_master":    {"name": "mistralai/mistral-7b-instruct-v0.3", "backend": "lmstudio"},
    "project_manager": {"name": "mistralai/mistral-7b-instruct-v0.3", "backend": "lmstudio"},
    "cto":             {"name": "mistralai/mistral-7b-instruct-v0.3", "backend": "lmstudio"},
    "ceo":             {"name": "mistralai/mistral-7b-instruct-v0.3", "backend": "lmstudio"},
    "customer_success":{"name": "mistralai/mistral-7b-instruct-v0.3", "backend": "lmstudio"},

    # ── Review / Design / Critique ────────────────────────────────
    "reviewer":        {"name": "google/gemma-2-9b",                  "backend": "lmstudio"},
    "self_eval":       {"name": "google/gemma-2-9b",                  "backend": "lmstudio"},
    "code_reviewer":   {"name": "google/gemma-2-9b",                  "backend": "lmstudio"},
    "senior_ux":       {"name": "google/gemma-2-9b",                  "backend": "lmstudio"},
    "senior_ui":       {"name": "google/gemma-2-9b",                  "backend": "lmstudio"},
    "designer":        {"name": "google/gemma-2-9b",                  "backend": "lmstudio"},
    "ux_researcher":   {"name": "google/gemma-2-9b",                  "backend": "lmstudio"},
    "critic":          {"name": "google/gemma-2-9b",                  "backend": "lmstudio"},

    # ── Docs / Light tasks ────────────────────────────────────────
    "docs":            {"name": "phi4-mini:latest",                   "backend": "ollama"},
    "documentation":   {"name": "phi4-mini:latest",                   "backend": "ollama"},
    "technical_writer":{"name": "phi4-mini:latest",                   "backend": "ollama"},
    "summarizer":      {"name": "phi4-mini:latest",                   "backend": "ollama"},
    "changelog":       {"name": "phi4-mini:latest",                   "backend": "ollama"},
    "readme":          {"name": "phi4-mini:latest",                   "backend": "ollama"},
}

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
    Returns accurate RAM status for Apple Silicon.
    Uses memory pressure % — correct metric on macOS unified memory.
    """
    mem = psutil.virtual_memory()

    # Try macOS memory_pressure tool for most accurate reading
    try:
        result = subprocess.run(
            ["memory_pressure"],
            capture_output=True, text=True, timeout=3
        )
        # Outputs: "System-wide memory free percentage: 42%"
        for line in result.stdout.splitlines():
            if "free percentage" in line.lower():
                pct_free = int(line.strip().split()[-1].replace("%", ""))
                free_gb  = (pct_free / 100) * (mem.total / (1024**3))
                return {
                    "used_pct":  100 - pct_free,
                    "free_gb":   free_gb,
                    "total_gb":  mem.total / (1024**3),
                    "source":    "memory_pressure"
                }
    except Exception:
        pass

    # Fallback: psutil (less accurate on macOS but usable)
    return {
        "used_pct": mem.percent,
        "free_gb":  mem.available / (1024**3),
        "total_gb": mem.total / (1024**3),
        "source":   "psutil"
    }


def _eject_lmstudio():
    """Unload active LM Studio model."""
    try:
        req = urllib.request.Request(
            "http://localhost:1234/v1/models/unload",
            data=b"{}",
            method="POST",
            headers={"Content-Type": "application/json",
                     "Authorization": "Bearer lm-studio"}
        )
        urllib.request.urlopen(req, timeout=8)
        time.sleep(2)
        print("  🗑️  [model_pref] LM Studio ejected")
    except Exception:
        pass


def get_coder_model(role: str, request: str = "", category: str = "") -> dict:
    _eject_lmstudio()
    ram           = _ram_status()
    used_pct      = ram["used_pct"]
    free_gb       = ram["free_gb"]
    request_lower = (request or "").lower()
    role_lower    = role.lower()

    print(f"  📊 [model_pref] RAM: {used_pct:.0f}% used  {free_gb:.1f}GB free  (via {ram['source']})")

    # Thresholds based on % — works correctly on Apple Silicon
    # <70% used  → safe for any model including granite 8B
    # <85% used  → safe for qwen2.5-coder:7b (4.7GB)
    # <92% used  → phi4-mini only (2.5GB)
    # ≥92% used  → emergency

    # 1. Infra → Granite (needs ~5GB)
    is_infra = (
        category == "devops"
        or role_lower in INFRA_ROLES
        or any(kw in request_lower for kw in INFRA_KEYWORDS)
    )
    if is_infra:
        if used_pct < 70:
            print(f"  🏗️  [model_pref] infra → {CODER_INFRA}")
            return {"name": CODER_INFRA, "backend": "ollama"}
        print(f"  ⚠️  [model_pref] infra RAM tight ({used_pct:.0f}%) → {CODER_STANDARD}")
        return {"name": CODER_STANDARD, "backend": "ollama"}

    # 2. Heavy → DeepCoder 14B (needs ~9GB, <50% used)
    is_heavy = (
        any(kw in request_lower for kw in HEAVY_KEYWORDS)
        or "complex" in request_lower
        or len(request_lower.split()) > 80
    )
    if is_heavy:
        if used_pct < 50:
            print(f"  🔥 [model_pref] heavy → {CODER_HEAVY}")
            return {"name": CODER_HEAVY, "backend": "ollama"}
        print(f"  ⚠️  [model_pref] heavy but RAM {used_pct:.0f}% > 50% → {CODER_STANDARD}")

    # 3. Standard → qwen2.5-coder:7b (needs ~5GB, <85% used)
    if used_pct < 85:
        print(f"  ✅ [model_pref] standard → {CODER_STANDARD}")
        return {"name": CODER_STANDARD, "backend": "ollama"}

    # 4. Emergency fallback
    print(f"  🆘 [model_pref] RAM critical ({used_pct:.0f}%) → phi4-mini")
    return {"name": "phi4-mini:latest", "backend": "ollama"}



def get_model_profile(role: str, request: str = "", category: str = "") -> dict:
    """Single entry point for all role → model resolution."""
    if role.lower() in CODER_ROLES:
        return get_coder_model(role, request, category)

    if role.lower() in NON_CODE_PROFILES:
        return NON_CODE_PROFILES[role.lower()]

    # Smart keyword fallback for unknown roles
    r = role.lower()
    if any(k in r for k in ["code","dev","engineer","mobile","test","debug","qa"]):
        return get_coder_model(role, request, category)
    if any(k in r for k in ["review","eval","design","ux","ui","critic"]):
        return NON_CODE_PROFILES["reviewer"]
    if any(k in r for k in ["doc","write","readme","summary","changelog"]):
        return NON_CODE_PROFILES["docs"]
    if any(k in r for k in ["architect","system","solution","tech_lead"]):
        return NON_CODE_PROFILES["architect"]

    return NON_CODE_PROFILES["planner"]  # default for anything unknown



