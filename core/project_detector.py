# ============================================================
# project_detector.py — v4 "DEPT-AWARE"
#
# Based on v3:
# - Preserves Hive fix: no default Hive for ALL Flutter apps.
# - Preserves DB/FE/BE/ML maps and keyword helpers.
#
# New in v4:
# - Adds dept/domain awareness for DeptSession + router:
#     * dept: short dept key ("flutter", "python", "devops", "marketing", etc.)
#     * domain: high-level domain from core.config.detect_domain()
# - Adds skill_domains for core.skill_loader:
#     * e.g. ["flutter", "backend", "devops", "marketing", "agritech"]
# - Adds planner_domain_key:
#     * optional mapping into domains.yaml (e.g. "saas_new_product")
# ============================================================
from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Optional, List

# Core config / domain detection
try:
    from core.config import (
        detect_domain,
        DOMAIN_FLUTTER,
        DOMAIN_REACT_NATIVE,
        DOMAIN_PYTHON,
        DOMAIN_JAVASCRIPT,
        DOMAIN_DATA,
        DOMAIN_ML,
        DOMAIN_DEVOPS,
        DOMAIN_WRITING,
        DOMAIN_STRATEGY,
        DOMAIN_GENERIC,
        # DOMAIN_MOBILE is optional in your config; we treat it as flutter if present
    )
    try:
        from core.config import DOMAIN_MOBILE  # type: ignore
    except ImportError:
        DOMAIN_MOBILE = "mobile"
except Exception:
    # Fallback constants if core.config not available (tests, lint)
    DOMAIN_FLUTTER      = "flutter"
    DOMAIN_REACT_NATIVE = "react_native"
    DOMAIN_PYTHON       = "python"
    DOMAIN_JAVASCRIPT   = "javascript"
    DOMAIN_DATA         = "data"
    DOMAIN_ML           = "ml"
    DOMAIN_DEVOPS       = "devops"
    DOMAIN_WRITING      = "writing"
    DOMAIN_STRATEGY     = "strategy"
    DOMAIN_GENERIC      = "generic"
    DOMAIN_MOBILE       = "mobile"

    def detect_domain(request: str) -> str:
        r = request.lower()
        if "flutter" in r or "dart" in r:
            return DOMAIN_FLUTTER
        if "react native" in r or "expo" in r:
            return DOMAIN_REACT_NATIVE
        if "fastapi" in r or "django" in r or "python" in r:
            return DOMAIN_PYTHON
        if "react" in r or "next" in r or "vue" in r or "node" in r:
            return DOMAIN_JAVASCRIPT
        if any(k in r for k in ("docker", "kubernetes", "terraform", "ci/cd")):
            return DOMAIN_DEVOPS
        if any(k in r for k in ("chart", "dashboard", "analytics", "pandas", "sql", "excel")):
            return DOMAIN_DATA
        if any(k in r for k in ("pytorch", "tensorflow", "transformers", "yolo", "train model")):
            return DOMAIN_ML
        if any(k in r for k in ("marketing", "campaign", "go-to-market", "business plan")):
            return DOMAIN_STRATEGY
        if any(k in r for k in ("write", "blog", "article", "content", "proposal")):
            return DOMAIN_WRITING
        return DOMAIN_GENERIC


# ── Feature keyword sets ──────────────────────────────────────

AUTH_KW    = {"auth", "login", "jwt", "oauth", "sign in", "sign up", "session"}
OFFLINE_KW = {"offline", "local storage", "cache", "pwa"}
I18N_KW    = {"intl", "i18n", "locale", "localization", "l10n"}
DARK_KW    = {"dark mode", "darkmode", "dark theme"}

CONTENT_KW = {
    "marketing", "marketing plan", "campaign", "brand strategy",
    "go to market", "gt", "mt", "trade marketing", "promotion",
    "blog", "article", "newsletter", "substack", "linkedin post",
    "seo", "content calendar", "copywriting", "proposal",
    "sales deck", "pitch deck", "case study",
}

