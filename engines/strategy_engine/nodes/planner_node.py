# ============================================================
# engines/strategy_engine/nodes/planner_node.py — v3
#
# FIXES vs v2:
#   C1  except block safe — persona/prog/iteration pre-initialised
#       before the inner try so the except never raises NameError.
#   C2  release_agent_slot guarded — ImportError no longer leaves
#       agent_name unset when the outer finally runs.
#   C3  NodeProgress fallback rewritten — duplicate method defs
#       removed; single clean __init__(self, *a, **kw).
#   C4  BuildState try/except had identical branches — fixed to a
#       single import with a genuine dict-fallback in the except.
#   C5  Package name extraction: request is scanned for an explicit
#       "package name: X" or "package: X" pattern FIRST before ever
#       calling sanitize_package_name — fixes original_requestbuild…
#   L1  switch_for_agent / eject_after_agent use agent_name, not
#       the hardcoded string "planner".
#   L2  "pkg_name" in locals() replaces the incorrect dir() call.
#   L3  todos_written reflects actual write outcome, not always True.
#   L4  needs_regeneration: False added to all non-rejection paths.
#   L5  Dead module-level `from meta_orchestrator import state`
#       removed — it was shadowed by the function parameter anyway.
#   L6  _DOMAIN_CFG_OK computed once at function entry, not twice.
#   L7  _split_flutter_task is now fully dynamic — it partitions
#       whatever required_files the planner extracted from the plan
#       into infra vs feature groups by path pattern.  Zero hardcoded
#       filenames.
#   L8  Hardcoded app_vi.arb removed — locales are extracted from
#       the request text at runtime.
#   L9  Docstring moved to immediately after `def planner_node`.
#   D1  FLUTTER_ARCH_RULES only injected when framework == Flutter.
#   D2  _make_initial_tasks is complexity-aware: simple→3 tasks,
#       moderate→4 tasks (+ integration), complex→5 tasks (+ UX
#       review and integration).
#   D3  _split_flutter_task is wired in: after tasks are built, if
#       Flutter domain and the implement task file-count > 8, it is
#       split into infra + feature sub-tasks automatically.
# ============================================================
from __future__ import annotations

import os
import re
import sys
import traceback
from typing import TYPE_CHECKING, Any, Dict, List, Optional

# ── Project root on sys.path ─────────────────────────────────
# File lives at: engines/strategy_engine/nodes/planner_node.py
# Root is 3 levels up.
_NODE_DIR     = os.path.dirname(os.path.abspath(__file__))
_ENGINE_DIR   = os.path.abspath(os.path.join(_NODE_DIR, ".."))
_PROJECT_ROOT = os.path.abspath(os.path.join(_ENGINE_DIR, "..", ".."))
_META_DIR     = os.path.join(_PROJECT_ROOT, "meta_orchestrator")

for _p in (_PROJECT_ROOT, _META_DIR):
    if _p not in sys.path:
        sys.path.insert(0, _p)

# ── Lazy / guarded imports ────────────────────────────────────

# FIX C3: single clean fallback — no duplicate method definitions
try:
    from core.progress_display import NodeProgress
except ImportError:
    class NodeProgress:  # type: ignore
        def __init__(self, *a, **kw): pass
        def start(self): pass
        def stop(self, label: str = "", color: str = "") -> None: pass
        def set_active(self, node: str) -> None: pass
        def __enter__(self): return self
        def __exit__(self, *_) -> bool: return False

# FIX C4: single import with a genuine fallback in except
try:
    from meta_orchestrator.state import BuildState, compute_error_hash
except ImportError:
    BuildState = dict  # type: ignore
    def compute_error_hash(value) -> str:  # type: ignore
        return str(abs(hash(str(value))))

# FIX C2: guard the import so agent_name is always defined before use
try:
    from core.model_manager import release_agent_slot as _release_agent_slot
    _RELEASE_OK = True
except ImportError:
    _RELEASE_OK = False
    def _release_agent_slot(name: str) -> None: pass  # type: ignore

try:
    from model_manager import switch_for_agent, eject_after_agent
    _MM_OK = True
except ImportError:
    _MM_OK = False
    def switch_for_agent(role: str) -> None: pass   # type: ignore
    def eject_after_agent(role: str) -> None: pass  # type: ignore

try:
    from meta_orchestrator.task_model import Task
    from meta_orchestrator.task_engine import tasks_to_dicts
    from meta_orchestrator.memory.tasks import save_tasks
    _TASK_OK = True
except ImportError:
    _TASK_OK = False
    Task = None  # type: ignore
    def tasks_to_dicts(t): return []   # type: ignore
    def save_tasks(t): pass            # type: ignore

try:
    from meta_orchestrator.persona_manager import select_department_persona
    _PERSONA_OK = True
except ImportError:
    _PERSONA_OK = False
    def select_department_persona(state, department=""):  # type: ignore
        class _FP:
            role_id = "planner"
            department = "product_development"
        return _FP()

