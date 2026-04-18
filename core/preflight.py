# ============================================================
# core/preflight.py — Flutter project preflight checks
#
# Phase 3 — catches every failure pattern seen in build logs
# before the agent pipeline even starts.
#
# Returns PreflightResult with CRITICAL / WARNING issues.
# CRITICAL issues block execution.
# WARNING issues are logged but don't block.
# ============================================================
from __future__ import annotations

import json
import os
import re
from dataclasses import dataclass, field
from enum import Enum
from pathlib import Path
from typing import Optional

import yaml


class Severity(str, Enum):
    CRITICAL = "CRITICAL"
    WARNING  = "WARNING"
    INFO     = "INFO"


@dataclass
class Issue:
    severity: Severity
    code:     str
    message:  str
    file:     Optional[str] = None
    line:     Optional[int] = None
    fix:      Optional[str] = None

    def __str__(self) -> str:
        loc = f" [{self.file}:{self.line}]" if self.file else ""
        return f"[{self.severity.value}] {self.code}{loc}: {self.message}"


@dataclass
class PreflightResult:
    project_dir: str
    issues:      list[Issue] = field(default_factory=list)

    @property
    def criticals(self) -> list[Issue]:
        return [i for i in self.issues if i.severity == Severity.CRITICAL]

    @property
    def warnings(self) -> list[Issue]:
        return [i for i in self.issues if i.severity == Severity.WARNING]

    @property
    def passed(self) -> bool:
        return len(self.criticals) == 0

    def summary(self) -> str:
        lines = [
            f"Preflight {'✅ PASSED' if self.passed else '❌ BLOCKED'} "
            f"— {len(self.criticals)} critical, {len(self.warnings)} warnings"
        ]
        for issue in self.issues:
            lines.append(f"  {issue}")
        return "\n".join(lines)


# ── Request intent helpers ────────────────────────────────────

def _needs_l10n(request: str) -> bool:
    """Return True ONLY when the user explicitly requested localisation."""
    req = (request or "").lower()
    return any(k in req for k in (
        "l10n", "localiz", "language support", "i18n", "arb", "intl",
        "vietnamese", "multilingual", "multi-language", "multi language",
        "english and viet", "en+vi", "en + vi",
    ))


def _needs_vietnamese(request: str) -> bool:
    """Return True only when Vietnamese is explicitly requested."""
    req = (request or "").lower()
    return any(k in req for k in (
        "vietnamese", "tiếng việt", "en+vi", "en + vi",
        "english and viet", "viet",
    ))


# ── Individual checks ─────────────────────────────────────────

def _check_pubspec(
    root: Path,
    issues: list[Issue],
    request: str = "",
) -> Optional[dict]:
    """Validate pubspec.yaml exists and has required fields."""
    pubspec_path = root / "pubspec.yaml"
    if not pubspec_path.exists():
        issues.append(Issue(
            Severity.CRITICAL, "NO_PUBSPEC",
            "pubspec.yaml not found at project root.",
            fix="Run `flutter create .` or write pubspec.yaml manually.",
        ))
        return None

    try:
        with open(pubspec_path, encoding="utf-8") as f:
            data = yaml.safe_load(f) or {}
    except Exception as exc:
        issues.append(Issue(
            Severity.CRITICAL, "PUBSPEC_PARSE_ERROR",
            f"Cannot parse pubspec.yaml: {exc}",
            file="pubspec.yaml",
        ))
        return None

    # generate: true only required when l10n was requested
    if _needs_l10n(request):
        flutter_section = data.get("flutter", {}) or {}
        if not flutter_section.get("generate"):
            issues.append(Issue(
                Severity.CRITICAL, "GENERATE_TRUE_MISSING",
                "`generate: true` missing from flutter: section in pubspec.yaml.",
                file="pubspec.yaml",
                fix="Add `generate: true` under the `flutter:` key.",
            ))

        deps = data.get("dependencies", {}) or {}
        intl = deps.get("intl")
        if intl and intl != "any" and isinstance(intl, str) and re.match(r"[\^=]?\d", intl):
            issues.append(Issue(
                Severity.WARNING, "INTL_PINNED",
                f"intl is pinned to '{intl}' — use `intl: any` to avoid version conflicts.",
                file="pubspec.yaml",
                fix="Change to `intl: any` in dependencies.",
            ))

    sdk_env = (data.get("environment") or {}).get("sdk", "")
    if sdk_env and not re.search(r"[<>]", sdk_env):
        issues.append(Issue(
            Severity.WARNING, "SDK_NO_UPPER_BOUND",
            f"sdk constraint '{sdk_env}' has no upper bound. Use '>=3.0.0 <4.0.0'.",
            file="pubspec.yaml",
        ))

    return data


