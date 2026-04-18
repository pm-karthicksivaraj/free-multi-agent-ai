# ============================================================
# engines/strategy_engine/nodes/prompt_builder.py — v10.0
#
# Dedicated coder prompt builder.
# Extracted from coder_node v9.0 with minimal changes.
# ============================================================
from __future__ import annotations

import os
import re
from typing import Any, Dict, List, Tuple

from meta_orchestrator.state import BuildState
from meta_orchestrator.langgraph_engine import _resolve_mode as _resolve_mode_lg

MAX_PROMPT_CHARS = int(os.getenv("CODER_PROMPT_CHARS", "18000"))
MAX_EXISTING_FILES_PREVIEW = 40
MAX_REQUIRED_FILES_PREVIEW = 60


# ── Small helpers copied from v9 coder_node ───────────────────


def _resolve_project_path(state: Dict[str, Any]) -> str:
    for key in ("output_dir", "project_path"):
        value = state.get(key)
        if isinstance(value, str) and value.strip():
            return value.strip()
    return ""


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


def _is_safe_relative_path(path: str) -> bool:
    normalized = os.path.normpath(path).replace("\\", "/")
    if not normalized or normalized == ".":
        return False
    if normalized.startswith("../") or normalized == "..":
        return False
    if os.path.isabs(path):
        return False
    return True


def _resolve_existing_files(state: Dict[str, Any], project_path: str) -> List[str]:
    raw = state.get("existing_files") or []
    normed: List[str] = []
    for p in raw:
        s = str(p or "").strip()
        if not s:
            continue
        if project_path and os.path.isabs(s):
            try:
                s = os.path.relpath(s, project_path)
            except Exception:
                pass
        normed.append(_norm_rel(s))
    return _unique_keep_order(normed)


def _compact_block(text: str, limit: int) -> str:
    text = str(text or "").strip()
    if len(text) <= limit:
        return text
    return text[: max(0, limit - 40)] + "\n...[truncated]..."


def _safe_truncate(text: str, limit: int = MAX_PROMPT_CHARS) -> str:
    if len(text) <= limit:
        return text
    cutoff = max(limit - 200, 0)
    return text[:cutoff] + (
        "\n\n...[PROMPT TRUNCATED — increase CODER_PROMPT_CHARS or reduce request size]..."
    )


def _compose_prompt_sections(sections: List[Tuple[str, int]]) -> str:
    if not sections:
        return ""
    chunks: List[str] = []
    total = 0
    for text, budget in sections:
        text = _compact_block(text, budget).strip()
        if not text:
            continue
        piece = text + "\n\n"
        if total + len(piece) > MAX_PROMPT_CHARS:
            remaining = MAX_PROMPT_CHARS - total
            if remaining > 120:
                chunks.append(_safe_truncate(piece, remaining))
            break
        chunks.append(piece)
        total += len(piece)
    return "".join(chunks).strip()


def _detect_stack(
    request: str,
    framework: str,
    project_type: str,
    domain: str,
    language: str,
) -> Dict[str, bool]:
    hay = " ".join([
        request or "",
        framework or "",
        project_type or "",
        domain or "",
        language or "",
    ]).lower()

    return {
        "flutter": any(k in hay for k in ["flutter", "dart"]),
        "react": any(k in hay for k in ["react", "next.js", "nextjs", "next ", "tsx", "jsx"]),
        "vue": any(k in hay for k in ["vue", "nuxt"]),
        "angular": "angular" in hay,
        "node": any(k in hay for k in ["node", "express", "nestjs", "nest "]),
        "python_api": any(k in hay for k in ["fastapi", "django", "flask", "python api"]),
        "devops": any(k in hay for k in ["docker", "kubernetes", "helm", "terraform", "ansible", "ci/cd", "github actions", "devops"]),
        "data": any(k in hay for k in ["pandas", "spark", "airflow", "etl", "pipeline", "data engineering"]),
        "ml": any(k in hay for k in ["ml", "machine learning", "pytorch", "tensorflow", "model training", "inference"]),
        "mobile_native": any(k in hay for k in ["swift", "kotlin", "android native", "ios native"]),
    }


_LANG_NAME_MAP: Dict[str, str] = {
    "english": "en", "vietnamese": "vi", "french": "fr", "german": "de", "spanish": "es",
    "portuguese": "pt", "japanese": "ja", "chinese": "zh", "korean": "ko", "arabic": "ar",
    "hindi": "hi", "italian": "it", "russian": "ru", "turkish": "tr", "thai": "th",
    "dutch": "nl", "polish": "pl", "swedish": "sv", "norwegian": "no", "danish": "da",
    "finnish": "fi", "indonesian": "id", "malay": "ms", "hebrew": "he",
}