try:
    from meta_orchestrator.todos_engine import TodosEngine
    _TODOS_OK = True
except ImportError:
    _TODOS_OK = False

try:
    from memory.vector_store import load_lessons_semantic as load_lessons
    _LESSONS_OK = True
except ImportError:
    _LESSONS_OK = False
    def load_lessons(domain="", request="", top_k=6, max_chars=2000) -> str:  # type: ignore
        return ""

try:
    from core.config import get_domain, get_department
    _DOMAIN_CFG_OK = True
except ImportError:
    _DOMAIN_CFG_OK = False
    get_domain = get_department = None  # type: ignore


# ── LLM lazy loader ───────────────────────────────────────────

def _get_planner_llm():
    try:
        from llm_config import qwen3_8b
        return qwen3_8b
    except ImportError:
        try:
            from llm_config import qwen25_coder
            return qwen25_coder
        except ImportError as e:
            raise RuntimeError(f"No LLM available for planner_node: {e}") from e


def _log(msg: str) -> None:
    try:
        from core.utils import log_to_file
        log_to_file(msg)
    except Exception:
        pass


# ══════════════════════════════════════════════════════════════
# ARCHITECTURE RULE BLOCKS — injected only for the matching stack
# ══════════════════════════════════════════════════════════════

FLUTTER_ARCH_RULES = """
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
FLUTTER 3.x ARCHITECTURE RULES — MANDATORY
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
STATE MANAGEMENT:
  ✅ Use whatever state management is requested (Provider, Riverpod, Bloc).
  ✅ If not specified, choose Provider (ChangeNotifier) for simple/moderate
     complexity or Riverpod for complex apps.
  ✅ MultiProvider at root in main() wrapping MaterialApp.
  ❌ NEVER: setState for cross-widget state.

NAVIGATION:
  ✅ GoRouter — define all routes in lib/core/router.dart.
  ✅ Named routes with typed parameters.
  ❌ NEVER: Navigator.pushNamed with raw strings.
  ❌ NEVER: context.mounted check missing after async gap.

LOCAL STORAGE:
  ✅ Hive — every model: @HiveType(typeId: N), @HiveField(N).
  ✅ part '<filename>.g.dart'; in every Hive model file — filename must
     match the .dart filename exactly (todo_model.dart → todo_model.g.dart).
  ✅ Hive.initFlutter() in main() before runApp().
  ❌ NEVER: Access a Hive box before openBox() completes.

LOCALISATION:
  ✅ Detect all required locales from the request and generate an ARB file
     for EVERY locale mentioned.
  ✅ All ARB files must have identical keys.
  ✅ flutter_localizations + flutter gen-l10n.
  ✅ generate: true in pubspec.yaml.
  ❌ NEVER: Hardcode user-visible strings in widgets.

THEME:
  ✅ ColorScheme.fromSeed() only — light + dark variants.
  ❌ NEVER: accentColor, primarySwatch, primaryColor.

BUILD PIPELINE:
  flutter pub get
  flutter pub run build_runner build --delete-conflicting-outputs
  flutter gen-l10n
  flutter analyze  # must return ZERO errors

PUBSPEC:
  ✅ intl: any (never pinned to a specific version).
  ✅ generate: true under the flutter: key.
  ✅ hive_generator + build_runner in dev_dependencies.
  ✅ Package name must exactly match the requested package name.
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
"""

_ARCH_RULES_BY_FRAMEWORK: dict = {
    "flutter":     FLUTTER_ARCH_RULES,
    "dart":        FLUTTER_ARCH_RULES,
    # Add React Native, Expo, etc. here as needed
}

def _get_arch_rules(framework: str, request: str) -> str:
    """Return architecture rules only for the detected framework. Never hardcode."""
    fw = (framework or "").lower()
    req = (request or "").lower()
    for key, rules in _ARCH_RULES_BY_FRAMEWORK.items():
        if key in fw or key in req:
            return rules
    return ""   # No rules for unknown frameworks — let the LLM decide.


# ══════════════════════════════════════════════════════════════
# PACKAGE NAME EXTRACTION
# ══════════════════════════════════════════════════════════════

def _extract_package_name_from_request(request: str) -> str:
    """
    FIX C5: Extract an explicit package name from the request text before
    ever calling sanitize_package_name.

    Matches patterns like:
      "Package name: com.example.myapp"
      "package: my_app"
      "name: fluttertodo"
      "pub package name: my_package"
    """
    patterns = [
        r"package\s+name\s*[:\-]\s*([\w.]+)",
        r"pub\.?dev\s+name\s*[:\-]\s*([\w.]+)",
        r"\bpackage\s*[:\-]\s*([\w.]+)",
        r"\bapp\s+name\s*[:\-]\s*([\w.]+)",
    ]
    for pat in patterns:
        m = re.search(pat, request, re.IGNORECASE)
        if m:
            candidate = m.group(1).strip().rstrip(".")
            # Validate: must look like a package name (not a sentence fragment)
            if re.match(r"^[a-z][a-z0-9_.]*$", candidate, re.IGNORECASE) and len(candidate) > 2:
                # Normalise: com.example.myapp → my_app (Dart package name)
                parts = candidate.split(".")
                dart_name = parts[-1].lower().replace("-", "_")
                if dart_name and re.match(r"^[a-z][a-z0-9_]*$", dart_name):
                    return dart_name
    return ""


