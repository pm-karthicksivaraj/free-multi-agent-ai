# ============================================================
# templates/flutter.py — Flutter-Specific Prompts v4 "TURBO"
# Changes from v3:
# 1.  sys.path fixed — PROJECT ROOT (2 levels up), not implicit
#     FIX: v3 had no sys.path setup — cross-module imports failed
# 2.  All imports guarded with ImportError fallbacks
#     FIX: v3 hard imports crashed if modules unavailable
# 3.  All f"""...""" triple-quote blocks replaced with
#     parenthesised string concatenation — eliminates \n corruption
#     FIX: v3 raw multiline f-strings had invisible whitespace bugs
# 4.  All methods typed -> str
#     FIX: v3 had no return type annotations
# 5.  _flutter_arch_rules() added — wraps base._flutter_arch_rules()
#     with Flutter-specific additions (dot shorthand, ARB, l10n.yaml)
#     FIX: v3 FLUTTER_REVIEW_CHECKLIST was module-level constant
#     → now a method, consistent with other templates
# 6.  _build_pipeline() injected into all methods — standard pipeline
#     FIX: v3 had ad-hoc step listings, inconsistent across methods
# 7.  _platform_context() injected — pkg_name/framework/audience
#     FIX: v3 used only p.label/p.project_type — lost context
# 8.  research() rebuilt — 8 sections (was 6), adds:
#     §7 Performance considerations
#     §8 Export + distribution (APK/IPA/web/desktop)
# 9.  plan() rebuilt — 7 sections (was 5), adds:
#     §6 Security plan (Hive encryption, secure storage)
#     §7 Build pipeline (pub get → build_runner → gen-l10n → analyze)
# 10. code() rebuilt — 10 steps (was 9), adds:
#     Stagnation guard (step 9), mode-awareness (new vs fix)
#     Dot shorthand block + generate:true reminder preserved + expanded
# 11. debug() rebuilt — 8 steps (was 6), adds:
#     Stagnation guard, GoRouter patterns, Provider patterns
#     All v3 checklist items preserved + 8 new patterns
# 12. review() rebuilt — 6-criteria scoring rubric (was 4 categories)
#     FLUTTER_REVIEW_CHECKLIST items preserved + expanded to 20 checks
#     Now mirrors base.py review() structure
# 13. test() rebuilt — 7 steps (was 4), adds:
#     Golden tests, l10n tests, accessibility tests, coverage target
# 14. document() rebuilt — 12 sections (was 10), adds:
#     §11 Contributing, §12 License
#     Adds CHANGELOG.md + docs/ARCHITECTURE.md outputs
# 15. security() added — NEW dedicated Flutter security audit
# 16. marketing() added — NEW Flutter app marketing content
# 17. _project_header() improved — adds lib/ path guidance
#     FIX: v3 only mentioned output_dir, not lib/ subpath
# 18. _flutter_checklist() added — 20-item review checklist as method
#     FIX: v3 FLUTTER_REVIEW_CHECKLIST was a loose module constant
# ============================================================
from __future__ import annotations

import os
import sys

# ── Project root on sys.path ──────────────────────────────────
# This file: templates/flutter.py
# Root is 2 levels up (templates/ → project root)
_TEMPLATES_DIR = os.path.dirname(os.path.abspath(__file__))
_PROJECT_ROOT  = os.path.abspath(os.path.join(_TEMPLATES_DIR, ".."))
_META_DIR      = os.path.join(_PROJECT_ROOT, "meta_orchestrator")

for _p in (_PROJECT_ROOT, _META_DIR):
    if _p not in sys.path:
        sys.path.insert(0, _p)

# FIX: v3 hard imports crashed if modules unavailable
try:
    from templates.base import BaseTemplates
except ImportError:
    from base import BaseTemplates   # relative fallback

try:
    from project_detector import ProjectProfile
except ImportError:
    class ProjectProfile:                               # noqa: E302
        """Minimal fallback when project_detector is unavailable."""
        label:           str   = "Flutter App"
        project_type:    str   = "flutter"
        framework:       str   = "Provider"
        language:        str   = "Dart"
        package_name:    str   = "my_app"
        platform:        str   = "iOS + Android"
        target_audience: str   = "general users"
        output_dir:      str   = ""
        checklist:       list  = []
        required_files:  list  = []
        dependencies:    list  = []
        api_contract:    str   = ""
        database:        str   = "Hive"
        has_i18n:        bool  = True
        has_dark_mode:   bool  = True
        has_offline:     bool  = False
        has_auth:        bool  = False
        install_cmd:     str   = "flutter pub get"
        validate_cmd:    str   = "flutter analyze"
        zero_condition:  str   = "ZERO flutter analyze errors"
        test_cmd:        str   = "flutter test"
        lint_cmd:        str   = "flutter analyze"


# ══════════════════════════════════════════════════════════════
# FLUTTER TEMPLATES
# ══════════════════════════════════════════════════════════════

