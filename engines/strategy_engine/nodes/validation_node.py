# ============================================================
# engines/strategy_engine/nodes/validation_node.py — v3
#
# Changes from v2:
# 1.  BuildState "Variable not allowed in type expression" FIXED
#     Same fix as analyze_node v3: TYPE_CHECKING guard so Pylance
#     always resolves BuildState statically. At runtime, annotations
#     are lazy strings (from __future__ import annotations).
#
# 2.  switch_for_agent("validator") REMOVED from validation_node()
#     BUG: "validator" has no MODEL_PROFILES entry → fell back to
#          "general" (Qwen3-8B, 4.62 GB) and LOADED it unnecessarily.
#          Validation is 100% static — no LLM calls, no model needed.
#     FIX: call removed entirely.
#
# 3.  eject_after_agent("validator") REMOVED from finally block
#     BUG: ejected whatever model was currently loaded — could unload
#          a model belonging to a prior node mid-pipeline.
#     FIX: removed entirely.
#
# 4.  Duplicate ImportError in state import guard FIXED
#     Same pattern as analyze_node v3: importlib fallback + RuntimeError.
#
# All DART_RULES, FORBIDDEN_PATTERNS, and _fix_* helpers are
# identical to v2 — no logic changes to the validation pipeline.
# ============================================================
from __future__ import annotations

import os
import re
import sys
import traceback
from typing import TYPE_CHECKING

from engines.strategy_engine.nodes.router_node import release_agent_slot
from meta_orchestrator import state

# ── Project root on sys.path ──────────────────────────────────
_NODE_DIR     = os.path.dirname(os.path.abspath(__file__))
_ENGINE_DIR   = os.path.abspath(os.path.join(_NODE_DIR, ".."))
_PROJECT_ROOT = os.path.abspath(os.path.join(_ENGINE_DIR, "..", ".."))
_META_DIR     = os.path.join(_PROJECT_ROOT, "meta_orchestrator")

for _p in (_PROJECT_ROOT, _META_DIR):
    if _p not in sys.path:
        sys.path.insert(0, _p)


# ── Type-checking-only import (FIX v3) ───────────────────────
if TYPE_CHECKING:
    from meta_orchestrator.state import BuildState


# ── Runtime imports ───────────────────────────────────────────

try:
    from progress_display import NodeProgress
except ImportError:
    class NodeProgress:                          # noqa: E302
        def __init__(self, *a, **kw): pass
        def start(self): pass
        def stop(self, *a): pass

# FIX v3: genuine importlib fallback — was duplicate import in v2
try:
    from meta_orchestrator.state import compute_error_hash
except ImportError:
    try:
        import importlib.util as _ilu
        _spec = _ilu.spec_from_file_location(
            "meta_orchestrator.state",
            os.path.join(_META_DIR, "state.py"),
        )
        _mod = _ilu.module_from_spec(_spec)       # type: ignore[arg-type]
        _spec.loader.exec_module(_mod)            # type: ignore[union-attr]
        compute_error_hash = _mod.compute_error_hash
    except Exception as _e:
        raise RuntimeError(
            f"validation_node: cannot import compute_error_hash.\n"
            f"  Looked in: {_META_DIR}/state.py\n"
            f"  Error: {_e}"
        ) from _e

# switch/eject still imported for other nodes that may share this pattern
# but validation_node() itself MUST NOT call them (no model needed here)
try:
    from model_manager import switch_for_agent, eject_after_agent
    _MM_OK = True
except ImportError:
    _MM_OK = False
    def switch_for_agent(r): pass   # noqa
    def eject_after_agent(r): pass  # noqa

try:
    from engines.flutter_engine.pubspec_validator import full_preflight
    _PREFLIGHT_OK = True
except ImportError:
    try:
        from engines.flutter_engine.pubspec_validator import validate_and_fix as _vaf
        _PREFLIGHT_OK = False

        class _FakeResult:
            def __init__(self, ok, errors, log, pubspec_fixed):
                self.ok = ok; self.errors = errors
                self.log = log; self.pubspec_fixed = pubspec_fixed

        def full_preflight(p, **kw):
            fixed, reason = _vaf(p)
            return _FakeResult(ok=True, errors=[], log=[reason] if fixed else [], pubspec_fixed=fixed)
    except ImportError:
        _PREFLIGHT_OK = False
        def full_preflight(path, **kw):   # noqa
            return type("R", (), {
                "ok": True, "errors": [], "log": [],
                "pubspec_fixed": False, "l10n_fixed": False
            })()

