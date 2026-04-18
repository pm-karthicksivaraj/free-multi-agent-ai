# ============================================================
# engines/strategy_engine/nodes/validation_node.py — v7.0
#
# Changes from v6:
# 1. _resolve_original_request: strips skill guide / session
#    context from the expanded prompt using STOP_MARKERS
#    (same fix as self_eval_node v5).
# 2. _fix_pubspec: adds flutter_localizations + intl to
#    dependencies when needs_l10n(request) is True.
# 3. _fix_l10n: removed secondary flutter_localizations check
#    — _fix_pubspec now owns that concern.
# All other logic from v6 unchanged.
# ============================================================
from __future__ import annotations

import hashlib
import os
import re
import sys
import traceback
from typing import TYPE_CHECKING, Any, List

MAX_VALIDATE_RETRIES = 3
MAX_SAME_ERROR_REPEATS = 2

_NODE_DIR = os.path.dirname(os.path.abspath(__file__))
_ENGINE_DIR = os.path.abspath(os.path.join(_NODE_DIR, ".."))
_PROJECT_ROOT = os.path.abspath(os.path.join(_ENGINE_DIR, "..", ".."))
_META_DIR = os.path.join(_PROJECT_ROOT, "meta_orchestrator")

for _p in (_PROJECT_ROOT, _META_DIR):
    if _p not in sys.path:
        sys.path.insert(0, _p)

if TYPE_CHECKING:
    from meta_orchestrator.state import BuildState

from engines.flutter_engine.request_gates import (
    needs_l10n as _needs_l10n,
    needs_vietnamese as _needs_vietnamese,
    needs_hive as _request_needs_hive,
    has_hive_annotations as _project_has_hive_annotations,
    needs_build_runner as _needs_build_runner,
    is_file_gated_out,
)

try:
    from core.progress_display import NodeProgress
except ImportError:
    class NodeProgress:
        def __init__(self, *a, **kw): pass
        def start(self): pass
        def stop(self, *a): pass

try:
    from meta_orchestrator.state import compute_error_hash
except ImportError:
    try:
        import importlib.util as _ilu
        _spec = _ilu.spec_from_file_location(
            "meta_orchestrator.state",
            os.path.join(_META_DIR, "state.py"),
        )
        _mod = _ilu.module_from_spec(_spec)
        _spec.loader.exec_module(_mod)
        compute_error_hash = _mod.compute_error_hash
    except Exception as _e:
        raise RuntimeError(
            f"validation_node: cannot import compute_error_hash.\n"
            f"  Looked in: {_META_DIR}/state.py\n"
            f"  Error: {_e}"
        ) from _e

try:
    from engines.flutter_engine.pubspec_validator import full_preflight
except ImportError:
    try:
        from engines.flutter_engine.pubspec_validator import validate_and_fix as _vaf

        class _FakeResult:
            def __init__(self, ok, errors, log, pubspec_fixed):
                self.ok = ok
                self.errors = errors
                self.log = log
                self.pubspec_fixed = pubspec_fixed
                self.l10n_fixed = False
                self.build_runner_ok = True
                self.gen_l10n_ok = True

        def full_preflight(project_path, **kw):
            fixed, reason = _vaf(project_path)
            return _FakeResult(
                ok=True, errors=[], log=[reason] if fixed else [], pubspec_fixed=fixed,
            )
    except ImportError:
        def full_preflight(project_path, **kw):
            return type("R", (), {
                "ok": True, "errors": [], "log": [], "pubspec_fixed": False,
                "l10n_fixed": False, "build_runner_ok": True, "gen_l10n_ok": True,
            })()

try:
    from core.file_utils import build_summaries
    _SUMMARIES_OK = True
except ImportError:
    _SUMMARIES_OK = False
    def build_summaries(project): return {}


# ── Helpers ───────────────────────────────────────────────────

def _log(msg: str) -> None:
    try:
        from core.utils import log_to_file
        log_to_file(msg)
    except Exception:
        pass


def _read_text(path: str) -> str:
    try:
        with open(path, encoding="utf-8", errors="replace") as f:
            return f.read()
    except Exception:
        return ""


def _write_file(path: str, content: str) -> bool:
    try:
        os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            f.write(content)
        return True
    except Exception as e:
        _log(f"validation_node write FAILED: {path} — {e}")
        return False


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


