# ============================================================
# engines/strategy_engine/nodes/planner_node.py — v4.0
#
# Universal rewrite goals:
# - Canonical request handling: original_request > user_request > request
# - No Flutter-first defaults for non-Flutter stacks
# - Stack-aware prompt rules for frontend/backend/mobile/devops/data/ML
# - Generic task DAG roles instead of hardcoded senior_flutter_dev
# - Generic infra/feature split, not Flutter-only
# - Safer section extraction and required-files parsing
# - Preserve original_request; avoid request drift across nodes
# - Keep split task metadata aligned with returned task dicts
# ============================================================
from __future__ import annotations

import os
import re
import sys
import traceback
from typing import Any, Dict, List, Optional, Tuple
import engines.flutter_engine.request_gates
from engines.flutter_engine.request_gates import filter_required_files

# ── Project root on sys.path ─────────────────────────────────
_NODE_DIR = os.path.dirname(os.path.abspath(__file__))
_ENGINE_DIR = os.path.abspath(os.path.join(_NODE_DIR, ".."))
_PROJECT_ROOT = os.path.abspath(os.path.join(_ENGINE_DIR, "..", ".."))
_META_DIR = os.path.join(_PROJECT_ROOT, "meta_orchestrator")

for _p in (_PROJECT_ROOT, _META_DIR):
    if _p not in sys.path:
        sys.path.insert(0, _p)

# ── Guarded imports ──────────────────────────────────────────
try:
    from core.progress_display import NodeProgress
except ImportError:
    class NodeProgress:  # type: ignore
        def __init__(self, *a, **kw): pass
        def start(self): pass
        def stop(self, label: str = "", color: str = "") -> None: pass
        def set_active(self, node: str) -> None: pass
        def __enter__(self): return self
        def __exit__(self, *_) -> bool: return False

try:
    from meta_orchestrator.state import BuildState, compute_error_hash
except ImportError:
    BuildState = dict  # type: ignore
    def compute_error_hash(value) -> str:  # type: ignore
        return str(abs(hash(str(value))))

try:
    from core.model_manager import release_agent_slot as _release_agent_slot
except ImportError:
    def _release_agent_slot(name: str) -> None: pass  # type: ignore

try:
    from model_manager import switch_for_agent, eject_after_agent
except ImportError:
    def switch_for_agent(role: str, **kwargs) -> None: pass  # type: ignore
    def eject_after_agent(role: str) -> None: pass  # type: ignore

try:
    from meta_orchestrator.task_model import Task
    from meta_orchestrator.task_engine import tasks_to_dicts
    from meta_orchestrator.memory.tasks import save_tasks
    _TASK_OK = True
except ImportError:
    Task = None  # type: ignore
    _TASK_OK = False
    def tasks_to_dicts(tasks): return []  # type: ignore
    def save_tasks(tasks): pass  # type: ignore

try:
    from meta_orchestrator.persona_manager import select_department_persona
except ImportError:
    def select_department_persona(state, department=""):  # type: ignore
        class _FP:
            role_id = "planner"
            department = "product_development"
        return _FP()

try:
    from meta_orchestrator.todos_engine import TodosEngine
    _TODOS_OK = True
except ImportError:
    _TODOS_OK = False

try:
    from memory.vector_store import load_lessons_semantic as load_lessons
    _LESSONS_OK = True
except ImportError:
    _LESSONS_OK = False
    def load_lessons(domain="", request="", top_k=6, max_chars=2000) -> str:  # type: ignore
        return ""

try:
    from core.config import get_domain, get_department
    _DOMAIN_CFG_OK = True
except ImportError:
    _DOMAIN_CFG_OK = False
    get_domain = get_department = None  # type: ignore


# ── Logging / LLM helpers ────────────────────────────────────
def _log(msg: str) -> None:
    try:
        from core.utils import log_to_file
        log_to_file(msg)
    except Exception:
        pass


def _get_planner_llm():
    try:
        from llm_config import qwen3_8b
        return qwen3_8b
    except ImportError:
        try:
            from llm_config import qwen25_coder
            return qwen25_coder
        except ImportError as e:
            raise RuntimeError(f"No LLM available for planner_node: {e}") from e


# ── Generic helpers ──────────────────────────────────────────
def _safe_str(value: Any) -> str:
    return str(value or "").strip()


def _norm_rel(path: str) -> str:
    return str(path or "").replace("\\", "/").strip().lstrip("./")


def _unique_keep_order(items: List[str]) -> List[str]:
    out: List[str] = []
    seen = set()
    for item in items:
        if item and item not in seen:
            seen.add(item)
            out.append(item)
    return out


def _resolve_request(state: Dict[str, Any]) -> str:
    for key in ("original_request", "user_request", "request", "prompt"):
        value = state.get(key)
        if isinstance(value, str) and value.strip():
            return value.strip()
    return ""


def _resolve_mode(state: Dict[str, Any]) -> str:
    mode = _safe_str(state.get("project_mode") or state.get("mode") or "new").lower()
    return "existing" if mode == "existing" else "new"