try:
    from core.file_utils import build_summaries
    _SUMMARIES_OK = True
except ImportError:
    _SUMMARIES_OK = False
    def build_summaries(p): return {}   # noqa


def _log(msg: str) -> None:
    try:
        from core.utils import log_to_file
        log_to_file(msg)
    except Exception:
        pass


def _write_file(path: str, content: str) -> bool:
    """Write content to path safely. Returns True on success."""
    try:
        os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            f.write(content)
        return True
    except Exception as e:
        _log(f"validation_node write FAILED: {path} — {e}")
        return False


# ══════════════════════════════════════════════════════════════
# DART AUTO-FIX RULES
# ══════════════════════════════════════════════════════════════

DART_RULES: list[tuple[str, object, str, str]] = [

    # ── Deprecated button params ──────────────────────────────
    (
        r"(\.styleFrom\([^)]*)\bprimary\s*:",
        lambda m: m.group(0).replace("primary:", "backgroundColor:"),
        "ElevatedButton.styleFrom primary: → backgroundColor:",
        "WARNING",
    ),
    (
        r"(\.styleFrom\([^)]*)\bonPrimary\s*:",
        lambda m: m.group(0).replace("onPrimary:", "foregroundColor:"),
        "ElevatedButton.styleFrom onPrimary: → foregroundColor:",
        "WARNING",
    ),

    # ── Deprecated ThemeData fields ───────────────────────────
    (
        r"\baccentColor\s*:",
        "/* accentColor removed — use colorScheme.secondary: */",
        "accentColor → colorScheme.secondary",
        "CRITICAL",
    ),
    (
        r"\bprimaryColor\s*:",
        "/* primaryColor removed — use colorScheme.primary: */",
        "primaryColor → colorScheme.primary",
        "CRITICAL",
    ),
    (
        r"\bprimarySwatch\s*:",
        "/* primarySwatch removed — use colorScheme: */",
        "primarySwatch → colorScheme",
        "CRITICAL",
    ),
    (
        r"\bbackgroundColor\s*:\s*Theme\.of\(context\)\.backgroundColor",
        "backgroundColor: Theme.of(context).colorScheme.surface",
        "backgroundColor → colorScheme.surface",
        "WARNING",
    ),

    # ── Deprecated TextTheme fields ───────────────────────────
    (r"\b(textTheme\.bodyText1)\b",  "textTheme.bodyLarge",    "bodyText1 → bodyLarge",    "CRITICAL"),
    (r"\b(textTheme\.bodyText2)\b",  "textTheme.bodyMedium",   "bodyText2 → bodyMedium",   "CRITICAL"),
    (r"\b(textTheme\.subtitle1)\b",  "textTheme.titleMedium",  "subtitle1 → titleMedium",  "CRITICAL"),
    (r"\b(textTheme\.subtitle2)\b",  "textTheme.titleSmall",   "subtitle2 → titleSmall",   "CRITICAL"),
    (r"\b(textTheme\.headline6)\b",  "textTheme.titleLarge",   "headline6 → titleLarge",   "CRITICAL"),
    (r"\b(textTheme\.headline5)\b",  "textTheme.headlineMedium","headline5 → headlineMedium","CRITICAL"),
    (r"\b(textTheme\.caption)\b",    "textTheme.bodySmall",    "caption → bodySmall",      "CRITICAL"),
    (r"\b(textTheme\.button)\b",     "textTheme.labelLarge",   "button → labelLarge",      "CRITICAL"),
    (r"\b(textTheme\.overline)\b",   "textTheme.labelSmall",   "overline → labelSmall",    "CRITICAL"),

    # ── Old-style super key constructor ───────────────────────
    (
        r"(\w+)\(\s*\{\s*Key\?\s+key\s*\}\s*\)\s*:\s*super\(\s*key\s*:\s*key\s*\)",
        lambda m: f"{m.group(1)}({{super.key}})",
        "Key? key : super(key: key) → {super.key}",
        "WARNING",
    ),

    # ── WillPopScope deprecated ───────────────────────────────
    (r"\bWillPopScope\b", "PopScope", "WillPopScope → PopScope", "WARNING"),
]