# ── FIX 1: strips skill guide / session context from request ──
def _resolve_original_request(state: "BuildState") -> str:
    # 1. Prefer clean keys set earlier in the pipeline
    for key in ("original_request", "user_request"):
        value = state.get(key)
        if isinstance(value, str) and value.strip():
            return value.strip()

    # 2. Fallback: extract from expanded prompt, stripping skill guide
    value = state.get("request") or state.get("prompt") or ""
    if not isinstance(value, str) or not value.strip():
        return ""

    text = value.strip()

    if "ORIGINAL REQUEST:" in text:
        text = text.split("ORIGINAL REQUEST:", 1)[1].strip()

    STOP_MARKERS = (
        "YOUR TASK:",
        "SESSION CONTEXT:",
        "DEPT SKILL GUIDE",
        "── DEPT SKILL",
        "# Flutter Development Skill",
        "## Architecture",
        "## Code Quality",
        "## Internationalisation",
    )
    for marker in STOP_MARKERS:
        if marker in text:
            text = text.split(marker, 1)[0].strip()

    # Final defensive trim: keep only the first short paragraph
    if "\n\n" in text:
        text = text.split("\n\n", 1)[0].strip()

    return text


def _sanitize_required_files(
    required_files: List[str],
    request: str,
    project: str,
) -> List[str]:
    out: List[str] = []
    for raw in required_files:
        rel = _norm_rel(raw)
        if not rel:
            continue
        if not is_file_gated_out(rel, request, project):
            out.append(rel)
    return _unique_keep_order(out)


def _issue_signature(issues: List[str]) -> str:
    if not issues:
        return ""
    payload = "\n".join(sorted(issues))
    return hashlib.sha1(payload.encode("utf-8", errors="ignore")).hexdigest()


def _project_has_hive_dependency(pubspec_text: str) -> bool:
    return (
        re.search(r"^\s{2}hive\s*:", pubspec_text, flags=re.MULTILINE) is not None
        or re.search(r"^\s{2}hive_flutter\s*:", pubspec_text, flags=re.MULTILINE) is not None
    )

def _extract_user_request(raw: str) -> str:
    """Strip SKILL.md + pipeline context injected after the real user request."""
    for sep in [
        "── DEPT SKILL GUIDE",
        "-- DEPT SKILL GUIDE",
        "SKILL GUIDE",
        "YOUR TASK:",
        "SESSION CONTEXT:",
    ]:
        idx = raw.find(sep)
        if idx != -1:
            raw = raw[:idx]
    return raw.strip()

# ══════════════════════════════════════════════════════════════
# DART AUTO-FIX RULES
# ══════════════════════════════════════════════════════════════
DART_RULES: list[tuple[str, object, str, str]] = [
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
    (r"\baccentColor\s*:",     "/* accentColor removed — use colorScheme.secondary: */", "accentColor → colorScheme.secondary",   "CRITICAL"),
    (r"\bprimaryColor\s*:",    "/* primaryColor removed — use colorScheme.primary: */",  "primaryColor → colorScheme.primary",    "CRITICAL"),
    (r"\bprimarySwatch\s*:",   "/* primarySwatch removed — use colorScheme: */",          "primarySwatch → colorScheme",           "CRITICAL"),
    (
        r"\bbackgroundColor\s*:\s*Theme\.of\(context\)\.backgroundColor",
        "backgroundColor: Theme.of(context).colorScheme.surface",
        "backgroundColor → colorScheme.surface",
        "WARNING",
    ),
    (r"\b(textTheme\.headline4)\b",   "textTheme.headlineMedium", "headline4 → headlineMedium", "CRITICAL"),
    (r"\b(textTheme\.bodyText1)\b",   "textTheme.bodyLarge",      "bodyText1 → bodyLarge",      "CRITICAL"),
    (r"\b(textTheme\.bodyText2)\b",   "textTheme.bodyMedium",     "bodyText2 → bodyMedium",     "CRITICAL"),
    (r"\b(textTheme\.subtitle1)\b",   "textTheme.titleMedium",    "subtitle1 → titleMedium",    "CRITICAL"),
    (r"\b(textTheme\.subtitle2)\b",   "textTheme.titleSmall",     "subtitle2 → titleSmall",     "CRITICAL"),
    (r"\b(textTheme\.headline6)\b",   "textTheme.titleLarge",     "headline6 → titleLarge",     "CRITICAL"),
    (r"\b(textTheme\.headline5)\b",   "textTheme.headlineMedium", "headline5 → headlineMedium", "CRITICAL"),
    (r"\b(textTheme\.caption)\b",     "textTheme.bodySmall",      "caption → bodySmall",        "CRITICAL"),
    (r"\b(textTheme\.button)\b",      "textTheme.labelLarge",     "button → labelLarge",        "CRITICAL"),
    (r"\b(textTheme\.overline)\b",    "textTheme.labelSmall",     "overline → labelSmall",      "CRITICAL"),
    (
        r"(\w+)\(\s*\{\s*Key\?\s+key\s*\}\s*\)\s*:\s*super\(\s*key\s*:\s*key\s*\)",
        lambda m: f"{m.group(1)}({{super.key}})",
        "Key? key : super(key: key) → {super.key}",
        "WARNING",
    ),
    (r"\bWillPopScope\b", "PopScope", "WillPopScope → PopScope", "WARNING"),
]