def _check_l10n(
    root: Path,
    pubspec: Optional[dict],
    issues: list[Issue],
    request: str = "",
) -> None:
    """
    Validate l10n.yaml and ARB files.
    Skipped entirely when localisation was not requested.
    app_vi.arb is only checked when Vietnamese was explicitly requested.
    """
    if not _needs_l10n(request):
        return

    l10n_path = root / "l10n.yaml"
    if not l10n_path.exists():
        issues.append(Issue(
            Severity.CRITICAL, "L10N_YAML_MISSING",
            "l10n.yaml not found at project root (must NOT be inside lib/).",
            fix="Write l10n.yaml to project root with arb-dir: lib/l10n.",
        ))
        return

    try:
        with open(l10n_path, encoding="utf-8") as f:
            l10n = yaml.safe_load(f) or {}
    except Exception as exc:
        issues.append(Issue(
            Severity.CRITICAL, "L10N_PARSE_ERROR",
            f"Cannot parse l10n.yaml: {exc}",
            file="l10n.yaml",
        ))
        return

    arb_dir_rel = l10n.get("arb-dir", "lib/l10n")
    arb_dir = root / arb_dir_rel
    template_arb = l10n.get("template-arb-file", "app_en.arb")
    en_arb = arb_dir / template_arb

    # Always check app_en.arb when l10n is requested
    arb_pairs = [(en_arb, "EN")]

    # Only check app_vi.arb when Vietnamese was explicitly requested
    if _needs_vietnamese(request):
        vi_arb = arb_dir / "app_vi.arb"
        arb_pairs.append((vi_arb, "VI"))

    for arb_path, lang in arb_pairs:
        if not arb_path.exists():
            issues.append(Issue(
                Severity.CRITICAL, f"ARB_{lang}_MISSING",
                f"{arb_path.name} not found in {arb_dir_rel}/.",
                fix=f"Create {arb_path.name} with @@locale as the FIRST key.",
            ))
            continue
        try:
            with open(arb_path, encoding="utf-8") as f:
                arb_content = f.read().strip()
            arb_data = json.loads(arb_content)
            keys = list(arb_data.keys())
            if keys and keys[0] != "@@locale":
                issues.append(Issue(
                    Severity.CRITICAL, f"ARB_{lang}_LOCALE_NOT_FIRST",
                    f"{arb_path.name}: first key is '{keys[0]}', must be '@@locale'.",
                    file=str(arb_path.relative_to(root)),
                    fix="Move @@locale to be the very first key in the ARB file.",
                ))
        except json.JSONDecodeError as exc:
            issues.append(Issue(
                Severity.CRITICAL, f"ARB_{lang}_PARSE_ERROR",
                f"Cannot parse {arb_path.name}: {exc}",
                file=str(arb_path.relative_to(root)),
            ))

    # Warn if l10n.yaml is also found inside lib/
    lib_l10n = root / "lib" / "l10n.yaml"
    if lib_l10n.exists():
        issues.append(Issue(
            Severity.WARNING, "L10N_YAML_WRONG_LOCATION",
            "l10n.yaml found inside lib/ — this is ignored by flutter gen-l10n.",
            fix="Delete lib/l10n.yaml; keep only root-level l10n.yaml.",
        ))


def _check_hive_models(root: Path, issues: list[Issue]) -> None:
    """Verify every Hive model file has a corresponding .g.dart."""
    lib_dir = root / "lib"
    if not lib_dir.exists():
        return

    for dart_file in lib_dir.rglob("*.dart"):
        try:
            content = dart_file.read_text(encoding="utf-8")
        except Exception:
            continue

        if "@HiveType" not in content:
            continue

        g_dart = dart_file.with_suffix(".g.dart")
        if not g_dart.exists():
            issues.append(Issue(
                Severity.CRITICAL, "HIVE_G_DART_MISSING",
                f"Hive model found but {g_dart.name} does not exist.",
                file=str(dart_file.relative_to(root)),
                fix="Run `flutter pub run build_runner build --delete-conflicting-outputs`.",
            ))

        if f"part '{dart_file.stem}.g.dart'" not in content:
            issues.append(Issue(
                Severity.CRITICAL, "HIVE_PART_MISSING",
                f"Missing `part '{dart_file.stem}.g.dart';` in Hive model.",
                file=str(dart_file.relative_to(root)),
                fix=f"Add `part '{dart_file.stem}.g.dart';` at top of file.",
            ))