# ══════════════════════════════════════════════════════════════
# FORBIDDEN PATTERNS
# ══════════════════════════════════════════════════════════════

FORBIDDEN_PATTERNS: list[tuple[str, str, str]] = [
    (r"\beval\s*\(",                          "eval() — implement arithmetic natively",           "CRITICAL"),
    (r"expression_parser|math_expressions",   "banned math package — implement natively",         "CRITICAL"),
    (r"throw\s+UnimplementedError",           "UnimplementedError — placeholder code not shipped","CRITICAL"),
    (r"//\s*TODO\b|//\s*FIXME\b|//\s*HACK\b","TODO/FIXME/HACK left in production code",          "CRITICAL"),
    (r"YOUR\s+CODE\s+HERE",                   "placeholder 'YOUR CODE HERE' not replaced",        "CRITICAL"),
    (r"password\s*=\s*['\"][^'\"]{4,}['\"]", "hardcoded password",                               "CRITICAL"),
    (r"apiKey\s*=\s*['\"][^'\"]{8,}['\"]",   "hardcoded API key",                                "CRITICAL"),
    (r"Navigator\.pushNamed\s*\(",            "Navigator.pushNamed — migrate to GoRouter",        "WARNING"),
    (r"\bprint\s*\(",                         "print() in production — use a logger",             "WARNING"),
    (r"\.then\(\s*\(_\)\s*=>",               "fire-and-forget .then() — await instead",          "WARNING"),
]


# ══════════════════════════════════════════════════════════════
# DART FILE COLLECTOR
# ══════════════════════════════════════════════════════════════

def _collect_dart_files(project: str) -> list[str]:
    result: list[str] = []
    skip  = {".dart_tool", "build", ".git", "__pycache__", ".idea"}
    for root, dirs, files in os.walk(project):
        dirs[:] = [d for d in dirs if d not in skip]
        for f in files:
            if f.endswith(".dart"):
                result.append(os.path.join(root, f))
    return result


# ══════════════════════════════════════════════════════════════
# AUTO-FIXERS
# ══════════════════════════════════════════════════════════════

def _fix_dart_files(
    project:  str,
    auto_fix: list[str],
    issues:   list[str],
) -> None:
    """Walk all .dart files — apply DART_RULES, flag FORBIDDEN_PATTERNS."""
    for fpath in _collect_dart_files(project):
        rel = os.path.relpath(fpath, project)
        try:
            with open(fpath, encoding="utf-8", errors="ignore") as f:
                code = f.read()
        except Exception:
            continue
        original = code

        for pattern, replacement, desc, severity in DART_RULES:
            if re.search(pattern, code, re.IGNORECASE):
                try:
                    if callable(replacement):
                        code = re.sub(pattern, replacement, code, flags=re.IGNORECASE)
                    else:
                        code = re.sub(pattern, str(replacement), code, flags=re.IGNORECASE)
                    auto_fix.append(f"  🔧 [{severity}] {rel}: {desc}")
                except Exception as e:
                    issues.append(f"  ⚠️  [{severity}] {rel}: auto-fix failed for '{desc}': {e}")

        for pattern, desc, severity in FORBIDDEN_PATTERNS:
            if re.search(pattern, code, re.IGNORECASE):
                issues.append(f"  ⚠️  [{severity}] {rel}: {desc}")

        if code != original:
            try:
                with open(fpath, "w", encoding="utf-8") as f:
                    f.write(code)
            except Exception as e:
                issues.append(f"  ⚠️  [WARNING] {rel}: write-back failed: {e}")


def _fix_imports(
    project:  str,
    auto_fix: list[str],
    issues:   list[str],
) -> None:
    """Remove duplicate import statements from every .dart file."""
    for fpath in _collect_dart_files(project):
        rel = os.path.relpath(fpath, project)
        try:
            with open(fpath, encoding="utf-8", errors="ignore") as f:
                lines = f.readlines()
        except Exception:
            continue

        seen_imports: set[str] = set()
        new_lines:    list[str] = []
        changed = False

        for line in lines:
            stripped = line.strip()
            if stripped.startswith("import "):
                if stripped in seen_imports:
                    changed = True
                    auto_fix.append(f"  🔧 [INFO] {rel}: removed duplicate import: {stripped}")
                    continue
                seen_imports.add(stripped)
            new_lines.append(line)

        if changed:
            try:
                with open(fpath, "w", encoding="utf-8") as f:
                    f.writelines(new_lines)
            except Exception as e:
                issues.append(f"  ⚠️  [WARNING] {rel}: import dedup write failed: {e}")