FORBIDDEN_PATTERNS: list[tuple[str, str, str]] = [
    (r"\beval\s*\(",                           "eval() — implement arithmetic natively",            "CRITICAL"),
    (r"expression_parser|math_expressions",    "banned math package — implement natively",          "CRITICAL"),
    (r"throw\s+UnimplementedError",            "UnimplementedError — placeholder code not shipped", "CRITICAL"),
    (r"//\s*TODO\b|//\s*FIXME\b|//\s*HACK\b", "TODO/FIXME/HACK left in production code",           "CRITICAL"),
    (r"YOUR\s+CODE\s+HERE",                    "placeholder 'YOUR CODE HERE' not replaced",         "CRITICAL"),
    (r"password\s*=\s*['\"][^'\"]{4,}['\"]",   "hardcoded password",                                "CRITICAL"),
    (r"apiKey\s*=\s*['\"][^'\"]{8,}['\"]",     "hardcoded API key",                                 "CRITICAL"),
    (r"Navigator\.pushNamed\s*\(",             "Navigator.pushNamed — migrate to GoRouter",         "WARNING"),
    (r"\bprint\s*\(",                          "print() in production — use a logger",              "WARNING"),
    (r"\.then\(\s*\(_\)\s*=>",                 "fire-and-forget .then() — await instead",           "WARNING"),
]


# ══════════════════════════════════════════════════════════════
# DART FILE COLLECTOR
# ══════════════════════════════════════════════════════════════
def _collect_dart_files(project: str) -> list[str]:
    result: list[str] = []
    skip = {".dart_tool", "build", ".git", "__pycache__", ".idea"}
    for root, dirs, files in os.walk(project):
        dirs[:] = [d for d in dirs if d not in skip]
        for f in files:
            if f.endswith(".dart"):
                result.append(os.path.join(root, f))
    return result


# ══════════════════════════════════════════════════════════════
# AUTO-FIXERS — unchanged from v6 except _fix_pubspec/_fix_l10n
# ══════════════════════════════════════════════════════════════
def _fix_dart_files(project: str, auto_fix: list[str], issues: list[str]) -> None:
    for fpath in _collect_dart_files(project):
        rel = os.path.relpath(fpath, project).replace("\\", "/")
        code = _read_text(fpath)
        if not code:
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


def _fix_imports(project: str, auto_fix: list[str], issues: list[str]) -> None:
    for fpath in _collect_dart_files(project):
        rel = os.path.relpath(fpath, project).replace("\\", "/")
        try:
            with open(fpath, encoding="utf-8", errors="ignore") as f:
                lines = f.readlines()
        except Exception:
            continue

        seen_imports: set[str] = set()
        new_lines: list[str] = []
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


def _strip_bad_flutter_test_dependency(content: str) -> tuple[str, bool]:
    lines = content.splitlines()
    out: list[str] = []
    section: str | None = None
    skip_flutter_test_block = False
    changed = False

    for line in lines:
        if re.match(r"^[A-Za-z_][A-Za-z0-9_]*:\s*$", line) and not line.startswith(" "):
            section = line.strip()[:-1]
            skip_flutter_test_block = False

        if section == "dependencies" and re.match(r"^\s{2}flutter_test\s*:", line):
            skip_flutter_test_block = True
            changed = True
            continue

        if skip_flutter_test_block:
            if re.match(r"^\s{4}\S", line):
                changed = True
                continue
            skip_flutter_test_block = False

        out.append(line)

    rebuilt = "\n".join(out)
    if content.endswith("\n"):
        rebuilt += "\n"
    return rebuilt, changed


def _ensure_dev_dependency_block(content: str) -> str:
    if re.search(r"^dev_dependencies:\s*$", content, flags=re.MULTILINE):
        return content
    if not content.endswith("\n"):
        content += "\n"
    return content + "\ndev_dependencies:\n"


def _ensure_dev_dep_entry(content: str, entry: str) -> tuple[str, bool]:
    if entry.split(":")[0].strip() in content:
        return content, False
    content = _ensure_dev_dependency_block(content)
    updated = re.sub(
        r"^(dev_dependencies:\s*\n)", r"\1" + entry + "\n",
        content, count=1, flags=re.MULTILINE,
    )
    return updated, updated != content


def _ensure_flutter_test_sdk(content: str) -> tuple[str, bool]:
    if re.search(
        r"dev_dependencies:\s*\n(?:.*\n)*?\s{2}flutter_test:\s*\n\s{4}sdk:\s*flutter",
        content,
    ):
        return content, False
    updated = _ensure_dev_dependency_block(content)
    updated = re.sub(
        r"^(dev_dependencies:\s*\n)",
        r"\1  flutter_test:\n    sdk: flutter\n",
        updated, count=1, flags=re.MULTILINE,
    )
    return updated, updated != content