def _needs_i18n(request: str) -> bool:
    req = request.lower()
    patterns = [
        r"\bl10n\b", r"\bi18n\b", r"\bintl\b", r"locali[sz]", r"translation",
        r"multilingual", r"multi[- ]language", r"\barb\b", r"locale", r"language support",
    ]
    return any(re.search(p, req) for p in patterns)


def _detect_locales(request: str) -> List[str]:
    request = request or ""
    found: List[str] = []

    for m in re.finditer(r"\b([a-z]{2})(?:-[A-Z]{2})?\b", request, re.IGNORECASE):
        code = m.group(1).lower()
        if code in _LANG_NAME_MAP.values() and code not in found:
            found.append(code)

    lowered = request.lower()
    for name, code in _LANG_NAME_MAP.items():
        if name in lowered and code not in found:
            found.append(code)

    if _needs_i18n(request) and "en" not in found:
        found.insert(0, "en")

    return found


def _sanitize_required_files(state: Dict[str, Any], request: str) -> List[str]:
    # For now, just use state["required_files"]; v9 logic can be moved here if needed
    raw = state.get("required_files") or []
    out: List[str] = []
    for item in raw:
        rel = _norm_rel(item)
        if not rel or not _is_safe_relative_path(rel):
            continue
        out.append(rel)
    return _unique_keep_order(out)


def _resolve_mode_local(state: Dict[str, Any]) -> str:
    return _resolve_mode_lg(state)

def build_coder_prompt(request: str, persona: Any, state: Dict[str, Any] | BuildState) -> str:
    """
    Build the full coder prompt, including:
      - persona context
      - project snapshot
      - required/existing files
      - checklist, planner/contract/design context
      - stack-specific rules
      - universal rules + output format
    """
    st: Dict[str, Any] = dict(state)  # make sure we have a mutable dict
    project_path = _resolve_project_path(st)
    mode = _resolve_mode_local(st)
    framework = str(st.get("framework", "") or "")
    language = str(st.get("language", "") or "")
    domain = str(st.get("domain", "") or "")
    project_type = str(st.get("project_type", "") or "")
    package_name = str(st.get("package_name", "") or "")
    existing_files = _resolve_existing_files(st, project_path)
    required_files = _sanitize_required_files(st, request)
    checklist = st.get("checklist") or []
    project_context = st.get("project_context") or ""
    plan = str(st.get("plan", "") or "").strip()
    api_contract = str(st.get("api_contract", "") or "").strip()
    design_system = str(st.get("design_system", "") or "").strip()
    current_task_id = str(st.get("current_task_id", "") or st.get("active_task_id", "") or "")
    detected_locales = st.get("detected_locales") or _detect_locales(request)

    persona_context = (
        getattr(persona, "system_prompt", "").strip()
        or f"You are a {getattr(persona, 'title', 'Senior Engineer')} with "
           f"{getattr(persona, 'years_experience', 8)}+ years of experience."
    )

    task_scope = "FULL IMPLEMENTATION"
    if current_task_id.endswith("_infra"):
        task_scope = "INFRASTRUCTURE PASS ONLY"
    elif current_task_id.endswith("_features"):
        task_scope = "FEATURE PASS ONLY"

    required_files_block = (
        "\n".join(f"- {p}" for p in required_files[:MAX_REQUIRED_FILES_PREVIEW])
        if required_files else "- Derive the minimal correct file set from the request."
    )
    existing_files_block = (
        "\n".join(f"- {p}" for p in existing_files[:MAX_EXISTING_FILES_PREVIEW])
        if existing_files else "- (no existing files provided)"
    )
    checklist_block = (
        "\n".join(f"- {c}" for c in checklist[:30])
        if checklist else "- Derive the implementation checklist from the request."
    )
    locale_block = (
        f"Locales requested or inferred: {', '.join(detected_locales)}"
        if detected_locales else "Locales requested or inferred: none"
    )
    mode_block = (
        "EXISTING CODEBASE — modify relevant files, preserve unrelated code, "
        "avoid unnecessary new infra files."
        if mode == "existing"
        else "NEW PROJECT — create the minimum correct scaffold for the requested stack."
    )

    stack_rules = _build_stack_rules(
        request=request,
        framework=framework,
        project_type=project_type,
        domain=domain,
        language=language,
        package_name=package_name,
    )

    sections: List[Tuple[str, int]] = [
        (persona_context, 1200),
        (f"""
TASK SCOPE:
- Scope: {task_scope}
- Request: {request}
""".strip(), 3000),
        (f"""
PROJECT SNAPSHOT:
- Path: {project_path or "(not provided)"}
- Mode: {mode}
- Framework: {framework or "(auto-detect)"}
- Language: {language or "(auto-detect)"}
- Domain: {domain or "(auto-detect)"}
- Project type: {project_type or "(auto-detect)"}
- Package/service name: {package_name or "(derive if needed)"}
- Rule: {mode_block}
- {locale_block}
""".strip(), 1800),
        (f"""
REQUIRED FILES — YOU MUST WRITE ALL OF THESE:
{required_files_block}

CRITICAL: Output one ===FILE: ..=== block for EVERY path listed above.
Do NOT skip any file. Do NOT merge files together.
Write them in the exact order listed.
If a file has no content yet, write a valid minimal stub — never omit it.
""".strip(), 2400),
        (f"""
EXISTING FILES:
{existing_files_block}
""".strip(), 2200),
        (f"""
FEATURE CHECKLIST:
{checklist_block}
""".strip(), 1600),
        (f"""
PLANNER CONTEXT:
{_compact_block(plan, 3000)}
""".strip() if plan else "", 3200),
        (f"""
API CONTRACT:
{_compact_block(api_contract, 2400)}
""".strip() if api_contract else "", 2600),
        (f"""
PROJECT CONTEXT:
{_compact_block(project_context, 1800)}
""".strip() if project_context else "", 2000),
        (f"""
DESIGN SYSTEM:
{_compact_block(design_system, 1500)}
""".strip() if design_system else "", 1700),
        (stack_rules, 2200),
        ("""
UNIVERSAL RULES:
1. Implement exactly what the request requires; do not add speculative architecture.
2. Return COMPLETE files only — no TODOs, no stubs, no placeholders, no ellipses.
3. Use ecosystem-appropriate stable dependency versions; do not invent fake packages.
4. Keep configuration, runtime entry points, and business logic in separate files when complexity justifies it.
5. Use environment variables for secrets and environment-specific values.
6. If working in an existing codebase, prefer modifying existing files over creating new core files.
7. Do not emit prose, explanations, or markdown outside the file blocks.
8. If a file from the REQUIRED FILES list seems unnecessary, output it anyway as a valid minimal stub.
9. Every path in REQUIRED FILES MUST appear as a ===FILE: path=== block in your output.
""".strip(), 1800),
        ("""
OUTPUT FORMAT — MANDATORY:
===FILE: relative/path/to/file===
<complete file contents>

===FILE: another/path/to/file===
<complete file contents>
""".strip(), 700),
    ]

    return _compose_prompt_sections(sections)