def _resolve_framework(state: Dict[str, Any], request: str) -> str:
    explicit = _safe_str(state.get("framework"))
    if explicit:
        return explicit

    hay = request.lower()
    if any(k in hay for k in ["flutter", "dart"]):
        return "Flutter"
    if any(k in hay for k in ["react native", "expo"]):
        return "React Native"
    if "react" in hay or "next.js" in hay or "nextjs" in hay:
        return "React"
    if "vue" in hay or "nuxt" in hay:
        return "Vue"
    if "angular" in hay:
        return "Angular"
    if "fastapi" in hay:
        return "FastAPI"
    if "django" in hay:
        return "Django"
    if "flask" in hay:
        return "Flask"
    if "express" in hay or "node" in hay or "nestjs" in hay:
        return "Node"
    if any(k in hay for k in ["docker", "terraform", "kubernetes", "helm", "ansible", "github actions"]):
        return "DevOps"
    if any(k in hay for k in ["pytorch", "tensorflow", "machine learning", "model training", "inference"]):
        return "ML"
    if any(k in hay for k in ["etl", "airflow", "spark", "pipeline", "data engineering"]):
        return "Data"
    return "General"


def _resolve_language(state: Dict[str, Any], framework: str, request: str) -> str:
    explicit = _safe_str(state.get("language"))
    if explicit:
        return explicit

    fw = framework.lower()
    req = request.lower()
    if "flutter" in fw or "dart" in fw:
        return "Dart"
    if "react" in fw or "vue" in fw or "angular" in fw or "node" in fw:
        return "TypeScript" if "typescript" in req or "ts" in req else "JavaScript/TypeScript"
    if "fastapi" in fw or "django" in fw or "flask" in fw or "ml" in fw or "data" in fw:
        return "Python"
    if "devops" in fw:
        return "YAML / Shell / IaC"
    return "Auto-detect"


def _detect_stack(request: str, framework: str, project_type: str, domain: str, language: str) -> Dict[str, bool]:
    hay = " ".join([request or "", framework or "", project_type or "", domain or "", language or ""]).lower()
    return {
        "flutter": any(k in hay for k in ["flutter", "dart"]),
        "react_native": any(k in hay for k in ["react native", "expo"]),
        "react": any(k in hay for k in ["react", "next.js", "nextjs", "next "]),
        "vue": any(k in hay for k in ["vue", "nuxt"]),
        "angular": "angular" in hay,
        "node": any(k in hay for k in ["node", "express", "nestjs", "nest "]),
        "python_api": any(k in hay for k in ["fastapi", "django", "flask", "python api"]),
        "devops": any(k in hay for k in ["docker", "kubernetes", "terraform", "helm", "ansible", "github actions", "devops"]),
        "data": any(k in hay for k in ["etl", "airflow", "spark", "pipeline", "data engineering"]),
        "ml": any(k in hay for k in ["ml", "machine learning", "pytorch", "tensorflow", "model training", "inference"]),
        "frontend": any(k in hay for k in ["frontend", "ui", "web app", "spa"]),
        "backend": any(k in hay for k in ["backend", "api", "service", "server"]),
        "mobile": any(k in hay for k in ["mobile", "ios", "android"]),
    }


def _stack_name(stack: Dict[str, bool]) -> str:
    if stack["flutter"]:
        return "flutter"
    if stack["react_native"]:
        return "react_native"
    if stack["react"]:
        return "react"
    if stack["vue"]:
        return "vue"
    if stack["angular"]:
        return "angular"
    if stack["python_api"]:
        return "python_api"
    if stack["node"]:
        return "node"
    if stack["devops"]:
        return "devops"
    if stack["data"]:
        return "data"
    if stack["ml"]:
        return "ml"
    return "general"


def _extract_package_name_from_request(request: str) -> str:
    patterns = [
        r"package\s+name\s*[:\-]\s*([\w.]+)",
        r"pub\.?dev\s+name\s*[:\-]\s*([\w.]+)",
        r"\bpackage\s*[:\-]\s*([\w.]+)",
        r"\bapp\s+name\s*[:\-]\s*([\w.]+)",
        r"\bservice\s+name\s*[:\-]\s*([\w.]+)",
        r"\bproject\s+name\s*[:\-]\s*([\w.]+)",
    ]
    for pat in patterns:
        m = re.search(pat, request, re.IGNORECASE)
        if not m:
            continue
        candidate = m.group(1).strip().rstrip(".")
        if re.match(r"^[a-z][a-z0-9_.-]*$", candidate, re.IGNORECASE) and len(candidate) > 2:
            parts = candidate.split(".")
            normalized = parts[-1].lower().replace("-", "_")
            if re.match(r"^[a-z][a-z0-9_]*$", normalized):
                return normalized
    return ""


def _needs_i18n(request: str) -> bool:
    req = request.lower()
    patterns = [
        r"\bl10n\b", r"\bi18n\b", r"\bintl\b", r"locali[sz]", r"translation",
        r"multilingual", r"multi[- ]language", r"\barb\b", r"\blocale\b", r"language support",
    ]
    return any(re.search(p, req) for p in patterns)


_LANG_NAME_MAP = {
    "english": "en", "vietnamese": "vi", "french": "fr", "german": "de", "spanish": "es",
    "portuguese": "pt", "japanese": "ja", "chinese": "zh", "korean": "ko", "arabic": "ar",
    "hindi": "hi", "italian": "it", "russian": "ru", "turkish": "tr", "thai": "th",
    "dutch": "nl", "polish": "pl", "swedish": "sv", "norwegian": "no", "danish": "da",
    "finnish": "fi", "indonesian": "id", "malay": "ms", "hebrew": "he",
}


def _extract_locales_from_request(request: str) -> List[str]:
    found: List[str] = []
    for m in re.finditer(r"\b([a-z]{2})(?:-[A-Z]{2})?\b", request, re.IGNORECASE):
        code = m.group(1).lower()
        if code in _LANG_NAME_MAP.values() and code not in found:
            found.append(code)

    lowered = request.lower()
    for name, code in _LANG_NAME_MAP.items():
        if name in lowered and code not in found:
            found.append(code)

    if _needs_i18n(request) and "en" not in found:
        found.insert(0, "en")
    return found