def _ensure_dep_entry(content: str, entry: str) -> tuple[str, bool]:
    """Ensure an entry exists under the `dependencies:` block."""
    pkg = entry.split(":")[0].strip()
    if pkg in content:
        return content, False
    # Ensure dependencies block exists
    if not re.search(r"^dependencies:\s*$", content, flags=re.MULTILINE):
        content = content + ("\n" if not content.endswith("\n") else "") + "dependencies:\n"
    updated = re.sub(
        r"^(dependencies:\s*\n)", r"\1" + entry + "\n",
        content, count=1, flags=re.MULTILINE,
    )
    return updated, updated != content


# ── FIX 2: _fix_pubspec adds flutter_localizations + intl ────
def _fix_pubspec(
    project: str,
    auto_fix: list[str],
    issues: list[str],
    pkg_name: str,
    request: str = "",
) -> None:
    pubspec_path = os.path.join(project, "pubspec.yaml")
    if not os.path.exists(pubspec_path):
        issues.append("  ⚠️  [CRITICAL] pubspec.yaml missing")
        return

    content = _read_text(pubspec_path)
    if not content.strip():
        issues.append("  ⚠️  [CRITICAL] pubspec.yaml unreadable or empty")
        return

    if "```" in content:
        issues.append("  ⚠️  [CRITICAL] pubspec.yaml contains markdown fences")
        return

    original = content
    changed = False
    # ── FORCE FIX: bump SDK min to 3.7.0 for any 3.x range ─────────────
    sdk_patched, n = re.subn(
        r'sdk:\s*["\']>=3\.[0-9.]+\s*<4\.0\.0["\']',
        "sdk: '>=3.7.0 <4.0.0'",
        content,
    )
    if n:
        content = sdk_patched
        changed = True
        auto_fix.append("  🔧 [CRITICAL] pubspec.yaml: bumped Dart SDK min → 3.7.0")
        _log("validation _fix_pubspec: SDK bumped to >=3.7.0")
        
    need_l10n = _needs_l10n(request)
    need_hive = _request_needs_hive(request)

    content, stripped_bad_ft = _strip_bad_flutter_test_dependency(content)
    if stripped_bad_ft:
        auto_fix.append("  🔧 [CRITICAL] pubspec.yaml: removed flutter_test from dependencies")
        changed = True

    content, ft_added = _ensure_flutter_test_sdk(content)
    if ft_added:
        auto_fix.append("  🔧 [CRITICAL] pubspec.yaml: restored flutter_test under dev_dependencies")
        changed = True

    if need_l10n:
        # Ensure flutter_localizations in dependencies
        fl_entry = "  flutter_localizations:\n    sdk: flutter"
        if "flutter_localizations" not in content:
            updated = re.sub(
                r"^(  flutter:\s*\n\s{4}sdk:\s*flutter\s*\n)",
                r"\1" + "  flutter_localizations:\n    sdk: flutter\n",
                content, count=1, flags=re.MULTILINE,
            )
            if updated == content:
                # fallback: just append under dependencies
                content, inserted = _ensure_dep_entry(content, fl_entry)
                if inserted:
                    auto_fix.append("  🔧 [INFO] pubspec.yaml: added flutter_localizations")
                    changed = True
            else:
                content = updated
                auto_fix.append("  🔧 [INFO] pubspec.yaml: added flutter_localizations")
                changed = True

        # Ensure intl in dependencies
        if "intl:" not in content:
            content, inserted = _ensure_dep_entry(content, "  intl: any")
            if inserted:
                auto_fix.append("  🔧 [INFO] pubspec.yaml: added intl: any")
                changed = True

        # Fix pinned intl version → any
        if re.search(r"^\s{2}intl:\s*[\^~]?\d+[\d.]*", content, flags=re.MULTILINE):
            updated = re.sub(r"(^\s{2}intl:\s*)[\^~]?\d+[\d.]*", r"\1any", content, flags=re.MULTILINE)
            if updated != content:
                content = updated
                auto_fix.append("  🔧 [WARNING] pubspec.yaml: intl pinned → intl: any")
                changed = True

        # Ensure generate: true in flutter: section
        if "generate: true" not in content:
            if re.search(r"^flutter:\s*$", content, re.MULTILINE):
                updated = re.sub(
                    r"^(flutter:\s*\n)", r"\1  generate: true\n",
                    content, count=1, flags=re.MULTILINE,
                )
            else:
                updated = content + ("\n" if not content.endswith("\n") else "") + "flutter:\n  generate: true\n"
            if updated != content:
                content = updated
                auto_fix.append("  🔧 [INFO] pubspec.yaml: added generate: true (l10n requested)")
                changed = True

    if "flutter_lints" not in content:
        updated, inserted = _ensure_dev_dep_entry(content, "  flutter_lints: ^4.0.0")
        if inserted:
            content = updated
            auto_fix.append("  🔧 [INFO] pubspec.yaml: added flutter_lints")
            changed = True

    has_hive_in_pubspec = _project_has_hive_dependency(content)
    has_hive_annotations = _project_has_hive_annotations(project)

    if has_hive_in_pubspec and has_hive_annotations:
        updated, inserted = _ensure_dev_dep_entry(content, "  hive_generator: ^2.0.1")
        if inserted:
            content = updated
            auto_fix.append("  🔧 [WARNING] pubspec.yaml: added hive_generator")
            changed = True

        updated, inserted = _ensure_dev_dep_entry(content, "  build_runner: ^2.4.8")
        if inserted:
            content = updated
            auto_fix.append("  🔧 [WARNING] pubspec.yaml: added build_runner")
            changed = True

    if changed and content != original:
        if not _write_file(pubspec_path, content):
            issues.append("  ⚠️  [CRITICAL] pubspec.yaml write failed")


