#engines/flutter_engine/request_gates.py


from __future__ import annotations

import os
import re


# ── Intent detectors ──────────────────────────────────────────────────────────
def needs_l10n(request: str) -> bool:
    req = (request or "").lower()
    return any(re.search(p, req) for p in [
        r"\bl10n\b", r"\bi18n\b",
        r"locali[sz]",                          # localize / localise / localization
        r"internationali[sz]",
        r"\barb\b",
        r"language support",
        r"multi[- ]language", r"multilingual",
        r"translation", r"translate",
        r"\blocale\b",
        r"\bvietnamese\b",                      # bare "vietnamese" triggers l10n
        r"english and viet", r"english and vietnamese",
        r"\ben\s*\+\s*vi\b", r"\ben\+vi\b",
        r"vietnamese language",
        r"ti[eế]ng vi[eệ]t",
    ])


def needs_vietnamese(request: str) -> bool:
    req = (request or "").lower()
    return any(re.search(p, req) for p in [
        r"\bvietnamese\b", r"ti[eế]ng vi[eệ]t", r"\bvi-vn\b",
        r"\benglish and viet\b", r"\benglish and vietnamese\b",
        r"\ben\s*\+\s*vi\b", r"\ben\+vi\b",
    ])


def needs_app_dart(request: str) -> bool:
    req = (request or "").lower()
    return any(re.search(p, req) for p in [
        r"\brouter\b", r"\broutes\b", r"\bgo_router\b", r"\bauto_route\b",
        r"\bnavigation\b", r"\bnavigator 2\b", r"\bdeep link",
        r"\bbottom nav", r"\btab navigation\b", r"\bdrawer navigation\b",
        r"\bshell route\b", r"\bmulti[- ]screen\b",
        r"\bmultiple screens?\b", r"\b(two|2|three|3)\s+screens?\b",
    ])


def needs_hive(request: str) -> bool:
    req = (request or "").lower()
    return any(re.search(p, req) for p in [
        r"\bhive\b", r"\bhive_flutter\b", r"@hivetype", r"@hivefield",
    ])


def needs_freezed(request: str) -> bool:
    req = (request or "").lower()
    return any(re.search(p, req) for p in [
        r"\bfreezed\b", r"\bunion\b.*\bclass\b", r"\bsealed\b.*\bclass\b",
        r"immutable model", r"copyWith",
    ])


# ── Filesystem scanners (single-pass) ─────────────────────────────────────────
_SKIP_DIRS = {".dart_tool", "build", ".git", "__pycache__"}

_CODEGEN_MARKERS = (
    "@HiveType",
    "@JsonSerializable",
    "@freezed",
    ".freezed.dart",
    ".g.dart",
)


def scan_lib_codegen(project_path: str) -> tuple[bool, bool]:
    """
    Single os.walk over lib/.
    Returns (has_hive, needs_build_runner).
    Replaces separate has_hive_annotations + needs_build_runner calls.
    """
    lib = os.path.join(project_path, "lib")
    if not os.path.isdir(lib):
        return False, False

    has_hive = False
    needs_br = False

    for root, dirs, files in os.walk(lib):
        dirs[:] = [d for d in dirs if d not in _SKIP_DIRS]
        for fname in files:
            if not fname.endswith(".dart") or fname.endswith(".g.dart"):
                continue
            try:
                content = open(os.path.join(root, fname), encoding="utf-8").read()
            except Exception:
                continue
            if "@HiveType" in content:
                has_hive = True
            if any(m in content for m in _CODEGEN_MARKERS):
                needs_br = True
            if has_hive and needs_br:
                return has_hive, needs_br  # early exit

    return has_hive, needs_br


# Keep these as thin wrappers for backward compatibility
def has_hive_annotations(project_path: str) -> bool:
    has_hive, _ = scan_lib_codegen(project_path)
    return has_hive


def needs_build_runner(project_path: str) -> bool:
    _, needs_br = scan_lib_codegen(project_path)
    return needs_br


# ── File gate ─────────────────────────────────────────────────────────────────
def is_file_gated_out(filepath: str, request: str, project_path: str = "") -> bool:
    low = filepath.replace("\\", "/").lower()
    if low.endswith("lib/app.dart") and not needs_app_dart(request):
        return True
    if low.endswith("l10n.yaml") and not needs_l10n(request):
        return True
    if low.endswith("lib/l10n/app_en.arb") and not needs_l10n(request):
        return True
    if low.endswith("lib/l10n/app_vi.arb") and not (needs_l10n(request) and needs_vietnamese(request)):
        return True
    if low.endswith(".g.dart") and not (needs_hive(request) or has_hive_annotations(project_path)):
        return True
    if low.endswith(".freezed.dart") and not (needs_freezed(request) or needs_build_runner(project_path)):
        return True
    return False


def filter_required_files(
    files: list[str],
    request: str,
    project_path: str = "",
) -> list[str]:
    """Drop any file that is gated out for this request."""
    return [f for f in files if not is_file_gated_out(f, request, project_path)]


def _log(msg: str) -> None:
    try:
        from core.utils import log_to_file
        log_to_file(msg)
    except Exception:
        pass
    # TEMP: debug mirror to terminal
    print(msg)