def _compact(text: str, limit: int) -> str:
    text = _safe_str(text)
    if len(text) <= limit:
        return text
    return text[: max(0, limit - 40)] + "\n...[truncated]..."


# ── Stack-specific planning rules ────────────────────────────
def _get_arch_rules(stack_key: str) -> str:
    rules = {
        "flutter": """
STACK RULES — FLUTTER
- Only require l10n files if localisation is explicitly requested.
- Only require build_runner / Hive generator if codegen or Hive models are actually needed.
- Keep app.dart/router/theme layers optional unless the request clearly needs them.
- Do not assume Riverpod, GoRouter, Hive, Firebase, or multi-screen architecture unless requested.
""".strip(),
        "react": """
STACK RULES — REACT / NEXT
- TypeScript unless JavaScript is explicitly requested.
- Only add router, state library, auth, i18n, or API client layers if requested or clearly justified.
- Keep app structure minimal for simple features; expand only when complexity requires it.
""".strip(),
        "vue": """
STACK RULES — VUE / NUXT
- Prefer TypeScript unless JavaScript is explicitly requested.
- Only add Pinia, i18n, router complexity, or composable layers if the request needs them.
- Preserve framework conventions; do not invent unrelated layers.
""".strip(),
        "angular": """
STACK RULES — ANGULAR
- Prefer standalone components unless the request or codebase requires module-heavy structure.
- Add services, interceptors, guards, and routing only when justified by the request.
- Keep feature modules and shared layers proportional to complexity.
""".strip(),
        "python_api": """
STACK RULES — PYTHON BACKEND
- Separate settings/config, schemas/models, services, and routes when complexity requires it.
- Use environment variables instead of hardcoded secrets.
- Only add ORM, auth, migrations, celery, redis, or background jobs if requested.
""".strip(),
        "node": """
STACK RULES — NODE BACKEND
- Keep manifest and config first, then routes/controllers/services.
- Use environment variables instead of hardcoded secrets.
- Only add ORM, auth, queues, caching, websockets, or workers when requested.
""".strip(),
        "devops": """
STACK RULES — DEVOPS
- Prefer reproducible, idempotent configuration.
- Only add Docker, Compose, CI/CD, Kubernetes, Helm, or Terraform files when requested.
- Never hardcode secrets, tokens, project IDs, or account numbers.
""".strip(),
        "data": """
STACK RULES — DATA ENGINEERING
- Separate ingestion, transformation, orchestration, and config.
- Make storage paths, credentials, and environment settings explicit but not hardcoded.
- Only add Airflow/Spark/dbt/etc. if requested.
""".strip(),
        "ml": """
STACK RULES — ML / AI
- Separate training, inference, config, and utilities.
- No fake checkpoints, fake metrics, or placeholder model paths.
- Only add experiment tracking, GPU configs, or deployment files if requested.
""".strip(),
        "general": """
STACK RULES — GENERAL
- Use the smallest correct architecture that satisfies the request.
- Do not invent libraries, services, or files that the request does not justify.
""".strip(),
    }
    return rules.get(stack_key, rules["general"])


def _build_pipeline_hint(stack_key: str, needs_i18n: bool) -> str:
    if stack_key == "flutter":
        lines = ["flutter pub get"]
        if "yes" == "yes":
            pass
        if needs_i18n:
            lines.append("flutter gen-l10n")
        lines.append("flutter analyze")
        return "\n".join(lines)

    if stack_key in {"react", "vue", "angular", "node"}:
        return "\n".join([
            "install dependencies",
            "run lint",
            "run typecheck if TypeScript is used",
            "run tests if tests are generated",
            "run build if the project requires a build step",
        ])

    if stack_key == "python_api":
        return "\n".join([
            "install dependencies",
            "run static checks if configured",
            "run tests if tests are generated",
            "start app with environment variables from .env.example",
        ])

    if stack_key == "devops":
        return "\n".join([
            "validate configuration syntax",
            "run dry-run / plan step where applicable",
            "verify secrets are externalized",
        ])

    if stack_key in {"data", "ml"}:
        return "\n".join([
            "install dependencies",
            "run syntax/static checks",
            "run tests if generated",
            "validate entry points and config wiring",
        ])

    return "\n".join([
        "install dependencies",
        "run lint/static checks if configured",
        "run tests if generated",
    ])


# ── Section extraction ───────────────────────────────────────
def _extract_section(text: str, start_marker: str, end_marker: Optional[str]) -> str:
    idx = text.lower().find(start_marker.lower())
    if idx == -1:
        return ""
    idx += len(start_marker)
    if end_marker:
        end_idx = text.lower().find(end_marker.lower(), idx)
        return text[idx:end_idx].strip() if end_idx != -1 else text[idx:].strip()
    return text[idx:].strip()


def _extract_heading_block(text: str, heading: str) -> str:
    pattern = re.compile(
        rf"^\s*#+\s*{re.escape(heading)}\s*$([\s\S]*?)(?=^\s*#+\s+\S|\Z)",
        re.IGNORECASE | re.MULTILINE,
    )
    m = pattern.search(text)
    return m.group(1).strip() if m else ""


def _extract_prd(text: str) -> str:
    prd = _extract_heading_block(text, "PRD")
    if prd:
        return prd
    prd = _extract_heading_block(text, "PRODUCT REQUIREMENTS")
    if prd:
        return prd
    return _extract_section(text, "## PRD", "## PLAN")


