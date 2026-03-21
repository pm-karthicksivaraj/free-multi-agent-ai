# ============================================================
# templates/web_backend.py — Web Backend Templates v2 "TURBO"
# Covers: FastAPI, Django, Flask, Express, NestJS, Laravel, Rails
# Also used for fullstack projects
#
# Changes from v1:
# 1.  sys.path fixed — PROJECT ROOT (2 levels up), not implicit
#     FIX: v1 had no sys.path setup — cross-module imports failed
# 2.  All imports guarded with ImportError fallbacks
#     FIX: v1 hard imports crashed if modules unavailable
# 3.  All f"""...""" triple-quote blocks replaced with
#     parenthesised string concatenation — eliminates \n corruption
#     FIX: v1 raw multiline f-strings had invisible whitespace bugs
# 4.  All methods typed -> str
#     FIX: v1 had no return type annotations
# 5.  _backend_arch_rules() added — central backend code quality rules
#     injected into code(), debug(), review()
#     FIX: v1 had ad-hoc inline rules, inconsistent across methods
# 6.  _platform_context() + _build_pipeline() injected into all methods
#     FIX: v1 used only p.framework/p.database — lost full context
# 7.  _feature_flags() added — backend-specific flag summary block
#     (auth, database, ORM, caching, queue, grpc, docker)
# 8.  _framework_stack() added — framework-aware dependency file,
#     migration command, ORM, and server command per framework
#     FIX: v1 had hardcoded FastAPI/Python assumptions throughout
# 9.  _framework_error_patterns() added — 20 bug patterns across
#     5 categories, framework-aware (FastAPI/Django/Express/NestJS...)
#     FIX: v1 had 7 flat patterns, not framework-specific
# 10. research() rebuilt — 10 sections (was 8), adds:
#     §9 Caching + rate limiting strategy
#     §10 Observability (logging, metrics, tracing)
# 11. plan() rebuilt — 8 sections (was 6), adds:
#     §7 Security plan (secrets, SQL injection, auth)
#     §8 Build pipeline (install → migrate → validate → test)
#     DB schema now includes migration file naming convention
# 12. code() rebuilt — 10 steps (was 9), adds:
#     Mode-awareness (new vs fix), stagnation guard (step 9)
#     _backend_arch_rules() injected, migration step separated
# 13. debug() rebuilt — 8 steps (was 7), adds:
#     Stagnation guard, 20 framework-aware bug patterns
#     across 5 categories (imports, DB, HTTP, auth, config)
# 14. review() rebuilt — 6-criteria rubric (was flat block)
#     matches base.py review() structure + auth/perf checks preserved
# 15. test() rebuilt — 8 steps (was 6), adds:
#     Contract tests, DB isolation, coverage target,
#     framework-aware test library selection
# 16. document() rebuilt — 13 sections (was ~12)
#     + CHANGELOG.md + docs/API.md outputs
#     install_cmd/validate_cmd/test_cmd cleaned via _clean_cmd()
#     FIX: v1 used brittle .replace() chains
# 17. security() added — NEW backend security audit method
#     Covers: SQL injection, IDOR, JWT, secrets, dependency audit
# 18. marketing() added — NEW backend project marketing content
# 19. _clean_cmd() added — strips execute_python_code: prefix
#     FIX: v1 used brittle .replace() chains in document()
# ============================================================
from __future__ import annotations

import os
import sys

# ── Project root on sys.path ──────────────────────────────────
# This file: templates/web_backend.py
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
        label:           str   = "Web Backend"
        framework:       str   = "FastAPI"
        language:        str   = "Python"
        package_name:    str   = "myapi"
        platform:        str   = "Linux / macOS / Windows"
        target_audience: str   = "developers"
        output_dir:      str   = ""
        checklist:       list  = []
        required_files:  list  = []
        dependencies:    list  = []
        api_contract:    str   = ""
        database:        str   = "PostgreSQL"
        has_auth:        bool  = False
        has_cache:       bool  = False
        has_queue:       bool  = False
        has_grpc:        bool  = False
        has_docker:      bool  = False
        has_websocket:   bool  = False
        install_cmd:     str   = "pip install -r requirements.txt"
        validate_cmd:    str   = "uvicorn app.main:app --host 0.0.0.0 --port 8000"
        zero_condition:  str   = "server starts and all endpoints return correct status codes"
        test_cmd:        str   = "pytest tests/ -v"
        lint_cmd:        str   = "ruff check . && mypy ."


# ══════════════════════════════════════════════════════════════
# WEB BACKEND TEMPLATES
# ══════════════════════════════════════════════════════════════

