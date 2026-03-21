# ============================================================
# templates/python.py — Python Templates v2 "TURBO"
# Covers: FastAPI, Flask, Django, scripts, CLI tools,
#         data pipelines, ML training, async workers
#
# Changes from v1:
# 1.  sys.path fixed — PROJECT ROOT (2 levels up), not implicit
#     FIX: v1 had no sys.path setup — cross-module imports failed
# 2.  All imports guarded with ImportError fallbacks
#     FIX: v1 hard imports crashed if modules unavailable
# 3.  All methods typed -> str
#     FIX: v1 had no return type annotations
# 4.  _python_arch_rules() added — central Python code quality rules
#     injected into code(), debug(), review()
#     FIX: v1 had scattered inline rules, inconsistent across methods
# 5.  _platform_context() + _build_pipeline() injected into all methods
#     FIX: v1 used only p.framework/p.database — lost full context
# 6.  _feature_flags() added — Python-specific flag summary block
#     (framework, db, async, auth, CLI, ML, docker, type checker)
#     FIX: v1 had no feature flag visibility at all
# 7.  _python_stack() added — framework-aware commands, ORM, linter,
#     test runner, server command per framework
#     FIX: v1 had hardcoded FastAPI assumptions throughout
# 8.  _python_error_patterns() added — 25 bug patterns across 6 categories
#     (imports, types, async, DB, security, framework-specific)
#     FIX: v1 had 4 flat patterns in debug() only
# 9.  _python_type_rules() added — strict/lenient type rules per project
#     FIX: v1 mentioned type hints once without enforcement rules
# 10. research() rebuilt — 9 sections (was 6), adds:
#     §7 Testing strategy, §8 Packaging + distribution,
#     §9 Observability (logging, metrics, tracing)
# 11. plan() rebuilt — 8 sections (was 5), adds:
#     §6 Security + secrets plan
#     §7 API contract (if framework has endpoints)
#     §8 Build pipeline (install → validate → test → lint)
# 12. code() rebuilt — 11 steps (was 8), adds:
#     Mode-awareness (new vs fix), stagnation guard (step 10)
#     _python_arch_rules() injected, type-check step separated,
#     migration step explicit for DB projects
# 13. debug() rebuilt — 9 steps (was 5), adds:
#     Stagnation guard, 25 framework-aware bug patterns
#     across 6 categories, dependency conflict resolution
# 14. review() rebuilt — 5-criteria rubric (was 4 flat categories)
#     matches base.py review() structure, adds ML/CLI-specific checks
# 15. test() rebuilt — 8 steps (was 4), adds:
#     Property-based testing (Hypothesis), DB isolation,
#     coverage target, async test support, edge case matrix
# 16. document() added — NEW complete method
#     13-section README + CHANGELOG.md + docs/ARCHITECTURE.md
#     FIX: v1 had no document() method at all
# 17. security() added — NEW Python security audit method
#     Covers: secrets, SQL injection, subprocess shell, pickle,
#             CVE dependency audit, SSRF, path traversal
# 18. marketing() added — NEW Python project marketing content
#     Adapts per project type: CLI tool → GitHub/PyPI;
#     API → RapidAPI/HN; library → PyPI/Dev.to; ML → HuggingFace
# 19. _clean_cmd() added — strips execute_python_code: prefix
#     FIX: v1 had no _clean_cmd() — raw prefixes could leak
# ============================================================
from __future__ import annotations

import os
import sys

# ── Project root on sys.path ──────────────────────────────────
# This file: templates/python.py
# Root is 2 levels up (templates/ → project root)
_TEMPLATES_DIR = os.path.dirname(os.path.abspath(__file__))
_PROJECT_ROOT  = os.path.abspath(os.path.join(_TEMPLATES_DIR, ".."))
_META_DIR      = os.path.join(_PROJECT_ROOT, "meta_orchestrator")

for _p in (_PROJECT_ROOT, _META_DIR):
    if _p not in sys.path:
        sys.path.insert(0, _p)

# FIX: v1 hard imports crashed if modules unavailable
try:
    from templates.base import BaseTemplates
except ImportError:
    from base import BaseTemplates   # relative fallback

try:
    from project_detector import ProjectProfile
except ImportError:
    class ProjectProfile:                               # noqa: E302
        """Minimal fallback when project_detector is unavailable."""
        label:           str   = "Python Project"
        framework:       str   = "FastAPI"
        language:        str   = "Python"
        package_name:    str   = "mypackage"
        platform:        str   = "Linux / macOS / Windows"
        target_audience: str   = "developers"
        output_dir:      str   = ""
        checklist:       list  = []
        required_files:  list  = []
        dependencies:    list  = []
        api_contract:    str   = ""
        database:        str   = ""
        python_version:  str   = "3.11"
        has_auth:        bool  = False
        has_async:       bool  = False
        has_cli:         bool  = False
        has_ml:          bool  = False
        has_docker:      bool  = False
        has_migrations:  bool  = False
        has_cache:       bool  = False
        has_queue:       bool  = False
        install_cmd:     str   = "pip install -r requirements.txt"
        validate_cmd:    str   = "python -m pytest tests/ -x -q"
        zero_condition:  str   = "all tests pass and server starts cleanly"
        test_cmd:        str   = "pytest tests/ -v --tb=short"
        lint_cmd:        str   = "ruff check . && mypy . --strict"


# ══════════════════════════════════════════════════════════════
# PYTHON TEMPLATES
# ══════════════════════════════════════════════════════════════

