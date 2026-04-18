#!/usr/bin/env python3
"""
patch_verify.py
Run from project root: python patch_verify.py
Verifies all 4 fixes + extract_user_request are correctly wired.
"""

import os
import re
import sys
import ast
from typing import List, Tuple

ROOT = os.path.dirname(os.path.abspath(__file__))

PASS = "✅"
FAIL = "❌"

results: List[Tuple[str, bool, str]] = []


def check(name: str, passed: bool, detail: str = "") -> None:
    status = PASS if passed else FAIL
    results.append((name, passed, detail))
    print(f"  {status}  {name}")
    if detail:
        print(f"       → {detail}")


def read(rel_path: str) -> str:
    full = os.path.join(ROOT, rel_path)
    if not os.path.exists(full):
        return ""
    with open(full, encoding="utf-8") as f:
        return f.read()


def extract_function(source: str, func_name: str) -> str:
    """Extract a single function body by name (stops at next top-level def/class)."""
    match = re.search(
        rf'def {func_name}\(.*?(?=\ndef |\nclass |\Z)',
        source, re.DOTALL
    )
    return match.group(0) if match else ""


# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
print("\n" + "━" * 60)
print("  PATCH VERIFICATION — FREE-MULTIAGENT-AI")
print("━" * 60 + "\n")


# ────────────────────────────────────────────────────────────
# FIX 1 — langgraph_engine.py: route_after_intake enum fix
# ────────────────────────────────────────────────────────────
print("📌 FIX 1 — route_after_intake (langgraph_engine.py)")

LANG_FILE = "meta_orchestrator/langgraph_engine.py"
lang = read(LANG_FILE)

check("File exists", bool(lang), LANG_FILE)

check(
    "route_after_intake function present",
    "def route_after_intake" in lang,
    "Function must be defined",
)

func_body = extract_function(lang, "route_after_intake")

check(
    "String 'coder' check present (not just enum)",
    '"coder" in active' in func_body or "'coder' in active" in func_body,
    'Must have: if "coder" in active: return N.CODER',
)

check(
    "getattr fallback for enum/string comparison",
    "getattr(node" in func_body or "getattr(" in func_body,
    "has() helper must use getattr(node, 'value', node)",
)

check(
    "N.ROUTER returned before coder check",
    re.search(
        r'N\.ROUTER.*return N\.ROUTER.*"coder" in active',
        func_body, re.DOTALL
    ) is not None,
    "ROUTER must be checked before coder string match",
)

coder_pos_in_func    = func_body.find('"coder" in active')
validate_pos_in_func = func_body.find('return N.VALIDATE')

check(
    "N.VALIDATE only reached AFTER coder check",
    coder_pos_in_func != -1
    and validate_pos_in_func != -1
    and coder_pos_in_func < validate_pos_in_func,
    f"In route_after_intake body: "
    f"coder check @ char {coder_pos_in_func}, "
    f"N.VALIDATE @ char {validate_pos_in_func} (coder must come first)",
)

print()


# ────────────────────────────────────────────────────────────
# FIX 2 — post_coder_hook_node.py: _auto_fix_pubspec
# ────────────────────────────────────────────────────────────
print("📌 FIX 2 — _auto_fix_pubspec (post_coder_hook_node.py)")

HOOK_FILE = "engines/strategy_engine/nodes/post_coder_hook_node.py"
hook = read(HOOK_FILE)

check("File exists", bool(hook), HOOK_FILE)

check(
    "_auto_fix_pubspec function defined",
    "def _auto_fix_pubspec(" in hook,
    "Function must be defined at module level",
)

check(
    "SDK regex bump present",
    ">=3.7.0 <4.0.0" in hook and "re.subn" in hook,
    "Must regex-replace SDK min to >=3.7.0",
)

check(
    "flutter_localizations injection present",
    "flutter_localizations" in hook,
    "Must add flutter_localizations when lib/l10n/ exists",
)

check(
    "intl: any injection present",
    "intl: any" in hook,
    "Must add intl: any when lib/l10n/ exists",
)

check(
    "lib/l10n dir check present",
    'os.path.isdir(l10n_dir)' in hook or '"lib", "l10n"' in hook,
    "Must check if lib/l10n/ directory exists before patching",
)

check(
    "subprocess flutter pub get called after patch",
    'subprocess.run' in hook and '"flutter", "pub", "get"' in hook,
    "Must re-run flutter pub get after patching pubspec",
)

# ── Call-order checks: all use WHOLE FILE positions ──────────────────────────
# (extract_function breaks on nested defs inside post_coder_hook_node)

# _has_pubspec call site in whole file
has_pubspec_matches = [m.start() for m in re.finditer(r'_has_pubspec\(project\)', hook)]
has_pubspec_pos = has_pubspec_matches[-1] if has_pubspec_matches else -1

# _auto_fix_pubspec CALL site — exclude the "def _auto_fix_pubspec(" definition line
auto_fix_calls = [
    m.start() for m in re.finditer(r'_auto_fix_pubspec\(', hook)
    if not hook[max(0, m.start() - 4):m.start()].endswith("def ")
]
auto_fix_call_pos = auto_fix_calls[-1] if auto_fix_calls else -1

# full_preflight call that appears AFTER _auto_fix_pubspec call
preflight_all = [m.start() for m in re.finditer(r'full_preflight\(', hook)]
preflight_after_fix = [p for p in preflight_all if p > auto_fix_call_pos]
full_preflight_pos = preflight_after_fix[0] if preflight_after_fix else -1