# FIX v3: explicit persistence keywords
_LOCAL_DB_KW = {
    "hive", "offline", "local storage", "store", "stores",
    "save", "saves", "persist", "persistent", "cache", "cached",
    "database", "db", "isar", "sqflite", "sqlite", "local db",
    "read later", "favourites", "favorites", "bookmark",
    "history", "saved items", "shopping cart", "cart",
}

# ── Tech detection maps ───────────────────────────────────────

DB_MAP = {
    "postgres":  "PostgreSQL",
    "mysql":     "MySQL",
    "mongodb":   "MongoDB",
    "sqlite":    "SQLite",
    "hive":      "Hive (local)",
    "redis":     "Redis",
    "supabase":  "Supabase",
    "firebase":  "Firebase Firestore",
    "firestore": "Firebase Firestore",
    "isar":      "Isar",
    "sqflite":   "SQLite (sqflite)",
}

FE_MAP = {
    "next":    "Next.js",
    "nuxt":    "Nuxt",
    "vue":     "Vue",
    "angular": "Angular",
    "svelte":  "Svelte",
    "react":   "React",
}

BE_MAP = {
    "fastapi": ("FastAPI",  "python"),
    "django":  ("Django",   "python"),
    "flask":   ("Flask",    "python"),
    "laravel": ("Laravel",  "php"),
    "nestjs":  ("NestJS",   "typescript"),
    "express": ("Express",  "javascript"),
    "node":    ("Express",  "javascript"),
    "gin":     ("Gin",      "go"),
}

ML_MAP = {
    "pytorch":      "PyTorch",
    "tensorflow":   "TensorFlow",
    "keras":        "Keras",
    "sklearn":      "scikit-learn",
    "yolo":         "Ultralytics YOLO",
    "transformers": "HuggingFace Transformers",
    "paddleocr":    "PaddleOCR",
    "tesseract":    "Tesseract",
}

# ── ProjectProfile dataclass ──────────────────────────────────

@dataclass
class ProjectProfile:
    # Identity
    project_type:    str            = "generic"
    label:           str            = "Generic Project"
    language:        str            = "python"
    framework:       str            = "generic"
    package_name:    str            = "app"
    model_name:      str            = "qwen/qwen3-8b"
    pipeline_hint:   str            = ""

    # Commands
    validate_cmd:    str            = "python -m py_compile *.py"
    lint_cmd:        str            = "python -m pylint ."
    test_cmd:        str            = "python -m pytest"
    install_cmd:     str            = "pip install -r requirements.txt"
    zero_condition:  str            = "ZERO errors"

    # Files + checklist
    required_files:  list           = field(default_factory=list)
    checklist:       list           = field(default_factory=list)
    dependencies:    list           = field(default_factory=list)

    # Optional features
    database:        Optional[str]  = None   # v3: None by default (not Hive)
    has_auth:        bool           = False
    has_offline:     bool           = False
    has_i18n:        bool           = False
    has_dark_mode:   bool           = False
    has_tests:       bool           = True
    output_format:   Optional[str]  = None
    platforms:       list           = field(default_factory=list)

    # Runtime output
    output_dir:      str            = ""

    # v4: DeptSession / skills integration
    dept:            Optional[str]  = None   # e.g. "flutter", "python", "devops", "marketing"
    domain:          Optional[str]  = None   # e.g. DOMAIN_FLUTTER, DOMAIN_DEVOPS
    planner_domain_key: Optional[str] = None # e.g. "saas_new_product", "saas_goto_market"
    skill_domains:   List[str]      = field(default_factory=list)  # e.g. ["flutter", "backend", "devops"]


# ── Keyword helpers ───────────────────────────────────────────

def _m(kw: str, text: str) -> bool:
    """Word-boundary match for a single keyword."""
    return bool(re.search(rf"\b{re.escape(kw)}\b", text, re.IGNORECASE))

def _ma(kws: set, text: str) -> bool:
    """Match ANY keyword from a set."""
    return any(_m(k, text) for k in kws)