# ══════════════════════════════════════════════════════════════
# SECTION EXTRACTORS
# ══════════════════════════════════════════════════════════════

def _extract_section(text: str, start_marker: str, end_marker: Optional[str]) -> str:
    """Case-insensitive extraction between markers."""
    idx = text.find(start_marker)
    if idx == -1:
        idx = text.lower().find(start_marker.lower())
    if idx == -1:
        return ""
    idx += len(start_marker)
    if end_marker:
        end_idx = text.find(end_marker, idx)
        if end_idx == -1:
            end_idx = text.lower().find(end_marker.lower(), idx)
        return text[idx:end_idx].strip() if end_idx != -1 else text[idx:].strip()
    return text[idx:].strip()


def _extract_prd(text: str) -> str:
    prd = _extract_section(text, "## PRD", "## PLAN")
    if not prd:
        prd = _extract_section(text, "## PRODUCT REQUIREMENTS", "## PLAN")
    return prd


def _extract_checklist(plan: str) -> List[str]:
    checklist: List[str] = []
    feat_section = _extract_section(plan, "### FEATURES", "###")
    if not feat_section:
        feat_section = plan
    for line in feat_section.splitlines():
        s = line.strip()
        m = re.match(r"^[-*•]\s+(.+)$", s) or re.match(r"^\d+\.\s+(.+)$", s)
        if m:
            item = m.group(1).strip()
            if len(item) > 5 and item not in checklist:
                checklist.append(item)
    return checklist[:20]


def _extract_required_files(plan: str) -> List[str]:
    """Extract file paths from PROJECT STRUCTURE section — any framework."""
    files: List[str] = []
    struct = _extract_section(plan, "### PROJECT STRUCTURE", "###")
    if not struct:
        struct = _extract_section(plan, "project structure", "###")
    for line in struct.splitlines():
        # Match any relative file path that contains a dot (extension)
        m = re.search(r"((?:lib|src|test|assets|android|ios|web)/[\w/]+\.\w+)", line)
        if m:
            rel = m.group(1)
            if rel not in files:
                files.append(rel)
        # Also match root-level config files
        m2 = re.search(r"\b(pubspec\.yaml|package\.json|requirements\.txt|"
                        r"analysis_options\.yaml|l10n\.yaml|tsconfig\.json)\b", line)
        if m2:
            name = m2.group(1)
            if name not in files:
                files.append(name)
    return files[:30]


def _extract_locales_from_request(request: str) -> List[str]:
    """
    FIX L8: Detect locale codes from the request — never hardcode a language.

    Finds patterns like:
      "EN + VI"  → ["en", "vi"]
      "English, French, German"  → ["en", "fr", "de"]
      "localisation in Japanese"  → ["ja"]
      "i18n: en, es, pt-BR"  → ["en", "es", "pt"]
    """
    # Map common English language names to BCP-47 codes
    LANG_NAME_MAP = {
        "english": "en", "vietnamese": "vi", "french": "fr",
        "german": "de", "spanish": "es", "portuguese": "pt",
        "japanese": "ja", "chinese": "zh", "korean": "ko",
        "arabic": "ar", "hindi": "hi", "italian": "it",
        "russian": "ru", "turkish": "tr", "thai": "th",
        "dutch": "nl", "polish": "pl", "swedish": "sv",
        "norwegian": "no", "danish": "da", "finnish": "fi",
        "indonesian": "id", "malay": "ms", "hebrew": "he",
    }
    found: List[str] = []

    # Explicit ISO codes: "EN + VI", "en, fr", "en-US"
    for m in re.finditer(r"\b([a-z]{2})(?:-[A-Z]{2})?\b", request, re.IGNORECASE):
        code = m.group(1).lower()
        # Only accept known ISO 639-1 two-letter codes (simple heuristic: in our map values)
        if code in LANG_NAME_MAP.values() and code not in found:
            found.append(code)

    # English language names: "English and Vietnamese"
    for name, code in LANG_NAME_MAP.items():
        if name in request.lower() and code not in found:
            found.append(code)

    # Always include English as the template locale if any localisation is mentioned
    i18n_keywords = ["localiz", "localis", "i18n", "l10n", "arb", "intl",
                     "translation", "language", "multilingual"]
    needs_l10n = any(k in request.lower() for k in i18n_keywords)
    if needs_l10n and "en" not in found:
        found.insert(0, "en")

    return found if found else []


# ══════════════════════════════════════════════════════════════
# VALIDATORS
# ══════════════════════════════════════════════════════════════