class FlutterTemplates(BaseTemplates):
    """
    Prompt templates for Flutter 3.x apps.

    Inherits shared helpers from BaseTemplates:
      _checklist_str(), _required_files_str(), _deps_str()
      _platform_context(), _build_pipeline(), _zero_condition()
      _flutter_arch_rules()

    Overrides:
      _project_header() — Flutter-specific re-scaffold guard

    Adds Flutter-specific helpers:
      _flutter_checklist()    — 20-item review checklist
      _flutter_arch_rules()   — extends base with dot-shorthand rule
      _feature_flags()        — detected feature flag summary block
    """

    # ══════════════════════════════════════════════════════════
    # FLUTTER-SPECIFIC HELPERS
    # ══════════════════════════════════════════════════════════

    def _project_header(self, p: ProjectProfile) -> str:
        """
        Flutter-specific header — blocks flutter create re-run.
        Extended from base: also shows lib/ subpath.
        """
        output_dir = getattr(p, "output_dir", "") or ""
        if not output_dir:
            return ""
        return (
            "⚠️  PROJECT ALREADY SCAFFOLDED — "
            "DO NOT run flutter create again!\n"
            f"📁 Work ONLY inside : {output_dir}\n"
            f"📁 All Dart files   : {output_dir}/lib/\n"
            f"📁 ARB files        : {output_dir}/lib/l10n/\n"
            f"📁 Tests            : {output_dir}/test/\n"
            f"{'─' * 60}\n\n"
        )

    def _feature_flags(self, p: ProjectProfile) -> str:
        """Return detected feature flag summary block."""
        framework   = getattr(p, "framework",    "Provider") or "Provider"
        database    = getattr(p, "database",     "Hive")     or "Hive"
        has_i18n    = getattr(p, "has_i18n",     False)
        has_dark    = getattr(p, "has_dark_mode", False)
        has_offline = getattr(p, "has_offline",  False)
        has_auth    = getattr(p, "has_auth",      False)
        return (
            f"  State management : {framework}\n"
            f"  Local storage    : {database}\n"
            f"  Localisation     : {'EN + VI ARB files' if has_i18n else 'None'}\n"
            f"  Dark mode        : {'Yes — ThemeMode.system' if has_dark else 'No'}\n"
            f"  Offline support  : {'Yes — Hive persistence' if has_offline else 'No'}\n"
            f"  Authentication   : {'Yes' if has_auth else 'No'}\n"
        )

    def _flutter_arch_rules(self) -> str:
        """
        Flutter 3.x architecture rules — extends base._flutter_arch_rules()
        with Flutter-specific additions.
        Injected into code(), debug(), review().
        """
        base = super()._flutter_arch_rules()
        return (
            f"{base}"
            "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━\n"
            "FLUTTER-SPECIFIC RULES — MANDATORY\n"
            "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━\n"
            "DOT SHORTHAND : NEVER use .fromSeed / .center / .start\n"
            "  ❌ colorScheme: ColorScheme.fromSeed(seedColor: .blue)\n"
            "  ✅ colorScheme: ColorScheme.fromSeed(seedColor: Colors.blue)\n"
            "  ❌ mainAxisAlignment: .center\n"
            "  ✅ mainAxisAlignment: MainAxisAlignment.center\n"
            "  Dot shorthands require Dart 3.7+ — NOT stable yet\n\n"
            "HIVE INIT ORDER:\n"
            "  1. await Hive.initFlutter()\n"
            "  2. Hive.registerAdapter(ModelAdapter()) — before openBox\n"
            "  3. await Hive.openBox<Model>('boxName')\n"
            "  ❌ NEVER openBox before registerAdapter\n"
            "  ❌ NEVER Hive encryption key < 32 bytes\n\n"
            "L10N RULES:\n"
            "  ✅ l10n.yaml in project ROOT (same level as pubspec.yaml)\n"
            "  ✅ app_en.arb: @@locale must be the FIRST key\n"
            "  ✅ app_vi.arb: @@locale must be the FIRST key\n"
            "  ✅ AppLocalizations imported in main.dart\n"
            "  ✅ localizationsDelegates in main.dart — NOT in pubspec.yaml\n"
            "  ❌ NEVER hardcoded user-visible strings in widget files\n\n"
            "PUBSPEC RULES:\n"
            "  ✅ intl: any — NEVER pin intl to a specific version\n"
            "  ✅ generate: true in flutter: section — for flutter gen-l10n\n"
            "  ✅ sdk: '>=3.0.0 <4.0.0'\n"
            "  ✅ cupertino_icons: ^1.0.8\n\n"
            "WIDGET LIFECYCLE:\n"
            "  ✅ TextEditingController disposed in dispose()\n"
            "  ✅ AnimationController disposed in dispose()\n"
            "  ✅ ScrollController disposed in dispose()\n"
            "  ✅ context.mounted checked after every await\n"
            "  ❌ NEVER use BuildContext across async gaps without guard\n\n"
            "SUPER KEY:\n"
            "  ✅ const MyWidget({super.key})\n"
            "  ❌ NEVER MyWidget({Key? key}) : super(key: key)\n"
            "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━\n"
        )

    def _flutter_checklist(self) -> str:
        """
        20-item Flutter review checklist.
        FIX v3: was a loose module constant — now a method.
        Injected into review() and debug().
        """
        return (
            "FLUTTER REVIEW CHECKLIST — ALL must pass:\n"
            "  □ No dot shorthand syntax (.fromSeed, .center, .start etc.)\n"
            "    → Full class names: ColorScheme.fromSeed(), MainAxisAlignment.center\n"
            "  □ All Hive model files have part '*.g.dart' statement\n"
            "  □ build_runner was run — all .g.dart files exist on disk\n"
            "  □ l10n.yaml exists in project root (same level as pubspec.yaml)\n"
            "  □ app_en.arb — @@locale is the FIRST key\n"
            "  □ app_vi.arb — @@locale is the FIRST key (if multi-lang)\n"
            "  □ AppLocalizations imported correctly in main.dart\n"
            "  □ localizationsDelegates set in MaterialApp — NOT in pubspec.yaml\n"
            "  □ No hardcoded user-visible strings — all via AppLocalizations\n"
            "  □ ThemeMode.system — full name, not dot shorthand\n"
            "  □ Hive.registerAdapter() called BEFORE Hive.openBox()\n"
            "  □ intl: any in pubspec.yaml — NOT pinned to specific version\n"
            "  □ generate: true in pubspec.yaml flutter: section\n"
            "  □ TextEditingController disposed in dispose()\n"
            "  □ AnimationController disposed in dispose()\n"
            "  □ context.mounted checked after every await gap\n"
            "  □ super.key constructor syntax — not old Key? key style\n"
            "  □ No debugPrint() of user data or sensitive values\n"
            "  □ GoRouter used throughout — no Navigator.pushNamed\n"
            "  □ MultiProvider at root in main() wrapping MaterialApp\n"
        )

    # ══════════════════════════════════════════════════════════
    # TEMPLATE METHODS
    # ══════════════════════════════════════════════════════════

    def research(self, request: str, p: ProjectProfile) -> str:
        """
        Technical research brief for Flutter apps — 8 sections.
        Consumed by planner_node.
        """
        ctx   = self._platform_context(p)
        deps  = self._deps_str(p)
        flags = self._feature_flags(p)
        label = getattr(p, "label", getattr(p, "project_type", "Flutter App"))
        return (
            "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━\n"
            "FLUTTER — TECHNICAL RESEARCH BRIEF\n"
            "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━\n"
            f"{ctx}\n"
            f"REQUEST: {request}\n"
            f"Project type: {label}\n\n"
            "Detected flags:\n"
            f"{flags}\n"
            "Produce a technical research brief covering ALL 8 sections.\n"
            "Real pub.dev package names and version constraints only.\n\n"
            "SECTION 1 — DEPENDENCIES\n"
            f"  Exact pub.dev versions for: {deps}\n"
            "  Format: package_name: ^x.y.z\n"
            "  ⚠️  intl: any — NEVER pin intl to a specific version\n"
            "  Separate runtime deps vs dev_dependencies.\n\n"
            "SECTION 2 — ARCHITECTURE\n"
            "  Recommended pattern: MVVM / Clean / BLoC — justify choice.\n"
            "  State management: Provider / Riverpod / Bloc — justify.\n"
            "  Navigation: GoRouter route structure.\n"
            "  Data layer: repository pattern + Hive boxes.\n\n"
            "SECTION 3 — FOLDER STRUCTURE\n"
            "  Every file under lib/ with purpose.\n"
            "  Include: models/, providers/, screens/, widgets/,\n"
            "           core/theme.dart, core/router.dart, l10n/\n\n"
            "SECTION 4 — NATIVE PLATFORM SETUP\n"
            "  AndroidManifest.xml: permissions required for this app.\n"
            "  Info.plist: keys required for this app (iOS).\n"
            "  Gradle: minSdkVersion, compileSdkVersion.\n\n"
            "SECTION 5 — COMMON PITFALLS\n"
            "  Top 5 failure modes for this feature set.\n"
            "  How to avoid each one specifically.\n\n"
            "SECTION 6 — SECURITY\n"
            "  Hive encryption: FlutterSecureStorage for encryption key.\n"
            "  Secure storage: flutter_secure_storage for tokens.\n"
            "  Network: HTTPS only, certificate pinning if needed.\n"
            "  No secrets in source code.\n\n"
            "SECTION 7 — PERFORMANCE\n"
            "  Widget rebuild minimisation: const constructors, selectors.\n"
            "  List performance: ListView.builder always.\n"
            "  Image caching: cached_network_image.\n"
            "  Build size: --split-debug-info, --obfuscate for release.\n\n"
            "SECTION 8 — EXPORT + DISTRIBUTION\n"
            "  Android: flutter build apk --release / appbundle.\n"
            "  iOS: flutter build ipa.\n"
            "  Web: flutter build web (if applicable).\n"
            "  CI/CD: GitHub Actions / Fastlane recommendation.\n\n"
            "RULES:\n"
            "  - All 8 sections complete — no placeholder text\n"
            "  - Max 600 words total\n"
            "  - Specific to this app's feature flags\n\n"
            "✅ DONE WHEN: All 8 sections complete with real pub.dev versions."
        )

    def plan(self, request: str, p: ProjectProfile) -> str:
        """
        Development plan for Flutter apps — 7 sections.
        Consumed by coder_node.
        """
        header    = self._project_header(p)
        ctx       = self._platform_context(p)
        required  = self._required_files_str(p)
        checklist = self._checklist_str(p)
        pipeline  = self._build_pipeline(p)
        flags     = self._feature_flags(p)
        label     = getattr(p, "label", getattr(p, "project_type", "Flutter App"))
        contract  = (getattr(p, "api_contract", "") or "")[:1000]
        return (
            f"{header}"
            "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━\n"
            "FLUTTER — DEVELOPMENT PLAN\n"
            "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━\n"
            f"{ctx}\n"
            f"REQUEST: {request}\n"
            f"Project type: {label}\n\n"
            "Detected flags:\n"
            f"{flags}\n"
            "Produce a COMPLETE development plan covering ALL 7 sections:\n\n"
            "SECTION 1 — PUBSPEC.YAML\n"
            "  Write COMPLETE pubspec.yaml content:\n"
            "    name, description, version\n"
            "    environment: sdk: '>=3.0.0 <4.0.0'\n"
            "    ALL dependencies with exact pub.dev versions\n"
            "    ⚠️  intl: any — NEVER pin intl to specific version\n"
            "    cupertino_icons: ^1.0.8\n"
            "    dev_dependencies:\n"
            "      build_runner: ^2.4.8\n"
            "      hive_generator: ^2.0.1\n"
            "      flutter_lints: ^4.0.0\n"
            "    flutter:\n"
            "      uses-material-design: true\n"
            "      generate: true        ← REQUIRED for flutter gen-l10n\n"
            "      assets: [...]\n\n"
            "SECTION 2 — FILE TREE\n"
            "  Every file to create (include l10n.yaml in root):\n"
            f"        {required}\n\n"
            "  Standard structure:\n"
            "    lib/main.dart                  — Hive init, MultiProvider, runApp\n"
            "    lib/app.dart                   — MaterialApp with GoRouter + l10n + theme\n"
            "    lib/core/theme.dart            — AppTheme light + dark ColorScheme\n"
            "    lib/core/router.dart           — GoRouter route definitions\n"
            "    lib/models/[name].dart         — Hive model + @HiveType/@HiveField\n"
            "    lib/models/[name].g.dart       — generated Hive adapter (build_runner)\n"
            "    lib/providers/[name].dart      — ChangeNotifier per domain\n"
            "    lib/screens/[name]_screen.dart — screen widgets\n"
            "    lib/widgets/[name]_widget.dart — reusable widgets\n"
            "    lib/l10n/app_en.arb            — English strings\n"
            "    lib/l10n/app_vi.arb            — Vietnamese strings\n"
            "    l10n.yaml                      — l10n config in project ROOT\n"
            "    pubspec.yaml                   — full deps\n"
            "    analysis_options.yaml          — flutter_lints\n"
            "    test/widget_test.dart          — smoke test\n\n"
            "SECTION 3 — CLASS SIGNATURES\n"
            "  Per file: class name, extends, constructor, all public methods.\n"
            "  Hive models: typeId, every @HiveField index.\n"
            "  Providers: every public getter, setter, method.\n"
            "  Screens: constructor params, child widgets.\n"
            + (f"\n  API CONTRACT:\n{contract}\n" if contract else "") +
            "\nSECTION 4 — BUILD ORDER\n"
            "  1. pubspec.yaml → flutter pub get\n"
            "  2. l10n.yaml + ARB files\n"
            "  3. Hive models (with @HiveType/@HiveField)\n"
            "  4. build_runner → .g.dart adapters\n"
            "  5. flutter gen-l10n → app_localizations.dart\n"
            "  6. core/theme.dart + core/router.dart\n"
            "  7. Providers (ChangeNotifier)\n"
            "  8. Screens + Widgets\n"
            "  9. main.dart + app.dart\n"
            "  10. analysis_options.yaml\n"
            "  11. test/widget_test.dart\n\n"
            "SECTION 5 — QUALITY CHECKLIST\n"
            f"{checklist}\n\n"
            "SECTION 6 — SECURITY PLAN\n"
            "  Hive encryption: list which boxes store sensitive data.\n"
            "  Secure storage: which tokens use flutter_secure_storage.\n"
            "  No secrets in source — all from environment or secure storage.\n"
            "  HTTPS only — no HTTP URLs anywhere.\n\n"
            "SECTION 7 — BUILD PIPELINE\n"
            f"  {pipeline}\n"
            "RULES:\n"
            "  - All 7 sections complete — no ambiguity\n"
            "  - Every file in SECTION 2 must have class signatures in SECTION 3\n"
            "  - generate: true and intl: any must appear in SECTION 1\n\n"
            "✅ DONE WHEN: All 7 sections complete."
        )

    def code(self, request: str, p: ProjectProfile, mode: str = "new") -> str:
        """
        Code generation prompt for Flutter apps — 10 steps.
        Consumed by coder_node.
        """
        header       = self._project_header(p)
        ctx          = self._platform_context(p)
        checklist    = self._checklist_str(p)
        required     = self._required_files_str(p)
        arch         = self._flutter_arch_rules()
        pipeline     = self._build_pipeline(p)
        zero         = self._zero_condition(p)
        label        = getattr(p, "label", getattr(p, "project_type", "Flutter App"))
        install_cmd  = getattr(p, "install_cmd",  "flutter pub get")     or "flutter pub get"
        validate_cmd = getattr(p, "validate_cmd", "flutter analyze")     or "flutter analyze"
        mode_note    = (
            "MODE: FIX — do NOT run flutter create. Read existing files first, then fix.\n"
            if mode in ("fix", "debug") else
            "MODE: NEW — scaffold complete Flutter app from scratch.\n"
        )
        return (
            f"{header}"
            f"{mode_note}\n"
            "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━\n"
            "FLUTTER — CODE GENERATION\n"
            "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━\n"
            f"{ctx}\n"
            f"REQUEST: {request}\n"
            f"Project type: {label}\n\n"
            f"{arch}\n"
            "EXECUTION STEPS — follow in order, stop on any failure:\n\n"
            "STEP 1 — READ PLAN\n"
            "  Read _planner_output.txt from project dir.\n"
            "  Understand every class, method, and file before writing.\n\n"
            "STEP 2 — WRITE PUBSPEC.YAML\n"
            "  write_code_to_file → pubspec.yaml\n"
            "  MUST contain:\n"
            "    name, description, version\n"
            "    sdk: '>=3.0.0 <4.0.0'\n"
            "    ALL deps with versions, intl: any (NOT pinned)\n"
            "    cupertino_icons: ^1.0.8\n"
            "    dev_dependencies: build_runner, hive_generator, flutter_lints\n"
            "    flutter: uses-material-design: true\n"
            "    flutter: generate: true  ← REQUIRED for flutter gen-l10n\n\n"
            "STEP 3 — INSTALL DEPENDENCIES\n"
            f"  Run: {install_cmd}\n"
            "  Read ALL output — fix version conflicts before continuing.\n\n"
            "STEP 4 — RUN BUILD_RUNNER\n"
            "  Run: flutter pub run build_runner build --delete-conflicting-outputs\n"
            "  Generates .g.dart Hive adapter files.\n"
            "  Do NOT continue until ALL .g.dart files exist on disk.\n\n"
            "STEP 5 — WRITE ANALYSIS_OPTIONS.YAML\n"
            "  write_code_to_file → analysis_options.yaml\n"
            "  include: package:flutter_lints/flutter.yaml\n\n"
            "STEP 6 — WRITE ALL FILES IN BUILD ORDER\n"
            f"  Files to write:\n        {required}\n\n"
            "  Include l10n.yaml in project ROOT with:\n"
            "    arb-dir: lib/l10n\n"
            "    template-arb-file: app_en.arb\n"
            "    output-localization-file: app_localizations.dart\n"
            "    output-class: AppLocalizations\n\n"
            "  ARB files MUST have @@locale as the FIRST key:\n"
            '    { "@@locale": "en", "appTitle": "My App" ... }\n\n'
            "  For EACH file:\n"
            "    a. write_code_to_file → complete file, ZERO stubs\n"
            f"   b. {validate_cmd} → check errors immediately\n"
            "    c. Fix any errors → re-validate\n\n"
            "STEP 7 — RUN FLUTTER GEN-L10N\n"
            "  Run AFTER writing l10n.yaml + ALL .arb files.\n"
            "  Run: flutter gen-l10n\n"
            "  Verify: lib/l10n/app_localizations.dart generated.\n\n"
            "STEP 8 — FULL VALIDATE\n"
            f"  Run: {validate_cmd}\n"
            "  Read EVERY error. Common Flutter errors and fixes:\n"
            "    'Undefined name Routes'          → missing import or constants file\n"
            "    'Target of URI doesnt exist'     → wrong file path in import\n"
            "    'Key? key is deprecated'         → use super.key\n"
            "    Hive key length error            → encryption key must be 32 bytes\n"
            "    'const on non-const widget'      → remove const keyword\n"
            "    dot shorthand error              → use full class name\n"
            "    'generate: true missing'         → add to pubspec flutter: section\n"
            "    'No AppLocalizations delegate'   → check localizationsDelegates\n\n"
            "STEP 9 — STAGNATION GUARD\n"
            "  If same error persists after 2 fix attempts:\n"
            "  → Rewrite the ENTIRE affected file from scratch\n"
            "  → Do NOT patch the same broken code repeatedly\n\n"
            "STEP 10 — SECURITY + FINAL CONFIRM\n"
            "  Security check:\n"
            "    • No hardcoded API keys, passwords, or tokens\n"
            "    • No HTTP:// URLs — HTTPS only\n"
            "    • No debugPrint() of user data\n"
            "    • Hive boxes encrypted if storing sensitive data\n"
            "    • context.mounted checked after every await\n"
            f"  Run: {validate_cmd}\n"
            f"  Confirm: {zero}\n\n"
            "QUALITY CHECKLIST — ALL must pass:\n"
            f"{checklist}\n\n"
            "⛔ FORBIDDEN: stubs, TODOs, dot shorthand, Navigator.pushNamed,\n"
            "             hardcoded strings, accentColor, primarySwatch\n"
            f"✅ DONE WHEN: {zero} confirmed. NOT before."
        )

    def debug(self, request: str, p: ProjectProfile) -> str:
        """
        Forensic debug prompt for Flutter apps — 8 steps.
        All v3 checklist items preserved + 8 new patterns.
        """
        header       = self._project_header(p)
        ctx          = self._platform_context(p)
        arch         = self._flutter_arch_rules()
        pipeline     = self._build_pipeline(p)
        zero         = self._zero_condition(p)
        checklist_md = self._flutter_checklist()
        label        = getattr(p, "label", getattr(p, "project_type", "Flutter App"))
        validate_cmd = getattr(p, "validate_cmd", "flutter analyze") or "flutter analyze"
        return (
            f"{header}"
            "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━\n"
            "FLUTTER — FORENSIC DEBUG\n"
            "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━\n"
            f"{ctx}\n"
            f"REQUEST: {request}\n"
            f"Project type: {label}\n\n"
            f"{arch}\n"
            "DEBUG PROTOCOL — execute in order:\n\n"
            "STEP 1 — MAP THE PROJECT\n"
            "  scan_project_directory → list all files.\n"
            "  Verify: pubspec.yaml exists, lib/ structure correct.\n"
            "  Verify: l10n.yaml in project ROOT (not in lib/).\n"
            "  Verify: .g.dart files exist for every Hive model.\n\n"
            "STEP 2 — CAPTURE ALL ERRORS\n"
            f"  Run: {validate_cmd}\n"
            "  Capture COMPLETE output — read every line.\n"
            "  Group errors by: file, error type, line number.\n\n"
            "STEP 3 — FOR EACH ERROR:\n"
            "  a. read_code_file → find ROOT CAUSE (not symptom)\n"
            "  b. Check against FLUTTER ARCHITECTURE RULES above\n"
            "  c. write_code_to_file → surgical fix (complete file)\n"
            f"  d. {validate_cmd} → verify this specific error resolved\n"
            "  e. Do NOT introduce new errors while fixing\n\n"
            "STEP 4 — FLUTTER BUG PATTERN CHECKLIST (verify each):\n\n"
            "  Syntax:\n"
            "    □ Dot shorthand (.fromSeed, .center, .start, .system)\n"
            "      → Replace with full class names always\n"
            "    □ Old super key: Key? key → use {super.key}\n"
            "    □ const on non-const widget → remove const keyword\n"
            "    □ Missing import → add correct package import\n"
            "    □ Null safety: missing ? or ! → add explicit null check\n\n"
            "  Hive:\n"
            "    □ .g.dart missing → run build_runner build\n"
            "    □ Adapter not registered → add Hive.registerAdapter()\n"
            "    □ registerAdapter called AFTER openBox → swap order\n"
            "    □ Hive.initFlutter() missing from main() → add it\n"
            "    □ Encryption key not 32 bytes exactly → fix length\n\n"
            "  Localisation:\n"
            "    □ AppLocalizations missing → run flutter gen-l10n\n"
            "    □ l10n.yaml missing → write to project root\n"
            "    □ ARB @@locale missing → add as FIRST key in .arb\n"
            "    □ intl version pinned → change to intl: any\n"
            "    □ generate: true missing → add to pubspec flutter: section\n"
            "    □ localizationsDelegates in pubspec → move to main.dart\n\n"
            "  State + Navigation:\n"
            "    □ Provider not registered → add to MultiProvider at root\n"
            "    □ Navigator.pushNamed → migrate to GoRouter\n"
            "    □ context.mounted missing after await → add guard\n"
            "    □ BuildContext used across async gap → fix with mounted check\n\n"
            "  Theme:\n"
            "    □ accentColor / primarySwatch / primaryColor → use ColorScheme\n"
            "    □ bodyText1/bodyText2 → bodyLarge/bodyMedium\n"
            "    □ subtitle1/subtitle2 → titleMedium/titleSmall\n\n"
            "STEP 5 — STAGNATION GUARD\n"
            "  If error count unchanged after 2 fix iterations:\n"
            "  → Rewrite the ENTIRE affected file from scratch\n"
            "  → Do NOT patch the same broken code repeatedly\n\n"
            "STEP 6 — REBUILD PIPELINE\n"
            f"  {pipeline}\n"
            "STEP 7 — CHECKLIST VERIFICATION\n"
            f"{checklist_md}\n"
            "STEP 8 — FINAL CONFIRM\n"
            f"  Run: {validate_cmd}\n"
            f"  Confirm: {zero}\n\n"
            "⛔ FORBIDDEN: guessing, patching without reading, partial fixes\n"
            "⛔ FORBIDDEN: dot shorthand, Navigator.pushNamed, accentColor\n"
            f"✅ DONE WHEN: {zero} confirmed. NOT before."
        )

    def review(self, request: str, p: ProjectProfile) -> str:
        """
        Code review for Flutter apps — 6-criteria scoring rubric.
        All v3 checklist items preserved + expanded to 20 checks.
        Mirrors base.py review() structure for consistency.
        """
        ctx          = self._platform_context(p)
        arch         = self._flutter_arch_rules()
        checklist_md = self._flutter_checklist()
        zero         = self._zero_condition(p)
        label        = getattr(p, "label", getattr(p, "project_type", "Flutter App"))
        validate_cmd = getattr(p, "validate_cmd", "flutter analyze") or "flutter analyze"
        lint_cmd     = getattr(p, "lint_cmd",     "flutter analyze") or "flutter analyze"
        return (
            "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━\n"
            "FLUTTER — CODE REVIEW\n"
            "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━\n"
            f"{ctx}\n"
            f"ORIGINAL REQUEST: {request}\n"
            f"Project type: {label}\n\n"
            f"{arch}\n"
            "REVIEW SCORING RUBRIC (10 points total):\n\n"
            "CRITERION 1 — Feature Completeness (2 pts)\n"
            f"  Every feature in: \"{request}\" is implemented.\n"
            "  No stubs, no TODOs, no placeholder UI.\n"
            "  Mark each: ✅ present | ❌ missing → fix immediately.\n\n"
            "CRITERION 2 — Flutter 3.x Compliance (2 pts)\n"
            "  No dot shorthand syntax anywhere.\n"
            "  No deprecated APIs: accentColor, primarySwatch, bodyText1/2.\n"
            "  super.key constructor syntax throughout.\n"
            "  context.mounted checked after every await.\n\n"
            "CRITERION 3 — Code Quality (2 pts)\n"
            f"  Run: {lint_cmd}\n"
            "  Zero lint warnings.\n"
            "  const constructors used everywhere possible.\n"
            "  All controllers disposed in dispose().\n"
            "  No dead code or commented-out blocks.\n\n"
            "CRITERION 4 — Architecture (2 pts)\n"
            "  MultiProvider at root — all providers registered.\n"
            "  GoRouter throughout — no Navigator.pushNamed.\n"
            "  All Hive models annotated + .g.dart files present.\n"
            "  l10n complete: l10n.yaml + ARB files + gen-l10n run.\n"
            "  No hardcoded user-visible strings.\n\n"
            "CRITERION 5 — Security (1 pt)\n"
            "  No secrets hardcoded in source.\n"
            "  Hive boxes encrypted for sensitive data.\n"
            "  No debugPrint() of user data.\n"
            "  HTTPS only for all network calls.\n\n"
            "CRITERION 6 — Performance (1 pt)\n"
            "  ListView.builder for all list widgets.\n"
            "  No unnecessary setState for cross-widget state.\n"
            "  Expensive operations not in build().\n"
            "  Images cached via cached_network_image.\n\n"
            "FOR EVERY ISSUE FOUND:\n"
            "  1. read_code_file → confirm the issue\n"
            "  2. write_code_to_file → fix it\n"
            f"  3. {validate_cmd} → verify resolved\n\n"
            f"{checklist_md}\n"
            "For each ❌ item → fix immediately with write_code_to_file.\n\n"
            "OUTPUT FORMAT:\n"
            "  Score: X/10\n"
            "  Issues fixed: [list]\n"
            "  Issues remaining: [list or 'None']\n"
            "  Recommendation: SHIP / DEBUG / REDESIGN\n\n"
            f"✅ DONE WHEN: Score >= 8/10 AND {zero}."
        )

    def test(self, request: str, p: ProjectProfile) -> str:
        """
        Testing prompt for Flutter apps — 7 steps.
        Adds golden tests, l10n tests, accessibility tests, coverage target.
        """
        header    = self._project_header(p)
        ctx       = self._platform_context(p)
        zero      = self._zero_condition(p)
        label     = getattr(p, "label", getattr(p, "project_type", "Flutter App"))
        test_cmd  = getattr(p, "test_cmd", "flutter test") or "flutter test"
        return (
            f"{header}"
            "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━\n"
            "FLUTTER — TESTING\n"
            "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━\n"
            f"{ctx}\n"
            f"REQUEST: {request}\n"
            f"Project type: {label}\n\n"
            "TESTING PROTOCOL:\n\n"
            "STEP 1 — SCAN PROJECT\n"
            "  scan_project_directory → understand lib/ structure.\n"
            "  Identify: every provider, model, screen, widget.\n\n"
            "STEP 2 — WRITE UNIT TESTS (test/unit/)\n"
            "  One test file per ChangeNotifier provider.\n"
            "  Cover:\n"
            "    - Initial state values are correct\n"
            "    - State transitions (add/update/delete)\n"
            "    - Edge cases: empty list, null inputs, errors\n"
            "  Use: Hive mock or MemoryFileSystem — no real Hive in unit tests.\n\n"
            "STEP 3 — WRITE WIDGET TESTS (test/widget/)\n"
            "  One test file per screen.\n"
            "  Use: WidgetTester.pumpWidget with MultiProvider wrapper.\n"
            "  Cover:\n"
            "    - Screen renders without error\n"
            "    - User interactions: tap, enter text, scroll\n"
            "    - Navigation: verify GoRouter pushes correct route\n"
            "    - Empty state: correct empty message shown\n"
            "    - Error state: correct error message shown\n\n"
            "STEP 4 — WRITE GOLDEN TESTS (test/golden/)\n"
            "  Capture UI snapshots for key screens.\n"
            "  Run: flutter test --update-goldens to generate baselines.\n"
            "  Verify light and dark theme renders correctly.\n\n"
            "STEP 5 — WRITE L10N TESTS\n"
            "  Verify all ARB keys resolve without missing translations.\n"
            "  Verify @@locale present in both app_en.arb and app_vi.arb.\n"
            "  Verify no hardcoded strings in widget files.\n\n"
            "STEP 6 — WRITE ACCESSIBILITY TESTS\n"
            "  Use: tester.pump() + SemanticsHandle.\n"
            "  Verify: all interactive widgets have semantic labels.\n"
            "  Verify: minimum tap target size (48x48).\n\n"
            "STEP 7 — RUN + COVERAGE\n"
            f"  Run: {test_cmd}\n"
            "  Fix ALL failures before proceeding.\n"
            "  Run: flutter test --coverage\n"
            "  Target: >= 70% line coverage on lib/providers/.\n\n"
            f"✅ DONE WHEN: {test_cmd} — ALL tests pass. NOT before."
        )

    def document(self, request: str, p: ProjectProfile) -> str:
        """
        Documentation for Flutter apps — 12-section README
        + CHANGELOG.md + docs/ARCHITECTURE.md.
        """
        ctx      = self._platform_context(p)
        pipeline = self._build_pipeline(p)
        flags    = self._feature_flags(p)
        label    = getattr(p, "label", getattr(p, "project_type", "Flutter App"))
        pkg_name = getattr(p, "package_name", "my_app") or "my_app"
        return (
            "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━\n"
            "FLUTTER — DOCUMENTATION\n"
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
            "  read_multiple_files → lib/main.dart, pubspec.yaml,\n"
            "                        lib/core/router.dart, lib/core/theme.dart.\n\n"
            f"STEP 3 — WRITE README.md for {pkg_name}\n"
            "  with ALL 12 sections:\n\n"
            "  §1  Project Overview — what the app does, for whom, why\n"
            "  §2  Features — bulleted list matching the original request\n"
            "  §3  Screenshots — placeholder paths: assets/screenshots/\n"
            "  §4  Tech Stack\n"
            "       - Flutter 3.x + Dart 3.x\n"
            "       - State: Provider (ChangeNotifier)\n"
            "       - Navigation: GoRouter\n"
            "       - Storage: Hive\n"
            "       - Localisation: flutter_localizations + ARB\n"
            "  §5  Requirements — Flutter SDK, Dart SDK, Android/iOS versions\n"
            "  §6  Installation\n"
            f"       git clone ... && cd {pkg_name}\n"
            f"       {pipeline}\n"
            "  §7  Usage — how to run, build for Android/iOS/web\n"
            "       flutter run\n"
            "       flutter build apk --release\n"
            "       flutter build ipa\n"
            "  §8  Project Structure — lib/ tree with descriptions\n"
            "  §9  Configuration\n"
            "       l10n.yaml — localisation config\n"
            "       Hive boxes — what each stores\n"
            "       ARB files — adding new translations\n"
            "  §10 Troubleshooting — top 5 Flutter-specific issues + fixes\n"
            "       (include: build_runner, gen-l10n, intl: any, dot shorthand)\n"
            "  §11 Contributing — fork → branch → PR workflow\n"
            "  §12 License — MIT\n\n"
            "STEP 4 — WRITE CHANGELOG.md\n"
            "  Keep a Changelog format.\n"
            "  v1.0.0 — Initial release with all shipped features.\n\n"
            "STEP 5 — WRITE docs/ARCHITECTURE.md\n"
            "  State management: provider graph diagram (text).\n"
            "  Navigation: GoRouter route map.\n"
            "  Data flow: UI → Provider → Repository → Hive.\n"
            "  How to add a new feature (step-by-step).\n\n"
            "⛔ FORBIDDEN: TODOs, placeholders, [INSERT X] left blank\n"
            "✅ DONE WHEN: README.md + CHANGELOG.md + docs/ARCHITECTURE.md saved."
        )

    def security(self, request: str, p: ProjectProfile) -> str:
        """
        Security audit for Flutter apps — NEW in v4.
        Flutter-specific: Hive encryption, token storage, network pinning.
        """
        ctx          = self._platform_context(p)
        label        = getattr(p, "label", getattr(p, "project_type", "Flutter App"))
        validate_cmd = getattr(p, "validate_cmd", "flutter analyze") or "flutter analyze"
        return (
            "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━\n"
            "FLUTTER — SECURITY AUDIT\n"
            "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━\n"
            f"{ctx}\n"
            f"REQUEST: {request}\n"
            f"Project type: {label}\n\n"
            "FLUTTER SECURITY AUDIT PROTOCOL:\n\n"
            "STEP 1 — SECRET SCAN\n"
            "  Grep all .dart files for: password, apiKey, secret, token, bearer\n"
            "  Any hardcoded string >= 8 chars in these contexts → CRITICAL\n"
            "  Secrets must be: flutter_secure_storage / .env / platform keychain\n\n"
            "STEP 2 — HIVE ENCRYPTION\n"
            "  Verify: boxes storing sensitive data use encryptionCipher\n"
            "  Verify: encryption key generated with Hive.generateSecureKey()\n"
            "  Verify: encryption key stored in flutter_secure_storage (not Hive)\n"
            "  Verify: encryption key is exactly 32 bytes\n\n"
            "STEP 3 — NETWORK SECURITY\n"
            "  Grep for: http:// URLs → CRITICAL (must be https://)\n"
            "  Verify: no certificate verification disabled\n"
            "  Verify: timeout set on all HTTP calls\n"
            "  Check: certificate pinning if app handles financial data\n\n"
            "STEP 4 — INPUT VALIDATION\n"
            "  Every TextFormField must have a validator.\n"
            "  All user inputs sanitised before storage or network call.\n"
            "  No SQL injection risk if using sqflite.\n\n"
            "STEP 5 — CONTEXT SAFETY\n"
            "  Every async method: context.mounted check after await.\n"
            "  No BuildContext stored in Provider — causes memory leaks.\n\n"
            "STEP 6 — DATA EXPOSURE\n"
            "  No debugPrint() of user data, tokens, or PII.\n"
            "  Release builds: --obfuscate --split-debug-info.\n"
            "  No sensitive data in log files.\n\n"
            "SCORING:\n"
            "  CRITICAL (-3): hardcoded secrets, HTTP URLs, unencrypted sensitive Hive\n"
            "  HIGH (-2): missing input validation, debugPrint of user data\n"
            "  MEDIUM (-1): missing context.mounted, no request timeout\n\n"
            "FOR EVERY ISSUE: fix it with write_code_to_file.\n\n"
            f"Run: {validate_cmd} → confirm zero analyze errors after fixes.\n\n"
            "✅ DONE WHEN: Security score >= 8/10. Zero CRITICAL issues."
        )

    def marketing(self, request: str, p: ProjectProfile) -> str:
        """
        Marketing content for Flutter apps — NEW in v4.
        Mobile-app-targeted: App Store, Play Store, X, YouTube, ProductHunt.
        """
        ctx      = self._platform_context(p)
        label    = getattr(p, "label", getattr(p, "project_type", "Flutter App"))
        pkg_name = getattr(p, "package_name", "my_app") or "my_app"
        audience = getattr(p, "target_audience", "general users") or "general users"
        return (
            "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━\n"
            "FLUTTER — MARKETING CONTENT\n"
            "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━\n"
            f"{ctx}\n"
            f"REQUEST: {request}\n"
            f"Project type: {label} | Audience: {audience}\n\n"
            "Generate a complete mobile app launch content pack.\n\n"
            "PLATFORM 1 — App Store Listing\n"
            "  App Name (30 chars max)\n"
            "  Subtitle (30 chars max)\n"
            "  Description (4000 chars max) — features, benefits, CTA\n"
            "  Keywords (100 chars, comma-separated)\n"
            "  5 screenshot captions (one per screen)\n\n"
            "PLATFORM 2 — Google Play Store Listing\n"
            "  Short Description (80 chars)\n"
            "  Full Description (4000 chars)\n"
            "  Feature graphic concept\n"
            "  Tags: 5 relevant Play Store tags\n\n"
            "PLATFORM 3 — Product Hunt Launch\n"
            "  Tagline (< 60 chars)\n"
            "  Description (260 chars)\n"
            "  5 feature bullets\n"
            "  Maker's first comment\n\n"
            "PLATFORM 4 — X (Twitter) Launch Thread\n"
            "  Thread (7 tweets): hook → problem → solution → features → \n"
            "                     demo → download → CTA\n"
            "  3 standalone viral-optimised posts\n"
            "  3 A/B hook variants\n\n"
            "PLATFORM 5 — YouTube App Demo Script\n"
            "  3 title options (SEO optimised for app category)\n"
            "  Script: Hook (15s) → Problem (30s) → App demo (90s) →\n"
            "          Features walkthrough (60s) → Download CTA (15s)\n"
            "  Description + tags + thumbnail concept\n\n"
            "CONTENT RULES:\n"
            f"  - Real app name ({pkg_name}) throughout — no placeholders\n"
            f"  - Real features from: {request}\n"
            "  - Platform-native tone for each store/platform\n"
            "  - Benefit-first language — not feature-first\n"
            "  - CTA with download link placeholder on every piece\n\n"
            "✅ DONE WHEN: All 5 platforms complete. Zero placeholders."
        )