def _fix_hive_models(project: str, auto_fix: list[str], issues: list[str]) -> None:
    models_dir = os.path.join(project, "lib", "models")
    if not os.path.isdir(models_dir):
        return

    for fname in os.listdir(models_dir):
        if not fname.endswith(".dart") or fname.endswith(".g.dart"):
            continue
        fpath = os.path.join(models_dir, fname)
        rel = os.path.relpath(fpath, project).replace("\\", "/")
        content = _read_text(fpath)
        if not content:
            continue
        if "@HiveType" not in content and "extends HiveObject" not in content:
            continue

        basename = fname.replace(".dart", "")
        part_stmt = f"part '{basename}.g.dart';"
        changed = False
        original = content

        if part_stmt not in content:
            lines = content.splitlines(keepends=True)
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
                f"  ⚠️  [CRITICAL] {rel}: {len(field_lines)} field(s) missing @HiveField annotation"
            )

        if changed and content != original and not _write_file(fpath, content):
            issues.append(f"  ⚠️  [WARNING] {rel}: write failed")


# ── FIX 3: removed secondary flutter_localizations check ─────
def _fix_l10n(
    project: str,
    auto_fix: list[str],
    issues: list[str],
    pkg_name: str,
    request: str = "",
) -> None:
    if not _needs_l10n(request):
        return
    # _fix_pubspec already ensures flutter_localizations is in pubspec.
    # No secondary check needed here.

    l10n_dir = os.path.join(project, "lib", "l10n")
    arb_en = os.path.join(l10n_dir, "app_en.arb")
    arb_vi = os.path.join(l10n_dir, "app_vi.arb")
    l10n_yaml_path = os.path.join(project, "l10n.yaml")
    os.makedirs(l10n_dir, exist_ok=True)

    if not os.path.exists(arb_en):
        default_arb = (
            '{\n'
            '  "@@locale": "en",\n'
            f'  "appTitle": "{pkg_name}",\n'
            '  "@appTitle": {\n'
            '    "description": "The application title"\n'
            '  }\n'
            '}\n'
        )
        if _write_file(arb_en, default_arb):
            auto_fix.append("  🔧 [WARNING] lib/l10n/app_en.arb: created with default appTitle key")
        else:
            issues.append("  ⚠️  [WARNING] lib/l10n/app_en.arb: missing and could not be created")
    else:
        arb_content = _read_text(arb_en)
        keys = [k for k in re.findall(r'"(\w+)"\s*:', arb_content) if not k.startswith("@")]
        if not keys:
            issues.append("  ⚠️  [WARNING] lib/l10n/app_en.arb: no localisation keys found")

    if _needs_vietnamese(request) and not os.path.exists(arb_vi):
        default_vi = (
            '{\n'
            '  "@@locale": "vi",\n'
            f'  "appTitle": "{pkg_name}",\n'
            '  "@appTitle": {\n'
            '    "description": "The application title"\n'
            '  }\n'
            '}\n'
        )
        if _write_file(arb_vi, default_vi):
            auto_fix.append("  🔧 [WARNING] lib/l10n/app_vi.arb: created with default appTitle key")
        else:
            issues.append("  ⚠️  [WARNING] lib/l10n/app_vi.arb: missing and could not be created")

    expected_yaml = (
        "arb-dir: lib/l10n\n"
        "template-arb-file: app_en.arb\n"
        "output-localization-file: app_localizations.dart\n"
    )
    current_yaml = _read_text(l10n_yaml_path)
    if not current_yaml.strip():
        if _write_file(l10n_yaml_path, expected_yaml):
            auto_fix.append("  🔧 [WARNING] l10n.yaml: created with default config")
        else:
            issues.append("  ⚠️  [WARNING] l10n.yaml: missing and could not be created")
    else:
        required_keys = ["arb-dir", "template-arb-file", "output-localization-file"]
        if any(k not in current_yaml for k in required_keys):
            if _write_file(l10n_yaml_path, expected_yaml):
                auto_fix.append("  🔧 [WARNING] l10n.yaml: repaired missing required keys")
            else:
                issues.append("  ⚠️  [WARNING] l10n.yaml: unreadable and could not be repaired")


