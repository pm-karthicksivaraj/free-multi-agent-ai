# ============================================================
# templates/go.py — Go Templates v2 "TURBO"
# Covers: Go CLI tools, REST APIs (Gin/Echo/Fiber), gRPC,
#         microservices, background workers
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
# 5.  _go_arch_rules() added — central Go code quality rules
#     injected into code(), debug(), review()
#     FIX: v1 had ad-hoc inline rules, inconsistent across methods
# 6.  _platform_context() + _build_pipeline() injected into all methods
#     FIX: v1 used only p.framework/p.database — lost full context
# 7.  _feature_flags() added — Go-specific flag summary block
#     (framework, database, auth, grpc, worker, cache)
# 8.  research() rebuilt — 9 sections (was 6), adds:
#     §7 Concurrency patterns for this stack
#     §8 Observability (metrics, tracing, logging)
#     §9 Deployment (Docker, binary, k8s)
# 9.  plan() rebuilt — 7 sections (was 5), adds:
#     §6 Security plan (secrets, SQL injection, TLS)
#     §7 Build pipeline (go mod → go build → go vet → test)
#     Standard Go layout block now framework-aware (Gin/Echo/gRPC)
# 10. code() rebuilt — 10 steps (was 8), adds:
#     Stagnation guard (step 9), mode-awareness (new vs fix)
#     _go_arch_rules() injected, go vet + go test -race steps
# 11. debug() rebuilt — 8 steps (was 6), adds:
#     Stagnation guard, 20 Go bug patterns across 5 categories
#     (compiler, runtime, concurrency, HTTP, DB)
# 12. review() rebuilt — 6-criteria rubric (was 4 categories)
#     mirrors base.py review() structure for consistency
# 13. test() rebuilt — 7 steps (was 4), adds:
#     Benchmark tests, race detector, coverage target,
#     integration tests with testcontainers
# 14. document() added — NEW 12-section README + CHANGELOG
#     FIX: v1 had no document() method at all
# 15. security() added — NEW Go security audit method
#     Covers: SQL injection, SSRF, JWT, race conditions, TLS
# 16. marketing() added — NEW Go project marketing content
# 17. _clean_cmd() added — strips execute_python_code: prefix
#     FIX: v1 had no _clean_cmd(), raw prefixes leaked into output
# ============================================================
from __future__ import annotations

import os
import sys

# ── Project root on sys.path ──────────────────────────────────
# This file: templates/go.py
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
        label:           str   = "Go Project"
        framework:       str   = "Gin"
        language:        str   = "Go"
        package_name:    str   = "myapp"
        platform:        str   = "Linux / macOS / Windows"
        target_audience: str   = "developers"
        output_dir:      str   = ""
        checklist:       list  = []
        required_files:  list  = []
        dependencies:    list  = []
        api_contract:    str   = ""
        database:        str   = "PostgreSQL"
        has_auth:        bool  = False
        has_grpc:        bool  = False
        has_worker:      bool  = False
        has_cache:       bool  = False
        has_docker:      bool  = False
        install_cmd:     str   = "go mod tidy"
        validate_cmd:    str   = "go build ./..."
        zero_condition:  str   = "go build ./... exits 0 with zero errors"
        test_cmd:        str   = "go test ./..."
        lint_cmd:        str   = "golangci-lint run"


# ══════════════════════════════════════════════════════════════
# GO TEMPLATES
# ══════════════════════════════════════════════════════════════