def _check_dot_shorthand(root: Path, issues: list[Issue]) -> None:
    """Detect Dart dot-shorthand syntax that breaks on Dart < 3.7."""
    lib_dir = root / "lib"
    if not lib_dir.exists():
        return

    PATTERNS = [
        (r":\s*\.fromSeed\b",   "DOT_SHORTHAND_FROMSEED",  "Use ColorScheme.fromSeed(...)"),
        (r":\s*\.center\b",     "DOT_SHORTHAND_CENTER",    "Use MainAxisAlignment.center or CrossAxisAlignment.center"),
        (r":\s*\.start\b",      "DOT_SHORTHAND_START",     "Use CrossAxisAlignment.start or MainAxisAlignment.start"),
        (r":\s*\.end\b",        "DOT_SHORTHAND_END",       "Use CrossAxisAlignment.end"),
        (r":\s*\.system\b",     "DOT_SHORTHAND_SYSTEM",    "Use ThemeMode.system"),
        (r":\s*\.light\b",      "DOT_SHORTHAND_LIGHT",     "Use ThemeMode.light or Brightness.light"),
        (r":\s*\.dark\b",       "DOT_SHORTHAND_DARK",      "Use ThemeMode.dark or Brightness.dark"),
        (r":\s*\.blue\b",       "DOT_SHORTHAND_BLUE",      "Use Colors.blue"),
        (r":\s*\.white\b",      "DOT_SHORTHAND_WHITE",     "Use Colors.white"),
        (r":\s*\.black\b",      "DOT_SHORTHAND_BLACK",     "Use Colors.black"),
        (r":\s*\.left\b",       "DOT_SHORTHAND_LEFT",      "Use TextAlign.left"),
        (r":\s*\.right\b",      "DOT_SHORTHAND_RIGHT",     "Use TextAlign.right"),
    ]
    compiled = [(re.compile(p), code, fix) for p, code, fix in PATTERNS]

    for dart_file in lib_dir.rglob("*.dart"):
        try:
            lines = dart_file.read_text(encoding="utf-8").splitlines()
        except Exception:
            continue
        for lineno, line in enumerate(lines, 1):
            for pattern, code, fix in compiled:
                if pattern.search(line):
                    issues.append(Issue(
                        Severity.CRITICAL, code,
                        f"Dot shorthand detected: `{line.strip()}`",
                        file=str(dart_file.relative_to(root)),
                        line=lineno,
                        fix=fix,
                    ))


def _check_deprecated_apis(root: Path, issues: list[Issue]) -> None:
    """Detect deprecated Flutter APIs."""
    lib_dir = root / "lib"
    if not lib_dir.exists():
        return

    DEPRECATED = [
        (r"\baccent[Cc]olor\b",      "DEPRECATED_ACCENT_COLOR",    "Use ColorScheme instead of accentColor."),
        (r"\bprimary[Ss]watch\b",    "DEPRECATED_PRIMARY_SWATCH",  "Use ColorScheme.fromSeed instead of primarySwatch."),
        (r"\bbodyText1\b",           "DEPRECATED_BODY_TEXT1",       "Use bodyLarge instead of bodyText1."),
        (r"\bbodyText2\b",           "DEPRECATED_BODY_TEXT2",       "Use bodyMedium instead of bodyText2."),
        (r"\bsubtitle1\b",           "DEPRECATED_SUBTITLE1",        "Use titleMedium instead of subtitle1."),
        (r"\bsubtitle2\b",           "DEPRECATED_SUBTITLE2",        "Use titleSmall instead of subtitle2."),
        (r"Navigator\.pushNamed\b",  "NAVIGATOR_PUSH_NAMED",        "Use GoRouter.go() — no Navigator.pushNamed."),
        (r"\bKey\?\s*key\b",         "OLD_SUPER_KEY",               "Use super.key constructor syntax."),
    ]
    compiled = [(re.compile(p), code, fix) for p, code, fix in DEPRECATED]

    for dart_file in lib_dir.rglob("*.dart"):
        try:
            lines = dart_file.read_text(encoding="utf-8").splitlines()
        except Exception:
            continue
        for lineno, line in enumerate(lines, 1):
            for pattern, code, fix in compiled:
                if pattern.search(line):
                    issues.append(Issue(
                        Severity.WARNING, code,
                        f"Deprecated API: `{line.strip()}`",
                        file=str(dart_file.relative_to(root)),
                        line=lineno,
                        fix=fix,
                    ))


def _check_placeholder_stubs(root: Path, issues: list[Issue]) -> None:
    """Detect TODO/FIXME/placeholder stubs that block execution."""
    lib_dir = root / "lib"
    if not lib_dir.exists():
        return

    STUBS = [
        r"\bTODO\b",
        r"\bFIXME\b",
        r"//\s*implement",
        r"throw UnimplementedError",
        r"throw UnsupportedError",
    ]
    compiled = [re.compile(p, re.IGNORECASE) for p in STUBS]

    for dart_file in lib_dir.rglob("*.dart"):
        try:
            lines = dart_file.read_text(encoding="utf-8").splitlines()
        except Exception:
            continue
        for lineno, line in enumerate(lines, 1):
            for pattern in compiled:
                if pattern.search(line):
                    issues.append(Issue(
                        Severity.CRITICAL, "STUB_PLACEHOLDER",
                        f"Stub/placeholder found: `{line.strip()}`",
                        file=str(dart_file.relative_to(root)),
                        line=lineno,
                        fix="Replace with full implementation. Stubs are not allowed.",
                    ))
                    break