def _fix_pubspec(
    project:  str,
    auto_fix: list[str],
    issues:   list[str],
    pkg_name: str,
) -> None:
    """Validate and fix pubspec.yaml: generate:true, intl:any, dev_deps."""
    pubspec_path = os.path.join(project, "pubspec.yaml")
    if not os.path.exists(pubspec_path):
        issues.append("  ⚠️  [CRITICAL] pubspec.yaml missing — cannot validate")
        return

    try:
        with open(pubspec_path, encoding="utf-8") as f:
            content = f.read()
    except Exception as e:
        issues.append(f"  ⚠️  [CRITICAL] pubspec.yaml unreadable: {e}")
        return

    original = content
    changed  = False

    # generate: true
    if "generate: true" not in content:
        if "flutter:" in content:
            content = content.replace("flutter:", "flutter:\n  generate: true", 1)
            auto_fix.append("  🔧 [CRITICAL] pubspec.yaml: added generate: true")
            changed = True
        else:
            issues.append("  ⚠️  [CRITICAL] pubspec.yaml: missing flutter: section")

    # intl: any — remove pinned version
    if re.search(r"intl:\s*[\^~]?\d+\.\d+", content):
        content = re.sub(r"intl:\s*[\^~]?\d+[\d.]*", "intl: any", content)
        auto_fix.append("  🔧 [WARNING] pubspec.yaml: intl pinned → intl: any")
        changed = True

    # hive_generator in dev_dependencies
    if "hive:" in content and "hive_generator" not in content:
        if "dev_dependencies:" in content:
            content = content.replace(
                "dev_dependencies:", "dev_dependencies:\n  hive_generator: ^2.0.1", 1)
            auto_fix.append("  🔧 [WARNING] pubspec.yaml: added hive_generator to dev_dependencies")
            changed = True

    # build_runner in dev_dependencies
    if "hive:" in content and "build_runner" not in content:
        if "dev_dependencies:" in content:
            content = content.replace(
                "dev_dependencies:", "dev_dependencies:\n  build_runner: ^2.4.8", 1)
            auto_fix.append("  🔧 [WARNING] pubspec.yaml: added build_runner to dev_dependencies")
            changed = True

    # flutter_lints in dev_dependencies
    if "flutter_lints" not in content and "dev_dependencies:" in content:
        content = content.replace(
            "dev_dependencies:", "dev_dependencies:\n  flutter_lints: ^4.0.0", 1)
        auto_fix.append("  🔧 [INFO] pubspec.yaml: added flutter_lints to dev_dependencies")
        changed = True

    if changed and content != original:
        try:
            with open(pubspec_path, "w", encoding="utf-8") as f:
                f.write(content)
        except Exception as e:
            issues.append(f"  ⚠️  [CRITICAL] pubspec.yaml write failed: {e}")


def _fix_hive_models(
    project:  str,
    auto_fix: list[str],
    issues:   list[str],
) -> None:
    """Check every Hive model for @HiveType, @HiveField, and part '*.g.dart'."""
    models_dir = os.path.join(project, "lib", "models")
    if not os.path.isdir(models_dir):
        return

    for fname in os.listdir(models_dir):
        if not fname.endswith(".dart") or fname.endswith(".g.dart"):
            continue
        fpath = os.path.join(models_dir, fname)
        rel   = os.path.relpath(fpath, project)
        try:
            with open(fpath, encoding="utf-8", errors="ignore") as f:
                content = f.read()
        except Exception:
            continue

        if "@HiveType" not in content and "extends HiveObject" not in content:
            continue

        basename  = fname.replace(".dart", "")
        part_stmt = f"part '{basename}.g.dart';"
        changed   = False
        original  = content

        if part_stmt not in content:
            lines    = content.splitlines(keepends=True)
            last_imp = 0
            for i, line in enumerate(lines):
                if line.strip().startswith("import "):
                    last_imp = i
            lines.insert(last_imp + 1, f"\n{part_stmt}\n")
            content = "".join(lines)
            auto_fix.append(f"  🔧 [CRITICAL] {rel}: added missing {part_stmt}")
            changed = True

        if "@HiveType" not in content:
            issues.append(f"  ⚠️  [CRITICAL] {rel}: missing @HiveType(typeId: N) annotation")

        field_lines = [
            l.strip() for l in content.splitlines()
            if re.match(r"^\s+(final\s+|late\s+)?\w+\??\s+\w+\s*;", l)
            and "@HiveField" not in l
        ]
        if field_lines:
            issues.append(
                f"  ⚠️  [CRITICAL] {rel}: "
                f"{len(field_lines)} field(s) missing @HiveField annotation"
            )

        if changed and content != original:
            try:
                with open(fpath, "w", encoding="utf-8") as f:
                    f.write(content)
            except Exception as e:
                issues.append(f"  ⚠️  [WARNING] {rel}: write failed: {e}")