def _db(r: str) -> Optional[str]:
    """Detect explicitly requested database from request."""
    for k, n in DB_MAP.items():
        if _m(k, r):
            return n
    return None

def _ffw(r: str) -> str:
    """Detect frontend framework."""
    for k, n in FE_MAP.items():
        if _m(k, r):
            return n
    return "React"

def _bfw(r: str) -> tuple[str, str]:
    """Detect backend framework + language."""
    for k, pair in BE_MAP.items():
        if _m(k, r):
            return pair
    return "FastAPI", "python"

def _mlfw(r: str) -> str:
    """Detect ML framework."""
    for k, n in ML_MAP.items():
        if _m(k, r):
            return n
    return "PyTorch"

def _tsjs(r: str) -> str:
    """Detect TypeScript vs JavaScript."""
    return "typescript" if _m("typescript", r) else "javascript"

def _slugify_label(request: str, max_len: int = 30) -> str:
    """Make a short snake_case package name from the request."""
    words = re.sub(r"[^a-z0-9 ]", "", request.lower()).split()
    name  = "_".join(words[:4])
    return name[:max_len] or "app"

def _needs_local_db(r: str) -> bool:
    """
    v3: returns True only when the request explicitly asks for
    local data persistence.
    """
    text = r.lower()
    return any(kw in text for kw in _LOCAL_DB_KW)

def _contains_any(text: str, phrases: set[str]) -> bool:
    text = text.lower()
    return any(p in text for p in phrases)

# ── Dept / skill mapping helpers (v4) ─────────────────────────

def _infer_dept_from_domain(domain: str, r: str) -> str:
    """
    Map core.config domain → DeptSession short dept key.
    Keeps it simple and aligned with DeptSession._DEPT_SHORT_MAP.
    """
    if domain in (DOMAIN_FLUTTER, DOMAIN_REACT_NATIVE, DOMAIN_MOBILE):
        return "flutter"
    if domain == DOMAIN_PYTHON:
        return "python"
    if domain == DOMAIN_JAVASCRIPT:
        return "javascript"
    if domain == DOMAIN_DEVOPS:
        return "devops"
    if domain == DOMAIN_DATA:
        return "data"
    if domain == DOMAIN_ML:
        return "ml"
    if domain == DOMAIN_WRITING:
        return "content"
    if domain == DOMAIN_STRATEGY:
        rl = r.lower()
        if any(k in rl for k in ("budget", "forecast", "kpi", "model", "p&l", "cashflow")):
            return "finance"
        return "marketing"
    return "python"


def _infer_planner_domain_key(domain: str) -> Optional[str]:
    """
    Map coarse domain → domains.yaml key.
    - Code-heavy / product builds → saas_new_product
    - GTM / marketing / finance → saas_goto_market
    - Internal IT / infra → internal_it_platform
    """
    if domain in (DOMAIN_FLUTTER, DOMAIN_REACT_NATIVE,
                  DOMAIN_PYTHON, DOMAIN_JAVASCRIPT,
                  DOMAIN_DATA, DOMAIN_ML, DOMAIN_DEVOPS):
        return "saas_new_product"
    if domain in (DOMAIN_STRATEGY, DOMAIN_WRITING):
        return "saas_goto_market"
    # Possible future: internal_it_platform for explicitly IT-only requests
    return None

