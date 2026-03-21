# ============================================================
# templates/__init__.py — Template Registry v3
# Registered: Flutter, Python, Web, Rust, Go, Swift
# ============================================================
from core.project_detector import ProjectProfile


def get_templates(p: ProjectProfile):
    framework = (p.framework or "").lower()
    language  = (p.language  or "").lower()

    # ── Flutter ───────────────────────────────────────────
    if framework == "flutter":
        from templates.flutter import FlutterTemplates
        return FlutterTemplates()

    # ── Python / FastAPI / Flask / Django ─────────────────
    if framework in ("fastapi", "flask", "django") \
            or language == "python":
        from templates.python import PythonTemplates
        return PythonTemplates()

    # ── React / Vue / Next.js / JS / TS ───────────────────
    if framework in ("react", "vue", "next.js", "nextjs", "nuxt") \
            or language in ("javascript", "typescript"):
        from templates.web import WebTemplates
        return WebTemplates()

    # ── Rust ──────────────────────────────────────────────
    if language == "rust":
        try:
            from templates.rust import RustTemplates
            return RustTemplates()
        except ImportError:
            pass

    # ── Go ────────────────────────────────────────────────
    if language in ("go", "golang"):
        try:
            from templates.go import GoTemplates
            return GoTemplates()
        except ImportError:
            pass

    # ── Swift / iOS / macOS ───────────────────────────────
    if language == "swift" \
            or framework in ("swiftui", "uikit", "appkit"):
        try:
            from templates.swift import SwiftTemplates
            return SwiftTemplates()
        except ImportError:
            pass

    # ── Fallback ──────────────────────────────────────────
    from templates.generic import GenericTemplates
    return GenericTemplates()