def _fix_l10n(
    project:  str,
    auto_fix: list[str],
    issues:   list[str],
    pkg_name: str,
) -> None:
    """Ensure l10n infrastructure: app_en.arb exists, l10n.yaml correct."""
    l10n_dir       = os.path.join(project, "lib", "l10n")
    arb_path       = os.path.join(l10n_dir, "app_en.arb")
    l10n_yaml_path = os.path.join(project, "l10n.yaml")

    if not os.path.exists(arb_path):
        default_arb = (
            '{\n'
            '  "@@locale": "en",\n'
            f'  "appTitle": "{pkg_name}",\n'
            '  "@appTitle": {\n'
            '    "description": "The application title"\n'
            '  }\n'
            '}\n'
        )
        if _write_file(arb_path, default_arb):
            auto_fix.append("  🔧 [WARNING] lib/l10n/app_en.arb: created with default appTitle key")
        else:
            issues.append("  ⚠️  [WARNING] lib/l10n/app_en.arb: missing and could not be created")
        return

    try:
        with open(arb_path, encoding="utf-8") as f:
            arb_content = f.read()
        keys = [k for k in re.findall(r'"(\w+)"\s*:', arb_content) if not k.startswith("@")]
        if not keys:
            issues.append("  ⚠️  [WARNING] lib/l10n/app_en.arb: no localisation keys found")
    except Exception:
        issues.append("  ⚠️  [WARNING] lib/l10n/app_en.arb: unreadable")

    if not os.path.exists(l10n_yaml_path):
        l10n_yaml = (
            "arb-dir: lib/l10n\n"
            "template-arb-file: app_en.arb\n"
            "output-localization-file: app_localizations.dart\n"
        )
        if _write_file(l10n_yaml_path, l10n_yaml):
            auto_fix.append("  🔧 [WARNING] l10n.yaml: created with default config")
        else:
            issues.append("  ⚠️  [WARNING] l10n.yaml: missing and could not be created")


def _fix_analysis_options(
    project:  str,
    auto_fix: list[str],
    issues:   list[str],
) -> None:
    """Write analysis_options.yaml if missing."""
    path = os.path.join(project, "analysis_options.yaml")
    if os.path.exists(path):
        return
    content = (
        "include: package:flutter_lints/flutter.yaml\n\n"
        "linter:\n"
        "  rules:\n"
        "    - avoid_print\n"
        "    - prefer_const_constructors\n"
        "    - prefer_const_declarations\n"
        "    - use_key_in_widget_constructors\n"
        "    - sized_box_for_whitespace\n"
        "    - avoid_unnecessary_containers\n"
    )
    if _write_file(path, content):
        auto_fix.append("  🔧 [INFO] analysis_options.yaml: created with flutter_lints config")
    else:
        issues.append("  ⚠️  [WARNING] analysis_options.yaml: missing and could not be created")