def _check_package_name_consistency(
    root: Path,
    pubspec: Optional[dict],
    issues: list[Issue],
) -> None:
    """Verify import package names match pubspec.yaml name."""
    if not pubspec:
        return

    pkg_name = pubspec.get("name", "")
    if not pkg_name:
        return

    lib_dir = root / "lib"
    if not lib_dir.exists():
        return

    pattern = re.compile(r"import\s+'package:([^/]+)/")

    for dart_file in lib_dir.rglob("*.dart"):
        try:
            lines = dart_file.read_text(encoding="utf-8").splitlines()
        except Exception:
            continue
        for lineno, line in enumerate(lines, 1):
            m = pattern.search(line)
            if m:
                imported_pkg = m.group(1)
                if (
                    imported_pkg != pkg_name
                    and not imported_pkg.startswith("flutter")
                    and imported_pkg
                    not in (pubspec.get("dependencies") or {})
                ):
                    issues.append(Issue(
                        Severity.CRITICAL, "WRONG_PACKAGE_NAME",
                        f"Import uses package '{imported_pkg}' but pubspec name is '{pkg_name}'.",
                        file=str(dart_file.relative_to(root)),
                        line=lineno,
                        fix=f"Change `package:{imported_pkg}/` to `package:{pkg_name}/`.",
                    ))


def _check_hive_init_order(root: Path, issues: list[Issue]) -> None:
    """Verify Hive.registerAdapter is called before Hive.openBox in main.dart."""
    main_dart = root / "lib" / "main.dart"
    if not main_dart.exists():
        return

    content = main_dart.read_text(encoding="utf-8")
    if "Hive.openBox" in content and "Hive.registerAdapter" in content:
        open_pos     = content.index("Hive.openBox")
        register_pos = content.index("Hive.registerAdapter")
        if register_pos > open_pos:
            issues.append(Issue(
                Severity.CRITICAL, "HIVE_INIT_ORDER",
                "Hive.openBox appears before Hive.registerAdapter in main.dart.",
                file="lib/main.dart",
                fix="Call Hive.registerAdapter() BEFORE any Hive.openBox() calls.",
            ))


def _check_context_mounted(root: Path, issues: list[Issue]) -> None:
    """Detect async gaps without context.mounted guard."""
    lib_dir = root / "lib"
    if not lib_dir.exists():
        return

    await_then_context = re.compile(
        r"await\s+.+\n(?:\s*\n)*\s*(?!.*mounted).*(?:context\.|Navigator\.|ScaffoldMessenger\.)",
        re.MULTILINE,
    )

    for dart_file in lib_dir.rglob("*.dart"):
        try:
            content = dart_file.read_text(encoding="utf-8")
        except Exception:
            continue
        if await_then_context.search(content):
            issues.append(Issue(
                Severity.WARNING, "CONTEXT_MOUNTED_MISSING",
                "Possible async gap without context.mounted guard.",
                file=str(dart_file.relative_to(root)),
                fix="Add `if (!context.mounted) return;` after every `await`.",
            ))


# ── Public entry point ────────────────────────────────────────

def run_preflight(project_dir: str, request: str = "") -> PreflightResult:
    """
    Run all preflight checks on a Flutter project directory.
    Pass `request` so l10n and Vietnamese checks are only triggered
    when the user explicitly asked for them.
    Returns PreflightResult — call .passed to check if safe to proceed.
    """
    root   = Path(project_dir).expanduser().resolve()
    result = PreflightResult(project_dir=str(root))

    if not root.exists():
        result.issues.append(Issue(
            Severity.CRITICAL, "PROJECT_DIR_MISSING",
            f"Project directory does not exist: {root}",
        ))
        return result

    # Thread `request` into every check that needs intent awareness
    pubspec = _check_pubspec(root, result.issues, request=request)
    _check_l10n(root, pubspec, result.issues, request=request)
    _check_hive_models(root, result.issues)
    _check_dot_shorthand(root, result.issues)
    _check_deprecated_apis(root, result.issues)
    _check_placeholder_stubs(root, result.issues)
    _check_package_name_consistency(root, pubspec, result.issues)
    _check_hive_init_order(root, result.issues)
    _check_context_mounted(root, result.issues)

    return result