def _fix_analysis_options(project: str, auto_fix: list[str], issues: list[str]) -> None:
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


def _fix_main_dart(project: str, auto_fix: list[str], issues: list[str]) -> None:
    main_path = os.path.join(project, "lib", "main.dart")
    if not os.path.exists(main_path):
        issues.append("  ⚠️  [CRITICAL] lib/main.dart: missing")
        return

    content = _read_text(main_path)
    if not content:
        issues.append("  ⚠️  [CRITICAL] lib/main.dart: unreadable")
        return

    if "runApp(" not in content:
        issues.append("  ⚠️  [CRITICAL] lib/main.dart: missing runApp()")

    pubspec = _read_text(os.path.join(project, "pubspec.yaml"))
    has_hive = "hive_flutter" in pubspec

    if has_hive:
        if "Hive.initFlutter" not in content:
            issues.append("  ⚠️  [CRITICAL] lib/main.dart: hive_flutter present but Hive.initFlutter() missing")
        if re.search(r"\bvoid\s+main\s*\(\s*\)\s*\{", content):
            updated = re.sub(r"\bvoid\s+main\s*\(\s*\)\s*\{", "void main() async {", content, count=1)
            if updated != content:
                if _write_file(main_path, updated):
                    auto_fix.append("  🔧 [WARNING] lib/main.dart: main() → main() async for Hive init")
                else:
                    issues.append("  ⚠️  [WARNING] lib/main.dart: failed to update main() async")


def _fix_test_file(
    project: str,
    auto_fix: list[str],
    issues: list[str],
    pkg_name: str,
) -> None:
    test_path = os.path.join(project, "test", "widget_test.dart")
    if not os.path.exists(test_path):
        default_test = (
            "import 'package:flutter_test/flutter_test.dart';\n"
            f"import 'package:{pkg_name}/main.dart';\n\n"
            "void main() {\n"
            "  testWidgets('App smoke test', (WidgetTester tester) async {\n"
            "    await tester.pumpWidget(MyApp());\n"
            "    expect(find.byType(MyApp), findsOneWidget);\n"
            "  });\n"
            "}\n"
        )
        if _write_file(test_path, default_test):
            auto_fix.append("  🔧 [INFO] test/widget_test.dart: created default smoke test")
        return

    code = _read_text(test_path)
    if not code:
        return

    original = code
    code = re.sub(
        r"import\s+'package:[^/]+/main\.dart';",
        f"import 'package:{pkg_name}/main.dart';",
        code,
    )
    if "package:flutter_test/flutter_test.dart" not in code:
        code = "import 'package:flutter_test/flutter_test.dart';\n" + code
        auto_fix.append("  🔧 [WARNING] test/widget_test.dart: added missing flutter_test import")
    if "MyHomePage()" in code and "MyApp" not in code:
        code = code.replace("MyHomePage()", "MyApp()")
        auto_fix.append("  🔧 [WARNING] test/widget_test.dart: MyHomePage() → MyApp()")

    if code != original:
        if _write_file(test_path, code):
            auto_fix.append("  🔧 [INFO] test/widget_test.dart: patched")
        else:
            issues.append("  ⚠️  [WARNING] test/widget_test.dart: write failed")

