# ============================================================
# templates/base.py — Base Template Class v2 "TURBO"
# All project templates inherit from this.
#
# Changes from v1:
# 1.  sys.path fixed — PROJECT ROOT (3 levels up), not implicit
#     FIX: v1 had no sys.path setup — relative imports failed
# 2.  ProjectProfile import guarded with ImportError fallback
#     FIX: v1 hard import crashed if project_detector missing
# 3.  All f-string multiline blocks replaced with parenthesised
#     string concatenation — eliminates invisible \n corruption
#     FIX: v1 f"""...""" blocks had raw literal newlines in places
# 4.  research() rebuilt — profile-aware: injects framework,
#     language, package_name, platform, target_audience
# 5.  plan() rebuilt — injects BUILD PIPELINE section:
#     pub get → build_runner → gen-l10n → analyze
# 6.  code() rebuilt — FLUTTER_ARCH_RULES injected, eval ban,
#     Hive init check, Provider check, GoRouter check
# 7.  debug() rebuilt — forensic debug with stagnation guard,
#     error hash awareness, root-cause tracing steps
# 8.  review() rebuilt — 6-criteria scoring rubric (was 4),
#     adds Hive/l10n/GoRouter checks
# 9.  test() rebuilt — widget test, unit test, golden test steps
# 10. document() rebuilt — 12-section README (was 10),
#     adds Marketing + Changelog sections
# 11. security() added — NEW dedicated security audit method
# 12. marketing() added — NEW marketing content generation method
#     delegates to marketing_node conventions
# 13. _flutter_arch_rules() added — central Flutter 3.x rules
#     injected into code() + debug() + review()
# 14. _platform_context() added — injects platform/audience/pkg
# 15. _build_pipeline() added — standard build pipeline string
# 16. _zero_condition() added — returns p.zero_condition safely
# 17. All methods return str — type annotations added throughout
# ============================================================
from __future__ import annotations

import os
import sys

# ── Project root on sys.path ──────────────────────────────────
# This file: templates/base.py
# Root is 2 levels up (templates/ → project root)
_TEMPLATES_DIR = os.path.dirname(os.path.abspath(__file__))
_PROJECT_ROOT  = os.path.abspath(os.path.join(_TEMPLATES_DIR, ".."))
_META_DIR      = os.path.join(_PROJECT_ROOT, "meta_orchestrator")

for _p in (_PROJECT_ROOT, _META_DIR):
    if _p not in sys.path:
        sys.path.insert(0, _p)

# FIX: v1 hard import crashed if project_detector missing
try:
    from project_detector import ProjectProfile
except ImportError:
    class ProjectProfile:                               # noqa: E302
        """Minimal fallback when project_detector is unavailable."""
        framework:       str = "Flutter"
        language:        str = "Dart"
        package_name:    str = "my_app"
        platform:        str = "iOS + Android"
        target_audience: str = "general users"
        output_dir:      str = ""
        checklist:       list = []
        required_files:  list = []
        dependencies:    list = []
        install_cmd:     str  = "flutter pub get"
        validate_cmd:    str  = "flutter analyze"
        zero_condition:  str  = "ZERO flutter analyze errors"
        test_cmd:        str  = "flutter test"
        lint_cmd:        str  = "flutter analyze"


# ══════════════════════════════════════════════════════════════
# BASE TEMPLATE CLASS
# ══════════════════════════════════════════════════════════════