_REQUIRED_PLAN_SECTIONS = [
    "project structure",
    "state management",
    "navigation",
    "model",
]

def _validate_plan(plan: str) -> List[str]:
    warnings: List[str] = []
    low = plan.lower()
    for section in _REQUIRED_PLAN_SECTIONS:
        if section not in low:
            warnings.append(f"Plan missing section: '{section}'")
    return warnings


def _validate_contract(contract: str) -> List[str]:
    warnings: List[str] = []
    if not re.search(r"class\s+\w+", contract, re.IGNORECASE):
        warnings.append("API contract defines no classes")
    if not re.search(r"method|property|\-\s+\w+\(", contract, re.IGNORECASE):
        warnings.append("API contract defines no methods or properties")
    return warnings


# ══════════════════════════════════════════════════════════════
# TASK DAG BUILDER
# ══════════════════════════════════════════════════════════════

def _make_initial_tasks(state: Dict[str, Any], checklist: List[str]) -> List[Any]:
    """
    FIX D2: Complexity-aware task DAG.
    simple   → 3 tasks: arch → implement → test
    moderate → 4 tasks: arch → implement → integration → test
    complex  → 5 tasks: arch → implement → integration → ux_review → test
    """
    if not _TASK_OK:
        return []

    project    = state.get("output_dir") or state.get("project_path", "")
    project_id = (state.get("project") or {}).get("id", "") or state.get("run_id", "")
    pkg_name   = state.get("package_name", "my_app")
    complexity = (state.get("complexity") or "simple").lower()

    tasks: List[Any] = []

    t_arch = Task(
        parent_project_id=project_id,
        title="Define architecture & project structure",
        description="Implement architecture and project structure from PLAN section.",
        department="engineering",
        role_required="solution_architect",
        category="feature",
        priority=1,
        tags=["architecture", "design"],
    )
    tasks.append(t_arch)

    t_impl = Task(
        parent_project_id=project_id,
        title="Implement core app features",
        description=f"Implement all core features from PRD/PLAN for package {pkg_name}.",
        department="engineering",
        role_required="senior_flutter_dev",
        category="feature",
        priority=2,
        depends_on=[t_arch.id],
        tags=["implementation"],
        metadata={"acceptance_criteria": checklist},
    )
    tasks.append(t_impl)

    if complexity in ("moderate", "complex"):
        t_int = Task(
            parent_project_id=project_id,
            title="Integration & end-to-end flows",
            description="Wire together all layers and verify end-to-end flows work.",
            department="engineering",
            role_required="senior_flutter_dev",
            category="feature",
            priority=3,
            depends_on=[t_impl.id],
            tags=["integration"],
        )
        tasks.append(t_int)

    if complexity == "complex":
        t_ux = Task(
            parent_project_id=project_id,
            title="UX review and accessibility pass",
            description="Review all screens for UX quality, a11y, and edge cases.",
            department="design",
            role_required="ux_engineer",
            category="review",
            priority=4,
            depends_on=[tasks[-1].id],
            tags=["ux", "accessibility"],
        )
        tasks.append(t_ux)

    t_test = Task(
        parent_project_id=project_id,
        title="Write tests for core flows",
        description="Unit and widget tests for main user flows and edge cases.",
        department="qa",
        role_required="qa_engineer",
        category="testing",
        priority=len(tasks) + 1,
        depends_on=[tasks[-1].id],
        tags=["testing"],
    )
    tasks.append(t_test)

    return tasks


# ══════════════════════════════════════════════════════════════
# FLUTTER TASK SPLITTER — fully dynamic, zero hardcoded filenames
# ══════════════════════════════════════════════════════════════

# Patterns that classify a file as "infrastructure" (must be written first).
_INFRA_PATTERNS = re.compile(
    r"(pubspec\.yaml|analysis_options\.yaml|l10n\.yaml|firebase\.json"
    r"|lib/main\.dart|lib/app\.dart"
    r"|lib/core/|lib/models/|lib/l10n/|lib/data/|lib/config/|assets/)",
    re.IGNORECASE,
)