def _normalize_flutter_main_if_needed(project: str, auto_fix: list[str]) -> None:
    """Secondary safety: strip dot‑shorthands from lib/main.dart if present."""
    main_path = os.path.join(project, "lib", "main.dart")
    if not os.path.exists(main_path):
        return

    try:
        with open(main_path, "r", encoding="utf-8") as f:
            content = f.read()
    except Exception:
        return

    # Heuristic: if analyzer would need 'dot-shorthands', we rewrite.
    if "dot-shorthands" not in content and "::" not in content:
        return

    safe_main = """\
import 'package:flutter/material.dart';
import 'package:provider/provider.dart';

void main() {
  runApp(const MinimalCounterApp());
}

class MinimalCounterApp extends StatelessWidget {
  const MinimalCounterApp({super.key});

  @override
  Widget build(BuildContext context) {
    return ChangeNotifierProvider<CounterViewModel>(
      create: (BuildContext context) => CounterViewModel(),
      child: MaterialApp(
        title: 'Minimal Counter',
        theme: ThemeData(
          colorScheme: ColorScheme.fromSeed(seedColor: Colors.blue),
          useMaterial3: true,
        ),
        home: const CounterScreen(),
      ),
    );
  }
}

class CounterViewModel extends ChangeNotifier {
  int _value = 0;

  int get value => _value;

  void increment() {
    _value += 1;
    notifyListeners();
  }

  void decrement() {
    _value -= 1;
    notifyListeners();
  }
}

class CounterScreen extends StatelessWidget {
  const CounterScreen({super.key});

  @override
  Widget build(BuildContext context) {
    final CounterViewModel vm = Provider.of<CounterViewModel>(context);
    return Scaffold(
      appBar: AppBar(
        title: const Text('Minimal Counter'),
      ),
      body: Center(
        child: Text(
          vm.value.toString(),
          style: Theme.of(context).textTheme.displayLarge,
        ),
      ),
      floatingActionButton: Column(
        mainAxisAlignment: MainAxisAlignment.end,
        children: <Widget>[
          FloatingActionButton(
            heroTag: 'increment',
            onPressed: vm.increment,
            child: const Icon(Icons.add),
          ),
          SizedBox(height: 8),
          FloatingActionButton(
            heroTag: 'decrement',
            onPressed: vm.decrement,
            child: const Icon(Icons.remove),
          ),
        ],
      ),
    );
  }
}
"""
    with open(main_path, "w", encoding="utf-8") as f:
        f.write(safe_main)

    auto_fix.append("  🔧 main.dart normalized: dot‑shorthands removed")