def _infer_skill_domains(profile_type: str, framework: str, r: str) -> List[str]:
    """
    Produce a list of skill domains compatible with core.skill_loader._DOMAIN_MAP.
    Used by nodes to call inject_skill_into_prompt().
    """
    out: List[str] = []
    rl = r.lower()
    fw = (framework or "").lower()

    # Dev skills
    if profile_type == "flutter" or "flutter" in fw or "dart" in rl:
        out.append("flutter")
    if profile_type in ("python", "javascript", "react_native") or any(
        k in rl for k in ("fastapi", "django", "laravel", "api", "backend")
    ):
        out.append("backend")
    if "docker" in rl or "kubernetes" in rl or "terraform" in rl or "ci/cd" in rl or "cicd" in rl:
        out.append("devops")
    if any(k in rl for k in ("etl", "analytics", "data warehouse", "bigquery", "snowflake", "pandas", "sql")):
        out.append("data_engineering")

    # Business/content skills
    if any(k in rl for k in ("marketing", "campaign", "go-to-market", "brand", "funnel")):
        out.append("marketing")
    if any(k in rl for k in ("blog", "article", "newsletter", "content", "documentation", "docs", "kb")):
        out.append("content")
    if "security" in rl or "pentest" in rl or "owasp" in rl:
        out.append("security")

    # Domain-specific
    if any(k in rl for k in ("farm", "agriculture", "agritech", "forest", "gis", "geospatial")):
        out.append("agritech")

    # Deduplicate preserving order
    seen = set()
    result: List[str] = []
    for d in out:
        if d not in seen:
            seen.add(d)
            result.append(d)
    return result

# ── Profile builders (v3 logic, extended with dept/skill) ─────

def _flutter(r: str, db: Optional[str], request: str) -> ProjectProfile:
    sm = (
        "Riverpod" if _m("riverpod", r) else
        "BLoC"     if _m("bloc", r) else
        "Provider"
    )
    deps = [
        "flutter_sdk", "provider", "get_it", "path_provider",
        "flutter_localizations", "intl", "equatable", "uuid",
    ]

    # v3 FIX: only add Hive/isar/sqflite when explicitly requested
    if db and "hive" in db.lower():
        deps += ["hive", "hive_flutter", "hive_generator", "build_runner"]
    elif db is None and _needs_local_db(r):
        deps += ["hive", "hive_flutter", "hive_generator", "build_runner"]
        db = "Hive (local)"

    if db and "isar" in db.lower():
        deps += ["isar", "isar_flutter_libs", "isar_generator"]
    if _m("sqflite", r):
        deps += ["sqflite", "path"]
    if _m("riverpod", r):
        deps = [d.replace("provider", "flutter_riverpod") for d in deps]
    if _m("bloc", r):
        deps = [d.replace("provider", "flutter_bloc") for d in deps]
    if _m("go_router", r):
        deps += ["go_router"]
    if _ma(AUTH_KW, r):
        deps += ["firebase_auth", "google_sign_in"]

    pkg = _slugify_label(request)
    domain = DOMAIN_FLUTTER
    dept   = _infer_dept_from_domain(domain, r)
    skills = _infer_skill_domains("flutter", "Flutter", r)
    planner_domain_key = _infer_planner_domain_key(domain)

    return ProjectProfile(
        project_type   = "flutter",
        label          = f"Flutter Mobile App ({sm})",
        language       = "dart",
        framework      = "Flutter",
        package_name   = pkg,
        model_name     = "qwen2.5-coder:7b",
        pipeline_hint  = "elite_v6",
        validate_cmd   = "flutter analyze",
        lint_cmd       = "flutter analyze",
        test_cmd       = "flutter test",
        install_cmd    = "flutter pub get",
        zero_condition = "ZERO flutter analyze errors",
        required_files = [
            "pubspec.yaml",
            "analysis_options.yaml",
            "lib/main.dart",
            "lib/app.dart",
            "android/app/build.gradle",
            "android/app/src/main/AndroidManifest.xml",
            "ios/Runner/Info.plist",
            "test/widget_test.dart",
        ],
        checklist=[
            "pubspec.yaml: name, description, version, sdk, ALL deps exact versions",
            "Package org name in build.gradle + AndroidManifest",
            "All features implemented — ZERO TODOs",
            "flutter pub get → success",
            "flutter analyze → ZERO errors",
            "flutter test → ALL pass",
            "No hardcoded secrets",
            "super.key syntax (Flutter 3+)",
            "const constructors on stateless widgets",
            f"State management: {sm} consistent throughout",
        ],
        dependencies   = deps,
        database       = db,              # None for apps that don't need a DB
        has_auth       = _ma(AUTH_KW, r),
        has_offline    = _ma(OFFLINE_KW, r),
        has_i18n       = _ma(I18N_KW, r),
        has_dark_mode  = _ma(DARK_KW, r),
        dept           = dept,
        domain         = domain,
        planner_domain_key = planner_domain_key,
        skill_domains  = skills,
    )

