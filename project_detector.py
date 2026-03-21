# ============================================================
# project_detector.py — v3
#
# Changes from v2:
# 1.  Hive no longer injected by default for ALL Flutter apps
#     BUG: _flutter() set database = db or "Hive (local)" — meaning
#          every Flutter project (calculator, timer, todo) received
#          Hive as its database even if the user never mentioned storage.
#          This caused: hive/hive_flutter in pubspec, Hive.initFlutter()
#          in main.dart, @HiveType annotations expected — all unnecessary
#          for apps that have no persistence requirement.
#     FIX: database = db (None if user didn't ask for one).
#          Hive is only added to deps when the user explicitly mentions
#          "hive", "offline", "local storage", "store", "save", "persist",
#          "cache" — detected by the new _needs_local_db() function.
#
# 2.  _needs_local_db() added — keyword-based persistence detection
#     Returns True only when request explicitly asks for local storage.
#     Used by _flutter() to decide whether to include Hive deps.
#
# All other profile builders, DB_MAP, keyword helpers unchanged from v2.
# ============================================================
from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Optional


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


# FIX v3: explicit persistence keywords — Hive only added when these match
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
    database:        Optional[str]  = None   # FIX v3: None by default (not Hive)
    has_auth:        bool           = False
    has_offline:     bool           = False
    has_i18n:        bool           = False
    has_dark_mode:   bool           = False
    has_tests:       bool           = True
    output_format:   Optional[str]  = None
    platforms:       list           = field(default_factory=list)

    # Runtime
    output_dir:      str            = ""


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
    FIX v3: returns True only when the request EXPLICITLY asks for
    local data persistence. Used to guard Hive/sqflite injection.

    Examples:
      "build a todo app with offline support" → True
      "build a calculator app"               → False  ← was incorrectly True in v2
      "shopping cart that saves items"       → True
      "weather app"                          → False
    """
    text = r.lower()
    return any(kw in text for kw in _LOCAL_DB_KW)

def _contains_any(text: str, phrases: set[str]) -> bool:
    text = text.lower()
    return any(p in text for p in phrases)



# ── Profile builders ──────────────────────────────────────────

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

    # FIX v3: only add Hive/isar/sqflite when explicitly requested
    # Previously: db or "Hive (local)" → ALWAYS added Hive even for calculators
    # Now: add db-specific deps only when db was detected OR persistence is requested
    if db and "hive" in db.lower():
        deps += ["hive", "hive_flutter", "hive_generator", "build_runner"]
    elif db is None and _needs_local_db(r):
        # User asked for persistence but didn't name a DB → default to Hive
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
        database       = db,              # FIX v3: None for apps that don't need a DB
        has_auth       = _ma(AUTH_KW, r),
        has_offline    = _ma(OFFLINE_KW, r),
        has_i18n       = _ma(I18N_KW, r),
        has_dark_mode  = _ma(DARK_KW, r),
    )


def _react_native(r: str, db: Optional[str], request: str) -> ProjectProfile:
    pkg = _slugify_label(request)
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
    )



def _python(r: str, db: Optional[str], request: str) -> ProjectProfile:
    fw, lang = _bfw(r)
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
    )


def _javascript(r: str, db: Optional[str], request: str) -> ProjectProfile:
    fw  = _ffw(r)
    lng = _tsjs(r)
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
    )



def _data(r: str, db: Optional[str], request: str) -> ProjectProfile:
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
    )



def _ml(r: str, db: Optional[str], request: str) -> ProjectProfile:
    fw = _mlfw(r)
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
    )



def _devops(r: str, db: Optional[str], request: str) -> ProjectProfile:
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
    )



def _generic(r: str, db: Optional[str], request: str) -> ProjectProfile:
    lang = (
        "go"   if _m("golang",  r) or _m("go ",   r) else
        "rust" if _m("rust",    r)                    else
        "java" if _m("java",    r) or _m("spring", r) else
        "python"
    )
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

    # NEW: content / marketing / blog lane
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

    return _generic(r, db, request)