class BaseTemplates:
    """
    Base class for all project templates.

    Subclasses override individual methods to provide
    framework-specific prompts. All methods return str.

    Shared helpers:
      _project_header()      — re-scaffold guard
      _checklist_str()       — feature checklist block
      _required_files_str()  — file list block
      _deps_str()            — dependency list block
      _platform_context()    — pkg/platform/audience block
      _build_pipeline()      — pub get → analyze pipeline
      _flutter_arch_rules()  — Flutter 3.x architecture rules
      _zero_condition()      — safe p.zero_condition accessor
    """

    # ══════════════════════════════════════════════════════════
    # SHARED HELPERS
    # ══════════════════════════════════════════════════════════

    def _project_header(self, p: ProjectProfile) -> str:
        """
        Inject project location guard — prevents re-scaffold.
        Returns empty string if output_dir is not set.
        """
        output_dir = getattr(p, "output_dir", "") or ""
        if not output_dir:
            return ""
        return (
            "⚠️  PROJECT ALREADY SCAFFOLDED — DO NOT re-run "
            "flutter create / npm init / django-admin startproject.\n"
            f"📁 Work ONLY inside: {output_dir}\n"
            f"{'─' * 60}\n\n"
        )

    def _checklist_str(self, p: ProjectProfile) -> str:
        """Return formatted feature checklist from profile."""
        checklist = getattr(p, "checklist", []) or []
        if checklist:
            return "\n".join(f"   ✓ {c}" for c in checklist)
        return (
            "   ✓ All requested features implemented\n"
            "   ✓ Zero errors on validation\n"
            "   ✓ All files saved with write_code_to_file\n"
            "   ✓ ZERO flutter analyze errors\n"
            "   ✓ flutter test passes"
        )

    def _required_files_str(self, p: ProjectProfile) -> str:
        """Return formatted required file list from profile."""
        required_files = getattr(p, "required_files", []) or []
        if required_files:
            return "\n        ".join(required_files)
        return (
            "lib/main.dart\n"
            "        lib/app.dart\n"
            "        lib/core/theme.dart\n"
            "        lib/core/router.dart\n"
            "        lib/models/ (one file per model)\n"
            "        lib/providers/ (one file per domain)\n"
            "        lib/screens/ (one file per screen)\n"
            "        lib/widgets/ (reusable widgets)\n"
            "        lib/l10n/app_en.arb\n"
            "        pubspec.yaml\n"
            "        l10n.yaml\n"
            "        analysis_options.yaml\n"
            "        test/widget_test.dart"
        )

    def _deps_str(self, p: ProjectProfile, max_items: int = 10) -> str:
        """Return formatted dependency list from profile."""
        dependencies = getattr(p, "dependencies", []) or []
        if dependencies:
            return ", ".join(dependencies[:max_items])
        language = getattr(p, "language", "project") or "project"
        return f"{language} standard deps"

    def _zero_condition(self, p: ProjectProfile) -> str:
        """Return p.zero_condition safely with Flutter fallback."""
        return getattr(p, "zero_condition", "ZERO flutter analyze errors") or "ZERO flutter analyze errors"

    def _platform_context(self, p: ProjectProfile) -> str:
        """Return platform/audience/package context block."""
        pkg_name        = getattr(p, "package_name",    "my_app")          or "my_app"
        framework       = getattr(p, "framework",       "Flutter")         or "Flutter"
        language        = getattr(p, "language",        "Dart")            or "Dart"
        platform        = getattr(p, "platform",        "iOS + Android")   or "iOS + Android"
        target_audience = getattr(p, "target_audience", "general users")   or "general users"
        return (
            f"Package     : {pkg_name}\n"
            f"Framework   : {framework} 3.x\n"
            f"Language    : {language} 3.x\n"
            f"Platform    : {platform}\n"
            f"Audience    : {target_audience}\n"
        )

    def _build_pipeline(self, p: ProjectProfile) -> str:
        """Return standard build pipeline for the project framework."""
        framework = getattr(p, "framework", "Flutter") or "Flutter"
        if "flutter" in framework.lower():
            return (
                "BUILD PIPELINE (run in order — stop on any failure):\n"
                "  1. flutter pub get\n"
                "  2. flutter pub run build_runner build --delete-conflicting-outputs\n"
                "  3. flutter gen-l10n\n"
                "  4. flutter analyze  ← must return ZERO errors\n"
                "  5. flutter test     ← must pass\n"
            )
        install_cmd  = getattr(p, "install_cmd",  "install deps") or "install deps"
        validate_cmd = getattr(p, "validate_cmd", "validate")     or "validate"
        test_cmd     = getattr(p, "test_cmd",     "test")         or "test"
        return (
            "BUILD PIPELINE (run in order — stop on any failure):\n"
            f"  1. {install_cmd}\n"
            f"  2. {validate_cmd}  ← must return ZERO errors\n"
            f"  3. {test_cmd}      ← must pass\n"
        )

    def _flutter_arch_rules(self) -> str:
        """
        Flutter 3.x architecture rules injected into code/debug/review prompts.
        Central definition — all subclasses inherit this.
        """
        return (
            "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━\n"
            "FLUTTER 3.x ARCHITECTURE RULES — MANDATORY\n"
            "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━\n"
            "STATE    : Provider (ChangeNotifier) — MultiProvider at root\n"
            "NAV      : GoRouter only — NEVER Navigator.pushNamed\n"
            "STORAGE  : Hive — @HiveType/@HiveField on every model\n"
            "           part '*.g.dart' required in every model file\n"
            "           Hive.initFlutter() in main() before runApp()\n"
            "L10N     : flutter_localizations — all strings in ARB\n"
            "           generate: true in pubspec.yaml\n"
            "THEME    : ColorScheme only — NO accentColor/primarySwatch\n"
            "BUTTONS  : ElevatedButton.styleFrom(backgroundColor:)\n"
            "TEXT     : bodyMedium/titleMedium — NO bodyText1/bodyText2\n"
            "KEYS     : const Widget({super.key}) — NO Key? key old style\n"
            "MATH     : NEVER eval() — implement arithmetic natively\n"
            "PACKAGES : NEVER expression_parser or math_expressions\n"
            "PUBSPEC  : intl: any — NEVER pinned\n"
            "           generate: true always present\n"
            "ASYNC    : always check context.mounted after await\n"
            "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━\n"
        )

    # ══════════════════════════════════════════════════════════
    # TEMPLATE METHODS — override in subclasses
    # ══════════════════════════════════════════════════════════

    def research(self, request: str, p: ProjectProfile) -> str:
        """
        Technical research brief — consumed by planner_node.
        Covers dependencies, architecture, pitfalls, security, performance.
        """
        ctx = self._platform_context(p)
        return (
            "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━\n"
            "TECHNICAL RESEARCH BRIEF\n"
            "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━\n"
            f"{ctx}\n"
            f"REQUEST: {request}\n\n"
            "Produce a technical research brief covering ALL sections below.\n"
            "Be specific — no generic advice.\n\n"
            "SECTION 1 — DEPENDENCIES\n"
            "  Exact package names with recommended version constraints.\n"
            "  Explain WHY each dependency is needed.\n\n"
            "SECTION 2 — ARCHITECTURE\n"
            "  Recommended architecture pattern + reason.\n"
            "  State management approach.\n"
            "  Navigation pattern.\n"
            "  Data persistence strategy.\n\n"
            "SECTION 3 — KNOWN PITFALLS\n"
            "  Top 5 failure modes for this type of project.\n"
            "  How to avoid each one specifically.\n\n"
            "SECTION 4 — SECURITY\n"
            "  Input validation requirements.\n"
            "  Sensitive data handling.\n"
            "  API key / secret management.\n\n"
            "SECTION 5 — PERFORMANCE\n"
            "  Widget rebuild minimisation strategy.\n"
            "  List performance (ListView.builder).\n"
            "  Image / asset caching approach.\n\n"
            f"{self._flutter_arch_rules()}\n"
            "RULES:\n"
            "  - All 5 sections complete — no placeholder text\n"
            "  - Max 500 words total\n"
            "  - Specific to this project's stack and request\n\n"
            "✅ DONE WHEN: All 5 sections complete."
        )

    def plan(self, request: str, p: ProjectProfile) -> str:
        """
        Development plan — consumed by coder_node.
        Covers dependencies, file tree, module signatures, build order, quality checklist.
        """
        header    = self._project_header(p)
        ctx       = self._platform_context(p)
        required  = self._required_files_str(p)
        checklist = self._checklist_str(p)
        pipeline  = self._build_pipeline(p)
        arch      = self._flutter_arch_rules()
        return (
            f"{header}"
            "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━\n"
            "DEVELOPMENT PLAN\n"
            "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━\n"
            f"{ctx}\n"
            f"REQUEST: {request}\n\n"
            f"{arch}\n"
            "Produce a COMPLETE development plan covering ALL sections:\n\n"
            "SECTION 1 — DEPENDENCIES\n"
            "  Full pubspec.yaml dependencies block.\n"
            "  Include: flutter_localizations, provider, hive, hive_flutter,\n"
            "           go_router, intl: any\n"
            "  dev_dependencies: hive_generator, build_runner, flutter_lints\n\n"
            "SECTION 2 — FILE TREE\n"
            f"  Every file to create:\n        {required}\n\n"
            "SECTION 3 — MODULE SIGNATURES\n"
            "  For every class: name, extends/implements, file path.\n"
            "  For every method: signature, return type, purpose.\n"
            "  For every Hive model: typeId, fields with @HiveField indices.\n\n"
            "SECTION 4 — BUILD ORDER\n"
            "  Numbered sequence — dependencies before dependents.\n"
            "  Example: models → providers → router → screens → main\n\n"
            "SECTION 5 — QUALITY CHECKLIST\n"
            f"{checklist}\n\n"
            f"SECTION 6 — BUILD PIPELINE\n"
            f"  {pipeline}\n"
            "RULES:\n"
            "  - All 6 sections complete — no ambiguity\n"
            "  - Every file listed in SECTION 2 must appear in SECTION 3\n"
            "  - No placeholders — real class/method names only\n\n"
            "✅ DONE WHEN: All 6 sections complete."
        )

    def code(self, request: str, p: ProjectProfile, mode: str = "new") -> str:
        """
        Code generation prompt — consumed by coder_node.
        Steps: read plan → install deps → write files → validate → fix → security → confirm.
        """
        header      = self._project_header(p)
        ctx         = self._platform_context(p)
        checklist   = self._checklist_str(p)
        required    = self._required_files_str(p)
        arch        = self._flutter_arch_rules()
        pipeline    = self._build_pipeline(p)
        zero        = self._zero_condition(p)
        install_cmd = getattr(p, "install_cmd",  "flutter pub get") or "flutter pub get"
        validate_cmd= getattr(p, "validate_cmd", "flutter analyze") or "flutter analyze"
        mode_note   = (
            "MODE: FIX — do NOT re-scaffold. Read existing files first, then fix.\n"
            if mode in ("fix", "debug") else
            "MODE: NEW — scaffold full project from scratch.\n"
        )
        return (
            f"{header}"
            f"{mode_note}\n"
            "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━\n"
            "CODE GENERATION\n"
            "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━\n"
            f"{ctx}\n"
            f"REQUEST: {request}\n\n"
            f"{arch}\n"
            "EXECUTION STEPS — follow in order, stop on error:\n\n"
            "STEP 1 — READ PLAN\n"
            "  Read _planner_output.txt from project dir.\n"
            "  Understand every class, method, and file before writing.\n\n"
            "STEP 2 — INSTALL DEPENDENCIES\n"
            f"  Run: {install_cmd}\n"
            "  Verify pubspec.yaml has: generate: true, intl: any\n\n"
            "STEP 3 — WRITE ALL FILES IN BUILD ORDER\n"
            f"  Files to write:\n        {required}\n\n"
            "  For EACH file:\n"
            "    a. Write complete file — ZERO TODOs, ZERO placeholders\n"
            "    b. Verify: no eval(), no deprecated APIs\n"
            "    c. Verify: const constructors where possible\n"
            "    d. Verify: context.mounted check after every await\n\n"
            "STEP 4 — RUN BUILD PIPELINE\n"
            f"  {pipeline}\n"
            "STEP 5 — FIX ALL ERRORS\n"
            "  Read EVERY error line.\n"
            "  Trace to ROOT CAUSE — never patch symptoms.\n"
            "  Fix → re-run validate → repeat until ZERO errors.\n\n"
            "STEP 6 — SECURITY CHECK\n"
            "  • No hardcoded secrets, API keys, or passwords\n"
            "  • No HTTP — HTTPS only for all network calls\n"
            "  • No print() of sensitive data\n"
            "  • All user inputs validated before use\n\n"
            "STEP 7 — FINAL CONFIRM\n"
            f"  Run: {validate_cmd}\n"
            f"  Confirm: {zero}\n\n"
            "CHECKLIST:\n"
            f"{checklist}\n\n"
            "⛔ FORBIDDEN: stubs, TODOs, placeholders, eval(), expression_parser\n"
            f"✅ DONE WHEN: {zero} confirmed."
        )

    def debug(self, request: str, p: ProjectProfile) -> str:
        """
        Forensic debug prompt — consumed by debug_node.
        Steps: scan → capture errors → root-cause fix → verify → confirm.
        """
        header       = self._project_header(p)
        ctx          = self._platform_context(p)
        arch         = self._flutter_arch_rules()
        pipeline     = self._build_pipeline(p)
        zero         = self._zero_condition(p)
        validate_cmd = getattr(p, "validate_cmd", "flutter analyze") or "flutter analyze"
        return (
            f"{header}"
            "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━\n"
            "FORENSIC DEBUG\n"
            "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━\n"
            f"{ctx}\n"
            f"REQUEST: {request}\n\n"
            f"{arch}\n"
            "DEBUG PROTOCOL — execute in order:\n\n"
            "STEP 1 — MAP THE PROJECT\n"
            "  scan_project_directory → list all files.\n"
            "  Identify: which files exist vs which are missing.\n\n"
            "STEP 2 — CAPTURE ALL ERRORS\n"
            f"  Run: {validate_cmd}\n"
            "  Read EVERY error line — do not skip.\n"
            "  Group errors by: file, error type, line number.\n\n"
            "STEP 3 — FOR EACH ERROR GROUP:\n"
            "  a. read_code_file → find the ROOT CAUSE (not symptom)\n"
            "  b. Check against FLUTTER 3.x rules above\n"
            "  c. write_code_to_file → surgical fix (complete file, not patch)\n"
            f"  d. {validate_cmd} → verify this error is resolved\n"
            "  e. Do NOT introduce new errors while fixing\n\n"
            "STEP 4 — STAGNATION CHECK\n"
            "  If error count unchanged after 2 fix attempts:\n"
            "  → Rewrite the entire affected file from scratch\n"
            "  → Do NOT patch the same broken code repeatedly\n\n"
            "STEP 5 — RUN FULL BUILD PIPELINE\n"
            f"  {pipeline}\n"
            "STEP 6 — FINAL CONFIRM\n"
            f"  Run: {validate_cmd}\n"
            f"  Confirm: {zero}\n\n"
            "⛔ FORBIDDEN: guessing, patching without reading, partial fixes\n"
            "⛔ FORBIDDEN: eval(), expression_parser, any deprecated API\n"
            f"✅ DONE WHEN: {zero} confirmed."
        )

    def review(self, request: str, p: ProjectProfile) -> str:
        """
        Code review prompt — consumed by review_node.
        6-criteria scoring rubric with fix instructions.
        """
        ctx          = self._platform_context(p)
        arch         = self._flutter_arch_rules()
        validate_cmd = getattr(p, "validate_cmd", "flutter analyze") or "flutter analyze"
        lint_cmd     = getattr(p, "lint_cmd",     "flutter analyze") or "flutter analyze"
        zero         = self._zero_condition(p)
        return (
            "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━\n"
            "CODE REVIEW\n"
            "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━\n"
            f"{ctx}\n"
            f"ORIGINAL REQUEST: {request}\n\n"
            f"{arch}\n"
            "REVIEW SCORING RUBRIC (10 points total):\n\n"
            "CRITERION 1 — Feature Completeness (2 pts)\n"
            "  Every feature in the original request is implemented.\n"
            "  No stubs, no TODOs, no placeholder UI.\n\n"
            "CRITERION 2 — Flutter 3.x Compliance (2 pts)\n"
            "  All deprecated APIs replaced (see FLUTTER RULES above).\n"
            "  No eval(), no expression_parser.\n\n"
            "CRITERION 3 — Code Quality (2 pts)\n"
            f"  Run: {lint_cmd}\n"
            "  Zero lint warnings. Consistent naming. No dead code.\n\n"
            "CRITERION 4 — Architecture (2 pts)\n"
            "  Provider correctly scoped. GoRouter used throughout.\n"
            "  Hive models annotated. l10n ARB complete.\n\n"
            "CRITERION 5 — Security (1 pt)\n"
            "  No secrets in code. All inputs validated.\n"
            "  context.mounted checked after every await.\n\n"
            "CRITERION 6 — Performance (1 pt)\n"
            "  const constructors used. ListView.builder for lists.\n"
            "  No unnecessary rebuilds from setState.\n\n"
            "FOR EVERY ISSUE FOUND:\n"
            "  1. read_code_file → confirm the issue\n"
            "  2. write_code_to_file → fix it\n"
            f"  3. {validate_cmd} → verify resolved\n\n"
            "OUTPUT FORMAT:\n"
            "  Score: X/10\n"
            "  Issues fixed: [list]\n"
            "  Issues remaining: [list or 'None']\n"
            "  Recommendation: SHIP / DEBUG / REDESIGN\n\n"
            f"✅ DONE WHEN: Score >= 8/10 AND {zero}."
        )

    def test(self, request: str, p: ProjectProfile) -> str:
        """
        Testing prompt — consumed by tester_node.
        Covers widget tests, unit tests, golden tests.
        """
        header   = self._project_header(p)
        ctx      = self._platform_context(p)
        zero     = self._zero_condition(p)
        test_cmd = getattr(p, "test_cmd", "flutter test") or "flutter test"
        return (
            f"{header}"
            "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━\n"
            "TESTING\n"
            "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━\n"
            f"{ctx}\n"
            f"REQUEST: {request}\n\n"
            "TESTING PROTOCOL:\n\n"
            "STEP 1 — SCAN PROJECT\n"
            "  scan_project_directory → identify all providers, models, screens.\n\n"
            "STEP 2 — WRITE UNIT TESTS\n"
            "  test/unit/ — one test file per provider.\n"
            "  Cover: initial state, state transitions, edge cases.\n"
            "  Use: mockito or manual fakes — no real Hive in unit tests.\n\n"
            "STEP 3 — WRITE WIDGET TESTS\n"
            "  test/widget/ — one test file per screen.\n"
            "  Cover: renders correctly, user interactions, navigation.\n"
            "  Use: WidgetTester.pumpWidget with MultiProvider wrapper.\n\n"
            "STEP 4 — WRITE EDGE CASE TESTS\n"
            "  Empty state, null inputs, network errors, Hive read errors.\n\n"
            "STEP 5 — RUN TESTS\n"
            f"  Run: {test_cmd}\n"
            "  Fix ALL failures before proceeding.\n\n"
            "STEP 6 — COVERAGE CHECK\n"
            "  Run: flutter test --coverage\n"
            "  Target: >= 70% line coverage on providers.\n\n"
            f"✅ DONE WHEN: {test_cmd} — ALL tests pass."
        )

    def document(self, request: str, p: ProjectProfile) -> str:
        """
        Documentation prompt — consumed by doc_node.
        12-section README + CHANGELOG + API reference.
        """
        ctx      = self._platform_context(p)
        pipeline = self._build_pipeline(p)
        pkg_name = getattr(p, "package_name", "my_app") or "my_app"
        return (
            "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━\n"
            "DOCUMENTATION\n"
            "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━\n"
            f"{ctx}\n"
            f"REQUEST: {request}\n\n"
            "DOCUMENTATION STEPS:\n\n"
            "STEP 1 — SCAN PROJECT\n"
            "  scan_project_directory → read all key files.\n\n"
            "STEP 2 — READ SOURCE\n"
            "  read_multiple_files → lib/main.dart, pubspec.yaml, key screens.\n\n"
            f"STEP 3 — WRITE README.md for {pkg_name}\n"
            "  with ALL 12 sections:\n\n"
            "  §1  Project Overview — what it does, for whom, why\n"
            "  §2  Features — bulleted, specific to this app\n"
            "  §3  Screenshots — placeholder paths: assets/screenshots/\n"
            "  §4  Tech Stack — framework, packages, tools\n"
            "  §5  Requirements — Flutter SDK, Dart SDK, OS versions\n"
            "  §6  Installation — step-by-step from clone to run\n"
            f"       {pipeline}\n"
            "  §7  Usage — real examples with screenshots/code\n"
            "  §8  Project Structure — full file tree with descriptions\n"
            "  §9  Configuration — env vars, Hive boxes, l10n setup\n"
            "  §10 Troubleshooting — top 5 common issues + solutions\n"
            "  §11 Contributing — fork → branch → PR workflow\n"
            "  §12 License — MIT or as specified\n\n"
            "STEP 4 — WRITE CHANGELOG.md\n"
            "  Keep a Changelog format.\n"
            "  v1.0.0 — Initial release with all shipped features.\n\n"
            "STEP 5 — WRITE docs/API.md\n"
            "  All providers: public methods and fields.\n"
            "  All models: fields and constructors.\n"
            "  All screens: purpose and required parameters.\n\n"
            "⛔ FORBIDDEN: TODOs, placeholders, [INSERT X] left blank\n"
            "✅ DONE WHEN: README.md + CHANGELOG.md + docs/API.md saved."
        )

    def security(self, request: str, p: ProjectProfile) -> str:
        """
        Security audit prompt — NEW in v2.
        Consumed by security_node.
        """
        ctx          = self._platform_context(p)
        validate_cmd = getattr(p, "validate_cmd", "flutter analyze") or "flutter analyze"
        return (
            "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━\n"
            "SECURITY AUDIT\n"
            "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━\n"
            f"{ctx}\n"
            f"REQUEST: {request}\n\n"
            "SECURITY AUDIT PROTOCOL:\n\n"
            "STEP 1 — SCAN FOR SECRETS\n"
            "  Grep all .dart files for: password, apiKey, secret, token\n"
            "  Any hardcoded string >= 8 chars in these contexts → CRITICAL\n\n"
            "STEP 2 — INPUT VALIDATION\n"
            "  Every TextFormField must have a validator.\n"
            "  All user-facing inputs sanitised before use.\n\n"
            "STEP 3 — NETWORK SECURITY\n"
            "  No HTTP — HTTPS only for all URLs.\n"
            "  Certificate pinning if applicable.\n\n"
            "STEP 4 — DATA SECURITY\n"
            "  Sensitive data not stored in plaintext Hive boxes.\n"
            "  No print() statements logging sensitive data.\n\n"
            "STEP 5 — CONTEXT SAFETY\n"
            "  Every async operation checks context.mounted after await.\n"
            "  No BuildContext passed across async gaps without guard.\n\n"
            "STEP 6 — DEPENDENCY AUDIT\n"
            f"  Run: {validate_cmd}\n"
            "  Check: no deprecated packages with known CVEs.\n\n"
            "SCORING:\n"
            "  CRITICAL issues (score -3 each): hardcoded secrets, HTTP, eval()\n"
            "  HIGH issues (score -2 each): missing input validation, print() of data\n"
            "  MEDIUM issues (score -1 each): missing context.mounted\n\n"
            "FOR EVERY ISSUE: fix it with write_code_to_file.\n\n"
            "✅ DONE WHEN: Security score >= 8/10. Zero CRITICAL issues."
        )

    def marketing(self, request: str, p: ProjectProfile) -> str:
        """
        Marketing content prompt — NEW in v2.
        Delegates to marketing_node AI Content System conventions.
        Covers: X, YouTube, Instagram, LinkedIn, TikTok.
        """
        ctx      = self._platform_context(p)
        pkg_name = getattr(p, "package_name", "my_app") or "my_app"
        audience = getattr(p, "target_audience", "general users") or "general users"
        return (
            "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━\n"
            "MARKETING CONTENT GENERATION\n"
            "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━\n"
            f"{ctx}\n"
            f"REQUEST: {request}\n\n"
            "Generate a complete 5-platform launch content pack.\n"
            f"App: {pkg_name} | Audience: {audience}\n\n"
            "PLATFORM 1 — X (Twitter)\n"
            "  Launch thread (8 tweets)\n"
            "  5 standalone tweets\n"
            "  3 A/B hook variants\n\n"
            "PLATFORM 2 — YouTube\n"
            "  5 SEO-optimised title options\n"
            "  Full video script (Hook→Intro→Demo→CTA)\n"
            "  Description + tags + thumbnail concept\n\n"
            "PLATFORM 3 — Instagram\n"
            "  Feed post caption\n"
            "  7-slide carousel\n"
            "  30-second Reel script\n"
            "  5-story sequence\n\n"
            "PLATFORM 4 — LinkedIn\n"
            "  2 launch posts (different angles)\n"
            "  Article outline (6 sections)\n"
            "  Newsletter teaser\n\n"
            "PLATFORM 5 — TikTok\n"
            "  4 video scripts (Story/Tutorial/POV/List)\n"
            "  7-day posting schedule\n\n"
            "CONTENT RULES:\n"
            "  - Platform-native tone and format for each\n"
            "  - Hook in first 2 seconds/lines for every piece\n"
            "  - Real app name and real features throughout\n"
            "  - No 'game-changing', 'revolutionary', 'humbled'\n"
            "  - CTA on every piece\n\n"
            "✅ DONE WHEN: All 5 platforms complete. Zero placeholders."
        )