class WebBackendTemplates(BaseTemplates):
    """
    Prompt templates for web backend projects:
    FastAPI, Django, Flask, Express, NestJS, Laravel, Rails.
    Also used for fullstack projects.

    Inherits shared helpers from BaseTemplates:
      _project_header(), _checklist_str(), _required_files_str()
      _deps_str(), _platform_context(), _build_pipeline()
      _zero_condition()

    Adds backend-specific helpers:
      _backend_arch_rules()       — central backend code quality rules
      _feature_flags()            — backend feature flag summary block
      _framework_stack()          — framework-aware dep file, ORM, migration
      _framework_error_patterns() — 20 bug patterns, framework-aware
      _framework_test_lib()       — correct test library per framework
      _clean_cmd()                — strips execute_python_code: prefix
    """

    # ══════════════════════════════════════════════════════════
    # BACKEND-SPECIFIC HELPERS
    # ══════════════════════════════════════════════════════════

    def _backend_arch_rules(self, p: ProjectProfile) -> str:
        """
        Central backend architecture rules — injected into
        code(), debug(), review().
        Framework-aware: FastAPI / Django / Flask / Express / NestJS / Laravel / Rails.
        """
        framework = (getattr(p, "framework", "FastAPI") or "FastAPI").lower()
        language  = (getattr(p, "language",  "Python")  or "Python").lower()
        database  = getattr(p, "database",   "PostgreSQL") or "PostgreSQL"
        has_auth  = getattr(p, "has_auth",   False)
        stack     = self._framework_stack(p)

        if "python" in language:
            lang_block = (
                "PYTHON     : Type hints on ALL functions — no bare `def f(x):`\n"
                "             Use Pydantic models for ALL request/response bodies\n"
                "             No bare `except:` — always catch specific exceptions\n"
                "             f-strings for logging — no %-formatting\n"
            )
        elif "javascript" in language or "typescript" in language:
            lang_block = (
                "JS/TS      : TypeScript strict mode throughout — no `any` types\n"
                "             async/await everywhere — no raw Promise chains\n"
                "             All errors caught in try/catch — no unhandled rejections\n"
            )
        elif "php" in language:
            lang_block = (
                "PHP        : Type declarations on all methods (PHP 8.1+)\n"
                "             No dynamic property creation — declare all properties\n"
                "             Use match expressions over switch where possible\n"
            )
        elif "ruby" in language:
            lang_block = (
                "RUBY       : Explicit return types via Sorbet/RBS signatures\n"
                "             rescue StandardError — not bare rescue\n"
            )
        else:
            lang_block = (
                "LANGUAGE   : Type hints / annotations on all public functions\n"
                "             All error paths explicitly handled\n"
            )

        auth_block = (
            "AUTH       : JWT — short expiry (15m access, 7d refresh)\n"
            "             Refresh token rotation on every use\n"
            "             Tokens NEVER in localStorage — httpOnly cookie or memory\n"
            "             Password: bcrypt/argon2 only — NEVER MD5/SHA1/SHA256\n"
            "             Rate limit all auth endpoints: 5 req/min max\n\n"
        ) if has_auth else ""

        return (
            "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━\n"
            f"BACKEND ARCHITECTURE RULES — MANDATORY ({getattr(p, 'framework', 'FastAPI')})\n"
            "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━\n"
            f"{lang_block}\n"
            "SECRETS    : NEVER hardcode secrets — always use environment variables\n"
            "             .env.example must list every variable with description\n"
            "             .env NEVER committed to git — add to .gitignore\n"
            "             Fail fast at startup if required env vars are missing\n\n"
            "VALIDATION : Input validation on EVERY endpoint parameter\n"
            "             Return 422/400 with clear message on invalid input\n"
            "             Sanitise all string inputs — no raw user data in queries\n\n"
            "HTTP       : Correct status codes on EVERY response:\n"
            "             200 OK / 201 Created / 204 No Content\n"
            "             400 Bad Request / 401 Unauthorized / 403 Forbidden\n"
            "             404 Not Found / 409 Conflict / 422 Unprocessable\n"
            "             500 Internal Server Error (never expose stack trace)\n\n"
            f"DATABASE   : {database} — ALWAYS use ORM or parameterised queries\n"
            "             NEVER string-concatenate SQL — SQL injection risk\n"
            "             All DB operations: try/except with rollback on failure\n"
            "             Pagination on ALL list endpoints (default limit 20)\n"
            "             Indexes on all foreign keys and frequently queried fields\n\n"
            f"{auth_block}"
            "CORS       : Explicit allow-list of origins — NEVER wildcard *\n"
            "             Only allow methods and headers your API actually uses\n\n"
            "LOGGING    : Structured logging — not print() / console.log()\n"
            "             Log all errors with request ID for tracing\n"
            "             NEVER log passwords, tokens, or PII\n\n"
            f"INSTALL    : {stack['install']}\n"
            f"MIGRATE    : {stack['migrate']}\n"
            f"LINT       : {stack['lint']}\n"
            f"TEST       : {stack['test']}\n"
            "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━\n"
        )

    def _feature_flags(self, p: ProjectProfile) -> str:
        """Return detected backend feature flag summary block."""
        framework   = getattr(p, "framework",     "FastAPI")     or "FastAPI"
        language    = getattr(p, "language",      "Python")      or "Python"
        database    = getattr(p, "database",      "none")        or "none"
        has_auth    = getattr(p, "has_auth",      False)
        has_cache   = getattr(p, "has_cache",     False)
        has_queue   = getattr(p, "has_queue",     False)
        has_grpc    = getattr(p, "has_grpc",      False)
        has_docker  = getattr(p, "has_docker",    False)
        has_ws      = getattr(p, "has_websocket", False)
        return (
            f"  Framework      : {framework}\n"
            f"  Language       : {language}\n"
            f"  Database       : {database}\n"
            f"  Authentication : {'Yes — JWT/session' if has_auth else 'No'}\n"
            f"  Caching        : {'Yes — Redis/in-memory' if has_cache else 'No'}\n"
            f"  Task queue     : {'Yes — Celery/BullMQ' if has_queue else 'No'}\n"
            f"  gRPC           : {'Yes — proto + impl' if has_grpc else 'No'}\n"
            f"  WebSocket      : {'Yes' if has_ws else 'No'}\n"
            f"  Docker         : {'Yes — Dockerfile + compose' if has_docker else 'No'}\n"
        )

    def _framework_stack(self, p: ProjectProfile) -> dict[str, str]:
        """
        Return framework-aware commands and tool names.
        FIX v1: hardcoded FastAPI/Python assumptions throughout all methods.
        """
        framework = (getattr(p, "framework", "FastAPI") or "FastAPI").lower()
        language  = (getattr(p, "language",  "Python")  or "Python").lower()
        database  = getattr(p, "database",   "") or ""

        if any(x in framework for x in ["fastapi", "flask"]):
            return {
                "dep_file":  "requirements.txt",
                "install":   "pip install -r requirements.txt",
                "migrate":   "alembic upgrade head",
                "lint":      "ruff check . && mypy .",
                "test":      "pytest tests/ -v --tb=short",
                "server":    "uvicorn app.main:app --reload",
                "orm":       "SQLAlchemy + Alembic",
                "schema":    "Pydantic v2 models",
                "env_lib":   "python-dotenv",
                "log_lib":   "structlog or loguru",
            }
        elif "django" in framework:
            return {
                "dep_file":  "requirements.txt",
                "install":   "pip install -r requirements.txt",
                "migrate":   "python manage.py migrate",
                "lint":      "ruff check . && mypy .",
                "test":      "python manage.py test",
                "server":    "python manage.py runserver",
                "orm":       "Django ORM",
                "schema":    "Django REST Framework serializers",
                "env_lib":   "django-environ",
                "log_lib":   "Django logging (dictConfig)",
            }
        elif "express" in framework or ("node" in language and "nest" not in framework):
            db_lib = "mongoose" if "mongo" in database.lower() else "prisma"
            return {
                "dep_file":  "package.json",
                "install":   "npm install",
                "migrate":   f"{db_lib} migrate (or npx prisma migrate dev)",
                "lint":      "eslint . && tsc --noEmit",
                "test":      "npm test",
                "server":    "node src/index.js",
                "orm":       f"{db_lib.title()} ORM",
                "schema":    "Zod / Joi validation",
                "env_lib":   "dotenv",
                "log_lib":   "pino or winston",
            }
        elif "nestjs" in framework or "nest" in framework:
            return {
                "dep_file":  "package.json",
                "install":   "npm install",
                "migrate":   "npx typeorm migration:run",
                "lint":      "eslint . && tsc --noEmit",
                "test":      "npm run test",
                "server":    "npm run start:dev",
                "orm":       "TypeORM or Prisma",
                "schema":    "class-validator + class-transformer DTOs",
                "env_lib":   "@nestjs/config",
                "log_lib":   "NestJS Logger (pino transport)",
            }
        elif "laravel" in framework:
            return {
                "dep_file":  "composer.json",
                "install":   "composer install",
                "migrate":   "php artisan migrate",
                "lint":      "phpstan analyse",
                "test":      "php artisan test",
                "server":    "php artisan serve",
                "orm":       "Eloquent ORM",
                "schema":    "Laravel Form Requests",
                "env_lib":   ".env (built-in)",
                "log_lib":   "Laravel Logging (Monolog)",
            }
        elif "rails" in framework or "ruby" in language:
            return {
                "dep_file":  "Gemfile",
                "install":   "bundle install",
                "migrate":   "rails db:migrate",
                "lint":      "rubocop",
                "test":      "rspec",
                "server":    "rails server",
                "orm":       "ActiveRecord",
                "schema":    "ActiveModel Serializers",
                "env_lib":   "dotenv-rails",
                "log_lib":   "Rails Logger (semantic_logger)",
            }
        else:
            install = getattr(p, "install_cmd",  "# install dependencies") or "# install dependencies"
            test    = getattr(p, "test_cmd",     "# run tests")            or "# run tests"
            lint    = getattr(p, "lint_cmd",     "# lint")                 or "# lint"
            return {
                "dep_file":  "dependency file",
                "install":   install,
                "migrate":   "# run database migrations",
                "lint":      lint,
                "test":      test,
                "server":    getattr(p, "validate_cmd", "# start server") or "# start server",
                "orm":       "ORM / query builder",
                "schema":    "validation library",
                "env_lib":   ".env loader",
                "log_lib":   "structured logger",
            }

    def _framework_error_patterns(self, p: ProjectProfile) -> str:
        """
        20 bug patterns across 5 categories, framework-aware.
        FIX v1: only 7 flat patterns, not framework-specific.
        """
        framework = (getattr(p, "framework", "FastAPI") or "FastAPI").lower()
        stack     = self._framework_stack(p)
        orm       = stack["orm"]

        if any(x in framework for x in ["fastapi", "flask", "django"]):
            import_pat = (
                "    □ ImportError / ModuleNotFoundError → check package name and venv active\n"
                "    □ Circular import → restructure: models → schemas → services → routes\n"
                "    □ 'No module named app' → run from project root, check PYTHONPATH\n"
                "    □ Wrong Python version → verify venv uses Python 3.11+\n"
            )
            db_pat = (
                f"    □ DB connection refused → check DATABASE_URL in .env matches {orm}\n"
                "    □ Migration not applied → alembic upgrade head / manage.py migrate\n"
                "    □ Migration conflict → alembic stamp head, regenerate migration\n"
                "    □ N+1 query in list → add .options(selectinload()) / select_related()\n"
            )
        elif any(x in framework for x in ["express", "nestjs", "nest"]):
            import_pat = (
                "    □ 'Cannot find module' → check import path spelling (case-sensitive)\n"
                "    □ 'is not a function' → check named vs default export\n"
                "    □ Peer dependency conflict → align versions in package.json\n"
                "    □ 'SyntaxError: Cannot use import' → check module type in package.json\n"
            )
            db_pat = (
                "    □ DB connection refused → check DATABASE_URL / MONGODB_URI in .env\n"
                "    □ Migration not run → npx prisma migrate dev / typeorm migration:run\n"
                "    □ Prisma schema out of sync → npx prisma generate after schema change\n"
                "    □ N+1 query → use Prisma include or TypeORM eager loading\n"
            )
        elif "laravel" in framework:
            import_pat = (
                "    □ 'Class not found' → run php artisan optimize:clear\n"
                "    □ 'Target class not bound' → check service provider registration\n"
                "    □ Composer autoload issue → composer dump-autoload\n"
            )
            db_pat = (
                "    □ 'SQLSTATE' → check DB credentials in .env\n"
                "    □ Migration order conflict → check foreign key dependency order\n"
                "    □ N+1 query → use Eloquent with() eager loading\n"
            )
        elif "rails" in framework:
            import_pat = (
                "    □ 'NameError: uninitialized constant' → require or autoload missing\n"
                "    □ LoadError → check Gemfile + bundle install\n"
            )
            db_pat = (
                "    □ 'PG::ConnectionBad' → check database.yml credentials\n"
                "    □ Pending migrations → rails db:migrate\n"
                "    □ N+1 query → use .includes() in ActiveRecord\n"
            )
        else:
            import_pat = (
                "    □ Missing dependency → reinstall and verify dependency file\n"
                "    □ Import/require path wrong → check exact module name\n"
            )
            db_pat = (
                "    □ DB connection error → check connection string in .env\n"
                "    □ Migration not run → run migration command\n"
                "    □ N+1 query → use ORM eager loading\n"
            )

        return (
            "  Module / imports:\n"
            f"{import_pat}\n"
            "  Database:\n"
            f"{db_pat}\n"
            "  HTTP / API:\n"
            "    □ 422 Unprocessable → fix request schema / validation model\n"
            "    □ CORS blocked → add frontend origin to CORS allow-list\n"
            "    □ 405 Method Not Allowed → check route method decorator\n"
            "    □ 500 leaks stack trace → catch exception, return 500 with safe message\n"
            "    □ Missing pagination → add limit/offset or cursor to list endpoints\n\n"
            "  Authentication:\n"
            "    □ 401 on valid token → check token expiry and signing secret\n"
            "    □ Protected route accessible without token → check middleware order\n"
            "    □ Password stored as plaintext → use bcrypt/argon2 immediately\n"
            "    □ Refresh token not rotated → implement rotation on every use\n\n"
            "  Configuration:\n"
            "    □ Env var undefined at runtime → read before app starts, fail fast\n"
            "    □ .env not loaded → verify dotenv load is first line of entry point\n"
            "    □ Production secret in .env committed → rotate all secrets now\n"
            "    □ Wrong DB for test env → verify TEST_DATABASE_URL used in tests\n"
        )

    def _framework_test_lib(self, p: ProjectProfile) -> str:
        """Return the correct test library stack for the detected framework."""
        framework = (getattr(p, "framework", "FastAPI") or "FastAPI").lower()
        if "fastapi" in framework:
            return "pytest + httpx.AsyncClient (TestClient) + pytest-asyncio"
        elif "django" in framework:
            return "pytest-django + DRF APITestCase + factory_boy"
        elif "flask" in framework:
            return "pytest + Flask test client + pytest-flask"
        elif "nestjs" in framework or "nest" in framework:
            return "Jest + @nestjs/testing (Test.createTestingModule) + supertest"
        elif "express" in framework:
            return "Jest + supertest + nock (HTTP mocking)"
        elif "laravel" in framework:
            return "PHPUnit + Laravel HTTP tests (actingAs, assertStatus)"
        elif "rails" in framework:
            return "RSpec + FactoryBot + Shoulda Matchers"
        else:
            return "Framework test runner + HTTP client + mock library"

    def _clean_cmd(self, cmd: str) -> str:
        """
        Strip internal prefixes that leak into user-visible output.
        FIX v1: brittle .replace() chains left prefixes in README.
        """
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
        Technical research brief for web backend — 10 sections.
        FIX v1: only 8 sections, no caching/rate-limiting or observability.
        """
        ctx       = self._platform_context(p)
        deps      = self._deps_str(p)
        flags     = self._feature_flags(p)
        stack     = self._framework_stack(p)
        label     = getattr(p, "label",     "Web Backend") or "Web Backend"
        framework = getattr(p, "framework", "FastAPI")     or "FastAPI"
        language  = getattr(p, "language",  "Python")      or "Python"
        database  = getattr(p, "database",  "PostgreSQL")  or "PostgreSQL"
        has_auth  = getattr(p, "has_auth",  False)

        db_note = (
            f"  Database: {database} — include ORM/driver exact versions.\n"
            f"  ORM recommendation: {stack['orm']}\n"
            "  Connection pool config, max connections, timeout values.\n"
        ) if database else (
            "  No database detected — recommend SQLite for dev, PostgreSQL for prod.\n"
            "  Include SQLAlchemy + alembic or equivalent ORM/migration tool.\n"
        )

        auth_note = (
            "SECTION 4 — AUTHENTICATION\n"
            "  JWT library recommendation with exact version.\n"
            "  Access token expiry (recommend 15m), refresh token expiry (7d).\n"
            "  Refresh token rotation and revocation strategy.\n"
            "  Password hashing: bcrypt/argon2 library + work factor.\n"
            "  OAuth2 provider integration if needed (Google, GitHub).\n\n"
        ) if has_auth else (
            "SECTION 4 — ACCESS CONTROL\n"
            "  API key strategy if no user auth needed.\n"
            "  CORS: which origins, methods, headers to allow.\n\n"
        )

        return (
            "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━\n"
            "BACKEND — TECHNICAL RESEARCH BRIEF\n"
            "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━\n"
            f"{ctx}\n"
            f"REQUEST: {request}\n"
            f"Project type: {label}\n\n"
            "Detected flags:\n"
            f"{flags}\n"
            "Produce a technical research brief covering ALL 10 sections.\n"
            "Real package names and versions from official registries only.\n\n"
            "SECTION 1 — DEPENDENCIES\n"
            f"  Exact versions for {framework} + {language} ecosystem: {deps}\n"
            f"  Format entries for: {stack['dep_file']}\n"
            "  Separate: runtime deps vs dev/test deps.\n"
            "  Include: web framework, ORM, validation, test library, linter.\n\n"
            "SECTION 2 — DATABASE + ORM\n"
            f"{db_note}\n"
            "SECTION 3 — PROJECT STRUCTURE\n"
            f"  Recommended folder layout for {framework}.\n"
            "  Layering: routes/controllers → services → repositories → models.\n"
            "  Configuration separation: dev / test / production.\n\n"
            f"{auth_note}"
            "SECTION 5 — API DESIGN\n"
            "  REST vs GraphQL recommendation — justify for this request.\n"
            "  Versioning strategy: /api/v1/ prefix or header.\n"
            "  Response envelope format: {data, meta, errors}.\n"
            "  Pagination: cursor-based vs offset — justify choice.\n\n"
            "SECTION 6 — SECURITY\n"
            "  SQL injection prevention: ORM + parameterised queries.\n"
            "  CORS: explicit allow-list, not wildcard *.\n"
            "  Rate limiting: library choice + limits per endpoint type.\n"
            "  Input sanitisation: which library, which fields.\n"
            "  Security headers: Helmet.js / secure_headers / Django middleware.\n\n"
            "SECTION 7 — ERROR HANDLING\n"
            "  Global error handler: how structured error responses are returned.\n"
            "  Error response format: {error: {code, message, details}}.\n"
            "  Which errors to log vs which to surface to client.\n"
            "  Validation error format (RFC 7807 Problem Details).\n\n"
            "SECTION 8 — TESTING STRATEGY\n"
            f"  Test library: {self._framework_test_lib(p)}\n"
            "  Unit vs integration vs e2e split recommendation.\n"
            "  Test database strategy: in-memory / testcontainers / fixtures.\n"
            "  API contract testing tool if microservice.\n\n"
            "SECTION 9 — CACHING + RATE LIMITING\n"
            "  Cache layer: Redis / Memcached / in-process — justify.\n"
            "  What to cache: query results, sessions, rate limit counters.\n"
            "  TTL strategy for each cache type.\n"
            "  Rate limiting: token bucket or sliding window — library choice.\n\n"
            "SECTION 10 — OBSERVABILITY\n"
            f"  Logging: {stack['log_lib']} — structured JSON format.\n"
            "  Request ID: generated per request, propagated through all layers.\n"
            "  Metrics: Prometheus exposition format — which metrics to expose.\n"
            "  Tracing: OpenTelemetry + Jaeger/Zipkin if microservice.\n"
            "  Health check endpoints: /healthz (liveness) + /readyz (readiness).\n\n"
            "RULES:\n"
            "  - All 10 sections complete — no placeholder text\n"
            "  - Max 800 words total\n"
            "  - Framework-specific — not generic web advice\n\n"
            "✅ DONE WHEN: All 10 sections complete with real package versions."
        )

    def plan(self, request: str, p: ProjectProfile) -> str:
        """
        Development plan for web backend — 8 sections.
        FIX v1: only 6 sections, no security plan or build pipeline.
        """
        header    = self._project_header(p)
        ctx       = self._platform_context(p)
        checklist = self._checklist_str(p)
        required  = self._required_files_str(p)
        pipeline  = self._build_pipeline(p)
        flags     = self._feature_flags(p)
        stack     = self._framework_stack(p)
        label     = getattr(p, "label",     "Web Backend") or "Web Backend"
        framework = getattr(p, "framework", "FastAPI")     or "FastAPI"
        database  = getattr(p, "database",  "PostgreSQL")  or "PostgreSQL"
        has_auth  = getattr(p, "has_auth",  False)
        contract  = (getattr(p, "api_contract", "") or "")[:1500]
        return (
            f"{header}"
            "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━\n"
            "BACKEND — DEVELOPMENT PLAN\n"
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
            "  Separate: production deps vs dev/test deps.\n"
            "  All versions pinned or range-constrained.\n"
            f"  Include: {framework}, {database} driver/ORM, {stack['schema']},\n"
            f"           test library, linter, {stack['env_lib']}, {stack['log_lib']}.\n\n"
            "SECTION 2 — ENVIRONMENT CONFIG\n"
            "  Write COMPLETE .env.example:\n"
            "  Every variable with: name, purpose, example value.\n"
            "  Required variables:\n"
            "    DATABASE_URL      — full connection string\n"
            "    SECRET_KEY        — random 32+ char string\n"
            "    ALLOWED_ORIGINS   — comma-separated CORS origins\n"
            + ("    JWT_SECRET_KEY    — separate from SECRET_KEY\n"
               "    JWT_ACCESS_EXP    — e.g. 900 (seconds)\n"
               "    JWT_REFRESH_EXP   — e.g. 604800 (seconds)\n"
               if has_auth else "") +
            "\nSECTION 3 — COMPLETE FILE TREE\n"
            "  Every file to create:\n"
            f"        {required}\n\n"
            f"  Standard {framework} layout:\n"
            "    app/main.py (or src/index.ts)  — entry point + server startup\n"
            "    app/config.py                  — env loading, fail-fast validation\n"
            "    app/models/                    — ORM models / database schema\n"
            "    app/schemas/                   — request/response validation models\n"
            "    app/services/                  — business logic layer\n"
            "    app/repositories/              — database query layer\n"
            "    app/routers/ (or routes/)      — API route handlers\n"
            "    app/middleware/                — auth, logging, error handling\n"
            "    app/utils/                     — shared utilities\n"
            "    migrations/                    — database migration files\n"
            "    tests/                         — unit + integration tests\n"
            "    Dockerfile                     — production image\n"
            "    docker-compose.yml             — local dev with DB + cache\n"
            "    README.md                      — project documentation\n\n"
            "SECTION 4 — DATABASE SCHEMA\n"
            f"  Every table/collection for {database}:\n"
            "    Table: users\n"
            "      id          BIGSERIAL PRIMARY KEY\n"
            "      email       VARCHAR(255) UNIQUE NOT NULL\n"
            "      password    VARCHAR(255) NOT NULL  -- bcrypt hash\n"
            "      created_at  TIMESTAMPTZ DEFAULT NOW()\n"
            "    Relationships: list all FK constraints\n"
            "    Indexes: list all non-PK indexes with justification\n"
            f"  Migration file naming: {stack['migrate'].split()[0]}_NNNN_description\n\n"
            "SECTION 5 — API ENDPOINT SPECIFICATION\n"
            "  Every endpoint (no endpoint omitted):\n"
            "    METHOD  /api/v1/path        — description\n"
            "    Request body: {field: type, field: type}\n"
            "    Response:     {field: type, field: type}\n"
            "    Auth required: yes | no\n"
            "    Status codes:  200 | 201 | 400 | 401 | 403 | 404 | 422 | 500\n"
            + (f"\n  API CONTRACT (provided):\n{contract}\n" if contract else "") +
            "\nSECTION 6 — CLASS + FUNCTION SIGNATURES\n"
            "  For EVERY file — all public classes and functions:\n"
            "    File: app/services/user_service.py\n"
            "    class UserService:\n"
            "        async def create_user(self, data: UserCreate) -> UserRead\n"
            "        async def get_by_email(self, email: str) -> User | None\n\n"
            "SECTION 7 — SECURITY PLAN\n"
            "  Secrets: every env var + what it protects.\n"
            "  SQL: list every raw query — confirm all use ORM or params.\n"
            "  Auth: which endpoints require authentication — list routes.\n"
            "  Rate limits: auth endpoints 5/min, public 60/min, admin 20/min.\n"
            "  Input sanitisation: which fields, which library.\n\n"
            "SECTION 8 — BUILD PIPELINE\n"
            f"  {pipeline}\n"
            "  Exact steps:\n"
            f"    1. {stack['install']}\n"
            "    2. cp .env.example .env && fill in values\n"
            f"    3. {stack['migrate']}\n"
            f"    4. {stack['server']}\n"
            f"    5. {stack['test']}\n"
            "QUALITY CHECKLIST:\n"
            f"{checklist}\n\n"
            "RULES:\n"
            "  - All 8 sections complete — no ambiguity\n"
            "  - Every endpoint in SECTION 5 must have signatures in SECTION 6\n"
            "  - All env vars in SECTION 2 must appear in SECTION 7\n\n"
            "✅ DONE WHEN: All 8 sections complete."
        )

    def code(self, request: str, p: ProjectProfile, mode: str = "new") -> str:
        """
        Code generation prompt for web backend — 10 steps.
        FIX v1: only 9 steps, no stagnation guard, no mode-awareness.
        """
        header       = self._project_header(p)
        ctx          = self._platform_context(p)
        checklist    = self._checklist_str(p)
        required     = self._required_files_str(p)
        arch         = self._backend_arch_rules(p)
        pipeline     = self._build_pipeline(p)
        zero         = self._zero_condition(p)
        stack        = self._framework_stack(p)
        label        = getattr(p, "label",     "Web Backend") or "Web Backend"
        framework    = getattr(p, "framework", "FastAPI")     or "FastAPI"
        database     = getattr(p, "database",  "PostgreSQL")  or "PostgreSQL"
        has_auth     = getattr(p, "has_auth",  False)
        install_cmd  = self._clean_cmd(getattr(p, "install_cmd",  stack["install"]))
        validate_cmd = self._clean_cmd(getattr(p, "validate_cmd", stack["server"]))
        mode_note    = (
            "MODE: FIX — do NOT recreate project. Read existing files first, then fix.\n"
            if mode in ("fix", "debug") else
            f"MODE: NEW — build complete {framework} project from scratch.\n"
        )
        return (
            f"{header}"
            f"{mode_note}\n"
            "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━\n"
            "BACKEND — CODE GENERATION\n"
            "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━\n"
            f"{ctx}\n"
            f"REQUEST: {request}\n"
            f"Project type: {label}\n\n"
            f"{arch}\n"
            "EXECUTION STEPS — follow in order, stop on any failure:\n\n"
            "STEP 1 — READ PLAN\n"
            "  Read _planner_output.txt from project dir.\n"
            "  Understand every endpoint, model, and service before writing.\n\n"
            "STEP 2 — WRITE DEPENDENCY + CONFIG FILES\n"
            f"  write_code_to_file → {stack['dep_file']} (ALL deps with exact versions)\n"
            "  write_code_to_file → .env.example (ALL env var templates, no real values)\n"
            "  write_code_to_file → .gitignore (include .env, __pycache__, node_modules)\n"
            "  write_code_to_file → Makefile / Dockerfile / docker-compose.yml\n\n"
            "STEP 3 — INSTALL DEPENDENCIES\n"
            f"  Run: {install_cmd}\n"
            "  Read ALL output — fix conflicts before proceeding.\n\n"
            "STEP 4 — WRITE DATABASE MODELS + MIGRATIONS\n"
            f"  write_code_to_file → app/models/ ({stack['orm']} models for {database})\n"
            "  write_code_to_file → migrations/ (migration files in correct order)\n"
            f"  Run: {stack['migrate']}\n"
            "  Verify: all tables created with correct schema.\n\n"
            "STEP 5 — WRITE ALL SOURCE FILES IN BUILD ORDER\n"
            "  Build order: config → models → schemas → repositories →\n"
            "               services → middleware → routers → main entry\n\n"
            f"  Files to write:\n        {required}\n\n"
            "  For EACH file:\n"
            "    a. Write COMPLETE file — ZERO TODOs, ZERO placeholders\n"
            "    b. Full type hints / TypeScript types on all functions\n"
            "    c. Every error path: correct HTTP status + safe message\n"
            "    d. All config from environment variables — no hardcoded values\n"
            "    e. NEVER expose raw tracebacks in API responses\n\n"
            "STEP 6 — SERVER VALIDATION\n"
            f"  Run: {validate_cmd}\n"
            "  Read EVERY error line — never skip.\n"
            f"  Common {framework} errors:\n"
            "    ImportError / ModuleNotFoundError → check package name + venv\n"
            "    DB connection error              → verify DATABASE_URL in .env\n"
            "    Migration conflict               → reset and regenerate\n"
            "    CORS error                       → add origin to allow-list\n"
            "    422 Unprocessable Entity         → fix request schema\n\n"
            "STEP 7 — LINT + TYPE CHECK\n"
            f"  Run: {stack['lint']}\n"
            "  Fix ALL lint errors and type errors before proceeding.\n\n"
            + ("STEP 8 — AUTH SECURITY CHECK\n"
               "  • Passwords hashed with bcrypt/argon2 — verify NO plaintext storage\n"
               "  • JWT secret from env var — NEVER hardcoded\n"
               "  • Access token expiry <= 15 minutes\n"
               "  • Refresh token rotation on every use\n"
               "  • Protected routes — verify all require valid token\n\n"
               if has_auth else
               "STEP 8 — SECURITY CHECK\n"
               "  • No hardcoded secrets or API keys in any file\n"
               "  • All SQL via ORM or parameterised queries\n"
               "  • CORS allow-list not wildcard *\n"
               "  • Error responses contain no stack traces\n\n") +
            "STEP 9 — STAGNATION GUARD\n"
            "  If same error persists after 2 fix attempts:\n"
            "  → Rewrite the ENTIRE affected module from scratch\n"
            "  → Do NOT patch the same broken code again\n\n"
            "STEP 10 — FINAL VALIDATION\n"
            f"  {pipeline}\n"
            f"  Confirm: {zero}\n\n"
            "QUALITY CHECKLIST — ALL must pass:\n"
            f"{checklist}\n\n"
            "⛔ FORBIDDEN: stubs, TODOs, hardcoded secrets, raw SQL string concat,\n"
            "             exposed stack traces, wildcard CORS, print() for logging\n"
            f"✅ DONE WHEN: {zero} confirmed. NOT before."
        )

    def debug(self, request: str, p: ProjectProfile) -> str:
        """
        Forensic debug prompt for web backend — 8 steps.
        FIX v1: only 7 steps, 7 patterns. Now 8 steps, 20 patterns.
        """
        header       = self._project_header(p)
        ctx          = self._platform_context(p)
        arch         = self._backend_arch_rules(p)
        pipeline     = self._build_pipeline(p)
        zero         = self._zero_condition(p)
        checklist    = self._checklist_str(p)
        stack        = self._framework_stack(p)
        label        = getattr(p, "label",     "Web Backend") or "Web Backend"
        framework    = getattr(p, "framework", "FastAPI")     or "FastAPI"
        patterns     = self._framework_error_patterns(p)
        validate_cmd = self._clean_cmd(getattr(p, "validate_cmd", stack["server"]))
        return (
            f"{header}"
            "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━\n"
            "BACKEND — FORENSIC DEBUG\n"
            "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━\n"
            f"{ctx}\n"
            f"REQUEST: {request}\n"
            f"Project type: {label}\n\n"
            f"{arch}\n"
            "DEBUG PROTOCOL — execute in order:\n\n"
            "STEP 1 — MAP THE PROJECT\n"
            "  scan_project_directory → list all files.\n"
            f"  Read {stack['dep_file']} → verify all deps installed.\n"
            "  Read .env.example → verify all required vars are set in .env.\n"
            "  Verify: correct project folder structure.\n\n"
            "STEP 2 — CAPTURE ALL ERRORS\n"
            f"  Run: {validate_cmd}\n"
            f"  Run: {stack['lint']}\n"
            "  Capture EVERY error, warning, and traceback line.\n"
            "  Group by: file → error type → line number.\n\n"
            "STEP 3 — FOR EACH ERROR:\n"
            "  a. read_code_file → find ROOT CAUSE (not symptom)\n"
            "  b. Check against BACKEND ARCHITECTURE RULES above\n"
            "  c. write_code_to_file → complete fix (full file)\n"
            f"  d. {validate_cmd} → verify this specific error resolved\n"
            "  e. Do NOT introduce new errors while fixing\n\n"
            f"STEP 4 — {framework.upper()} BUG PATTERN CHECKLIST (verify each):\n\n"
            f"{patterns}\n"
            "STEP 5 — DATABASE VERIFICATION\n"
            f"  Run: {stack['migrate']}\n"
            "  Verify: all tables exist with correct schema.\n"
            "  Verify: all foreign key constraints satisfied.\n"
            "  Verify: required indexes present on queried fields.\n\n"
            "STEP 6 — STAGNATION GUARD\n"
            "  If error count unchanged after 2 fix iterations:\n"
            "  → Rewrite the ENTIRE affected module from scratch\n"
            "  → Do NOT patch the same broken code repeatedly\n\n"
            "STEP 7 — FULL BUILD PIPELINE\n"
            f"  {pipeline}\n"
            "STEP 8 — FINAL CONFIRM\n"
            f"  Run: {validate_cmd}\n"
            "  Verify ALL endpoints from the original request are implemented.\n"
            f"  Confirm: {zero}\n\n"
            "QUALITY CHECKLIST:\n"
            f"{checklist}\n\n"
            "⛔ FORBIDDEN: guessing, patching without reading, raw SQL concat\n"
            "⛔ FORBIDDEN: hardcoded secrets, wildcard CORS, print() for logging\n"
            f"✅ DONE WHEN: {zero} confirmed. NOT before."
        )

    def review(self, request: str, p: ProjectProfile) -> str:
        """
        Code review for web backend — 6-criteria rubric.
        FIX v1: flat block with no score structure, auth check was minimal.
        """
        ctx          = self._platform_context(p)
        arch         = self._backend_arch_rules(p)
        checklist    = self._checklist_str(p)
        zero         = self._zero_condition(p)
        stack        = self._framework_stack(p)
        label        = getattr(p, "label",     "Web Backend") or "Web Backend"
        framework    = getattr(p, "framework", "FastAPI")     or "FastAPI"
        has_auth     = getattr(p, "has_auth",  False)
        validate_cmd = self._clean_cmd(getattr(p, "validate_cmd", stack["server"]))
        lint_cmd     = self._clean_cmd(getattr(p, "lint_cmd",     stack["lint"]))
        test_cmd     = self._clean_cmd(getattr(p, "test_cmd",     stack["test"]))

        auth_check = (
            "  Auth (CRITICAL — check all):\n"
            "    □ All protected routes require valid token\n"
            "    □ Expired tokens return 401 with correct message\n"
            "    □ Passwords stored as bcrypt/argon2 hash — NEVER plaintext\n"
            "    □ JWT secret from env var — NEVER hardcoded\n"
            "    □ Refresh token rotation implemented\n"
            "    □ Rate limit on /auth/login and /auth/register\n"
        ) if has_auth else ""

        return (
            "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━\n"
            "BACKEND — CODE REVIEW\n"
            "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━\n"
            f"{ctx}\n"
            f"ORIGINAL REQUEST: {request}\n"
            f"Project type: {label}\n\n"
            f"{arch}\n"
            "REVIEW SCORING RUBRIC (10 points total):\n\n"
            "CRITERION 1 — Feature Completeness (2 pts)\n"
            f"  Every endpoint/feature in: \"{request}\" is implemented.\n"
            "  No stubs, no TODOs, no 501 Not Implemented responses.\n"
            "  Mark each: ✅ present | ❌ missing → fix immediately.\n\n"
            "CRITERION 2 — Code Quality (2 pts)\n"
            f"  Run: {lint_cmd}\n"
            "  Zero lint warnings or type errors.\n"
            "  No dead code or commented-out blocks.\n"
            "  Single responsibility per module/class/function.\n"
            "  All errors handled — no bare except or swallowed errors.\n\n"
            "CRITERION 3 — API Correctness (2 pts)\n"
            "  Every endpoint: correct HTTP method + correct status codes.\n"
            "  All list endpoints have pagination (limit/offset or cursor).\n"
            "  Input validation on every request parameter.\n"
            "  Error responses: consistent {error: {code, message}} format.\n"
            "  No raw stack traces in any API response.\n\n"
            "CRITERION 4 — Security (2 pts)\n"
            "  No hardcoded secrets in source or config files.\n"
            "  All SQL via ORM or parameterised queries — no string concat.\n"
            "  CORS: explicit allow-list — not wildcard *.\n"
            "  Sensitive data (passwords, tokens) never logged.\n"
            f"{auth_check}\n"
            "CRITERION 5 — Database + Performance (1 pt)\n"
            "  No N+1 queries in list endpoints.\n"
            "  Indexes on FK fields and frequently queried columns.\n"
            "  Connection pool configured with limits.\n"
            "  All DB operations: try/except with rollback on failure.\n\n"
            "CRITERION 6 — Test Coverage (1 pt)\n"
            f"  Run: {test_cmd}\n"
            "  All tests pass.\n"
            "  Happy path + validation error + auth error + 404 covered.\n"
            "  Test DB isolated from production DB.\n\n"
            "FOR EVERY ISSUE FOUND:\n"
            "  1. read_code_file → confirm the issue\n"
            "  2. write_code_to_file → fix it\n"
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
        Testing prompt for web backend — 8 steps.
        FIX v1: only 6 steps, no contract tests, no DB isolation, no coverage.
        """
        header    = self._project_header(p)
        ctx       = self._platform_context(p)
        zero      = self._zero_condition(p)
        stack     = self._framework_stack(p)
        test_lib  = self._framework_test_lib(p)
        label     = getattr(p, "label",    "Web Backend") or "Web Backend"
        has_auth  = getattr(p, "has_auth", False)
        test_cmd  = self._clean_cmd(getattr(p, "test_cmd", stack["test"]))

        auth_tests = (
            "  Auth flow tests:\n"
            "    POST /auth/register   valid data    → 201 + user object\n"
            "    POST /auth/login      valid creds   → 200 + access + refresh token\n"
            "    POST /auth/login      wrong password → 401 with error message\n"
            "    POST /auth/login      unknown email  → 401 (no user enumeration)\n"
            "    GET  /protected       no token       → 401\n"
            "    GET  /protected       expired token  → 401\n"
            "    GET  /protected       valid token    → 200\n"
            "    POST /auth/refresh    valid refresh  → 200 + new access token\n"
            "    POST /auth/refresh    used refresh   → 401 (rotation enforced)\n"
        ) if has_auth else ""

        return (
            f"{header}"
            "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━\n"
            "BACKEND — TESTING\n"
            "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━\n"
            f"{ctx}\n"
            f"REQUEST: {request}\n"
            f"Project type: {label}\n"
            f"Testing library: {test_lib}\n\n"
            "TESTING PROTOCOL:\n\n"
            "STEP 1 — SCAN PROJECT\n"
            "  read_multiple_files → read ALL source files.\n"
            "  List every endpoint and service function to test.\n\n"
            "STEP 2 — TEST DATABASE SETUP\n"
            "  Create separate test database (TEST_DATABASE_URL env var).\n"
            "  Use fixtures / factories — NEVER use production database.\n"
            "  Reset database state between each test (transaction rollback or truncate).\n\n"
            "STEP 3 — WRITE UNIT TESTS (tests/unit/)\n"
            "  One test file per service/repository module.\n"
            "  Mock: all external calls (DB, HTTP, cache, queue).\n"
            "  Cover each function: happy path + error path + edge case.\n\n"
            "STEP 4 — WRITE INTEGRATION TESTS (tests/integration/)\n"
            "  One test file per API router/controller.\n"
            "  For EVERY endpoint:\n"
            "    ✅ Happy path   — valid input → correct response + status code\n"
            "    ✅ Validation   — invalid input → 422/400 with error detail\n"
            "    ✅ Not found    — missing resource → 404\n"
            "    ✅ Server error — DB down (mock) → 500 with safe message\n"
            "    ✅ Pagination   — list endpoints return limit/offset correctly\n\n"
            f"{auth_tests}"
            "STEP 5 — WRITE DATABASE TESTS (tests/db/)\n"
            "  CRUD operations for every model:\n"
            "    Create: valid data → persisted\n"
            "    Read:   by PK, by unique field, not found → None\n"
            "    Update: partial update → only changed fields updated\n"
            "    Delete: cascade behaviour verified\n"
            "  Constraint tests: unique violation → correct error raised.\n"
            "  FK constraint: orphan record prevented.\n\n"
            "STEP 6 — WRITE CONTRACT TESTS (if API is consumed by frontend)\n"
            "  Use Pact / Dredd / OpenAPI spec validation.\n"
            "  Every response shape matches the documented schema exactly.\n\n"
            "STEP 7 — RUN ALL TESTS\n"
            f"  Run: {test_cmd}\n"
            "  Fix ALL failures before proceeding.\n\n"
            "STEP 8 — COVERAGE CHECK\n"
            f"  Run: {test_cmd} --cov=app --cov-report=term-missing\n"
            "  Target: >= 80% line coverage on app/ services and routers.\n\n"
            f"✅ DONE WHEN: {test_cmd} — ALL tests pass. NOT before."
        )

    def document(self, request: str, p: ProjectProfile) -> str:
        """
        Documentation for web backend — 13-section README
        + CHANGELOG.md + docs/API.md.
        FIX v1: brittle .replace() chains replaced with _clean_cmd().
        """
        ctx          = self._platform_context(p)
        pipeline     = self._build_pipeline(p)
        flags        = self._feature_flags(p)
        stack        = self._framework_stack(p)
        label        = getattr(p, "label",        "Web Backend") or "Web Backend"
        pkg_name     = getattr(p, "package_name", "myapi")       or "myapi"
        framework    = getattr(p, "framework",    "FastAPI")     or "FastAPI"
        language     = getattr(p, "language",     "Python")      or "Python"
        database     = getattr(p, "database",     "PostgreSQL")  or "PostgreSQL"
        has_auth     = getattr(p, "has_auth",     False)
        install_cmd  = self._clean_cmd(getattr(p, "install_cmd",  stack["install"]))
        validate_cmd = self._clean_cmd(getattr(p, "validate_cmd", stack["server"]))
        test_cmd     = self._clean_cmd(getattr(p, "test_cmd",     stack["test"]))
        migrate_cmd  = stack["migrate"]

        auth_section = (
            "  §12b Authentication Flow\n"
            "        JWT flow: how to obtain access token, use it, refresh it, logout.\n"
            "        Token storage best practice for clients.\n"
            "        How to test auth endpoints with curl.\n"
        ) if has_auth else ""

        return (
            "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━\n"
            "BACKEND — DOCUMENTATION\n"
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
            f"  read_multiple_files → entry point, {stack['dep_file']}, routers/.\n\n"
            f"STEP 3 — WRITE README.md for {pkg_name}\n"
            "  with ALL 13 sections:\n\n"
            f"  §1  Project Overview — what {pkg_name} does, for whom, why\n"
            "  §2  Features — bulleted list matching the original request\n"
            "  §3  Tech Stack\n"
            f"       - Framework: {framework}\n"
            f"       - Language:  {language.capitalize()}\n"
            f"       - Database:  {database}\n"
            f"       - ORM:       {stack['orm']}\n"
            "  §4  Requirements\n"
            f"       - {language} runtime version\n"
            f"       - {database} installed or Docker\n"
            "  §5  Installation\n"
            f"       git clone ... && cd {pkg_name}\n"
            f"       {install_cmd}\n"
            "       cp .env.example .env  # fill in values\n"
            "  §6  Database Setup\n"
            f"       {migrate_cmd}\n"
            "  §7  Running the Server\n"
            f"       Development: {stack['server']}\n"
            f"       Production:  {validate_cmd}\n"
            "  §8  API Documentation\n"
            "       - Swagger UI: http://localhost:8000/docs\n"
            "       - ReDoc:      http://localhost:8000/redoc\n"
            "       - Postman collection: docs/postman_collection.json\n"
            "  §9  Testing\n"
            f"       {test_cmd} --cov=app\n"
            "  §10 Environment Variables\n"
            "       Every variable in .env.example with description + source\n"
            "  §11 Project Structure\n"
            "       Full file tree with one-line description per file\n"
            f"{auth_section}"
            "  §12 Deployment\n"
            "       Docker:   docker-compose up --build\n"
            "       Railway:  railway up\n"
            "       Bare VPS: systemd service config\n"
            "  §13 Troubleshooting — top 5 backend-specific issues + fixes\n"
            "       (include: DB connection, migration conflict, CORS, .env missing)\n\n"
            "STEP 4 — WRITE CHANGELOG.md\n"
            "  Keep a Changelog format.\n"
            "  v1.0.0 — Initial release with all shipped endpoints.\n\n"
            "STEP 5 — WRITE docs/API.md\n"
            "  Full API reference — every endpoint:\n"
            "    Method | Path | Auth | Description\n"
            "    Request body schema (code block)\n"
            "    Response schema (code block)\n"
            "    Status codes and error messages\n"
            "    curl example with real values\n\n"
            "STEP 6 — BUILD PIPELINE REFERENCE\n"
            f"  {pipeline}\n"
            "⛔ FORBIDDEN: TODOs, placeholders, [INSERT X] left blank\n"
            "✅ DONE WHEN: README.md + CHANGELOG.md + docs/API.md saved."
        )

    def security(self, request: str, p: ProjectProfile) -> str:
        """
        Security audit for web backend — NEW in v2.
        Backend-specific: SQL injection, IDOR, JWT, secrets, OWASP Top 10.
        """
        ctx          = self._platform_context(p)
        stack        = self._framework_stack(p)
        label        = getattr(p, "label",     "Web Backend") or "Web Backend"
        framework    = getattr(p, "framework", "FastAPI")     or "FastAPI"
        has_auth     = getattr(p, "has_auth",  False)
        validate_cmd = self._clean_cmd(getattr(p, "validate_cmd", stack["server"]))
        return (
            "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━\n"
            "BACKEND — SECURITY AUDIT\n"
            "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━\n"
            f"{ctx}\n"
            f"REQUEST: {request}\n"
            f"Project type: {label}\n\n"
            "BACKEND SECURITY AUDIT PROTOCOL — OWASP Top 10 aligned:\n\n"
            "STEP 1 — SECRET SCAN (A02 Cryptographic Failures)\n"
            "  Grep all source files for: password, api_key, secret, token, Bearer\n"
            "  Any hardcoded credential → CRITICAL\n"
            "  Verify .env in .gitignore — NOT committed to git\n"
            "  Verify all secrets loaded from environment variables at startup\n\n"
            "STEP 2 — SQL INJECTION (A03 Injection)\n"
            f"  Grep for: raw SQL string formatting, f'SELECT...{{user_input}}'\n"
            "  All queries must use ORM or $1/$2 parameterised queries → CRITICAL\n"
            "  Test: send ' OR '1'='1 in string fields — must return 400 not 200\n\n"
            "STEP 3 — IDOR (A01 Broken Access Control)\n"
            "  For every endpoint that fetches by ID:\n"
            "    Verify ownership: user can only access their own resources\n"
            "    Test: user A's token + user B's resource ID → must return 403\n"
            "  Admin endpoints: verify non-admin token returns 403\n\n"
            + ("STEP 4 — AUTH SECURITY (A07 Identification Failures)\n"
               "  Password storage: grep for hashlib.md5 / SHA1 / SHA256 → CRITICAL\n"
               "  Must use: bcrypt.hashpw() / argon2.hash()\n"
               "  JWT: verify signing algorithm is RS256 or HS256 (not 'none')\n"
               "  JWT secret: >= 32 random chars, from env var only\n"
               "  Token expiry: access <= 15m, refresh <= 7d\n"
               "  User enumeration: login error must be same for wrong email/password\n\n"
               if has_auth else
               "STEP 4 — API KEY SECURITY\n"
               "  API keys: stored as hash in DB — never plaintext\n"
               "  Key rotation mechanism exists\n"
               "  Keys rate-limited and scoped to minimum permissions\n\n") +
            "STEP 5 — INPUT VALIDATION (A03 Injection / A04 Insecure Design)\n"
            "  Every endpoint: input validated before any DB operation\n"
            "  File uploads: extension whitelist, size limit, content-type check\n"
            "  Path parameters: validated as correct type, not used raw in queries\n\n"
            "STEP 6 — CORS + HEADERS (A05 Security Misconfiguration)\n"
            "  CORS origins: explicit allow-list — grep for '*' → HIGH\n"
            f"  Security headers configured: X-Frame-Options, X-Content-Type-Options,\n"
            "                               Strict-Transport-Security, CSP\n"
            "  Error responses: no stack traces, no internal paths\n\n"
            "STEP 7 — DEPENDENCY AUDIT (A06 Vulnerable Components)\n"
            f"  Run: {stack['lint'].split('&&')[0].strip()} (if includes security checks)\n"
            "  Python: pip-audit --requirement requirements.txt\n"
            "  Node:   npm audit --audit-level=high\n"
            "  PHP:    composer audit\n"
            "  Fix all CRITICAL and HIGH CVEs.\n\n"
            "SCORING:\n"
            "  CRITICAL (-3): SQL injection, hardcoded secrets, IDOR, plaintext passwords,\n"
            "                 JWT 'none' algorithm, .env committed to git\n"
            "  HIGH (-2): wildcard CORS, user enumeration, no rate limiting on auth,\n"
            "             missing input validation, raw stack traces in responses\n"
            "  MEDIUM (-1): missing security headers, debug mode in production,\n"
            "               verbose error messages, no request logging\n\n"
            "FOR EVERY ISSUE: fix it with write_code_to_file.\n\n"
            f"Run: {validate_cmd} → confirm server starts cleanly after fixes.\n\n"
            "✅ DONE WHEN: Security score >= 8/10. Zero CRITICAL issues."
        )

    def marketing(self, request: str, p: ProjectProfile) -> str:
        """
        Marketing content for web backend / API — NEW in v2.
        Targets: GitHub, RapidAPI, Hacker News, Product Hunt, X.
        """
        ctx      = self._platform_context(p)
        flags    = self._feature_flags(p)
        stack    = self._framework_stack(p)
        label    = getattr(p, "label",        "Web Backend") or "Web Backend"
        pkg_name = getattr(p, "package_name", "myapi")       or "myapi"
        framework = getattr(p, "framework",   "FastAPI")     or "FastAPI"
        database  = getattr(p, "database",    "PostgreSQL")  or "PostgreSQL"
        audience  = getattr(p, "target_audience", "developers") or "developers"
        return (
            "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━\n"
            "BACKEND — MARKETING CONTENT\n"
            "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━\n"
            f"{ctx}\n"
            f"REQUEST: {request}\n"
            f"Project type: {label} | Audience: {audience}\n\n"
            "Detected flags:\n"
            f"{flags}\n"
            "Generate a complete developer-targeted API launch content pack.\n\n"
            "PLATFORM 1 — GitHub README Hero\n"
            "  One-line description (< 15 words)\n"
            "  3-line value proposition\n"
            f"  Badges: Python/Node version, {framework}, {database}, license, tests, Docker\n"
            f"  Quick start one-liner: {stack['install']} && {stack['server']}\n\n"
            "PLATFORM 2 — RapidAPI / API Marketplace Listing\n"
            "  API name + tagline (< 60 chars)\n"
            "  Description (500 chars): what the API does, who it's for, key endpoints\n"
            "  Use case examples (3 bullet points)\n"
            "  Pricing tier suggestion (Free / Freemium / Paid)\n\n"
            "PLATFORM 3 — Hacker News Show HN Post\n"
            "  Title (60 chars max, no buzzwords)\n"
            "  Body: problem → API solution → tech stack → benchmark → GitHub link\n\n"
            "PLATFORM 4 — Product Hunt Launch\n"
            "  Tagline (< 60 chars)\n"
            "  Description (260 chars)\n"
            "  5 feature bullets\n"
            "  Maker's first comment (technical credibility)\n\n"
            "PLATFORM 5 — X (Twitter) Developer Thread\n"
            "  Thread (7 tweets): problem → API solution → key endpoints →\n"
            "                     performance → deploy → open source → CTA\n"
            "  3 standalone viral-optimised posts\n"
            "  2 A/B hook variants\n\n"
            "CONTENT RULES:\n"
            f"  - Real project name ({pkg_name}) throughout — no placeholders\n"
            f"  - Real tech stack ({framework} + {database}) and real endpoint examples\n"
            "  - curl examples with real endpoint paths on every platform\n"
            "  - Response time / throughput benchmark if available\n"
            "  - Benefit-first language — not feature-first\n"
            "  - Docker one-liner deploy on every piece\n\n"
            "✅ DONE WHEN: All 5 platforms complete. Zero placeholders."
        )