def _fix_main_dart(
    project:  str,
    auto_fix: list[str],
    issues:   list[str],
) -> None:
    """Validate lib/main.dart: runApp(), Hive.initFlutter(), async main."""
    main_path = os.path.join(project, "lib", "main.dart")
    if not os.path.exists(main_path):
        issues.append("  ⚠️  [CRITICAL] lib/main.dart: missing")
        return

    try:
        with open(main_path, encoding="utf-8", errors="ignore") as f:
            content = f.read()
    except Exception:
        return

    if "runApp(" not in content:
        issues.append("  ⚠️  [CRITICAL] lib/main.dart: missing runApp()")

    pubspec_path = os.path.join(project, "pubspec.yaml")
    has_hive = False
    if os.path.exists(pubspec_path):
        try:
            with open(pubspec_path, encoding="utf-8") as f:
                has_hive = "hive_flutter" in f.read()
        except Exception:
            pass

    if has_hive:
        if "Hive.initFlutter" not in content:
            issues.append("  ⚠️  [CRITICAL] lib/main.dart: hive_flutter present but Hive.initFlutter() missing")
        if "void main()" in content and "async" not in content.split("void main()")[0][-20:]:
            original = content
            content  = content.replace("void main()", "void main() async", 1)
            if content != original:
                try:
                    with open(main_path, "w", encoding="utf-8") as f:
                        f.write(content)
                    auto_fix.append("  🔧 [WARNING] lib/main.dart: main() → main() async for Hive init")
                except Exception:
                    pass


def _fix_test_file(
    project:  str,
    auto_fix: list[str],
    issues:   list[str],
    pkg_name: str,
) -> None:
    """Validate and fix test/widget_test.dart."""
    test_path = os.path.join(project, "test", "widget_test.dart")
    if not os.path.exists(test_path):
        default_test = (
            "import 'package:flutter_test/flutter_test.dart';\n"
            f"import 'package:{pkg_name}/main.dart';\n\n"
            "void main() {\n"
            "  testWidgets('App smoke test', (WidgetTester tester) async {\n"
            "    await tester.pumpWidget(const MyApp());\n"
            "    expect(find.byType(MyApp), findsOneWidget);\n"
            "  });\n"
            "}\n"
        )
        if _write_file(test_path, default_test):
            auto_fix.append("  🔧 [INFO] test/widget_test.dart: created default smoke test")
        return

    try:
        with open(test_path, encoding="utf-8", errors="ignore") as f:
            code = f.read()
    except Exception:
        return

    original = code
    code = re.sub(
        r"import\s+'package:[^/]+/main\.dart'",
        f"import 'package:{pkg_name}/main.dart'",
        code,
    )
    if "flutter_test" not in code:
        code = "import 'package:flutter_test/flutter_test.dart';\n" + code
        auto_fix.append("  🔧 [WARNING] test/widget_test.dart: added missing flutter_test import")
    if "MyHomePage()" in code and "MyApp" not in code:
        code = code.replace("MyHomePage()", "MyApp()")
        auto_fix.append("  🔧 [WARNING] test/widget_test.dart: MyHomePage() → MyApp()")
    code = re.sub(r"pumpWidget\(MyApp\(\)\)", "pumpWidget(const MyApp())", code)

    if code != original:
        try:
            with open(test_path, "w", encoding="utf-8") as f:
                f.write(code)
            auto_fix.append("  🔧 [INFO] test/widget_test.dart: patched")
        except Exception as e:
            issues.append(f"  ⚠️  [WARNING] test/widget_test.dart: write failed: {e}")


# ══════════════════════════════════════════════════════════════
# MAIN NODE
# ══════════════════════════════════════════════════════════════

