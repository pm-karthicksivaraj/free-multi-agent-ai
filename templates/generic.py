# ============================================================
# templates/generic.py — Fallback for Unknown Project Types v2 "TURBO"
# Changes from v1:
# 1.  sys.path fixed — PROJECT ROOT (2 levels up), not implicit
#     FIX: v1 had no sys.path setup — cross-module imports failed
# 2.  All imports guarded with ImportError fallbacks
#     FIX: v1 hard imports crashed if modules unavailable
# 3.  Class was 'pass' — zero value added over BaseTemplates
#     FIX: v2 adds meaningful overrides for unknown project types
# 4.  All methods typed -> str
#     FIX: v1 inherited untyped base stubs with no return annotations
# 5.  _generic_arch_rules() added — language-agnostic best practices
#     injected into code(), debug(), review()
# 6.  _platform_context() + _build_pipeline() injected into all methods
#     FIX: v1 pass class lost all context injection from base
# 7.  research() overridden — 8 sections, framework-agnostic
#     FIX: v1 base research() assumed known stack — fails for unknown types
# 8.  plan() overridden — 7 sections, generic structure + checklist
# 9.  code() overridden — 10 steps, stagnation guard, mode-awareness
# 10. debug() overridden — 8 steps, language-agnostic bug patterns
# 11. review() overridden — 6-criteria rubric, framework-agnostic
# 12. test() overridden — 7 steps, generic test strategy
# 13. document() overridden — 12 sections, language-agnostic README
# 14. security() added — NEW generic security audit method
# 15. marketing() added — NEW generic project marketing method
# 16. _detect_language_hints() added — infers language from p.framework
#     so generic prompts are as specific as possible given limited info
# ============================================================
from __future__ import annotations

import os
import sys

# ── Project root on sys.path ──────────────────────────────────
# This file: templates/generic.py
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
        label:           str  = "Unknown Project"
        framework:       str  = "Unknown"
        language:        str  = "Unknown"
        package_name:    str  = "project"
        platform:        str  = "Linux / macOS / Windows"
        target_audience: str  = "developers"
        output_dir:      str  = ""
        checklist:       list = []
        required_files:  list = []
        dependencies:    list = []
        api_contract:    str  = ""
        install_cmd:     str  = "# install dependencies"
        validate_cmd:    str  = "# validate project"
        zero_condition:  str  = "project runs without errors"
        test_cmd:        str  = "# run tests"
        lint_cmd:        str  = "# lint project"


# ══════════════════════════════════════════════════════════════
# GENERIC TEMPLATES — Fallback for Unknown Project Types
# ══════════════════════════════════════════════════════════════