def _split_flutter_task(task: dict, required_files: List[str]) -> List[dict]:
    """
    FIX L7/D3: Dynamically split a single Flutter implementation task into:
      - infra pass : pubspec, models, l10n, core config
      - feature pass: screens, providers, widgets, repositories

    Uses the actual required_files list from the planner — never hardcodes filenames.
    Falls back to returning the original task if the list is empty.
    """
    if not required_files:
        return [task]

    infra_files   = [f for f in required_files if _INFRA_PATTERNS.search(f)]
    feature_files = [f for f in required_files if not _INFRA_PATTERNS.search(f)]

    if not infra_files or not feature_files:
        # Not enough distinction to split — keep as one task
        return [task]

    infra_task = {
        **task,
        "id":            task["id"] + "_infra",
        "title":         "Flutter infra pass: pubspec, models, l10n, core config",
        "description":   (
            "Write all infrastructure files first so build_runner and gen-l10n "
            "can run before any feature code is generated. "
            f"Files: {', '.join(infra_files[:10])}"
        ),
        "role_required": "senior_flutter_dev",
        "required_files": infra_files,
        "depends_on":    task.get("depends_on", []),
        "tags":          task.get("tags", []) + ["infra"],
    }

    feature_task = {
        **task,
        "id":            task["id"] + "_features",
        "title":         "Flutter feature pass: providers, screens, widgets",
        "description":   (
            "Write all feature files (providers, screens, widgets, repositories). "
            "Infrastructure pass must complete first. "
            f"Files: {', '.join(feature_files[:10])}"
        ),
        "role_required": "senior_flutter_dev",
        "required_files": feature_files,
        "depends_on":    [infra_task["id"]],
        "tags":          task.get("tags", []) + ["features"],
    }

    return [infra_task, feature_task]