class GoTemplates(BaseTemplates):
    """
    Prompt templates for Go projects:
    CLI tools, REST APIs (Gin/Echo/Fiber), gRPC, microservices.

    Inherits shared helpers from BaseTemplates:
      _project_header(), _checklist_str(), _required_files_str()
      _deps_str(), _platform_context(), _build_pipeline()
      _zero_condition()

    Adds Go-specific helpers:
      _go_arch_rules()    — central Go code quality rules
      _feature_flags()    — Go-specific detected flag summary
      _clean_cmd()        — strips execute_python_code: prefix
      _go_std_layout()    — framework-aware standard project layout
    """

    # ══════════════════════════════════════════════════════════
    # GO-SPECIFIC HELPERS
    # ══════════════════════════════════════════════════════════

    def _go_arch_rules(self, p: ProjectProfile) -> str:
        """
        Central Go architecture rules — injected into code(), debug(), review().
        Framework-aware: Gin / Echo / Fiber / gRPC / stdlib.
        """
        framework = (getattr(p, "framework", "Gin") or "Gin").lower()
        database  = getattr(p, "database", "") or ""

        if "gin" in framework:
            router_note = (
                "ROUTER     : gin.New() not gin.Default() in production\n"
                "             Use gin.Recovery() and gin.Logger() middleware explicitly\n"
                "             All routes defined in internal/handler/ — not in main.go\n"
            )
        elif "echo" in framework:
            router_note = (
                "ROUTER     : echo.New() with middleware.Logger() + middleware.Recover()\n"
                "             All routes defined in internal/handler/ — not in main.go\n"
            )
        elif "fiber" in framework:
            router_note = (
                "ROUTER     : fiber.New() with fiber.Config{ErrorHandler: ...}\n"
                "             All routes defined in internal/handler/ — not in main.go\n"
            )
        elif "grpc" in framework:
            router_note = (
                "gRPC       : Use google.golang.org/grpc server with interceptors\n"
                "             Unary + stream interceptors for logging + auth\n"
                "             All service impls in internal/service/ — not in main.go\n"
            )
        else:
            router_note = (
                "ROUTER     : net/http ServeMux — route registration in internal/handler/\n"
                "             Not in main.go — main.go only wires components\n"
            )

        if database:
            db_note = (
                f"DATABASE   : {database} — ALWAYS use parameterised queries ($1, ?)\n"
                "             NEVER string-concatenate SQL — SQL injection risk\n"
                "             Use pgx (PostgreSQL) or sqlx with named params\n"
                "             Connection pool: SetMaxOpenConns + SetMaxIdleConns\n"
            )
        else:
            db_note = ""

        return (
            "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━\n"
            f"GO ARCHITECTURE RULES — MANDATORY\n"
            "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━\n"
            "ERRORS     : ALWAYS handle errors — NEVER ignore with _\n"
            "             Return (value, error) from all fallible functions\n"
            "             Wrap errors: fmt.Errorf('context: %w', err)\n"
            "             NEVER panic() in library or handler code\n\n"
            "CONTEXT    : context.Context as FIRST parameter on all functions\n"
            "             Always defer cancel() immediately after context.WithCancel\n"
            "             Pass context through all layers: handler → service → repo\n\n"
            "INTERFACES : Define interfaces in the consuming package, not the provider\n"
            "             Use interface injection for testability\n"
            "             Accept interfaces, return concrete types\n\n"
            "CONCURRENCY: NEVER share memory without synchronisation\n"
            "             Prefer channels for ownership transfer\n"
            "             Use sync.Mutex for shared state\n"
            "             All goroutines must have a clear exit path\n"
            "             Use errgroup for coordinated goroutine lifecycle\n\n"
            f"{router_note}"
            f"{db_note}"
            "CONFIG     : ALL config from environment variables via os.Getenv()\n"
            "             Use godotenv or viper — NEVER hardcode values\n"
            "             Fail fast at startup if required env vars missing\n\n"
            "LOGGING    : Use slog (Go 1.21+) or zap — NEVER fmt.Println in production\n"
            "             Structured logging: key-value pairs only\n"
            "             Request ID propagated through context\n\n"
            "SECURITY   : No secrets in source — os.Getenv() only\n"
            "             HTTP clients: always set Timeout field\n"
            "             TLS: InsecureSkipVerify NEVER true in production\n"
            "             CORS: explicit allow-list — not wildcard *\n\n"
            "NAMING     : Exported names must have doc comments\n"
            "             Package names: single word, lowercase, no underscores\n"
            "             Error variables: var ErrXxx = errors.New('...')\n"
            "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━\n"
        )

    def _feature_flags(self, p: ProjectProfile) -> str:
        """Return detected Go feature flag summary block."""
        framework  = getattr(p, "framework",  "Gin")        or "Gin"
        database   = getattr(p, "database",   "none")       or "none"
        has_auth   = getattr(p, "has_auth",   False)
        has_grpc   = getattr(p, "has_grpc",   False)
        has_worker = getattr(p, "has_worker", False)
        has_cache  = getattr(p, "has_cache",  False)
        has_docker = getattr(p, "has_docker", False)
        return (
            f"  HTTP framework : {framework}\n"
            f"  Database       : {database}\n"
            f"  Authentication : {'Yes — JWT/session middleware' if has_auth else 'No'}\n"
            f"  gRPC           : {'Yes — proto + server impl' if has_grpc else 'No'}\n"
            f"  Background work: {'Yes — worker/queue' if has_worker else 'No'}\n"
            f"  Cache          : {'Yes — Redis/in-memory' if has_cache else 'No'}\n"
            f"  Docker         : {'Yes — Dockerfile + compose' if has_docker else 'No'}\n"
        )

    def _go_std_layout(self, p: ProjectProfile) -> str:
        """
        Framework-aware standard Go project layout.
        Injected into plan() and code().
        """
        framework = (getattr(p, "framework", "Gin") or "Gin").lower()
        pkg_name  = getattr(p, "package_name", "myapp") or "myapp"
        has_grpc  = getattr(p, "has_grpc",  False)
        has_docker = getattr(p, "has_docker", False)

        proto_block = (
            "    api/proto/          — .proto service definitions\n"
            "    api/proto/gen/      — generated gRPC Go code (buf generate)\n"
        ) if has_grpc else ""

        docker_block = (
            "    Dockerfile          — multi-stage: builder + distroless final\n"
            "    docker-compose.yml  — local dev with DB + cache\n"
        ) if has_docker else ""

        http_block = (
            f"    internal/handler/   — {framework.title()} route handlers\n"
            "    internal/middleware/ — auth, logging, rate-limit middleware\n"
        ) if "grpc" not in framework else (
            "    internal/server/    — gRPC server implementation\n"
            "    internal/interceptor/ — gRPC interceptors\n"
        )

        return (
            f"    cmd/{pkg_name}/main.go   — entry point: wire deps, start server\n"
            f"{http_block}"
            "    internal/service/   — business logic (no framework imports)\n"
            "    internal/repository/— DB queries (interfaces + implementations)\n"
            "    internal/model/     — domain structs + validation\n"
            "    internal/config/    — env loading + config struct\n"
            "    internal/errors/    — sentinel errors + error types\n"
            "    pkg/logger/         — slog / zap setup\n"
            "    pkg/middleware/     — reusable middleware (if shared)\n"
            f"{proto_block}"
            f"{docker_block}"
            "    go.mod              — module + dependency versions\n"
            "    go.sum              — dependency checksums\n"
            "    .env.example        — env var template\n"
            "    Makefile            — build, test, lint targets\n"
            "    README.md           — project documentation\n"
        )

    def _clean_cmd(self, cmd: str) -> str:
        """
        Strip internal prefixes that leak into user-visible output.
        FIX v1: no _clean_cmd() — raw prefixes appeared in docs.
        """
        prefixes = [
            "execute_python_code: ",
            "execute_python_code:",
            "run_pytest_tests",
        ]
        for prefix in prefixes:
            cmd = cmd.replace(prefix, "").strip()
        return cmd.strip()

    # ══════════════════════════════════════════════════════════
    # TEMPLATE METHODS
    # ══════════════════════════════════════════════════════════

    def research(self, request: str, p: ProjectProfile) -> str:
        """
        Technical research brief for Go projects — 9 sections.
        FIX v1: only 6 sections, no concurrency / observability / deployment.
        """
        ctx      = self._platform_context(p)
        deps     = self._deps_str(p)
        flags    = self._feature_flags(p)
        label    = getattr(p, "label",     "Go Project") or "Go Project"
        fw       = getattr(p, "framework", "Gin")        or "Gin"
        database = getattr(p, "database",  "none")       or "none"
        return (
            "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━\n"
            "GO — TECHNICAL RESEARCH BRIEF\n"
            "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━\n"
            f"{ctx}\n"
            f"REQUEST: {request}\n"
            f"Project type: {label}\n\n"
            "Detected flags:\n"
            f"{flags}\n"
            "Produce a technical research brief covering ALL 9 sections.\n"
            "Real Go module paths and version tags only — no approximate versions.\n\n"
            "SECTION 1 — MODULE DEPENDENCIES\n"
            f"  Exact go.mod versions for: {deps}\n"
            "  Format: github.com/author/package v1.2.3\n"
            f"  Framework: {fw} | Database driver: {database}\n"
            "  Separate: direct deps vs dev/test deps.\n\n"
            "SECTION 2 — ARCHITECTURE\n"
            "  Recommended layout: Clean / Hexagonal / Standard Library.\n"
            "  Justify with reference to the specific request.\n"
            "  Layering: handler → service → repository → model.\n"
            "  Interface placement: consumer package, not provider.\n\n"
            "SECTION 3 — PROJECT STRUCTURE\n"
            "  Full cmd/ + internal/ + pkg/ tree with purpose of each dir.\n"
            "  Entry point location and wire-up pattern.\n\n"
            "SECTION 4 — go.mod SETUP\n"
            "  Module path convention for this project type.\n"
            "  go mod tidy vs go mod vendor decision.\n"
            "  go.sum: commit to VCS — yes or no and why.\n\n"
            "SECTION 5 — ERROR HANDLING STRATEGY\n"
            "  Sentinel errors vs custom error types vs %w wrapping.\n"
            "  HTTP error response format (RFC 7807 / custom).\n"
            "  Panic recovery: where and how.\n\n"
            "SECTION 6 — SECURITY\n"
            "  Secret management: os.Getenv / Vault / AWS SSM.\n"
            "  SQL: parameterised queries — no string concatenation.\n"
            "  JWT: library choice, signing algorithm, expiry.\n"
            "  TLS: minimum version, certificate pinning if needed.\n"
            "  Rate limiting: middleware choice + limits.\n\n"
            "SECTION 7 — CONCURRENCY PATTERNS\n"
            "  Which patterns apply: worker pool / fan-out / pipeline.\n"
            "  errgroup usage for coordinated goroutine lifecycle.\n"
            "  Context propagation + cancellation strategy.\n"
            "  Race condition prevention plan.\n\n"
            "SECTION 8 — OBSERVABILITY\n"
            "  Logging: slog (Go 1.21+) or zap — structured key-value.\n"
            "  Metrics: Prometheus exposition format.\n"
            "  Tracing: OpenTelemetry + Jaeger / Zipkin.\n"
            "  Health check endpoints: /healthz + /readyz.\n\n"
            "SECTION 9 — DEPLOYMENT\n"
            "  Binary: go build -ldflags '-s -w' → minimal binary.\n"
            "  Docker: multi-stage builder + distroless final image.\n"
            "  Kubernetes: resource limits, liveness/readiness probes.\n"
            "  CI/CD: GitHub Actions pipeline recommendation.\n\n"
            "RULES:\n"
            "  - All 9 sections complete — no placeholder text\n"
            "  - Max 700 words total\n"
            "  - Real module paths — no approximations\n\n"
            "✅ DONE WHEN: All 9 sections complete with real module versions."
        )

    def plan(self, request: str, p: ProjectProfile) -> str:
        """
        Development plan for Go projects — 7 sections.
        FIX v1: only 5 sections, no security plan or build pipeline.
        """
        header    = self._project_header(p)
        ctx       = self._platform_context(p)
        required  = self._required_files_str(p)
        checklist = self._checklist_str(p)
        pipeline  = self._build_pipeline(p)
        flags     = self._feature_flags(p)
        layout    = self._go_std_layout(p)
        label     = getattr(p, "label",        "Go Project") or "Go Project"
        pkg_name  = getattr(p, "package_name", "myapp")      or "myapp"
        contract  = (getattr(p, "api_contract", "") or "")[:1000]
        return (
            f"{header}"
            "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━\n"
            "GO — DEVELOPMENT PLAN\n"
            "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━\n"
            f"{ctx}\n"
            f"REQUEST: {request}\n"
            f"Project type: {label}\n\n"
            "Detected flags:\n"
            f"{flags}\n"
            "Produce a COMPLETE development plan covering ALL 7 sections:\n\n"
            "SECTION 1 — GO.MOD\n"
            "  Write COMPLETE go.mod content:\n"
            f"    module github.com/<org>/{pkg_name}\n"
            "    go 1.21\n"
            "    require (\n"
            "        // ALL direct dependencies with exact version tags\n"
            "    )\n"
            "  List every dependency + justify inclusion.\n\n"
            "SECTION 2 — FILE TREE\n"
            "  Every file to create:\n"
            f"        {required}\n\n"
            "  Standard Go layout for this project:\n"
            f"{layout}\n"
            "SECTION 3 — INTERFACE + FUNCTION SIGNATURES\n"
            "  Per package: every exported struct, interface, and function:\n"
            "    Package: internal/repository\n"
            "    type UserRepository interface {\n"
            "        Create(ctx context.Context, u *model.User) error\n"
            "        FindByID(ctx context.Context, id int64) (*model.User, error)\n"
            "    }\n"
            + (f"\n  API CONTRACT:\n{contract}\n" if contract else "") +
            "\nSECTION 4 — BUILD ORDER\n"
            "  1. go.mod + go.sum (go mod tidy)\n"
            "  2. internal/config/ — env loading, fail-fast validation\n"
            "  3. internal/model/  — domain structs + sentinel errors\n"
            "  4. internal/repository/ — DB interface + pgx/sqlx impl\n"
            "  5. internal/service/    — business logic + interface\n"
            "  6. internal/handler/    — HTTP/gRPC handlers\n"
            "  7. cmd/app/main.go      — wire all layers, start server\n"
            "  8. Makefile             — build, test, lint, docker targets\n"
            "  9. Tests per layer\n\n"
            "SECTION 5 — QUALITY CHECKLIST\n"
            f"{checklist}\n\n"
            "SECTION 6 — SECURITY PLAN\n"
            "  Secrets: list every env var + what it protects.\n"
            "  SQL: all queries use $1/$2 placeholders — list each query.\n"
            "  Auth: which endpoints require JWT — list routes.\n"
            "  TLS: server cert loading, minimum version TLS 1.2.\n"
            "  Rate limiting: middleware + limits per endpoint.\n\n"
            "SECTION 7 — BUILD PIPELINE\n"
            f"  {pipeline}\n"
            "  Makefile targets:\n"
            "    make build  → go build -ldflags '-s -w' -o bin/app ./cmd/app\n"
            "    make test   → go test -race -cover ./...\n"
            "    make lint   → golangci-lint run\n"
            "    make docker → docker build -t app:latest .\n"
            "RULES:\n"
            "  - All 7 sections complete — no ambiguity\n"
            "  - Every file in SECTION 2 must have signatures in SECTION 3\n"
            "  - go.mod must list ALL direct dependencies\n\n"
            "✅ DONE WHEN: All 7 sections complete."
        )

    def code(self, request: str, p: ProjectProfile, mode: str = "new") -> str:
        """
        Code generation prompt for Go projects — 10 steps.
        FIX v1: only 8 steps, no stagnation guard, no mode-awareness.
        """
        header       = self._project_header(p)
        ctx          = self._platform_context(p)
        checklist    = self._checklist_str(p)
        required     = self._required_files_str(p)
        arch         = self._go_arch_rules(p)
        pipeline     = self._build_pipeline(p)
        zero         = self._zero_condition(p)
        layout       = self._go_std_layout(p)
        label        = getattr(p, "label",        "Go Project") or "Go Project"
        install_cmd  = self._clean_cmd(getattr(p, "install_cmd",  "go mod tidy"))
        validate_cmd = self._clean_cmd(getattr(p, "validate_cmd", "go build ./..."))
        mode_note    = (
            "MODE: FIX — do NOT recreate project. Read existing files first, then fix.\n"
            if mode in ("fix", "debug") else
            "MODE: NEW — build complete Go project from scratch.\n"
        )
        return (
            f"{header}"
            f"{mode_note}\n"
            "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━\n"
            "GO — CODE GENERATION\n"
            "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━\n"
            f"{ctx}\n"
            f"REQUEST: {request}\n"
            f"Project type: {label}\n\n"
            f"{arch}\n"
            "EXECUTION STEPS — follow in order, stop on any failure:\n\n"
            "STEP 1 — READ PLAN\n"
            "  Read _planner_output.txt from project dir.\n"
            "  Understand every package, interface, and function before writing.\n\n"
            "STEP 2 — WRITE go.mod + go.sum\n"
            "  write_code_to_file → go.mod (ALL deps with exact version tags)\n"
            "  write_code_to_file → .env.example (ALL env var templates)\n"
            "  write_code_to_file → Makefile (build / test / lint / docker targets)\n\n"
            "STEP 3 — INSTALL DEPENDENCIES\n"
            f"  Run: {install_cmd}\n"
            "  Read ALL output — fix missing modules before proceeding.\n\n"
            "STEP 4 — WRITE ALL SOURCE FILES IN BUILD ORDER\n"
            f"  Files to write:\n{layout}\n"
            f"  Additional project files:\n        {required}\n\n"
            "  For EACH file:\n"
            "    a. Write COMPLETE file — ZERO TODOs, ZERO panics, ZERO _ errors\n"
            "    b. context.Context as first param on ALL functions\n"
            "    c. Wrap errors: fmt.Errorf('context: %w', err)\n"
            "    d. Exported symbols must have doc comments\n"
            "    e. Interfaces defined in consuming package\n\n"
            "STEP 5 — BUILD VERIFICATION\n"
            f"  Run: {validate_cmd}\n"
            "  Fix EVERY compiler error before proceeding.\n"
            "  Common Go compiler errors:\n"
            "    undefined: X          → missing import or wrong package name\n"
            "    cannot use X as Y     → type mismatch, check interface impl\n"
            "    declared but not used → remove or use the variable\n"
            "    imported and not used → remove the import\n"
            "    nil pointer deref     → add nil check before use\n\n"
            "STEP 6 — STATIC ANALYSIS\n"
            "  Run: go vet ./...\n"
            "  Fix ALL go vet warnings before proceeding.\n"
            "  Common vet warnings:\n"
            "    printf format mismatch → fix format verb\n"
            "    mutex copied by value  → pass mutex by pointer\n"
            "    unreachable code       → remove dead code\n\n"
            "STEP 7 — RACE DETECTOR\n"
            "  Run: go test -race ./...\n"
            "  Fix ALL data races before proceeding.\n"
            "  Races: protect shared state with sync.Mutex or channels.\n\n"
            "STEP 8 — SECURITY CHECK\n"
            "  • No secrets hardcoded — os.Getenv() only\n"
            "  • SQL: all queries use $1/$2 — no string concat\n"
            "  • HTTP clients: Timeout field always set\n"
            "  • TLS: InsecureSkipVerify never true\n"
            "  • Goroutines: every goroutine has a clear exit path\n\n"
            "STEP 9 — STAGNATION GUARD\n"
            "  If same error persists after 2 fix attempts:\n"
            "  → Rewrite the ENTIRE affected package from scratch\n"
            "  → Do NOT patch the same broken code again\n\n"
            "STEP 10 — FINAL VALIDATION\n"
            f"  {pipeline}\n"
            f"  Confirm: {zero}\n\n"
            "QUALITY CHECKLIST — ALL must pass:\n"
            f"{checklist}\n\n"
            "⛔ FORBIDDEN: panic(), ignored errors (_), stubs, TODOs,\n"
            "             hardcoded secrets, InsecureSkipVerify: true\n"
            f"✅ DONE WHEN: {zero} confirmed. NOT before."
        )

    def debug(self, request: str, p: ProjectProfile) -> str:
        """
        Forensic debug prompt for Go projects — 8 steps.
        FIX v1: only 6 steps, 5 patterns. Now 8 steps, 20 patterns.
        """
        header       = self._project_header(p)
        ctx          = self._platform_context(p)
        arch         = self._go_arch_rules(p)
        pipeline     = self._build_pipeline(p)
        zero         = self._zero_condition(p)
        checklist    = self._checklist_str(p)
        label        = getattr(p, "label", "Go Project") or "Go Project"
        validate_cmd = self._clean_cmd(getattr(p, "validate_cmd", "go build ./..."))
        return (
            f"{header}"
            "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━\n"
            "GO — FORENSIC DEBUG\n"
            "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━\n"
            f"{ctx}\n"
            f"REQUEST: {request}\n"
            f"Project type: {label}\n\n"
            f"{arch}\n"
            "DEBUG PROTOCOL — execute in order:\n\n"
            "STEP 1 — MAP THE PROJECT\n"
            "  scan_project_directory → list all files.\n"
            "  Read go.mod → verify all deps present and version-consistent.\n"
            "  Verify: cmd/ + internal/ + pkg/ structure correct.\n\n"
            "STEP 2 — CAPTURE ALL ERRORS\n"
            f"  Run: {validate_cmd}\n"
            "  Run: go vet ./...\n"
            "  Capture EVERY error, warning, and traceback line.\n"
            "  Group by: package → error type → line number.\n\n"
            "STEP 3 — FOR EACH ERROR:\n"
            "  a. read_code_file → find ROOT CAUSE (not symptom)\n"
            "  b. Check against GO ARCHITECTURE RULES above\n"
            "  c. write_code_to_file → complete fix (full file)\n"
            f"  d. {validate_cmd} → verify this specific error resolved\n"
            "  e. Do NOT introduce new errors while fixing\n\n"
            "STEP 4 — GO BUG PATTERN CHECKLIST (verify each):\n\n"
            "  Compiler errors:\n"
            "    □ undefined: X → missing import or wrong package name\n"
            "    □ cannot use X as type Y → interface not fully implemented\n"
            "    □ declared and not used → remove variable or use blank _\n"
            "    □ imported and not used → remove the import line\n"
            "    □ too many return values → check function signature\n\n"
            "  Runtime / logic:\n"
            "    □ nil pointer dereference → add nil check before every deref\n"
            "    □ index out of range → check slice length before index\n"
            "    □ interface conversion panic → use comma-ok: v, ok := x.(T)\n"
            "    □ map write to nil map → initialise with make(map[K]V)\n"
            "    □ closed channel receive → guard with select + ok pattern\n\n"
            "  Concurrency:\n"
            "    □ Data race → protect with sync.Mutex or channel ownership\n"
            "    □ Context leak → always defer cancel() immediately after creation\n"
            "    □ Goroutine leak → verify every goroutine has an exit path\n"
            "    □ Deadlock → check mutex lock order + channel direction\n"
            "    □ WaitGroup misuse → wg.Add() before goroutine, not inside\n\n"
            "  HTTP / networking:\n"
            "    □ Missing http.Client Timeout → causes indefinite hang\n"
            "    □ Response body not closed → add defer resp.Body.Close()\n"
            "    □ TLS InsecureSkipVerify → NEVER true in production\n"
            "    □ CORS wildcard * → replace with explicit allow-list\n\n"
            "  Database:\n"
            "    □ SQL string concat → replace with $1/$2 placeholders\n"
            "    □ Rows not closed → add defer rows.Close()\n"
            "    □ No connection pool limits → SetMaxOpenConns + SetMaxIdleConns\n"
            "    □ Transaction not rolled back on error → defer tx.Rollback()\n\n"
            "STEP 5 — STAGNATION GUARD\n"
            "  If error count unchanged after 2 fix iterations:\n"
            "  → Rewrite the ENTIRE affected package from scratch\n"
            "  → Do NOT patch the same broken code repeatedly\n\n"
            "STEP 6 — RACE DETECTOR\n"
            "  Run: go test -race ./...\n"
            "  Fix ALL data races before proceeding.\n\n"
            "STEP 7 — FULL BUILD PIPELINE\n"
            f"  {pipeline}\n"
            "STEP 8 — FINAL CONFIRM\n"
            f"  Run: {validate_cmd}\n"
            f"  Confirm: {zero}\n\n"
            "QUALITY CHECKLIST:\n"
            f"{checklist}\n\n"
            "⛔ FORBIDDEN: guessing, patching without reading, ignored errors\n"
            "⛔ FORBIDDEN: panic(), InsecureSkipVerify: true, string-concat SQL\n"
            f"✅ DONE WHEN: {zero} confirmed. NOT before."
        )

    def review(self, request: str, p: ProjectProfile) -> str:
        """
        Code review for Go projects — 6-criteria rubric.
        FIX v1: 4 flat categories, no scoring rubric structure.
        """
        ctx          = self._platform_context(p)
        arch         = self._go_arch_rules(p)
        checklist    = self._checklist_str(p)
        zero         = self._zero_condition(p)
        label        = getattr(p, "label", "Go Project") or "Go Project"
        validate_cmd = self._clean_cmd(getattr(p, "validate_cmd", "go build ./..."))
        lint_cmd     = self._clean_cmd(getattr(p, "lint_cmd",     "golangci-lint run"))
        return (
            "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━\n"
            "GO — CODE REVIEW\n"
            "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━\n"
            f"{ctx}\n"
            f"ORIGINAL REQUEST: {request}\n"
            f"Project type: {label}\n\n"
            f"{arch}\n"
            "REVIEW SCORING RUBRIC (10 points total):\n\n"
            "CRITERION 1 — Feature Completeness (2 pts)\n"
            f"  Every feature in: \"{request}\" is implemented.\n"
            "  No stubs, no TODOs, no placeholder handlers.\n"
            "  Mark each: ✅ present | ❌ missing → fix immediately.\n\n"
            "CRITERION 2 — Go Idiom Compliance (2 pts)\n"
            "  NEVER ignored errors (_).\n"
            "  NEVER panic() in handler or library code.\n"
            "  context.Context first param on all functions.\n"
            "  Errors wrapped with fmt.Errorf('context: %w', err).\n"
            "  Interfaces in consuming package, not provider.\n"
            "  Exported symbols have doc comments.\n\n"
            "CRITERION 3 — Code Quality (2 pts)\n"
            f"  Run: {lint_cmd}\n"
            "  Zero lint warnings.\n"
            "  No global mutable state.\n"
            "  No dead code or commented-out blocks.\n"
            "  Consistent error variable naming: ErrXxx.\n\n"
            "CRITERION 4 — Concurrency Safety (2 pts)\n"
            "  Run: go test -race ./...\n"
            "  Zero data races.\n"
            "  All goroutines have clear exit paths.\n"
            "  All context.WithCancel: defer cancel() immediate.\n"
            "  Connection pool limits configured.\n\n"
            "CRITERION 5 — Security (1 pt)\n"
            "  No secrets hardcoded in source.\n"
            "  All SQL queries use $1/$2 placeholders.\n"
            "  All HTTP clients have Timeout set.\n"
            "  TLS: InsecureSkipVerify never true.\n"
            "  CORS: explicit allow-list, not *.\n\n"
            "CRITERION 6 — Performance (1 pt)\n"
            "  No unnecessary allocations in hot paths.\n"
            "  Connection pool: SetMaxOpenConns + SetMaxIdleConns.\n"
            "  Large responses streamed, not buffered in RAM.\n"
            "  Goroutines bounded — no unbounded fan-out.\n\n"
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
        Testing prompt for Go projects — 7 steps.
        FIX v1: only 4 steps, no benchmarks, no integration tests.
        """
        header    = self._project_header(p)
        ctx       = self._platform_context(p)
        zero      = self._zero_condition(p)
        label     = getattr(p, "label", "Go Project") or "Go Project"
        test_cmd  = self._clean_cmd(getattr(p, "test_cmd", "go test ./..."))
        return (
            f"{header}"
            "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━\n"
            "GO — TESTING\n"
            "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━\n"
            f"{ctx}\n"
            f"REQUEST: {request}\n"
            f"Project type: {label}\n\n"
            "TESTING PROTOCOL:\n\n"
            "STEP 1 — SCAN PROJECT\n"
            "  scan_project_directory → identify every package.\n"
            "  Identify: every exported function and interface.\n\n"
            "STEP 2 — WRITE UNIT TESTS\n"
            "  Place _test.go files alongside source:\n"
            "    internal/service/service_test.go  — business logic\n"
            "    internal/handler/handler_test.go  — HTTP handlers\n"
            "    internal/repository/repo_test.go  — DB layer (mocked)\n\n"
            "  Rules:\n"
            "    - Use testify/assert for assertions\n"
            "    - Table-driven tests for multiple input cases:\n"
            "        tests := []struct{ name, input, want string }{ ... }\n"
            "        for _, tt := range tests { t.Run(tt.name, func(t *testing.T) { ... }) }\n"
            "    - Mock interfaces with testify/mock or gomock\n"
            "    - Use httptest.NewRecorder for handler tests\n"
            "    - Never connect to real DB in unit tests\n\n"
            "STEP 3 — WRITE INTEGRATION TESTS\n"
            "  Use testcontainers-go for real DB + cache instances.\n"
            "  Place in: internal/integration/ with build tag: //go:build integration\n"
            "  Run with: go test -tags=integration ./...\n"
            "  Test: full handler → service → repository → DB flow.\n\n"
            "STEP 4 — WRITE BENCHMARK TESTS\n"
            "  For hot-path functions: BenchmarkXxx(b *testing.B).\n"
            "  Run: go test -bench=. -benchmem ./...\n"
            "  Identify: allocations per op, ns/op.\n\n"
            "STEP 5 — RACE DETECTOR\n"
            "  Run: go test -race ./...\n"
            "  Fix ALL data races before proceeding.\n\n"
            "STEP 6 — RUN ALL TESTS\n"
            f"  Run: {test_cmd} -v -race\n"
            "  Fix ALL failures before proceeding.\n\n"
            "STEP 7 — COVERAGE\n"
            "  Run: go test -cover ./...\n"
            "  Run: go test -coverprofile=coverage.out ./... && go tool cover -func=coverage.out\n"
            "  Target: >= 75% line coverage on internal/ packages.\n\n"
            f"✅ DONE WHEN: {test_cmd} -race — ALL tests pass. NOT before."
        )

    def document(self, request: str, p: ProjectProfile) -> str:
        """
        Documentation for Go projects — 12-section README
        + CHANGELOG.md + docs/API.md.
        FIX v1: document() method was entirely missing.
        """
        ctx         = self._platform_context(p)
        pipeline    = self._build_pipeline(p)
        flags       = self._feature_flags(p)
        label       = getattr(p, "label",        "Go Project") or "Go Project"
        pkg_name    = getattr(p, "package_name", "myapp")      or "myapp"
        fw          = getattr(p, "framework",    "Gin")        or "Gin"
        install_cmd = self._clean_cmd(getattr(p, "install_cmd", "go mod tidy"))
        test_cmd    = self._clean_cmd(getattr(p, "test_cmd",    "go test ./..."))
        return (
            "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━\n"
            "GO — DOCUMENTATION\n"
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
            f"  read_multiple_files → cmd/*/main.go, go.mod, internal/handler/.\n\n"
            f"STEP 3 — WRITE README.md for {pkg_name}\n"
            "  with ALL 12 sections:\n\n"
            f"  §1  Project Overview — what {pkg_name} does, for whom, why\n"
            "  §2  Features — bulleted list matching the original request\n"
            "  §3  Requirements\n"
            "       - Go 1.21+\n"
            f"       - {fw} framework\n"
            "       - PostgreSQL / other DB if applicable\n"
            "       - Docker (optional)\n"
            "  §4  Installation\n"
            f"       git clone ... && cd {pkg_name}\n"
            f"       {install_cmd}\n"
            "       cp .env.example .env  # configure env vars\n"
            "  §5  Configuration\n"
            "       Every environment variable with description + example\n"
            "  §6  Running Locally\n"
            "       go run ./cmd/app/\n"
            "       make run\n"
            "       docker-compose up (if applicable)\n"
            "  §7  API Reference\n"
            "       (markdown table: method | path | auth | description)\n"
            "  §8  Examples — 3 real curl/grpcurl examples with responses\n"
            "  §9  Project Structure — cmd/ + internal/ + pkg/ tree with descriptions\n"
            "  §10 Testing\n"
            f"       {test_cmd} -race -cover ./...\n"
            "       go test -tags=integration ./...\n"
            "  §11 Building for Production\n"
            "       make build → bin/app binary\n"
            "       docker build -t app:latest .\n"
            "  §12 Troubleshooting — top 5 Go-specific issues + fix commands\n"
            "       (include: go mod tidy, race conditions, missing env vars)\n\n"
            "STEP 4 — WRITE CHANGELOG.md\n"
            "  Keep a Changelog format.\n"
            "  v1.0.0 — Initial release with all shipped features.\n\n"
            "STEP 5 — WRITE docs/API.md\n"
            "  Full API reference: every endpoint or RPC method.\n"
            "  Request/response schemas with examples.\n"
            "  Authentication: Bearer token / API key usage.\n"
            "  Error codes and messages.\n\n"
            "STEP 6 — BUILD PIPELINE REFERENCE\n"
            f"  {pipeline}\n"
            "⛔ FORBIDDEN: TODOs, placeholders, [INSERT X] left blank\n"
            "✅ DONE WHEN: README.md + CHANGELOG.md + docs/API.md saved."
        )

    def security(self, request: str, p: ProjectProfile) -> str:
        """
        Security audit for Go projects — NEW in v2.
        Go-specific: SQL injection, SSRF, JWT, race conditions, TLS.
        """
        ctx          = self._platform_context(p)
        label        = getattr(p, "label", "Go Project") or "Go Project"
        validate_cmd = self._clean_cmd(getattr(p, "validate_cmd", "go build ./..."))
        return (
            "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━\n"
            "GO — SECURITY AUDIT\n"
            "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━\n"
            f"{ctx}\n"
            f"REQUEST: {request}\n"
            f"Project type: {label}\n\n"
            "GO SECURITY AUDIT PROTOCOL:\n\n"
            "STEP 1 — SECRET SCAN\n"
            "  Grep all .go files for: password, apiKey, secret, token, Bearer\n"
            "  Any hardcoded credential string → CRITICAL\n"
            "  All secrets must be read from os.Getenv() only\n\n"
            "STEP 2 — SQL INJECTION\n"
            "  Grep for: fmt.Sprintf + SQL, string concat + 'WHERE' → CRITICAL\n"
            "  All queries must use $1/$2/? placeholders\n"
            "  Verify: pgx.Query($1) not pgx.Query(\"...\" + userInput)\n\n"
            "STEP 3 — SSRF (Server-Side Request Forgery)\n"
            "  Grep for: http.Get(userInput), http.NewRequest with user URL → HIGH\n"
            "  All outbound URLs must be validated against an allow-list\n"
            "  Block private IP ranges: 127.x, 10.x, 172.16.x, 192.168.x\n\n"
            "STEP 4 — TLS CONFIGURATION\n"
            "  Grep for: InsecureSkipVerify: true → CRITICAL\n"
            "  Minimum TLS version: tls.VersionTLS12\n"
            "  Verify: all production HTTP clients use HTTPS URLs\n\n"
            "STEP 5 — RACE CONDITIONS\n"
            "  Run: go test -race ./...\n"
            "  All data races are CRITICAL security + stability issues\n"
            "  Fix with: sync.Mutex, sync.RWMutex, or channel ownership\n\n"
            "STEP 6 — DEPENDENCY AUDIT\n"
            "  Run: govulncheck ./...\n"
            "  Fix all CRITICAL and HIGH CVEs in go.mod dependencies.\n"
            "  Run: go mod tidy after updating versions.\n\n"
            "STEP 7 — INPUT VALIDATION\n"
            "  All HTTP handler inputs validated before processing.\n"
            "  File paths: cleaned with filepath.Clean, no traversal.\n"
            "  Integer overflow: validate int ranges from external input.\n\n"
            "SCORING:\n"
            "  CRITICAL (-3): hardcoded secrets, SQL concat, InsecureSkipVerify, SSRF\n"
            "  HIGH (-2): data race, missing input validation, HTTP not HTTPS\n"
            "  MEDIUM (-1): missing timeout, verbose errors to clients\n\n"
            "FOR EVERY ISSUE: fix it with write_code_to_file.\n\n"
            f"Run: {validate_cmd} && go vet ./... → confirm build passes after fixes.\n\n"
            "✅ DONE WHEN: Security score >= 8/10. Zero CRITICAL issues."
        )

    def marketing(self, request: str, p: ProjectProfile) -> str:
        """
        Marketing content for Go projects — NEW in v2.
        Developer-targeted: GitHub, Hacker News, Product Hunt, X, YouTube.
        """
        ctx      = self._platform_context(p)
        label    = getattr(p, "label",        "Go Project") or "Go Project"
        pkg_name = getattr(p, "package_name", "myapp")      or "myapp"
        fw       = getattr(p, "framework",    "Gin")        or "Gin"
        audience = getattr(p, "target_audience", "developers") or "developers"
        return (
            "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━\n"
            "GO — MARKETING CONTENT\n"
            "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━\n"
            f"{ctx}\n"
            f"REQUEST: {request}\n"
            f"Project type: {label} | Audience: {audience}\n\n"
            "Generate a complete developer-targeted launch content pack.\n\n"
            "PLATFORM 1 — GitHub README Hero\n"
            "  One-line description (< 15 words)\n"
            "  3-line value proposition block\n"
            "  Badges: Go version, license, tests, coverage, Go report card\n"
            f"  Quick install: go install github.com/<org>/{pkg_name}@latest\n\n"
            "PLATFORM 2 — Hacker News Launch Post\n"
            "  Title (60 chars max, no buzzwords)\n"
            "  Body: problem → solution → how it works → install → benchmark\n"
            "  'Show HN:' framing\n\n"
            "PLATFORM 3 — Product Hunt\n"
            "  Tagline (< 60 chars)\n"
            "  Description (260 chars)\n"
            "  5 feature bullets\n"
            "  Maker's first comment (technical credibility)\n\n"
            "PLATFORM 4 — X (Twitter) Developer Thread\n"
            "  Thread (6 tweets): problem → architecture → benchmarks → install → demo → CTA\n"
            "  3 standalone viral-optimised posts for Go community\n"
            "  2 A/B hook variants\n\n"
            "PLATFORM 5 — YouTube Demo Script\n"
            "  3 title options (SEO optimised for Go developers)\n"
            "  Script: Hook (15s) → Problem (30s) → Install (30s) →\n"
            "          Code walkthrough (90s) → Benchmark (30s) → CTA (15s)\n"
            "  Description + tags\n\n"
            "CONTENT RULES:\n"
            f"  - Real project name ({pkg_name}) throughout — no placeholders\n"
            f"  - Real framework ({fw}) and real benchmark numbers\n"
            "  - Go community tone: simple, fast, explicit\n"
            "  - Show actual binary size and startup time if relevant\n"
            "  - go install one-liner on every platform\n\n"
            "✅ DONE WHEN: All 5 platforms complete. Zero placeholders."
        )