def _react_native(r: str, db: Optional[str], request: str) -> ProjectProfile:
    pkg    = _slugify_label(request)
    domain = DOMAIN_REACT_NATIVE
    dept   = _infer_dept_from_domain(domain, r)
    skills = _infer_skill_domains("react_native", "React Native", r)
    planner_domain_key = _infer_planner_domain_key(domain)

    return ProjectProfile(
        project_type   = "react_native",
        label          = "React Native App",
        language       = "typescript",
        framework      = "React Native",
        package_name   = pkg,
        model_name     = "qwen2.5-coder:7b",
        pipeline_hint  = "react_native",
        validate_cmd   = "npx tsc --noEmit",
        lint_cmd       = "npx eslint . --ext .ts,.tsx",
        test_cmd       = "npx jest",
        install_cmd    = "npm install",
        zero_condition = "All checks pass with zero critical errors",
        required_files = [
            "package.json", "tsconfig.json",
            "app/(tabs)/index.tsx", "app/_layout.tsx",
        ],
        dependencies   = ["react-native", "expo", "typescript", "react"],
        database       = db,
        has_auth       = _ma(AUTH_KW, r),
        dept           = dept,
        domain         = domain,
        planner_domain_key = planner_domain_key,
        skill_domains  = skills,
    )

def _python(r: str, db: Optional[str], request: str) -> ProjectProfile:
    fw, lang = _bfw(r)
    domain = DOMAIN_PYTHON
    dept   = _infer_dept_from_domain(domain, r)
    skills = _infer_skill_domains("python", fw, r)
    planner_domain_key = _infer_planner_domain_key(domain)

    return ProjectProfile(
        project_type   = "python",
        label          = f"Python {fw} Project",
        language       = "python",
        framework      = fw,
        package_name   = _slugify_label(request),
        model_name     = "qwen2.5-coder:7b",
        pipeline_hint  = "python",
        validate_cmd   = "python -m py_compile main.py",
        lint_cmd       = "python -m pylint .",
        test_cmd       = "python -m pytest",
        install_cmd    = "pip install -r requirements.txt",
        zero_condition = "All checks pass with zero critical errors",
        required_files = ["main.py", "requirements.txt"],
        dependencies   = [fw.lower(), "python-dotenv", "pytest"],
        database       = db,
        has_auth       = _ma(AUTH_KW, r),
        dept           = dept,
        domain         = domain,
        planner_domain_key = planner_domain_key,
        skill_domains  = skills,
    )

def _javascript(r: str, db: Optional[str], request: str) -> ProjectProfile:
    fw  = _ffw(r)
    lng = _tsjs(r)
    domain = DOMAIN_JAVASCRIPT
    dept   = _infer_dept_from_domain(domain, r)
    skills = _infer_skill_domains("javascript", fw, r)
    planner_domain_key = _infer_planner_domain_key(domain)

    return ProjectProfile(
        project_type   = "javascript",
        label          = f"{fw} {lng.capitalize()} App",
        language       = lng,
        framework      = fw,
        package_name   = _slugify_label(request),
        model_name     = "qwen2.5-coder:7b",
        pipeline_hint  = "javascript",
        validate_cmd   = "npx tsc --noEmit" if lng == "typescript" else "node --check index.js",
        lint_cmd       = "npx eslint .",
        test_cmd       = "npx jest",
        install_cmd    = "npm install",
        zero_condition = "All checks pass with zero critical errors",
        required_files = ["package.json", "src/index.ts" if lng == "typescript" else "src/index.js"],
        dependencies   = [fw.lower(), lng if lng == "typescript" else ""],
        database       = db,
        dept           = dept,
        domain         = domain,
        planner_domain_key = planner_domain_key,
        skill_domains  = skills,
    )

