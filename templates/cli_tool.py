# ============================================================
# templates/cli_tool.py — CLI Tool Templates v2 "TURBO"
# Covers: CLI tools, automation scripts, scrapers, bots, ETL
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
# 5.  _platform_context() + _build_pipeline() injected into all
#     methods — profile-aware prompts (language, pkg_name, platform)
#     FIX: v1 used only p.label — lost framework/language context
# 6.  research() rebuilt — 8 sections (was 7), adds:
#     §8 Security considerations specific to CLI tools
# 7.  plan() rebuilt — 7 sections (was 6), adds:
#     §7 Security / secrets plan
#     Module signatures now injected from p.api_contract if present
# 8.  code() rebuilt — 9 steps (was 8), adds:
#     Stagnation guard (step 8), security check (step 7)
#     CLI_ARCH_RULES block injected — central rule set
# 9.  debug() rebuilt — 7 steps (was 5), adds:
#     Stagnation guard + import error patterns + env var issues
# 10. review() rebuilt — 6 criteria scoring rubric (was 1 block),
#     mirrors base.py review() structure for consistency
# 11. test() rebuilt — 7 steps (was 5), adds:
#     Integration tests, env var tests, coverage target
# 12. document() rebuilt — 12 sections (was 10), adds:
#     §11 Contributing, §12 License
#     install_cmd/test_cmd cleaned without brittle string replace
# 13. security() added — NEW dedicated CLI security audit method
# 14. marketing() added — NEW CLI tool marketing content method
# 15. _cli_arch_rules() added — central CLI code quality rules
#     injected into code() + debug() + review()
# 16. _clean_cmd() helper added — cleans execute_python_code: prefix
# ============================================================
from __future__ import annotations

import os
import sys

# ── Project root on sys.path ──────────────────────────────────
# This file: templates/cli_tool.py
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
        label:           str  = "CLI Tool"
        framework:       str  = "Python"
        language:        str  = "Python"
        package_name:    str  = "cli_tool"
        platform:        str  = "Linux / macOS / Windows"
        target_audience: str  = "developers / power users"
        output_dir:      str  = ""
        checklist:       list = []
        required_files:  list = []
        dependencies:    list = []
        api_contract:    str  = ""
        install_cmd:     str  = "pip install -r requirements.txt"
        validate_cmd:    str  = "python main.py --help"
        zero_condition:  str  = "python main.py --help exits 0 with full usage"
        test_cmd:        str  = "pytest tests/ -v"
        lint_cmd:        str  = "ruff check . && mypy ."


# ══════════════════════════════════════════════════════════════
# CLI TOOL TEMPLATES
# ══════════════════════════════════════════════════════════════