def _extract_plan(text: str) -> str:
    plan = _extract_heading_block(text, "PLAN")
    if plan:
        return plan
    return _extract_section(text, "## PLAN", "## API CONTRACT")


def _extract_contract(text: str) -> str:
    contract = _extract_heading_block(text, "API CONTRACT")
    if contract:
        return contract
    return _extract_section(text, "## API CONTRACT", None)


def _extract_checklist(plan: str, prd: str = "") -> List[str]:
    checklist: List[str] = []

    for source in filter(None, [
        _extract_heading_block(plan, "FEATURES"),
        _extract_section(plan, "### FEATURES", "###"),
        _extract_heading_block(prd, "CORE FEATURES"),
    ]):
        for line in source.splitlines():
            s = line.strip()
            m = re.match(r"^[-*•]\s+(.+)$", s) or re.match(r"^\d+\.\s+(.+)$", s)
            if m:
                item = m.group(1).strip()
                if len(item) > 4 and item not in checklist:
                    checklist.append(item)

    return checklist[:25]


_FILE_PATH_RE = re.compile(
    r"\b("
    r"(?:src|lib|app|pages|components|features|routes|controllers|services|repositories|api|server|client|web|android|ios|infra|terraform|helm|k8s|docker|scripts|tests|test|assets|config|docs)"
    r"/[\w./-]+\.[A-Za-z0-9]+"
    r")\b"
)

_ROOT_FILES_RE = re.compile(
    r"\b("
    r"pubspec\.yaml|analysis_options\.yaml|l10n\.yaml|package\.json|package-lock\.json|pnpm-lock\.yaml|yarn\.lock|"
    r"requirements\.txt|pyproject\.toml|poetry\.lock|Pipfile|Dockerfile|docker-compose\.ya?ml|"
    r"\.env\.example|\.env\.sample|tsconfig\.json|vite\.config\.(?:ts|js)|next\.config\.(?:js|mjs|ts)|"
    r"nuxt\.config\.(?:ts|js)|angular\.json|terraform\.tfvars\.example|README\.md|Makefile|"
    r"Cargo\.toml|go\.mod"
    r")\b"
)


def _extract_required_files(plan: str, request: str = "", project: str = "") -> List[str]:
    files: List[str] = []
    struct = (
        _extract_heading_block(plan, "PROJECT STRUCTURE")
        or _extract_section(plan, "### PROJECT STRUCTURE", "###")
        or plan
    )

    for line in struct.splitlines():
        for m in _FILE_PATH_RE.finditer(line):
            rel = _norm_rel(m.group(1))
            if rel and rel not in files:
                files.append(rel)
        for m in _ROOT_FILES_RE.finditer(line):
            rel = _norm_rel(m.group(1))
            if rel and rel not in files:
                files.append(rel)

    # ── Post-filter: remove files the LLM hallucinated for simple apps ──
    if request:
        files = filter_required_files(files, request, project)

    return files[:80]


def _validate_plan(plan: str, stack_key: str) -> List[str]:
    warnings: List[str] = []
    low = plan.lower()

    generic_sections = ["project structure", "features", "edge cases"]
    for section in generic_sections:
        if section not in low:
            warnings.append(f"Plan missing section: '{section}'")

    if stack_key == "flutter":
        for section in ["state management", "navigation", "data model", "ui layout"]:
            if section not in low:
                warnings.append(f"Flutter plan missing section: '{section}'")
    elif stack_key in {"react", "vue", "angular"}:
        for section in ["state management", "ui layout"]:
            if section not in low:
                warnings.append(f"Frontend plan missing section: '{section}'")
    elif stack_key in {"python_api", "node"}:
        for section in ["data model"]:
            if section not in low:
                warnings.append(f"Backend plan missing section: '{section}'")

    return warnings


def _validate_contract(contract: str, stack_key: str) -> List[str]:
    warnings: List[str] = []
    low = contract.lower()

    has_class_like = bool(re.search(r"\b(class|interface|schema|model|endpoint|route|screen|component)\b", low))
    if not has_class_like:
        warnings.append("API contract defines no classes, interfaces, schemas, endpoints, screens, or components")

    has_member_like = bool(re.search(r"\b(method|property|props|fields?|parameters?|returns?|request|response)\b", low))
    if not has_member_like:
        warnings.append("API contract defines no methods, fields, props, parameters, or returns")

    return warnings


# ── Task builder ─────────────────────────────────────────────
def _choose_arch_role(stack_key: str) -> str:
    if stack_key == "devops":
        return "platform_architect"
    if stack_key in {"data", "ml"}:
        return "solution_architect"
    return "solution_architect"


def _choose_impl_role(stack_key: str) -> str:
    mapping = {
        "flutter": "senior_mobile_dev",
        "react_native": "senior_mobile_dev",
        "react": "senior_frontend_dev",
        "vue": "senior_frontend_dev",
        "angular": "senior_frontend_dev",
        "python_api": "senior_backend_dev",
        "node": "senior_backend_dev",
        "devops": "senior_devops_engineer",
        "data": "senior_data_engineer",
        "ml": "senior_ml_engineer",
        "general": "senior_fullstack_dev",
    }
    return mapping.get(stack_key, "senior_fullstack_dev")


def _choose_test_role(stack_key: str) -> str:
    if stack_key == "devops":
        return "qa_engineer"
    if stack_key in {"data", "ml"}:
        return "qa_engineer"
    return "qa_engineer"