def _data(r: str, db: Optional[str], request: str) -> ProjectProfile:
    domain = DOMAIN_DATA
    dept   = _infer_dept_from_domain(domain, r)
    skills = _infer_skill_domains("data", "pandas", r)
    planner_domain_key = _infer_planner_domain_key(domain)

    return ProjectProfile(
        project_type   = "data",
        label          = "Data Analysis / Notebook",
        language       = "python",
        framework      = "pandas",
        package_name   = _slugify_label(request),
        model_name     = "qwen/qwen3-8b",
        pipeline_hint  = "data",
        validate_cmd   = "python -m py_compile *.py",
        lint_cmd       = "python -m pylint .",
        test_cmd       = "python -m pytest",
        install_cmd    = "pip install -r requirements.txt",
        zero_condition = "All checks pass with zero critical errors",
        required_files = ["main.py", "requirements.txt"],
        dependencies   = ["pandas", "numpy", "matplotlib", "seaborn"],
        database       = db,
        dept           = dept,
        domain         = domain,
        planner_domain_key = planner_domain_key,
        skill_domains  = skills,
    )

def _ml(r: str, db: Optional[str], request: str) -> ProjectProfile:
    fw = _mlfw(r)
    domain = DOMAIN_ML
    dept   = _infer_dept_from_domain(domain, r)
    skills = _infer_skill_domains("ml", fw, r)
    planner_domain_key = _infer_planner_domain_key(domain)

    return ProjectProfile(
        project_type   = "ml",
        label          = f"ML Project ({fw})",
        language       = "python",
        framework      = fw,
        package_name   = _slugify_label(request),
        model_name     = "qwen2.5-coder:7b",
        pipeline_hint  = "ml",
        validate_cmd   = "python -m py_compile train.py",
        lint_cmd       = "python -m pylint .",
        test_cmd       = "python -m pytest",
        install_cmd    = "pip install -r requirements.txt",
        zero_condition = "All checks pass with zero critical errors",
        required_files = ["train.py", "requirements.txt"],
        dependencies   = [fw.lower(), "numpy", "pandas", "scikit-learn"],
        database       = db,
        dept           = dept,
        domain         = domain,
        planner_domain_key = planner_domain_key,
        skill_domains  = skills,
    )

def _devops(r: str, db: Optional[str], request: str) -> ProjectProfile:
    domain = DOMAIN_DEVOPS
    dept   = _infer_dept_from_domain(domain, r)
    skills = _infer_skill_domains("devops", "Docker", r)
    planner_domain_key = _infer_planner_domain_key(domain)

    return ProjectProfile(
        project_type   = "devops",
        label          = "DevOps / Infrastructure",
        language       = "yaml",
        framework      = "Docker",
        package_name   = _slugify_label(request),
        model_name     = "qwen/qwen3-8b",
        pipeline_hint  = "devops",
        validate_cmd   = "docker build -t test .",
        lint_cmd       = "hadolint Dockerfile",
        test_cmd       = "docker run --rm test echo ok",
        install_cmd    = "docker pull alpine",
        zero_condition = "All checks pass with zero critical errors",
        required_files = ["Dockerfile"],
        dependencies   = [],
        database       = db,
        dept           = dept,
        domain         = domain,
        planner_domain_key = planner_domain_key,
        skill_domains  = skills,
    )

def _generic(r: str, db: Optional[str], request: str) -> ProjectProfile:
    lang = (
        "go"   if _m("golang",  r) or _m("go ",   r) else
        "rust" if _m("rust",    r)                    else
        "java" if _m("java",    r) or _m("spring", r) else
        "python"
    )
    domain = detect_domain(request)
    dept   = _infer_dept_from_domain(domain, r)
    skills = _infer_skill_domains("generic", "generic", r)
    planner_domain_key = _infer_planner_domain_key(domain)

    return ProjectProfile(
        project_type   = "generic",
        label          = f"Generic {lang.capitalize()} Project",
        language       = lang,
        framework      = "generic",
        package_name   = _slugify_label(request),
        model_name     = "qwen/qwen3-8b",
        pipeline_hint  = "generic",
        validate_cmd   = f"python -m py_compile *.py" if lang == "python" else "echo validate",
        lint_cmd       = "echo lint",
        test_cmd       = "echo test",
        install_cmd    = "echo install",
        zero_condition = "All checks pass with zero critical errors",
        required_files = [],
        dependencies   = [],
        database       = db,
        dept           = dept,
        domain         = domain,
        planner_domain_key = planner_domain_key,
        skill_domains  = skills,
    )