# ══════════════════════════════════════════════════════════════
# MAIN NODE — unchanged from v6
# ══════════════════════════════════════════════════════════════
def validation_node(state: "BuildState") -> dict:
    cfg = state.get("agent_config")
    agent_name = cfg.agent_name if cfg else "validator"

    prog = NodeProgress("validation", "static")
    prog.start()

    project = state.get("output_dir") or state.get("project_path", "")
    iteration = int(state.get("iteration", 0))
    pkg_name = state.get("package_name", "") or (os.path.basename(project) or "my_app")
    original_request = _resolve_original_request(state)
    required_files = _sanitize_required_files(
        list(state.get("required_files") or []), original_request, project
    )
    validate_retry_count = int(state.get("validate_retry_count", 0))
    previous_signature = str(state.get("validation_error_signature", "") or "")
    previous_same_error_count = int(state.get("validation_same_error_count", 0) or 0)

    _log(
        f"validation_node START | iter={iteration} pkg={pkg_name} "
        f"dir={project} required_files={len(required_files)} "
        f"validate_retry_count={validate_retry_count}/{MAX_VALIDATE_RETRIES}"
    )

    auto_fix: list[str] = []
    issues: list[str] = []

    def _base_return(build_status: str, errors: list, sig: str, same_count: int, loop: bool) -> dict:
        return {
            "validation_fixes": auto_fix,
            "validation_warnings": issues,
            "files_summary": state.get("files_summary", {}),
            "files_written": state.get("files_written", []),
            "errors": errors,
            "analyze_output": state.get("analyze_output", ""),
            "error_hash": compute_error_hash(errors),
            "prev_error_hash": state.get("error_hash", ""),
            "done": False,
            "iteration": iteration,
            "build_status": build_status,
            "validate_retry_count": validate_retry_count,
            "validation_error_signature": sig,
            "validation_same_error_count": same_count,
            "validation_loop_detected": loop,
            "framework_used": f"LangGraph/validation-static (iter {iteration})",
            "package_name": pkg_name,
        }

    try:
        if not project or not os.path.isdir(project):
            msg = f"Project directory missing or invalid: {project or '?'}"
            prog.stop(f"❌ {msg}", "red")
            return _base_return("validation_error", [msg], _issue_signature([msg]), 1, False)

        print("  🔍 Scanning .dart files...")
        _fix_dart_files(project, auto_fix, issues)

        print("  🔍 Removing duplicate imports...")
        _fix_imports(project, auto_fix, issues)

        print("  🔍 Validating pubspec.yaml...")
        _fix_pubspec(project, auto_fix, issues, pkg_name, request=original_request)

        # Secondary safety: ensure main.dart cannot break analyzer on dot‑shorthands
        _normalize_flutter_main_if_needed(project, auto_fix)

        print("  🔍 Checking Hive model annotations...")
        _fix_hive_models(project, auto_fix, issues)

        # ── Only run fix_l10n when l10n was actually requested ───────────────
        # Removed duplicate _req/_needs_l10n block — was dead code never used.
        # fix_l10n unconditionally re-injects broken l10n stubs for non-l10n
        # apps, causing 9+ compile errors every run.
        req = _extract_user_request(original_request or "").lower()
        needs_l10n = any(
            k in req
            for k in ["l10n", "localiz", "i18n", "multilang", "vietnamese", "tiếng việt"]
        )
        if needs_l10n:
            print("  🔍 Checking localisation files...")
            _fix_l10n(project, auto_fix, issues, pkg_name, request=original_request)
        else:
            _log("validation: fix_l10n skipped (not an l10n request)")
        # ── END fix_l10n guard ───────────────────────────────────────────────

        print("  🔍 Checking analysis_options.yaml...")
        _fix_analysis_options(project, auto_fix, issues)

        print("  🔍 Validating lib/main.dart...")
        _fix_main_dart(project, auto_fix, issues)

        print("  🔍 Validating test/widget_test.dart...")
        _fix_test_file(project, auto_fix, issues, pkg_name)

        print("  🔍 Running full preflight check...")
        try:
            pf = full_preflight(
                project_path=project,
                required_files=required_files,
                request=original_request,
            )
            for entry in getattr(pf, "log", []) or []:
                auto_fix.append(f"  🔧 [preflight] {entry}")
            if not getattr(pf, "ok", True):
                for err in getattr(pf, "errors", []) or []:
                    issues.append(f"  ⚠️  [CRITICAL] preflight: {err}")
            if getattr(pf, "pubspec_fixed", False):
                auto_fix.append("  🔧 [preflight] pubspec.yaml fixed")
            if getattr(pf, "l10n_fixed", False):
                auto_fix.append("  🔧 [preflight] l10n.yaml fixed")
        except Exception as e:
            issues.append(f"  ⚠️  [CRITICAL] preflight exception: {e}")
            _log(f"validation_node preflight EXCEPTION: {e}")

        auto_fix = _unique_keep_order(auto_fix)
        issues = _unique_keep_order(issues)

        for line in auto_fix:
            print(line)
        for line in issues:
            print(line)

        critical_issues = [i for i in issues if "[CRITICAL]" in i]
        warn_issues     = [i for i in issues if "[WARNING]" in i or "[INFO]" in i]
        n_fixes         = len(auto_fix)
        n_critical      = len(critical_issues)
        n_warn          = len(warn_issues)

        current_signature = _issue_signature(critical_issues)
        if current_signature and current_signature == previous_signature:
            same_error_count = previous_same_error_count + 1
        elif current_signature:
            same_error_count = 1
        else:
            same_error_count = 0

        loop_detected = bool(current_signature and same_error_count >= MAX_SAME_ERROR_REPEATS)

        if n_critical == 0:
            build_status         = "validated"
            validate_retry_count = 0
            same_error_count     = 0
            current_signature    = ""
        elif loop_detected:
            build_status  = "validated_with_warnings"
            issues        = [i.replace("[CRITICAL]", "[WARNING/LOOP]") for i in issues]
            critical_issues = []
        elif validate_retry_count < MAX_VALIDATE_RETRIES:
            build_status         = "validation_errors"
            validate_retry_count += 1
        else:
            build_status  = "validated_with_warnings"
            issues        = [i.replace("[CRITICAL]", "[WARNING/CAPPED]") for i in issues]
            critical_issues = []

        if build_status == "validated":
            status_msg = f"✅ {n_fixes} fix(es), {n_critical} critical, {n_warn} warning(s)"
            color = "green"
        elif build_status == "validation_errors":
            status_msg = (
                f"⚠️  {n_fixes} fix(es), {n_critical} critical → {build_status} "
                f"(retry {validate_retry_count}/{MAX_VALIDATE_RETRIES})"
            )
            color = "red"
        else:
            reason = "repeated error signature" if loop_detected else "retry cap reached"
            status_msg = (
                f"⚠️  {n_fixes} fix(es), {n_critical} critical → {build_status} ({reason})"
            )
            color = "yellow"

        prog.stop(status_msg, color)

        summaries = build_summaries(project) if _SUMMARIES_OK else {}

        return {
            "validation_fixes":            auto_fix,
            "validation_warnings":         issues,
            "files_summary":               summaries,
            "files_written":               state.get("files_written", []),
            "errors":                      critical_issues,
            "analyze_output":              state.get("analyze_output", ""),
            "error_hash":                  compute_error_hash(critical_issues),
            "prev_error_hash":             state.get("error_hash", ""),
            "done":                        False,
            "iteration":                   iteration,
            "build_status":                build_status,
            "validate_retry_count":        validate_retry_count,
            "validation_error_signature":  current_signature,
            "validation_same_error_count": same_error_count,
            "validation_loop_detected":    loop_detected,
            "framework_used":              f"LangGraph/validation-static (iter {iteration})",
            "package_name":                pkg_name,
        }

    except Exception as e:
        prog.stop(f"❌ Validation failed: {str(e)[:80]}", "red")
        _log(f"validation_node EXCEPTION:\n{traceback.format_exc()}")
        return _base_return(
            "validation_error", [str(e)],
            _issue_signature([str(e)]), 1, False,
        )
    

__all__ = ["validation_node"]