def _make_initial_tasks(state: Dict[str, Any], checklist: List[str], stack_key: str, required_files: List[str]) -> List[Any]:
    if not _TASK_OK:
        return []

    project_id = (state.get("project") or {}).get("id", "") or state.get("run_id", "")
    package_name = _safe_str(state.get("package_name") or "my_app")
    complexity = _safe_str(state.get("complexity") or "simple").lower()
    mode = _resolve_mode(state)

    tasks: List[Any] = []

    t_arch = Task(
        parent_project_id=project_id,
        title="Define architecture and project structure",
        description=f"Translate the approved plan into a concrete implementation structure for {package_name}.",
        department="engineering",
        role_required=_choose_arch_role(stack_key),
        category="feature",
        priority=1,
        tags=["architecture", stack_key, mode],
        metadata={
            "stack": stack_key,
            "project_mode": mode,
            "required_files": required_files,
        },
    )
    tasks.append(t_arch)

    t_impl = Task(
        parent_project_id=project_id,
        title="Implement core features",
        description=f"Implement the planned features for {package_name} using the approved architecture and contract.",
        department="engineering",
        role_required=_choose_impl_role(stack_key),
        category="feature",
        priority=2,
        depends_on=[t_arch.id],
        tags=["implementation", stack_key],
        metadata={
            "stack": stack_key,
            "project_mode": mode,
            "required_files": required_files,
            "acceptance_criteria": checklist,
        },
    )
    tasks.append(t_impl)

    if complexity in {"moderate", "complex"}:
        t_int = Task(
            parent_project_id=project_id,
            title="Integrate end-to-end flows",
            description="Wire layers together and verify main flows work end to end.",
            department="engineering",
            role_required=_choose_impl_role(stack_key),
            category="feature",
            priority=3,
            depends_on=[t_impl.id],
            tags=["integration", stack_key],
            metadata={"stack": stack_key, "project_mode": mode},
        )
        tasks.append(t_int)

    if complexity == "complex":
        t_review = Task(
            parent_project_id=project_id,
            title="Review UX, reliability, and edge cases",
            description="Perform a quality pass on UX, resilience, accessibility, and edge cases.",
            department="design" if stack_key in {"flutter", "react_native", "react", "vue", "angular"} else "engineering",
            role_required="ux_engineer" if stack_key in {"flutter", "react_native", "react", "vue", "angular"} else _choose_impl_role(stack_key),
            category="review",
            priority=4,
            depends_on=[tasks[-1].id],
            tags=["review", stack_key],
            metadata={"stack": stack_key, "project_mode": mode},
        )
        tasks.append(t_review)

    t_test = Task(
        parent_project_id=project_id,
        title="Write tests for core flows",
        description="Add the minimum useful test coverage for core flows and regressions.",
        department="qa",
        role_required=_choose_test_role(stack_key),
        category="testing",
        priority=len(tasks) + 1,
        depends_on=[tasks[-1].id],
        tags=["testing", stack_key],
        metadata={"stack": stack_key, "project_mode": mode},
    )
    tasks.append(t_test)

    return tasks


# ── Generic infra/feature split ──────────────────────────────
_INFRA_FILE_RE = re.compile(
    r"(^|/|\\)("
    r"pubspec\.yaml|analysis_options\.yaml|l10n\.yaml|package\.json|requirements\.txt|pyproject\.toml|"
    r"Dockerfile|docker-compose\.ya?ml|\.env\.example|\.env\.sample|tsconfig\.json|"
    r"lib/main\.dart|lib/app\.dart|main\.py|app\.py|server\.js|index\.ts|"
    r"lib/core/|lib/models/|lib/l10n/|lib/data/|lib/config/|"
    r"src/config/|src/types/|src/lib/|src/api/|src/server/|src/models/|src/schemas/|"
    r"config/|infra/|terraform/|helm/|k8s/|docker/|migrations/|scripts/"
    r")",
    re.IGNORECASE,
)

def _split_implementation_task(task: dict, required_files: List[str], stack_key: str) -> List[dict]:
    if not required_files:
        return [task]

    infra_files = [f for f in required_files if _INFRA_FILE_RE.search(f)]
    feature_files = [f for f in required_files if f not in infra_files]

    if len(infra_files) < 2 or len(feature_files) < 2:
        return [task]

    infra_task = {
        **task,
        "id": f"{task['id']}_infra",
        "title": f"{stack_key} infrastructure pass",
        "description": (
            "Write manifests, config, schemas/models, core wiring, and other infrastructure files first. "
            f"Files: {', '.join(infra_files[:12])}"
        ),
        "required_files": infra_files,
        "depends_on": list(task.get("depends_on", [])),
        "tags": list(task.get("tags", [])) + ["infra"],
        "metadata": {
            **(task.get("metadata", {}) or {}),
            "required_files": infra_files,
            "pass_type": "infra",
            "stack": stack_key,
        },
    }

    feature_task = {
        **task,
        "id": f"{task['id']}_features",
        "title": f"{stack_key} feature pass",
        "description": (
            "Write feature-facing implementation files after infrastructure is in place. "
            f"Files: {', '.join(feature_files[:12])}"
        ),
        "required_files": feature_files,
        "depends_on": [infra_task["id"]],
        "tags": list(task.get("tags", [])) + ["features"],
        "metadata": {
            **(task.get("metadata", {}) or {}),
            "required_files": feature_files,
            "pass_type": "features",
            "stack": stack_key,
        },
    }

    return [infra_task, feature_task]