class GenericTemplates(BaseTemplates):
    """
    Fallback templates for project types without a specific template.

    Design philosophy:
      - Be maximally useful despite not knowing the exact stack.
      - Infer as much context as possible from ProjectProfile fields.
      - Apply universal software engineering best practices.
      - All 9 template methods produce complete, actionable prompts.
      - Consistent structure with specialised templates (CLI, DS, Flutter).

    Inherits all shared helpers from BaseTemplates:
      _project_header(), _checklist_str(), _required_files_str()
      _deps_str(), _platform_context(), _build_pipeline()
      _zero_condition(), _flutter_arch_rules()

    Adds generic-specific helpers:
      _generic_arch_rules()     — language-agnostic best practices
      _detect_language_hints()  — infers language context from profile
      _clean_cmd()              — strips internal prefix from commands
    """

    # ══════════════════════════════════════════════════════════
    # GENERIC HELPERS
    # ══════════════════════════════════════════════════════════

    def _detect_language_hints(self, p: ProjectProfile) -> dict[str, str]:
        """
        Infer language-specific hints from p.framework / p.language.
        Returns a dict of hint strings injected into prompts.
        FIX: v1 pass class had zero context — generic prompts were blind.
        """
        language  = (getattr(p, "language",  "") or "").lower()
        framework = (getattr(p, "framework", "") or "").lower()

        # Package manager
        if any(x in language or x in framework for x in ["python", "django", "flask", "fastapi"]):
            pkg_mgr   = "pip install -r requirements.txt"
            lint_tool = "ruff check . && mypy ."
            test_tool = "pytest tests/ -v"
            env_file  = ".env (python-dotenv)"
            lang_name = "Python"
        elif any(x in language or x in framework for x in ["node", "javascript", "typescript", "next", "react", "express", "vue"]):
            pkg_mgr   = "npm install"
            lint_tool = "eslint . && tsc --noEmit"
            test_tool = "npm test"
            env_file  = ".env (dotenv)"
            lang_name = "JavaScript / TypeScript"
        elif any(x in language or x in framework for x in ["dart", "flutter"]):
            pkg_mgr   = "flutter pub get"
            lint_tool = "flutter analyze"
            test_tool = "flutter test"
            env_file  = ".env (flutter_dotenv)"
            lang_name = "Dart / Flutter"
        elif any(x in language or x in framework for x in ["go", "golang"]):
            pkg_mgr   = "go mod tidy"
            lint_tool = "golangci-lint run"
            test_tool = "go test ./..."
            env_file  = ".env (godotenv)"
            lang_name = "Go"
        elif any(x in language or x in framework for x in ["rust"]):
            pkg_mgr   = "cargo build"
            lint_tool = "cargo clippy"
            test_tool = "cargo test"
            env_file  = ".env (dotenv)"
            lang_name = "Rust"
        elif any(x in language or x in framework for x in ["java", "spring", "kotlin"]):
            pkg_mgr   = "mvn install  # or: gradle build"
            lint_tool = "mvn checkstyle:check"
            test_tool = "mvn test"
            env_file  = "application.properties"
            lang_name = "Java / Kotlin"
        elif any(x in language or x in framework for x in ["php", "laravel", "symfony"]):
            pkg_mgr   = "composer install"
            lint_tool = "phpstan analyse"
            test_tool = "php artisan test"
            env_file  = ".env"
            lang_name = "PHP"
        elif any(x in language or x in framework for x in ["ruby", "rails"]):
            pkg_mgr   = "bundle install"
            lint_tool = "rubocop"
            test_tool = "rspec"
            env_file  = ".env"
            lang_name = "Ruby"
        else:
            pkg_mgr   = getattr(p, "install_cmd",  "# install dependencies") or "# install dependencies"
            lint_tool = getattr(p, "lint_cmd",     "# lint project")         or "# lint project"
            test_tool = getattr(p, "test_cmd",     "# run tests")            or "# run tests"
            env_file  = ".env"
            lang_name = getattr(p, "language", "Unknown") or "Unknown"

        return {
            "lang_name": lang_name,
            "pkg_mgr":   pkg_mgr,
            "lint_tool": lint_tool,
            "test_tool": test_tool,
            "env_file":  env_file,
        }

    def _generic_arch_rules(self, p: ProjectProfile) -> str:
        """
        Language-agnostic architecture rules.
        Injected into code(), debug(), review().
        Falls back gracefully when language is unknown.
        """
        hints = self._detect_language_hints(p)
        return (
            "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━\n"
            f"ARCHITECTURE RULES — MANDATORY ({hints['lang_name']})\n"
            "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━\n"
            "CONFIG     : ALL configurable values in config file or env vars\n"
            "             ZERO magic numbers, hardcoded paths, or credentials\n"
            f"             Secrets in: {hints['env_file']} — loaded at startup\n\n"
            "STRUCTURE  : Separate concerns — entry point / logic / data / tests\n"
            "             One responsibility per module/class/function\n"
            "             No circular imports or dependencies\n\n"
            "ERROR HANDLING:\n"
            "             Every error path: user-friendly message + correct exit\n"
            "             NEVER expose raw tracebacks to end users\n"
            "             Graceful degradation over hard crash\n\n"
            "LOGGING    : Structured logging (not bare print/console.log)\n"
            "             Levels: DEBUG / INFO / WARNING / ERROR\n"
            "             Log file with rotation — not stdout only\n\n"
            "SECURITY   : No eval(), exec(), or shell injection\n"
            "             All user input sanitised before use\n"
            "             HTTPS only for all external calls\n"
            "             Secrets NEVER in source control\n\n"
            f"INSTALL    : {hints['pkg_mgr']}\n"
            f"LINT       : {hints['lint_tool']}\n"
            f"TEST       : {hints['test_tool']}\n"
            "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━\n"
        )

    def _clean_cmd(self, cmd: str) -> str:
        """
        Strip internal prefixes that leak into user-visible output.
        FIX: base class had no clean_cmd — raw prefixes appeared in docs.
        """
        prefixes = [
            "execute_python_code: ",
            "execute_python_code:",
            "run_pytest_tests",
        ]
        for prefix in prefixes:
            cmd = cmd.replace(prefix, "").strip()
        if cmd == "run_pytest_tests":
            cmd = "# run tests"
        return cmd.strip()

    # ══════════════════════════════════════════════════════════
    # TEMPLATE METHODS — override base stubs with full prompts
    # ══════════════════════════════════════════════════════════

    def research(self, request: str, p: ProjectProfile) -> str:
        """
        Technical research brief for unknown project types — 8 sections.
        FIX v1: base research() assumed known stack — blind for unknowns.
        """
        ctx   = self._platform_context(p)
        hints = self._detect_language_hints(p)
        deps  = self._deps_str(p)
        label = getattr(p, "label",     "Unknown Project") or "Unknown Project"
        fw    = getattr(p, "framework", "Unknown")         or "Unknown"
        return (
            "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━\n"
            "PROJECT — TECHNICAL RESEARCH BRIEF\n"
            "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━\n"
            f"{ctx}\n"
            f"REQUEST: {request}\n"
            f"Project type: {label} | Framework: {fw}\n"
            f"Language detected: {hints['lang_name']}\n\n"
            "⚠️  NOTE: Project type is not fully classified.\n"
            "   Apply universal best practices + infer specifics from request.\n\n"
            "Produce a technical research brief covering ALL 8 sections:\n\n"
            "SECTION 1 — TECHNOLOGY STACK\n"
            f"  Confirm the best language + framework for: {request}\n"
            "  List exact package/dependency versions.\n"
            f"  Install command: {hints['pkg_mgr']}\n"
            f"  Known deps: {deps}\n\n"
            "SECTION 2 — ARCHITECTURE RECOMMENDATION\n"
            "  Which pattern best fits this project: MVC / hexagonal / microservice / monolith.\n"
            "  Justify with reference to the specific request.\n"
            "  Folder structure: one line per file/directory.\n\n"
            "SECTION 3 — EXTERNAL INTEGRATIONS\n"
            "  APIs, databases, queues, or third-party services needed.\n"
            "  Authentication strategy if required.\n"
            "  Credentials management plan.\n\n"
            "SECTION 4 — ERROR HANDLING STRATEGY\n"
            "  Failure modes specific to this project type.\n"
            "  Map each failure to: message + exit code + recovery action.\n\n"
            "SECTION 5 — TESTING STRATEGY\n"
            f"  Test framework: {hints['test_tool']}\n"
            "  Unit vs integration vs e2e split recommendation.\n"
            "  Mocking strategy for external dependencies.\n\n"
            "SECTION 6 — SECURITY CONSIDERATIONS\n"
            "  Top 3 security risks for this project type.\n"
            "  Secret management plan.\n"
            "  Input validation requirements.\n\n"
            "SECTION 7 — PERFORMANCE CONSIDERATIONS\n"
            "  Expected load / data volume.\n"
            "  Caching strategy if needed.\n"
            "  Concurrency model recommendation.\n\n"
            "SECTION 8 — DEPLOYMENT + DISTRIBUTION\n"
            "  Target runtime: local / Docker / cloud / edge.\n"
            "  CI/CD pipeline recommendation.\n"
            "  Monitoring + logging strategy in production.\n\n"
            "RULES:\n"
            "  - All 8 sections complete — no placeholder text\n"
            "  - Max 600 words total\n"
            "  - If stack is ambiguous, state assumption + justify\n\n"
            "✅ DONE WHEN: All 8 sections complete with real package versions."
        )

    def plan(self, request: str, p: ProjectProfile) -> str:
        """
        Development plan for unknown project types — 7 sections.
        FIX v1: pass class offered no planning guidance at all.
        """
        header    = self._project_header(p)
        ctx       = self._platform_context(p)
        checklist = self._checklist_str(p)
        required  = self._required_files_str(p)
        pipeline  = self._build_pipeline(p)
        hints     = self._detect_language_hints(p)
        label     = getattr(p, "label",     "Unknown Project") or "Unknown Project"
        contract  = (getattr(p, "api_contract", "") or "")[:1000]
        return (
            f"{header}"
            "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━\n"
            "PROJECT — DEVELOPMENT PLAN\n"
            "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━\n"
            f"{ctx}\n"
            f"REQUEST: {request}\n"
            f"Project type: {label}\n"
            f"Language: {hints['lang_name']}\n\n"
            "⚠️  Generic template active — apply best practices for the detected stack.\n\n"
            "Produce a COMPLETE development plan covering ALL 7 sections:\n\n"
            "SECTION 1 — DEPENDENCY FILE\n"
            f"  Write the COMPLETE dependency file content.\n"
            f"  Install with: {hints['pkg_mgr']}\n"
            "  Separate: runtime deps vs dev/test deps.\n"
            "  All versions pinned or range-constrained.\n\n"
            "SECTION 2 — ENVIRONMENT CONFIG\n"
            f"  Write complete {hints['env_file']} template.\n"
            "  Every env var with: name, purpose, example value.\n"
            "  Mark which are REQUIRED vs OPTIONAL.\n\n"
            "SECTION 3 — COMPLETE FILE TREE\n"
            "  Every file to create:\n"
            f"        {required}\n\n"
            "  Minimum structure:\n"
            "    main / index / app — entry point\n"
            "    src/ or lib/       — core logic modules\n"
            "    tests/             — test files\n"
            "    config/            — configuration files\n"
            "    README.md          — project documentation\n\n"
            "SECTION 4 — FUNCTION / CLASS SIGNATURES\n"
            "  For EVERY file — all public functions and classes:\n"
            "    File: src/service.py\n"
            "    class UserService:  # purpose\n"
            "      def create(self, data: dict) -> User:  # purpose\n"
            + (f"\n  API CONTRACT:\n{contract}\n" if contract else "") +
            "\nSECTION 5 — ERROR HANDLING MATRIX\n"
            "  Map every failure mode to: message + exit/status code + recovery.\n"
            "    Not found      → 'Resource not found: {id}'\n"
            "    Auth failure   → 'Authentication failed'\n"
            "    Network error  → retry N times then fail with message\n"
            "    Invalid input  → show validation error + how to fix\n\n"
            "SECTION 6 — SECURITY PLAN\n"
            "  Secrets: list every env var + what it protects.\n"
            "  Input validation: which fields, which rules.\n"
            "  Auth: which endpoints/functions require authentication.\n\n"
            "SECTION 7 — BUILD AND RUN ORDER\n"
            f"  {pipeline}\n"
            "QUALITY CHECKLIST:\n"
            f"{checklist}\n\n"
            "RULES:\n"
            "  - All 7 sections complete — no ambiguity\n"
            "  - Every file in SECTION 3 must have signatures in SECTION 4\n"
            "  - No placeholders — real names and types only\n\n"
            "✅ DONE WHEN: All 7 sections complete."
        )

    def code(self, request: str, p: ProjectProfile, mode: str = "new") -> str:
        """
        Code generation prompt for unknown project types — 10 steps.
        FIX v1: pass class had no code generation prompt at all.
        """
        header       = self._project_header(p)
        ctx          = self._platform_context(p)
        checklist    = self._checklist_str(p)
        required     = self._required_files_str(p)
        arch         = self._generic_arch_rules(p)
        pipeline     = self._build_pipeline(p)
        zero         = self._zero_condition(p)
        hints        = self._detect_language_hints(p)
        label        = getattr(p, "label", "Unknown Project") or "Unknown Project"
        install_cmd  = self._clean_cmd(getattr(p, "install_cmd",  hints["pkg_mgr"]))
        validate_cmd = self._clean_cmd(getattr(p, "validate_cmd", "# validate"))
        mode_note    = (
            "MODE: FIX — do NOT recreate project. Read existing files first, then fix.\n"
            if mode in ("fix", "debug") else
            "MODE: NEW — build complete project from scratch.\n"
        )
        return (
            f"{header}"
            f"{mode_note}\n"
            "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━\n"
            "PROJECT — CODE GENERATION\n"
            "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━\n"
            f"{ctx}\n"
            f"REQUEST: {request}\n"
            f"Project type: {label}\n"
            f"Language: {hints['lang_name']}\n\n"
            f"{arch}\n"
            "EXECUTION STEPS — follow in order, stop on any failure:\n\n"
            "STEP 1 — READ PLAN\n"
            "  Read _planner_output.txt from project dir.\n"
            "  Understand every module, class, and function before writing.\n\n"
            "STEP 2 — WRITE DEPENDENCY + CONFIG FILES\n"
            "  write_code_to_file → dependency file (requirements.txt / package.json / go.mod)\n"
            f"  write_code_to_file → {hints['env_file']} template\n"
            "  write_code_to_file → config file (if any)\n\n"
            "STEP 3 — INSTALL DEPENDENCIES\n"
            f"  Run: {install_cmd}\n"
            "  Read ALL output — fix conflicts before proceeding.\n\n"
            "STEP 4 — WRITE ALL SOURCE FILES IN BUILD ORDER\n"
            f"  Files to write:\n        {required}\n\n"
            "  Build order: config/utils → data/models → services →\n"
            "               business logic → entry point → tests\n\n"
            "  For EACH file:\n"
            "    a. Write COMPLETE file — ZERO TODOs, ZERO placeholders\n"
            "    b. Full type annotations on every public function\n"
            "    c. Every error path: friendly message + correct exit code\n"
            "    d. All config from env/file — no magic numbers\n\n"
            "STEP 5 — VALIDATE SYNTAX + IMPORTS\n"
            f"  Run: {hints['lint_tool']}\n"
            "  Fix ALL lint errors before proceeding.\n\n"
            "STEP 6 — RUN PROJECT\n"
            f"  Run: {validate_cmd}\n"
            "  Read EVERY error line — never skip.\n\n"
            "STEP 7 — FIX ALL ERRORS\n"
            "  For each error:\n"
            "    a. Read the exact failing file\n"
            "    b. Find ROOT CAUSE (not symptom)\n"
            "    c. Write complete fix\n"
            "    d. Re-validate\n\n"
            "STEP 8 — SECURITY CHECK\n"
            "  • No hardcoded secrets, API keys, or passwords\n"
            "  • No eval(), exec(), or shell injection\n"
            "  • All user input sanitised before use\n"
            "  • HTTPS only for all external calls\n"
            "  • No raw tracebacks exposed to users\n\n"
            "STEP 9 — STAGNATION GUARD\n"
            "  If same error persists after 2 fix attempts:\n"
            "  → Rewrite the ENTIRE affected module from scratch\n"
            "  → Do NOT patch the same broken code again\n\n"
            "STEP 10 — FINAL VALIDATION\n"
            f"  {pipeline}\n"
            f"  Confirm: {zero}\n\n"
            "QUALITY CHECKLIST — ALL must pass:\n"
            f"{checklist}\n\n"
            "⛔ FORBIDDEN: stubs, TODOs, magic numbers, hardcoded secrets,\n"
            "             eval(), exec(), raw tracebacks to users\n"
            f"✅ DONE WHEN: {zero} confirmed. NOT before."
        )

    def debug(self, request: str, p: ProjectProfile) -> str:
        """
        Forensic debug prompt for unknown project types — 8 steps.
        FIX v1: pass class had no debug prompt at all.
        """
        header       = self._project_header(p)
        ctx          = self._platform_context(p)
        arch         = self._generic_arch_rules(p)
        pipeline     = self._build_pipeline(p)
        zero         = self._zero_condition(p)
        checklist    = self._checklist_str(p)
        hints        = self._detect_language_hints(p)
        label        = getattr(p, "label", "Unknown Project") or "Unknown Project"
        validate_cmd = self._clean_cmd(getattr(p, "validate_cmd", "# validate"))
        return (
            f"{header}"
            "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━\n"
            "PROJECT — FORENSIC DEBUG\n"
            "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━\n"
            f"{ctx}\n"
            f"REQUEST: {request}\n"
            f"Project type: {label}\n"
            f"Language: {hints['lang_name']}\n\n"
            f"{arch}\n"
            "DEBUG PROTOCOL — execute in order:\n\n"
            "STEP 1 — MAP THE PROJECT\n"
            "  scan_project_directory → list all files.\n"
            "  Identify: which files exist vs which are missing.\n"
            f"  Read dependency file → verify all deps installed ({hints['pkg_mgr']}).\n"
            f"  Read {hints['env_file']} → verify all required vars are set.\n\n"
            "STEP 2 — CAPTURE ALL ERRORS\n"
            f"  Run: {validate_cmd}\n"
            f"  Run: {hints['lint_tool']}\n"
            "  Capture EVERY error, warning, and traceback line.\n"
            "  Group by: file → error type → line number.\n\n"
            "STEP 3 — FOR EACH ERROR:\n"
            "  a. read_code_file → find ROOT CAUSE (not symptom)\n"
            "  b. Check against ARCHITECTURE RULES above\n"
            "  c. write_code_to_file → complete fix (full file)\n"
            f"  d. {validate_cmd} → verify this specific error resolved\n"
            "  e. Do NOT introduce new errors while fixing\n\n"
            "STEP 4 — UNIVERSAL BUG PATTERN CHECKLIST (verify each):\n\n"
            "  Dependencies:\n"
            "    □ Missing package → add to dependency file + reinstall\n"
            "    □ Version conflict → pin compatible versions\n"
            "    □ Import path wrong → check exact module/package name\n\n"
            "  Configuration:\n"
            "    □ Missing env var → add to .env + document in .env.example\n"
            "    □ Wrong file path → use absolute path or resolve from project root\n"
            "    □ Config not loaded → verify load call is before first use\n\n"
            "  Logic:\n"
            "    □ Off-by-one error → check index boundaries\n"
            "    □ Null / None not handled → add explicit null check\n"
            "    □ Type mismatch → add type coercion or annotation\n"
            "    □ Race condition → add lock / await / synchronisation\n\n"
            "  Network / IO:\n"
            "    □ Missing timeout → add timeout to all network calls\n"
            "    □ File not found → check path existence before open\n"
            "    □ Permission denied → check file permissions\n"
            "    □ SSL / TLS error → verify certificates, HTTPS not HTTP\n\n"
            "  Security:\n"
            "    □ eval() / exec() → remove and implement natively\n"
            "    □ Hardcoded secret found → move to env var\n"
            "    □ Shell injection risk → pass args as list, not string\n\n"
            "STEP 5 — STAGNATION GUARD\n"
            "  If error count unchanged after 2 fix iterations:\n"
            "  → Rewrite the ENTIRE affected module from scratch\n"
            "  → Do NOT patch the same broken code repeatedly\n\n"
            "STEP 6 — FULL BUILD PIPELINE\n"
            f"  {pipeline}\n"
            "STEP 7 — CHECKLIST\n"
            f"{checklist}\n"
            "STEP 8 — FINAL CONFIRM\n"
            f"  Run: {validate_cmd}\n"
            f"  Confirm: {zero}\n\n"
            "⛔ FORBIDDEN: guessing, patching without reading, partial fixes\n"
            "⛔ FORBIDDEN: eval(), exec(), hardcoded secrets\n"
            f"✅ DONE WHEN: {zero} confirmed. NOT before."
        )

    def review(self, request: str, p: ProjectProfile) -> str:
        """
        Code review for unknown project types — 6-criteria rubric.
        FIX v1: pass class had no review prompt at all.
        """
        ctx          = self._platform_context(p)
        arch         = self._generic_arch_rules(p)
        checklist    = self._checklist_str(p)
        zero         = self._zero_condition(p)
        hints        = self._detect_language_hints(p)
        label        = getattr(p, "label", "Unknown Project") or "Unknown Project"
        validate_cmd = self._clean_cmd(getattr(p, "validate_cmd", "# validate"))
        return (
            "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━\n"
            "PROJECT — CODE REVIEW\n"
            "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━\n"
            f"{ctx}\n"
            f"ORIGINAL REQUEST: {request}\n"
            f"Project type: {label}\n"
            f"Language: {hints['lang_name']}\n\n"
            f"{arch}\n"
            "REVIEW SCORING RUBRIC (10 points total):\n\n"
            "CRITERION 1 — Feature Completeness (2 pts)\n"
            f"  Every feature in: \"{request}\" is implemented.\n"
            "  No stubs, no TODOs, no placeholder output.\n"
            "  Mark each: ✅ present | ❌ missing → fix immediately.\n\n"
            "CRITERION 2 — Code Quality (2 pts)\n"
            f"  Run: {hints['lint_tool']}\n"
            "  Zero lint warnings or type errors.\n"
            "  No dead code or commented-out blocks.\n"
            "  Single responsibility per module/function.\n"
            "  Consistent naming conventions throughout.\n\n"
            "CRITERION 3 — Error Handling (2 pts)\n"
            "  Every error path: user-friendly message + correct exit/status.\n"
            "  No raw tracebacks exposed to end users.\n"
            "  All external calls: timeout set, failure handled.\n"
            "  Graceful shutdown on interrupt signals.\n\n"
            "CRITERION 4 — Configuration (1 pt)\n"
            "  Zero magic numbers in source files.\n"
            f"  All config in: {hints['env_file']} or config file.\n"
            "  Env var template (.env.example) complete.\n\n"
            "CRITERION 5 — Security (2 pts)\n"
            "  No secrets hardcoded in source.\n"
            "  No eval(), exec(), or shell injection.\n"
            "  All user input sanitised.\n"
            "  HTTPS only for external calls.\n"
            "  No raw tracebacks to users.\n\n"
            "CRITERION 6 — Test Coverage (1 pt)\n"
            f"  Run: {hints['test_tool']}\n"
            "  All tests pass.\n"
            "  Happy path + error paths covered.\n"
            "  External dependencies mocked.\n\n"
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
        Testing prompt for unknown project types — 7 steps.
        FIX v1: pass class had no test prompt at all.
        """
        header    = self._project_header(p)
        ctx       = self._platform_context(p)
        zero      = self._zero_condition(p)
        hints     = self._detect_language_hints(p)
        label     = getattr(p, "label", "Unknown Project") or "Unknown Project"
        test_cmd  = self._clean_cmd(getattr(p, "test_cmd", hints["test_tool"]))
        return (
            f"{header}"
            "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━\n"
            "PROJECT — TESTING\n"
            "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━\n"
            f"{ctx}\n"
            f"REQUEST: {request}\n"
            f"Project type: {label}\n"
            f"Language: {hints['lang_name']}\n\n"
            "TESTING PROTOCOL:\n\n"
            "STEP 1 — SCAN PROJECT\n"
            "  scan_project_directory → understand structure.\n"
            "  Identify: every public function and module.\n\n"
            "STEP 2 — WRITE UNIT TESTS (tests/unit/)\n"
            "  One test file per module.\n"
            "  For EACH public function:\n"
            "    - Happy path with valid input\n"
            "    - Empty / None / null input → handled gracefully\n"
            "    - Invalid type input → correct error raised\n"
            "    - Boundary values (min, max, empty collection)\n"
            "  Mock all external dependencies (network, filesystem, DB).\n\n"
            "STEP 3 — WRITE INTEGRATION TESTS (tests/integration/)\n"
            "  Test module interactions end-to-end.\n"
            "  Use test fixtures or in-memory replacements for external deps.\n"
            "  Verify data flows correctly through the full stack.\n\n"
            "STEP 4 — WRITE ERROR PATH TESTS\n"
            "  Simulate each failure mode:\n"
            "    - Network timeout → retry / failure handled\n"
            "    - File not found → helpful error message\n"
            "    - Invalid input → validation error shown\n"
            "    - Auth failure → correct status returned\n\n"
            "STEP 5 — WRITE CONFIG TESTS\n"
            "  Missing required env var → helpful startup error.\n"
            "  Invalid config value → caught at load time, not runtime.\n\n"
            "STEP 6 — RUN ALL TESTS\n"
            f"  Run: {test_cmd}\n"
            "  Fix ALL failures before proceeding.\n\n"
            "STEP 7 — COVERAGE CHECK\n"
            "  Run coverage tool for this language.\n"
            "  Target: >= 75% line coverage on core logic modules.\n\n"
            f"✅ DONE WHEN: {test_cmd} — ALL tests pass. NOT before."
        )

    def document(self, request: str, p: ProjectProfile) -> str:
        """
        Documentation for unknown project types — 12-section README
        + CHANGELOG.md.
        FIX v1: pass class had no document prompt at all.
        """
        ctx         = self._platform_context(p)
        pipeline    = self._build_pipeline(p)
        hints       = self._detect_language_hints(p)
        label       = getattr(p, "label",        "Unknown Project") or "Unknown Project"
        pkg_name    = getattr(p, "package_name", "project")         or "project"
        install_cmd = self._clean_cmd(getattr(p, "install_cmd", hints["pkg_mgr"]))
        test_cmd    = self._clean_cmd(getattr(p, "test_cmd",    hints["test_tool"]))
        return (
            "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━\n"
            "PROJECT — DOCUMENTATION\n"
            "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━\n"
            f"{ctx}\n"
            f"REQUEST: {request}\n"
            f"Project type: {label}\n"
            f"Language: {hints['lang_name']}\n\n"
            "DOCUMENTATION STEPS:\n\n"
            "STEP 1 — SCAN PROJECT\n"
            "  scan_project_directory → list all files.\n\n"
            "STEP 2 — READ SOURCE\n"
            "  read_multiple_files → entry point, config, dependency file.\n\n"
            f"STEP 3 — WRITE README.md for {pkg_name}\n"
            "  with ALL 12 sections:\n\n"
            f"  §1  Project Overview — what {pkg_name} does, for whom, why\n"
            "  §2  Features — bulleted list matching the original request\n"
            f"  §3  Requirements — {hints['lang_name']} version, OS, system deps\n"
            "  §4  Installation\n"
            f"       git clone ... && cd {pkg_name}\n"
            f"       {install_cmd}\n"
            f"       cp {hints['env_file']} .env  # then configure\n"
            "  §5  Configuration\n"
            f"       Every variable in {hints['env_file']} with description\n"
            "  §6  Usage — how to run the project with examples\n"
            "  §7  API / Interface Reference\n"
            "       (every public endpoint, command, or function)\n"
            "  §8  Examples — 3 real-world usage examples with expected output\n"
            "  §9  Project Structure — full file tree with one-line descriptions\n"
            "  §10 Testing\n"
            f"       {test_cmd}\n"
            "  §11 Troubleshooting — top 5 common issues + exact fix commands\n"
            "  §12 License — MIT or as specified\n\n"
            "STEP 4 — WRITE CHANGELOG.md\n"
            "  Keep a Changelog format.\n"
            "  v1.0.0 — Initial release with all shipped features.\n\n"
            "STEP 5 — BUILD PIPELINE REFERENCE\n"
            f"  {pipeline}\n"
            "⛔ FORBIDDEN: TODOs, placeholders, [INSERT X] left blank\n"
            "✅ DONE WHEN: README.md + CHANGELOG.md saved, all sections complete."
        )

    def security(self, request: str, p: ProjectProfile) -> str:
        """
        Security audit for unknown project types — NEW in v2.
        Language-agnostic: secrets, injection, input validation, dependencies.
        """
        ctx          = self._platform_context(p)
        hints        = self._detect_language_hints(p)
        label        = getattr(p, "label", "Unknown Project") or "Unknown Project"
        validate_cmd = self._clean_cmd(getattr(p, "validate_cmd", "# validate"))
        return (
            "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━\n"
            "PROJECT — SECURITY AUDIT\n"
            "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━\n"
            f"{ctx}\n"
            f"REQUEST: {request}\n"
            f"Project type: {label}\n"
            f"Language: {hints['lang_name']}\n\n"
            "SECURITY AUDIT PROTOCOL:\n\n"
            "STEP 1 — SECRET SCAN\n"
            "  Grep all source files for: password, api_key, secret, token, bearer\n"
            "  Any hardcoded credential string >= 8 chars → CRITICAL\n"
            f"  All secrets must be in {hints['env_file']} only\n\n"
            "STEP 2 — INJECTION AUDIT\n"
            "  Search for: eval(), exec() → CRITICAL\n"
            "  Search for: shell=True in subprocess calls → CRITICAL\n"
            "  Search for: raw SQL string formatting → CRITICAL (use params)\n"
            "  Search for: innerHTML, dangerouslySetInnerHTML → HIGH (XSS)\n\n"
            "STEP 3 — INPUT VALIDATION\n"
            "  Every external input: form fields, query params, file uploads.\n"
            "  Each must be: validated before use + rejected with clear error.\n"
            "  File paths: sanitised — no path traversal (../).\n\n"
            "STEP 4 — NETWORK SECURITY\n"
            "  All external calls: HTTPS only.\n"
            "  Timeout set on every network call.\n"
            "  Certificate verification enabled (no verify=False).\n\n"
            "STEP 5 — DEPENDENCY AUDIT\n"
            "  Run dependency vulnerability scanner:\n"
            "    Python → pip-audit\n"
            "    Node   → npm audit\n"
            "    Go     → govulncheck\n"
            "    Rust   → cargo audit\n"
            "  Fix all CRITICAL and HIGH CVEs.\n\n"
            "STEP 6 — ERROR EXPOSURE\n"
            "  No raw tracebacks in API responses or user-facing output.\n"
            "  No sensitive data in log files.\n"
            "  Production logs at INFO level — not DEBUG.\n\n"
            "SCORING:\n"
            "  CRITICAL (-3): hardcoded secrets, eval()/exec(), shell injection, raw SQL\n"
            "  HIGH (-2): missing input validation, HTTP not HTTPS, XSS risk\n"
            "  MEDIUM (-1): missing timeout, verbose error in response, DEBUG logs in prod\n\n"
            "FOR EVERY ISSUE: fix it with write_code_to_file.\n\n"
            f"Run: {validate_cmd} → confirm project still works after fixes.\n\n"
            "✅ DONE WHEN: Security score >= 8/10. Zero CRITICAL issues."
        )

    def marketing(self, request: str, p: ProjectProfile) -> str:
        """
        Marketing content for unknown project types — NEW in v2.
        Generic developer / end-user targeting across major platforms.
        """
        ctx      = self._platform_context(p)
        hints    = self._detect_language_hints(p)
        label    = getattr(p, "label",        "Unknown Project") or "Unknown Project"
        pkg_name = getattr(p, "package_name", "project")         or "project"
        audience = getattr(p, "target_audience", "developers")   or "developers"
        return (
            "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━\n"
            "PROJECT — MARKETING CONTENT\n"
            "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━\n"
            f"{ctx}\n"
            f"REQUEST: {request}\n"
            f"Project type: {label} | Audience: {audience}\n"
            f"Language: {hints['lang_name']}\n\n"
            "Generate a complete launch content pack for this project.\n\n"
            "PLATFORM 1 — GitHub / Repository README Hero\n"
            "  One-line description (< 15 words)\n"
            "  3-line value proposition block\n"
            "  Badges: version, language, license, tests\n"
            "  Quick install/run one-liner\n\n"
            "PLATFORM 2 — Hacker News / Developer Community Post\n"
            "  Title (60 chars max, no buzzwords)\n"
            "  Body: problem → solution → how it works → install\n"
            "  'Show HN:' framing\n\n"
            "PLATFORM 3 — Product Hunt Launch\n"
            "  Tagline (< 60 chars)\n"
            "  Description (260 chars)\n"
            "  5 feature bullets\n"
            "  Maker's first comment\n\n"
            "PLATFORM 4 — X (Twitter) Launch Thread\n"
            "  Thread (6 tweets): problem → solution → demo → features → install → CTA\n"
            "  3 standalone viral-optimised posts\n"
            "  2 A/B hook variants\n\n"
            "PLATFORM 5 — LinkedIn Post\n"
            "  Professional tone\n"
            "  Problem context → solution → impact → CTA\n"
            "  Adapted for both technical and non-technical audience\n\n"
            "CONTENT RULES:\n"
            f"  - Real project name ({pkg_name}) throughout — zero placeholders\n"
            f"  - Real features from: {request}\n"
            f"  - Correct tech stack ({hints['lang_name']}) mentioned where relevant\n"
            "  - Benefit-first language — not feature-first\n"
            "  - CTA with install / link placeholder on every piece\n\n"
            "✅ DONE WHEN: All 5 platforms complete. Zero placeholders."
        )