def validation_node(state: BuildState) -> dict:
    from core.model_manager import release_agent_slot
    cfg        = state.get("agent_config")
    agent_name = cfg.agent_name if cfg else "validator"

    try:

        """
        LangGraph node: static validation + auto-fix pass.

        IMPORTANT: This node does NO LLM inference.
        It is 100% static — regex fixes, file I/O, pubspec checks.
        No model is loaded or ejected here.

        Pipeline:
        1.  Dart file scan       — apply DART_RULES auto-fixes
        2.  Forbidden patterns   — flag critical/warning patterns
        3.  Import dedup         — remove duplicate imports in .dart files
        4.  pubspec.yaml         — generate:true, intl:any, dev_deps
        5.  Hive models          — @HiveType, @HiveField, part '*.g.dart'
        6.  l10n                 — app_en.arb, l10n.yaml
        7.  analysis_options     — create if missing
        8.  lib/main.dart        — runApp(), Hive.initFlutter(), async main
        9.  test/widget_test     — fix imports, root widget, const
        10. full_preflight()     — pubspec_validator final check
        """
        # FIX v3: REMOVED switch_for_agent("validator")
        # "validator" has no MODEL_PROFILES entry — loading it wastes 4.62 GB RAM.
        # This node is 100% static. No LLM call. No model needed.

        prog = NodeProgress("validation", "static")
        prog.start()

        project   = state.get("output_dir") or state.get("project_path", "")
        iteration = int(state.get("iteration", 0))

        pkg_name = state.get("package_name", "")
        if not pkg_name:
            pkg_name = os.path.basename(project) or "my_app"

        required_files = state.get("required_files") or []

        _log(
            f"validation_node START | iter={iteration} pkg={pkg_name} "
            f"dir={project} required_files={len(required_files)}"
        )

        auto_fix: list[str] = []
        issues:   list[str] = []

        try:
            print("  🔍 Scanning .dart files...")
            _fix_dart_files(project, auto_fix, issues)

            print("  🔍 Removing duplicate imports...")
            _fix_imports(project, auto_fix, issues)

            print("  🔍 Validating pubspec.yaml...")
            _fix_pubspec(project, auto_fix, issues, pkg_name)

            print("  🔍 Checking Hive model annotations...")
            _fix_hive_models(project, auto_fix, issues)

            print("  🔍 Checking localisation files...")
            _fix_l10n(project, auto_fix, issues, pkg_name)

            print("  🔍 Checking analysis_options.yaml...")
            _fix_analysis_options(project, auto_fix, issues)

            print("  🔍 Validating lib/main.dart...")
            _fix_main_dart(project, auto_fix, issues)

            print("  🔍 Validating test/widget_test.dart...")
            _fix_test_file(project, auto_fix, issues, pkg_name)

            print("  🔍 Running full preflight check...")
            try:
                pf = full_preflight(project, required_files=required_files)
                for entry in pf.log:
                    auto_fix.append(f"  🔧 [preflight] {entry}")
                if not pf.ok:
                    for err in pf.errors:
                        issues.append(f"  ⚠️  [CRITICAL] preflight: {err}")
                if pf.pubspec_fixed:
                    auto_fix.append("  🔧 [preflight] pubspec.yaml fixed")
            except Exception as e:
                _log(f"validation_node preflight EXCEPTION: {e}")

            for line in auto_fix:
                print(line)
            for line in issues:
                print(line)

            critical_issues = [i for i in issues if "[CRITICAL]" in i]
            warn_issues     = [i for i in issues if "[WARNING]"  in i]
            n_fixes         = len(auto_fix)
            n_critical      = len(critical_issues)
            n_warn          = len(warn_issues)

            status_msg = f"✅ {n_fixes} fix(es), {n_critical} critical, {n_warn} warning(s)"
            color      = "green" if n_critical == 0 else "red"
            prog.stop(status_msg, color)

            _log(f"validation_node END | fixes={n_fixes} critical={n_critical} warnings={n_warn}")

            summaries = build_summaries(project) if _SUMMARIES_OK else {}

            return {
                "validation_fixes":    auto_fix,
                "validation_warnings": issues,
                "files_summary":       summaries,
                "files_written":       state.get("files_written", []),
                "errors":              critical_issues,
                "analyze_output":      state.get("analyze_output", ""),
                "error_hash":          compute_error_hash(critical_issues),
                "prev_error_hash":     state.get("error_hash", ""),
                "done":                False,
                "iteration":           iteration,
                "build_status":        "validated" if n_critical == 0 else "validation_errors",
                "framework_used":      f"LangGraph/validation-static (iter {iteration})",
                "package_name":        pkg_name,
            }

        except Exception as e:
            prog.stop(f"❌ Validation failed: {str(e)[:80]}", "red")
            _log(f"validation_node EXCEPTION:\n{traceback.format_exc()}")
            return {
                "validation_fixes":    auto_fix,
                "validation_warnings": issues + [str(e)],
                "files_summary":       state.get("files_summary", {}),
                "files_written":       state.get("files_written", []),
                "errors":              [str(e)],
                "analyze_output":      state.get("analyze_output", ""),
                "error_hash":          compute_error_hash([str(e)]),
                "prev_error_hash":     state.get("error_hash", ""),
                "done":                False,
                "iteration":           iteration,
                "build_status":        "validation_error",
                "framework_used":      state.get("framework_used", ""),
                "package_name":        pkg_name,
            }

        # FIX v3: REMOVED finally: eject_after_agent("validator")
        # Was ejecting whatever model was currently loaded — caused unexpected
        # model unloads mid-pipeline. No model is loaded here, so no eject needed.
    finally:
        release_agent_slot(agent_name)

__all__ = ["validation_node"]