class PythonTemplates(BaseTemplates):
    """
    Prompt templates for Python projects:
    FastAPI, Flask, Django, scripts, CLI tools,
    data pipelines, ML training, async workers.

    Inherits shared helpers from BaseTemplates:
      _project_header(), _checklist_str(), _required_files_str()
      _deps_str(), _platform_context(), _build_pipeline()
      _zero_condition()

    Adds Python-specific helpers:
      _python_arch_rules()      — central Python code quality rules
      _feature_flags()          — Python feature flag summary block
      _python_stack()           — framework-aware commands and tools
      _python_error_patterns()  — 25 bug patterns, framework-aware
      _python_type_rules()      — strict/lenient type rules per project
      _clean_cmd()              — strips execute_python_code: prefix
    """

    # ══════════════════════════════════════════════════════════
    # PYTHON-SPECIFIC HELPERS
    # ══════════════════════════════════════════════════════════

    def _python_stack(self, p: ProjectProfile) -> dict[str, str]:
        """
        Return framework-aware commands, ORM, linter, test runner.
        FIX v1: hardcoded FastAPI/pytest assumptions throughout all methods.
        """
        framework = (getattr(p, "framework", "FastAPI") or "FastAPI").lower()
        database  = (getattr(p, "database",  "")        or "").lower()
        has_async = getattr(p, "has_async",  False)
        has_ml    = getattr(p, "has_ml",     False)
        has_cli   = getattr(p, "has_cli",    False)
        py_ver    = getattr(p, "python_version", "3.11") or "3.11"

        # ORM selection
        if "mongo" in database:
            orm = "Motor (async MongoDB) or Beanie ODM"
        elif "redis" in database:
            orm = "redis-py (async: aioredis)"
        elif database:
            orm = "SQLAlchemy 2.x (async) + Alembic" if has_async else "SQLAlchemy 2.x + Alembic"
        else:
            orm = "None (no DB detected)"

        # Linter stack
        linter = "ruff check . && mypy . --strict"

        # Test runner + async support
        test_runner = (
            "pytest tests/ -v --tb=short --asyncio-mode=auto"
            if has_async else
            "pytest tests/ -v --tb=short"
        )

        # Framework-specific overrides
        if "fastapi" in framework:
            return {
                "dep_file":   "requirements.txt",
                "install":    f"pip install -r requirements.txt",
                "migrate":    "alembic upgrade head",
                "lint":       linter,
                "test":       test_runner,
                "server":     "uvicorn app.main:app --reload --host 0.0.0.0 --port 8000",
                "orm":        orm,
                "schema":     "Pydantic v2 models (BaseModel)",
                "env_lib":    "python-dotenv / pydantic-settings",
                "log_lib":    "structlog or loguru",
                "type_check": f"mypy . --strict --python-version {py_ver}",
            }
        elif "django" in framework:
            return {
                "dep_file":   "requirements.txt",
                "install":    "pip install -r requirements.txt",
                "migrate":    "python manage.py migrate",
                "lint":       linter,
                "test":       "pytest tests/ -v --tb=short --reuse-db",
                "server":     "python manage.py runserver 0.0.0.0:8000",
                "orm":        "Django ORM",
                "schema":     "Django REST Framework serializers",
                "env_lib":    "django-environ",
                "log_lib":    "Django logging (dictConfig)",
                "type_check": f"mypy . --python-version {py_ver}",
            }
        elif "flask" in framework:
            return {
                "dep_file":   "requirements.txt",
                "install":    "pip install -r requirements.txt",
                "migrate":    "flask db upgrade",
                "lint":       linter,
                "test":       test_runner,
                "server":     "flask run --host 0.0.0.0 --port 5000 --debug",
                "orm":        "SQLAlchemy + Flask-Migrate",
                "schema":     "marshmallow or pydantic",
                "env_lib":    "python-dotenv",
                "log_lib":    "loguru or standard logging",
                "type_check": f"mypy . --python-version {py_ver}",
            }
        elif has_ml:
            return {
                "dep_file":   "requirements.txt",
                "install":    "pip install -r requirements.txt",
                "migrate":    "# no migrations (ML project)",
                "lint":       "ruff check . && mypy .",
                "test":       "pytest tests/ -v --tb=short",
                "server":     "python src/train.py",
                "orm":        "None (ML project)",
                "schema":     "pydantic for config / dataclasses",
                "env_lib":    "python-dotenv",
                "log_lib":    "loguru or MLflow logging",
                "type_check": f"mypy . --python-version {py_ver}",
            }
        elif has_cli:
            return {
                "dep_file":   "pyproject.toml",
                "install":    "pip install -e .",
                "migrate":    "# no migrations (CLI tool)",
                "lint":       linter,
                "test":       test_runner,
                "server":     "python -m {package_name} --help",
                "orm":        orm,
                "schema":     "click / typer parameter types",
                "env_lib":    "python-dotenv",
                "log_lib":    "rich.logging or loguru",
                "type_check": f"mypy . --strict --python-version {py_ver}",
            }
        else:
            # Generic Python script / worker / library
            return {
                "dep_file":   "requirements.txt",
                "install":    "pip install -r requirements.txt",
                "migrate":    "# run migrations if applicable",
                "lint":       linter,
                "test":       test_runner,
                "server":     "python src/main.py",
                "orm":        orm,
                "schema":     "pydantic or dataclasses",
                "env_lib":    "python-dotenv",
                "log_lib":    "loguru or standard logging",
                "type_check": f"mypy . --python-version {py_ver}",
            }

    def _feature_flags(self, p: ProjectProfile) -> str:
        """Return detected Python project feature flag summary block."""
        framework   = getattr(p, "framework",       "FastAPI")  or "FastAPI"
        database    = getattr(p, "database",         "none")    or "none"
        py_ver      = getattr(p, "python_version",   "3.11")    or "3.11"
        has_async   = getattr(p, "has_async",        False)
        has_auth    = getattr(p, "has_auth",          False)
        has_cli     = getattr(p, "has_cli",           False)
        has_ml      = getattr(p, "has_ml",            False)
        has_docker  = getattr(p, "has_docker",        False)
        has_mig     = getattr(p, "has_migrations",    False)
        has_cache   = getattr(p, "has_cache",         False)
        has_queue   = getattr(p, "has_queue",         False)
        return (
            f"  Framework      : {framework}\n"
            f"  Python version : {py_ver}\n"
            f"  Database       : {database}\n"
            f"  Async          : {'Yes — asyncio / async def throughout' if has_async else 'No (sync)'}\n"
            f"  Authentication : {'Yes — JWT/session' if has_auth else 'No'}\n"
            f"  CLI interface  : {'Yes — click/typer' if has_cli else 'No'}\n"
            f"  ML / Data      : {'Yes — model training/inference' if has_ml else 'No'}\n"
            f"  Migrations     : {'Yes — alembic/django' if has_mig else 'No'}\n"
            f"  Caching        : {'Yes — Redis/in-memory' if has_cache else 'No'}\n"
            f"  Task queue     : {'Yes — Celery/RQ/arq' if has_queue else 'No'}\n"
            f"  Docker         : {'Yes — Dockerfile + compose' if has_docker else 'No'}\n"
        )

    def _python_type_rules(self, p: ProjectProfile) -> str:
        """
        Return strict or relaxed type enforcement rules per project type.
        FIX v1: type hints mentioned once in code(), never explained or enforced.
        """
        has_ml  = getattr(p, "has_ml",  False)
        has_cli = getattr(p, "has_cli", False)
        stack   = self._python_stack(p)

        if has_ml:
            return (
                "TYPE HINTS (ML mode):\n"
                "  Type hints required on all public functions\n"
                "  NumPy arrays: NDArray[np.float32] not bare np.ndarray\n"
                "  Torch tensors: torch.Tensor (not Any)\n"
                "  Config classes: use pydantic BaseModel or @dataclass\n"
                "  mypy in non-strict mode acceptable for ML notebooks\n"
            )
        elif has_cli:
            return (
                "TYPE HINTS (CLI mode — strict):\n"
                "  All parameters annotated — click/typer infers types from annotations\n"
                "  Return types on all functions — no bare `def f(x):`\n"
                "  Optional[str] for optional CLI args — not `str | None` bare\n"
                f"  Run: {stack['type_check']}\n"
                "  Zero mypy errors before submission\n"
            )
        else:
            return (
                "TYPE HINTS (strict mode):\n"
                "  ALL function signatures: params + return type annotated\n"
                "  NEVER use `Any` — define proper interfaces\n"
                "  NEVER use bare `dict` / `list` — use dict[str, X] / list[X]\n"
                "  Pydantic v2: use `model_config = ConfigDict(...)` not class Config\n"
                "  Optional: use `X | None` (Python 3.10+) not `Optional[X]`\n"
                f"  Run: {stack['type_check']}\n"
                "  Zero mypy errors before submission\n"
            )

    def _python_arch_rules(self, p: ProjectProfile) -> str:
        """
        Central Python architecture rules — injected into code(), debug(), review().
        FIX v1: scattered ad-hoc rules with no central enforcement.
        """
        stack     = self._python_stack(p)
        type_rules = self._python_type_rules(p)
        has_async = getattr(p, "has_async", False)
        has_auth  = getattr(p, "has_auth",  False)
        database  = getattr(p, "database",  "") or ""

        async_block = (
            "ASYNC      : Every async function uses `await` — never blocks the event loop\n"
            "             Use asyncio.gather() for concurrent I/O — not sequential await\n"
            "             Never use time.sleep() in async code — use asyncio.sleep()\n"
            "             Async DB calls: use async sessions / Motor / asyncpg\n"
            "             Startup/shutdown: use lifespan context manager (FastAPI)\n\n"
        ) if has_async else (
            "SYNC       : No asyncio.run() inside sync functions\n"
            "             I/O bound loops → consider threading.ThreadPoolExecutor\n\n"
        )

        auth_block = (
            "AUTH       : Passwords: bcrypt.hashpw() or argon2 — NEVER hashlib\n"
            "             JWT: PyJWT or python-jose — sign with HS256 or RS256\n"
            "             Tokens: httpOnly cookie or Authorization header only\n"
            "             Access expiry ≤ 15 min — refresh expiry ≤ 7 days\n"
            "             Rate limit auth endpoints: 5 req/min per IP\n\n"
        ) if has_auth else ""

        db_block = (
            f"DATABASE   : {database} — ALWAYS use ORM or parameterised queries\n"
            "             NEVER f-string or .format() SQL — SQL injection risk\n"
            "             All DB sessions: opened in context manager (with / async with)\n"
            "             All writes: try/except with session.rollback() in except\n"
            "             Pagination: default limit=20, max limit=100 on list queries\n\n"
        ) if database else ""

        return (
            "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━\n"
            f"PYTHON ARCHITECTURE RULES — MANDATORY\n"
            "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━\n"
            f"{type_rules}\n"
            "CODE STYLE:\n"
            "  Docstrings on ALL public classes, methods, and functions\n"
            "  PEP 8 — enforced via ruff (line length 88)\n"
            "  No bare `except:` — always catch specific exceptions\n"
            "  No `pass` in exception handlers — log or re-raise\n"
            "  One class per file for large classes; utils can group small helpers\n\n"
            "SECRETS    : NEVER hardcode passwords, tokens, API keys\n"
            "             All secrets via os.getenv() or pydantic-settings\n"
            "             Fail fast at startup if required env vars missing:\n"
            "               if not (key := os.getenv('SECRET')): raise ValueError(...)\n"
            "             .env NEVER committed — add to .gitignore\n"
            "             .env.example lists every variable with description\n\n"
            "SECURITY   : No SQL string concatenation or f-string SQL\n"
            "             No subprocess with shell=True + user input\n"
            "             No pickle.loads() on untrusted data\n"
            "             No eval() or exec() on user input\n"
            "             File paths: use pathlib.Path, validate against allowed dirs\n\n"
            f"{async_block}"
            f"{auth_block}"
            f"{db_block}"
            "LOGGING    : Use structlog or loguru — not print()\n"
            "             Log format: JSON in production, human-readable in dev\n"
            "             NEVER log passwords, tokens, or PII\n"
            "             All exceptions logged with exc_info=True\n\n"
            f"LINT       : {stack['lint']}\n"
            f"TYPE CHECK : {stack['type_check']}\n"
            f"TEST       : {stack['test']}\n"
            "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━\n"
        )

    def _python_error_patterns(self, p: ProjectProfile) -> str:
        """
        25 bug patterns across 6 categories, framework-aware.
        FIX v1: only 4 flat patterns in debug() with no category grouping.
        """
        framework = (getattr(p, "framework", "FastAPI") or "FastAPI").lower()
        has_async = getattr(p, "has_async", False)
        has_ml    = getattr(p, "has_ml",    False)
        database  = (getattr(p, "database", "") or "").lower()

        if "fastapi" in framework:
            fw_patterns = (
                "    □ 422 Unprocessable → Pydantic field type mismatch — check schema\n"
                "    □ 'model_fields' AttributeError → using Pydantic v1 API on v2\n"
                "       Fix: replace .dict() → .model_dump(), class Config → model_config\n"
                "    □ CORS 'blocked' → origin not in allow_origins list in CORSMiddleware\n"
                "    □ 'RuntimeError: no running event loop' → mixing sync/async incorrectly\n"
                "    □ Dependency injection NameError → import missing or circular\n"
            )
        elif "django" in framework:
            fw_patterns = (
                "    □ 'App not ready' → import model before django.setup()\n"
                "    □ Migration 'already exists' → delete conflicting migration file\n"
                "    □ CSRF token missing → add {% csrf_token %} or use APIClient\n"
                "    □ 'RelatedObjectDoesNotExist' → use select_related / prefetch_related\n"
                "    □ Settings not loading → check DJANGO_SETTINGS_MODULE env var\n"
            )
        elif "flask" in framework:
            fw_patterns = (
                "    □ 'Working outside of application context' → use with app.app_context()\n"
                "    □ 'TypeError: Object not JSON serializable' → use jsonify()\n"
                "    □ Blueprint not registered → app.register_blueprint() missing\n"
                "    □ CORS blocked → flask-cors not applied before route registration\n"
                "    □ 'db.create_all()' missing tables → run in app context\n"
            )
        elif has_ml:
            fw_patterns = (
                "    □ CUDA OOM → reduce batch_size or use gradient checkpointing\n"
                "    □ 'Expected tensor dtype' → explicit .to(device) missing\n"
                "    □ DataLoader worker crash → set num_workers=0 to isolate\n"
                "    □ NaN loss → learning rate too high or missing gradient clipping\n"
                "    □ Shape mismatch → add assert tensor.shape == expected before forward\n"
            )
        else:
            fw_patterns = (
                "    □ Script import error → run as module: python -m package.module\n"
                "    □ '__main__' block missing → add if __name__ == '__main__': guard\n"
                "    □ Relative import outside package → run from project root\n"
                "    □ Config not found → check working directory at startup\n"
            )

        async_patterns = (
            "  Async / event loop:\n"
            "    □ 'RuntimeError: This event loop is already running' → use nest_asyncio or restructure\n"
            "    □ 'coroutine was never awaited' → missing await keyword\n"
            "    □ time.sleep() in async def → replace with await asyncio.sleep()\n"
            "    □ Blocking I/O in async → wrap with asyncio.to_thread()\n\n"
        ) if has_async else ""

        db_patterns = (
            "  Database:\n"
            f"    □ Connection refused → check {'MONGODB_URI' if 'mongo' in database else 'DATABASE_URL'} in .env\n"
            "    □ 'DetachedInstanceError' → access attribute outside session scope\n"
            "       Fix: use eager loading or access inside session context\n"
            "    □ Migration conflict → alembic stamp head; regenerate migration\n"
            "    □ N+1 query → use .options(selectinload(Model.relation)) or joinedload\n\n"
        ) if database else ""

        return (
            "  Module / imports:\n"
            "    □ ModuleNotFoundError → pip install missing or wrong venv active\n"
            "    □ ImportError circular → restructure: models → schemas → services → routes\n"
            "    □ 'No module named src' → add src/ to PYTHONPATH or use pyproject.toml\n"
            "    □ Wrong Python version → verify venv: python --version\n\n"
            "  Types + attributes:\n"
            "    □ AttributeError on None → add `if x is None: return/raise` guard\n"
            "    □ TypeError wrong args → check function signature + call site\n"
            "    □ KeyError → use dict.get(key, default) not dict[key]\n"
            "    □ 'object is not subscriptable' → forgot to instantiate class\n\n"
            f"{async_patterns}"
            f"{db_patterns}"
            "  Security:\n"
            "    □ Secret in source → move to .env immediately, rotate the credential\n"
            "    □ shell=True with user input → use list form: subprocess.run(['cmd', arg])\n"
            "    □ pickle.loads(untrusted) → replace with json.loads or safe deserialiser\n"
            "    □ eval(user_input) → remove; use ast.literal_eval for safe eval\n\n"
            f"  Framework-specific ({framework}):\n"
            f"{fw_patterns}"
        )

    def _clean_cmd(self, cmd: str) -> str:
        """Strip internal prefixes that leak into user-visible output."""
        prefixes = [
            "execute_python_code: ",
            "execute_python_code:",
            "run_pytest_tests",
        ]
        for prefix in prefixes:
            cmd = cmd.replace(prefix, "").strip()
        if cmd == "run_pytest_tests":
            cmd = "pytest tests/ -v"
        return cmd.strip()

    # ══════════════════════════════════════════════════════════
    # TEMPLATE METHODS
    # ══════════════════════════════════════════════════════════

    def research(self, request: str, p: ProjectProfile) -> str:
        """
        Technical research brief for Python projects — 9 sections.
        FIX v1: only 6 sections, no testing strategy, packaging, or observability.
        """
        ctx       = self._platform_context(p)
        deps      = self._deps_str(p)
        flags     = self._feature_flags(p)
        stack     = self._python_stack(p)
        label     = getattr(p, "label",         "Python Project") or "Python Project"
        framework = getattr(p, "framework",     "FastAPI")        or "FastAPI"
        database  = getattr(p, "database",      "none")           or "none"
        py_ver    = getattr(p, "python_version", "3.11")          or "3.11"
        has_auth  = getattr(p, "has_auth",       False)
        has_ml    = getattr(p, "has_ml",         False)
        has_cli   = getattr(p, "has_cli",        False)
        return (
            "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━\n"
            "PYTHON — TECHNICAL RESEARCH BRIEF\n"
            "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━\n"
            f"{ctx}\n"
            f"REQUEST: {request}\n"
            f"Project type: {label}\n\n"
            "Detected flags:\n"
            f"{flags}\n"
            "Produce a technical research brief covering ALL 9 sections.\n"
            "Real PyPI package names and pinned versions only (package==x.y.z).\n\n"
            "SECTION 1 — DEPENDENCIES\n"
            f"  Exact PyPI versions for {framework} + Python {py_ver}: {deps}\n"
            f"  Format for: {stack['dep_file']}\n"
            "  Separate: runtime deps vs dev/test deps.\n"
            "  Include: web framework, ORM/DB driver, validation, test libs, linter.\n"
            + (f"  Auth libs: PyJWT + passlib[bcrypt] + versions.\n" if has_auth else "") +
            (f"  ML libs: torch/tensorflow, numpy, pandas — with CUDA version note.\n" if has_ml else "") +
            "\nSECTION 2 — ARCHITECTURE\n"
            f"  Best architecture for {framework} + {database}:\n"
            "    Clean Architecture / Layered / Hexagonal — justify for this project.\n"
            "  Layering order: routes → services → repositories → models.\n"
            "  Dependency injection pattern for this framework.\n\n"
            "SECTION 3 — PROJECT STRUCTURE\n"
            "  Complete folder tree for this project.\n"
            "  One-line purpose for every directory.\n"
            "  Separate: src/ layout, tests/, config/, migrations/, scripts/.\n\n"
            "SECTION 4 — VIRTUAL ENVIRONMENT + SETUP\n"
            f"  Python {py_ver} venv or conda environment setup.\n"
            "  Step-by-step: create → activate → install → verify.\n"
            "  pyproject.toml vs requirements.txt — justify choice.\n"
            "  Pre-commit hooks: ruff + mypy + pytest on commit.\n\n"
            "SECTION 5 — DATABASE + ORM\n"
            f"  {stack['orm']} — exact package versions.\n"
            f"  Migration strategy: {stack['migrate']}\n"
            "  Connection pool config: pool_size, max_overflow, timeout.\n"
            + ("  Async session factory pattern for async endpoints.\n"
               if getattr(p, "has_async", False) else "") +
            "\nSECTION 6 — SECURITY RECOMMENDATIONS\n"
            "  Secrets: python-dotenv or pydantic-settings — fail fast at startup.\n"
            "  SQL injection: ORM only / parameterised queries.\n"
            "  Input validation: Pydantic v2 on every endpoint parameter.\n"
            "  Dependency CVE scan: pip-audit command.\n"
            + ("  Auth security: bcrypt work factor, JWT expiry, refresh rotation.\n" if has_auth else "") +
            "\nSECTION 7 — TESTING STRATEGY\n"
            f"  Test library: {stack['test']}\n"
            "  Unit / integration / e2e split recommendation.\n"
            "  Fixture strategy: pytest fixtures vs factory_boy.\n"
            "  Test database: SQLite in-memory / testcontainers / fixtures.\n"
            + ("  Async testing: pytest-asyncio — mark all async tests.\n"
               if getattr(p, "has_async", False) else "") +
            ("  Property-based: Hypothesis for edge case generation.\n"
             if not has_ml else "  ML testing: deterministic seed, tolerance-based assertions.\n") +
            "\nSECTION 8 — PACKAGING + DISTRIBUTION\n"
            + ("  CLI packaging: pyproject.toml [project.scripts] entry point.\n"
               "  Distribution: PyPI upload via twine — version bump strategy.\n"
               if has_cli else
               "  Internal packaging: pyproject.toml with build-system.\n"
               "  Docker image: python:3.11-slim base, multi-stage build.\n") +
            "\nSECTION 9 — OBSERVABILITY\n"
            f"  Logging: {stack['log_lib']} — structured JSON format.\n"
            "  Request ID: generated per request, propagated through all layers.\n"
            "  Metrics: Prometheus client (prometheus-client) — which metrics.\n"
            "  Health check: /healthz endpoint or CLI --health flag.\n"
            + ("  ML experiment tracking: MLflow or Weights & Biases.\n" if has_ml else "") +
            "\nRULES:\n"
            "  - All 9 sections complete — no placeholder text\n"
            "  - Max 800 words total\n"
            "  - Framework-specific — not generic Python advice\n\n"
            "✅ DONE WHEN: All 9 sections complete with real PyPI versions."
        )

    def plan(self, request: str, p: ProjectProfile) -> str:
        """
        Development plan for Python projects — 8 sections.
        FIX v1: only 5 sections, no security plan, API contract, or build pipeline.
        """
        header    = self._project_header(p)
        ctx       = self._platform_context(p)
        checklist = self._checklist_str(p)
        required  = self._required_files_str(p)
        pipeline  = self._build_pipeline(p)
        flags     = self._feature_flags(p)
        stack     = self._python_stack(p)
        label     = getattr(p, "label",         "Python Project") or "Python Project"
        framework = getattr(p, "framework",     "FastAPI")        or "FastAPI"
        database  = getattr(p, "database",      "SQLite")         or "SQLite"
        has_auth  = getattr(p, "has_auth",       False)
        has_async = getattr(p, "has_async",      False)
        py_ver    = getattr(p, "python_version", "3.11") or "3.11"
        contract  = (getattr(p, "api_contract",  "") or "")[:1500]
        return (
            f"{header}"
            "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━\n"
            "PYTHON — DEVELOPMENT PLAN\n"
            "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━\n"
            f"{ctx}\n"
            f"REQUEST: {request}\n"
            f"Project type: {label}\n\n"
            "Detected flags:\n"
            f"{flags}\n"
            "Produce a COMPLETE development plan covering ALL 8 sections:\n\n"
            "SECTION 1 — DEPENDENCY FILE\n"
            f"  Write COMPLETE {stack['dep_file']} content.\n"
            f"  Install with: {stack['install']}\n"
            "  All versions pinned: package==x.y.z\n"
            "  Separate: [project] dependencies vs [project.optional-dependencies.dev]\n"
            f"  Must include: {framework}, {database} driver, {stack['schema']},\n"
            f"               pytest, ruff, mypy, {stack['env_lib']}, {stack['log_lib']}.\n\n"
            "SECTION 2 — VIRTUAL ENVIRONMENT\n"
            f"  python{py_ver} -m venv .venv\n"
            "  source .venv/bin/activate  # Linux/macOS\n"
            "  .venv\\Scripts\\activate     # Windows\n"
            f"  {stack['install']}\n"
            "  pre-commit install\n\n"
            "SECTION 3 — COMPLETE FILE TREE\n"
            "  Every file to create:\n"
            f"        {required}\n\n"
            f"  Standard {framework} layout:\n"
            "    src/{package}/\n"
            "      __init__.py          — package version\n"
            "      config.py            — env loading, fail-fast validation\n"
            "      models/              — ORM models / dataclasses\n"
            "      schemas/             — Pydantic v2 request/response models\n"
            "      services/            — business logic (pure functions)\n"
            "      repositories/        — DB query layer\n"
            "      routers/ or routes/  — API route handlers\n"
            "      middleware/          — auth, logging, error handling\n"
            "      utils/               — shared helpers\n"
            "    migrations/            — alembic / django migrations\n"
            "    tests/\n"
            "      unit/                — pure function tests\n"
            "      integration/         — API + DB tests\n"
            "      conftest.py          — shared fixtures\n"
            "    .env.example           — all env vars documented\n"
            "    pyproject.toml         — project metadata + tool config\n"
            "    Dockerfile             — production image\n"
            "    docker-compose.yml     — local dev with DB + cache\n\n"
            "SECTION 4 — MODULE SIGNATURES\n"
            "  Per file — ALL public symbols:\n"
            "    File: src/{package}/services/user_service.py\n"
            "    class UserService:\n"
            "        async def create(self, data: UserCreate) -> UserRead\n"
            "        async def get_by_id(self, user_id: int) -> User | None\n"
            "        async def delete(self, user_id: int) -> None\n\n"
            "SECTION 5 — DATABASE SCHEMA\n"
            f"  Every table for {database}:\n"
            "    Table: users\n"
            "      id         : int, primary key, autoincrement\n"
            "      email      : str(255), unique, not null\n"
            "      password   : str(255), not null  # bcrypt hash\n"
            "      created_at : datetime, default now()\n"
            "    Relationships: list all FK + cascade rules\n"
            "    Indexes: list all non-PK indexes with justification\n"
            f"    Migration naming: {stack['migrate'].split()[0]}_NNNN_description\n\n"
            "SECTION 6 — SECURITY + SECRETS PLAN\n"
            "  .env.example — every variable:\n"
            "    DATABASE_URL   — full connection string\n"
            "    SECRET_KEY     — random 32+ char hex string\n"
            "    ALLOWED_HOSTS  — comma-separated\n"
            + ("    JWT_SECRET     — separate from SECRET_KEY\n"
               "    JWT_EXPIRE_MIN — e.g. 15\n"
               if has_auth else "") +
            "  Startup validation:\n"
            "    for var in REQUIRED_VARS:\n"
            "        if not os.getenv(var): raise EnvironmentError(f'{var} not set')\n\n"
            "SECTION 7 — API CONTRACT\n"
            + (f"  Provided contract:\n{contract}\n\n" if contract else
               "  Every endpoint:\n"
               "    METHOD  /api/v1/path       — description\n"
               "    Request:  {field: type}\n"
               "    Response: {field: type}\n"
               "    Auth:     required | none\n"
               "    Errors:   400 | 401 | 403 | 404 | 422 | 500\n\n") +
            "SECTION 8 — BUILD PIPELINE\n"
            f"  {pipeline}\n"
            "  Exact steps:\n"
            f"    1. {stack['install']}\n"
            "    2. cp .env.example .env && fill in values\n"
            f"    3. {stack['migrate']}\n"
            f"    4. {stack['server']}\n"
            f"    5. {stack['test']}\n"
            f"    6. {stack['lint']}\n\n"
            "QUALITY CHECKLIST:\n"
            f"{checklist}\n\n"
            "✅ DONE WHEN: All 8 sections complete. No ambiguity."
        )

    def code(self, request: str, p: ProjectProfile,
             mode: str = "new") -> str:
        """
        Code generation prompt for Python projects — 11 steps.
        FIX v1: only 8 steps, no stagnation guard, no mode-awareness,
                no type-check step, no migration step.
        """
        header       = self._project_header(p)
        ctx          = self._platform_context(p)
        arch         = self._python_arch_rules(p)
        checklist    = self._checklist_str(p)
        required     = self._required_files_str(p)
        pipeline     = self._build_pipeline(p)
        zero         = self._zero_condition(p)
        stack        = self._python_stack(p)
        label        = getattr(p, "label",         "Python Project") or "Python Project"
        framework    = getattr(p, "framework",     "FastAPI")        or "FastAPI"
        database     = getattr(p, "database",      "")              or ""
        has_auth     = getattr(p, "has_auth",       False)
        has_async    = getattr(p, "has_async",      False)
        has_mig      = getattr(p, "has_migrations", False)
        install_cmd  = self._clean_cmd(getattr(p, "install_cmd",  stack["install"]))
        validate_cmd = self._clean_cmd(getattr(p, "validate_cmd", stack["server"]))
        mode_note = (
            f"MODE: FIX — read ALL existing files first, then fix in place.\n"
            "Do NOT recreate files unless the existing version is irreparably broken.\n"
            if mode in ("fix", "debug") else
            f"MODE: NEW — build complete {framework} project from scratch.\n"
        )
        return (
            f"{header}"
            f"{mode_note}\n"
            "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━\n"
            "PYTHON — CODE GENERATION\n"
            "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━\n"
            f"{ctx}\n"
            f"REQUEST: {request}\n"
            f"Project type: {label}\n\n"
            f"{arch}\n"
            "EXECUTION STEPS — follow in order, stop on any failure:\n\n"
            "STEP 1 — READ PLAN\n"
            "  Read _planner_output.txt from project dir.\n"
            "  List every file, function, and endpoint before writing.\n\n"
            "STEP 2 — WRITE DEPENDENCY + CONFIG FILES\n"
            f"  write_code_to_file → {stack['dep_file']} (all deps pinned)\n"
            "  write_code_to_file → .env.example (all env vars, no real values)\n"
            "  write_code_to_file → .gitignore (.env, __pycache__, .venv, *.pyc)\n"
            "  write_code_to_file → pyproject.toml ([tool.ruff], [tool.mypy], [tool.pytest])\n"
            "  write_code_to_file → Dockerfile + docker-compose.yml\n\n"
            "STEP 3 — INSTALL DEPENDENCIES\n"
            f"  Run: {install_cmd}\n"
            "  Read ALL output — fix any version conflicts before proceeding.\n\n"
            "STEP 4 — WRITE CONFIG + MODELS\n"
            "  write_code_to_file → src/{package}/config.py\n"
            "    - Load ALL env vars via pydantic-settings or python-dotenv\n"
            "    - Validate at startup: raise EnvironmentError if any required var missing\n"
            f"  write_code_to_file → src/{{package}}/models/ ({stack['orm']} models)\n"
            f"  write_code_to_file → src/{{package}}/schemas/ ({stack['schema']} schemas)\n\n"
            + (f"STEP 5 — DATABASE MIGRATIONS\n"
               f"  write_code_to_file → migrations/ (alembic or django migration files)\n"
               f"  Run: {stack['migrate']}\n"
               f"  Verify: all tables created with correct schema.\n\n"
               if (database or has_mig) else
               "STEP 5 — SKIP (no database detected)\n\n") +
            "STEP 6 — WRITE ALL SOURCE FILES IN BUILD ORDER\n"
            "  Build order: config → models → schemas → repositories →\n"
            "               services → middleware → routers → main entry\n\n"
            f"  Files to write:\n        {required}\n\n"
            "  For EACH file:\n"
            "    a. Type hints on ALL functions — no bare `def f(x):`\n"
            "    b. Docstring on every public class and method\n"
            "    c. No bare `except:` — always catch specific exception types\n"
            "    d. No hardcoded secrets — all from os.getenv()\n"
            "    e. ZERO TODOs, stubs, or `pass` in logic\n"
            + ("    f. All I/O functions are `async def` with `await`\n" if has_async else "") +
            ("\n    g. Passwords: bcrypt only — NEVER hashlib for passwords\n" if has_auth else "") +
            "\nSTEP 7 — SERVER VALIDATION\n"
            f"  Run: {validate_cmd}\n"
            "  Read EVERY error line — never skip.\n"
            f"  Common {framework} errors:\n"
            "    ImportError / ModuleNotFoundError → check path + venv\n"
            "    AttributeError on None            → add None guard\n"
            "    IndentationError                  → mixed tabs/spaces\n"
            "    Pydantic v2 error                 → model_dump() not .dict()\n"
            "    Circular import                   → restructure dependencies\n\n"
            "STEP 8 — TYPE CHECK\n"
            f"  Run: {stack['type_check']}\n"
            "  Fix ALL mypy errors before proceeding.\n"
            "  Common mypy errors:\n"
            "    'has no attribute' → add None check or cast\n"
            "    'Incompatible return type' → fix return annotation\n"
            "    'Missing type parameters' → dict[str, X] not bare dict\n\n"
            "STEP 9 — LINT CHECK\n"
            f"  Run: {stack['lint']}\n"
            "  Fix ALL ruff warnings: unused imports, line length, naming.\n\n"
            "STEP 10 — STAGNATION GUARD\n"
            "  If same error persists after 2 fix attempts:\n"
            "  → Rewrite the ENTIRE affected module from scratch\n"
            "  → Do NOT patch the same broken code again\n\n"
            "STEP 11 — FINAL VALIDATION\n"
            f"  {pipeline}\n"
            f"  Confirm: {zero}\n\n"
            "QUALITY CHECKLIST — ALL must pass:\n"
            f"{checklist}\n\n"
            "⛔ FORBIDDEN: pass/stubs/TODOs, hardcoded secrets, bare except,\n"
            "             SQL f-strings, shell=True with user input, print() for logging\n"
            f"✅ DONE WHEN: {zero} confirmed. NOT before."
        )

    def debug(self, request: str, p: ProjectProfile) -> str:
        """
        Forensic debug prompt for Python projects — 9 steps.
        FIX v1: only 5 steps, 4 flat patterns. Now 9 steps, 25 patterns.
        """
        header       = self._project_header(p)
        ctx          = self._platform_context(p)
        arch         = self._python_arch_rules(p)
        pipeline     = self._build_pipeline(p)
        zero         = self._zero_condition(p)
        checklist    = self._checklist_str(p)
        stack        = self._python_stack(p)
        patterns     = self._python_error_patterns(p)
        label        = getattr(p, "label",     "Python Project") or "Python Project"
        framework    = getattr(p, "framework", "FastAPI")        or "FastAPI"
        validate_cmd = self._clean_cmd(getattr(p, "validate_cmd", stack["server"]))
        database     = getattr(p, "database",   "") or ""
        return (
            f"{header}"
            "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━\n"
            "PYTHON — FORENSIC DEBUG\n"
            "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━\n"
            f"{ctx}\n"
            f"REQUEST: {request}\n"
            f"Project type: {label}\n\n"
            f"{arch}\n"
            "DEBUG PROTOCOL — execute in order:\n\n"
            "STEP 1 — MAP THE PROJECT\n"
            "  scan_project_directory → list ALL files and directories.\n"
            f"  Read {stack['dep_file']} → verify all deps installed in active venv.\n"
            "  Read .env.example → verify every variable is set in .env.\n"
            "  Verify: correct Python version active (python --version).\n\n"
            "STEP 2 — CAPTURE ALL ERRORS\n"
            f"  Run: {validate_cmd}\n"
            f"  Run: {stack['type_check']}\n"
            f"  Run: {stack['lint']}\n"
            "  Capture EVERY error, warning, and traceback.\n"
            "  Group by: file → error category → line number.\n\n"
            "STEP 3 — RESOLVE DEPENDENCY CONFLICTS\n"
            f"  Run: {stack['install']} 2>&1 | grep -i 'conflict\\|error\\|incompatible'\n"
            "  For any conflict:\n"
            "    a. Identify the two conflicting packages\n"
            "    b. Check PyPI for compatible version range\n"
            f"    c. Update {stack['dep_file']} with compatible versions\n"
            f"    d. Re-run: {stack['install']}\n\n"
            "STEP 4 — FOR EACH ERROR:\n"
            "  a. read_code_file → find ROOT CAUSE (not just the error line)\n"
            "  b. Check against PYTHON ARCHITECTURE RULES above\n"
            "  c. write_code_to_file → complete fix (full file, not snippet)\n"
            f"  d. {validate_cmd} → verify this specific error resolved\n"
            "  e. Do NOT introduce new errors while fixing\n\n"
            f"STEP 5 — {framework.upper()} BUG PATTERN CHECKLIST (verify each):\n\n"
            f"{patterns}\n"
            + (f"STEP 6 — DATABASE VERIFICATION\n"
               f"  Run: {stack['migrate']}\n"
               "  Verify: all tables exist with correct column types.\n"
               "  Verify: no pending migrations (alembic current == head).\n"
               "  Verify: indexes present on FK and frequently queried fields.\n\n"
               if database else
               "STEP 6 — SKIP (no database detected)\n\n") +
            "STEP 7 — TYPE + LINT CLEAN\n"
            f"  Run: {stack['type_check']} → zero mypy errors\n"
            f"  Run: {stack['lint']} → zero ruff warnings\n\n"
            "STEP 8 — STAGNATION GUARD\n"
            "  If error count unchanged after 2 fix iterations:\n"
            "  → Rewrite the ENTIRE affected module from scratch\n"
            "  → Do NOT patch the same broken code repeatedly\n\n"
            "STEP 9 — FULL BUILD PIPELINE\n"
            f"  {pipeline}\n"
            f"  Confirm: {zero}\n\n"
            "QUALITY CHECKLIST:\n"
            f"{checklist}\n\n"
            "⛔ FORBIDDEN: guessing without reading file, patching without confirming fix,\n"
            "             bare except, hardcoded secrets, SQL f-strings\n"
            f"✅ DONE WHEN: {zero} confirmed. NOT before."
        )

    def review(self, request: str, p: ProjectProfile) -> str:
        """
        Code review for Python projects — 5-criteria rubric.
        FIX v1: 4 flat unstructured categories with no repair protocol.
        """
        ctx          = self._platform_context(p)
        arch         = self._python_arch_rules(p)
        checklist    = self._checklist_str(p)
        zero         = self._zero_condition(p)
        stack        = self._python_stack(p)
        label        = getattr(p, "label",     "Python Project") or "Python Project"
        framework    = getattr(p, "framework", "FastAPI")        or "FastAPI"
        has_auth     = getattr(p, "has_auth",  False)
        has_ml       = getattr(p, "has_ml",    False)
        has_cli      = getattr(p, "has_cli",   False)
        validate_cmd = self._clean_cmd(getattr(p, "validate_cmd", stack["server"]))
        lint_cmd     = self._clean_cmd(getattr(p, "lint_cmd",     stack["lint"]))
        test_cmd     = self._clean_cmd(getattr(p, "test_cmd",     stack["test"]))

        auth_check = (
            "  Auth (CRITICAL — check all):\n"
            "    □ Passwords: bcrypt/argon2 — NEVER hashlib for passwords\n"
            "    □ JWT secret from env var — NEVER hardcoded\n"
            "    □ Token expiry: access ≤ 15 min, refresh ≤ 7 days\n"
            "    □ Rate limit on login/register endpoints\n"
            "    □ Protected routes: verify all require valid token\n"
        ) if has_auth else ""

        ml_check = (
            "  ML-specific:\n"
            "    □ Random seeds set for reproducibility\n"
            "    □ Model weights not committed to git (use .gitignore)\n"
            "    □ Training metrics logged (MLflow / W&B / tensorboard)\n"
            "    □ No hardcoded dataset paths — use config\n"
            "    □ GPU/CPU fallback handled gracefully\n"
        ) if has_ml else ""

        cli_check = (
            "  CLI-specific:\n"
            "    □ --help text on every command and option\n"
            "    □ Non-zero exit code on error: sys.exit(1)\n"
            "    □ No tracebacks exposed to end user — catch + friendly message\n"
            "    □ --version flag implemented\n"
        ) if has_cli else ""

        return (
            "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━\n"
            "PYTHON — CODE REVIEW\n"
            "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━\n"
            f"{ctx}\n"
            f"ORIGINAL REQUEST: {request}\n"
            f"Project type: {label}\n\n"
            f"{arch}\n"
            "REVIEW SCORING RUBRIC (10 points total):\n\n"
            "CRITERION 1 — Feature Completeness (3 pts)\n"
            f"  Every feature/endpoint in: \"{request}\" is implemented.\n"
            "  No stubs, no pass, no TODOs, no '# implement later'.\n"
            "  Mark each: ✅ present | ❌ missing → fix immediately.\n\n"
            "CRITERION 2 — Code Quality (2 pts)\n"
            f"  Run: {lint_cmd}\n"
            "  Zero ruff warnings + zero mypy errors.\n"
            "  Type hints on ALL public functions.\n"
            "  Docstrings on all public classes and methods.\n"
            "  No dead code, no commented-out blocks, no print() for logging.\n\n"
            "CRITERION 3 — Security (3 pts)\n"
            "  No hardcoded secrets in any source file.\n"
            "  All SQL via ORM or parameterised queries — no f-string SQL.\n"
            "  No shell=True with user-controlled input.\n"
            "  No pickle.loads() on untrusted data.\n"
            "  No eval()/exec() on user input.\n"
            f"{auth_check}\n"
            "CRITERION 4 — Performance + Correctness (1 pt)\n"
            "  No N+1 queries in list operations.\n"
            "  Async I/O used correctly — no blocking calls in async functions.\n"
            "  Connection pooling configured with limits.\n"
            "  No unbounded list/result returns — pagination enforced.\n"
            f"{ml_check}"
            f"{cli_check}\n"
            "CRITERION 5 — Test Coverage (1 pt)\n"
            f"  Run: {test_cmd}\n"
            "  All tests pass.\n"
            "  Happy path + error path + edge case covered per function.\n"
            "  Test DB isolated from production DB.\n\n"
            "FOR EVERY ISSUE FOUND:\n"
            "  1. read_code_file → confirm the issue\n"
            "  2. write_code_to_file → fix it (full file)\n"
            f"  3. {validate_cmd} → verify resolved\n\n"
            "QUALITY CHECKLIST:\n"
            f"{checklist}\n\n"
            "OUTPUT FORMAT:\n"
            "  Score: X/10\n"
            "  Issues fixed: [list]\n"
            "  Issues remaining: [list or 'None']\n"
            "  Recommendation: SHIP / DEBUG / REDESIGN\n\n"
            f"✅ DONE WHEN: Score >= 8/10 AND {zero}."
        )

    def test(self, request: str, p: ProjectProfile) -> str:
        """
        Testing prompt for Python projects — 8 steps.
        FIX v1: only 4 steps, no async testing, no property-based tests,
                no DB isolation, no coverage target.
        """
        header    = self._project_header(p)
        ctx       = self._platform_context(p)
        zero      = self._zero_condition(p)
        stack     = self._python_stack(p)
        label     = getattr(p, "label",     "Python Project") or "Python Project"
        has_async = getattr(p, "has_async", False)
        has_auth  = getattr(p, "has_auth",  False)
        has_ml    = getattr(p, "has_ml",    False)
        database  = getattr(p, "database",  "") or ""
        test_cmd  = self._clean_cmd(getattr(p, "test_cmd", stack["test"]))

        auth_tests = (
            "  Auth flow:\n"
            "    register valid user      → 201 + user created\n"
            "    login valid credentials  → 200 + access + refresh token\n"
            "    login wrong password     → 401 (same message as wrong email)\n"
            "    access protected route   → 200 with valid token\n"
            "    access protected route   → 401 without token\n"
            "    access protected route   → 401 with expired token\n"
            "    refresh valid token      → 200 + new access token\n"
            "    refresh used token       → 401 (rotation enforced)\n"
        ) if has_auth else ""

        ml_tests = (
            "  ML-specific:\n"
            "    torch.manual_seed(42) / np.random.seed(42) in conftest\n"
            "    Model forward pass: correct output shape\n"
            "    Loss decreases after 1 training step\n"
            "    Save/load checkpoint: model weights identical after reload\n"
            "    Inference on CPU and GPU (if available)\n"
        ) if has_ml else ""

        async_marker = (
            "  All async test functions decorated with @pytest.mark.asyncio\n"
            "  conftest.py: event_loop fixture with scope='session'\n"
            "  Async DB sessions: use AsyncClient / async test DB fixture\n"
        ) if has_async else ""

        return (
            f"{header}"
            "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━\n"
            "PYTHON — TEST SUITE\n"
            "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━\n"
            f"{ctx}\n"
            f"REQUEST: {request}\n"
            f"Project type: {label}\n"
            f"Test runner: {stack['test']}\n\n"
            "TESTING PROTOCOL:\n\n"
            "STEP 1 — SCAN PROJECT\n"
            "  scan_project_directory → list ALL source files.\n"
            "  read_multiple_files → read every module before writing tests.\n"
            "  List every function, class, and endpoint to test.\n\n"
            "STEP 2 — WRITE conftest.py (tests/conftest.py)\n"
            "  Shared fixtures:\n"
            + (f"    - async_client: AsyncClient wrapping FastAPI app\n"
               if "fastapi" in (getattr(p, "framework", "") or "").lower() else "") +
            (f"    - test_db: isolated test database session (not production)\n" if database else "") +
            "    - Any shared mock objects or test data factories\n"
            f"{async_marker}\n"
            "STEP 3 — WRITE UNIT TESTS (tests/unit/)\n"
            "  One test file per module.\n"
            "  Mock: ALL external calls (DB, HTTP, cache, filesystem).\n"
            "  For each function:\n"
            "    ✅ Happy path  — valid input → correct output\n"
            "    ✅ Error path  — invalid input → correct exception raised\n"
            "    ✅ Edge case   — None, empty string, zero, max int\n\n"
            "STEP 4 — WRITE INTEGRATION TESTS (tests/integration/)\n"
            "  One test file per router / service module.\n"
            "  For every API endpoint:\n"
            "    ✅ Happy path      — valid input → correct response + status code\n"
            "    ✅ Validation fail  — bad input → 422/400 with detail\n"
            "    ✅ Not found        — missing resource → 404\n"
            "    ✅ Server error     — DB down (mock) → 500 with safe message\n"
            "    ✅ Pagination       — list endpoints respect limit/offset\n\n"
            f"{auth_tests}"
            + (f"STEP 5 — WRITE DB TESTS (tests/db/)\n"
               f"  Use isolated test DB — NEVER production DB.\n"
               "  Reset state between tests: transaction rollback or truncate.\n"
               "  CRUD for every model:\n"
               "    Create: valid data → persisted\n"
               "    Read:   by PK, by unique field, not found → None\n"
               "    Update: partial update → only target fields changed\n"
               "    Delete: cascade behaviour verified\n"
               "  Unique constraint violation → correct exception raised\n\n"
               if database else
               "STEP 5 — SKIP (no database detected)\n\n") +
            "STEP 6 — WRITE PROPERTY-BASED TESTS (tests/property/)\n"
            "  Use Hypothesis for critical business logic functions:\n"
            "    from hypothesis import given, strategies as st\n"
            "    @given(st.integers(), st.text())\n"
            "    def test_my_func(n, s): ...\n"
            "  Target: parsing, validation, serialisation functions.\n\n"
            f"{ml_tests}"
            "STEP 7 — RUN ALL TESTS\n"
            f"  Run: {test_cmd}\n"
            "  Fix ALL failures before proceeding.\n\n"
            "STEP 8 — COVERAGE CHECK\n"
            f"  Run: {test_cmd} --cov=src --cov-report=term-missing\n"
            "  Target: >= 80% line coverage on src/ services and routers.\n"
            "  write_code_to_file → save all test files.\n\n"
            f"✅ DONE WHEN: {test_cmd} — ALL tests pass. NOT before."
        )

    def document(self, request: str, p: ProjectProfile) -> str:
        """
        Complete documentation for Python projects — 13-section README
        + CHANGELOG.md + docs/ARCHITECTURE.md.
        FIX v1: document() method did not exist at all.
        """
        ctx          = self._platform_context(p)
        pipeline     = self._build_pipeline(p)
        flags        = self._feature_flags(p)
        stack        = self._python_stack(p)
        label        = getattr(p, "label",        "Python Project") or "Python Project"
        pkg_name     = getattr(p, "package_name", "mypackage")      or "mypackage"
        framework    = getattr(p, "framework",    "FastAPI")        or "FastAPI"
        language     = getattr(p, "language",     "Python")         or "Python"
        database     = getattr(p, "database",     "none")           or "none"
        py_ver       = getattr(p, "python_version", "3.11")         or "3.11"
        has_auth     = getattr(p, "has_auth",     False)
        has_ml       = getattr(p, "has_ml",       False)
        has_cli      = getattr(p, "has_cli",      False)
        install_cmd  = self._clean_cmd(getattr(p, "install_cmd",  stack["install"]))
        validate_cmd = self._clean_cmd(getattr(p, "validate_cmd", stack["server"]))
        test_cmd     = self._clean_cmd(getattr(p, "test_cmd",     stack["test"]))
        migrate_cmd  = stack["migrate"]

        auth_section = (
            "  §12b Authentication\n"
            "        JWT flow: obtain access token, use it, refresh, logout.\n"
            "        curl examples for each auth endpoint.\n"
            "        Token storage recommendations for API consumers.\n"
        ) if has_auth else ""

        ml_section = (
            "  §12c ML / Training\n"
            "        How to run training: python src/train.py --config config.yaml\n"
            "        How to run inference: python src/infer.py --input data/\n"
            "        Experiment tracking: MLflow / W&B dashboard URL.\n"
            "        Model registry: where weights are stored.\n"
        ) if has_ml else ""

        cli_section = (
            "  §12d CLI Reference\n"
            f"        {pkg_name} --help\n"
            "        Every command and option documented with examples.\n"
        ) if has_cli else ""

        return (
            "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━\n"
            "PYTHON — DOCUMENTATION\n"
            "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━\n"
            f"{ctx}\n"
            f"REQUEST: {request}\n"
            f"Project type: {label}\n\n"
            "Detected flags:\n"
            f"{flags}\n"
            "DOCUMENTATION STEPS:\n\n"
            "STEP 1 — SCAN PROJECT\n"
            "  scan_project_directory → list all files.\n\n"
            "STEP 2 — READ SOURCE\n"
            f"  read_multiple_files → entry point, {stack['dep_file']}, routers/, services/\n\n"
            f"STEP 3 — WRITE README.md for {pkg_name}\n"
            "  with ALL 13 sections:\n\n"
            f"  §1  Project Overview — what {pkg_name} does, for whom, why\n"
            "  §2  Features — bulleted list matching the original request\n"
            "  §3  Tech Stack\n"
            f"       - Framework : {framework}\n"
            f"       - Language  : {language} {py_ver}\n"
            f"       - Database  : {database}\n"
            f"       - ORM       : {stack['orm']}\n"
            "  §4  Requirements\n"
            f"       - Python {py_ver}+\n"
            "       - pip / pipx\n"
            f"       - {database} installed or Docker\n"
            "  §5  Installation\n"
            f"       git clone ... && cd {pkg_name}\n"
            "       python -m venv .venv && source .venv/bin/activate\n"
            f"       {install_cmd}\n"
            "       cp .env.example .env  # fill in values\n"
            "  §6  Database Setup\n"
            f"       {migrate_cmd}\n"
            "  §7  Running\n"
            f"       Development: {stack['server']}\n"
            f"       Production:  {validate_cmd}\n"
            "  §8  API Documentation\n"
            "       Swagger UI: http://localhost:8000/docs\n"
            "       ReDoc:      http://localhost:8000/redoc\n"
            "  §9  Testing\n"
            f"       {test_cmd} --cov=src\n"
            "  §10 Environment Variables\n"
            "       Every variable in .env.example with purpose + example value\n"
            "  §11 Project Structure\n"
            "       Full file tree with one-line description per file\n"
            f"{auth_section}"
            f"{ml_section}"
            f"{cli_section}"
            "  §12 Deployment\n"
            "       Docker: docker-compose up --build\n"
            "       Railway/Render: connect repo, set env vars, deploy\n"
            "       Bare VPS: systemd service config\n"
            "  §13 Troubleshooting — top 5 Python-specific issues + fixes\n"
            "       (include: venv not active, .env missing, migration conflict,\n"
            "        CORS error, import error)\n\n"
            "STEP 4 — WRITE CHANGELOG.md\n"
            "  Keep a Changelog format.\n"
            "  v1.0.0 — Initial release with all shipped features.\n\n"
            "STEP 5 — WRITE docs/ARCHITECTURE.md\n"
            "  Layered architecture diagram (ASCII or Mermaid).\n"
            "  Data flow: request → router → service → repository → DB → response.\n"
            "  Key design decisions and trade-offs.\n"
            "  Third-party integrations and their purpose.\n\n"
            "STEP 6 — BUILD PIPELINE REFERENCE\n"
            f"  {pipeline}\n"
            "⛔ FORBIDDEN: TODOs, placeholders, [INSERT X] left blank\n"
            "✅ DONE WHEN: README.md + CHANGELOG.md + docs/ARCHITECTURE.md saved."
        )

    def security(self, request: str, p: ProjectProfile) -> str:
        """
        Security audit for Python projects — NEW in v2.
        Python-specific: secrets, SQL injection, subprocess shell,
        pickle, eval, CVE deps, SSRF, path traversal.
        """
        ctx          = self._platform_context(p)
        stack        = self._python_stack(p)
        label        = getattr(p, "label",     "Python Project") or "Python Project"
        framework    = getattr(p, "framework", "FastAPI")        or "FastAPI"
        has_auth     = getattr(p, "has_auth",  False)
        database     = getattr(p, "database",  "") or ""
        validate_cmd = self._clean_cmd(getattr(p, "validate_cmd", stack["server"]))
        return (
            "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━\n"
            "PYTHON — SECURITY AUDIT\n"
            "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━\n"
            f"{ctx}\n"
            f"REQUEST: {request}\n"
            f"Project type: {label}\n\n"
            "PYTHON SECURITY AUDIT PROTOCOL — OWASP + Python-specific:\n\n"
            "STEP 1 — SECRET SCAN (CRITICAL)\n"
            "  Grep ALL source files for:\n"
            "    password, secret, api_key, token, Bearer, AWS_ACCESS\n"
            "  Grep for string patterns:\n"
            "    'sk-', 'ghp_', 'AKIA', 'eyJ' (JWT), 'postgresql://', 'mysql://'\n"
            "  Any hardcoded credential → CRITICAL → move to .env + rotate\n"
            "  Verify .env in .gitignore — run: git log --all -- .env\n\n"
            "STEP 2 — INJECTION VULNERABILITIES (CRITICAL)\n"
            "  SQL injection:\n"
            "    Grep for: f'SELECT', f'INSERT', f'UPDATE', f'DELETE', .format('SELECT')\n"
            "    Any SQL string construction → CRITICAL → replace with ORM / params\n"
            "  Shell injection:\n"
            "    Grep for: subprocess.run(*,shell=True), os.system(), os.popen()\n"
            "    Any shell=True with variable input → CRITICAL → use list form\n"
            "  Code injection:\n"
            "    Grep for: eval(, exec(, __import__(, compile(\n"
            "    Any eval/exec with user data → CRITICAL → remove entirely\n\n"
                        "STEP 3 — DESERIALISATION ATTACKS\n"
            "  Grep for: pickle.loads(, pickle.load(, yaml.load( (without Loader=)\n"
            "  pickle.loads() on untrusted data → CRITICAL → replace with json.loads()\n"
            "  yaml.load(data) → HIGH → replace with yaml.safe_load(data)\n"
            "  jsonpickle.decode() on user data → CRITICAL → remove\n\n"
            "STEP 4 — PATH TRAVERSAL\n"
            "  Grep for: open(user_input), Path(user_input), os.path.join(*, user_var)\n"
            "  Any user-controlled file path → HIGH\n"
            "  Fix:\n"
            "    safe = (ALLOWED_DIR / user_input).resolve()\n"
            "    if not str(safe).startswith(str(ALLOWED_DIR)): raise ValueError\n\n"
            "STEP 5 — SSRF (Server-Side Request Forgery)\n"
            "  Grep for: requests.get(url), httpx.get(url) where url comes from request\n"
            "  Any user-controlled URL fetched server-side → HIGH\n"
            "  Fix: allowlist of permitted domains; block 169.254.x.x, 10.x, 172.x, 127.x\n\n"
            + ("STEP 6 — AUTH SECURITY (CRITICAL)\n"
               "  Grep for: hashlib.md5, hashlib.sha1, hashlib.sha256 used for passwords\n"
               "  Any hashlib for password storage → CRITICAL → replace with bcrypt/argon2\n"
               "  JWT: grep for algorithm='none' or verify=False → CRITICAL\n"
               "  JWT secret: verify it is from env var and >= 32 random chars\n"
               "  Token expiry: access <= 15 min, refresh <= 7 days\n"
               "  User enumeration: login error must be identical for wrong email/password\n\n"
               if has_auth else
               "STEP 6 — ACCESS CONTROL\n"
               "  API key storage: keys stored as hash — not plaintext in DB\n"
               "  Rate limiting configured on all public endpoints\n"
               "  CORS allow-list: no wildcard * in production\n\n") +
            "STEP 7 — DEPENDENCY CVE AUDIT\n"
            f"  Run: pip-audit --requirement {stack['dep_file']}\n"
            "  Run: safety check -r requirements.txt\n"
            "  Fix ALL CRITICAL and HIGH CVEs.\n"
            "  Pin patched versions in requirements.txt.\n\n"
            + (f"STEP 8 — DATABASE SECURITY\n"
               f"  All queries via {stack['orm']} — no raw string SQL\n"
               "  Connection string in DATABASE_URL env var only\n"
               "  DB user has minimum permissions (no superuser in app)\n"
               "  Connection pool: max connections configured + timeout set\n\n"
               if database else
               "STEP 8 — SKIP (no database detected)\n\n") +
            "SCORING:\n"
            "  CRITICAL (-3): hardcoded secrets, SQL f-string injection, shell=True user input,\n"
            "                 pickle.loads untrusted, eval(user_input), plaintext passwords,\n"
            "                 JWT verify=False, .env committed to git\n"
            "  HIGH (-2): yaml.load without Loader, path traversal, SSRF,\n"
            "             wildcard CORS in production, no rate limiting on auth\n"
            "  MEDIUM (-1): missing input validation, verbose error messages,\n"
            "               debug=True in production, no request ID logging\n\n"
            f"FOR EVERY ISSUE: fix with write_code_to_file.\n"
            f"Run: {validate_cmd} → confirm server starts cleanly after fixes.\n\n"
            "✅ DONE WHEN: Security score >= 8/10. Zero CRITICAL issues."
        )

    def marketing(self, request: str, p: ProjectProfile) -> str:
        """
        Marketing content for Python projects — NEW in v2.
        Adapts per project type:
          CLI tool  → GitHub README hero + PyPI listing + Homebrew tap
          API       → RapidAPI + Hacker News Show HN + X thread
          Library   → PyPI + Dev.to article + X thread
          ML model  → HuggingFace model card + Papers with Code + X thread
        """
        ctx       = self._platform_context(p)
        flags     = self._feature_flags(p)
        stack     = self._python_stack(p)
        label     = getattr(p, "label",        "Python Project") or "Python Project"
        pkg_name  = getattr(p, "package_name", "mypackage")      or "mypackage"
        framework = getattr(p, "framework",    "FastAPI")        or "FastAPI"
        database  = getattr(p, "database",     "none")           or "none"
        audience  = getattr(p, "target_audience", "developers")  or "developers"
        py_ver    = getattr(p, "python_version", "3.11")         or "3.11"
        has_ml    = getattr(p, "has_ml",        False)
        has_cli   = getattr(p, "has_cli",       False)

        if has_ml:
            platform4 = (
                "PLATFORM 4 — HuggingFace Model Card (README.md)\n"
                "  model-index YAML header: task, dataset, metrics\n"
                "  Sections: Model Description → Training Data → Evaluation Results\n"
                "            → How to Use (code block) → Limitations → Citation\n"
                "  Benchmark table: metric | this model | baseline | SOTA\n\n"
            )
            platform5 = (
                "PLATFORM 5 — Papers with Code / arXiv Abstract\n"
                "  Title (academic, < 15 words)\n"
                "  Abstract (250 words): problem → method → results → contribution\n"
                "  Benchmark comparison table\n"
                "  GitHub link + reproducibility statement\n\n"
            )
        elif has_cli:
            platform4 = (
                "PLATFORM 4 — PyPI Project Description\n"
                "  Badges: PyPI version, Python versions, license, downloads\n"
                "  One-liner install: pip install {pkg_name}\n"
                "  Quick start: 3 most common commands with output screenshots\n"
                "  Full feature table\n\n"
            )
            platform5 = (
                "PLATFORM 5 — Homebrew Tap Description + Formula\n"
                f"  Formula name: {pkg_name}\n"
                "  Description (< 80 chars)\n"
                "  Install: brew install user/{pkg_name}\n"
                "  Test block for brew test\n\n"
            )
        else:
            platform4 = (
                "PLATFORM 4 — RapidAPI / API Marketplace Listing\n"
                "  API name + tagline (< 60 chars)\n"
                "  Description (500 chars): endpoints, use cases, rate limits\n"
                f"  Quick start curl example for the primary endpoint\n"
                "  Pricing tier suggestion (Free / Freemium / Paid)\n\n"
            )
            platform5 = (
                "PLATFORM 5 — Dev.to / Hashnode Technical Article\n"
                "  Title: 'Build X with {framework} in Y minutes'\n"
                "  Body: problem → architecture → key code snippets → deploy\n"
                "  Tags: python, {framework_lower}, api, opensource\n"
                "  Cover image description\n\n"
            ).format(
                framework=framework,
                framework_lower=framework.lower()
            )

        return (
            "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━\n"
            "PYTHON — MARKETING CONTENT\n"
            "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━\n"
            f"{ctx}\n"
            f"REQUEST: {request}\n"
            f"Project type: {label} | Audience: {audience}\n\n"
            "Detected flags:\n"
            f"{flags}\n"
            "Generate a complete Python project launch content pack.\n\n"
            "PLATFORM 1 — GitHub README Hero Section\n"
            "  Project name + one-line description (< 15 words)\n"
            "  3-line value proposition (what / for whom / why better)\n"
            f"  Badges: Python {py_ver}, {framework}, {database}, license, CI status, coverage\n"
            f"  Quick start one-liner:\n"
            f"    pip install {pkg_name} && {stack['server']}\n"
            "  Animated GIF/screenshot description (describe what to record)\n\n"
            "PLATFORM 2 — Hacker News Show HN Post\n"
            "  Title (60 chars max, no buzzwords, specific and technical)\n"
            "  Body:\n"
            "    - Problem this solves (1 paragraph)\n"
            f"    - How it works: {framework} + {database} (technical)\n"
            "    - Benchmark or key metric\n"
            "    - GitHub link + install command\n"
            "    - What feedback you're looking for\n\n"
            "PLATFORM 3 — X (Twitter) Developer Thread\n"
            "  Thread (7 tweets):\n"
            "    1. Hook: the problem this solves\n"
            f"    2. The tech stack: {framework} + {database}\n"
            "    3. Key feature 1 + code snippet\n"
            "    4. Key feature 2 + code snippet\n"
            "    5. Performance / benchmark stat\n"
            f"    6. Install: pip install {pkg_name}\n"
            "    7. GitHub link + CTA\n"
            "  3 standalone viral posts\n"
            "  2 A/B hook variants\n\n"
            f"{platform4}"
            f"{platform5}"
            "CONTENT RULES:\n"
            f"  - Real project name ({pkg_name}) throughout — no placeholders\n"
            f"  - Real stack ({framework} + {database}) and real code examples\n"
            "  - pip install one-liner on every platform\n"
            "  - Benchmark / metric cited if available\n"
            "  - Benefit-first language — not feature-first\n"
            f"  - Python {py_ver} compatibility stated\n\n"
            "✅ DONE WHEN: All 5 platforms complete. Zero placeholders."
        )