def planner_node(state: Dict[str, Any]) -> dict:
    """
    LangGraph node: generates architecture plan + API contract + PRD.

    Outputs injected into state for downstream nodes:
      plan             → coder_node prompt context
      api_contract     → coder_node strict implementation spec
      prd              → marketing_node product context
      checklist        → coder_node quality gate + marketing features
      required_files   → preflight check_required_files()
      detected_locales → coder_node ARB generation
      project_mode     → downstream nodes know new vs existing
      scaffold_manifest / project_context → project-aware planning
    """
    # FIX C2: agent_name must be set before any import that could fail
    cfg        = state.get("agent_config")
    agent_name = cfg.agent_name if cfg else "planner"

    # FIX C2: guard the slot release — module-level fallback handles missing import
    try:
        from core.model_manager import release_agent_slot as _local_release
    except ImportError:
        _local_release = _release_agent_slot  # use the module-level no-op fallback

    # FIX C1: pre-initialise variables that the except block references
    persona   = None
    prog      = NodeProgress("planner", "fallback")
    iteration = int(state.get("iteration", 0))
    pkg_name  = ""

    try:
        persona = select_department_persona(state, department="product_development")

        # FIX L1: use agent_name, not the hardcoded string "planner"
        switch_for_agent(agent_name)

        prog = NodeProgress("planner", persona.role_id or "qwen3_8b")
        prog.start()

        project         = state.get("output_dir") or state.get("project_path", "")
        iteration       = int(state.get("iteration", 0))
        framework       = state.get("framework", "Flutter")
        language        = state.get("language", "Dart")
        request         = state.get("request", "")
        complexity      = state.get("complexity", "simple")
        target_audience = state.get("target_audience", "general users")
        platform        = state.get("platform", "iOS + Android")

        # >>> PROJECT MODE: read new fields from state
        project_mode      = state.get("project_mode", "new")  # "new" or "existing"
        scaffold_manifest = state.get("scaffold_manifest")    # from scaffold_node
        project_context   = state.get("project_context")      # from project_reader_node

        # FIX C5: extract explicit package name from request FIRST
        pkg_name = (
            state.get("package_name")
            or _extract_package_name_from_request(request)
        )
        if not pkg_name:
            try:
                from core.utils import sanitize_package_name
                pkg_name = sanitize_package_name(request)
            except Exception:
                # Last resort: take first meaningful word from request
                words = re.findall(r"[a-z][a-z0-9_]+", request.lower())
                pkg_name = next((w for w in words if len(w) > 3), "my_app")

        # FIX L8: detect locales dynamically from request
        detected_locales = _extract_locales_from_request(request)

        # FIX D1: only inject arch rules for the matching framework
        arch_rules = _get_arch_rules(framework, request)

        # FIX L6: domain config resolved once, here
        domain_key  = state.get("domain") or state.get("project_type") or "DEFAULT"
        domain_cfg  = None
        primary_departments: List[str] = []
        if _DOMAIN_CFG_OK and get_domain is not None:
            try:
                domain_cfg = get_domain(domain_key)
                primary_departments = domain_cfg.get("primary_departments", [])
            except Exception:
                pass

        _log(
            f"planner_node START | iter={iteration} pkg={pkg_name} "
            f"framework={framework} complexity={complexity} domain={domain_key} "
            f"locales={detected_locales} project_mode={project_mode}"
        )

        try:
            llm = _get_planner_llm()
            lessons = (
                load_lessons(
                    domain    = state.get("domain") or state.get("project_type", ""),
                    request   = request,
                    top_k     = 6,
                    max_chars = 1200,
                )
                if _LESSONS_OK else ""
            )

            locale_block = ""
            if detected_locales:
                locale_block = (
                    f"LOCALISATION: Generate ARB files for ALL of these locales: "
                    f"{', '.join(detected_locales)}\n"
                    f"  ARB files must have identical keys across all locales.\n"
                    f"  Include l10n.yaml and set generate: true in pubspec.yaml.\n\n"
                )

            # >>> PROJECT MODE: build extra context string
            project_mode_block_lines = [
                f"PROJECT_MODE: {project_mode}",
            ]
            if scaffold_manifest:
                project_mode_block_lines.append(
                    f"SCAFFOLD_MANIFEST (for new project): {scaffold_manifest}"
                )
            if project_context:
                project_mode_block_lines.append(
                    f"EXISTING_PROJECT_CONTEXT (for existing codebase): {project_context}"
                )
            project_mode_block = "\n".join(project_mode_block_lines) + "\n\n"

            prompt = (
                f"You are a senior {framework} architect and product designer.\n"
                "Produce a complete architecture plan, strict API contract, and PRD.\n"
                "Your output is consumed directly by a code generation agent — be precise.\n\n"
                "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━\n"
                "PROJECT CONTEXT\n"
                "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━\n"
                f"Package name    : {pkg_name}\n"
                f"Framework       : {framework}\n"
                f"Language        : {language}\n"
                f"Platform        : {platform}\n"
                f"Target audience : {target_audience}\n"
                f"Complexity      : {complexity}\n"
                f"Project mode    : {project_mode}\n"
                f"Project path    : {project or '(not set)'}\n\n"
                f"{project_mode_block}"
                f"REQUEST:\n{request}\n\n"
                f"{locale_block}"
                "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━\n"
                "KNOWN FAILURE PATTERNS — NEVER REPEAT THESE\n"
                "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━\n"
                f"{lessons}\n\n"
                f"{arch_rules}"
                "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━\n"
                "OUTPUT FORMAT — use EXACTLY this structure:\n"
                "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━\n\n"
                "## PRD\n\n"
                "### App Name\n"
                f"{pkg_name}\n\n"
                "### Problem Statement\n"
                "[1–2 sentences: what problem does this solve and for whom?]\n\n"
                "### Target Audience\n"
                f"{target_audience}\n\n"
                "### Core Features\n"
                "[Numbered list of 5–10 concrete, testable features]\n\n"
                "### Non-Goals\n"
                "[What is explicitly OUT of scope for v1]\n\n"
                "### Success Criteria\n"
                "[How do we know this is done? Measurable outcomes.]\n\n"
                "## PLAN\n\n"
                "### PROJECT STRUCTURE\n"
                "[Every file the coder must write, with 1-line purpose.\n"
                " Format: <relative/path/to/file> — purpose]\n\n"
                "### STATE MANAGEMENT\n"
                "[Which providers/models, what state each owns]\n\n"
                "### NAVIGATION\n"
                "[Route map: path, screen, params, redirects]\n\n"
                "### DATA MODEL\n"
                "[Each model: fields, types, relationships]\n\n"
                "### UI LAYOUT\n"
                "[Screen-by-screen layout decisions]\n\n"
                "### FEATURES\n"
                "[Bullet list of every feature — used as quality gate]\n\n"
                "### EDGE CASES\n"
                "[Every edge case the coder must handle]\n\n"
                "### BUILD PIPELINE\n"
                "flutter pub get\n"
                "flutter pub run build_runner build --delete-conflicting-outputs\n"
                "flutter gen-l10n\n"
                "flutter analyze\n\n"
                "## API CONTRACT\n\n"
                "[Define EVERY class, provider, model, and screen.]\n\n"
                "### CLASS: ClassName\n"
                "Extends: [parent class if any]\n"
                "File: lib/path/to/file.dart\n\n"
                "Properties:\n"
                "  - fieldName: Type — description\n\n"
                "Methods:\n"
                "  - methodName(param: Type) -> ReturnType: description\n\n"
                "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━\n"
                "RULES:\n"
                "  - Every section complete — no [placeholder] left unfilled.\n"
                "  - PROJECT STRUCTURE must list every .dart and .arb file.\n"
                "  - API CONTRACT must define every class the coder will write.\n"
                "  - part declarations: use the exact filename "
                    "(todo_model.dart → part 'todo_model.g.dart';).\n"
                "  - Never pin intl to a specific version.\n"
                "  - generate: true is required in pubspec.yaml for gen-l10n.\n"
            )

            # ── Invoke LLM ─────────────────────────────────────────
            result = llm.call(prompt)
            output = getattr(result, "content", str(result)) or ""

            print(f"  📋 Planner output: {len(output):,} chars")
            _log(f"planner_node LLM output: {len(output)} chars")

            # ── Extract sections ───────────────────────────────────
            prd      = _extract_prd(output)
            plan     = _extract_section(output, "## PLAN",         "## API CONTRACT")
            contract = _extract_section(output, "## API CONTRACT", None)

            if not plan and not contract:
                plan     = _extract_section(output, "PLAN",         "API CONTRACT")
                contract = _extract_section(output, "API CONTRACT", None)
            if not plan:
                plan = output[:3000]
                _log("planner_node: plan extraction fallback — using first 3000 chars")
            if not contract:
                contract = output[-3000:]
                _log("planner_node: contract extraction fallback — using last 3000 chars")

            plan     = plan.strip()
            contract = contract.strip()
            prd      = prd.strip()

            # ── Validate ───────────────────────────────────────────
            plan_warnings     = _validate_plan(plan)
            contract_warnings = _validate_contract(contract)
            all_warnings      = plan_warnings + contract_warnings
            for w in all_warnings:
                print(f"  ⚠️  {w}")

            # ── Extract downstream data ────────────────────────────
            checklist      = _extract_checklist(plan)
            required_files = _extract_required_files(plan)

            print(f"  📋 Checklist items : {len(checklist)}")
            print(f"  📋 Required files  : {len(required_files)}")
            print(f"  🌐 Detected locales: {detected_locales or ['(none — no i18n requested)']}")

            # ── Build Task DAG ─────────────────────────────────────
            initial_tasks = _make_initial_tasks(state, checklist)
            tasks_dicts   = tasks_to_dicts(initial_tasks)

            # FIX D3: split Flutter implementation task if file count warrants it
            fw_lower = framework.lower()
            req_lower = request.lower()
            is_flutter = "flutter" in fw_lower or "dart" in fw_lower or "flutter" in req_lower
            if is_flutter and len(required_files) > 8:
                split_dicts: List[dict] = []
                for t in tasks_dicts:
                    if ("implement" in t.get("title", "").lower()
                            or "feature" in t.get("title", "").lower()):
                        split_dicts.extend(_split_flutter_task(t, required_files))
                    else:
                        split_dicts.append(t)
                tasks_dicts = split_dicts

            # Enrich tasks with domain / department metadata
            if _DOMAIN_CFG_OK and domain_cfg and get_department is not None:
                default_dept_keys = domain_cfg.get("primary_departments", [])
                for t in tasks_dicts:
                    t.setdefault("domain", domain_key)
                    if default_dept_keys:
                        dept_key = default_dept_keys[0]
                        t.setdefault("department_key", dept_key)
                        try:
                            dept_cfg = get_department(dept_key)
                            t.setdefault("department_name", dept_cfg.get("name", dept_key))
                            if "role_required" not in t:
                                roles = dept_cfg.get("default_roles") or []
                                if roles:
                                    t["role_required"] = roles[0]
                        except Exception:
                            t.setdefault("department_name", dept_key)

            try:
                save_tasks(initial_tasks)
            except Exception as e:
                _log(f"planner_node: save_tasks failed (non-fatal): {e}")

            # ── Todos live task board ──────────────────────────────
            todos_written = False
            if _TODOS_OK:
                try:
                    todo_tasks = [
                        {
                            "title":       t.get("title", ""),
                            "description": t.get("description", ""),
                            "agent":       t.get("role_required", "coder"),
                            "priority":    idx,
                        }
                        for idx, t in enumerate(tasks_dicts)
                    ]
                    _engine = TodosEngine(
                        output_dir=project,
                        run_id=state.get("run_id", ""),
                        request=request,
                        domain=state.get("domain", ""),
                    )
                    _engine.write_todos(todo_tasks)
                    todos_written = True
                    print(f"[planner_node] ✅ Todos written: {len(todo_tasks)} tasks")
                except Exception as _te:
                    _log(f"planner_node: todos_engine failed (non-fatal): {_te}")

            # ── Save planner artifact to disk ──────────────────────
            if project:
                log_path = os.path.join(project, f"_planner_output_{iteration}.txt")
                try:
                    os.makedirs(project, exist_ok=True)
                    with open(log_path, "w", encoding="utf-8") as f:
                        f.write(output)
                except Exception:
                    pass

            prog.stop("✅ Plan + contract + PRD ready", "green")
            _log(
                f"planner_node END | plan={len(plan)} contract={len(contract)} "
                f"prd={len(prd)} checklist={len(checklist)} "
                f"files={len(required_files)} warnings={len(all_warnings)}"
            )

            # ── Record agent outcome ───────────────────────────────
            try:
                from meta_orchestrator.memory.agents import record_task_outcome
                record_task_outcome(agent_name, success=len(all_warnings) == 0)
            except Exception:
                pass

            # ── Interactive plan approval gate ─────────────────────
            chat_session_id        = state.get("chat_session_id", "")
            user_edit_instructions = ""

            if state.get("interactive_mode", False):
                try:
                    from interactive_cli import show_plan_and_approve
                    from meta_orchestrator.memory.chat_session import (
                        get_session, create_session, add_turn,
                    )
                    run_id      = state.get("run_id", "")
                    session     = get_session(run_id) if run_id else None
                    chat_session_id = (
                        session["id"] if session
                        else create_session(run_id, pkg_name, mode="interactive")
                    )
                    add_turn(
                        chat_session_id, run_id,
                        role       = "agent",
                        content    = output[:2000],
                        agent_name = agent_name,
                        node_name  = "planner_node",
                        turn_type  = "plan_summary",
                    )
                    approved, edits = show_plan_and_approve(
                        plan_text  = plan,
                        tasks      = tasks_dicts,
                        agent_name = agent_name,
                        session_id = chat_session_id,
                        run_id     = run_id,
                    )
                    if not approved:
                        _log("planner_node: plan rejected by user — signalling regeneration")
                        return {
                            "plan":                plan,
                            "api_contract":        contract,
                            "prd":                 prd,
                            "planner_output":      output[:4000],
                            "checklist":           checklist,
                            "required_files":      required_files,
                            "detected_locales":    detected_locales,
                            "package_name":        pkg_name,
                            "tasks":               tasks_dicts,
                            "todos_written":       todos_written,
                            "errors":              ["Plan rejected by user — regenerating"],
                            "validation_warnings": all_warnings,
                            "analyze_output":      "",
                            "error_hash":          compute_error_hash(["plan_rejected"]),
                            "prev_error_hash":     state.get("error_hash", ""),
                            "done":                False,
                            "iteration":           iteration,
                            "build_status":        "plan_rejected",
                            "hitl_approved":       False,
                            "needs_regeneration":  True,
                            "chat_session_id":     chat_session_id,
                            "framework_used":      f"LangGraph/planner (iter {iteration})",
                            "current_agent":       persona.role_id,
                            "current_department":  persona.department,
                            # >>> PROJECT MODE echo
                            "project_mode":        project_mode,
                            "scaffold_manifest":   scaffold_manifest,
                            "project_context":     project_context,
                        }
                    if edits:
                        user_edit_instructions = edits
                        _log(f"planner_node: user edits → {edits[:100]}")
                except Exception as _hitl_err:
                    _log(f"planner_node: HITL gate error (non-fatal): {_hitl_err}")

            final_request = (
                request + f"\n\nUSER PLAN EDITS: {user_edit_instructions}"
                if user_edit_instructions else request
            )

            return {
                # Core planner outputs
                "plan":               plan,
                "api_contract":       contract,
                "prd":                prd,
                "planner_output":     output[:4000],

                # Derived data
                "checklist":          checklist,
                "required_files":     required_files,
                "detected_locales":   detected_locales,   # FIX L8
                "package_name":       pkg_name,

                # Updated request with optional user edits
                "request":            final_request,

                # Task DAG
                "tasks":              tasks_dicts,
                "todos_written":      todos_written,      # FIX L3

                # Standard LangGraph keys
                "errors":              all_warnings,
                "validation_warnings": all_warnings,
                "analyze_output":      "",
                "error_hash":          compute_error_hash(all_warnings),
                "prev_error_hash":     state.get("error_hash", ""),
                "done":                False,
                "iteration":           iteration,
                "build_status":        "planned" if not all_warnings else "plan_warnings",
                "hitl_approved":       True,
                "needs_regeneration":  False,             # FIX L4
                "framework_used":      f"LangGraph/planner (iter {iteration})",

                # Chat / interactive keys
                "chat_session_id":        chat_session_id,
                "user_edit_instructions": user_edit_instructions,
                "current_agent":          persona.role_id,
                "current_department":     persona.department,

                # >>> PROJECT MODE echo
                "project_mode":        project_mode,
                "scaffold_manifest":   scaffold_manifest,
                "project_context":     project_context,
            }

        except Exception as e:
            tb = traceback.format_exc()
            prog.stop(f"❌ Planner failed: {str(e)[:80]}", "red")
            _log(f"planner_node EXCEPTION:\n{tb}")

            try:
                from meta_orchestrator.memory.agents import record_task_outcome
                record_task_outcome(agent_name, success=False)
            except Exception:
                pass

            # FIX C1: persona/iteration/pkg_name are always defined here
            _persona_role = persona.role_id if persona else "planner"
            _persona_dept = persona.department if persona else "engineering"

            return {
                "plan":                f"planner exception: {e}",
                "api_contract":        "",
                "prd":                 "",
                "planner_output":      f"exception: {e}\n{tb[:500]}",
                "checklist":           [],
                "required_files":      [],
                "detected_locales":    [],
                "package_name":        pkg_name,
                "errors":              [str(e)],
                "validation_warnings": [str(e)],
                "analyze_output":      "",
                "error_hash":          compute_error_hash([str(e)]),
                "prev_error_hash":     state.get("error_hash", ""),
                "done":                False,
                "iteration":           iteration,
                "build_status":        "planner_error",
                "needs_regeneration":  False,
                "todos_written":       False,
                "framework_used":      state.get("framework_used", ""),
                "current_agent":       _persona_role,
                "current_department":  _persona_dept,
                # >>> PROJECT MODE echo on error, too
                "project_mode":        state.get("project_mode", "new"),
                "scaffold_manifest":   state.get("scaffold_manifest"),
                "project_context":     state.get("project_context"),
            }

        finally:
            # FIX L1: use agent_name variable, not hardcoded string
            eject_after_agent(agent_name)

    finally:
        _local_release(agent_name)