check(
    "_auto_fix_pubspec called AFTER _has_pubspec check",
    has_pubspec_pos != -1
    and auto_fix_call_pos != -1
    and auto_fix_call_pos > has_pubspec_pos,
    f"_has_pubspec @ char {has_pubspec_pos}, "
    f"_auto_fix_pubspec call @ char {auto_fix_call_pos}",
)

print()


# ────────────────────────────────────────────────────────────
# FIX 3 — validation_node.py: fix_l10n guard + SKILL.md strip
# ────────────────────────────────────────────────────────────
print("📌 FIX 3 — fix_l10n guard + SKILL.md strip (validation_node.py)")

VAL_FILE = "engines/strategy_engine/nodes/validation_node.py"
val = read(VAL_FILE)

check("File exists", bool(val), VAL_FILE)

check(
    "_extract_user_request helper defined",
    "def _extract_user_request(" in val,
    "Must strip SKILL.md content before needs_l10n check — "
    "SKILL.md contains 'Vietnamese' causing false positive on every Flutter app",
)

check(
    "SKILL.md separator stripped",
    "SKILL GUIDE" in val or "DEPT SKILL GUIDE" in val,
    "Separator list must include 'SKILL GUIDE' or 'DEPT SKILL GUIDE'",
)

check(
    "l10n keyword list includes all expected terms",
    all(k in val for k in ["l10n", "localiz", "i18n", "multilang", "vietnamese"]),
    "Keyword list must include: l10n, localiz, i18n, multilang, vietnamese",
)

# ── Scoped checks: look ONLY inside validation_node() body ──────────────────
val_node_body = extract_function(val, "validation_node")

check(
    "_extract_user_request used inside validation_node",
    "_extract_user_request(" in val_node_body,
    "Must call _extract_user_request(original_request) inside validation_node()",
)

check(
    "needs_l10n variable assigned inside validation_node",
    "needs_l10n" in val_node_body,
    "Must assign needs_l10n inside validation_node() after _extract_user_request",
)

check(
    "_fix_l10n call inside needs_l10n condition",
    # Allow print or other lines between 'if needs_l10n:' and '_fix_l10n('
    re.search(
        r'if needs_l10n\s*:\s*\n(?:\s+[^\n]+\n)*\s+_?fix_l10n\(',
        val_node_body,
    ) is not None,
    "_fix_l10n() must appear inside 'if needs_l10n:' block",
)

check(
    "_fix_l10n not called unconditionally in validation_node",
    not re.search(
        r'^\s{0,8}_?fix_l10n\(',
        val_node_body,
        re.MULTILINE,
    ),
    "_fix_l10n must NOT appear at top-level in validation_node()",
)

print()

# ────────────────────────────────────────────────────────────
# FIX 4 — entry.py: stale app_localizations.dart deletion
# ────────────────────────────────────────────────────────────
print("📌 FIX 4 — stale app_localizations.dart deletion (entry.py)")

ENTRY_FILE = "engines/flutter_engine/entry.py"
entry = read(ENTRY_FILE)

check("File exists", bool(entry), ENTRY_FILE)

check(
    "_create_l10n_arb_files function present",
    "def _create_l10n_arb_files(" in entry,
    "Function must exist",
)

check(
    "app_localizations.dart deletion present",
    "app_localizations.dart" in entry and "os.remove" in entry,
    "Must call os.remove() on stale app_localizations.dart",
)

check(
    "app_localizations_en.dart deletion present",
    "app_localizations_en.dart" in entry,
    "Must also delete app_localizations_en.dart",
)

check(
    "app_localizations_vi.dart deletion present",
    "app_localizations_vi.dart" in entry,
    "Must also delete app_localizations_vi.dart",
)

arb_func_body    = extract_function(entry, "_create_l10n_arb_files")
early_return_pos = arb_func_body.find("if not needs_l10n(")
deletion_pos     = arb_func_body.find("app_localizations.dart")

check(
    "Deletion happens BEFORE needs_l10n early return",
    deletion_pos != -1
    and early_return_pos != -1
    and deletion_pos < early_return_pos,
    f"In _create_l10n_arb_files body: "
    f"deletion @ char {deletion_pos}, "
    f"needs_l10n guard @ char {early_return_pos} "
    f"(deletion must come first)",
)

print()


# ────────────────────────────────────────────────────────────
# BONUS — Python syntax check on all 4 modified files
# ────────────────────────────────────────────────────────────
print("📌 BONUS — Python syntax check on all modified files")

for label, rel_path in [
    ("langgraph_engine.py",     LANG_FILE),
    ("post_coder_hook_node.py", HOOK_FILE),
    ("validation_node.py",      VAL_FILE),
    ("entry.py",                ENTRY_FILE),
]:
    full_path = os.path.join(ROOT, rel_path)
    if not os.path.exists(full_path):
        check(f"Syntax: {label}", False, "File not found")
        continue
    try:
        with open(full_path, encoding="utf-8") as f:
            source = f.read()
        ast.parse(source)
        check(f"Syntax: {label}", True, "No syntax errors")
    except SyntaxError as e:
        check(
            f"Syntax: {label}", False,
            f"SyntaxError at line {e.lineno}: {e.msg}",
        )

print()


# ────────────────────────────────────────────────────────────
# SUMMARY
# ────────────────────────────────────────────────────────────
passed = sum(1 for _, p, _ in results if p)
failed = sum(1 for _, p, _ in results if not p)
total  = len(results)

print("━" * 60)
print(f"  RESULT: {passed}/{total} checks passed    {failed} failed")
print("━" * 60)

if failed == 0:
    print("\n  🚀 All patches verified — safe to run the full pipeline!\n")
else:
    print(f"\n  🔧 Fix the {failed} failing check(s) above before running.\n")
    sys.exit(1)