def _content(r: str, db: Optional[str], request: str) -> ProjectProfile:
    is_marketing = any(k in r for k in {
        "marketing", "marketing plan", "campaign", "brand strategy",
        "gt", "mt", "trade marketing", "promotion", "budget", "kpi"
    })
    is_blog = any(k in r for k in {
        "blog", "article", "newsletter", "substack", "linkedin post", "seo"
    })

    output_format = (
        "excel_ready_table" if "excel" in r or "table" in r else
        "markdown_blog" if is_blog else
        "structured_markdown"
    )

    label = (
        "Marketing Strategy" if is_marketing else
        "Blog / Content Writing" if is_blog else
        "Content Strategy"
    )

    domain = DOMAIN_WRITING if not is_marketing else DOMAIN_STRATEGY
    dept   = _infer_dept_from_domain(domain, r)
    skills = _infer_skill_domains("content", "content", r)
    planner_domain_key = _infer_planner_domain_key(domain)

    return ProjectProfile(
        project_type   = "content",
        label          = label,
        language       = "markdown",
        framework      = "content",
        package_name   = _slugify_label(request),
        model_name     = "mistral:7b",
        pipeline_hint  = "content",
        validate_cmd   = "echo validate_content",
        lint_cmd       = "echo lint_content",
        test_cmd       = "echo review_content",
        install_cmd    = "echo no_install_needed",
        zero_condition = "Structured content complete",
        required_files = ["content_output.md"],
        checklist      = [
            "Output matches requested format exactly",
            "No placeholders or TODOs",
            "Channel-specific structure is correct",
            "Clear headings / sections / table structure",
            "Actionable, specific content",
        ],
        dependencies   = [],
        database       = db,
        output_format  = output_format,
        has_tests      = False,
        dept           = dept,
        domain         = domain,
        planner_domain_key = planner_domain_key,
        skill_domains  = skills,
    )

# ── Main dispatcher ───────────────────────────────────────────

def analyze_request(request: str) -> ProjectProfile:
    """
    Analyze a plain-English request and return a ProjectProfile.
    Detection order matters — more specific before more general.
    """
    r  = request.lower()
    db = _db(r)

    # Mobile first
    if _m("flutter", r) or _m("dart", r):
        return _flutter(r, db, request)

    if _m("react native", r) or _m("react-native", r) or _m("expo", r):
        return _react_native(r, db, request)

    # Content / marketing / blog lane
    if _contains_any(r, CONTENT_KW):
        return _content(r, db, request)

    # DevOps before JS/Python if explicitly infra-focused
    if any(_m(k, r) for k in ("docker", "kubernetes", "k8s", "terraform", "ansible", "nginx", "deploy")):
        return _devops(r, db, request)

    # Data before generic Python
    if any(_m(k, r) for k in ("csv", "dataframe", "pandas", "matplotlib", "jupyter", "sql", "analytics", "dashboard")):
        return _data(r, db, request)

    # Python / ML
    if any(_m(k, r) for k in ("fastapi", "django", "flask", "python", "pytest", "celery", "numpy")):
        if any(_m(k, r) for k in ("pytorch", "tensorflow", "yolo", "transformers", "train model", "neural")):
            return _ml(r, db, request)
        return _python(r, db, request)

    # JS / frontend
    if any(_m(k, r) for k in ("react", "next", "vue", "angular", "nuxt", "svelte", "node", "typescript", "javascript")):
        return _javascript(r, db, request)

    # Fallback generic with domain/dept/skill wiring
    return _generic(r, db, request)