# ── Prompt builder ───────────────────────────────────────────
def _build_prompt(
    request: str,
    package_name: str,
    framework: str,
    language: str,
    platform: str,
    target_audience: str,
    complexity: str,
    project_mode: str,
    project_path: str,
    scaffold_manifest: str,
    project_context: str,
    stack_key: str,
    detected_locales: List[str],
    lessons: str,
) -> str:
    locale_block = ""
    if detected_locales:
        locale_block = (
            "LOCALISATION:\n"
            f"- Locales requested or inferred: {', '.join(detected_locales)}\n"
            "- Only include localisation infrastructure if the request truly requires it.\n"
            "- If localisation is used, all locale files must keep identical keys.\n\n"
        )

    mode_block_lines = [f"PROJECT MODE: {project_mode}"]
    if scaffold_manifest:
        mode_block_lines.append(f"SCAFFOLD MANIFEST:\n{_compact(scaffold_manifest, 2000)}")
    if project_context:
        mode_block_lines.append(f"EXISTING PROJECT CONTEXT:\n{_compact(project_context, 2500)}")
    mode_block = "\n".join(mode_block_lines)

    build_pipeline_hint = _build_pipeline_hint(stack_key, bool(detected_locales))
    arch_rules = _get_arch_rules(stack_key)

    return f"""
You are a senior software architect and product planner.
Produce a complete PRD, implementation plan, and API contract for a code-generation pipeline.
Be precise, implementation-oriented, and stack-aware.

PROJECT CONTEXT
- Package / service name: {package_name}
- Framework: {framework}
- Language: {language}
- Platform: {platform}
- Target audience: {target_audience}
- Complexity: {complexity}
- Project path: {project_path or "(not set)"}
- Project mode: {project_mode}

{mode_block}

REQUEST
{request}

KNOWN FAILURE PATTERNS — DO NOT REPEAT
{_compact(lessons, 1600)}

{locale_block}
{arch_rules}

OUTPUT FORMAT — USE EXACTLY THIS STRUCTURE

## PRD

### App Name
{package_name}

### Problem Statement
1-2 sentences.

### Target Audience
{target_audience}

### Core Features
Numbered list of 5-10 concrete, testable features.

### Non-Goals
What is explicitly out of scope for v1.

### Success Criteria
Measurable outcomes.

## PLAN

### PROJECT STRUCTURE
Every file the coder should write, each with one-line purpose.
Format:
relative/path/to/file.ext — purpose

### STATE MANAGEMENT
What state exists, where it lives, and who owns it.

### NAVIGATION
Routes, screens/pages, entry points, redirects, or service boundaries as relevant.

### DATA MODEL
Entities, schemas, DTOs, models, relationships, and validation rules as relevant.

### UI LAYOUT
For UI stacks: screen/page/component layout decisions.
For non-UI stacks: substitute with module or service layout.

### FEATURES
Bullet list of all implementation features used as a quality gate.

### EDGE CASES
Concrete edge cases the coder must handle.

### BUILD PIPELINE
Use a stack-appropriate verification sequence such as:
{build_pipeline_hint}

## API CONTRACT

Define every class, interface, schema, endpoint, screen, component, provider, model, or service the coder will create.

### ITEM: Name
Kind: class | interface | schema | endpoint | component | screen | service | provider | model
File: relative/path/to/file.ext

Properties / Fields / Inputs:
- name: Type — description

Methods / Outputs / Behaviour:
- name(...) -> ReturnType — description

RULES
- No placeholders.
- PROJECT STRUCTURE must list concrete files.
- API CONTRACT must match the plan.
- Do not assume optional frameworks or libraries unless the request justifies them.
- Keep architecture minimal but production-credible.
""".strip()