class CLIToolTemplates(BaseTemplates):
    """
    Prompt templates for CLI tools, automation scripts,
    scrapers, bots, and ETL pipelines.

    Inherits shared helpers from BaseTemplates:
      _project_header(), _checklist_str(), _required_files_str()
      _deps_str(), _platform_context(), _build_pipeline()
      _zero_condition()

    Adds CLI-specific helpers:
      _cli_arch_rules()  — central CLI code quality rules
      _clean_cmd()       — strips execute_python_code: prefix
    """

    # ══════════════════════════════════════════════════════════
    # CLI-SPECIFIC HELPERS
    # ══════════════════════════════════════════════════════════

    def _cli_arch_rules(self) -> str:
        """
        Central CLI architecture rules injected into
        code(), debug(), review(), security().
        """
        return (
            "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━\n"
            "CLI ARCHITECTURE RULES — MANDATORY\n"
            "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━\n"
            "INTERFACE  : Typer (preferred) or Click — NEVER raw argparse\n"
            "             Every command/flag has --help text\n"
            "             No args → show help, exit 0 (never crash)\n"
            "EXIT CODES : 0 = success, 1 = user/input error, 2 = system error\n"
            "LOGGING    : loguru or logging — NEVER bare print() in library code\n"
            "             --verbose flag enables DEBUG level\n"
            "             --quiet flag suppresses INFO\n"
            "CONFIG     : .env via python-dotenv — NEVER hardcoded values\n"
            "             All secrets in environment variables only\n"
            "PATHS      : Always pathlib.Path — NEVER os.path string joins\n"
            "             Always convert to absolute path early\n"
            "ERRORS     : Every except clause prints user-friendly message\n"
            "             NEVER expose raw tracebacks to end users\n"
            "             KeyboardInterrupt → clean exit, exit code 130\n"
            "NETWORK    : Always set timeout= on requests calls\n"
            "             Retry with exponential backoff (tenacity)\n"
            "PROGRESS   : Long operations → tqdm or rich.progress\n"
            "STREAMING  : Large files → iterate line-by-line, NOT .read()\n"
            "TYPING     : Full type annotations on all public functions\n"
            "             Run mypy in strict mode\n"
            "SECURITY   : No eval(), no exec(), no shell=True in subprocess\n"
            "             Sanitise all file paths (no path traversal)\n"
            "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━\n"
        )

    def _clean_cmd(self, cmd: str) -> str:
        """
        Strip internal prefixes that leak into user-visible output.
        FIX v1: brittle .replace() left 'execute_python_code:' in README.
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

    def _cli_platform_context(self, p: ProjectProfile) -> str:
        """CLI-specific context block extending _platform_context()."""
        base = self._platform_context(p)
        label = getattr(p, "label", "CLI Tool") or "CLI Tool"
        return (
            f"{base}"
            f"Tool type   : {label}\n"
        )

    # ══════════════════════════════════════════════════════════
    # TEMPLATE METHODS
    # ══════════════════════════════════════════════════════════

    def research(self, request: str, p: ProjectProfile) -> str:
        """
        Technical research brief for CLI tools.
        8 sections — consumed by planner_node.
        """
        ctx   = self._cli_platform_context(p)
        label = getattr(p, "label", "CLI Tool") or "CLI Tool"
        return (
            "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━\n"
            "CLI TOOL — TECHNICAL RESEARCH BRIEF\n"
            "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━\n"
            f"{ctx}\n"
            f"REQUEST: {request}\n"
            f"Tool type: {label}\n\n"
            "Produce a technical research brief covering ALL 8 sections.\n"
            "Be specific — real package names and real version constraints.\n\n"
            "SECTION 1 — DEPENDENCIES\n"
            "  Exact pip package versions for all needed libraries.\n"
            "  Explain WHY each package is chosen over alternatives.\n\n"
            "SECTION 2 — CLI FRAMEWORK\n"
            "  Choose: Typer vs Click vs argparse — justify with reasons.\n"
            "  Explain subcommand structure if needed.\n\n"
            "SECTION 3 — PROJECT STRUCTURE\n"
            "  Full file/directory tree with purpose of each file.\n"
            "  Entry point, config module, utility modules.\n\n"
            "SECTION 4 — ERROR HANDLING STRATEGY\n"
            "  Network failures → retry policy (tenacity settings).\n"
            "  File not found → user message + suggested fix.\n"
            "  Bad input → validation + helpful error.\n"
            "  Permission denied → suggest fix command.\n"
            "  Exit code mapping: 0 / 1 / 2.\n\n"
            "SECTION 5 — LOGGING APPROACH\n"
            "  Log levels: DEBUG / INFO / WARNING / ERROR.\n"
            "  Output format: timestamp + level + message.\n"
            "  Log file location and rotation policy.\n"
            "  --verbose and --quiet flag behaviour.\n\n"
            "SECTION 6 — PERFORMANCE\n"
            "  Large file handling — streaming vs loading.\n"
            "  Concurrency: asyncio vs threading vs multiprocessing.\n"
            "  Progress reporting for long operations.\n\n"
            "SECTION 7 — DISTRIBUTION METHOD\n"
            "  pip install / pipx / single binary (PyInstaller) / Docker.\n"
            "  Justify choice for this tool type.\n\n"
            "SECTION 8 — SECURITY CONSIDERATIONS\n"
            "  Secret management: env vars + python-dotenv.\n"
            "  Path sanitisation: no path traversal.\n"
            "  subprocess usage: shell=False always.\n"
            "  eval()/exec(): NEVER — implement logic natively.\n\n"
            "RULES:\n"
            "  - All 8 sections complete — no placeholder text\n"
            "  - Max 600 words total\n"
            "  - Specific to this tool type and request\n\n"
            "✅ DONE WHEN: All 8 sections complete with real package versions."
        )

    def plan(self, request: str, p: ProjectProfile) -> str:
        """
        Development plan for CLI tools — 7 sections.
        Consumed by coder_node.
        """
        header    = self._project_header(p)
        ctx       = self._cli_platform_context(p)
        checklist = self._checklist_str(p)
        required  = self._required_files_str(p)
        pipeline  = self._build_pipeline(p)
        label     = getattr(p, "label", "CLI Tool") or "CLI Tool"
        contract  = (getattr(p, "api_contract", "") or "")[:1000]
        return (
            f"{header}"
            "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━\n"
            "CLI TOOL — DEVELOPMENT PLAN\n"
            "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━\n"
            f"{ctx}\n"
            f"REQUEST: {request}\n"
            f"Tool type: {label}\n\n"
            "Produce a COMPLETE development plan covering ALL 7 sections:\n\n"
            "SECTION 1 — REQUIREMENTS.TXT\n"
            "  Write the FULL requirements.txt content.\n"
            "  Every package with version constraint.\n"
            "  Separate: runtime deps vs dev deps (requirements-dev.txt).\n\n"
            "SECTION 2 — COMPLETE FILE TREE\n"
            f"  Every file to create:\n        {required}\n\n"
            "  Standard structure:\n"
            "    main.py               — entry point (Typer app)\n"
            "    cli/commands/         — one .py per command group\n"
            "    cli/utils/            — shared utility functions\n"
            "    cli/config.py         — env var loading (dotenv)\n"
            "    cli/logger.py         — logging setup\n"
            "    tests/test_main.py    — CLI interface tests\n"
            "    tests/test_utils.py   — utility unit tests\n"
            "    .env.example          — env var template\n"
            "    requirements.txt      — runtime deps\n"
            "    requirements-dev.txt  — dev/test deps\n"
            "    README.md             — usage documentation\n\n"
            "SECTION 3 — CLI INTERFACE SPECIFICATION\n"
            "  Every command, subcommand, flag, and argument:\n"
            "    python main.py <command> [options]\n"
            "  For each flag: name, type, default, required/optional, help text.\n"
            "  Global flags: --verbose, --quiet, --version, --config.\n\n"
            "SECTION 4 — FUNCTION SIGNATURES\n"
            "  For EVERY file — all public functions:\n"
            "    File: cli/utils/parser.py\n"
            "    def parse_input(filepath: Path) -> list[dict]: # purpose\n"
            + (f"\n  API CONTRACT:\n{contract}\n" if contract else "") +
            "\nSECTION 5 — ERROR HANDLING MATRIX\n"
            "  Map every failure mode to: message + exit code + recovery.\n"
            "    FileNotFoundError  → 'File not found: {path}' + exit 1\n"
            "    requests.Timeout   → retry 3x with backoff, then exit 2\n"
            "    PermissionError    → 'Run with: sudo {cmd}' + exit 2\n"
            "    KeyboardInterrupt  → 'Interrupted by user' + exit 130\n"
            "    ValueError (input) → show help for that command + exit 1\n\n"
            "SECTION 6 — BUILD AND RUN ORDER\n"
            f"  {pipeline}\n"
            "  Run sequence:\n"
            "    1. pip install -r requirements.txt\n"
            "    2. cp .env.example .env && configure vars\n"
            "    3. python main.py --version\n"
            "    4. python main.py --help\n"
            "    5. python main.py <each command> --help\n\n"
            "SECTION 7 — SECURITY PLAN\n"
            "  Secrets: list every env var + what it protects.\n"
            "  File paths: sanitise all user-supplied paths.\n"
            "  subprocess: shell=False always — list args only.\n"
            "  eval()/exec(): NEVER — flag if needed, implement natively.\n\n"
            "QUALITY CHECKLIST:\n"
            f"{checklist}\n\n"
            "RULES:\n"
            "  - All 7 sections complete — no ambiguity\n"
            "  - Every file in SECTION 2 must have a signature in SECTION 4\n"
            "  - No placeholders — real function names and types only\n\n"
            "✅ DONE WHEN: All 7 sections complete."
        )

    def code(self, request: str, p: ProjectProfile, mode: str = "new") -> str:
        """
        Code generation prompt for CLI tools — 9 steps.
        Consumed by coder_node.
        """
        header       = self._project_header(p)
        ctx          = self._cli_platform_context(p)
        checklist    = self._checklist_str(p)
        required     = self._required_files_str(p)
        arch         = self._cli_arch_rules()
        pipeline     = self._build_pipeline(p)
        zero         = self._zero_condition(p)
        label        = getattr(p, "label", "CLI Tool") or "CLI Tool"
        install_cmd  = self._clean_cmd(getattr(p, "install_cmd",  "pip install -r requirements.txt"))
        validate_cmd = self._clean_cmd(getattr(p, "validate_cmd", "python main.py --help"))
        mode_note    = (
            "MODE: FIX — do NOT recreate project. Read existing files first, then fix.\n"
            if mode in ("fix", "debug") else
            "MODE: NEW — build complete CLI tool from scratch.\n"
        )
        return (
            f"{header}"
            f"{mode_note}\n"
            "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━\n"
            f"CLI TOOL — CODE GENERATION\n"
            "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━\n"
            f"{ctx}\n"
            f"REQUEST: {request}\n"
            f"Tool type: {label}\n\n"
            f"{arch}\n"
            "EXECUTION STEPS — follow in order, stop on any failure:\n\n"
            "STEP 1 — READ PLAN\n"
            "  Read _planner_output.txt from project dir.\n"
            "  Understand every command, flag, and function before writing.\n\n"
            "STEP 2 — WRITE DEPENDENCY FILES\n"
            "  write_code_to_file → requirements.txt (all runtime deps)\n"
            "  write_code_to_file → requirements-dev.txt (pytest, mypy, ruff)\n"
            "  write_code_to_file → .env.example (all env var templates)\n\n"
            "STEP 3 — INSTALL DEPENDENCIES\n"
            f"  Run: {install_cmd}\n"
            "  Read ALL output — fix version conflicts before proceeding.\n\n"
            "STEP 4 — WRITE ALL SOURCE FILES IN BUILD ORDER\n"
            f"  Files to write:\n        {required}\n\n"
            "  For EACH file:\n"
            "    a. Write COMPLETE file — ZERO TODOs, ZERO placeholders\n"
            "    b. Full type annotations on every public function\n"
            "    c. Every function has a docstring\n"
            "    d. Every except clause: user-friendly message + correct exit code\n\n"
            "STEP 5 — VERIFY CLI INTERFACE\n"
            f"  Run: {validate_cmd}\n"
            "  Verify --help shows ALL commands and flags.\n"
            "  Run: python main.py (no args) → must NOT crash.\n"
            "  Run: python main.py <each command> --help → must work.\n\n"
            "STEP 6 — TEST WITH SAMPLE INPUT\n"
            "  Run each command with valid sample input.\n"
            "  Run each command with invalid input → verify error message.\n"
            "  Simulate Ctrl+C → verify clean exit code 130.\n\n"
            "STEP 7 — SECURITY CHECK\n"
            "  • No hardcoded secrets, API keys, or passwords\n"
            "  • No eval(), exec(), or shell=True in subprocess\n"
            "  • All file paths sanitised (no path traversal)\n"
            "  • No raw tracebacks exposed to end users\n"
            "  • All network calls have timeout= set\n\n"
            "STEP 8 — STAGNATION GUARD\n"
            "  If same error persists after 2 fix attempts:\n"
            "  → Rewrite the ENTIRE affected module from scratch\n"
            "  → Do NOT patch the same broken code again\n\n"
            "STEP 9 — FINAL VALIDATION\n"
            f"  {pipeline}\n"
            f"  Confirm: {zero}\n\n"
            "QUALITY CHECKLIST — ALL must pass:\n"
            f"{checklist}\n\n"
            "⛔ FORBIDDEN: stubs, TODOs, bare print() in library code,\n"
            "             eval(), exec(), shell=True, hardcoded secrets\n"
            f"✅ DONE WHEN: {zero} confirmed. NOT before."
        )

    def debug(self, request: str, p: ProjectProfile) -> str:
        """
        Forensic debug prompt for CLI tools — 7 steps.
        Consumed by debug_node.
        """
        header       = self._project_header(p)
        ctx          = self._cli_platform_context(p)
        arch         = self._cli_arch_rules()
        pipeline     = self._build_pipeline(p)
        zero         = self._zero_condition(p)
        checklist    = self._checklist_str(p)
        label        = getattr(p, "label", "CLI Tool") or "CLI Tool"
        validate_cmd = self._clean_cmd(getattr(p, "validate_cmd", "python main.py --help"))
        return (
            f"{header}"
            "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━\n"
            "CLI TOOL — FORENSIC DEBUG\n"
            "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━\n"
            f"{ctx}\n"
            f"REQUEST: {request}\n"
            f"Tool type: {label}\n\n"
            f"{arch}\n"
            "DEBUG PROTOCOL — execute in order:\n\n"
            "STEP 1 — MAP THE PROJECT\n"
            "  scan_project_directory → list all files.\n"
            "  Identify: which files exist vs which are missing.\n"
            "  Read requirements.txt → verify all deps installed.\n\n"
            "STEP 2 — CAPTURE ALL ERRORS\n"
            f"  Run: {validate_cmd}\n"
            "  Also run: python main.py (no args)\n"
            "  Also run: python main.py <each command> --help\n"
            "  Capture EVERY error and traceback line.\n\n"
            "STEP 3 — FOR EACH ERROR:\n"
            "  a. read_code_file → find ROOT CAUSE (not symptom)\n"
            "  b. Check against CLI ARCHITECTURE RULES above\n"
            "  c. write_code_to_file → surgical fix (complete file)\n"
            f"  d. {validate_cmd} → verify this specific error is resolved\n"
            "  e. Do NOT introduce new errors while fixing\n\n"
            "STEP 4 — COMMON CLI BUG PATTERNS (check each):\n"
            "  - ImportError / ModuleNotFoundError → missing in requirements.txt\n"
            "  - argparse/Typer exits on no-args instead of showing help\n"
            "  - File path not converted to absolute (use Path.resolve())\n"
            "  - Missing input validation before processing begins\n"
            "  - requests.get() without timeout= → hangs forever\n"
            "  - Missing try/except around file open() operations\n"
            "  - subprocess output not decoded (bytes vs str)\n"
            "  - .env not loaded (missing dotenv.load_dotenv() call)\n"
            "  - env var read before load_dotenv() called\n"
            "  - print() instead of logger.info() in library code\n\n"
            "STEP 5 — STAGNATION GUARD\n"
            "  If error count unchanged after 2 iterations:\n"
            "  → Rewrite the ENTIRE affected module from scratch\n"
            "  → Do NOT patch the same broken code repeatedly\n\n"
            "STEP 6 — RUN FULL BUILD PIPELINE\n"
            f"  {pipeline}\n"
            "STEP 7 — FINAL CONFIRM\n"
            f"  Run: {validate_cmd}\n"
            f"  Confirm: {zero}\n\n"
            "QUALITY CHECKLIST:\n"
            f"{checklist}\n\n"
            "⛔ FORBIDDEN: guessing, patching without reading, partial fixes\n"
            "⛔ FORBIDDEN: eval(), exec(), shell=True, bare print() in libs\n"
            f"✅ DONE WHEN: {zero} AND --help works. NOT before."
        )

    def review(self, request: str, p: ProjectProfile) -> str:
        """
        Code review prompt for CLI tools — 6-criteria rubric.
        Mirrors base.py review() structure for consistency.
        """
        ctx          = self._cli_platform_context(p)
        arch         = self._cli_arch_rules()
        checklist    = self._checklist_str(p)
        zero         = self._zero_condition(p)
        label        = getattr(p, "label", "CLI Tool") or "CLI Tool"
        validate_cmd = self._clean_cmd(getattr(p, "validate_cmd", "python main.py --help"))
        lint_cmd     = self._clean_cmd(getattr(p, "lint_cmd",     "ruff check . && mypy ."))
        return (
            "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━\n"
            "CLI TOOL — CODE REVIEW\n"
            "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━\n"
            f"{ctx}\n"
            f"ORIGINAL REQUEST: {request}\n"
            f"Tool type: {label}\n\n"
            f"{arch}\n"
            "REVIEW SCORING RUBRIC (10 points total):\n\n"
            "CRITERION 1 — Feature Completeness (2 pts)\n"
            f"  Every feature in: \"{request}\" is implemented.\n"
            "  No stubs, no TODOs, no placeholder output.\n\n"
            "CRITERION 2 — CLI Interface Quality (2 pts)\n"
            f"  Run: {validate_cmd} → shows ALL commands and flags.\n"
            "  No args → graceful output, exit code 0.\n"
            "  Every flag has help text.\n"
            "  Exit codes correct: 0 / 1 / 2 / 130.\n\n"
            "CRITERION 3 — Code Quality (2 pts)\n"
            f"  Run: {lint_cmd}\n"
            "  Full type annotations on all public functions.\n"
            "  No bare print() in library code — loguru/logging only.\n"
            "  No dead code, no commented-out blocks.\n\n"
            "CRITERION 4 — Error Handling (2 pts)\n"
            "  Every error path: user-friendly message + correct exit code.\n"
            "  No raw tracebacks exposed to end users.\n"
            "  KeyboardInterrupt handled → clean exit 130.\n"
            "  All network calls have timeout= set.\n\n"
            "CRITERION 5 — Security (1 pt)\n"
            "  No secrets hardcoded in source.\n"
            "  No eval(), exec(), shell=True.\n"
            "  All file paths sanitised (no path traversal).\n\n"
            "CRITERION 6 — Performance (1 pt)\n"
            "  Large files: streaming (not .read() into RAM).\n"
            "  Network: retry with backoff (tenacity).\n"
            "  Long operations: progress bar (tqdm / rich).\n\n"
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
        Testing prompt for CLI tools — 7 steps.
        Covers unit, integration, CLI interface, edge cases, coverage.
        """
        header    = self._project_header(p)
        ctx       = self._cli_platform_context(p)
        zero      = self._zero_condition(p)
        label     = getattr(p, "label", "CLI Tool") or "CLI Tool"
        test_cmd  = self._clean_cmd(getattr(p, "test_cmd", "pytest tests/ -v"))
        return (
            f"{header}"
            "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━\n"
            "CLI TOOL — TESTING\n"
            "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━\n"
            f"{ctx}\n"
            f"REQUEST: {request}\n"
            f"Tool type: {label}\n\n"
            "TESTING PROTOCOL:\n\n"
            "STEP 1 — SCAN PROJECT\n"
            "  read_multiple_files → read ALL source files.\n"
            "  Identify: every command, every utility function.\n\n"
            "STEP 2 — WRITE CLI INTERFACE TESTS (tests/test_main.py)\n"
            "  Use: pytest + Click.testing.CliRunner or Typer.testing.CliRunner\n"
            "  Required tests:\n"
            "    - python main.py --help → exit code 0, shows usage\n"
            "    - python main.py (no args) → exit code 0 or 1, no crash\n"
            "    - python main.py --version → correct version string\n"
            "    - python main.py <cmd> with valid input → correct output\n"
            "    - python main.py <cmd> with invalid input → helpful error\n"
            "    - python main.py <cmd> with missing required arg → exit 1\n\n"
            "STEP 3 — WRITE UNIT TESTS (tests/test_utils.py)\n"
            "  Use: pytest + unittest.mock for external calls\n"
            "  For EACH utility function:\n"
            "    - Happy path with valid input\n"
            "    - Empty / None input → handled gracefully\n"
            "    - Invalid type input → ValueError or TypeError caught\n"
            "    - File operations: FileNotFoundError handled\n"
            "    - Network operations: Timeout mocked + handled\n\n"
            "STEP 4 — WRITE INTEGRATION TESTS (tests/test_integration.py)\n"
            "  End-to-end: write temp input file → run command → check output.\n"
            "  Use: tmp_path fixture for isolated filesystem.\n"
            "  Verify: output files created at correct paths.\n\n"
            "STEP 5 — WRITE ENV VAR TESTS\n"
            "  Test with env vars set → correct behaviour.\n"
            "  Test with env vars missing → helpful error + exit 1.\n"
            "  Use: monkeypatch.setenv() / monkeypatch.delenv().\n\n"
            "STEP 6 — RUN ALL TESTS\n"
            f"  Run: {test_cmd}\n"
            "  Fix ALL failures before proceeding.\n\n"
            "STEP 7 — COVERAGE CHECK\n"
            "  Run: pytest tests/ --cov=cli --cov-report=term-missing\n"
            "  Target: >= 80% line coverage on cli/ modules.\n\n"
            f"✅ DONE WHEN: {test_cmd} — ALL tests pass. NOT before."
        )

    def document(self, request: str, p: ProjectProfile) -> str:
        """
        Documentation prompt for CLI tools — 12-section README.
        FIX v1: brittle string replace replaced with _clean_cmd().
        """
        ctx         = self._cli_platform_context(p)
        pipeline    = self._build_pipeline(p)
        label       = getattr(p, "label", "CLI Tool") or "CLI Tool"
        pkg_name    = getattr(p, "package_name", "cli-tool") or "cli-tool"
        install_cmd = self._clean_cmd(getattr(p, "install_cmd", "pip install -r requirements.txt"))
        test_cmd    = self._clean_cmd(getattr(p, "test_cmd",    "pytest tests/ -v"))
        return (
            "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━\n"
            "CLI TOOL — DOCUMENTATION\n"
            "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━\n"
            f"{ctx}\n"
            f"REQUEST: {request}\n"
            f"Tool type: {label}\n\n"
            "DOCUMENTATION STEPS:\n\n"
            "STEP 1 — SCAN PROJECT\n"
            "  scan_project_directory → list all files.\n\n"
            "STEP 2 — READ SOURCE\n"
            "  read_multiple_files → main.py, cli/commands/, requirements.txt.\n\n"
            f"STEP 3 — WRITE README.md for {pkg_name}\n"
            "  with ALL 12 sections:\n\n"
            f"  §1  Project Overview — what {pkg_name} does, for whom, why\n"
            "  §2  Features — bulleted list matching the original request\n"
            "  §3  Requirements — Python version, OS, system dependencies\n"
            "  §4  Installation\n"
            f"       git clone ... && cd {pkg_name}\n"
            f"       {install_cmd}\n"
            "       cp .env.example .env\n"
            "  §5  Configuration — every .env variable with description\n"
            "  §6  Usage\n"
            f"       python main.py --help\n"
            f"       python main.py <command> --help\n"
            "  §7  All Commands and Flags\n"
            "       (markdown table: command | flag | type | default | description)\n"
            "  §8  Examples — 3+ real-world usage examples with expected output\n"
            "  §9  Project Structure — full file tree with one-line descriptions\n"
            "  §10 Testing\n"
            f"       {test_cmd}\n"
            "  §11 Troubleshooting — top 5 common issues + exact fix commands\n"
            "  §12 License — MIT or as specified\n\n"
            "STEP 4 — WRITE CHANGELOG.md\n"
            "  Keep a Changelog format.\n"
            "  v1.0.0 — Initial release with all shipped features.\n\n"
            "STEP 5 — WRITE docs/CLI_REFERENCE.md\n"
            "  Full CLI reference: every command, subcommand, flag.\n"
            "  Include: examples, exit codes, error messages.\n\n"
            f"STEP 6 — BUILD PIPELINE REFERENCE\n"
            f"  {pipeline}\n"
            "⛔ FORBIDDEN: TODOs, placeholders, [INSERT X] left blank\n"
            "✅ DONE WHEN: README.md + CHANGELOG.md + docs/CLI_REFERENCE.md saved."
        )

    def security(self, request: str, p: ProjectProfile) -> str:
        """
        Security audit prompt for CLI tools — NEW in v2.
        CLI-specific: path traversal, subprocess injection, secret leakage.
        """
        ctx          = self._cli_platform_context(p)
        label        = getattr(p, "label", "CLI Tool") or "CLI Tool"
        validate_cmd = self._clean_cmd(getattr(p, "validate_cmd", "python main.py --help"))
        return (
            "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━\n"
            "CLI TOOL — SECURITY AUDIT\n"
            "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━\n"
            f"{ctx}\n"
            f"REQUEST: {request}\n"
            f"Tool type: {label}\n\n"
            "SECURITY AUDIT PROTOCOL:\n\n"
            "STEP 1 — SECRET SCAN\n"
            "  Grep all .py files for: password, api_key, secret, token, bearer\n"
            "  Any hardcoded string >= 8 chars in these contexts → CRITICAL\n"
            "  All secrets must be in .env only — loaded via python-dotenv\n\n"
            "STEP 2 — SUBPROCESS INJECTION\n"
            "  Search for: subprocess.run(..., shell=True) → CRITICAL\n"
            "  Search for: os.system(), os.popen() → CRITICAL\n"
            "  All subprocess calls: shell=False, args as list\n\n"
            "STEP 3 — CODE INJECTION\n"
            "  Search for: eval(), exec(), compile() → CRITICAL\n"
            "  Search for: __import__(), importlib.import_module with user input → CRITICAL\n\n"
            "STEP 4 — PATH TRAVERSAL\n"
            "  All user-supplied file paths must be sanitised:\n"
            "    path = Path(user_input).resolve()\n"
            "    assert str(path).startswith(str(base_dir))\n"
            "  No ../ or absolute paths from user input allowed\n\n"
            "STEP 5 — NETWORK SECURITY\n"
            "  All requests.get/post: timeout= required\n"
            "  HTTPS only — no http:// URLs\n"
            "  Certificate verification: verify=True (default)\n\n"
            "STEP 6 — LOGGING SECURITY\n"
            "  No secrets logged at any level\n"
            "  No sensitive data in error messages shown to users\n"
            "  Log file permissions: 600 (owner read/write only)\n\n"
            "SCORING:\n"
            "  CRITICAL (-3): hardcoded secrets, shell=True, eval(), path traversal\n"
            "  HIGH (-2): missing timeout, HTTP instead of HTTPS, secrets in logs\n"
            "  MEDIUM (-1): missing input validation, overly permissive log output\n\n"
            "FOR EVERY ISSUE: fix it with write_code_to_file.\n\n"
            f"Run: {validate_cmd} → confirm tool still works after fixes.\n\n"
            "✅ DONE WHEN: Security score >= 8/10. Zero CRITICAL issues."
        )

    def marketing(self, request: str, p: ProjectProfile) -> str:
        """
        Marketing content for CLI tools — NEW in v2.
        Developer-targeted: GitHub, Hacker News, Product Hunt, X, YouTube.
        """
        ctx      = self._cli_platform_context(p)
        label    = getattr(p, "label", "CLI Tool") or "CLI Tool"
        pkg_name = getattr(p, "package_name", "cli-tool") or "cli-tool"
        audience = getattr(p, "target_audience", "developers") or "developers"
        return (
            "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━\n"
            "CLI TOOL — MARKETING CONTENT\n"
            "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━\n"
            f"{ctx}\n"
            f"REQUEST: {request}\n"
            f"Tool type: {label} | Audience: {audience}\n\n"
            "Generate a complete developer-targeted launch content pack.\n\n"
            "PLATFORM 1 — GitHub README HERO\n"
            "  One-line description (< 15 words)\n"
            "  3-line value proposition block\n"
            "  Badges: PyPI version, Python version, License, Tests\n"
            "  Quick install one-liner\n\n"
            "PLATFORM 2 — Hacker News Launch Post\n"
            "  Title (60 chars max, no buzzwords)\n"
            "  Body: problem → solution → how it works → install\n"
            "  'Ask HN: Show HN:' framing\n\n"
            "PLATFORM 3 — Product Hunt\n"
            "  Tagline (< 60 chars)\n"
            "  Description (260 chars)\n"
            "  5 feature bullets\n"
            "  First comment (maker's note)\n\n"
            "PLATFORM 4 — X (Twitter) Developer Thread\n"
            "  Thread (6 tweets): problem → demo → install → features → benchmark → CTA\n"
            "  3 standalone viral-optimised tweets\n"
            "  2 A/B hook variants\n\n"
            "PLATFORM 5 — YouTube Demo Script\n"
            "  3 title options (SEO for developers)\n"
            "  Script: Hook (15s) → Problem (30s) → Install demo (60s) "
            "→ Feature walkthrough (120s) → CTA (15s)\n"
            "  Description + tags\n\n"
            "CONTENT RULES:\n"
            f"  - Real tool name ({pkg_name}) throughout — no placeholders\n"
            "  - Real install command: pip install / pipx install\n"
            "  - Developer tone — no corporate jargon\n"
            "  - Show actual terminal output, not descriptions of it\n"
            "  - Benchmark numbers if applicable\n\n"
            "✅ DONE WHEN: All 5 platforms complete. Zero placeholders."
        )