def _build_stack_rules(
    request: str,
    framework: str,
    project_type: str,
    domain: str,
    language: str,
    package_name: str,
) -> str:
    stack = _detect_stack(request, framework, project_type, domain, language)
    blocks: List[str] = []

    if stack["flutter"]:
        pkg = package_name or "(derive from project name)"
        blocks.append(f"""
FLUTTER RULES:
- Use package name `{pkg}` consistently in pubspec.yaml and package imports.
- Never use relative imports across lib/ subdirectories.
- Only add l10n files if localisation is explicitly requested.
- Only add build_runner / hive_generator if code generation or Hive models are actually used.
- Keep main.dart minimal unless routing, app shell, or initialization layers are requested.
""".strip())

    if stack["react"] or stack["vue"] or stack["angular"]:
        blocks.append("""
WEB FRONTEND RULES:
- Use TypeScript unless JavaScript is explicitly requested.
- Keep component boundaries clear; avoid dumping all logic into one page.
- Only add state libraries, routers, or i18n frameworks if requested or clearly required.
- For existing codebases, preserve established file conventions and import style.
""".strip())

    if stack["python_api"] or stack["node"]:
        blocks.append("""
BACKEND RULES:
- Put dependency manifests first.
- Use environment variables for secrets and environment-specific values.
- Keep schema/model, service, and route layers separate when the request is non-trivial.
- Add auth, caching, queues, or background workers only when requested.
""".strip())

    if stack["devops"]:
        blocks.append("""
DEVOPS RULES:
- Prefer idempotent, reproducible infrastructure definitions.
- Never hardcode secrets or cloud account identifiers.
- Generate CI/CD, Docker, Kubernetes, Helm, or Terraform files only when requested.
- Include comments only where they improve operability or safety.
""".strip())

    if stack["data"] or stack["ml"]:
        blocks.append("""
DATA / ML RULES:
- Make entry points, configs, and dependencies explicit.
- Separate data loading, transforms, training/inference, and utilities.
- Avoid notebook-style code in production modules unless notebooks are explicitly requested.
- No fake metrics, mock checkpoints, or placeholder model paths.
""".strip())

    if not blocks:
        blocks.append("""
GENERAL RULES:
- Write the dependency manifest first when the stack has one.
- Favor the minimum correct architecture over unnecessary abstractions.
- Do not invent infrastructure, services, or files that the request does not justify.
""".strip())

    return "\n\n".join(blocks)