# ── Main node ────────────────────────────────────────────────
def planner_node(state: Dict[str, Any]) -> dict:
    """
    LangGraph node: generates architecture plan + API contract + PRD.

    Outputs:
      - plan
      - api_contract
      - prd
      - checklist
      - required_files
      - detected_locales
      - project_mode
      - scaffold_manifest
      - project_context
      - tasks
      - original_request
    """
    cfg = state.get("agent_config")
    agent_name = cfg.agent_name if cfg else "planner"

    persona = None
    prog = NodeProgress("planner", "fallback")
    iteration = int(state.get("iteration", 0) or 0)
    package_name = ""
    plan = ""
    contract = ""
    prd = ""
    required_files: List[str] = []
    checklist: List[str] = []
    detected_locales: List[str] = []
    tasks_dicts: List[dict] = []
    output = ""
    todos_written = False

    original_request = _resolve_request(state)
    project_mode = _resolve_mode(state)
    scaffold_manifest = _safe_str(state.get("scaffold_manifest"))
    project_context = _safe_str(state.get("project_context"))
    project_path = _safe_str(state.get("output_dir") or state.get("project_path"))
    user_edit_instructions = ""
    chat_session_id = _safe_str(state.get("chat_session_id"))

    try:
        persona = select_department_persona(state, department="product_development")
        try:
            switch_for_agent(agent_name, state=state)
        except TypeError:
            switch_for_agent(agent_name)

        prog = NodeProgress("planner", getattr(persona, "role_id", "planner") or "planner")
        prog.start()

        framework = _resolve_framework(state, original_request)
        language = _resolve_language(state, framework, original_request)
        complexity = _safe_str(state.get("complexity") or "simple").lower()
        target_audience = _safe_str(state.get("target_audience") or "general users")
        platform = _safe_str(state.get("platform") or "auto-detect")
        domain_key = _safe_str(state.get("domain") or state.get("project_type") or "general")
        stack = _detect_stack(
            request=original_request,
            framework=framework,
            project_type=_safe_str(state.get("project_type")),
            domain=domain_key,
            language=language,
        )
        stack_key = _stack_name(stack)

        package_name = (
            _safe_str(state.get("package_name"))
            or _extract_package_name_from_request(original_request)
        )
        if not package_name:
            try:
                from core.utils import sanitize_package_name
                package_name = sanitize_package_name(original_request)
            except Exception:
                words = re.findall(r"[a-z][a-z0-9_]+", original_request.lower())
                package_name = next((w for w in words if len(w) > 3), "my_app")

        detected_locales = _extract_locales_from_request(original_request)

        domain_cfg = None
        if _DOMAIN_CFG_OK and get_domain is not None:
            try:
                domain_cfg = get_domain(domain_key)
            except Exception:
                domain_cfg = None

        _log(
            f"planner_node START | iter={iteration} pkg={package_name} framework={framework} "
            f"language={language} stack={stack_key} complexity={complexity} mode={project_mode}"
        )

        llm = _get_planner_llm()
        lessons = (
            load_lessons(
                domain=domain_key,
                request=original_request,
                top_k=6,
                max_chars=1200,
            )
            if _LESSONS_OK else ""
        )

        prompt = _build_prompt(
            request=original_request,
            package_name=package_name,
            framework=framework,
            language=language,
            platform=platform,
            target_audience=target_audience,
            complexity=complexity,
            project_mode=project_mode,
            project_path=project_path,
            scaffold_manifest=scaffold_manifest,
            project_context=project_context,
            stack_key=stack_key,
            detected_locales=detected_locales,
            lessons=lessons,
        )

        result = llm.call(prompt)
        output = getattr(result, "content", str(result)) or ""

        print(f"  📋 Planner output: {len(output):,} chars")
        _log(f"planner_node LLM output: {len(output)} chars")

        prd = _extract_prd(output).strip()
        plan = _extract_plan(output).strip()
        contract = _extract_contract(output).strip()

        if not plan:
            plan = output[:4000].strip()
            _log("planner_node: plan extraction fallback — first 4000 chars")
        if not contract:
            contract = output[-4000:].strip()
            _log("planner_node: contract extraction fallback — last 4000 chars")

        checklist = _extract_checklist(plan, prd)
        required_files = _extract_required_files(plan, request=original_request, project=project_path)

        print(f"  📋 Checklist items : {len(checklist)}")
        print(f"  📋 Required files  : {len(required_files)}")
        print(f"  🌐 Detected locales: {detected_locales or ['(none)']}")

        plan_warnings = _validate_plan(plan, stack_key)
        contract_warnings = _validate_contract(contract, stack_key)
        all_warnings = _unique_keep_order(plan_warnings + contract_warnings)

        for w in all_warnings:
            print(f"  ⚠️  {w}")

        initial_tasks = _make_initial_tasks(
            {**state, "package_name": package_name, "project_mode": project_mode},
            checklist,
            stack_key,
            required_files,
        )
        tasks_dicts = tasks_to_dicts(initial_tasks)

        if required_files and len(required_files) >= 8:
            split_dicts: List[dict] = []
            split_done = False
            for t in tasks_dicts:
                title = _safe_str(t.get("title")).lower()
                if not split_done and ("implement" in title or "core features" in title):
                    pieces = _split_implementation_task(t, required_files, stack_key)
                    if len(pieces) > 1:
                        split_done = True
                    split_dicts.extend(pieces)
                else:
                    split_dicts.append(t)
            tasks_dicts = split_dicts

        if domain_cfg and get_department is not None:
            default_dept_keys = domain_cfg.get("primary_departments", []) if isinstance(domain_cfg, dict) else []
            for t in tasks_dicts:
                t.setdefault("domain", domain_key)
                if default_dept_keys:
                    dept_key = default_dept_keys[0]
                    t.setdefault("department_key", dept_key)
                    try:
                        dept_cfg = get_department(dept_key)
                        t.setdefault("department_name", dept_cfg.get("name", dept_key))
                        if not t.get("role_required"):
                            roles = dept_cfg.get("default_roles") or []
                            if roles:
                                t["role_required"] = roles[0]
                    except Exception:
                        t.setdefault("department_name", dept_key)

        if _TASK_OK and initial_tasks and len(tasks_dicts) == len(initial_tasks):
            try:
                save_tasks(initial_tasks)
            except Exception as e:
                _log(f"planner_node: save_tasks failed (non-fatal): {e}")

        if _TODOS_OK and project_path:
            try:
                todo_tasks = [
                    {
                        "title": t.get("title", ""),
                        "description": t.get("description", ""),
                        "agent": t.get("role_required", "coder"),
                        "priority": idx + 1,
                    }
                    for idx, t in enumerate(tasks_dicts)
                ]
                engine = TodosEngine(
                    output_dir=project_path,
                    run_id=state.get("run_id", ""),
                    request=original_request,
                    domain=state.get("domain", ""),
                )
                engine.write_todos(todo_tasks)
                todos_written = True
                print(f"[planner_node] ✅ Todos written: {len(todo_tasks)} tasks")
            except Exception as e:
                _log(f"planner_node: todos_engine failed (non-fatal): {e}")

        if project_path:
            log_path = os.path.join(project_path, f"_planner_output_{iteration}.txt")
            try:
                os.makedirs(project_path, exist_ok=True)
                with open(log_path, "w", encoding="utf-8") as f:
                    f.write(output)
            except Exception:
                pass

        try:
            from meta_orchestrator.memory.agents import record_task_outcome
            record_task_outcome(agent_name, success=len(all_warnings) == 0)
        except Exception:
            pass

        if state.get("interactive_mode", False):
            try:
                from interactive_cli import show_plan_and_approve
                from meta_orchestrator.memory.chat_session import get_session, create_session, add_turn

                run_id = state.get("run_id", "")
                session = get_session(run_id) if run_id else None
                chat_session_id = session["id"] if session else create_session(run_id, package_name, mode="interactive")

                add_turn(
                    chat_session_id,
                    run_id,
                    role="agent",
                    content=output[:2000],
                    agent_name=agent_name,
                    node_name="planner_node",
                    turn_type="plan_summary",
                )

                approved, edits = show_plan_and_approve(
                    plan_text=plan,
                    tasks=tasks_dicts,
                    agent_name=agent_name,
                    session_id=chat_session_id,
                    run_id=run_id,
                )

                if not approved:
                    _log("planner_node: plan rejected by user — signalling regeneration")
                    return {
                        "plan": plan,
                        "api_contract": contract,
                        "prd": prd,
                        "planner_output": output[:4000],
                        "checklist": checklist,
                        "required_files": required_files,
                        "detected_locales": detected_locales,
                        "package_name": package_name,
                        "original_request": original_request,
                        "request": original_request,
                        "planner_request": original_request,
                        "tasks": tasks_dicts,
                        "todos_written": todos_written,
                        "errors": ["Plan rejected by user — regenerating"],
                        "validation_warnings": all_warnings,
                        "analyze_output": "",
                        "error_hash": compute_error_hash(["plan_rejected"]),
                        "prev_error_hash": state.get("error_hash", ""),
                        "done": False,
                        "iteration": iteration,
                        "build_status": "plan_rejected",
                        "hitl_approved": False,
                        "needs_regeneration": True,
                        "chat_session_id": chat_session_id,
                        "framework_used": f"LangGraph/planner (iter {iteration})",
                        "current_agent": getattr(persona, "role_id", "planner"),
                        "current_department": getattr(persona, "department", "product_development"),
                        "project_mode": project_mode,
                        "scaffold_manifest": scaffold_manifest,
                        "project_context": project_context,
                    }

                if edits:
                    user_edit_instructions = edits
                    _log(f"planner_node: user edits → {edits[:120]}")
            except Exception as e:
                _log(f"planner_node: HITL gate error (non-fatal): {e}")

        planner_request = (
            original_request + f"\n\nUSER PLAN EDITS:\n{user_edit_instructions.strip()}"
            if user_edit_instructions.strip() else original_request
        )

        prog.stop("✅ Plan + contract + PRD ready", "green")
        _log(
            f"planner_node END | plan={len(plan)} contract={len(contract)} prd={len(prd)} "
            f"checklist={len(checklist)} files={len(required_files)} warnings={len(all_warnings)}"
        )

        return {
            "plan": plan,
            "api_contract": contract,
            "prd": prd,
            "planner_output": output[:4000],
            "checklist": checklist,
            "required_files": required_files,
            "detected_locales": detected_locales,
            "package_name": package_name,

            "original_request": original_request,
            "request": planner_request,
            "planner_request": planner_request,

            "tasks": tasks_dicts,
            "todos_written": todos_written,

            "errors": all_warnings,
            "validation_warnings": all_warnings,
            "analyze_output": "",
            "error_hash": compute_error_hash(all_warnings),
            "prev_error_hash": state.get("error_hash", ""),
            "done": False,
            "iteration": iteration,
            "build_status": "planned" if not all_warnings else "plan_warnings",
            "hitl_approved": True,
            "needs_regeneration": False,
            "framework_used": f"LangGraph/planner (iter {iteration})",

            "chat_session_id": chat_session_id,
            "user_edit_instructions": user_edit_instructions,
            "current_agent": getattr(persona, "role_id", "planner"),
            "current_department": getattr(persona, "department", "product_development"),

            "project_mode": project_mode,
            "scaffold_manifest": scaffold_manifest,
            "project_context": project_context,
        }

    except Exception as e:
        tb = traceback.format_exc()
        prog.stop(f"❌ Planner failed: {str(e)[:80]}", "red")
        _log(f"planner_node EXCEPTION:\n{tb}")

        try:
            from meta_orchestrator.memory.agents import record_task_outcome
            record_task_outcome(agent_name, success=False)
        except Exception:
            pass

        return {
            "plan": f"planner exception: {e}",
            "api_contract": "",
            "prd": "",
            "planner_output": f"exception: {e}\n{tb[:1000]}",
            "checklist": checklist,
            "required_files": required_files,
            "detected_locales": detected_locales,
            "package_name": package_name,
            "original_request": original_request,
            "request": original_request,
            "planner_request": original_request,
            "tasks": tasks_dicts,
            "todos_written": False,
            "errors": [str(e)],
            "validation_warnings": [str(e)],
            "analyze_output": "",
            "error_hash": compute_error_hash([str(e)]),
            "prev_error_hash": state.get("error_hash", ""),
            "done": False,
            "iteration": iteration,
            "build_status": "planner_error",
            "needs_regeneration": False,
            "framework_used": state.get("framework_used", ""),
            "current_agent": getattr(persona, "role_id", "planner") if persona else "planner",
            "current_department": getattr(persona, "department", "product_development") if persona else "product_development",
            "project_mode": project_mode,
            "scaffold_manifest": scaffold_manifest,
            "project_context": project_context,
        }

    finally:
        try:
            eject_after_agent(agent_name)
        except Exception:
            pass
        _release_agent_slot(agent_name)


__all__ = ["planner_node"]